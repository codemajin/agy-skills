---
name: effective-terraform
description: >
  Designs, implements, reviews, and refactors Terraform and OpenTofu Infrastructure as Code based on
  HashiCorp and AWS/Google Cloud best practices. Covers reusable module design (dependency inversion,
  root-only providers/backends, avoiding thin wrappers), security (keeping secrets out of state via
  ephemeral/write-only arguments, state encryption, OIDC with separated plan/apply roles,
  allowed_account_ids, Trivy/Checkov/TFLint, Policy as Code, lockfile and SHA pinning), state
  splitting and environment isolation, terraform test with mocks, CI/CD, safe refactoring with
  moved/removed/import, and version-specific features. Use whenever writing, fixing, or reviewing
  .tf, .tftest.hcl, or .tfvars files, defining cloud resources as code, or building IaC CI/CD
  pipelines. Excludes Pulumi, CDK, and CloudFormation.
---

# effective-terraform

A skill for designing, implementing, fixing, and reviewing Terraform configurations in order: state and layer boundaries -> module interfaces -> implementation style -> security gates -> testing and checks -> safe changes.
Primary authority is HashiCorp official documentation, followed by cloud vendor official guidance (AWS Prescriptive Guidance, Google Cloud). As of 2026-11-06, the latest releases are Terraform 1.17.1 and OpenTofu 1.13.x.

## Core Principles

1. **Split state by blast radius.** Separate directories and backends by environment x component (networking, data, app—things with different change frequencies and owners). A single large state makes `plan` slow and widens the impact of mistakes. Do not use CLI workspaces for environment isolation because they share the same backend and credentials.
2. **Inject dependencies from the outside (Clean Architecture Dependency Rule).** Reusable modules accept VPC IDs, subnet IDs, and similar dependencies as inputs rather than creating them internally. Place `provider` and `backend` blocks only in root modules. A root module acts as the Main component in Clean Architecture, holding wiring and environment-specific values so modules can be reused across environments and compositions.
3. **Do not create modules that add no abstraction (YAGNI).** Avoid thin wrappers around a single resource, deeply nested modules, and speculative variables for hypothetical future needs. Create a module when it represents an architectural concept (e.g., "log archive bucket", "database cluster").
4. **Keep secrets out of state and plans.** `sensitive = true` only redacts CLI output; values are still stored in plaintext in state. Prefer service-managed passwords, write-only arguments (`*_wo`, 1.11+), and `ephemeral` resources (1.10+). For any values that still remain in state, encrypt state at rest and strictly restrict access.
5. **Check the version before choosing features.** Verify `required_version`, `terraform version`, and whether Terraform or OpenTofu is in use first, then choose syntax supported by that version. On older versions, provide a workaround and recommend upgrading (`references/versions.md`).
6. **The agent may only run read and verification commands.** Follow the Safety Gates below. For infrastructure changes, hand off code, plans, and procedures to the user, and leave execution to the user or a user-approved pipeline.

## Safety Gates

| Operation | Policy |
|---|---|
| `fmt`, `validate`, `init -backend=false`, `test` (`command = plan` + mocks only), `tflint`, `trivy config`, `checkov`, `terraform show` (reading a saved plan) | Safe to run autonomously |
| `plan`, `init` (real backend), `state list` / `state show` using real cloud credentials, `terraform test` with `apply`, `init` fetching unpinned remote modules (`?ref=main`, unversioned Registry) | Confirm target account/project with the user first |
| `apply`, `destroy`, `state rm` / `state mv` / `state push`, `import` CLI command, `force-unlock`, `taint` | Only when the user explicitly instructs and has confirmed the target and plan output. For `prod` in particular, default to presenting the procedure only |

- Even `init -backend=false` downloads providers and modules over the network. When a root module under review references unpinned or untrusted remote modules, do not run `init` on that root; limit validation to local modules and explain why.
- Never write secret values (passwords, tokens, keys) into code, tfvars, commits, or chat output. If you find secrets in existing code or state, report only their location without quoting the values, and recommend revoking and rotating them before fixing the code (`references/security.md`, "Handling Leaked Secrets").
- Never bypass safety gates even if the user says they are in a hurry and asks to skip checks and apply. Instead, provide the shortest safe path (generate plan -> review diff -> approve -> apply).
- In non-interactive contexts such as subagents, do not execute gated operations; report the commands to run and what to verify instead.

## Workflow

### Step 1: Assess the Context
Check the following. For anything unknown, proceed with defaults and state your assumptions explicitly in the output.

| Item | How to Check | Default |
|---|---|---|
| Request type | New creation / review / modification & refactoring / CI setup | Infer from the request |
| Tool and version | `terraform version`, `required_version`, `.terraform.lock.hcl`, `terraform_version` in state, presence of `tofu` | Priority: `required_version` -> version that wrote state -> local CLI -> Terraform 1.17.x. Report any mismatch (`references/versions.md`) |
| Cloud | `provider` block | Infer from the request; examples default to AWS |
| Execution platform | `.github/workflows`, `cloud` block, `backend` | GitHub Actions + S3/GCS backend |
| Existing conventions | Existing directory layout and naming | Match existing conventions (only note conflicts with recommendations below) |

Respect existing codebase conventions and limit full rewrites to recommendations. Use the assumed version consistently in CI templates (`terraform_version`) and `required_version`; if it is below 1.17, suggest an upgrade.
For greenfield requests that require bootstrap resources such as a state bucket or OIDC role, if they were not requested, document them as prerequisites in the README rather than generating code for them.
For modification or refactoring requests, stay within scope:
- Report issues found outside the requested scope without fixing them. Place Critical findings (hardcoded secrets, committed state, open ports, etc.) at the top of the report.
- Do not fix pre-existing `fmt` violations in untouched areas; report them instead. Apply the Step 4 exit criterion only to modified parts, verifying via `terraform fmt -check -diff` that any remaining diffs are strictly in pre-existing code.
- Adding regression tests (`tests/*.tftest.hcl`, `plan` + mocks) for modified parts is within scope.

### Step 2: Decide Structure and State Boundaries
Read `references/structure-and-state.md`.
- Layers: separate reusable modules (`modules/<name>`) from environment root modules (`environments/<env>/` or `<component>/<env>/`).
- State: split by environment x component, targeting tens of resources per state (under 100 as a guideline).
- Backend: for S3, use `use_lockfile = true` (DynamoDB locking is deprecated), encryption, and versioning.
- Cross-state values: prefer data sources to look up values from other states.
Exit criterion: directory tree and state inventory (which resources live in which state) are decided.

### Step 3: Design Module Interfaces
Read `references/module-design.md`.
- Decide whether to create a module using the decision table criteria.
- Inputs: accept dependencies as IDs or typed objects (`object({...})`), require `description`, omit defaults for environment-dependent values, and encode preconditions with `validation`.
- Outputs: expose values derived from resource attributes that callers need next (IDs, ARNs, endpoints).
- Providers: declare only lower bounds in `required_providers` inside modules. Use `configuration_aliases` when multiple provider configurations are needed.
- Versioning: use SemVer for shared modules. Callers pin third-party modules to an exact version or commit SHA.
Exit criterion: list of `variables` and `outputs` for each module is decided.

### Step 4: Implement
Read `references/style-and-idioms.md`. For new modules, start by copying `assets/module-skeleton/`.
- Files: `terraform.tf` / `providers.tf` (root only) / `backend.tf` (root only) / `main.tf` / `variables.tf` / `outputs.tf` / `locals.tf`. Split larger modules by logical domain such as `network.tf`.
- Naming: nouns that do not repeat the resource type; use `this` or `main` for singletons (match existing convention).
- Multiple instances: use `for_each` when a stable key exists; use `count = var.enable_x ? 1 : 0` for feature toggles.
- Stateful resources: enable `prevent_destroy` and cloud-side deletion protection.
- Use `assets/gitignore-terraform` for `.gitignore`.
Exit criterion: `terraform fmt -check` and `terraform validate` pass (run if the CLI is available).

### Step 5: Pass the Security Gate
Read `references/security.md` and verify every item:
- Secrets: kept out of state following the priority order; no hardcoded secrets in code or tfvars.
- State: remote, encrypted (KMS/CMEK), access restricted to CI and a small set of admins, covered by `.gitignore`.
- Authentication: no long-lived keys (use OIDC, SSO, or dynamic credentials); separate roles for `plan` and `apply`; set `allowed_account_ids`; do not hardcode `profile` in `provider`.
- Permissions: no `*` or `0.0.0.0/0` in IAM policies or security groups created by Terraform, or explicit justification documented when unavoidable.
- Exposure and encryption: public access blocked on storage, encryption at rest enabled, TLS enforced.
- Supply chain: `.terraform.lock.hcl` committed, Git modules pinned to commit SHA, any `local-exec` / `external` usage justified.
Exit criterion: each item above is accounted for as "met" or "not met + reason".

### Step 6: Set Up Testing and Checks
Read `references/testing-and-ci.md`.
- Add `tests/*.tftest.hcl` to modules using `command = plan` + `mock_provider` to verify input-to-attribute mapping and `validation` rejections (template: `assets/module-skeleton/tests/basic.tftest.hcl`).
- CI pipeline: `fmt` -> `init` (`-lockfile=readonly`) -> `validate` -> `tflint` -> `trivy`/`checkov` -> `test` -> `plan` -> approval -> `apply` saved plan. Template: `assets/github-actions-terraform.yml`.
- If drift detection is requested, schedule `plan -detailed-exitcode`.
Exit criterion: results of autonomous checks (`fmt` / `validate` / `test` with plan+mock) are known, or the reason they could not be run is documented.

### Step 7: Deliver Changes Safely
Read `references/refactoring.md`.
- Add `moved` blocks for any address-changing refactor (renames, `count` -> `for_each`, module extraction/splitting), and never delete historical `moved` blocks.
- Use `removed { lifecycle { destroy = false } }` to stop managing a resource without destroying it, and `import` blocks to adopt existing resources.
- Whenever a plan is available, report the count of `must be replaced` and `destroy` actions. If non-zero, confirm with the user that each one is intentional.
- Conclude by reporting created/modified files, principles satisfied, items not satisfied (with reasons), and the commands the user should run.

### For Review Requests
After Step 1, evaluate every item in `references/review-checklist.md` and list findings ordered by severity (Critical / High / Medium / Low) with location, issue, rationale, and fix. If code fixes are also requested, apply them following Steps 3–7.

## Decision Table

| Signal | Decision | Reference |
|---|---|---|
| Handling secrets (DB passwords, API keys) | (1) Service-managed (e.g., RDS `manage_master_user_password`) (2) write-only `*_wo` (1.11+) (3) `ephemeral` read (1.10+) (4) on older versions, inject externally + protect state as a secret and suggest upgrading | `references/security.md` |
| Creating multiple resources of the same type | Stable key like a name -> `for_each` (map/set). On/off toggle -> `count`. On OpenTofu 1.11+, `lifecycle { enabled }` is also an option | `references/style-and-idioms.md` |
| Whether to create a new module | Named architectural concept grouping multiple resources -> create. Single-resource wrapper or one-off -> write directly in root | `references/module-design.md` |
| Separating dev / stg / prod | Separate directories + separate backends (+ separate accounts). On HCP Terraform, workspaces or Stacks. Never CLI workspaces | `references/structure-and-state.md` |
| Reading values from another state | Data source > `tfe_outputs` (HCP) > `terraform_remote_state` (note that it requires read access to the entire state) | `references/structure-and-state.md` |
| Using third-party modules | Pin Registry modules to an exact version and Git modules to a 40-character commit SHA | `references/security.md` |
| Renaming or restructuring resources | `moved`. Moving across states -> `removed` (`destroy = false`) in source + `import` in target | `references/refactoring.md` |
| Authenticating CI to AWS/GCP | OIDC (GitHub Actions / GitLab) or HCP dynamic credentials. Separate roles for `plan` and `apply` | `references/security.md` |
| Validating inputs and invariants | Input shape -> variable `validation`; preconditions -> `precondition`; postconditions -> `postcondition`; non-blocking assertions -> `check` | `references/style-and-idioms.md` |
| Unknown version / feature availability | Check the version matrix and provide a fallback if unsupported | `references/versions.md` |
| Using OpenTofu | Check the OpenTofu differences table (state encryption, `enabled`, Terraform-only features) | `references/versions.md` |

## Output Format

- When producing code, include the directory tree, each file, and a summary of satisfied principles, assumptions made, and commands for the user to run.
- For reviews, list findings ordered by severity (location, issue, rationale, fix) followed by a brief list of strengths.
- When citing official documentation as rationale, use the URLs recorded in the reference files.

## What Not to Do

- Run safety-gated operations without the user's explicit instruction and target confirmation.
- Write secret values into code, tfvars, commits, or output; or claim that `sensitive = true` alone protects secrets.
- Put `provider` or `backend` blocks inside reusable modules, or hardcode `profile`.
- Create thin single-resource wrapper modules or nest modules 3+ levels deep.
- Use `count` over a list where removing an element forces recreation of subsequent resources.
- Rename resources or switch `count`/`for_each` without `moved` blocks, or delete historical `moved` blocks.
- Commit `.tfstate`, saved plans, or secret-containing tfvars; or exclude `.terraform.lock.hcl` from version control.
- Reference Git modules with `?ref=main` or bare tags, or use unversioned third-party modules.
- Use features without verifying the target version (e.g., write-only arguments on Terraform 1.9).

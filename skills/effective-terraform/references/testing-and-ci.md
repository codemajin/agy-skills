# Testing and CI/CD

## Contents
1. Verification Stages and Autonomous Scope
2. Writing `terraform test`
3. Mocks and Overrides
4. What to Test
5. CI Pipeline
6. Reading `plan` Output
7. Drift Detection

## 1. Verification Stages and Autonomous Scope

| Stage | Command | Agent Autonomous |
|---|---|---|
| Formatting | `terraform fmt -check -recursive` | Yes (`fmt -recursive` allowed on modified files) |
| Init | `terraform init -backend=false` (provider download only) | Yes |
| Syntax / Types | `terraform validate` | Yes |
| Lint | `tflint --init && tflint --recursive` | Yes (if installed) |
| Security | `trivy config .` / `checkov -d .` | Yes (if installed) |
| Unit tests | `terraform test` (all runs `command = plan` + mocks) | Yes |
| Integration tests | `terraform test` (includes `apply` runs) | User confirmation (creates real resources and cost) |
| Plan | `terraform plan` (real backend / real credentials) | User confirmation |
| Apply | `terraform apply tfplan` | Explicit user instruction only |

If a tool is not installed, do not install it automatically—report "Not run (tool unavailable)" and show the command to include in CI.

## 2. Writing `terraform test`

- Place tests in `tests/*.tftest.hcl` (1.6+) and run `terraform test` from the module directory.
- `run` blocks default to `apply` (creating real resources). Always write `command = plan` for unit tests.
- Supports `variables` (file-level or per-run), `assert { condition, error_message }`, `expect_failures`, and `module { source = "./tests/setup" }` (for provisioning prerequisite resources or reading existing ones).
- Runs execute sequentially top to bottom. `parallel = true` (on a `test` block or `run`) is only safe for runs that do not reference each other's outputs or share state.
- Runs that `apply` are destroyed in reverse order at the end of the file.
- Source: https://developer.hashicorp.com/terraform/language/tests

```hcl
# tests/basic.tftest.hcl
mock_provider "aws" {}

variables {
  name = "example"
  tags = { Owner = "team-a" }
}

run "applies_naming_and_tags" {
  command = plan

  assert {
    condition     = aws_s3_bucket.this.bucket == "example"
    error_message = "Bucket name does not match input."
  }
  assert {
    condition     = aws_s3_bucket.this.tags["Owner"] == "team-a"
    error_message = "Tags are not propagated."
  }
}

run "rejects_invalid_name" {
  command = plan
  variables {
    name = "Invalid_Name"
  }
  expect_failures = [var.name]
}
```

## 3. Mocks and Overrides (1.7+)

- `mock_provider "aws" {}`: avoids calling the real provider and fills computed attributes with synthetic values (0, `false`, random 8-char strings, empty collections). Requires no credentials or network.
- Pin computed values for specific types: `mock_resource "aws_s3_bucket" { defaults = { arn = "arn:aws:s3:::example" } }` and `mock_data`. Share mocks across files via `*.tfmock.hcl` loaded with `source`.
- Override individual objects: `override_resource { target = aws_x.y  values = {...} }`, `override_data`, `override_module { target = module.m  outputs = {...} }`. Placing them inside a `run` scopes them to that run.
- Use `override_during = plan` when values are needed during `plan` (assertions cannot evaluate `(known after apply)`).
- Watch out for attributes unknown at plan time: computed nested blocks not explicitly set in config (e.g., `ingress` / `egress` on `aws_default_security_group`, `route` on `aws_route_table`) remain unknown during `plan` even with mocks, causing assertions to fail. Either set the attribute explicitly in config (`ingress = []`) or exclude it from plan-time assertions.
- Caveat: synthetic values do not match real formats (e.g., ARN or ID regexes fail)—provide realistic `defaults` for those attributes. Calling functions inside mock blocks requires Terraform 1.15+.
- Source: https://developer.hashicorp.com/terraform/language/tests/mocking

## 4. What to Test

| Target | Approach |
|---|---|
| Input -> resource attribute mapping (names, tags, sizes) | `plan` + `assert` |
| Input validation rejection | `plan` + `expect_failures = [var.x]` |
| Conditional creation (`enable_*` flag creates / skips) | `plan` + `length(aws_x.this) == 0` |
| Security defaults (public access block, encryption, deletion protection on by default) | `plan` + `assert` |
| `for_each` keys (stable keys prevent recreation) | `plan` + `keys(aws_x.this)` |
| `precondition` / `postcondition` | `expect_failures = [aws_x.this]` |
| Real-world behavior (connectivity, IAM enforcement) | `apply` run in an isolated account (after user confirmation); Terratest if already in use |

Do not test provider behavior itself ("can AWS create an S3 bucket?"); test your module's logic.

For root modules, adding a `plan` + mock test that stubs `data` sources via `override_data` to verify cross-state wiring (correct IDs passed into modules, per-environment values) catches integration mistakes early. Optional, but recommended when roots wire multiple states together.

## 5. CI Pipeline

Template: `assets/github-actions-terraform.yml`.

```text
PR:       fmt -check -> init -lockfile=readonly -> validate -> tflint -> trivy/checkov -> test -> plan -out (plan role)
          -> policy check on show -json -> comment plan summary on PR
main:     same checks -> plan -out -> environment approval -> apply tfplan (apply role)
schedule: plan -detailed-exitcode (drift)
```
- Applying the saved plan guarantees the applied diff matches what was reviewed and approved. Because plan files may contain secrets, keep artifact retention short and never commit them.
- When managing multiple states, extract per-root steps into a reusable workflow (`workflow_call`, taking `TF_DIR`, role ARNs, and environment name) and orchestrate ordering in the caller:
  - Independent states (e.g., `dev` and `prod` plans of the same component) can run in parallel via `matrix`.
  - When one state reads resources from another via `data` sources, chain them with `needs` so the upstream state (`network`) applies before the downstream state (`database`) plans. Running them in a parallel matrix fails on initial provisioning.
  - Target only changed directories (using `paths` filters or diff detection) to keep runs fast.
- To pin GitHub Actions to commit SHAs, run `git ls-remote --tags https://github.com/<owner>/<repo> 'refs/tags/v4*'`. For annotated tags, the line ending in `^{}` is the commit SHA; the line without `^{}` is the tag object SHA—do not confuse them.
- Set workflow `concurrency` per state to prevent concurrent runs against the same state.
- On HCP Terraform, replace with VCS-driven speculative plans, run approvals, and dynamic credentials.
- Sources: https://developer.hashicorp.com/terraform/language/style , https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html

## 6. Reading `plan` Output

Always count and report these before handoff:

| Output | Meaning | Action |
|---|---|---|
| `must be replaced` / `-/+` | Recreation (risk of data loss or downtime) | Identify the `# forces replacement` attribute; do not apply if unintended |
| `will be destroyed` | Deletion | Confirm with the user that it is intentional |
| `has moved to` | `moved` block took effect | Expected |
| `will be read during apply` | `data` source cannot be read until apply | Review dependencies (can cause unknown `count`/`for_each` errors) |
| `Plan: X to add, Y to change, Z to destroy` | Totals | Verify alignment with the request |

To count mechanically: `terraform show -json tfplan | jq '[.resource_changes[] | select(.change.actions | index("delete"))] | length'`

## 7. Drift Detection

- Run `terraform plan -detailed-exitcode -out=drift.tfplan` on a schedule. Exit code `0` = no diff, `1` = error, `2` = diff detected. On `2`, notify and review `terraform show drift.tfplan`.
- Do not rely on the exit code of `plan -refresh-only -detailed-exitcode` (reported to return `2` even with no diff on Terraform 1.17.0 + AWS Provider 6.70.0). If using `-refresh-only`, inspect `terraform show -json refresh.tfplan | jq '.resource_drift // [] | length'`.
- Do not pass `-minimal-refresh` (1.17+) for drift detection (it only refreshes resources slated for change and misses external drift).
- HCP Terraform provides built-in scheduled drift detection via health assessments.
- Source: https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html

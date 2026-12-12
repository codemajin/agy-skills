# Review Checklist

Usage: Check every item and report all applicable findings ordered by severity with: location (`file:line`), issue, rationale (reference section), and fix.
You may omit non-applicable items, but mark anything that could not be verified (no plan, missing tools) as "Unverified".

## Reporting Rules
- Count each distinct issue once under its highest applicable severity. Note secondary aspects inline as "Related: ..." rather than double-counting. Count findings by issue.
- For items that cannot be determined from code alone (such as bucket-side default encryption), state them conditionally (e.g., "Backend omits `encrypt`. Critical if the bucket also lacks default encryption; bucket configuration unverified.").
- If you find a secret, do not quote its value—report only the location, and put revocation/rotation first in the fix (`security.md`, "Handling Leaked Secrets").
- Report functional bugs not on this checklist (missing wiring, unattached security groups, implicit egress removal, etc.) under "Other" with an appropriate severity.

## Severity Guide
- **Critical**: Secret exposure, state exposure, public exposure of private resources, applying to the wrong account, changes causing data loss
- **High**: Overly broad permissions, unlocked state, unpinned dependencies breaking reproducibility, structures causing resource recreation
- **Medium**: Design flaws significantly hurting reusability/maintainability (providers in modules, thin wrappers, deep nesting), missing tests/checks
- **Low**: Style, naming, documentation

## Critical
- [ ] Secrets (passwords, tokens, keys) hardcoded in code, tfvars, or defaults
- [ ] `*.tfstate`, saved plans, or secret-containing tfvars present in the repo or missing from `.gitignore`
- [ ] Secrets entering state via regular arguments or data sources when write-only / ephemeral / service-managed alternatives exist
- [ ] Relying on `sensitive = true` alone as secret protection
- [ ] Local state, or remote state bucket without encryption and restricted access
- [ ] SSH/RDP/DB ports open to `0.0.0.0/0`, or publicly exposed storage
- [ ] Missing `allowed_account_ids` (or equivalent safeguard) on `provider`, risking accidental apply to production due to credential mix-up
- [ ] Unintended `replace` / `destroy` in plan (when available), or address changes without `moved`

## High
- [ ] IAM policies with `Action = "*"` / `Resource = "*"` without justification
- [ ] Long-lived access keys, `access_key` / `profile` hardcoded in `provider`, or static keys in CI
- [ ] OIDC trust policy with unconstrained `sub` or `repo:org/repo:*` (for apply roles)
- [ ] Same high-privilege role shared between `plan` and `apply`
- [ ] Backend without locking, or using only deprecated `dynamodb_table` (S3; recommend migration)
- [ ] `.terraform.lock.hcl` not committed
- [ ] Git modules using `?ref=main` or bare tags; unpinned third-party Registry modules
- [ ] Root `provider` without version constraints
- [ ] `count` used over a list where removing an element forces recreation of subsequent instances
- [ ] Stateful resources (DBs, etc.) missing `prevent_destroy` / deletion protection
- [ ] Missing encryption at rest or TLS enforcement
- [ ] EC2 missing mandatory IMDSv2
- [ ] Unjustified `local-exec` / `external` / `http` data source usage

## Medium
- [ ] Reusable module contains `provider` or `backend` blocks
- [ ] Module creates or probes for its own dependencies (VPC, etc.) instead of accepting them as inputs
- [ ] Thin single-resource wrapper modules, or 3+ levels of module nesting
- [ ] Environments separated using CLI workspaces (sharing credentials and backend)
- [ ] Single state is too large (guideline: 100+ resources) or mixes resources with different change frequencies
- [ ] `terraform_remote_state` granting read access to an entire state when a data source suffices
- [ ] Reusable module pins provider version with `~>` or exact version (should be lower bound only)
- [ ] Variables missing `type` / `description`, or environment-dependent variables having defaults
- [ ] Outputs passing through input variables directly, or missing needed IDs/ARNs
- [ ] Modules missing tests (`tests/*.tftest.hcl`)
- [ ] CI missing fmt / validate / lint / security scan, apply missing approval, or not applying the saved plan
- [ ] Historical `moved` blocks deleted

## Low
- [ ] `terraform fmt` not applied
- [ ] Resource names repeating the resource type (`aws_s3_bucket.logs_bucket`) or using plurals
- [ ] Non-standard file layout (one file per resource, `override.tf`)
- [ ] Complex expressions not extracted to `locals`, nested ternaries
- [ ] Missing README or input/output table
- [ ] Excessive `depends_on` where attribute references already express the dependency
- [ ] Outdated idioms for the target version (e.g., manual `terraform import` runbook on 1.5+)

## Strengths to Note (Briefly)
- Dependency injection, typed inputs with `validation`, preserved `moved` blocks, OIDC, write-only arguments, and other practices that follow the principles

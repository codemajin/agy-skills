# Security

## Contents
1. Secrets and State
2. Protecting State
3. Authentication (Humans and Pipelines)
4. Least Privilege and Preventing Mis-Applies
5. Security of Provisioned Resources
6. Static Analysis Tools
7. Policy as Code
8. Supply Chain (Providers and Modules)

## 1. Secrets and State

### What Persists Where
| Mechanism | Version | Stored in State / Plan | CLI Display |
|---|---|---|---|
| Regular variable / attribute | — | Yes | Shown |
| `sensitive = true` | 0.15+ | **Yes (plaintext)** | Redacted; plaintext in `output -json` / `-raw` |
| `ephemeral = true` (variable, child output) | 1.10+ | No | Redacted when paired with `sensitive` |
| `ephemeral "<type>" "<name>"` block | 1.10+ | No | — |
| Write-only arguments (`*_wo` + `*_wo_version`) | 1.11+ | No | — |

- Ephemeral values can only be referenced in: `locals`, `ephemeral` variables, `ephemeral` child outputs, write-only arguments, `ephemeral` blocks, `provider` configuration, and `provisioner` / `connection` blocks. They cannot be passed to regular resource arguments.
- Write-only values are sent only when `*_wo_version` changes. Increment the version to rotate.
- Root module outputs cannot be ephemeral. Do not output secrets from root modules.
- Source: https://developer.hashicorp.com/terraform/language/manage-sensitive-data

### Selection Priority
1. **Service-managed secrets**: e.g., RDS / Aurora `manage_master_user_password = true` (Secrets Manager generates and rotates; Terraform never sees the value). Note: may not be supported on read-replica sources.
2. **Write-only arguments** (1.11+, where supported by the provider): `password_wo` (`aws_db_instance`), `secret_string_wo` (`aws_secretsmanager_secret_version`), `value_wo` (`aws_ssm_parameter`), etc.
3. **Read via `ephemeral`** (1.10+): `ephemeral "aws_secretsmanager_secret_version"`. Do not use the same-named `data` source because it persists into state.
4. **Older versions / unsupported providers**: inject via environment variables or a secret manager (e.g., Vault), treat state as a secret (strengthen protections in Section 2), and recommend upgrading.

```hcl
# Generate, store in Secrets Manager, and pass to DB (never stored in state)
ephemeral "random_password" "db" {
  length  = 32
  special = true
}

resource "aws_secretsmanager_secret" "db" {
  name       = "${local.name_prefix}/db-master"
  kms_key_id = var.kms_key_arn
}

resource "aws_secretsmanager_secret_version" "db" {
  secret_id                = aws_secretsmanager_secret.db.id
  secret_string_wo         = ephemeral.random_password.db.result
  secret_string_wo_version = 1
}

resource "aws_db_instance" "main" {
  # ...
  password_wo         = ephemeral.random_password.db.result
  password_wo_version = 1   # Bump to rotate
}
```
- In the pattern above, `random_password` generates a new value on every apply, but it is not sent while the version stays the same. Bumping the version sends the same new value to both resources in that apply.
- Secrets already in state remain in previous state versions even after migrating to write-only. Rotate them.
- `tls_private_key`, `google_service_account_key`, `vault_generic_secret`, etc. store secrets in plaintext in state. Prefer ephemeral equivalents or service-side key management.
- Sources: https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html , https://docs.cloud.google.com/docs/terraform/best-practices/security

### Handling Leaked Secrets
If a secret is found in code, tfvars, state, Git history, or CI logs:
1. Do not quote the value; report only the location (`file:line` or state attribute path).
2. **Revoke and rotate first** (deactivate and delete AWS access keys, change DB passwords). Rewriting history cannot recall already-copied values, so rotation comes first.
3. Audit for unauthorized use (e.g., CloudTrail lookup for the key on AWS).
4. Fix the code (migrate to write-only / service-managed / OIDC). Add state files to `.gitignore` and move to a remote backend.
5. Scrub Git history if needed (`git filter-repo`, etc.). Rewriting shared repository history is disruptive, so leave that decision to the user and team.

### What Not to Do
- Write secrets into tfvars, code, or CI logs; or leave `TF_LOG=DEBUG` enabled in production CI (logs full request payloads).
- Describe `sensitive = true` as "encrypted" or "protected".

## 2. Protecting State

- Use a remote backend with locking. Never share local state or commit `.tfstate`.
- Encrypt at rest: SSE-KMS (CMK) on S3, CMEK/CSEK on GCS, built-in encryption on HCP Terraform. OpenTofu also supports client-side state encryption.
- Restrict access to the CI execution role and a small set of admins. Restrict read access too (state contains secrets and internal topology). Enable access logging and auditing.
- Enable versioning for recovery, keeping in mind that old versions may retain past secrets.
- For backend config and minimal IAM policies, see `structure-and-state.md`, "Backend Configuration".
- Sources: https://developer.hashicorp.com/terraform/language/manage-sensitive-data , https://developer.hashicorp.com/terraform/language/backend/s3

## 3. Authentication

| Environment | Method |
|---|---|
| Developer workstation | `aws sso login` (IAM Identity Center) or `aws login` (AWS CLI 2.32.0+, supported by Terraform 1.15+ S3 backend and AWS Provider 6.23.0+). Use `assume_role` in `provider` with a `session_name` |
| GitHub Actions / GitLab CI | OIDC short-lived credentials (`aws-actions/configure-aws-credentials`; Workload Identity Federation on GCP) |
| HCP Terraform | Dynamic provider credentials (separate roles per run phase for `plan` and `apply`) |
| EC2 / CodeBuild | Instance profile / project service role |

- Do not use long-lived access keys. Never hardcode `profile` or keys in shared `provider` blocks (supply them via environment variables or runtime environment).

### GitHub Actions OIDC Trust Policy
```json
{
  "Effect": "Allow",
  "Principal": { "Federated": "arn:aws:iam::111122223333:oidc-provider/token.actions.githubusercontent.com" },
  "Action": "sts:AssumeRoleWithWebIdentity",
  "Condition": {
    "StringEquals": {
      "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
      "token.actions.githubusercontent.com:sub": "repo:example-org/infrastructure:environment:production",
      "token.actions.githubusercontent.com:ref": "refs/heads/main"
    }
  }
}
```
- Always constrain `sub` (AWS IAM rejects GitHub OIDC trust policies that do not constrain `sub` or `job_workflow_ref`). Never use `repo:org/repo:*` on apply roles because it allows any branch or PR.
- Repositories created on or after 2026-07-15 (or opted in) include numeric owner/repo IDs in `sub` (`repo:octo-org@123456/octo-repo@456789:...`). Match your repository's format.
- In the workflow, set `permissions: { id-token: write, contents: read }`.
- Sources: https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws , https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html

### Separating `plan` and `apply` Roles
| Role | Permissions | Assumed By |
|---|---|---|
| `plan` | Read permissions (`ReadOnlyAccess` scoped down as needed) + state read + lockfile Get/Put/Delete | PR workflow (`sub` scoped to `pull_request` or target branch) |
| `apply` | Write permissions scoped to managed services/resources + state write | Approval-protected `environment` job only |

## 4. Least Privilege and Preventing Mis-Applies

- Start Terraform execution roles with an empty policy and add only required actions. IAM Access Analyzer policy generation (from CloudTrail) can help.
- Set `allowed_account_ids = [var.account_id]` on every `provider "aws"`. If one configuration targets multiple accounts, use `forbidden_account_ids` to exclude production. This stops stale `AWS_PROFILE` mix-ups before apply.
- Validate IAM policy documents in CI using `aws accessanalyzer validate-policy`, `check-no-new-access`, and `check-access-not-granted`.
- Source: https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html

## 5. Security of Provisioned Resources

Check these during authoring and review (scanners catch them too, but avoid them up front):

| Domain | Checks |
|---|---|
| IAM | Avoid `Action = "*"` / `Resource = "*"`. Build policies with `aws_iam_policy_document` and narrow with condition keys |
| Network | Never open SSH/RDP/DB ports to `0.0.0.0/0`. Restrict public exposure to the minimum (e.g., LB port 443) |
| Storage | Block Public Access, encryption at rest (KMS), versioning, access logs |
| Databases | Public access disabled, encryption, backup retention, deletion protection, `prevent_destroy` |
| Compute | Enforce IMDSv2 on EC2 (`metadata_options { http_tokens = "required" }`), EBS encryption, no public IPs |
| In-Transit | Enforce TLS (`aws:SecureTransport` in bucket policies, HTTPS listeners and TLS policies on LBs) |
| Logging / Audit | When enabling CloudTrail / flow logs / access logs, protect the log destination too |
| Tagging | Apply owner, environment, and cost tags via provider `default_tags` (also easier to enforce via policy) |

## 6. Static Analysis Tools

| Tool | When to Use | Example Command |
|---|---|---|
| TFLint (+ aws / google / azurerm rulesets) | Naming, deprecations, provider-specific bugs (non-existent instance types, etc.) | `tflint --init && tflint --recursive` |
| Trivy (supersedes tfsec) | Unified scanning alongside containers, dependencies, and secrets | `trivy config --exit-code 1 .` |
| Checkov | Deep Terraform analysis (cross-resource graph checks, compliance mappings) | `checkov -d . --framework terraform` |

- Do not use standalone `tfsec`; migrate to `trivy config`. Terrascan is archived.
- Suppress false positives inline with a reason (`#checkov:skip=CKV_AWS_18:reason`, `#trivy:ignore:AVD-AWS-0089`); never disable checks globally.
- Scanning plan JSON (`terraform show -json tfplan`) evaluates resolved values after variable interpolation.
- Source: https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html

## 7. Policy as Code

| Approach | Best Fit | Caveats |
|---|---|---|
| OPA / Rego (`conftest` over plan JSON) | Any CI; shared policy engine with Kubernetes, etc. | DIY CI integration; requires learning Rego |
| Sentinel | HCP Terraform / TFE users with existing Sentinel libraries | Tied to HashiCorp products |
| Terraform Policy (HCL: `resource_policy` / `provider_policy` / `module_policy` + `enforce`) | Authors who prefer HCL; inspecting module sources before download | CLI `-policies` GA in 1.17.0 (CHANGELOG). AWS docs note HashiCorp docs still label it beta and CLI evaluation requires an HCP org `cloud` block and `tfpolicy-plugin` |
| `gcloud terraform vet` (GCP) | Aligning with GCP Organization Policies | Run against plan output before apply |

- In Terraform 1.17.0 CLI, `plan -policies` / `apply -policies` exit `0` even when policy failures are reported, and `apply` still executes changes. In CI, fail the job if `terraform plan -json -policies=<dir>` produces a non-advisory `DenyResult` in `policy_result`.
- Write registry module policies with the full hostname (`registry.terraform.io/terraform-aws-modules/...`).
- Computed attributes (such as `tags_all`) may be unknown at plan time; check plan-known values like provider `default_tags`.
- Example policies: required tags, allowed instance types, encryption at rest, mandatory `allowed_account_ids`, allowed module sources/versions, disallowing production deletions.
- Sources: https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html , https://github.com/hashicorp/terraform/releases

## 8. Supply Chain

### Providers
- Commit `.terraform.lock.hcl` and review diffs. The lockfile covers providers only (not modules).
- The lockfile only takes effect in the root where `init` runs; it has no effect on downstream module callers. In a reusable module repo, you may either commit it for reproducible module tests or `.gitignore` it (match repo convention). Always commit it in root modules.
- If developer and CI platforms differ, populate hashes with `terraform providers lock -platform=linux_amd64 -platform=darwin_arm64`.
- Run `terraform init -lockfile=readonly` in CI. Update locally with `terraform init -upgrade` and review the lockfile diff.
- Source: https://developer.hashicorp.com/terraform/language/files/dependency-lock

### Modules
- Third-party Registry modules: pin exact version. Git sources: pin `?ref=<40-char commit SHA>`. `?ref=main` or bare tags can change silently if retagged.
- Inspect third-party module code before adopting (provisioners, `external`, outbound calls, excessive IAM).
- Restrict allowed sources via Terraform Policy `module_policy` or CI scripts.
- Sources: https://developer.hashicorp.com/terraform/language/expressions/version-constraints , https://discuss.hashicorp.com/t/hcsec-2024-04-terraform-registry-module-supply-chain-security-improvements/62815

### Runtime Risk Points
- `local-exec` / `remote-exec` provisioners, `external` data sources, and `http` data sources can execute arbitrary commands or exfiltrate data. Verify justification whenever used. TFE provides official Sentinel examples banning `local-exec` and `external`.
- Pin CI actions by commit SHA and never execute PR code under `pull_request_target`.

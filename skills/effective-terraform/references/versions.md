# Versions and Feature Differences (as of 2026-11-06)

Latest: Terraform 1.17.1 (2026-10-28), OpenTofu 1.13.9 (2026-11-05). If newer versions exist, check https://github.com/hashicorp/terraform/releases and each minor release's CHANGELOG (e.g., https://github.com/hashicorp/terraform/blob/v1.17/CHANGELOG.md).

## Terraform: Feature -> Minimum Version

| Feature | Version | Fallback on Older Versions |
|---|---|---|
| Variable `validation` | 0.13 | — |
| `sensitive` (`variable` / `output`) | 0.15 | — |
| `moved` | 1.1 | `terraform state mv` (safety-gated) |
| `precondition` / `postcondition` | 1.2 | — |
| `check` block, `import` block | 1.5 | `terraform import` CLI command |
| `terraform test` | 1.6 | Terratest, etc. |
| `mock_provider` / `override_*` | 1.7 | Real-resource `apply` tests |
| `removed` block | 1.7 | `terraform state rm` |
| Cross-variable / object references in variable `validation` | 1.9 | `precondition` |
| `ephemeral` (variables, child outputs, `ephemeral` blocks) | 1.10 | External injection + protect state |
| Write-only arguments (`*_wo`) | 1.11 | Same as above, or service-managed passwords |
| List resources / `terraform query`, `action` blocks | 1.14 | — |
| `deprecated` (`variable` / `output`), variables/locals in module `source`/`version`, output `type`, `convert()`, `validate` checking `backend`, S3 backend `aws login` | 1.15 | — |
| `import` inside modules, `lifecycle { destroy = false }`, `terraform_data` `store`, `graph -format=mermaid`, `state show -json` | 1.16 | `import` in root |
| Terraform Policy CLI evaluation (`-policies`), variables/locals in provider requirements, `-minimal-refresh` | 1.17 | OPA / conftest |

Note: The exact introducing version of the `removed` block was not explicitly listed on the official page checked (commonly cited as 1.7). Verify with `terraform validate` before using on older CLIs.

Sources: https://github.com/hashicorp/terraform/releases , https://github.com/hashicorp/terraform/blob/v1.15/CHANGELOG.md , https://github.com/hashicorp/terraform/blob/v1.16/CHANGELOG.md , https://developer.hashicorp.com/terraform/language/manage-sensitive-data , https://developer.hashicorp.com/terraform/language/validate , https://developer.hashicorp.com/terraform/language/tests/mocking

## Version Check Procedure

1. Check `terraform version` (or `tofu version`).
2. Check root `required_version` and provider versions in `.terraform.lock.hcl`.
3. If the target version does not support a desired feature: write the fallback or propose raising `required_version` (noting that both developer and CI CLIs must also be upgraded).
4. Write-only and ephemeral features require provider support in addition to the Terraform version. Check the provider documentation for attributes like `password_wo`.

## When CLI and State Versions Mismatch

- `terraform_version` in state records the CLI version that last wrote it. Applying with a newer CLI upgrades state to that version, which can lock out teammates or CI running an older CLI.
- If `required_version` is missing, propose aligning team and CI versions and adding `required_version`. Highlight this in your report before any apply.
- Priority order for determining the assumed version: `required_version` -> version that wrote state -> local CLI.

## Related HCP Terraform Features

- Stacks: GA. `.tfcomponent.hcl` / `.tfdeploy.hcl` for consistent deployment across many environments and regions.
- Dynamic provider credentials, health assessments (drift), run approvals, Sentinel / OPA / Terraform Policy.
- Source: https://developer.hashicorp.com/terraform/language/stacks

## Differences with OpenTofu

| Feature | OpenTofu | Terraform |
|---|---|---|
| Client-side state encryption | Yes (1.7+; AES-GCM, PBKDF2 / AWS KMS / GCP KMS / OpenBao) | No (relies on backend encryption) |
| `ephemeral` / write-only | 1.11+ | 1.10+ / 1.11+ |
| Conditional resource toggle | `lifecycle { enabled = ... }` (1.11+) | `count = cond ? 1 : 0` |
| S3 native locking | 1.10+ | `use_lockfile` (`dynamodb_table` deprecated) |
| Provider `for_each` | Introduced in 1.9/1.10 series | No |
| Providers / modules from OCI registries | 1.10+ | No |
| `terraform query` / `action` / Terraform Policy / Stacks | No | Yes |
| Latest series | 1.13 (Windows ARM64; lint & symbol library experimental) | 1.17 |

- In OpenTofu projects, substitute `tofu` for `terraform` commands and avoid Terraform-only features (bottom rows above).
- `.tf` compatibility is high, but features have diverged since 1.6; modules targeting both tools should stick to the common subset.
- Sources: https://github.com/opentofu/opentofu/releases , https://opentofu.org/blog/opentofu-1-11-0

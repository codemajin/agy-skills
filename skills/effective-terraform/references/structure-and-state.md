# Structure, State, and Environments

## Contents
1. Layering Model
2. Example Directory Layout
3. State Splitting Criteria
4. Environment Isolation (Directories / Workspaces / Stacks)
5. Backend Configuration
6. Sharing Values Across States

## 1. Layering Model

| Layer | Role | `provider` / `backend` | Examples |
|---|---|---|---|
| Reusable module | Group of resources created and changed together; accepts dependencies as inputs | None (lower bounds in `required_providers` only) | `modules/network`, `modules/postgres` |
| Root module (composition) | One state; wires modules together and holds environment-specific values (Clean Architecture's Main) | Yes | `environments/prod/` |

- Keep the module tree flat (root -> module, 1 level deep by default). The root wires outputs of one module into inputs of another.
- While `terraform-best-practices.com` describes three tiers (resource module / infrastructure module / composition), follow official guidance on provider placement (root only).
- Sources: https://developer.hashicorp.com/terraform/language/modules/develop/composition , https://www.terraform-best-practices.com/key-concepts

## 2. Example Directory Layout

Single-repository layout split by service (Google Cloud recommended layout):

```text
infra/
├── modules/                    # Org-wide shared modules (may also live in separate repos)
│   └── postgres/
├── network/
│   └── environments/
│       ├── dev/   { backend.tf providers.tf terraform.tf main.tf variables.tf outputs.tf terraform.tfvars }
│       └── prod/
└── app/
    ├── modules/app/            # Service-specific module
    └── environments/
        ├── dev/
        └── prod/
```

- Each environment directory has its own `backend.tf` (state location) and `main.tf` calling modules. Keep environment-invariant values inside modules and expose only environment-varying values as variables.
- Store values in `terraform.tfvars` instead of passing `-var` / `-var-file` manually on the command line (easy to forget on each run).
- When many modules are versioned across multiple teams, place each module in its own `terraform-<PROVIDER>-<NAME>` repository. Monorepos require CI logic to target only changed directories.
- Sources: https://docs.cloud.google.com/docs/terraform/best-practices/root-modules , https://developer.hashicorp.com/terraform/language/style

## 3. State Splitting Criteria

Axes for splitting state (in priority order):

1. **Environment** (`dev` / `stg` / `prod`): Always separate because credentials and access controls differ. Separate cloud accounts/projects as well when possible.
2. **Ownership and change frequency**: Separate rarely changed, tightly controlled foundations (networking, IAM) from frequently changed application stacks.
3. **Size**: Keep under 100 resources per state, ideally tens, because every refresh queries all resources in the state.
4. **Blast radius**: Place stateful resources like databases in a separate state from frequently changing app resources so an app `plan` cannot accidentally sneak in a DB replacement.

Over-splitting increases cross-state wiring (`data` sources). Use "things that change together stay together" as the guiding rule.
Sources: https://docs.cloud.google.com/docs/terraform/best-practices/root-modules , https://developer.hashicorp.com/terraform/language/style

## 4. Environment Isolation

| Method | When to Use | Caveats |
|---|---|---|
| Per-environment directories + separate backends | Default when not using HCP Terraform | Confine environment differences strictly to root values |
| HCP Terraform workspaces | When using HCP / TFE; split within environments too (`prod-network` / `prod-app`) | 1 workspace = 1 state |
| HCP Terraform Stacks (GA) | Deploying the same architecture consistently across many environments, regions, or accounts | `.tfcomponent.hcl` / `.tfdeploy.hcl`; HCP only |
| CLI workspaces (`terraform workspace`) | Temporary copies within the same environment (e.g., feature-branch testing) | Shares the same backend and credentials, so it does not isolate environments; official docs state it is unsuitable for system decomposition |

Sources: https://developer.hashicorp.com/terraform/cli/workspaces , https://developer.hashicorp.com/terraform/language/stacks

Wrappers such as Terragrunt can be an option for large setups with heavy environment directory duplication, but are outside the scope of this skill. If an existing project uses them, follow its conventions.

## 5. Backend Configuration

### S3 (AWS)
```hcl
# backend.tf (root module only)
terraform {
  backend "s3" {
    bucket       = "example-tfstate-prod"
    key          = "app/prod/terraform.tfstate"
    region       = "ap-northeast-1"
    encrypt      = true
    kms_key_id   = "arn:aws:kms:ap-northeast-1:111122223333:key/EXAMPLE"
    use_lockfile = true   # S3 native locking; dynamodb_table is deprecated
  }
}
```
- `dynamodb_table` is deprecated and slated for removal in a future minor version. During migration, you may set both `use_lockfile` and `dynamodb_table`.
- Bucket settings: versioning enabled (recovery from accidental deletion), SSE-KMS (CMK) + Bucket Key, bucket policy denying `aws:SecureTransport = false`, Block Public Access, Object Ownership = Bucket owner enforced.
- Least-privilege IAM (per state):
  - `s3:ListBucket` (scoped with `s3:prefix` to the state key and lockfile)
  - State key: `s3:GetObject`, `s3:PutObject` (`DeleteObject` is not needed)
  - `<key>.tflock`: `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`
  - KMS: `kms:Encrypt`, `kms:Decrypt`, `kms:GenerateDataKey`
  - A plan-only role still acquires a lock, so it needs lockfile permissions, but it does not need `PutObject` on the state key.
- Manage the state bucket itself in a separate (bootstrap) configuration from the stacks that use it.
- Sources: https://developer.hashicorp.com/terraform/language/backend/s3 , https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html

### GCS (Google Cloud)
```hcl
terraform {
  backend "gcs" {
    bucket = "example-tfstate-prod"
    prefix = "app"
  }
}
```
- Locking is built into the backend. Restrict bucket access to the build system and a small set of admins. Use CMEK or CSEK (`GOOGLE_ENCRYPTION_KEY`).
- Source: https://docs.cloud.google.com/docs/terraform/best-practices/security

### Others
- For other backends such as `azurerm`, verify locking and encryption settings on the official backend docs (https://developer.hashicorp.com/terraform/language/backend) before writing.
- From Terraform 1.15+, `terraform validate` also checks types and required attributes in `backend` blocks.

## 6. Sharing Values Across States

| Method | Pros | Cons |
|---|---|---|
| Provider `data` sources (lookup by tag or name) | Requires no access to the other state; loosely coupled | Requires naming/tagging conventions for lookup keys |
| `tfe_outputs` (HCP) | Shares outputs only | HCP Terraform only |
| `terraform_remote_state` | Simple | Requires granting the reader full read access to the entire state (including any secrets in it) |

The official Style Guide advises avoiding sharing entire state files. Default to `data` sources.
Source: https://developer.hashicorp.com/terraform/language/style

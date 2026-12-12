# Style and Idioms

## Contents
1. File Layout
2. Ordering and Formatting Within Blocks
3. Naming
4. `count` and `for_each`
5. Expressions and `locals`
6. Validation (`validation` / `precondition` / `postcondition` / `check`)
7. Lifecycle and Protection
8. Companion Files and Scripts

## 1. File Layout

| File | Contents | Root | Reusable Module |
|---|---|---|---|
| `terraform.tf` (`versions.tf` also OK; match existing) | `required_version`, `required_providers` | Yes | Yes (lower bounds only) |
| `providers.tf` | `provider` blocks | Yes | No |
| `backend.tf` | `backend` | Yes | No |
| `main.tf` | `resource` / `data`; split into `network.tf`, `compute.tf`, etc. when large | Yes | Yes |
| `variables.tf` | `variable` (alphabetical) | Yes | Yes |
| `outputs.tf` | `output` (alphabetical) | Yes | Yes |
| `locals.tf` | `locals` used across files (if used in one file only, put at top of that file) | Optional | Optional |
| `terraform.tfvars` | Environment values (no secrets) | Yes | No |
| `README.md`, `tests/`, `examples/` | Documentation, tests, examples | Optional | Yes |

- Do not create one file per resource. Do not use `override.tf`.
- Sources: https://developer.hashicorp.com/terraform/language/style , https://docs.cloud.google.com/docs/terraform/best-practices/general-style-structure

## 2. Ordering and Formatting Within Blocks

```hcl
resource "aws_instance" "web" {
  for_each = var.instances          # 1. count / for_each

  ami           = data.aws_ami.al2023.id   # 2. Arguments (align =)
  instance_type = each.value.type

  root_block_device {               # 3. Nested blocks
    encrypted = true
  }

  lifecycle {                       # 4. lifecycle
    create_before_destroy = true
  }

  depends_on = [aws_iam_role_policy.web]   # 5. depends_on (only when genuinely needed)
}
```
- 2-space indentation; run `terraform fmt -recursive` before committing.
- Use `#` for comments, only where needed to explain non-obvious complexity.
- Place `data` sources before (and close to) the resources that reference them.

## 3. Naming

| Target | Convention | Example |
|---|---|---|
| Resource name | Noun, `_`-separated, do not repeat resource type, singular | `aws_s3_bucket.logs` (not `logs_bucket`) |
| Single resource of that type | `this` or `main` (match existing convention) | `aws_vpc.this` |
| Multiple of the same type | Distinguish by role | `primary`, `replica` |
| Variables | Include units; positive booleans | `storage_size_gb`, `enable_public_access` |
| Cloud resource name (`name` arg) | Include environment and service, centralized in `locals` | `"${local.name_prefix}-logs"` |

Source: Same as above.

## 4. `count` and `for_each`

| Situation | Construct |
|---|---|
| On/off feature toggle | `count = var.enable_x ? 1 : 0` (reference with `one(aws_x.this[*].id)`) |
| Multiple instances identifiable by name/key | `for_each = var.buckets` (map) or `toset(var.names)` |
| N identical instances | `count = var.replica_count` |
| On/off toggle on OpenTofu 1.11+ | `lifecycle { enabled = var.enable_x }` is also available |

- Using `count` on a list shifts subsequent indices when an element in the middle is removed, forcing recreation. Use `for_each` whenever a stable key exists.
- If you previously used two parallel lists (`names[count.index]` and `subnet_ids[count.index]`), the right fix is to change the input to a map or list of objects. During a backward-compatible transition, assemble a map in `locals`:
  ```hcl
  # Recommended: accept a map directly
  variable "instances" {
    type = map(object({ subnet_id = string }))
  }
  resource "aws_instance" "web" {
    for_each  = var.instances
    subnet_id = each.value.subnet_id
    tags      = { Name = each.key }
  }

  # Transition: build a map from two existing lists (add validation since mismatched lengths fail)
  locals {
    web_instances = { for i, name in var.instance_names : name => var.subnet_ids[i] }
  }
  ```
- Do not derive `count` / `for_each` keys from values unknown until apply (such as IDs of resources being created); use a separate boolean variable or static keys.
- Converting an existing `count` to `for_each` requires `moved` blocks (`refactoring.md`).
- Use `dynamic` blocks only when generating nested blocks from inputs; write them out directly if `dynamic` hurts readability.
- Sources: https://developer.hashicorp.com/terraform/language/style , https://docs.cloud.google.com/docs/terraform/best-practices/general-style-structure

## 5. Expressions and `locals`

- Extract complex expressions into named `locals`. Keep ternaries to at most one per line.
- Use `locals` only to avoid duplicating a value or to give a clarifying name to an expression; putting everything in `locals` makes code harder to follow.
- Move long heredocs (policy JSON, `user_data`) into files using `file()` / `templatefile()` (store templates in `templates/*.tftpl`). Build IAM policies with `aws_iam_policy_document` or `jsonencode()` to prevent syntax errors.
- Avoid relying on implicit type coercion; use explicit `tostring()`, etc., or `convert()` (1.15+).

## 6. Validation

| Mechanism | Version | On Failure | When to Use |
|---|---|---|---|
| Variable `validation` | 0.13+ (referencing other vars/data: 1.9+) | Stops `plan` | Input format and ranges (CIDR, naming rules) |
| `precondition` | 1.2+ | Stops that object | Assumptions (AMI is `arm64`, subnets span 2+ AZs) |
| `postcondition` | 1.2+ | Stops dependents (completed work is not rolled back) | Guarantees on results (encryption is enabled) |
| `check` | 1.5+ | Warning only | Non-blocking assertions (endpoint health, cert expiry) |

```hcl
variable "environment" {
  type        = string
  description = "Target deployment environment."
  validation {
    condition     = contains(["dev", "stg", "prod"], var.environment)
    error_message = "environment must be one of dev, stg, or prod."
  }
}

data "aws_ami" "app" { /* ... */
  lifecycle {
    postcondition {
      condition     = self.architecture == "arm64"
      error_message = "An arm64 AMI is required."
    }
  }
}
```
- Add `validation` only where real constraints exist (Style Guide).
- Source: https://developer.hashicorp.com/terraform/language/validate

## 7. Lifecycle and Protection

- For stateful resources (databases, storage), enable both `lifecycle { prevent_destroy = true }` and cloud-side deletion protection (`deletion_protection = true`, etc.).
- Terraform 1.16+'s `lifecycle { destroy = false }` keeps the real resource alive even if removed from config or replaced (see `refactoring.md`).
- Because `lifecycle` blocks cannot reference variables, `prevent_destroy` inside a module cannot be turned off in `dev`. Make cloud-side deletion protection a variable (`enable_deletion_protection`, `true` in `prod`), and put `prevent_destroy` only on resources that must never be accidentally deleted in any environment. Document the choice in the README.
- Scope `ignore_changes` strictly to attributes modified externally (e.g., autoscalers) and comment why.
- Use `create_before_destroy` on resources that cannot tolerate downtime on replacement (watch for name collisions).

## 8. Companion Files and Scripts

- Place scripts invoked by `local-exec` in `scripts/`, standalone helper scripts not called by Terraform in `helpers/`, and static files in `files/`.
- Provisioners and `external` data sources are not tracked in state and run arbitrary commands. Use them only when no Terraform resource exists, and comment the reason and removal plan.
- Source: https://docs.cloud.google.com/docs/terraform/best-practices/general-style-structure

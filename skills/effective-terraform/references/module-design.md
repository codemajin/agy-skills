# Module Design (Reusability)

## Contents
1. When to Create a Module
2. Mapping to Clean Code / Clean Architecture
3. Dependency Inversion (Accept via Inputs)
4. Input (`variables`) Design
5. Output (`outputs`) Design
6. Passing Providers
7. Versioning and Publishing
8. Composition Patterns

## 1. When to Create a Module

| Situation | Decision |
|---|---|
| Multiple resources are provisioned together and form a named architectural concept ("encrypted log bucket", "Postgres cluster") | Create a module |
| Wraps a single resource and the name just restates the resource type (`module "s3_bucket"` containing only `aws_s3_bucket`) | Do not create; write directly in the root module |
| Same configuration is reused across 2+ environments or 2+ services | Create a module (called from per-environment roots) |
| Used once with no concrete evidence of future reuse | Do not create (YAGNI); you can extract it later using `moved` |
| Enforcing organizational standards (tags, encryption, logging) | Create a module, but also enforce standards via policy (`security.md`) |

HashiCorp states: "We do not recommend writing modules that are just thin wrappers around single other resource types."
Source: https://developer.hashicorp.com/terraform/language/modules/develop

## 2. Mapping to Clean Code / Clean Architecture

| Principle | Form in Terraform |
|---|---|
| Dependency Rule / DIP | Modules accept IDs or objects as inputs. `provider` and `backend` (outer details) live only in root modules |
| Main Component | Per-environment root modules hold wiring and environment-specific values |
| Single Responsibility / Common Closure | Group resources that are created and change together into one module; split those with different reasons to change |
| Interface Segregation | Expose a small set of typed inputs; do not parameterize every unused resource attribute |
| YAGNI / KISS | Avoid thin wrappers, deep nesting, and speculative variables/flags |
| Stable Dependencies Principle | Version shared modules with SemVer; pin versions in callers; bump major for breaking changes |
| Design by Contract | `validation` (input preconditions), `precondition` / `postcondition`, output `type` (1.15+) |
| Explicit Intent | Decide conditional creation in the caller (do not probe inside a module whether a resource already exists) |

## 3. Dependency Inversion (Accept via Inputs)

Bad (module creates its own network and cannot be reused):
```hcl
# modules/postgres/main.tf
resource "aws_vpc" "this" { cidr_block = "10.0.0.0/16" }
resource "aws_db_subnet_group" "this" { subnet_ids = aws_subnet.private[*].id }
```

Good (accepts dependencies as inputs; does not know where they came from):
```hcl
# modules/postgres/variables.tf
variable "network" {
  description = "Network where the DB is placed. Created or looked up via data source by the caller."
  type = object({
    vpc_id             = string
    private_subnet_ids = list(string)
  })
  validation {
    condition     = length(var.network.private_subnet_ids) >= 2
    error_message = "At least 2 private_subnet_ids are required for Multi-AZ."
  }
}

# environments/prod/main.tf
module "network" {
  source = "../../modules/network"
  # ...
}
module "db" {
  source  = "../../modules/postgres"
  network = {
    vpc_id             = module.network.vpc_id
    private_subnet_ids = module.network.private_subnet_ids
  }
}
```
In an environment with an existing network, the root module can look it up via `data "aws_vpc"` and pass the exact same object shape without changing the module.
Source: https://developer.hashicorp.com/terraform/language/modules/develop/composition

## 4. Input (`variables`) Design

- Every variable must have `type` and `description`. Order arguments as: `type` -> `description` -> `default` -> `sensitive` -> `ephemeral` -> `validation`.
- Values that vary per environment (account ID, CIDR, instance size) should have no `default`. Sensible environment-invariant values can have a `default`, or belong in `locals` instead of variables.
- Parameterize only values expected to vary across deployments.
- Group related inputs into `object({...})` and use `optional(type, default)` for optional attributes.
- Naming: include units (`storage_size_gb`) and use positive booleans (`enable_deletion_protection`).
- Accept cross-cutting metadata via `tags` (`labels` on GCP) as `map(string)` defaulting to `{}` and merge with module-specific tags.
- For secret inputs, set `sensitive = true`, and `ephemeral = true` (1.10+) whenever possible (`security.md`).
- Compatibility: adding a variable with a default is backward-compatible; removing, renaming, changing the type, or removing a default is a breaking change. Announce deprecations with `deprecated` (1.15+).
- Sources: https://developer.hashicorp.com/terraform/language/style , https://docs.cloud.google.com/docs/terraform/best-practices/general-style-structure

## 5. Output (`outputs`) Design

- Every output must have `description`. On Terraform 1.15+, you can also specify `type`.
- Derive outputs from resource attributes rather than passing input variables straight through (preserves the dependency graph).
- Expose values callers need next (IDs, ARNs, endpoints, security group IDs). Google recommends at least one output per resource.
- Do not output secrets. If a child module must pass a secret to its parent, mark the child output `ephemeral = true` (root module outputs cannot be ephemeral).
- Sources: https://docs.cloud.google.com/docs/terraform/best-practices/reusable-modules , https://developer.hashicorp.com/terraform/language/manage-sensitive-data

## 6. Passing Providers

```hcl
# modules/replicated-bucket/terraform.tf — module accepting two provider configurations
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      version               = ">= 6.0"          # Reusable modules specify lower bound only
      configuration_aliases = [aws.replica]
    }
  }
}

# environments/prod/main.tf — root passes the provider configurations
module "logs" {
  source    = "../../modules/replicated-bucket"
  providers = {
    aws         = aws
    aws.replica = aws.osaka
  }
}
```
- A module that only needs one provider configuration simply declares `required_providers` and inherits the root's default (unaliased) configuration.
- In root modules, place the default (unaliased) `provider` block first; for aliased blocks, put `alias` as the first argument.
- Sources: https://developer.hashicorp.com/terraform/language/style , https://docs.cloud.google.com/docs/terraform/best-practices/reusable-modules

## 7. Versioning and Publishing

| Target | Constraint Style |
|---|---|
| Reusable module `required_version` / provider | Lower bound only (`>= 1.10`, `>= 6.0`) |
| Root module provider | Pessimistic constraint with `~>` (`~> 6.20`); exact versions locked in `.terraform.lock.hcl` |
| Root module `required_version` | Lower bound + major upper bound (`>= 1.14, < 2.0`), matching the team and CI CLI version |
| Third-party Registry module | Exact version (`version = "5.8.1"`) |
| Internal org module following SemVer | Range such as `~> 2.3` is acceptable |
| Git-sourced module | `?ref=<40-char commit SHA>` (tags and branches can be moved) |

- Include a README (with input/output table generated by `terraform-docs`), `examples/`, `tests/`, and `CODEOWNERS` for shared modules, and tag releases with SemVer.
- `version` has no effect on local module paths (`./modules/...`).
- Sources: https://developer.hashicorp.com/terraform/language/expressions/version-constraints , https://docs.cloud.google.com/docs/terraform/best-practices/reusable-modules

## 8. Composition Patterns

- **Conditional creation in the caller**: Do not write "use existing VPC if present, otherwise create one" inside a module. Let the root module either create it or look it up with a `data` source and pass the same input shape.
- **Data-only modules**: Use only to encapsulate how shared network/platform info is looked up. Match the output shape to the managing module so they are interchangeable.
- **Multi-cloud abstraction**: Terraform does not unify similar cloud services. When genuinely needed, define a shared object type (e.g., a DNS record `object`) implemented by cloud-specific modules—and only introduce it when the second cloud actually arrives.
- **Internal submodules**: Large modules may place internal submodules under `modules/<name>` (private by convention). Use `moved` blocks when moving resources into them.
- Sources: https://developer.hashicorp.com/terraform/language/modules/develop/composition , https://docs.cloud.google.com/docs/terraform/best-practices/reusable-modules

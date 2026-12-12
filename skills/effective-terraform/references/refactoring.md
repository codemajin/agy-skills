# Refactoring and Safe Changes

## Change Types and Mechanisms

| Change | Mechanism | Expected `plan` Output |
|---|---|---|
| Rename a resource or module call | `moved` | `has moved to`, no replace / destroy |
| `count` -> `for_each` (or vice versa) | Per-instance `moved` | Same as above |
| Extract resources into a module / split a module | `moved` (`to = module.x.aws_y.z`) | Same as above |
| Stop managing a resource (keep real resource) | `removed { lifecycle { destroy = false } }` | `will no longer be managed` (no destroy) |
| Adopt an existing resource | `import` block (1.5+; inside modules 1.16+) | `will be imported` |
| Move a resource to another state | `removed` (`destroy = false`) in source + `import` in target | No destroy / replace in either state |
| Inventory and adopt existing resources | `terraform query` (1.14+, `*.tfquery.hcl`) | Clean up generated config before importing |

Prefer the declarative blocks above over `terraform state mv` / `state rm` / `import` CLI commands, which mutate state directly and are hard to review or undo (and are safety-gated).

## `moved`

```hcl
# Rename
moved {
  from = aws_s3_bucket.log
  to   = aws_s3_bucket.logs
}

# count -> for_each (write one per instance; do not rely on automatic [0] moves)
moved {
  from = aws_iam_user.this[0]
  to   = aws_iam_user.this["alice"]
}
moved {
  from = aws_iam_user.this[1]
  to   = aws_iam_user.this["bob"]
}

# Move into a module
moved {
  from = aws_db_instance.main
  to   = module.db.aws_db_instance.this
}
```
- When converting `count` -> `for_each`, match each index against the current state to map elements accurately. `terraform state list` / `state show` are read-only but use a real backend and credentials, so under the Safety Gates they require user confirmation. If you cannot inspect state, explicitly note that you assumed the default ordering and give the user the verification commands.
- **In reusable modules whose keys come from inputs** (e.g., `for_each = toset(var.names)`), `moved` keys must match the caller's values. `moved` blocks cannot use `for_each` or dynamic expressions.
  - If there are few callers and their values are known, place the `moved` blocks in each caller (root). A parent module can declare moves for objects inside its child modules:
    ```hcl
    moved {
      from = module.web.aws_instance.web[0]
      to   = module.web.aws_instance.web["web-a"]
    }
    ```
  - If a root references the module via Git or Registry, include the caller's `moved` blocks in the same PR that bumps `source` SHA (`version`). A `moved` block whose `from` does not exist in state is a no-op, so writing it is harmless even if existence is unconfirmed.
  - Place `moved` inside the module itself only when the default ordering is guaranteed identical for all callers. Otherwise, bump the major version and document the required `moved` blocks in the CHANGELOG.
- Retain historical `moved` blocks (official docs: "strongly recommend that you retain all historical moved blocks"). Chain subsequent moves (`a -> b`, `b -> c`). Deleting `moved` blocks is a breaking change that causes destroy/create for callers; only delete them in private modules after every consumer has applied.
- To split a module, turn the original module into a shim calling the new modules and declare `moved` blocks in the shim. A parent can only declare moves between itself and its child objects.
- Source: https://developer.hashicorp.com/terraform/language/modules/develop/refactoring

## `removed`

```hcl
removed {
  from = aws_instance.legacy
  lifecycle {
    destroy = false   # Default is true (destroys the real resource)
  }
}
```
- Delete the `resource` block and add `removed`. Only destroy-time provisioners are allowed inside `removed`.
- Source: https://developer.hashicorp.com/terraform/language/block/removed

## `import`

```hcl
import {
  to = aws_s3_bucket.logs
  id = "example-logs-prod"
}

resource "aws_s3_bucket" "logs" {
  bucket = "example-logs-prod"
}
```
- Import results can be reviewed in `plan`. If you do not have configuration yet, `terraform plan -generate-config-out=generated.tf` generates a draft—do not use it as-is; clean it up according to `style-and-idioms.md` and remove redundant default attributes.
- Supports `for_each` for bulk imports.
- If an `update` diff remains after import, either align the configuration to the real resource or explain the change as intentional.

## Standard Procedure (All Refactors)

1. Check current state addresses (`terraform state list` is read-only; confirm with the user when using a real backend).
2. Edit the code and add the corresponding `moved` / `removed` / `import` blocks.
3. Run `terraform validate` and module tests if available.
4. Run `plan` (user runs it, or run after user confirmation for real backends).
5. Verify and report that `replace` / `destroy` count is 0 (or matches the exact intended count).
6. Apply is performed by the user (or an approval-gated pipeline). Apply to `dev` before `prod`.

### Modifying Remote-Referenced Modules (Git / Registry)
Local edits do not reach root modules. Conversely, roots referencing `?ref=main` pick up changes on the next apply without review as soon as merged.
1. Make changes in the module repo (including `moved`), open a PR, merge, and tag with SemVer.
2. Open a PR in each root module to bump `?ref=<40-char commit SHA>` (or `version` for Registry). If it was `?ref=main`, take the opportunity to pin to a commit SHA.
3. Review `plan` per root and apply in order (`dev` -> `prod`).

## Identifying Breaking Changes (For Module Authors)

| Change | Impact on Callers |
|---|---|
| Adding a variable with a default, adding an output | Compatible |
| Removing, renaming, or changing the type of a variable; removing a default | Breaking (bump major) |
| Removing, renaming, or changing the type of an output | Breaking |
| Changing a resource address (with `moved`) | Compatible (as long as `moved` is retained) |
| Changing a resource address (without `moved`), or deleting `moved` | Breaking (recreation) |
| Changing the default of a `forces replacement` attribute | Breaking (recreation) |
| Raising `required_version` / provider lower bound | Depends on caller versions; document clearly in CHANGELOG |

When deprecating a variable, first warn with `deprecated` (1.15+) and remove it in the next major version.

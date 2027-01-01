---
trigger: model_decision
description: "Semantic Versioning 2.0.0 rules for bumping plugin.json when modifying distributed plugin components under skills/ or plugin.json, deciding whether repo-internal changes require a version bump, or preparing a PR."
---

# Plugin Versioning Rules (`plugin.json`, SemVer 2.0.0)

`plugin.json` tracks the version of the distributed `agy-skills` plugin using strict [Semantic Versioning 2.0.0](https://semver.org/).

## Version Format

- Use `MAJOR.MINOR.PATCH` (e.g., `1.2.3`).
- Optional pre-release identifiers (e.g., `1.1.0-alpha.1`, `1.1.0-rc.1`) may be used for pre-release testing when applicable.
- When incrementing `MAJOR`, reset `MINOR` and `PATCH` to `0` (`X.0.0`). When incrementing `MINOR`, reset `PATCH` to `0` (`X.Y.0`).

## Bump Criteria

| Level | When to Bump | Examples |
| :--- | :--- | :--- |
| **MAJOR (`X.0.0`)** | Breaking changes to the distributed plugin | Removing or renaming a public skill under `skills/`; removing/renaming CLI flags, changing required arguments, or breaking output/exit-code contracts in `skills/*/scripts/`; breaking `plugin.json` identity or compatibility (e.g., renaming the plugin). |
| **MINOR (`X.Y.0`)** | Backward-compatible additions to the distributed plugin | Adding a new public skill under `skills/`; adding backward-compatible workflows, capabilities, reference documents, or optional script flags/checks to an existing public skill; intentionally adding backward-compatible plugin-distributed components. |
| **PATCH (`X.Y.Z`)** | Backward-compatible fixes and refinements to the distributed plugin | Bug fixes in bundled scripts (`skills/*/scripts/`); non-breaking documentation fixes, clarifications, typo/lint fixes, or behavior-preserving refactors within `skills/`; non-breaking `plugin.json` metadata fixes. |
| **No bump** | Purely repository-internal changes that do not alter the distributed plugin payload | Edits limited to `.agents/**`, `tests/**`, `.github/**`, `DEVELOPMENT.md`, or local toolchain/linter configs (`mise.toml`, `package.json`, `package-lock.json`, `pyproject.toml`, `uv.lock`, `.markdownlint-cli2.jsonc`, `.textlintrc.json`), or standalone `README.md` edits unrelated to plugin payload changes. |

## PR Workflow & Bump Timing

- **Same PR**: Update `plugin.json` in the same PR as the user-facing plugin change. Do not defer the bump to a separate PR.
- **Once per PR**: Bump `version` at most once per PR.
- **Highest level wins**: When a PR contains multiple distributed plugin changes, apply the single highest applicable SemVer level (e.g., a new skill + a bug fix in another skill -> `MINOR`; removing a skill + adding a new one -> `MAJOR`).
- **Verification**: Run `agy plugin validate --strict` after updating `plugin.json` to confirm the manifest remains valid.

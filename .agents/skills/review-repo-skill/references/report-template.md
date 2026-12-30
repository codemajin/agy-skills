# Review Report Template & Severity Guide

Use this reference when formatting the final review output for `review-repo-skill`.

## Severity Mapping

| Review Severity | `effective-skills` Equivalent | Criteria in `agy-skills` |
|---|---|---|
| **Blocker** | Critical / High | CI blocking failure (`SK007`, `SK009`, `SK021`, `SK033`), invalid `plugin.json`, `py_compile` failure, `agy plugin validate --strict` failure, security defect (secrets, unsafe execution, injection), broken load/trigger, or internal repo config leaking into public `skills/` |
| **Major** | Medium | Missing `README.md` catalog or count sync (public skills), sibling description overlap (`Item 5`) or missing adjacent exclusion (`Item 9`), body > 500 lines / ~5,000 tokens, missing completion criteria or verification loop, misleading instructions, or untracked `__pycache__/` |
| **Minor** | Low | Missing TOC on >100-line reference (`SK023`), unreferenced asset (`SK024`), dated phrasing (`SK032`), markdownlint/textlint violations, or minor clarity improvements |
| **Nit** | Low (optional) | Stylistic polish, phrasing preferences, or optional refinements with negligible behavioral impact |

## Verdict Rules

- **Request Changes**: One or more **Blocker** findings exist.
- **Approve with Comments**: Zero **Blocker** findings, and one or more **Major** or **Minor** findings exist.
- **Approve**: Zero **Blocker**, **Major**, and **Minor** findings (no findings, or optional **Nit** suggestions only).

## Markdown Report Template

Emit clean, self-contained GitHub-flavored Markdown so it can be posted directly as a PR review comment:

```markdown
## Skill Review: `<skill-name>`

- **Target**: `<skills/<name> | .agents/skills/<name>>` (`public` / `internal`)
- **Review Scope**: `full` / `lightweight`
- **Verdict**: `Request Changes` | `Approve with Comments` | `Approve`

### Automated Checks

| Check | Status | Notes |
|---|---|---|
| `check_skill.py --target antigravity` | Pass / Warn / Fail | Finding summary (highlight `SK007`/`SK009`/`SK021`/`SK033`) |
| `agy plugin validate --strict` | Pass / Fail / Skipped | Confirm `rules 0`, `hooks 0`, `agents 0` (or `Skipped` if `agy` is unavailable) |
| `py_compile` (`cfile="/tmp/check.pyc"`) | Pass / Fail / N/A | List compiled scripts or `N/A` if none |
| Optional linters (`markdownlint-cli2`, `textlint`, `ruff`, `pyright`, `shellcheck`) | Pass / Warn / Skipped | Note which ran and which were skipped |

### Repository-Specific Checks

| Check | Status | Notes |
|---|---|---|
| CI blocking rules (`.github/workflows/validate.yml`) | Pass / Fail | `SK007`/`SK009`/`SK021`/`SK033`, `plugin.json`, `py_compile` |
| Sibling description overlap (`Item 5`, `Item 9`) | Pass / Fail / Skipped | Note any competing triggers or missing exclusions |
| `README.md` catalog & count sync | Pass / Fail / N/A | Public `skills/` only (`N/A` for `.agents/skills/`) |
| `plugin.json` & separation boundary | Pass / Fail | No internal leaks into `skills/`; no top-level plugin-conflicting files |
| Scope & Git hygiene | Pass / Fail | No untracked `__pycache__/`, no unrelated skill edits |

### Findings

| # | Location | Severity | Rule / Item | Finding & Evidence | Suggested Fix |
|---|---|---|---|---|---|
| 1 | `SKILL.md:12` | Major | `Item 9` | ... | ... |

*(If zero findings, replace the table with: `No findings.`)*

### Benign / Verified Static Findings

*(Include only when `check_skill.py` emitted candidate findings verified as benign in context.)*

- `SKxxx` (`file:line`): Explanation of why this match is benign.

### Unverified / Skipped

- With/without behavioral evaluation (`Item 45`): Unmeasured (static and qualitative review only).
- Trigger-rate testing (`Item 11`): Unmeasured.
- *(List any skipped checks or uninstalled optional linters and why.)*
```

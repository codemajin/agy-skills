# Review Report Template & Severity Guide

Use this reference when formatting the final review output for `review-repo-skill`.

## Table of Contents

- [Severity Mapping](#severity-mapping)
- [Verdict Rules](#verdict-rules)
- [Markdown Report Template](#markdown-report-template)

## Severity Mapping

| Review Severity | Equivalent Level | Criteria in `agy-skills` |
|---|---|---|
| **Blocker** | Critical / High | CI blocking failure (`SK007`, `SK009`, `SK021`, `SK033`), invalid `plugin.json` or `.agents/hooks.json`, `py_compile`/`ruff`/`pyright`/`pytest`/`actionlint` failure, `agy plugin validate --strict` failure, security vulnerability (`secure-coding`: secrets, command/code injection, unpinned CI actions or excessive permissions, path traversal), broken load/trigger, or internal repo config leaking into public `skills/` or repo root |
| **Major** | Medium | Missing `README.md` catalog or count sync (public skills), sibling description overlap (`effective-skills: Item 5`) or missing adjacent exclusion (`Item 9`), skill body > 500 lines / ~5,000 tokens, missing completion criteria or verification loop, significant design/correctness/Python idiom defect (`coding-principles`, `effective-python`), missing critical boundary/edge/regression test coverage (`test-design`), misleading instructions, or untracked `__pycache__/` |
| **Minor** | Low | Missing TOC on >100-line reference (`SK023`), unreferenced asset (`SK024`), dated phrasing (`SK032`), naming convention drift (`naming-rule`), `markdownlint-cli2`/`textlint`/`shellcheck` warnings, or minor clarity/maintainability improvements |
| **Nit** | Low (optional) | Stylistic polish, phrasing preferences, or optional refinements with negligible behavioral impact |

## Verdict Rules

- **Request Changes**: One or more **Blocker** findings exist.
- **Approve with Comments**: Zero **Blocker** findings, and one or more **Major** or **Minor** findings exist.
- **Approve**: Zero **Blocker**, **Major**, and **Minor** findings (no findings, or optional **Nit** suggestions only).

## Markdown Report Template

Emit clean, self-contained GitHub-flavored Markdown so it can be posted directly as a PR review comment. Use `## Skill Review: \`<skill-name>\`` for a single-skill review or `## Repository Review: <scope>` for multi-category / non-skill reviews.

```markdown
## Repository Review: <scope or `skill-name`>

- **Targets / Categories**: `<active categories and touched paths; mark skill dirs public/internal>`
- **Applied Perspectives**: `<comma-separated list of activated skills/perspectives, e.g., effective-skills, coding-principles, effective-python, naming-rule, secure-coding, test-design, agy-skills repo hygiene>`
- **Review Depth**: `full` / `lightweight`
- **Verdict**: `Request Changes` | `Approve with Comments` | `Approve`

### Automated Checks

*(Include rows for active categories; omit untriggered categories or mark them `N/A`.)*

| Category | Check | Status | Notes |
|---|---|---|---|
| Skill | `check_skill.py --target antigravity` | Pass / Warn / Fail / N/A | Finding summary (highlight `SK007`/`SK009`/`SK021`/`SK033`) |
| Plugin / Repo | `agy plugin validate --strict` | Pass / Fail / Skipped / N/A | Confirm `rules 0`, `hooks 0`, `agents 0` |
| Python | `py_compile` (`cfile="/tmp/check.pyc"`), `ruff`, `pyright`, `check_py.py`, `scan_risky_patterns.py` | Pass / Warn / Fail / Skipped / N/A | Summarize tool results and any findings |
| Tests | `uv run pytest -v` | Pass / Fail / Skipped / N/A | Pass/fail count |
| CI / Config | `actionlint`, JSON/manifest validation | Pass / Fail / Skipped / N/A | Note touched workflows or manifests |
| Docs / Shell | `markdownlint-cli2`, `textlint`, `shellcheck` | Pass / Warn / Skipped / N/A | Note which ran and which were skipped |

### Repository-Specific Checks

| Check | Status | Notes |
|---|---|---|
| CI blocking rules (`.github/workflows/validate.yml`) | Pass / Fail | `SK007`/`SK009`/`SK021`/`SK033`, `plugin.json`, `py_compile`, `ruff`/`pyright`/`pytest` |
| Sibling description overlap (`effective-skills: Item 5, Item 9`) | Pass / Fail / Skipped / N/A | Skill changes only (`N/A` when no skill dir is touched) |
| `README.md` catalog & count sync | Pass / Fail / N/A | Public `skills/` only (`N/A` for `.agents/skills/` or non-skill diffs) |
| Separation boundary & Antigravity CLI constraints | Pass / Fail | No internal leaks into `skills/`; no top-level plugin-conflicting files; valid rule/agent frontmatter |
| Scope & Git hygiene | Pass / Fail | No untracked `__pycache__/`, no unrelated edits |

### Findings

| # | Location | Severity | Rule / Item | Finding & Evidence | Suggested Fix |
|---|---|---|---|---|---|
| 1 | `path/to/file:12` | Major | `effective-skills: Item 9` | ... | ... |

*(If zero findings, replace the table with: `No findings.`)*

### Benign / Verified Static Findings

*(Include only when `check_skill.py`, `check_py.py`, or `scan_risky_patterns.py` emitted candidate findings verified as benign in context.)*

- `<tool> <code/pattern>` (`file:line`): Explanation of why this match is benign.

### Unverified / Skipped

- With/without behavioral evaluation (`effective-skills: Item 45`): Unmeasured (static and qualitative review only, if applicable).
- Trigger-rate testing (`effective-skills: Item 11`): Unmeasured (if applicable).
- *(List any skipped perspectives, disk-dependent checks when `HEAD != headRefOid`, or uninstalled optional linters and why.)*
```

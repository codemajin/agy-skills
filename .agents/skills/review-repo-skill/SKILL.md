---
name: review-repo-skill
description: >
  Reviews changes in the agy-skills repository by dynamically routing review perspectives
  and automated checks based on touched files—covering Agent Skills (skills/ and
  .agents/skills/ via effective-skills), Python scripts and hooks (coding-principles,
  effective-python, naming-rule, secure-coding), test suites (test-design), CI workflows
  and configs (secure-coding supply-chain and manifest hygiene), and repo-internal agents,
  rules, shell scripts, and docs—producing a GitHub-PR-ready Markdown report. Use when
  reviewing a PR, checking a branch before merge, or auditing repository readiness in
  agy-skills. Does not author, edit, or slim down skills, or audit external repositories;
  use effective-skills instead.
---

# review-repo-skill

Standardized, change-driven review workflow for the `agy-skills` repository. Dynamically selects applicable perspective skills (`effective-skills`, `coding-principles`, `effective-python`, `naming-rule`, `secure-coding`, `test-design`) and automated checks based on the changed files, then emits a structured Markdown report suitable for GitHub PR comments.

## Scope & Lightweight Path

- **Full review** (default): Use for new skills, structural or frontmatter changes, Python script or hook edits, test additions, CI workflow/config updates, agent/rule changes, or PR reviews. Run Steps 1–5.
- **Lightweight review**: Use only for small typo or prose-only fixes that do not change frontmatter, file layout, code, tests, CI workflows, or configs. Run Step 1, Step 2, Step 4 (skipping sibling overlap), and Step 5; mark Step 3 (deep qualitative review) and sibling overlap as skipped in the report.

## Pitfalls

- **Static findings are candidates, not automatic failures**: Security documentation or linter scripts legitimately mention patterns flagged by `check_skill.py`, `check_py.py`, or `scan_risky_patterns.py`. Inspect every finding in context and list verified benign matches explicitly in the report.
- **Load perspective skills progressively**: Never load skills whose category was not triggered by the diff. Do not duplicate skill rules—read the triggered skill's `SKILL.md` or `references/` directly so rules stay in one place.
- **Do not edit unrelated sibling skills**: If description overlap is found with another skill in `skills/`, report the overlap and suggest wording boundaries rather than editing the unrelated skill.
- **Avoid polluting the workspace with `__pycache__/`**: Always pass `cfile="/tmp/check.pyc"` when running `py_compile` locally.
- **Public vs. internal rules differ**: `README.md` catalog sync and public-leak checks apply to `skills/<name>/`, not to repo-internal `.agents/skills/<name>/` or non-skill changes.

## Workflow

### 1. Discover Changed Files & Route Perspectives

Identify target path(s) from the user's request, or discover changed files on the current branch via Git:

```bash
BASE=$(git rev-parse --verify origin/main >/dev/null 2>&1 && echo origin/main || echo main)
git diff --name-only "$BASE...HEAD"
git status --short -uall
```

Read [references/perspective-routing.md](references/perspective-routing.md) and classify **all** changed files into active categories:

- **Skill Definitions & Docs** (`skills/<name>/**`, `.agents/skills/<name>/**` — classify each skill dir as `public` or `internal`)
- **Python Scripts & Hooks** (`skills/*/scripts/*.py`, `.agents/hooks/*.py`, other non-test `*.py`)
- **Test Suites** (`tests/**/*.py`, `.agents/hooks/tests/**/*.py`)
- **CI Workflows & Configs** (`.github/workflows/*.yml`, `pyproject.toml`, `mise.toml`, `package.json`, `plugin.json`, `.agents/hooks.json`, linter configs)
- **Repo-Internal Agents, Rules, Shell & Docs** (`.agents/agents/*.md`, `.agents/rules/*.md`, `.agents/AGENTS.md`, `*.sh`, `README.md`, `DEVELOPMENT.md`)

Do **not** fail or stop when no skill directory is touched—route the review using whichever categories are active. Ask the user (or stop without guessing in non-interactive runs) only when zero changed files exist and no explicit target path was provided.

**Done when**: Every changed file is classified, touched skill directories (if any) are marked `public`/`internal`, and the list of **Applied Perspectives** and applicable checks is confirmed.

### 2. Run Applicable Automated Checks

Execute only the automated checks triggered by the active categories using the exact commands and exit-code rules in [references/perspective-routing.md](references/perspective-routing.md):

- **Skill files**: `check_skill.py <target-dir> --target antigravity` (without `--min-severity`; flag CI-blocking `SK007`/`SK009`/`SK021`/`SK033` as **Blocker**), `agy plugin validate --strict`, `markdownlint-cli2`, `textlint`.
- **Python scripts, hooks & tests**: `py_compile` (`cfile="/tmp/check.pyc"`), `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`, `uv run pytest -v`, `skills/effective-python/scripts/check_py.py`, `skills/secure-coding/scripts/scan_risky_patterns.py`.
- **CI workflows & configs**: `actionlint`, JSON/manifest validation (`plugin.json`, `.agents/hooks.json`), and `agy plugin validate --strict` (when `plugin.json` or `.agents/` is touched).
- **Repo-internal agents, rules, shell & docs**: `agy plugin validate --strict`, `shellcheck` (`*.sh`), `markdownlint-cli2`, `textlint`.

Remember that `check_skill.py` and `check_py.py` exit with code `1` when reporting findings (not a crash; do not short-circuit subsequent commands with `&&`), whereas `scan_risky_patterns.py` always exits with code `0` even when hotspots are reported (always inspect stdout). Record any unavailable optional tool under **Unverified / Skipped**.

**Done when**: All applicable automated checks for active categories have executed and their raw outputs are captured.

### 3. Multi-Perspective Qualitative Review

Read only the `SKILL.md` and targeted `references/` of the perspectives activated in Step 1. When findings from multiple perspectives conflict, apply the 4-tier priority order in [references/perspective-routing.md](references/perspective-routing.md) (**CI/Plugin Validity & Security -> Correctness & Backward Compatibility -> Design & Maintainability -> Naming & Style Polish**).

When **Skill Definitions & Docs** is active, read `skills/effective-skills/references/review-checklist.md` first and load chapter references only when triggered:

| Trigger / Observation | Read |
|---|---|
| New skill, naming, frontmatter, description wording, or overlap questions | `skills/effective-skills/references/scope-and-discovery.md` |
| Long `SKILL.md`, workflow clarity, instruction tone, or template overrides | `skills/effective-skills/references/structure-and-instructions.md` |
| Bundled `scripts/` present or modified | `skills/effective-skills/references/scripts.md` |
| Body near 500 lines / ~5,000 tokens, large references, or listing budget concerns | `skills/effective-skills/references/performance.md` |
| Any `SK060`–`SK074` finding, external URLs, or side-effect commands | `skills/effective-skills/references/security.md` |
| Effectiveness claims or trigger-rate questions | `skills/effective-skills/references/evaluation.md` |
| Cross-platform notes, dated phrasing (`SK032`), or versioning | `skills/effective-skills/references/platforms-and-maintenance.md` |

For other active categories, inspect the changed files against their routed perspectives (`coding-principles`, `effective-python`, `naming-rule`, `secure-coding`, `test-design`, and Antigravity CLI constraints). Triage every static finding in context to separate real defects from verified benign matches.

**Done when**: Every active perspective is evaluated, conflicts are resolved by priority tier, and every static finding is either promoted to a finding or documented as benign.

### 4. Repository-Specific Checks (`agy-skills`)

Verify every repository-level requirement (mark skill-only checks `N/A` when no skill directory is touched):

1. **CI Blocking Rules (`.github/workflows/validate.yml`)**: Confirm zero unaddressed `SK007`, `SK009`, `SK021`, or `SK033` findings, valid `plugin.json` (`name` and `version` non-empty), clean `py_compile`, and passing `ruff`/`pyright`/`pytest` when Python files change.
2. **Sibling Description Overlap (`effective-skills: Item 5, Item 9`)**: *(Skill changes only; `N/A` otherwise)* Compare each touched skill's `name` and `description` against sibling `SKILL.md` frontmatters in `skills/` (or `.agents/skills/` for internal skills).
3. **`README.md` Catalog Sync**: *(Public `skills/` changes only; `N/A` otherwise)* Confirm the skill appears in the right category table in `README.md` with a working link and accurate summary, and that `## Included Skills (N)` matches the actual directory count in `skills/`.
4. **Separation Boundary & Antigravity CLI Constraints**:
   - Confirm public skills in `skills/` do not reference repo-internal files or directories (`.agents/`, `issues/`, `research/`), local absolute paths, or repo-only dev hooks.
   - Confirm no top-level `AGENTS.md`, `GEMINI.md`, `rules/`, `hooks.json`, `agents/`, or `mcp_config.json` exists at the repository root.
   - When `.agents/rules/*.md` or `.agents/agents/*.md` is touched, verify valid YAML frontmatter (`trigger` key in rules, one-level rule discovery, no `$ARGUMENTS` / `$N` / `${CLAUDE_SKILL_DIR}` in skills).
5. **Scope & Git Hygiene**: Confirm no untracked `__pycache__/` directories exist and no unrelated skills or files were modified outside the task or PR scope.

**Done when**: All five repository checks are recorded with pass/fail/N/A status.

### 5. Format the Review Report

Read [references/report-template.md](references/report-template.md) before writing the final output. Prioritize any explicit output format requested by the user; otherwise follow `references/report-template.md` verbatim so the report can be posted directly to a GitHub PR:

- List **Applied Perspectives** and active target categories explicitly.
- Classify every finding as **Blocker**, **Major**, **Minor**, or **Nit** using the severity mapping in `references/report-template.md`.
- Cite file path and line number, skill-attributed `Rule / Item` (for example `effective-skills: Item 9`, `secure-coding: CI/CD Supply Chain`, `test-design: Boundary Value`), concrete evidence, and an actionable fix.
- List all unmeasured or skipped checks explicitly under **Unverified / Skipped**.
- When Step 1 selects multiple unrelated skills, emit one section per skill or a unified multi-perspective report covering all active categories.

**Done when**: The verdict matches `references/report-template.md`, every finding cites location and skill-attributed rule/item with a concrete fix, and all applied perspectives and unverified/skipped checks are listed.

---
name: review-repo-skill
description: >
  Reviews Agent Skills in the agy-skills repository (skills/ and .agents/skills/) against
  skills/effective-skills/ criteria, CI blocking rules, README.md catalog sync, plugin.json
  consistency, and sibling description overlap, producing a GitHub-PR-ready Markdown report.
  Use when reviewing a skill pull request, checking a new or edited skill before merge, or
  auditing repository readiness in agy-skills. Does not author, edit, or slim down skills,
  or audit external third-party skills; use effective-skills instead.
---

# review-repo-skill

Standardized review workflow for Agent Skills inside the `agy-skills` repository. Builds directly on `skills/effective-skills/` (48 items, `check_skill.py`, and `skills/effective-skills/references/review-checklist.md`) as the single source of truth, adding `agy-skills`-specific repository checks and a structured Markdown report format suitable for GitHub PR comments.

## Scope & Lightweight Path

- **Full review** (default): Use for new skills, structural changes, frontmatter/description edits, script additions, or PR reviews. Run Steps 1–5.
- **Lightweight review**: Use for small typo or prose-only fixes that do not change frontmatter, file layout, or scripts. Run Step 1, Step 2, Step 4 (skipping item 2, sibling overlap), and Step 5; mark Step 3 (deep qualitative review) and sibling overlap as skipped in the report.

## Pitfalls

- **Static findings are candidates, not automatic failures**: Security documentation or linter scripts legitimately mention patterns flagged by `check_skill.py`. Inspect every finding in context and list verified benign matches explicitly in the report.
- **Do not duplicate `effective-skills` rules**: Read `skills/effective-skills/references/review-checklist.md` and relevant chapter references directly so rule updates stay in one place.
- **Do not edit unrelated sibling skills**: If description overlap is found with another skill in `skills/`, report the overlap and suggest wording boundaries rather than editing the unrelated skill.
- **Avoid polluting `skills/` with `__pycache__/`**: Always pass `cfile="/tmp/check.pyc"` when running `py_compile` locally.
- **Public vs. internal rules differ**: `README.md` catalog sync and public-leak checks apply to `skills/<name>/`, not to repo-internal `.agents/skills/<name>/`.

## Workflow

### 1. Select Target Skill(s)

Identify which skill directory to review from the user's request (for example `skills/<name>` or `.agents/skills/<name>`). If the user asks to review the current branch or PR without naming a directory, discover changed skills via Git:

```bash
BASE=$(git rev-parse --verify origin/main >/dev/null 2>&1 && echo origin/main || echo main)
git diff --name-only "$BASE...HEAD"
git status --short -uall
```

Extract unique touched directories under `skills/<name>/` and `.agents/skills/<name>/`. If no skill directory is found or the target is ambiguous, ask the user via `ask_question` (or, in non-interactive/subagent runs, report the ambiguity with any candidate paths and stop without guessing). Classify each target as **public** (`skills/`) or **internal** (`.agents/skills/`).

**Done when**: Every target directory path and its public/internal classification are confirmed.

### 2. Run Automated Static Checks

Run the repository's required checks against each target skill:

```bash
python3 skills/effective-skills/scripts/check_skill.py <target-dir> --target antigravity
agy plugin validate --strict
```

- Run `check_skill.py` without `--min-severity` so `low` findings are visible alongside `medium`/`high`/`critical`. Note that `check_skill.py` exits with code `1` whenever any finding (including `low` or benign candidates) is reported, and `2` on CLI or path errors—do not treat exit code `1` as a command crash or short-circuit subsequent commands with `&&`.
- Flag any CI-blocking code from `.github/workflows/validate.yml` (`SK007`, `SK009`, `SK021`, `SK033`) as a **Blocker**.
- Confirm `agy plugin validate --strict` passes and keeps `rules 0`, `hooks 0`, and `agents 0` unless plugin-distributed components were intentionally introduced. If `agy` is not installed in the current environment, record it as `Skipped` under **Unverified / Skipped** rather than failing.
- For every `*.py` file anywhere inside `<target-dir>`, run syntax validation without creating `__pycache__/`:

```bash
python3 -c 'import pathlib, py_compile; [py_compile.compile(str(p), cfile="/tmp/check.pyc", doraise=True) for p in sorted(pathlib.Path("<target-dir>").rglob("*.py"))]'
```

- When available locally (`./node_modules/.bin/`, `./.venv/bin/`, or `PATH`), run `markdownlint-cli2` and `textlint` on target `*.md` files, `ruff` and `pyright` on target `*.py` files, and `shellcheck` on target `*.sh` files. Record any unavailable linter under `Unverified / Skipped`.

**Done when**: All applicable static checks have executed and their raw outputs are captured.

### 3. Qualitative Review via `skills/effective-skills/`

Read `skills/effective-skills/references/review-checklist.md` first, then inspect the target skill's `SKILL.md` and changed files. Use progressive disclosure—read additional references under `skills/effective-skills/references/` only when triggered by the target skill's content or static findings:

| Trigger / Observation | Read |
|---|---|
| New skill, naming, frontmatter, description wording, or overlap questions | `skills/effective-skills/references/scope-and-discovery.md` |
| Long `SKILL.md`, workflow clarity, instruction tone, or template overrides | `skills/effective-skills/references/structure-and-instructions.md` |
| Bundled `scripts/` present or modified | `skills/effective-skills/references/scripts.md` |
| Body near 500 lines / ~5,000 tokens, large references, or listing budget concerns | `skills/effective-skills/references/performance.md` |
| Any `SK060`–`SK074` finding, external URLs, or side-effect commands | `skills/effective-skills/references/security.md` |
| Effectiveness claims or trigger-rate questions | `skills/effective-skills/references/evaluation.md` |
| Cross-platform notes, dated phrasing (`SK032`), or versioning | `skills/effective-skills/references/platforms-and-maintenance.md` |

Cite each qualitative finding with its `Item N` from `skills/effective-skills/SKILL.md` and inspect every `check_skill.py` finding in context to separate real defects from benign matches.

**Done when**: All relevant checklist sections are evaluated and every static finding is either promoted to a finding or documented as benign.

### 4. Repository-Specific Checks (`agy-skills`)

Verify every repository-level requirement:

1. **CI Blocking Rules (`.github/workflows/validate.yml`)**: Confirm zero unaddressed `SK007`, `SK009`, `SK021`, or `SK033` findings, valid `plugin.json` (`name` and `version` non-empty), and clean `py_compile` across `skills/**/*.py`.
2. **Sibling Description Overlap (`Item 5`, `Item 9`)**: Compare the target skill's `name` and `description` against all sibling `SKILL.md` frontmatters in `skills/` (and `.agents/skills/` for internal skills). Flag competing trigger phrasing or missing adjacent exclusions.
3. **`README.md` Catalog Sync (public `skills/` only)**: Confirm the skill appears in the right category table in `README.md` with a working link and accurate summary, and that the `## Included Skills (N)` heading matches the actual number of skill directories in `skills/`.
4. **Separation Boundary & Leak Check**:
   - Confirm public skills in `skills/` do not reference repo-internal files or directories (`.agents/`, `issues/`, `research/`), local absolute paths, or repo-only dev hooks.
   - Confirm no top-level `AGENTS.md`, `GEMINI.md`, `rules/`, `hooks.json`, `agents/`, or `mcp_config.json` exists at the repository root (which would leak into the distributed plugin or fail `--strict`).
5. **Scope & Git Hygiene**: Confirm no untracked `__pycache__/` directories exist under `skills/` and no unrelated skills were changed outside the task or PR scope.

**Done when**: All five repository checks are recorded with pass/fail/N/A status.

### 5. Format the Review Report

Read `references/report-template.md` before writing the final output. Prioritize any explicit output format requested by the user; otherwise follow `references/report-template.md` verbatim so the report can be posted directly to a GitHub PR:

- Classify every finding as **Blocker**, **Major**, **Minor**, or **Nit** using the mapping in `references/report-template.md`.
- Cite file path and line number, `Item N` (and `SKxxx` or `Repo` rule where applicable), concrete evidence, and an actionable fix.
- List all unmeasured or skipped checks explicitly under **Unverified / Skipped** (such as with/without evaluation, trigger-rate testing, or uninstalled optional linters).
- When Step 1 selects multiple skills, emit one report section per skill (optionally preceded by a brief combined summary).

**Done when**: The verdict matches the rules in `references/report-template.md`, every finding cites location and rule/item with a concrete fix, and all unverified or skipped checks are listed.

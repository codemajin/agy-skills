# Change-to-Perspective Routing, Subagents & Checks

Use this reference during `review-repo-skill` reviews to map changed files in `agy-skills` to active categories, parallel `pr-perspective-reviewer` subagents, safety-gated automated checks, conflict-resolution rules, and citation format.

## Table of Contents

- [Change-to-Perspective Routing Matrix](#change-to-perspective-routing-matrix)
- [Per-Perspective Subagent Dispatch Matrix](#per-perspective-subagent-dispatch-matrix)
- [Subagent Prompt & Candidate Output Contract](#subagent-prompt--candidate-output-contract)
- [Conflict Resolution Priority](#conflict-resolution-priority)
- [Safety-Gated Automated Checks per Category](#safety-gated-automated-checks-per-category)
- [Skill-Attributed Rule / Item Citations](#skill-attributed-rule--item-citations)

## Change-to-Perspective Routing Matrix

Classify every touched file (from `git diff`, `git status`, or PR `files[].path`) against all matching rows. A single PR or file can activate multiple categories (for example, editing `skills/foo/scripts/bar.py` activates both **Skill Definitions & Docs** and **Python Scripts & Hooks**).

| Category | Path Patterns | Active Perspective Subagents | Automated Checks (Safety-Gated) |
|---|---|---|---|
| **Skill Definitions & Docs** | `skills/<name>/**`, `.agents/skills/<name>/**` | `effective-skills` (+ `security-pass` on `full` reviews) | `check_skill.py --target antigravity`, `agy plugin validate --strict`, `markdownlint-cli2`, `textlint` |
| **Python Scripts & Hooks** | `skills/*/scripts/*.py`, `.agents/hooks/*.py`, other `*.py` outside tests | `effective-python`, `coding-principles`, `naming-rule`, `security-pass` (with `secure-coding`) | `py_compile` (`cfile="/tmp/check.pyc"`), `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`, `check_py.py`, `scan_risky_patterns.py`, `uv run pytest -v` |
| **Test Suites** | `tests/**/*.py`, `.agents/hooks/tests/**/*.py` | `test-design` + Python perspectives (`effective-python`, `coding-principles`, `naming-rule`, `security-pass`) | `uv run pytest -v` + Python static checks (`py_compile`, `ruff`, `pyright`, `check_py.py`, `scan_risky_patterns.py`) |
| **CI Workflows & Configs** | `.github/workflows/*.yml`, `pyproject.toml`, `mise.toml`, `package.json`, `plugin.json`, `.agents/hooks.json`, `.markdownlint-cli2.jsonc`, `.textlintrc.json` | `security-pass` (with `secure-coding` `supply-chain-and-ci.md`) + coordinator repo/manifest hygiene | `actionlint` (workflows), JSON/manifest validation (`plugin.json`, `.agents/hooks.json`), `agy plugin validate --strict` (when `plugin.json` or `.agents/` touched) |
| **Repo-Internal Agents, Rules, Shell & Docs** | `.agents/agents/*.md`, `.agents/rules/*.md`, `.agents/AGENTS.md`, `*.sh`, `README.md`, `DEVELOPMENT.md` | `security-pass` (on `full` reviews) + coordinator Antigravity CLI & separation-boundary checks | `agy plugin validate --strict`, `shellcheck` (`*.sh`), `markdownlint-cli2`, `textlint` (`*.md`) |
| **Other Files (Fallback)** | Any remaining changed file not matched above | `security-pass` (with `secure-coding` when handling untrusted input, secrets, or execution) | Applicable linters if available; otherwise note under `Coverage -> Checks not run` |

## Per-Perspective Subagent Dispatch Matrix

In `full` reviews, invoke `.agents/agents/pr-perspective-reviewer.md` (`TypeName: "pr-perspective-reviewer"`) in parallel—**one subagent instance per active perspective**—so each perspective inspects the diff in an isolated context without dilution or anchoring (`effective-reviews: Item 35`). Deduplicate perspectives across categories (for example, if both **Python Scripts & Hooks** and **Test Suites** are active, spawn `effective-python` once covering all touched `.py` files).

| Perspective Key | Subagent `Role` | Trigger Condition | Entry References Loaded by Subagent | Target File Subset |
|---|---|---|---|---|
| `effective-skills` | `Effective-Skills Perspective Reviewer` | Skill Definitions & Docs active | `skills/effective-skills/references/review-checklist.md` + triggered chapter references (`scope-and-discovery.md`, `structure-and-instructions.md`, `scripts.md`, `performance.md`, `security.md`, `evaluation.md`, `platforms-and-maintenance.md`) | Touched files under `skills/<name>/**` and `.agents/skills/<name>/**` |
| `effective-python` | `Effective-Python Perspective Reviewer` | Python Scripts & Hooks or Test Suites active | `skills/effective-python/references/review-checklist.md` + targeted chapters (`errors-and-robustness.md`, `security.md`, `testing-and-debugging.md`) | Touched `*.py` files |
| `coding-principles` | `Coding-Principles Perspective Reviewer` | Python Scripts & Hooks or Test Suites active | `skills/coding-principles/SKILL.md` (KISS/YAGNI -> DRY -> SRP -> OCP/LSP/ISP/DIP -> CQS) | Touched `*.py` files |
| `naming-rule` | `Naming-Rule Perspective Reviewer` | Python Scripts & Hooks or Test Suites active | `skills/naming-rule/references/review-checklist.md` (+ `references/case-and-acronyms.md` when triggered) | Touched `*.py` files |
| `test-design` | `Test-Design Perspective Reviewer` | Test Suites active | `skills/test-design/SKILL.md` + `references/unit-test.md` (or `integration-test.md`) | Touched test files + corresponding tested modules |
| `security-pass` | `Independent Security Pass Reviewer` | **Always active on `full` reviews** (`effective-reviews: Item 21`) | `skills/effective-reviews/references/security-pass.md` (+ `skills/secure-coding/references/review-checklist.md`, `supply-chain-and-ci.md`, or `injection-and-input.md` when Python, CI/configs, or untrusted input are touched) | Entire PR diff (checking removed defenses, invisible/bidi Unicode, CI, dependencies, and attack surfaces) |

- **Coordinator-owned checks**: Diff acquisition, `scan_diff.py`, Safety-Gate-permitted automated checks, the 5 `agy-skills` repository-specific checks, claim verification, and centralized candidate falsification/verification (`Items 27–32`) remain with the coordinator.
- **Lightweight reviews**: Skip per-perspective subagent dispatch for small prose/typo-only diffs and record skipped perspectives under `Coverage`.
- **Sequential fallback**: If `invoke_subagent` is unavailable in the runtime, execute each active row sequentially as an isolated read-only pass (loading only that row's entry references during its pass), record `Subagent execution: fallback-sequential` in the report header, and note the fallback reason under `Coverage -> Skipped / Skimmed`.

## Subagent Prompt & Candidate Output Contract

When invoking `pr-perspective-reviewer` via `invoke_subagent`, include these fields in `Prompt`:

1. **Assigned Perspective**: Exact perspective key from the table above.
2. **Perspective Entry References**: Exact `SKILL.md` / `references/` path(s) to load.
3. **Target Scope**: Base/head SHAs, path to `$WORK/pr.diff` (or git/PR diff reference), and the relevant changed file subset.
4. **Author Trust Level & Workspace State**: `Self` / `Team` / `External` and whether `HEAD == headRefOid`.
5. **Context Summary**: One-sentence purpose, relevant `scan_diff.py` signals for those files, and base-branch convention notes (`Item 38`). Never pass another perspective's findings (`Item 35`).

Each subagent returns only **candidate discovery** results (never a final PR verdict):
- Files read (including out-of-diff callers inspected) and files skipped/skimmed
- Candidate findings (`Location`, `Provisional Severity`, `Handling`, `Rule / Item`, `Failure Scenario & Evidence`, `Confidence`)
- Questions (uncertain reachability or intent)
- Pre-existing candidates (outside change scope)
- Benign / checked patterns

## Conflict Resolution Priority

When multiple perspectives apply to the same file and produce competing recommendations, resolve conflicts in this order (higher tier wins):

1. **CI / Plugin Validity & Security** (`effective-reviews` security pass, `secure-coding`, CI blocking rules `SK007`/`SK009`/`SK021`/`SK033`, `skills/` vs. `.agents/` separation boundary, `agy plugin validate --strict`)
2. **Correctness & Backward Compatibility** (`effective-reviews` correctness, `effective-skills`, `effective-python`, `test-design`)
3. **Design & Maintainability** (`coding-principles`)
4. **Naming & Style Polish** (`naming-rule`, formatting/prose linters)

## Safety-Gated Automated Checks per Category

### Safety Gate Rules

- **Always safe (read-only diff text)**: `python3 skills/effective-reviews/scripts/scan_diff.py "$WORK/pr.diff"` (reads diff text only, stdlib-only, never executes repository code). For `External` PRs—or whenever `HEAD == headRefOid` and the PR modifies `skills/effective-reviews/scripts/scan_diff.py` or `.agents/skills/review-repo-skill/**`—invoke `scan_diff.py` from the trusted base commit (`git show <base_sha>:skills/effective-reviews/scripts/scan_diff.py | python3 - "$WORK/pr.diff"`) and read base-branch review-tooling files via `git show <base_sha>:<path>` (`effective-reviews: Item 38, Item 39`).
- **Requires `Self` or `Team` trust AND `HEAD == headRefOid`**: All workspace-executing checks below (`check_skill.py`, `agy plugin validate`, `py_compile`, `ruff`, `pyright`, `pytest`, `check_py.py`, `scan_risky_patterns.py`, `actionlint`, `markdownlint-cli2`, `textlint`, `shellcheck`). Never run these on `External` PRs (`effective-reviews: Item 39`); record them under `Coverage -> Checks not run`.
- Record any unavailable optional tool under `Coverage -> Checks not run` rather than failing the review.

### Exit-Code Semantics

- `scan_diff.py` exits `0` on valid diff input (regardless of signals) and `2` on input/CLI errors.
- `check_skill.py` and `check_py.py` exit with code `1` whenever any candidate finding (including `low` or benign matches) is reported, and `2` on CLI/path errors. Do **not** treat exit code `1` as a command crash or short-circuit subsequent commands with `&&`.
- `scan_risky_patterns.py` always exits with code `0` even when hotspots are reported (and `2` on CLI usage errors), so always inspect its stdout.
- Always pass `cfile="/tmp/check.pyc"` to `py_compile.compile` to avoid leaving untracked `__pycache__/` directories in the workspace.

### Commands by Category

- **All Diffs (Always Safe, Read-Only)**:
  ```bash
  # Self/Team (when scan_diff.py is trusted):
  python3 skills/effective-reviews/scripts/scan_diff.py "$WORK/pr.diff"
  # External PRs (or when HEAD == headRefOid and the PR modifies scan_diff.py):
  git show <base_sha>:skills/effective-reviews/scripts/scan_diff.py | python3 - "$WORK/pr.diff"
  ```
- **Skill Definitions & Docs**:
  ```bash
  python3 skills/effective-skills/scripts/check_skill.py <target-dir> --target antigravity
  agy plugin validate --strict
  ./node_modules/.bin/markdownlint-cli2 <touched-md-files...>
  ./node_modules/.bin/textlint <touched-md-files...>
  ```
- **Python Scripts, Hooks & Test Suites**:
  ```bash
  python3 -c 'import py_compile, sys; [py_compile.compile(p, cfile="/tmp/check.pyc", doraise=True) for p in sys.argv[1:]]' <touched-py-files...>
  uv run ruff check <touched-py-files...>
  uv run ruff format --check <touched-py-files...>
  uv run pyright
  uv run pytest -v
  python3 skills/effective-python/scripts/check_py.py <touched-py-files...>
  python3 skills/secure-coding/scripts/scan_risky_patterns.py <touched-py-files...>
  ```
- **CI Workflows & Configs**:
  ```bash
  actionlint <touched-workflow-yml-files...>
  python3 -c 'import json; d=json.load(open("plugin.json", encoding="utf-8")); assert d.get("name") and d.get("version")'
  python3 -c 'import json; json.load(open(".agents/hooks.json", encoding="utf-8"))'
  agy plugin validate --strict
  ```
- **Repo-Internal Agents, Rules, Shell & Docs**:
  ```bash
  agy plugin validate --strict
  shellcheck <touched-sh-files...>
  ./node_modules/.bin/markdownlint-cli2 <touched-md-files...>
  ./node_modules/.bin/textlint <touched-md-files...>
  ```

## Skill-Attributed Rule / Item Citations

Prefix every finding's `Rule / Item` field with its source skill or repository rule so readers know which perspective raised it:

| Source | Citation Format | Examples |
|---|---|---|
| `effective-reviews` | `effective-reviews: Item N` | `effective-reviews: Item 21`, `effective-reviews: Item 37` |
| `effective-skills` | `effective-skills: Item N` or `effective-skills: SKxxx` | `effective-skills: Item 9`, `effective-skills: SK021` |
| `coding-principles` | `coding-principles: <Principle>` | `coding-principles: SRP`, `coding-principles: KISS/YAGNI` |
| `effective-python` | `effective-python: Item N` or `effective-python: PYxxx` | `effective-python: Item 34`, `effective-python: PY012` |
| `naming-rule` | `naming-rule: <Convention/Principle>` | `naming-rule: PEP 8`, `naming-rule: Role Over Type` |
| `secure-coding` | `secure-coding: <Topic/CWE>` | `secure-coding: CI/CD Supply Chain`, `secure-coding: CWE-78` |
| `test-design` | `test-design: <Perspective>` | `test-design: Boundary Value`, `test-design: Regression Coverage` |
| Repository rules | `Repo: <Check Name>` | `Repo: Separation Boundary`, `Repo: README Sync`, `Repo: Antigravity CLI` |

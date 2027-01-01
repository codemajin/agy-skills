# Change-to-Perspective Routing & Checks

Use this reference during `review-repo-skill` reviews to map changed files in `agy-skills` to the applicable perspective skills, automated checks, conflict-resolution rules, and citation format.

## Table of Contents

- [Change-to-Perspective Routing Matrix](#change-to-perspective-routing-matrix)
- [Progressive Disclosure & Context Budget](#progressive-disclosure--context-budget)
- [Conflict Resolution Priority](#conflict-resolution-priority)
- [Automated Checks per Category](#automated-checks-per-category)
- [Skill-Attributed Rule / Item Citations](#skill-attributed-rule--item-citations)

## Change-to-Perspective Routing Matrix

Classify every touched file (from `git diff`, `git status`, or PR `files[].path`) against all matching rows. A single PR or file can activate multiple categories (for example, editing `skills/foo/scripts/bar.py` activates both **Skill Definitions & Docs** and **Python Scripts & Hooks**).

| Category | Path Patterns | Perspective Skills & References | Automated Checks |
|---|---|---|---|
| **Skill Definitions & Docs** | `skills/<name>/**`, `.agents/skills/<name>/**` | `skills/effective-skills` (`references/review-checklist.md` + triggered chapters) + repo checks | `check_skill.py --target antigravity`, `agy plugin validate --strict`, `markdownlint-cli2`, `textlint` |
| **Python Scripts & Hooks** | `skills/*/scripts/*.py`, `.agents/hooks/*.py`, other `*.py` outside tests | `skills/coding-principles`, `skills/effective-python`, `skills/naming-rule`, `skills/secure-coding` | `py_compile` (`cfile="/tmp/check.pyc"`), `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`, `check_py.py`, `scan_risky_patterns.py`, `uv run pytest -v` |
| **Test Suites** | `tests/**/*.py`, `.agents/hooks/tests/**/*.py` | `skills/test-design` + Python quality perspectives (`coding-principles`, `effective-python`, `naming-rule`, `secure-coding`) | `uv run pytest -v` + Python static checks (`py_compile`, `ruff`, `pyright`, `check_py.py`, `scan_risky_patterns.py`) |
| **CI Workflows & Configs** | `.github/workflows/*.yml`, `pyproject.toml`, `mise.toml`, `package.json`, `plugin.json`, `.agents/hooks.json`, `.markdownlint-cli2.jsonc`, `.textlintrc.json` | `skills/secure-coding` (`references/supply-chain-and-ci.md`) + repo/manifest hygiene | `actionlint` (workflows), JSON/manifest validation (`plugin.json`, `.agents/hooks.json`), `agy plugin validate --strict` (when `plugin.json` or `.agents/` touched) |
| **Repo-Internal Agents, Rules, Shell & Docs** | `.agents/agents/*.md`, `.agents/rules/*.md`, `.agents/AGENTS.md`, `*.sh`, `README.md`, `DEVELOPMENT.md` | Antigravity CLI constraints, `skills/` vs. `.agents/` separation boundary, link/catalog consistency | `agy plugin validate --strict`, `shellcheck` (`*.sh`), `markdownlint-cli2`, `textlint` (`*.md`) |
| **Other Files (Fallback)** | Any remaining changed file not matched above | Diff hygiene + `skills/secure-coding` Mandatory Rules when handling untrusted input, secrets, or execution | Applicable linters if available; otherwise note under `Unverified / Skipped` |

## Progressive Disclosure & Context Budget

To avoid bloating the review context, **load only the perspectives triggered by the actual diff**:

1. Never read `SKILL.md` or `references/` for skills whose category was not triggered.
2. Start from the triggered skill's `SKILL.md` or `references/review-checklist.md`, then read deeper chapter references only when a concrete observation or static finding warrants it:
   - `skills/effective-skills`: start with `references/review-checklist.md` (see chapter trigger table in `SKILL.md`).
   - `skills/effective-python`: start with `references/review-checklist.md` (or targeted chapter references such as `errors-and-robustness.md`, `security.md`, `testing-and-debugging.md`).
   - `skills/coding-principles`: read `SKILL.md` priority tiers (KISS/YAGNI -> DRY -> SRP -> OCP/LSP/ISP/DIP -> CQS).
   - `skills/naming-rule`: start with `references/review-checklist.md` (and `references/case-and-acronyms.md` when casing/acronym questions arise).
   - `skills/secure-coding`: start with `references/review-checklist.md`; read `references/supply-chain-and-ci.md` for CI/workflow/dependency diffs and `references/injection-and-input.md` for subprocess/path/parsing diffs.
   - `skills/test-design`: read `SKILL.md` and `references/unit-test.md` (or `references/integration-test.md` when integration boundaries are tested) to check equivalence partitioning, boundary values, edge cases, regression coverage, and assertion quality.
3. For **lightweight** reviews (prose/typo-only edits that do not change frontmatter, code, tests, CI workflows, configs, or file layout), skip deep qualitative checklist passes and document them under `Unverified / Skipped`.

## Conflict Resolution Priority

When multiple perspectives apply to the same file and produce competing recommendations, resolve conflicts in this order (higher tier wins):

1. **CI / Plugin Validity & Security** (`secure-coding`, CI blocking rules `SK007`/`SK009`/`SK021`/`SK033`, `skills/` vs. `.agents/` separation boundary, `agy plugin validate --strict`)
2. **Correctness & Backward Compatibility** (`effective-skills`, `effective-python`, `test-design`)
3. **Design & Maintainability** (`coding-principles`)
4. **Naming & Style Polish** (`naming-rule`, formatting/prose linters)

## Automated Checks per Category

Run only the checks for active categories. Record any unavailable optional tool under **Unverified / Skipped** rather than failing the review.

### Exit-Code Semantics

- `check_skill.py` and `check_py.py` exit with code `1` whenever any candidate finding (including `low` or benign matches) is reported, and `2` on CLI/path errors. Do **not** treat exit code `1` as a command crash or short-circuit subsequent commands with `&&`. `scan_risky_patterns.py` always exits with code `0` even when hotspots are reported (and `2` on CLI usage errors), so always inspect its stdout.
- Always pass `cfile="/tmp/check.pyc"` to `py_compile.compile` to avoid leaving untracked `__pycache__/` directories in the workspace.

### Commands by Category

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

Prefix every finding's `Rule / Item` column with its source skill or repository rule so readers know which perspective raised it:

| Source | Citation Format | Examples |
|---|---|---|
| `effective-skills` | `effective-skills: Item N` or `effective-skills: SKxxx` | `effective-skills: Item 9`, `effective-skills: SK021` |
| `coding-principles` | `coding-principles: <Principle>` | `coding-principles: SRP`, `coding-principles: KISS/YAGNI` |
| `effective-python` | `effective-python: Item N` or `effective-python: PYxxx` | `effective-python: Item 34`, `effective-python: PY012` |
| `naming-rule` | `naming-rule: <Convention/Principle>` | `naming-rule: PEP 8`, `naming-rule: Role Over Type` |
| `secure-coding` | `secure-coding: <Topic/CWE>` | `secure-coding: CI/CD Supply Chain`, `secure-coding: CWE-78` |
| `test-design` | `test-design: <Perspective>` | `test-design: Boundary Value`, `test-design: Regression Coverage` |
| Repository rules | `Repo: <Check Name>` | `Repo: Separation Boundary`, `Repo: README Sync`, `Repo: Antigravity CLI` |

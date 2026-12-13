# AGENTS.md

Repository harness for `agy-skills` — an Antigravity CLI plugin bundling public Agent Skills under `skills/`.

## Repository Layout

- `plugin.json` — Plugin manifest (`name`, `version`, metadata).
- `skills/<skill-name>/` — **Distributed plugin skills** shipped to end users via `agy plugin install`.
- `.agents/` — **Repository-internal customizations** (`AGENTS.md`, `rules/`, `skills/`, `agents/`, `hooks.json`) used only while developing this repository.
- `.github/` — CI workflows (`workflows/validate.yml`) and Dependabot config.
- `README.md` — Public plugin documentation and skill catalog.

Local directories `issues/` and `research/` are gitignored; do not commit them or reference them from tracked files.

## Separation Boundary (`skills/` vs. `.agents/`)

- Put anything intended for end users of the plugin under `skills/`.
- Put repo-maintenance tooling, review rules, internal skills, subagents, and hooks under `.agents/`.
- **Do not** create top-level `AGENTS.md`, `GEMINI.md`, `rules/`, `hooks.json`, `agents/`, or `mcp_config.json` at the repo root:
  - Top-level `rules/`, `hooks.json`, `agents/`, and `mcp_config.json` are bundled into the distributed plugin.
  - Top-level `AGENTS.md` / `GEMINI.md` triggers a `never loaded` warning in `agy plugin validate --strict` because the repo root is a plugin directory (`plugin.json`). Keeping this file at `.agents/AGENTS.md` keeps it repo-internal, auto-loaded by Antigravity CLI, and clean under `--strict`.

## Antigravity CLI Constraints

- `SKILL.md` frontmatter supports **only** `name` and `description`. Do not use Claude Code-specific keys (`allowed-tools`, `disable-model-invocation`, `context`, `model`, `paths`).
- Antigravity does **not** expand `$ARGUMENTS`, `$0`, `$1`, or `${CLAUDE_SKILL_DIR}` in `SKILL.md`; describe parameters in plain text.
- `.agents/rules/*.md` files **must** include a YAML frontmatter `trigger` key (`always_on`, `model_decision`, or `glob` with `globs`), or they are silently ignored. Rule discovery is one level deep (no subdirectories).

## Required Verification

Run local Antigravity plugin validation and the checks matching `.github/workflows/validate.yml` before finishing changes:

1. **Plugin validation** (always run when changing `plugin.json`, `skills/`, or `.agents/`):
   ```bash
   agy plugin validate --strict
   ```
   Confirm `rules 0` / `hooks 0` / `agents 0` remain unchanged unless plugin-distributed components were intentionally added.

2. **Skill linter** (for each added or modified skill under `skills/`):
   ```bash
   python3 skills/effective-skills/scripts/check_skill.py skills/<skill-name> --target antigravity
   ```
   CI blocks on `SK007` (description length exceeded), `SK009` (unsupported frontmatter key), `SK021` (broken reference), and `SK033` (unsupported `$ARGUMENTS` / `$N` / `${CLAUDE_SKILL_DIR}`).

3. **Python script syntax** (when adding or editing `skills/**/*.py`):
   ```bash
   python3 -c 'import py_compile; py_compile.compile("skills/<skill-name>/scripts/<script>.py", cfile="/tmp/check.pyc", doraise=True)'
   ```
   (Passing `cfile="/tmp/check.pyc"` avoids leaving untracked `__pycache__/` directories under `skills/`.)

4. **Manifest & README sync**:
   - Ensure `plugin.json` is valid JSON with non-empty `name` and `version`.
   - When adding, removing, or renaming a public skill, update the catalog table and skill count in `README.md`.

## Git, Branching & PR Conventions

- Work on a dedicated branch off `main` (e.g., `feat/...`, `fix/...`, `chore/...`, `docs/...`); do not commit directly to `main`.
- Write commit messages in English following Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`).
- Keep PRs scoped to a single issue or concern; do not edit unrelated skills under `skills/`.

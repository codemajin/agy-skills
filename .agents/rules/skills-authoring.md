---
trigger: glob
globs: "skills/**"
description: "Authoring conventions, Antigravity CLI constraints, and verification checklist for public skills under skills/."
---

# Public Skill Authoring Conventions (`skills/**`)

- Consult `skills/effective-skills/SKILL.md` when authoring a new skill or performing a structural review.
- **Frontmatter**: Include only `name` (lowercase, hyphenated, matching the skill directory name) and `description` (<= 1,024 chars (`SK007`), stating what the skill does and when to use it). Never add unsupported keys (`SK009`).
- **Structure & References**: Keep `SKILL.md` concise (ceiling: 500 lines). Place bulky detail in one-hop `references/` files and verify every relative link resolves (`SK021`).
- **No Variable Substitution**: Do not use `$ARGUMENTS`, `$0`, `$1`, or `${CLAUDE_SKILL_DIR}` (`SK033`).
- **Bundled Scripts (`scripts/*.py`)**: Keep scripts non-interactive with `--help` and clear exit codes; verify syntax with `py_compile` using `cfile="/tmp/check.pyc"` (see `.agents/AGENTS.md`) to avoid creating `__pycache__/` under `skills/`.
- **Verification**: Run `python3 skills/effective-skills/scripts/check_skill.py skills/<skill-name> --target antigravity` and `agy plugin validate --strict` after edits.
- **Versioning**: Bump `plugin.json` `version` in the same PR according to `.agents/rules/versioning.md` (SemVer 2.0.0: `MAJOR` for removing/renaming a skill or breaking script CLI contracts, `MINOR` for new skills or backward-compatible additions, `PATCH` for bug fixes or non-breaking doc/lint refinements).
- **Catalog Sync**: If adding, removing, or renaming a skill, update the skill table and count in `README.md`.
- **Scope Discipline**: Do not modify unrelated skills outside the current task.

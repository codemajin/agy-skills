## Summary / Motivation

<!-- Explain what this PR changes and why it is needed. -->

## Key Changes

<!-- List the main changes made in this PR. -->

## Related Issue(s)

<!-- Link related issues (e.g., Closes #123, Refs #456). -->
Closes #

## Verification & Results

<!-- Record the commands executed and their observed outcomes. -->
- `agy plugin validate --strict`:
- `python3 skills/effective-skills/scripts/check_skill.py skills/<skill-name> --target antigravity`: *(if applicable)*
- Python `py_compile` check on modified `skills/**/*.py`: *(if applicable)*

## Checklist

- [ ] `agy plugin validate --strict` passes (`rules 0` / `hooks 0` / `agents 0` unchanged unless intentionally adding plugin-distributed components)
- [ ] Modified/added public skills pass `python3 skills/effective-skills/scripts/check_skill.py skills/<skill-name> --target antigravity` with no blocking findings (`SK007`, `SK009`, `SK021`, `SK033`) *(or N/A)*
- [ ] Modified/added Python scripts under `skills/**/*.py` compile cleanly with `py_compile` without leaving `__pycache__/` *(or N/A)*
- [ ] `plugin.json` is valid JSON (`name`, `version` non-empty), `version` is bumped per SemVer 2.0.0 (`.agents/rules/versioning.md`) if distributed plugin files (`skills/`, `plugin.json`) changed, and `README.md` catalog table/count is updated *(if applicable)*
- [ ] Repository separation boundary is respected (`skills/` for distributed public skills; `.agents/` for repo-internal tooling; no unintended top-level `AGENTS.md`, `GEMINI.md`, `rules/`, `hooks.json`, `agents/`, or `mcp_config.json`)
- [ ] Changes are scoped to a single issue/concern without modifying unrelated skills
- [ ] No secrets, credentials, or local-only files (`issues/`, `research/`) are committed

## Notes for Reviewers (Optional)

<!-- Call out trade-offs, open questions, or specific areas to focus on during review. -->

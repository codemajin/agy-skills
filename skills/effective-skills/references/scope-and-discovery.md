# Chapters 1–2: Fit, Scope, and Discovery (Items 1–11)

## Contents
- Items 1–5: Fit and Scope
- Items 6–11: `name` and `description`
- Description Before/After Example

## Item 1: Pick the Right Mechanism

A skill is advisory—it only takes effect when triggered and read, and it can be skipped or missed. Choose the Antigravity customization mechanism that matches the requirement:

| Requirement | Antigravity Mechanism |
|---|---|
| Must run every time or hard-block an action | Hook (`.agents/hooks.json`, `~/.gemini/config/hooks.json`, or `<plugin>/hooks.json`) and/or `permissions.deny` |
| Short, always-on project conventions or facts | Rules (`AGENTS.md`, `GEMINI.md`, or `.agents/rules/*.md` with `always_on`) |
| Path- or topic-scoped guidelines | Rules in `.agents/rules/*.md` (hierarchical discovery or `model_decision` trigger) |
| Multi-step procedure or on-demand domain knowledge | **Skill** (`.agents/skills/<name>/SKILL.md` or `~/.gemini/config/skills/<name>/SKILL.md`) |
| Heavy codebase reading or isolated work returning a summary | Subagent (`invoke_subagent`, e.g., `research` subagent) |
| Connecting to external services or custom tools | MCP server (`.agents/mcp_config.json` or `~/.gemini/config/mcp_config.json`); teach usage patterns in a skill |
| Bundling skills, rules, hooks, and MCP configs for a team | Plugin (`plugins/<name>/plugin.json`) |

- Even if the user asks to "make a skill," recommend a hook or `permissions.deny` when the requirement is "must always happen" or "must never happen." Building a skill for a hard gate gives a false sense of enforcement.
- **Antigravity hook caveats:**
  - Hooks live in `hooks.json` (not `settings.json`).
  - Blocking a tool in `PreToolUse` requires exiting with **code 0** and outputting `{"decision":"deny","reason":"..."}`. Non-zero exit codes log an error and **fail open** (allow execution) unless enforced as a mandatory org hook. Use `permissions.deny` for guaranteed blocks.
  - A `PostToolUse` matcher on `edit_file` or `write_file` does not catch file modifications made via `run_command` (e.g., `sed -i`). Back up critical checks with CI or pre-commit hooks.
- Rule of thumb: if you paste the same multi-step procedure 3 times, make a skill; if the agent violates the same short rule twice, add it to `AGENTS.md` or `GEMINI.md`.

## Item 2: Test Without a Skill First

- Run representative prompts without any skill first. Only failures or missing domain knowledge are candidates for a skill.
- Evidence: in a study of 98 public SWE skills, 92 showed no statistically significant benefit and 2 were harmful (arXiv 2603.15401). Carefully human-curated skills averaged +16.6 percentage points (arXiv 2602.12670). "It should probably help" does not hold up.

## Item 3: Extract from Real Work

- Build skills from real artifacts: corrections you made during a session, incident reports, code review comments, actual schemas and configs, and proven command sequences.
- Do not generate skills purely from generic blog summaries or model memory. Model-authored skills without real-work grounding scored 8–11 percentage points worse than no skill, because the agent trusted fabricated "gotchas" (arXiv 2602.12670, Appendix D.6). Verify or delete unconfirmed claims.

## Item 4: Scope to a Coherent Unit

- Size each skill to handle one end-to-end job cleanly. If a single request forces loading 4+ skills, they are too narrow; if the `description` lists unrelated verbs, it is too broad.
- When unsure, start narrow and merge only after evaluation confirms equal or better results. Tasks using 1–3 skills saw the strongest gains; 4+ skills cut gains roughly in half (arXiv 2602.12670).

## Item 5: Avoid Overlap with Existing Skills

- Before creating a skill, inspect the `name` and `description` of all discovered skills in `.agents/skills/`, `~/.gemini/config/skills/`, and active plugins. If there is overlap, either merge or state clear boundaries in both descriptions.
- After adding a skill, verify it does not steal triggers from neighboring skills (Item 11).
- Avoid duplicate names across scopes. In Antigravity CLI, workspace discovery (`.agents/skills/`) takes precedence over global (`~/.gemini/config/skills/`) and built-in skills—which is the opposite of some other tools (e.g., Claude Code's personal > project precedence). Unique names prevent silent shadowing.

## Item 6: Use a Spec-Valid, Concrete `name`

- Lowercase alphanumeric characters and hyphens only (`[a-z0-9]+(?:-[a-z0-9]+)*`), max 64 characters, no leading/trailing or consecutive hyphens, matching the parent directory name. (For cross-platform distribution to claude.ai / Claude API, also avoid `claude` and `anthropic`.)
- Name the activity concretely (e.g., `processing-pdfs`, `postgres-migrations`). Avoid vague names like `helper`, `utils`, or `data`. Match the naming convention of your workspace.

## Item 7: State Both "What" and "When"

- The agent decides whether to activate a skill using only its `name` and `description`. Writing "When to use this skill" in the body does nothing for discovery because the body is only read after activation.
- Pattern: `<Third-person summary of what it does>. Use when <trigger situations and user phrasing>.`
- Write in third person for cross-platform compatibility, paired with `Use when ...` for clear activation cues.
- Describe user goals rather than internal implementation details. Include phrasing users actually type—including indirect requests that do not name the tool or format (e.g., "make a chart for an executive slide").

## Item 8: Front-Load Key Terms

- Skill listings can be truncated or dropped when the listing budget is tight (`references/performance.md`). Put the core domain, artifact, and action in the first sentence so it remains identifiable even if trimmed.

## Item 9: Name Adjacent Exclusions

- Do not list obviously unrelated topics. State the closest confusing neighbor and where to go instead (e.g., "Does not deploy infrastructure; use `aws-cdk` for CDK stacks").

## Item 10: Avoid Hype Words

- Modern models follow instructions closely; stuffing `CRITICAL`, `MUST`, `ALWAYS`, or `!!!` into `description` causes false-positive triggering.
- When a skill fails to trigger, add concrete trigger situations and user phrasing instead of louder emphasis. Validate with trigger-rate testing (Item 11).

## Item 11: Measure Trigger Rate

- See `references/evaluation.md` for how to test trigger accuracy. If you have not measured it, report "unmeasured" rather than claiming it triggers reliably.
- Simple one-step requests may be solved directly by the agent even when a skill's description matches. That is normal behavior, not a bug.

## Description Before/After Example

```yaml
# Before: vague target, no trigger cues, relies on emphasis
description: Helps with releases. CRITICAL: always use this!

# After: concrete artifact, trigger phrases, and adjacent exclusion
description: >
  Drafts customer-facing release notes from pull requests merged between two git tags.
  Use when the user is cutting a release, asks what changed since a version, or needs a
  changelog entry. Does not tag or publish the release.
```

Sources:
- https://antigravity.google/docs/skills/
- https://agentskills.io/skill-creation/optimizing-descriptions
- https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

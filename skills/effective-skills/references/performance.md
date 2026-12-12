# Chapter 7: Performance (Items 34–38)

Token cost occurs in three places: the skill listing (every turn, across all installed skills), the `SKILL.md` body (in context once activated), and any references or script outputs read during execution.

## Contents
- Item 34: Respect the Listing Budget
- Item 35: Cut Non-Actionable Prose, Keep Key Facts
- Item 36: Front-Load Critical Rules
- Item 37: Isolate Heavy Reads with Subagents
- Item 38: Measure Total Cost

## Item 34: Respect the Listing Budget

| Platform (verified 2026-12-12) | Listing Budget | Overflow Behavior |
|---|---|---|
| **Antigravity CLI** | **20,000 tokens** shared across skills, subagents, and MCP tool descriptions | Descriptions are dropped starting from the largest entries |
| Claude Code | 1% of context window; max 1,536 chars per skill (`description` + `when_to_use`) | Least-used skills lose descriptions, leaving names only |
| Codex | 2% of context window (8,000 chars fallback) | Truncates descriptions, then omits skills |
| Claude API | Max 20 skills per request | — |

- A skill whose description is dropped from the listing will rarely trigger automatically. When debugging "skill does not trigger," check listing pressure and disabled/duplicate plugins before rewriting the description.
- Highest-impact fixes in order:
  1. Remove or disable unused skills and plugins (`agy plugin disable <name>`).
  2. Disable unused MCP servers or trim eager MCP tools (`tools.<name>.eager` / `disabledTools`).
  3. Tighten verbose `description` fields across installed skills.
- The spec limit of 1,024 characters for `description` is a ceiling, not a goal. Keep only the terms needed for accurate triggering.

## Item 35: Cut Non-Actionable Prose, Keep Key Facts

Studies show over 60% of public skill text is non-actionable prose, and removing it improved task quality by 2.8% (arXiv 2603.29919). Conversely, stripping essential facts increases exploration, retries, and total token cost (arXiv 2606.09421).

| Cut | Keep |
|---|---|
| Textbook definitions, motivational framing, mindset advice | Exact API names, CLI commands, and flags |
| Repeated restatements of the same rule or hype words | Rules, formulas, thresholds, and their rationale |
| Lists of options you do not recommend | The one default and its exception conditions |
| Hypothetical edge cases that never occurred | Real failures and pitfalls observed in practice |
| Third and subsequent similar examples | 1–2 examples that pin down the output format |
| — | Exact verification steps |

The goal is reducing non-actionable text, not minimizing line count at all costs. Replacing vague prose with a concrete command or template may increase line count slightly—that is fine; explain why in your report.

**Slimming workflow:** list all concrete facts first -> cut non-actionable prose -> cross-check against the fact list to confirm nothing was dropped -> report before/after line counts and estimated tokens.

## Item 36: Front-Load Critical Rules

- Place high-priority rules, pitfalls, and hard constraints near the top of `SKILL.md`.
- In Antigravity CLI, `read_file` caps each read at **800 lines or 45 KiB (46,080 bytes)**; keeping `SKILL.md` under 500 lines avoids partial reads. Across hosts with context compaction (e.g., Claude Code retains only the first 5,000 tokens per skill), front-loading ensures critical rules survive compaction.
- If the agent starts drifting from skill instructions mid-session, re-read `SKILL.md` or re-invoke `/<skill-name>`.

## Item 37: Isolate Heavy Reads with Subagents

- When a workflow requires reading many files or large logs to produce a short summary, instruct the skill to delegate that exploration to `invoke_subagent` (such as the `research` subagent) instead of loading everything into the main conversation context.
- Keep the subagent prompt self-contained because subagents start in a fresh context without the parent's conversation history.
- Do not rely on Claude Code's `context: fork` frontmatter or `!`cmd`` dynamic injection—Antigravity CLI does not support either. For small, fast runtime facts needed every run, instruct the agent to run a quick `run_command` step explicitly.

## Item 38: Measure Total Cost

- Compare skills by end-to-end total tokens, wall-clock time, and pass rate—not by `SKILL.md` length alone (`references/evaluation.md`).
- When distributing skills via APIs with prompt caching, keep the skill list, order, and versions pinned so cache prefixes stay warm.

Sources:
- https://antigravity.google/docs/skills/
- https://code.claude.com/docs/en/skills
- https://learn.chatgpt.com/docs/build-skills
- https://platform.claude.com/docs/en/build-with-claude/skills-guide

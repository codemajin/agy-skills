# Chapters 3–5: Structure, Instructions, and Workflows (Items 12–28)

## Contents
- Items 12–16: Structure
- Items 17–24: Instructions
- Items 25–28: Workflows

## Item 12: Use Three-Tier Progressive Disclosure

| Tier | When Loaded | What Goes Here |
|---|---|---|
| `name` + `description` | Always in context | Triggering cues only |
| `SKILL.md` body | On activation (full file via `read_file`) | Core workflow, decision rules, and pitfalls needed every run |
| `references/`, `scripts/`, `assets/` | On demand when linked | Scenario-specific details, deterministic scripts, templates |

A small skill can live entirely in `SKILL.md`. Do not split files purely for the sake of splitting.

## Item 13: Keep `SKILL.md` Within 500 Lines and 5,000 Tokens

- Recommended target: **<= 500 lines** and **<= 5,000 estimated tokens**.
- **Antigravity CLI hard read limit:** `read_file` returns at most **800 lines or 45 KiB (46,080 bytes)** per call. Exceeding this forces a second read and risks missing trailing sections. Keeping `SKILL.md` under 500 lines guarantees a clean single read in Antigravity and stays safe across hosts with tighter compaction limits.

## Item 14: Keep References One Hop Deep with Read Conditions

- Link every reference file directly from `SKILL.md`. Chained references (`SKILL.md` -> `ref-a.md` -> `ref-b.md`) are often read partially or skipped.
- State the exact condition for reading each reference instead of a generic "see `references/`":
```markdown
When the API returns a non-200 status, read `references/api-errors.md`.
```

## Item 15: Add a Table of Contents to Long References

Any reference file over 100 lines should start with a short `## Contents` section so the agent can locate relevant sections even if it reads only part of the file.

## Item 16: Use Descriptive Filenames

Use clear names like `form-validation.md` instead of `doc2.md`. Always use forward slashes (`/`) in paths. Remove or link any file that is not referenced anywhere.

## Item 17: Omit What the Agent Already Knows

- Test every sentence with: "Would the agent make a mistake without this?" If no, delete it. Cut textbook definitions, motivational preambles, and generic advice like "handle errors gracefully."
- Keep: project-specific conventions, counterintuitive facts, authoritative data sources, strict output schemas, and exact verification commands.

## Item 18: Match Freedom to Fragility

| Task Type | Instruction Style |
|---|---|
| Multiple valid solutions (code review, writing) | State criteria and rationale; leave execution flexible |
| Structured but variable (reports, summaries) | Provide a template or parameterized script |
| Fragile sequence where wrong order/flags break things (migrations, releases) | Give the exact command and state not to alter flags |

## Item 19: Pick One Default

Do not list competing options without choosing. Write: "Default to A. Use B only when <condition>." Unranked menus waste tokens on trial and error.

## Item 20: State the Reason

Write "Do not do X, because Y happens" instead of bare "NEVER do X." Explaining the cause lets the agent handle edge cases you did not enumerate. For truly zero-exception prohibitions, state the rule once with its reason.

## Item 21: Put Pitfalls in `SKILL.md`

- Non-obvious traps (e.g., "`/health` returns 200 even when the database is down") belong in `SKILL.md`, not buried in `references/`, because the agent has no cue to open a reference for a trap it does not know exists.
- Whenever you correct an agent mistake during real work, add that correction to the Pitfalls section. This is the highest-leverage way to improve a skill.

## Item 22: Use Examples and Templates, Request Wins

- Show a concrete template or input/output example rather than describing a format in prose.
- If output has verbose preambles, first cut generic prose from `SKILL.md` (style bleeds into output), then specify the opening line (e.g., "Start directly with `## <Title>`; omit background and summary"). Saying "be concise" alone is weak.
- Harmful skills share a common flaw: overriding explicit user instructions with hardcoded template paths or values (arXiv 2603.15401). State explicitly: "Prioritize the user's request and existing project conventions over this template."

## Item 23: Define Scope and a Lightweight Path

Common failure modes that hurt performance (arXiv 2602.12670, Appendix F.3) and their fixes:

| Failure Mode | Fix |
|---|---|
| Heavy multi-step process crowds out simple solutions | Mark optional steps clearly and provide a fast path for small tasks |
| Generic procedure overrides the model's better native approach | State explicitly when not to apply the workflow |
| Forces a brittle tool with no fallback | Provide a fallback and a way to inspect results |

## Item 24: Unify Terminology and Isolate Dated Info

- Use one term per concept throughout the skill.
- Write only the current method in the main flow—avoid "Starting in August 2025, do X." If legacy steps are still needed, isolate them in a `## Legacy` section. Collect version-sensitive numbers in one place with a verification date.

## Item 25: Add Completion Criteria to Each Step

For multi-step workflows, give each step an observable done condition (or a checklist the agent can track). Because `SKILL.md` is not re-read automatically on later turns, state recurring habits explicitly (e.g., "Run the unit test suite after each edit").

## Item 26: Build in Verification Loops

Follow `produce -> verify -> fix -> re-verify`. Verification can be a script (`run_command`) or a checklist reference. If verification cannot run in the current environment, instruct the agent to report that explicitly.

## Item 27: Plan -> Verify -> Execute for Bulk or Destructive Work

Write the plan to a structured file (e.g., JSON), validate it against the source of truth, and only then execute. Make validation errors list valid values so the agent can self-correct (e.g., "`signature_date` missing; valid fields: ...").

## Item 28: Narrow Confirmation Gates

- Pause and confirm (using `ask_question` or direct confirmation) only for irreversible actions, external side effects, or work outside the user's request. Stacking "stop on any error" gates stalls autonomous progress.
- Specify non-interactive behavior for subagents (`invoke_subagent`) or automated runs where user confirmation is unavailable.

Sources:
- https://antigravity.google/docs/skills/
- https://agentskills.io/skill-creation/best-practices
- https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

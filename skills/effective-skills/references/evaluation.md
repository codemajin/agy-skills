# Chapter 9: Evaluation (Items 45–46) and Trigger Rate (Item 11)

## Item 45: Compare With/Without in a Fresh Context

1. Prepare 2–3 realistic prompts (include concrete filenames and context, plus at least 1 boundary case).
2. Run each prompt **with** the skill and **without** the skill (or against the previous version for a revision). Always use a fresh context—via `invoke_subagent` or a new session—because the authoring conversation contains background context that masks gaps in `SKILL.md`.
3. Compare pass rate, token usage, and wall-clock time side by side. If there is no meaningful improvement, the skill (or the added section) is not pulling its weight.
4. Inspect execution transcripts as well as final outputs to distinguish **wrong instructions** (fix the content) from **ignored instructions** (fix placement, clarity, or length).

- Test across every model you intend to support. Smaller models expose missing instructions; larger models expose over-specification and verbose prose.
- Single runs are noisy. For close results, run at least 3 trials; if still inconclusive, report it as inconclusive.
- For tasks touching production, external APIs, or real user data, run evals against mocks or dry-run modes only.

## Item 46: Use Objective Checks and Avoid Overfitting

- Write observable expectations: prefer "Breaking changes appear first, each with a migration step" over "Good output."
- Attach quoted evidence from the output for each passing check. Automate deterministic assertions with a script.
- Expectations that pass both with and without the skill do not demonstrate skill value. Expectations that fail in both conditions may be flawed themselves.
- When fixing a failure, address the underlying general cause rather than pasting the failing prompt's wording into `SKILL.md`. If adding instructions stops helping, try removing instructions instead.

Example eval fixture format:
```json
{
  "skill_name": "my-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "...",
      "files": ["evals/files/..."],
      "expected_output": "...",
      "assertions": ["..."]
    }
  ]
}
```
Note: `agentskills.io` uses `assertions`, while some evaluation harnesses use `expectations`—match your runner's schema.

## Measuring Trigger Rate (Item 11)

1. Draft ~20 test queries: half positive (varying phrasing, detail level, and indirect requests that do not name the tool) and half **hard negatives** (adjacent tasks sharing similar keywords that should *not* trigger this skill).
2. Run each query 3 times in fresh contexts and count a query as triggered if it activates at least 50% of the time (20 queries x 3 runs = 60 runs—notify the user about usage cost before running).
3. Split 60% train / 40% holdout. Iterate on `description` using only train failures, pick the version with the best holdout score, and stop after ~5 iterations to prevent overfitting.
4. Run the test with neighboring skills installed to confirm the new skill does not steal triggers from them.

Sources:
- https://agentskills.io/skill-creation/evaluating-skills
- https://antigravity.google/docs/skills/

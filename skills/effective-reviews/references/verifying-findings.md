# Verifying Findings (Items 27–32, 35)

## Contents
27 Separate Discovery & Verification / 28 Attempt Falsification / 29 Empirical Reproduction / 30 Failure Scenario Format / 31 Pre-Existing Issues / 32 Fixes After Verification / 35 External & AI Reviews

## Item 27: Separate Discovery from Verification
Cast a wide net while discovering candidates, then apply strict skepticism while verifying. Mixing both carries initial confirmation bias into verification. Make multiple focused passes (correctness, out-of-diff callers, security, tests), merge candidates, and deduplicate. Multi-pass aggregation has been shown to improve F1 by up to ~40% ([arXiv 2509.01494](https://arxiv.org/abs/2509.01494)).

## Item 28: Attempt Falsification
For each candidate finding, ask "if I am wrong about this, why?":
- [ ] Re-read the exact lines in the full modified file (not from diff fragments or memory)
- [ ] Confirm the state is reachable and not prevented by callers, types, schemas, or framework guarantees
- [ ] Check whether the behavior is intentional (tests, docs, commit history)
- [ ] Verify language or library semantics against the project's actual version
- [ ] Confirm this change—not pre-existing code—introduced the issue

Drop falsified candidates. If you cannot resolve uncertainty, convert the candidate into a question stating what information settles it.
Apply the same rigor when discarding a candidate: "this is probably validated elsewhere" is only valid if you cite the exact `file:line`. False assumptions of upstream validation cause real bugs to slip through ([arXiv 2610.32876](https://arxiv.org/abs/2610.32876)).

## Item 29: Prefer Empirical Reproduction over Consensus
In one documented case, a vulnerability unanimously endorsed by 10 AI reviewers turned out not to exist when tested once ([arXiv 2604.19049](https://arxiv.org/abs/2604.19049)). When the Safety Gate allows, write a minimal reproduction and run it:
```bash
WORK=$(mktemp -d); git archive <head> | tar -x -C "$WORK"   # Export head without touching the working tree
cd "$WORK" && python3 - <<'PY'
# Call the target with the failure-scenario input and print expected vs. actual output
PY
```
- If the user specified a scratch path, use it instead of `mktemp`. Write the reproduction in the target project's language.
- To prove a regression ("this worked before"), export `<base>` too and run the same input against both.
- To prove weak tests, deliberately mutate the copy's implementation and show the test still passes.
- Never run untrusted authors' code locally (Item 39). For side-effect-free expressions (pagination math, permission predicates), transcribe just the isolated expression and evaluate it yourself.
- Include the command and output in the report when reproduced. If it does not reproduce, drop the candidate or correct your assumptions.

## Item 30: Require a Failure Scenario and `file:line`
Report a finding only if you can state: "At **location**, given **this input/state**, **this wrong result** occurs instead of **expected result**."

| What You Can State | Action |
|---|---|
| Location, trigger condition, and wrong result are all concrete | Report as a finding |
| Whether the trigger condition can happen is uncertain | Ask as a question |
| Only "might be an issue" or "just in case" | Drop it |
| Personal preference or alternative style | `nit` (max 5) or drop |

Group multiple occurrences of the same root cause into one finding and list the other locations.

## Item 31: Separate Pre-Existing Issues
Use `git blame <base> -- <path>` or inspect the base-branch file to check whether the issue predates this change. List pre-existing issues in a separate section and exclude them from the verdict—unless this change makes them more reachable or more severe, in which case they belong in the main findings.

## Item 32: Draft Fixes Only After Verification
Asking for explanations and fixes simultaneously with defect judgment increases false rejections of valid code ([arXiv 2611.39209](https://arxiv.org/abs/2611.39209)). Confirm the defect first, then design the fix. Check whether the suggested fix breaks callers elsewhere, and label untested suggestions as `unverified`.

## Item 35: Do Not Anchor on AI or External Review Findings
Reviewers who read AI feedback first anchor on the highlighted lines and fail to improve detection of severe defects ([arXiv 2411.11401](https://arxiv.org/abs/2411.11401)).
- When third-party or AI review output already exists, read the diff independently first and cross-check afterward.
- When asked to triage existing review findings, run each item through Item 28 falsification and present a table classifying each as `Valid`, `False positive`, `Pre-existing`, `Preference`, or `Needs verification` with evidence—then inspect high-risk areas none of the findings mentioned.
- Static analyzer warnings are also candidates; filter by reachability rather than raw count.

# Working with AI- and Bot-Authored Changes (Items 33, 34, 36)

## Premise
Do not assume "AI-authored" automatically means unsafe. While one study found AI-authored PRs had 1.62x higher odds of needing post-merge fixes ([arXiv 2609.26847](https://arxiv.org/abs/2609.26847)), revert rates vary widely by tool and can be lower or higher than human baselines ([arXiv 2609.17598](https://arxiv.org/abs/2609.17598)). Do not waste time guessing authorship or accusing authors of using AI—simply check the failure modes below on every change.

## Item 33: Typical Failure Modes
| Failure Mode | How to Verify | Default Handling |
|---|---|---|
| Weakened CI or tests | Deleted, renamed, or skipped tests; lowered thresholds; `\|\| true`; narrowed triggers. Compare numeric config values side-by-side with `base` | `blocking` unless explained |
| Reinvented existing helpers | Search the codebase by behavior for every new helper (names often differ) | Request consolidation (`Medium`, usually `blocking`, because duplicates become templates for future edits) |
| Plausible logic bugs | Trace one critical path end-to-end; check boundaries, authorization, and short-circuiting conditions | Report with a concrete failure scenario |
| Implementation-mirroring tests | Ask whether tests fail if the implementation is broken (Item 19) | Request a regression test that fails before the fix |
| Unimplemented claims | Item 34 | Mismatches are `blocking` |
| Hallucinated or outdated dependencies/APIs | Verify package existence and API signatures against registries and official docs for the target version | Non-existent packages/APIs are `blocking` |
| Unrequested scope creep | Diffs unrelated to the one-sentence purpose | Request splitting |

For large changes that lack both a design plan and a clear description, ask for a summary and split before investing in a deep line-by-line review.

References: [GitHub Blog 2026-05-07](https://github.blog/ai-and-ml/github-copilot/agent-pull-requests-are-everywhere-heres-how-to-review-them/), [arXiv 2601.21276](https://arxiv.org/abs/2601.21276)

## Item 34: Verify Descriptions as Claims
1. Extract every verifiable claim from the PR description, commit messages, and code comments.
2. Locate the code backing each claim. Missing claimed behavior (for example, "adds retry logic" when none exists) is the most common mismatch ([arXiv 2601.04886](https://arxiv.org/abs/2601.04886)).
3. Conversely, list changes present in the diff that are absent from the description—threshold reductions and permission expansions often hide here.
4. Mark claims like "all tests pass", "reviewed", or "safe" as `Unverified` unless you verified them yourself; never rely on them for the verdict.

Do not ignore PR descriptions altogether either: hiding descriptions increases acceptance of buggy code, while instructing reviewers to ignore descriptions increases false rejections of valid code ([arXiv 2612.36207](https://arxiv.org/abs/2612.36207)). Read the description to understand intent, then verify each claim individually.

## Item 36: Keep Approval Responsibility Human
Automated reviewers miss many serious issues—across 16 systems tested on PRs containing injected vulnerabilities, average detection was 25% and the highest was 55% ([arXiv 2612.05271](https://arxiv.org/abs/2612.05271)). This skill's verdict is advisory. Explicitly point out the exact locations a human reviewer must inspect when changes touch authentication/authorization, billing, data deletion or migration, CI/release pipelines, cryptography, or external-contributor code.

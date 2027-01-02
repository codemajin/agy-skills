# Review Report Template

For small diffs, empty sections may be omitted. Always retain **Verdict**, **Findings**, and **Coverage**.

```markdown
## Verdict: <Approve / Approve with minor fixes / Request changes / Unable to judge>
<1–2 sentence rationale, leading with the most severe finding>

- Target: <PR number or branch> / base `<short SHA>` ... head `<short SHA>` / <N> lines, <M> files (Size `<S/M/L/XL>`)
- Purpose: <One-sentence summary of the change>
- Author trust: <Self / Team / External> (<basis>)

## Findings (Introduced by This Change)
### 1. [Critical][blocking] <What goes wrong> — `path/file.py:42` (Item N)
- Failure scenario: Given <input/state>, <actual outcome>. Expected <correct outcome>.
- Evidence: <Where in the code this is shown; include out-of-diff `file:line` if applicable>
- Verification: <Reproduced (command and output) / Read-only inspection>
- Suggestion: <How to fix; a short code snippet is fine>

## Questions
- <Items where certainty is lacking and author confirmation is needed>

## Pre-Existing Issues (Excluded from Verdict)
- `path:line` <Details>

## Next Steps (When Malicious Intent Is Suspected or Urgent Action Is Needed)
- <Close PR, audit environments that ran the code, revoke exposed secrets, inspect the author's other changes, etc.>

## Claim Verification
| Claim | Status | Evidence |
|---|---|---|
| <Claim from description/commits> | Confirmed / Mismatch / Unverified | `path:line` |
| (Undocumented change) <Summary> | Missing from description | `path:line` |

## Praise
- <Specific positive observations; omit section if none>

## Coverage
- Read: <Files read, including out-of-diff callers inspected>
- Skipped or skimmed: <Files and reasons>
- Checks run: <Commands and results>
- Checks not run: <Checks and reasons>
```

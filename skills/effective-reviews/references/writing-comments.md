# Writing Comments and Codifying Rules (Items 41–44, 48)

## Contents
41 Reason & Impact / 42 Labels & Formatting / 43 Specific Praise / 44 Handling Pushback / 48 Codifying Rules & Metrics / Phrasing to Avoid

## Item 41: Focus on Code with Reason and Impact
Make the code—not the author—the subject, and structure each comment as **what happens → why it matters → how to fix**. Match the language used in existing repository comments.

| Avoid | Prefer |
|---|---|
| Why did you use threads here? | This concurrency adds complexity without speeding up execution because there is no I/O; a single-threaded loop is simpler. |
| This is wrong. | When `total` is an exact multiple of `per_page`, page count is off by one (20 items at 20/page returns 2). |
| Shouldn't this check auth? | Because ownership is not verified, another user can read arbitrary invoices by guessing IDs. Add the same ownership check used in `get_order`. |

- State constraints and let the author choose among valid fixes instead of dictating one style. For small mechanical fixes, provide a ready-to-apply snippet.
- Keep one topic per comment. Move long design debates to synchronous discussion and record the decision back on the PR.

Reference: [How to write code review comments](https://google.github.io/eng-practices/review/reviewer/comments.html)

## Item 42: Use Clear Labels and Blocking Status
Match the repository's existing label convention (`must` / `imo` / `nits`, etc.) if one exists. Otherwise use [Conventional Comments](https://conventionalcomments.org/).

Format: `<label> (<decorations>): <subject>`, followed by a blank line, rationale, and suggestion.

| Label | When to Use | Common Shorthand |
|---|---|---|
| `issue (blocking)` | Must be fixed before merge; include a suggestion | `must` |
| `issue (non-blocking)` | Real issue that can be tracked in a follow-up ticket | `should` |
| `suggestion (non-blocking)` | Concrete improvement idea | `imo` |
| `question` | Uncertain; the answer affects the decision | `ask` |
| `nitpick (non-blocking)` | Minor stylistic or readability detail | `nits` |
| `todo (blocking)` | Small required task before merge | `must` |
| `note` / `thought` | Informational context; no action required | `fyi` |
| `praise` | Specific positive feedback | — |

```markdown
issue (blocking, security): Users can read other users' invoices

`get_invoice` loads `user_id` but never compares it against the authenticated `user`. When user 20 requests invoice 1 (owned by user 10), `pdf_path` is returned.

suggestion: Add the same owner/admin check used in `get_order` before returning, plus a test asserting that user 20 receives `Forbidden`.
```

### When Asked for Copy-Paste Review Comments
Add a **Ready-to-Post Comments** section after the main report (you may condense the report's findings to summaries so you do not duplicate full prose):
1. **Top-level summary comment**: Verdict summary, one-line list of blocking items, and verified head SHA. Omit internal-only notes not meant for the PR author.
2. **Inline comments**: Heading with `path:line` (add `(before)` for deleted lines), body with Conventional Comments label. One comment per finding; include open questions with `question`. Keep pre-existing issues in the report only (or draft a separate issue if asked).
3. Put findings on lines outside the diff into the top-level summary comment.

## Item 43: Give Specific Praise
Call out well-structured logic, thorough edge-case tests, or clean simplifications and explain *why* they help. Specific praise reinforces good patterns. Omit praise if nothing stands out—empty flattery undermines credibility.

## Item 44: Answer Pushback with Evidence and Retract When Wrong
1. Remember the author is closer to the code; first check whether they are right.
2. If they are right, acknowledge it clearly and withdraw the comment.
3. If not, show you understood their point and add **new evidence** (reproduction output, documented rules, caller impact)—never repeat the same claim verbatim.
4. "I will clean this up later" rarely happens. Fix newly introduced complexity now; file a tracking issue for pre-existing tech debt and move on.
5. If deadlocked, escalate to a designated decision maker (maintainer or tech lead) and record the conclusion.

Reference: [Handling pushback](https://google.github.io/eng-practices/review/reviewer/pushback.html)

## Item 48: Codify Recurring Rules in `REVIEW.md` and Protect Metrics
- After making the same review comment three times, automate it with a linter if possible; otherwise document it in `REVIEW.md` (starter template: [assets/REVIEW.md](../assets/REVIEW.md)).
- Keep `REVIEW.md` focused on rules that change review behavior: severity definitions, excluded CI checks, nit caps, and mandatory verification rules. Protect the default branch and require review for changes to `REVIEW.md` itself.
- Useful team-level review metrics include time to first response, comment acceptance rate, false-positive rate, and post-merge defect rate. Never use review metrics for individual performance evaluation—doing so incentivizes gaming the numbers.

## Phrasing to Avoid
- Words like "obviously", "simply", or "why didn't you...?", sarcasm, or remarks about the author's skill or tools.
- Directives without reasons, comments with unclear blocking status, and repetitive comments for the same root cause.

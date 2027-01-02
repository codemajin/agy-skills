# Independent Security Pass (Items 21–26, 40)

Use `secure-coding` for deep vulnerability remediation patterns. This reference covers diff-specific security review techniques.

## Contents
21 Independent Pass / 22 Source → Sink / 23 Missing Controls / 24 Removed Defenses / 25 Dependencies, Lockfiles & CI / 26 Invisible Changes / 40 Review Bots

## Item 21: Run Security as an Independent Pass
In a 150-person study, simply asking reviewers to focus on security increased vulnerability detection odds by 8x, whereas adding a static checklist yielded no statistically significant additional lift ([arXiv 2202.04586](https://arxiv.org/abs/2202.04586)). Rather than checking off boxes mechanically, re-read the diff asking three questions:
1. Who can do something new because of this change?
2. If I were an attacker, which inputs would I tamper with?
3. Which existing defenses stopped working?

Recommended diff security order ([OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Secure_Code_Review_Cheat_Sheet.html)): impact on existing controls → new attack surfaces → shifted trust boundaries → new external integrations → weakened defenses.

## Item 22: Trace Source to Sink
- **Sources**: HTTP requests, uploaded files, webhooks, environment variables, third-party responses, user data previously stored in a database, LLM outputs.
- **Sinks**: SQL queries, shell commands, filesystem paths, outbound URL fetches (SSRF), HTML rendering, deserialization, templates, logs, LLM prompts.
- Verify that sanitization or validation matches the specific sink. String concatenation fed only by an allowlist is not a vulnerability—prove the reachable path before reporting.

## Item 23: Look for Missing Controls
Code that was never written does not appear in a diff.
- For every new endpoint, query, or background job, verify that **this actor is authorized to access this specific resource**. Authentication (who you are) is distinct from authorization (what you may do).
- Compare against similar existing handlers to verify ownership checks, tenant scoping, rate limits, and audit logging are present on the new path too.
- Check input size limits, fail-closed defaults on error, and whether responses or logs leak sensitive fields.

## Item 24: Catch Removed or Weakened Defenses
- Read removed lines carefully: authorization checks, input validation, escaping, CSRF protection, signature verification, constant-time comparisons, and timeouts. If a guard moved, verify its new location.
- Watch for `verify=False`, wildcard CORS (`*`), debug mode enabled, overly broad IAM permissions, or widened visibility.
- **Verify safety comments against the code.** Attack demonstrations have deliberately paired a "constant-time comparison" comment with a plain `==` operator.

## Item 25: Inspect Dependencies, Lockfiles, and CI
**Dependencies**:
- Check package name spelling, existence, publication date, maintainers, and necessity. Watch for hallucinated package names in AI-authored PRs.
- Flag lockfile changes with no matching manifest change. Inspect registry URLs, integrity hashes, and unexpected transitive dependencies.
- Watch for install-time scripts (`preinstall`, `postinstall`, `prepare`). Waiting a few days before adopting brand-new releases reduces supply-chain risk. Apply the same checks to automated dependency bot PRs before merging.

**CI (GitHub Actions)**:
| Pattern Found | Assessment |
|---|---|
| `pull_request_target`, `workflow_run`, or `issue_comment` checking out and executing PR code | `Critical`. Exposes base-branch privileges and secrets to untrusted code. Switch to `pull_request` or split privileged work into a separate workflow |
| `allow-unsafe-pr-checkout: true` | Disables the `actions/checkout` v7 protection (2026-06, backported to older versions). `blocking` unless proven that PR code is never executed |
| `git fetch` or `gh pr checkout` followed by execution | Bypasses checkout protections; apply the same standard |
| `${{ github.event.*.title / body }}` or `head_ref` expanded directly in `run:` or prompts | Injection vector. Pass through environment variables and quote properly |
| Broadened `permissions` or actions not pinned to full commit SHAs | Require justification |
| `\|\| true`, `continue-on-error: true`, or dropped tests, thresholds, or triggers | `blocking` unless explained |

References: [GitHub Docs](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target), [Changelog 2026-06-18](https://github.blog/changelog/2026-06-18-safer-pull_request_target-defaults-for-github-actions-checkout/)

## Item 26: Check Invisible Unicode, Binaries, and Generated Files
- Bidirectional control characters and homoglyphs make rendered code differ from executed code ([Trojan Source](https://trojansource.codes/), CVE-2021-42574). Inspect `scan_diff.py`'s `hidden-unicode` and `mixed-script` signals by printing exact code points:
  ```bash
  git show <head>:<path> | sed -n '<line>p' | python3 -c 'import sys; print(ascii(sys.stdin.read()))'
  ```
- For binaries, minified assets, snapshots, and test fixtures, ask for provenance and regeneration steps. Verify generated files were not hand-edited without updating their source.
- Watch `.gitattributes` changes (`linguist-generated`, `-diff`) that can hide modified files from default diff views.

## Item 40: Give Review Bots Least Privilege
When reviewing CI workflows that run automated AI code review:
- Restrict tokens to read and comment permissions only, set `persist-credentials: false`, disable shell execution, and never grant approval or merge permissions.
- Never load PR-branch `.agents/AGENTS.md`, `AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, or config files—always read instructions from the base branch.
- Require human approval before triggering on external contributors, and cap input size and spend.
- Because prompt-level manipulation remains possible even with layered defenses, never merge based solely on bot approval.

Reference: [GitInject](https://arxiv.org/html/2606.09935)

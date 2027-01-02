# Review Criteria (Items 14–20)

Pair this reference with language- or framework-specific skills (`effective-*`) for idiomatic checks. This file covers language-agnostic defects verifiable directly from diffs and surrounding code.

## Contents
14 Correctness & Boundaries / 15 Failure Paths & Concurrency / 16 Compatibility, Migrations & Rollback / 17 Performance / 18 Complexity & Duplication / 19 Tests / 20 Readability & Docs / Quick Reference by Change Type

## Item 14: Correctness and Boundaries
- Check empty inputs, single items, exact multiples, maximum values, negative values, duplicates, and `null`/`None`. Plug concrete numbers into division, pagination, and slice/range bounds by hand.
- Look for inverted conditions, `and`/`or` mistakes, work skipped by early returns, and unhandled branches (such as new enum variants).
- Verify units (dollars vs. cents, seconds vs. milliseconds), time zones, rounding, character encodings, and case sensitivity.
- Compare sibling functions side-by-side: a guard or cleanup present in one sibling often reveals a missing guard in the other.

## Item 15: Failure Paths and Concurrency
- Check for swallowed exceptions, returning success after failure, partial state left behind on mid-operation errors, and leaked resources.
- Verify timeouts on external calls, retry caps, and idempotency (preventing double charges or duplicate sends).
- Watch for time-of-check to time-of-use (TOCTOU) gaps, read-modify-write races, lock ordering, and shared state mutated across `await` points. Because concurrency bugs rarely reproduce on demand, interleave two executions mentally step by step.

## Item 16: Compatibility, Migrations, and Rollback
- During deployment, old and new versions run concurrently. Verify that old code can read data written by new code and vice versa.
- For changes to public APIs, events, queue payloads, cached values, or config keys, trace both callers and deployment order. When changing a cached value's schema, version or change its cache key as well.
- Split schema changes across separate releases: `add → dual-write/dual-read → backfill → switch → remove`. Block single-release column drops or renames.
- Check lock duration on large tables, whether existing rows satisfy new constraints, and whether a rollback plan exists. If a change is irreversible, require explicit documentation.
- Recommend feature flags and monitoring for high-risk behavioral changes.

References: [GitLab Code Review](https://docs.gitlab.com/development/code_review/), [AWS DevOps Guidance](https://docs.aws.amazon.com/wellarchitected/latest/devops-guidance/dl.ads.5-ensure-backwards-compatibility-for-data-store-and-schema-changes.html)

## Item 17: Check Performance Intentionally
Empirical evaluations show LLMs frequently miss performance defects unless explicitly targeted. Actively search for:
- Database or API calls inside loops (N+1 queries), unbounded fetches, and loading entire tables/files into memory.
- Nested loops, linear scans or string concatenation inside loops, and repeated identical computations.
- Unindexed filters, heavy logging or serialization on hot paths, and performing I/O while holding locks.

State the data-volume assumption in your finding (e.g., "at 10,000 orders this triggers 10,000 queries"). Do not flag performance when the input size is demonstrably tiny and bounded.

## Item 18: Complexity, Over-Engineering, and Duplication
- Flag code that cannot be understood promptly, or speculative generalization, configuration, and abstractions not needed today.
- Describe each new helper's responsibility in plain words and search the codebase for existing equivalents under different names (`git grep -n -iE 'format.*(money|currency)|NumberFormat' <head>`). Ask to consolidate duplicates.
- Flag unrelated changes mixed into the diff, leftover debug code, and dead code.

## Item 19: Ask Whether Tests Fail When Code Breaks
Before asking "are there tests?", ask "would these tests fail if the implementation broke?". Automated reviewers often ask for more tests while missing weak assertions in existing tests.
- Mentally mutate each modified line (invert a condition, hardcode a return value) and name the test that fails. If none fails, report it.
- Flag assertions that only check non-null or no-exception, tests that merely assert mock return values, or expectations copied mechanically from the implementation.
- Bug fixes must include a test that fails before the fix and passes after.
- Check coverage of unauthorized, failure, and boundary cases.
- Treat skipped or deleted tests, lowered coverage thresholds, and rewritten test expectations as `blocking` until justified.

## Item 20: Readability and Documentation
- Check that names match behavior, comments explain *why* rather than *what*, stale comments/TODOs are cleaned up, and **comments match the actual implementation**.
- Confirm READMEs, runbooks, and docs are updated when usage, configuration, or operations change.
- Findings under this item are `non-blocking` by default, except misleading comments or names that invite misuse (which can be `Medium`).

## Quick Reference by Change Type
| Change Type | Priority Focus |
|---|---|
| Bug fix | Fixes root cause vs. symptom? Same bug elsewhere? Regression test that fails before the fix? |
| Refactoring | Identical behavior (exceptions, ordering, logs, performance)? Hidden behavior change? Existing tests altered? |
| New feature | Matches requirements, authorization, failure handling, observability, kill switch / rollback path |
| API change | External callers, backward compatibility, versioning, documentation |
| Migration | All checks in Item 16 |
| Dependency update | Item 25 in [security-pass.md](security-pass.md), breaking changes in release notes |
| Config / Infra | Environment differences, defaults, permissions, rollback path |
| Deletion | Dangling static/dynamic references and orphaned data |

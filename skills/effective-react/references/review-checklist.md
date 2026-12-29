# Review Checklist (All Items)

## Table of Contents
- Severity Definitions
- A. Versions and Security Patches
- B. Server-Side Security (Next.js)
- C. Boundaries and Data Exposure (Next.js)
- D. Caching and Revalidation (Next.js)
- E. Mutations and Error Handling (Next.js)
- F. React Correctness
- G. Performance, SEO, Testing, and Tooling
- Report Format

Work through this list from top to bottom, tagging every finding with `Item N` and a severity. Treat `scripts/check_react.py` output as leads and make final judgments in context (items marked with `*` cannot be detected by the script and require manual inspection).

## Severity Definitions
| Severity | Criteria | Examples |
|---|---|---|
| **Critical** | Exploitable by a third party, directly leading to data leak, tampering, or RCE | `next`/`react` below patched baseline, unauthenticated/unauthorized destructive Server Action, exposed secrets, unsanitized user HTML in `dangerouslySetInnerHTML` |
| **High** | Leaks or misbehaves under specific conditions, or breaks in production | IDOR, `proxy`/`layout`-only auth, per-user data in public cache without user key, `cookies()` inside `use cache`, Effect fetch race without cleanup, wrongly renamed edge middleware |
| **Medium** | Bug-prone, or significantly degrades maintainability or performance | Derived state synced in Effect, entire page marked `'use client'`, missing `cacheLife`, single-arg `revalidateTag`, sequential fetch waterfall |
| **Low** | Non-recommended pattern or future migration friction | `forwardRef` / `<Context.Provider>`, deprecated `priority` prop, index key on static list, `reset` in `error.js` |

Context-dependent severities: `dangerouslySetInnerHTML` is **Critical** if user-controlled, **Low** if trusted static HTML, and **High** if provenance is unknown (state the condition). `key={index}` is **High** if the list reorders/inserts, **Low** if static.

## A. Versions and Security Patches
- [ ] Are `next`, `react`, and `react-dom` at or above the security-patched baseline (Item 2)? Below baseline is **Critical**; Next 14 and earlier are EOL (Item 1).
- [ ] Do any Next 16 removed/changed APIs remain: sync `params`/`cookies`, `middleware.ts`, single-arg `revalidateTag`, `runtimeConfig`, `next lint`, parallel route slots without `default.js`, `priority` prop (Item 3)?
- [ ] Do any removed React 19 APIs remain (Item 4)? Is TS 7 + linter compatibility verified (Item 5)?

## B. Server-Side Security (Next.js)
- [ ] Does every exported Server Action and Route Handler authenticate and authorize internally (Item 56)? `*` Verify logic manually.
- [ ] Are DB queries scoped by owner/tenant, without trusting client-supplied owner IDs or roles (IDOR, Item 56)? `*`
- [ ] Are all inputs validated (`FormData`, `params`, `searchParams`, `headers`) (Item 52)?
- [ ] Are return values and Client Component props narrowed to minimal DTOs (Item 57)? `*`
- [ ] Does authorization avoid relying solely on `proxy` or `layout`, and avoid hiding data via `return null` in a layout (Item 58)? `*`
- [ ] Are secrets absent from `NEXT_PUBLIC_*` and `'use client'` `process.env` reads? Is `server-only` imported where needed (Items 59, 41)?
- [ ] Are `dangerouslySetInnerHTML` inputs sanitized and `href`/`src` URLs allowlist-validated (Item 60)?
- [ ] Are renders free of side effects like cookie mutations or revalidation (Item 56)?
- [ ] Are `images.remotePatterns` specific? Check `dangerouslyAllowLocalIP` / `dangerouslyAllowSVG` (Item 62).

## C. Boundaries and Data Exposure (Next.js)
- [ ] Do all files using hooks or event handlers have `'use client'` (otherwise build fails) (Item 37)?
- [ ] Is `'use client'` pushed to leaf components rather than applied to entire `layout`/`page` files (Item 37)?
- [ ] Are Client Component props minimal, serializable values without overly broad types (Item 38)?
- [ ] Are Providers placed deep in the tree (Item 40)?

## D. Caching and Revalidation (Next.js)
- [ ] Are `cookies()`, `headers()`, and `searchParams` kept outside `'use cache'` (Item 46)?
- [ ] Is per-user data excluded from public caches unless keyed by user ID, and are cached functions accepting arbitrary IDs kept unexported (Item 47)? `*`
- [ ] Does every `'use cache'` specify `cacheLife` and any needed `cacheTag` (Item 45)?
- [ ] Is the same `'use cache'` function never called both directly and inside `unstable_cache` (Item 47)?
- [ ] Do mutations call the right invalidation API (`updateTag` for read-your-writes, `revalidateTag(tag, 'max')` for webhooks) (Item 48)?
- [ ] Under Cache Components, are legacy `dynamic`, `revalidate`, `fetchCache`, `dynamicParams`, and `runtime` exports removed (Item 49)?
- [ ] Are components reading runtime data wrapped in `<Suspense>`, without top-level `await` in layouts (Items 43, 46)?
- [ ] Are cache keys and tags free of secrets (Item 61)? `*`

## E. Mutations and Error Handling (Next.js)
- [ ] Are Server Actions used only for mutations (not data fetching or `Promise.all` parallelization) (Item 51)?
- [ ] Are expected errors returned as values (Item 52), and is revalidation called before `redirect` (Item 53)?
- [ ] Is `error.js` a `'use client'` component using the version-appropriate `retry` / `reset`, and is `global-error` present (Item 54)?

## F. React Correctness
- [ ] Is rendering pure (no render-time side effects, random/time calls, or module variable mutation) (Item 7)?
- [ ] Are props and state never mutated in place (Item 8)? Are hooks called only at top level (Item 9)?
- [ ] Are components defined at module top level and rendered via JSX rather than called directly (Item 10)?
- [ ] Do lists use stable IDs as `key` (Item 11)? Is `key` used to reset state instead of an Effect (Item 12)?
- [ ] Are derived values computed during render instead of synced via Effects, and are props not copied into state (Items 15, 17)?
- [ ] Are event responses and parent notifications in event handlers rather than Effects (Item 19)?
- [ ] Do Effects fetching data have cleanup (Item 20), and do connections/subscriptions/timers clean up properly (Item 18)?
- [ ] Is `exhaustive-deps` never disabled to silence warnings (Items 21, 67)?
- [ ] Are root causes of hydration mismatches avoided (render-time `window`/`Date`, invalid HTML nesting) (Item 64)?

## G. Performance, SEO, Testing, and Tooling
- [ ] Is memoization added only after measuring, and is existing memoization not bulk-deleted (Items 31, 33)?
- [ ] Are independent data fetches parallelized instead of awaited sequentially (Item 42)?
- [ ] Are `next/image` (`alt`, `sizes`, LCP) (Item 63) and Metadata API (Item 65) used properly?
- [ ] Do tests verify behavior via roles and mock external calls (Item 66)?
- [ ] Does CI run ESLint (including `react-hooks`) (Item 67)?

## Report Format (Example; line numbers illustrative)
```markdown
### [Critical] Unauthorized Deletion (Item 56)
- Location: app/posts/actions.ts:12 deletePost
- Issue: Deletes any postId without authentication or ownership check (reachable via direct POST)
- Fix: Call verifySession() and scope the query with where: { id, authorId: session.userId } before deleting
```
Order findings from highest to lowest severity, and by greatest impact within the same severity.

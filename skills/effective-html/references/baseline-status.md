# Baseline Status (Snapshot: 2026-11-09)

This table changes over time. **If this snapshot is more than 3 months old, verify the latest status using the methods below before relying on it.** In offline environments, state "as of 2026-11" when citing it.

## Definitions

- **Limited availability**: Supported only in a subset of core browsers.
- **Newly available**: Supported in the latest stable releases of all core browsers (Chrome, Edge, Firefox, Safari—including Chrome/Firefox on Android and Safari on iOS).
- **Widely available**: At least 30 months have elapsed since becoming Newly available.

## Key Features

| Feature | Chrome | Firefox | Safari | Status (Date) |
|---|---|---|---|---|
| `<dialog>` | 37 | 98 | 15.4 | Widely (2024-09) |
| `<details>` / `<summary>` | 12 | 49 | 6 | Widely (2022-07-15) |
| `<search>` | 118 | 118 | 17 | Widely (2026-04-13) |
| Declarative Shadow DOM (`shadowrootmode`) | 111 | 123 | 16.4 | Widely (2026-08-20) |
| `<details name>` (exclusive accordion) | 120 | 130 | 17.2 | Newly (2024-09-03) -> Widely 2027-03 |
| `fetchpriority` | 103 | 132 | 17.2 | Newly (2024-10-29) -> Widely 2027-04 |
| `popover` (`auto` / `manual`) | 116 | 125 | 17 (iOS 18.3) | Newly (2025-01-27) -> Widely 2027-07 |
| Invoker commands (`command` / `commandfor`) | 135 | 144 | 26.2 | Newly (2025-12-12) -> Widely 2028-06 |
| Trusted Types | 83 | 148 | 26 | Newly (2026-02-24) -> Widely 2028-08 |
| `<dialog closedby>` | 134 | 141 | Unsupported | Limited |
| HTML Sanitizer API (`setHTML`) | 146 | 148 | Unsupported | Limited |
| Customizable select (`appearance: base-select`) | 135 | Unsupported | 27 | Limited |
| `popover="hint"` | 151 | 153 | Unsupported | Limited |
| Interest invokers (`interestfor`) | 149 | Unsupported | Unsupported | Limited |
| Speculation rules | 109 | Unsupported | Unsupported | Limited |
| Cross-document view transitions | 126 | Unsupported | 18.2 | Limited |
| `Integrity-Policy` header | — | — | — | Limited (MDN) |
| CSS anchor positioning (positioning popovers) | — | — | — | Unverified; check feature id `anchor-positioning` before use |

Source: web-features explorer feature pages (checked 2026-11-09). Chromium-based Edge tracks Chrome versions closely.

## How to Verify Latest Status

1. **web-features explorer**: `https://web-platform-dx.github.io/web-features-explorer/features/<id>/`
   Example IDs: `dialog`, `popover`, `popover-hint`, `invoker-commands`, `interest-invokers`, `details-name`, `customizable-select`, `dialog-closedby`, `sanitizer`, `trusted-types`, `declarative-shadow-dom`, `fetch-priority`, `speculation-rules`
2. **webstatus.dev**: search feature names at `https://webstatus.dev/`
3. **MDN**: Baseline banner at the top of each page and Browser compatibility table at the bottom
4. **Project automation**: `html-eslint` `use-baseline`, `@eslint/css` `use-baseline`, `eslint-plugin-baseline-js` (`scalability.md` Section 6)

When web access is available, looking up #1 via `search_web` is fastest. Secondary sources (blog posts) frequently have stale or inaccurate version numbers—do not cite them as authority.

## Decision Policy

| Status | Action |
|---|---|
| Widely | Use directly |
| Newly | Safe to use by default. For projects with many older devices (strict Widely target), add a fallback or use an alternative |
| Limited, degrades naturally to standard behavior | Use as progressive enhancement; never rely on it for essential information or functionality |
| Limited, breaks when unsupported | Use only with feature detection + fallback (`native-ui.md` Section 9); if no fallback is feasible, do not use |
| Not listed above | Verify via the methods above; if unverifiable, treat as Limited |

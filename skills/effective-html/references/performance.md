# Performance (HTML-Controlled Layer)

## Contents
1. Targets (Core Web Vitals)
2. LCP: Render the Largest Element Fast
3. Images
4. Loading Scripts and CSS
5. CLS: Preventing Layout Shifts
6. INP: Interaction Responsiveness
7. Prefetching / Prerendering Next Pages (Speculation Rules)
8. bfcache (Instant Back/Forward Navigation)
9. Measurement

## 1. Targets (Core Web Vitals, 75th Percentile of Real Users)

| Metric | Good | Poor |
|---|---|---|
| LCP (Largest Contentful Paint) | <= 2.5 s | > 4.0 s |
| INP (Interaction to Next Paint; replaced FID in 2024-03) | <= 200 ms | > 500 ms |
| CLS (Cumulative Layout Shift) | <= 0.1 | > 0.25 |

## 2. LCP: Render the Largest Element Fast

Make the LCP image discoverable in the initial HTML response:

```html
<img src="/img/hero-800.avif"
     srcset="/img/hero-400.avif 400w, /img/hero-800.avif 800w, /img/hero-1600.avif 1600w"
     sizes="(max-width: 48rem) 100vw, 50vw"
     width="800" height="450"
     fetchpriority="high"
     alt="...">
```

- Never put `loading="lazy"` on the LCP image (always slows it down). Only lazy-load below-the-fold images.
- Reserve `fetchpriority="high"` for 1–2 likely LCP images. Mark subsequent carousel slides `fetchpriority="low"`.
- JS-injected images, `data-src` JS lazy loaders, and CSS background images are not discoverable by the HTML preload scanner. If unavoidable, add `<link rel="preload" as="image" href="..." fetchpriority="high">` (with `imagesrcset` / `imagesizes` for responsive images).
- Use SSR or static generation so main content and images arrive in the initial HTML. Client-rendered SPAs delay LCP until JS executes.
- LCP budget breakdown target: TTFB ~40%, resource load delay <10%, resource load duration ~40%, element render delay <10%. Drive both "delay" components as close to 0 as possible.
- Serve critical assets (images, fonts, CSS) from the same origin to reuse connections. When another origin is required, add at most 1–2 `<link rel="preconnect" href="https://cdn.example.net" crossorigin>` hints.

## 3. Images

| Situation | Markup |
|---|---|
| Width varies by viewport | `srcset` (`w` descriptors) + `sizes` (without `sizes`, browsers assume `100vw` and fetch oversized images) |
| Fixed display size, high-DPI screens | `srcset="a.png 1x, a@2x.png 2x"` |
| Modern format selection | `<picture><source type="image/avif" srcset="..."><source type="image/webp" srcset="..."><img ...></picture>` |
| Art direction (different crops) | `<picture><source media="(max-width: 40rem)" srcset="...">...` |
| Below the fold | `loading="lazy" decoding="async"` |
| Always | Include `width` and `height` (reserves aspect ratio to prevent CLS); CSS: `img { max-width: 100%; height: auto; }` |

- Also add `loading="lazy"` to below-the-fold `<iframe>` elements (maps, videos, widgets).

## 4. Loading Scripts and CSS

| Markup | Execution Timing | When to Use |
|---|---|---|
| `<script type="module" src>` | After HTML parsing (like `defer`), in order | Default |
| `<script defer src>` | After parsing, in order | Classic scripts |
| `<script async src>` | As soon as downloaded (unordered) | Independent analytics tags |
| `<script src>` in `<head>` (no attributes) | Blocks HTML parsing | Do not use |

- Place CSS via `<link rel="stylesheet">` in `<head>` (render-blocking is intentional). Inline only small critical CSS if needed; load the rest normally.
- Web fonts: `<link rel="preload" as="font" type="font/woff2" href="..." crossorigin>` only for fonts used immediately above the fold, paired with `font-display: swap`.
- Load third-party scripts with `async` or defer them until after user interaction.

## 5. CLS: Preventing Layout Shifts

- Always set `width` and `height` (or CSS `aspect-ratio`) on images, videos, and iframes.
- Reserve space upfront for ad slots and embedded widgets.
- Never inject banners or dynamic blocks above existing content unless immediately triggered by user interaction or into pre-reserved space.

## 6. INP: Interaction Responsiveness

Markup contributes meaningfully even though INP also depends on JS:

- Native elements (`<dialog>`, `<details>`, `popover`, `command`) work without JS and stay off the main thread (`native-ui.md`).
- Keep DOM size modest; paginate long lists or apply CSS `content-visibility: auto`.
- Avoid running heavy work on every keystroke (use debounce, `requestAnimationFrame`, or `scheduler.yield()` in JS).

## 7. Prefetching / Prerendering Next Pages (Speculation Rules — Limited: Chromium only as of 2026-11)

Unsupported browsers safely ignore `<script type="speculationrules">`, making it a clean progressive enhancement:

```html
<script type="speculationrules" nonce="{{ csp_nonce }}">
{
  "prefetch": [{
    "where": {"and": [
      {"href_matches": "/*"},
      {"not": {"href_matches": "/logout"}},
      {"not": {"href_matches": "/*\\?*(^|&)add-to-cart=*"}},
      {"not": {"selector_matches": ".no-prefetch, [rel~=nofollow]"}}
    ]},
    "eagerness": "moderate"
  }]
}
</script>
```

- **Start safe**: `prefetch` (fetches response body only—cheap), `moderate` eagerness (~200 ms hover on desktop; viewport heuristics on mobile), same-origin. Measure impact before promoting to `prerender`.
- **`prerender`** renders and executes JS in a hidden tab (roughly the cost of an iframe). Use `conservative` (pointerdown) or `moderate` on 1–2 high-probability next pages only. Chrome caps concurrent prerenders.
- **URLs to exclude** (any GET with side effects; patterns use URL Pattern syntax—`/*\?*(^|&)add-to-cart=*`, escaped as `\\` in JSON, is from MDN; if add-to-cart is POST, excluding `/cart*` suffices): logout, language switchers, add-to-cart, SMS OTP triggers, quota/balance-consuming URLs, ad conversion endpoints. On the server, check `Sec-Purpose: prefetch` (`prefetch;prerender` for prerender) to defer side effects.
- **JS during prerender**: `document.prerendering` is `true`. Defer analytics and ad beacons until `prerenderingchange`:
  ```js
  if (document.prerendering) {
    document.addEventListener("prerenderingchange", initAnalytics, { once: true });
  } else { initAnalytics(); }
  ```
- **When asked to "prerender all links"**: Never set `immediate` / `eager` prerender on all links (renders dozens of pages on load, wasting bandwidth/memory and hitting Chrome limits). Default alternative: `moderate` **prefetch** on all links + `moderate` or `conservative` **prerender** on 1–2 high-confidence targets (next page, primary CTA). Even if the user explicitly insists on prerender after explanation (if only mentioned in the initial prompt, implement the safe default and note the alternative in your reply), keep `eagerness: "moderate"` (one hovered link at a time) and exclude side-effect URLs. Always document what you changed and why in your final response.

```json
{
  "prefetch":  [{ "where": { "and": [{ "href_matches": "/*" }, { "not": { "href_matches": "/logout" } }] }, "eagerness": "moderate" }],
  "prerender": [{ "where": { "selector_matches": "a.next-page, a[rel~=next]" }, "eagerness": "moderate" }]
}
```

- Inline speculation rules require a `nonce`, `hash`, or `'inline-speculation-rules'` in CSP. Alternatively, deliver them externally via the `Speculation-Rules` HTTP header (`application/speculationrules+json`).
- Feature detection: `HTMLScriptElement.supports?.("speculationrules")`.
- Only works over `http(s)://`, not `file://`.
- `<link rel="prefetch">` is a lightweight cross-browser alternative (no prerendering).

## 8. bfcache (Instant Back/Forward Navigation)

- Never use `unload` (use `pagehide` instead); same for `<body onunload>`.
- Attach `beforeunload` only while unsaved changes exist, and remove it once saved.
- Restrict `Cache-Control: no-store` to sensitive pages only (use `no-cache` or `max-age=0` elsewhere).
- Do not retain `window.opener` (`rel="noopener"`; implicit on `target="_blank"`).
- Close WebSockets, IndexedDB connections, and in-flight fetches on `pagehide`, and restore on `pageshow`:
  ```js
  addEventListener("pageshow", (e) => { if (e.persisted) refreshStaleUI(); });
  ```
- `Permissions-Policy: unload=()` blocks third-party scripts from registering `unload` handlers (Chromium only).

## 9. Measurement

- Field data: Chrome UX Report (CrUX) and the `web-vitals` library (`onLCP` / `onINP` / `onCLS`).
- Lab tools: Lighthouse, Chrome DevTools Performance panel (shows LCP sub-parts), and DevTools Application > Back/forward cache for testing bfcache.
- Lab scores do not match field data—base decisions on real-user 75th-percentile metrics.

Sources: https://web.dev/articles/optimize-lcp , https://web.dev/articles/defining-core-web-vitals-thresholds , https://web.dev/articles/bfcache , https://developer.mozilla.org/en-US/docs/Web/API/Speculation_Rules_API , https://developer.chrome.com/docs/web-platform/implementing-speculation-rules

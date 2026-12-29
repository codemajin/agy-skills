# Document Structure and Semantics

## Contents
1. `<head>` Ordering
2. `html` / `lang` / `viewport`
3. Landmarks
4. Headings
5. Choosing Semantic Elements (Before Reaching for `<div>`)
6. Metadata (SEO, Social Sharing, Structured Data)
7. Deprecated Elements and Replacements

Template: `assets/page-template.html` (follows this exact order).

## 1. `<head>` Ordering

| Order | Element | Reason |
|---|---|---|
| 1 | `<meta charset="utf-8">` | Must appear within the first 1024 bytes; place first |
| 2 | `<meta name="viewport" content="width=device-width, initial-scale=1">` | Mobile viewport sizing |
| 3 | `<title>` | `"Page Title \| Site Name"`; unique per page |
| 4 | `<meta http-equiv="Content-Security-Policy">` (only when headers cannot be set) | Does not apply to resources loaded before it (`security.md`) |
| 5 | `description`, `canonical`, Open Graph | Section 6 |
| 6 | `<link rel="preload">` / `preconnect` (only when needed) | See `performance.md` |
| 7 | Stylesheets (`<link rel="stylesheet">`) | |
| 8 | `<script type="module">` / `<script defer>` | Synchronous scripts in `<head>` block rendering |
| 9 | Data blocks (`<script type="application/ld+json">`, etc.) | Non-executable, so ordering impact is minimal |

## 2. `html` / `lang` / `viewport`

- Start every document with `<!doctype html>` (omitting it triggers quirks mode).
- `<html lang="en">` (or appropriate BCP 47 tag): drives screen-reader pronunciation, hyphenation, and font selection (WCAG 3.1.1). Mark inline language switches with `<span lang="ja">` (3.1.2).
- Never set `user-scalable=no` or `maximum-scale=1` in `viewport`—blocking zoom violates WCAG 1.4.4 (Resize Text). To prevent iOS auto-zoom on inputs, set input `font-size` to at least `16px`.

## 3. Landmarks

| Element | Landmark Role | Notes |
|---|---|---|
| `<header>` | `banner` | Not a landmark when nested inside `article`, `aside`, `main`, `nav`, or `section` |
| `<nav>` | `navigation` | Distinguish multiple `<nav>` elements with `aria-label` (e.g., "Main", "Breadcrumb") |
| `<main>` | `main` | One per page; target of the skip link |
| `<aside>` | `complementary` | |
| `<footer>` | `contentinfo` | Not a landmark when nested inside `article`, `aside`, `main`, `nav`, or `section` |
| `<search>` | `search` | Replaces `<form role="search">` (added to HTML in 2023) |
| `<section aria-labelledby="...">` | `region` | An unnamed `<section>` is not a landmark |
| `<form aria-label="...">` | `form` | Landmark only when given an accessible name |

- Put a "Skip to main content" link (`<a href="#main">`) at the top of `<body>`.
- Do not build landmarks with `<div role="...">`—use native elements.

## 4. Headings

- Use `<h1>` for the page's main topic and descend in order without skipping levels (do not jump from `h2` to `h4`). Control visual size with CSS.
- The HTML document outline algorithm was removed from the specification; nesting `<section>` no longer shifts heading levels automatically, so choose levels explicitly.
- Pair a heading and subtitle with `<hgroup><h1>...</h1><p>...</p></hgroup>` rather than using `<h2>` for a subtitle.
- Heading levels inside reusable components depend on where the component is placed—accept the heading level as a prop/parameter (`scalability.md`).

## 5. Choosing Semantic Elements (Before Reaching for `<div>`)

| Goal | Use | Avoid |
|---|---|---|
| Trigger an action | `<button type="button">` | `div`/`span` with `onclick`, `<a href="#">`, `<a href="javascript:...">` |
| Navigate to another page or anchor | `<a href="...">` | `<button onclick="location=...">` |
| Submit a form | `<button type="submit">` | `<input type="image">` (needs `alt` if used) |
| Lists | `<ul>` / `<ol>` / `<li>` | Series of `<div>`s |
| Terms and definitions / key-value pairs | `<dl><dt><dd>` | |
| Tabular data | `<table>` + `<caption>` + `<th scope>` | Layout tables |
| Figures and captions | `<figure><figcaption>` | |
| Dates and times | `<time datetime="2026-11-09">` | |
| Emphasis / importance | `<em>` / `<strong>` | `<b>` / `<i>` for semantic emphasis |
| Contact info | `<address>` (for article or author contact) | |
| Disclosure / modal / menu | `<details>` / `<dialog>` / `popover` | See `native-ui.md` |
| Progress / scalar measurement | `<progress>` / `<meter>` | |
| Calculation result | `<output for="...">` | |

## 6. Metadata (SEO, Social Sharing, Structured Data)

```html
<meta name="description" content="Summary of this page">
<link rel="canonical" href="https://example.com/page">
<meta property="og:title" content="Page Title">
<meta property="og:description" content="Summary">
<meta property="og:image" content="https://example.com/og.png">
<meta property="og:url" content="https://example.com/page">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Article","headline":"..."}</script>
```

- JSON-LD is a non-executable data block and does not need a strict CSP `nonce`. However, when interpolating user input server-side, escape `<` as `\u003c` so `</script>` cannot break out of the tag. Use your template engine's JSON filter: Jinja2 `{{ data|tojson }}`, Django `{{ data|json_script:"id" }}`, Rails `json_escape(data.to_json)`. Never hand-concatenate JSON strings.
- For multilingual pages, include `<link rel="alternate" hreflang="en" href="...">`.
- Use `<meta name="robots" content="noindex">` for pages you do not want indexed (such as internal search results); it is not an access control mechanism.

## 7. Deprecated Elements and Replacements

| Deprecated | Replacement |
|---|---|
| `<center>`, `<font>`, `<big>`, `<tt>`, `<strike>`, `align` attribute | CSS (`<s>` remains valid for content that is no longer accurate) |
| `<marquee>`, `<blink>` | Do not use (also conflicts with WCAG 2.2.2 Pause, Stop, Hide) |
| `<frame>`, `<frameset>` | Regular pages; use `<iframe>` for embedding |
| `<acronym>` | `<abbr title="...">` |

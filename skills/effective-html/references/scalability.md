# Scalable HTML (Components, Compatibility Policy, Automated Checks)

## Contents
1. What "Scalable" Means
2. Choosing How to Componentize
3. Web Components and Declarative Shadow DOM
4. Rules for Authoring Components
5. Compatibility Policy (Setting a Baseline Target)
6. Automated Checks in CI

## 1. What "Scalable" Means

Quality stays high and changes stay safe as pages, developers, and features grow. In HTML, this rests on three pillars:

1. **HTML-first**: Return meaningful HTML from the server and layer JS on top (progressive enhancement). Pages remain readable and submittable even if JS fails, and LCP and SEO improve.
2. **Componentization**: Define repeated markup in one place and encapsulate a11y and security invariants inside the component.
3. **Automated checks**: Put linters and a11y tests in CI instead of relying on manual review alone.

## 2. Choosing How to Componentize

| Situation | Primary Choice | Rationale |
|---|---|---|
| Server-rendered site (Rails, Django, Laravel, Go, static site generators) | Template partials / macros / components (ERB partial, Jinja macro, Blade component, etc.) | Zero JS required; template auto-escaping applies |
| Already using React / Vue / Svelte, etc. | That framework's components | Mixing component models adds complexity; all HTML principles in the other references still apply |
| Design system shared across frameworks | Custom Elements (Web Components) + Declarative Shadow DOM for SSR | Standards-based; works from any framework |
| Repeating fragments cloned by JS on the same page | `<template>` + `content.cloneNode(true)` | Avoids string-concatenated `innerHTML` |

```html
<template id="row-tpl">
  <li class="row"><span class="name"></span> <button type="button" class="remove">Delete</button></li>
</template>
<script type="module" nonce="{{ csp_nonce }}">
  const tpl = document.getElementById("row-tpl");
  function addRow(list, name) {
    const node = tpl.content.cloneNode(true);
    node.querySelector(".name").textContent = name;   // Insert as text
    node.querySelector(".remove").setAttribute("aria-label", `Delete ${name}`);
    list.append(node);
  }
</script>
```

## 3. Web Components and Declarative Shadow DOM (DSD: Widely Available as of 2026-08)

```html
<product-card>
  <template shadowrootmode="open">
    <style>:host { display: block; } .price { font-weight: bold; }</style>
    <article>
      <slot name="title"></slot>
      <p class="price"><slot name="price"></slot></p>
      <slot></slot>
    </article>
  </template>
  <h3 slot="title">T-Shirt</h3>
  <span slot="price">$29.80</span>
  <p>100% cotton</p>
</product-card>
```

```js
class ProductCard extends HTMLElement {
  #internals = this.attachInternals();
  constructor() {
    super();
    // If the server rendered DSD, shadowRoot already exists (reuse it and attach listeners only)
    if (!this.#internals.shadowRoot) {
      this.attachShadow({ mode: "open" }).innerHTML = "...";   // Client-only fallback
    }
  }
}
customElements.define("product-card", ProductCard);
```

- `<template shadowrootmode="open">` is upgraded to a shadow root directly by the HTML parser, rendering without JS and avoiding FOUC or layout shift.
- `innerHTML` / `insertAdjacentHTML` do not parse DSD; to insert trusted HTML containing DSD from JS, use `setHTMLUnsafe()` or `Document.parseHTMLUnsafe()` (trusted HTML only).
- `<style>` and `<link rel="stylesheet">` work inside DSD (duplicate stylesheets are deduplicated). Constructable Stylesheets cannot be serialized to HTML, so they cannot be used for SSR.
- Note that the older `shadowroot` attribute was renamed to `shadowrootmode` (watch out for outdated articles).
- Prevent FOUC before upgrade: `product-card:not(:defined) > template[shadowrootmode] ~ * { display: none; }`.

**Shadow DOM Accessibility Constraints**

- ID references (`<label for>`, `aria-labelledby`, `aria-describedby`, `aria-controls`) do not cross shadow boundaries. Keep labels and inputs in the same tree, or accept `aria-label` on the component.
- Form-participating custom elements require `static formAssociated = true` and `ElementInternals` (`setFormValue`, `setValidity`). Whenever possible, keeping a native `<input>` in light DOM is simpler.
- Rule of thumb: presentational components (badges, cards, layouts) suit Shadow DOM well; form controls rarely do.

## 4. Rules for Authoring Components

- **Do not hardcode heading levels**: Correct level depends on placement—accept it as a prop (`level="3"`) or accept a heading element via a slot.
- **Do not hardcode IDs**: Rendering two instances causes duplicate IDs. Generate unique IDs via prefix/counter (or `useId()` in React).
- **Make accessible labels required props**: An icon-button component should require `label` and wire it to `aria-label`.
- **Do not accept raw HTML**: Accept plain text or structured data. If HTML is truly unavoidable, sanitize inside the component via `setHTML` / DOMPurify (`security.md`).
- **Attach events in JS, not attributes**: Components emitting `on*` attributes break strict CSP.
- **Expose `width` / `height` / `sizes` / `loading` on image components**: Provide a `priority` flag for LCP images that switches to `fetchpriority="high"` and disables lazy loading.

## 5. Compatibility Policy (Setting a Baseline Target)

| Target | Meaning | Best Fit |
|---|---|---|
| **Baseline Widely available** (default) | Supported across all core browsers for 30+ months | Public websites, enterprise apps |
| Up to Baseline Newly available | Supported in latest stable releases of all core browsers | Internal tools, managed devices, modern-browser apps |
| Year-based (e.g., "Baseline 2024") | Features that reached Newly by that year | Fixed target raised on a planned cadence |
| Limited availability | Subset of browsers only | Progressive enhancement only (`native-ui.md` Section 9) |

- For projects with many older OS devices (un-updatable iPhones, kiosks, embedded webviews), set the target from access-log browser versions.
- Document the chosen target in README or lint config so the whole team shares it.

## 6. Automated Checks in CI

| Tool | What It Checks | How to Run |
|---|---|---|
| `scripts/check_html.py` (bundled) | Mechanical a11y, security, performance, form issues | `python3 check_html.py dist/**/*.html` (zero dependencies) |
| `html-validate` | Syntax, element nesting, attribute validity, partial a11y | `npm i -D html-validate` -> `npx html-validate "dist/**/*.html"` (`.htmlvalidate.json`: `{"extends": ["html-validate:recommended"]}`) |
| `html-eslint` `use-baseline` | Elements/attributes exceeding your Baseline target | `"@html-eslint/use-baseline": ["warn", { "available": "widely" }]` (CSS: `@eslint/css` / `stylelint-plugin-use-baseline`; JS: `eslint-plugin-baseline-js`) |
| `axe-core` (`@axe-core/playwright`) | Rendered a11y (contrast, names, ARIA) | `new AxeBuilder({ page }).analyze()` in E2E tests |
| Lighthouse CI | LCP / CLS (lab), a11y, best practices | `npx @lhci/cli autorun` |
| Nu Html Checker (`vnu`) | Spec conformance (W3C validator engine) | Run locally via `vnu.jar` or Docker (never send code to public services) |

- Introduce new rules as `warn` first, fix existing violations, then promote to `error`.
- Automated checks catch only a fraction of issues—include the manual checks from `accessibility.md` Section 7 in your pre-release checklist.

Sources: https://web.dev/articles/declarative-shadow-dom , https://web-platform-dx.github.io/web-features-explorer/features/declarative-shadow-dom/ , https://html-validate.org/usage/index.html , https://html-eslint.org/docs/rules/use-baseline , https://web.dev/baseline

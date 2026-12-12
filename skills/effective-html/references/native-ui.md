# Native UI Elements (Before Rebuilding in JS)

## Contents
1. Quick Reference
2. Modals: `<dialog>`
3. Popovers: `popover`
4. Declarative Actions: Invoker Commands (`command` / `commandfor`)
5. Accordions: `<details name>`
6. Tooltips and Previews: `popover="hint"` + `interestfor` (Limited)
7. Styleable Select: `appearance: base-select` (Limited)
8. Page Transition Animations: Cross-Document View Transitions (Limited)
9. Writing Fallbacks

Status is as of 2026-11-09. Verify latest browser support before use via `baseline-status.md`.

## 1. Quick Reference

| What You Need | Use | Baseline |
|---|---|---|
| Modal dialog | `<dialog>` + `showModal()` or `command="show-modal"` | `dialog`: Widely; `command`: Newly |
| Dropdown menu, popup | `popover` (`auto`) + `popovertarget` or `command="toggle-popover"` | Newly |
| Panels that may stay open together (toasts, etc.) | `popover="manual"` | Newly |
| Disclosure | `<details><summary>` | Widely |
| Exclusive accordion (only one open at a time) | `<details name="group-name">` | Newly |
| Tooltip (opens on hover/focus) | `popover="hint"` + `interestfor` | Limited (fallback required) |
| Custom-styled `<select>` | `appearance: base-select` | Limited (degrades to native `<select>`) |
| Light-dismiss modal (click outside to close) | `<dialog closedby="any">` | Limited (unsupported in Safari; polyfillable) |
| Page transition animation | `@view-transition { navigation: auto; }` | Limited (degrades to standard navigation) |

Only build custom widgets for patterns that have no native element (tabs, comboboxes, trees, grids). Follow WAI-ARIA APG patterns when you do (`accessibility.md`).

## 2. Modals: `<dialog>`

```html
<button type="button" commandfor="confirm-cart" command="show-modal">Add to cart</button>

<dialog id="confirm-cart" aria-labelledby="confirm-cart-title">
  <h2 id="confirm-cart-title">Add to cart?</h2>
  <p>Size M — Qty 1</p>
  <form method="dialog">
    <button value="cancel">Cancel</button>
    <button value="ok" autofocus>Add</button>
  </form>
</dialog>
```

```js
const dlg = document.getElementById("confirm-cart");
dlg.addEventListener("close", () => {
  if (dlg.returnValue === "ok") addToCart();   // value of the clicked button
});
```

- Always open modals with `showModal()` (or `command="show-modal"`): outside content becomes inert, `Esc` closes it, and it renders in the top layer. Do not toggle the `open` attribute—that opens a non-modal dialog.
- Submitting `<form method="dialog">` closes the dialog and sets `returnValue` to the clicked button's `value` without submitting to a server.
- Never put `tabindex` on `<dialog>`. Put `autofocus` on the element that should receive initial focus, and include an explicit close button.
- Built-in dialog commands: `show-modal`, `close`, `request-close` (fires a cancelable `cancel` event).
- To close on backdrop click: `closedby="any"` (Limited; unsupported in Safari). If needed across all browsers, add a few lines of JS listening for `click` and calling `dlg.close()` when `e.target === dlg`.

**Which pattern to choose**: For informational dialogs (notices, detail views), use `command="show-modal"`. For confirmation before a server submission (add to cart, delete, checkout), default to intercepting `submit` below.

### Confirmation Modal Before Form Submit (POST Form + Validation + Works Without JS)

Opening via `command="show-modal"` bypasses HTML constraint validation (`required`, etc.). To confirm before submitting, intercept `submit` once and re-submit after confirmation:

```html
<form id="cart-form" action="/cart/items" method="post">
  <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
  <!-- Size radios (required), etc. -->
  <button type="submit">Add to cart</button>
</form>
<dialog id="confirm-cart" aria-labelledby="confirm-cart-title">
  <h2 id="confirm-cart-title">Add to cart?</h2>
  <form method="dialog">
    <button value="cancel">Cancel</button>
    <button value="ok" autofocus>Add</button>
  </form>
</dialog>
```

```js
const form = document.getElementById("cart-form");
const dlg = document.getElementById("confirm-cart");
let confirmed = false;
form.addEventListener("submit", (e) => {   // Fires only after constraint validation passes
  if (confirmed) return;                   // Second pass submits normally
  e.preventDefault();
  dlg.showModal();
});
dlg.addEventListener("close", () => {
  if (dlg.returnValue === "ok") { confirmed = true; form.requestSubmit(); }
});
```

Without JS, the form still submits normally without the confirmation step (core functionality is preserved).

## 3. Popovers: `popover`

```html
<button type="button" popovertarget="account-menu">Account</button>
<div id="account-menu" popover>
  <ul>
    <li><a href="/settings">Settings</a></li>
    <li><form method="post" action="/logout"><button type="submit">Log out</button></form></li>
  </ul>
</div>
```

| Value | Closes on Outside Click / Esc | Closes Other `auto` Popovers | Use Case |
|---|---|---|---|
| `auto` (default) | Yes | Yes (except nested) | Menus, popups |
| `manual` | No | No | Toasts, multiple simultaneously open panels |
| `hint` (Limited) | Yes | No (closes other `hint` popovers) | Tooltips |

- `popovertargetaction="show|hide|toggle"` (default `toggle`). From JS: `showPopover()` / `hidePopover()` / `togglePopover()`.
- Popovers are non-modal. If background interaction must be blocked, use `<dialog>`.
- `popover` adds no implicit ARIA role—use appropriate inner semantics (lists, links, buttons) for menus.
- Positioning can use CSS anchor positioning (`position-anchor` / `position-area`); verify support first.

## 4. Declarative Actions: Invoker Commands (Newly 2025-12)

```html
<button type="button" commandfor="menu" command="toggle-popover">Menu</button>
<button type="button" commandfor="dlg" command="show-modal">Open</button>
<button type="button" commandfor="player" command="--play">Play</button>
```

```js
// Custom commands (prefixed with --) fire a `command` event on the target element
document.getElementById("player").addEventListener("command", (e) => {
  if (e.command === "--play") e.target.play?.();
});
```

- Built-in commands: `show-modal`, `close`, `request-close`, `show-popover`, `hide-popover`, `toggle-popover`.
- Eliminates `onclick` attributes, making it a natural fit for strict CSP (`security.md`).
- Because it is Newly available, it can be used without a fallback under default settings (Widely target, Newly allowed). Only add a small `click` -> `showModal()` JS fallback—or open via JS from the start—when the user explicitly targets older devices or enforces strict Widely only.

## 5. Accordions: `<details name>`

```html
<details name="faq" open><summary>How much is shipping?</summary><p>Free on orders over $50.</p></details>
<details name="faq"><summary>Can I return items?</summary><p>Yes, within 7 days of delivery.</p></details>
```

- Only one `<details>` with the same `name` stays open at a time. Unsupported browsers simply allow each `<details>` to toggle independently, so no fallback is needed.
- Never nest buttons or links inside `<summary>` (creates nested interactive elements).

## 6. Tooltips and Previews: `popover="hint"` + `interestfor` (Limited)

As of 2026-11, interest invokers are supported in Chrome 149+ only, and `popover="hint"` in Chrome 151+ and Firefox 153+ (Safari unsupported).

```html
<a href="/users/42" interestfor="user-42-card">Jane Doe</a>
<div id="user-42-card" popover="hint">Jane Doe — Support Lead</div>
```

```css
a[interestfor] { interest-delay-start: 0.5s; }
```

- Opens on hover, focus, or long-press, and dismisses with `Esc`. In unsupported browsers, the link simply navigates normally. **Never put essential information only in a tooltip** (inaccessible on touch devices or unsupported browsers).
- In browsers that do not support `popover="hint"`, the invalid attribute value falls back to `manual`. When toggling via JS, feature-detect with `HTMLElement.prototype.hasOwnProperty("popover")` and `Object.hasOwn(HTMLButtonElement.prototype, "interestForElement")`.
- For supplementary descriptions, also reference the tooltip from the invoker via `aria-describedby` so screen readers still announce it in unsupported browsers or while closed.

**Minimal fallback for unsupported browsers** (opens on hover/focus, closes on `Esc` or pointer leave):

```js
if (!Object.hasOwn(HTMLButtonElement.prototype, "interestForElement")) {
  for (const inv of document.querySelectorAll("[interestfor]")) {
    const tip = document.getElementById(inv.getAttribute("interestfor"));
    if (!tip || !("showPopover" in tip)) continue;
    let timer;
    const open  = () => { clearTimeout(timer); timer = setTimeout(() => { if (!tip.matches(":popover-open")) tip.showPopover(); }, 500); };
    const close = () => { clearTimeout(timer); timer = setTimeout(() => { if (tip.matches(":popover-open")) tip.hidePopover(); }, 200); };
    inv.addEventListener("pointerenter", open);
    inv.addEventListener("pointerleave", close);
    inv.addEventListener("focus", open);
    inv.addEventListener("blur", close);
    tip.addEventListener("pointerenter", () => clearTimeout(timer));   // Keep open while hovering the card
    tip.addEventListener("pointerleave", close);
    inv.addEventListener("keydown", (e) => { if (e.key === "Escape") tip.hidePopover?.(); });
  }
}
```

- Because unsupported browsers treat `popover="hint"` as `manual`, outside clicks and `Esc` will not auto-dismiss it; the `Escape` and `pointerleave` handlers above replace that behavior.
- On touch devices, do not expect long-press tooltips—let links navigate normally (safe because essential info is never tooltip-only).
- Positioning: popovers render in the top layer centered on screen by default (regardless of DOM position). To anchor near the invoker, use CSS anchor positioning (`position-anchor` / `position-area`) inside `@supports (position-area: bottom)` (check `anchor-positioning` via `baseline-status.md`). For unsupported browsers, either accept centered placement or compute `top` / `left` from `inv.getBoundingClientRect()` on the `toggle` event—document which choice you made in your report.
- Interest invoker support lands together across `<a>`, `<button>`, and `<area>`, so checking `HTMLButtonElement.prototype` is sufficient (matching MDN).

## 7. Styleable Select: `appearance: base-select` (Limited: Chrome 135+, Safari 27+; Firefox unsupported)

```html
<label for="size">Size</label>
<select id="size" name="size">
  <button><selectedcontent></selectedcontent></button>
  <option value="s">S</option>
  <option value="m"><span class="swatch" aria-hidden="true"></span>M (Low stock)</option>
  <option value="l">L</option>
</select>
```

```css
@supports (appearance: base-select) {
  select, ::picker(select) { appearance: base-select; }
}
```

- Unsupported browsers ignore `<button>` and non-text markup inside `<option>`, falling back to a standard `<select>`. **Always convey important option information in text** (never rely on color swatches alone).
- Mark decorative icons with `aria-hidden="true"`.
- The `<button>` inside `<select>` is not a submit button (no `type` needed; `check_html.py` excludes it from `FORM002` / `A11Y009`).
- Note that SSR hydration mismatches have been reported in frameworks like React; verify behavior when using inside a framework.
- Before installing a JS dropdown library, check whether customizable `<select>` (with native fallback) is sufficient.

## 8. Cross-Document View Transitions (Limited: Chrome 126+, Safari 18.2+; Firefox unsupported)

```css
@view-transition { navigation: auto; }   /* Include in both source and destination CSS */
@media (prefers-reduced-motion: reduce) {
  @view-transition { navigation: none; }
}
```

- Applies only to same-origin navigations; unsupported browsers perform standard navigation.
- If the only reason to adopt an SPA router is page-transition animation, check whether an MPA with `@view-transition` suffices.

## 9. Writing Fallbacks

| Situation | Policy |
|---|---|
| Degrades naturally to standard behavior (`details name`, `base-select`, view transitions, speculation rules, `interestfor` on links) | Use directly; never depend on it for essential information or functionality |
| Fails to function when unsupported (`command`, `closedby`, `popover="hint"` toggle) | Feature detection + a few lines of JS, or an established polyfill; if older devices are a high share, make JS the primary path |
| New CSS features | Wrap in `@supports` with traditional styles outside |

```js
// Feature detection examples
const hasCommand    = "command" in HTMLButtonElement.prototype;
const hasPopover    = HTMLElement.prototype.hasOwnProperty("popover");
const hasClosedBy   = "closedBy" in HTMLDialogElement.prototype;
const hasInterest   = Object.hasOwn(HTMLButtonElement.prototype, "interestForElement");
const hasSetHTML    = "setHTML" in Element.prototype;
const hasSpecRules  = HTMLScriptElement.supports?.("speculationrules") ?? false;
const hasBaseSelect = CSS.supports("appearance", "base-select");
const hasHint       = (() => { const d = document.createElement("div"); d.setAttribute("popover", "hint"); return d.popover === "hint"; })();
```

If asked for "identical look and behavior in all browsers", explain that Limited features cannot guarantee that, and propose "works in all browsers, enhanced in supporting browsers".

Sources: https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog , https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Global_attributes/popover , https://developer.mozilla.org/docs/Web/API/Invoker_Commands_API , https://developer.mozilla.org/en-US/docs/Web/API/Popover_API/Using_interest_invokers , https://developer.mozilla.org/en-US/docs/Learn_web_development/Extensions/Forms/Customizable_select , https://developer.chrome.com/docs/web-platform/view-transitions/cross-document

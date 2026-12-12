# Forms

## Contents
1. Basics
2. `type` / `inputmode` / `enterkeyhint`
3. `autocomplete` Token Quick Reference
4. Use-Case Templates (Login, Registration, OTP, Address, Checkout)
5. Validation and Error Display
6. What Not to Do

## 1. Basics

```html
<form action="/contact" method="post" novalidate>
  <div>
    <label for="email">Email address <span aria-hidden="true">*</span></label>
    <input id="email" name="email" type="email" autocomplete="email" required
           aria-describedby="email-hint">
    <p id="email-hint">Used for replies.</p>
  </div>
  <fieldset>
    <legend>Preferred contact method</legend>
    <label><input type="radio" name="via" value="mail" checked> Email</label>
    <label><input type="radio" name="via" value="tel"> Phone</label>
  </fieldset>
  <button type="submit">Send</button>
</form>
```

- Give every input a visible `<label>` (`placeholder` is not a replacement—it disappears as soon as typing begins).
- Group related options with `<fieldset>` + `<legend>`.
- Always set `type` on `<button>` elements inside `<form>` (the default is `submit`; omitting `type="button"` triggers accidental submission).
- Mark required fields with `required` and indicate them clearly in the label (do not rely on color or `*` alone).
- Add `novalidate` only when implementing custom JS error presentation (Section 5).

## 2. `type` / `inputmode` / `enterkeyhint`

| Input | Markup |
|---|---|
| Email | `type="email" autocomplete="email"` |
| Phone | `type="tel" autocomplete="tel"` |
| URL | `type="url"` |
| Search | `type="search" enterkeyhint="search"` (inside `<search>`) |
| Quantity (stepper makes sense) | `type="number" min max step` |
| Digit sequences (postal code, card number, member ID) | `type="text" inputmode="numeric"` (`type="number"` strips leading zeros and changes on mouse-wheel scroll) |
| Date | `type="date"` (for distant dates like birthdays, separate year/month/day selects or numeric inputs can be easier) |
| Multi-line text | `<textarea>` |

- `inputmode` only hints the virtual keyboard (`numeric`, `decimal`, `tel`, `email`, `url`, `search`), and `enterkeyhint` only hints the Enter key label (`enter`, `done`, `go`, `next`, `previous`, `search`, `send`). Neither performs validation.

## 3. `autocomplete` Token Quick Reference

| Field | Token |
|---|---|
| Full name / family / given | `name` / `family-name` / `given-name` |
| Email / phone | `email` / `tel` |
| Username | `username` |
| Current password | `current-password` |
| New password (registration / change) | `new-password` (enables browser password generation and saving) |
| One-time code | `one-time-code` |
| Passkey | Append `webauthn` (e.g., `username webauthn`) |
| Postal code / state / city / street line | `postal-code` / `address-level1` / `address-level2` / `address-line1` (`street-address` is for multi-line `<textarea>`) |
| Country | `country` / `country-name` |
| Company | `organization` |
| Card number / name / expiry / CSC | `cc-number` / `cc-name` / `cc-exp` / `cc-csc` |
| Shipping vs. billing | Prefix with `shipping` / `billing` (e.g., `shipping postal-code`) |
| Multiple address sets | Prefix with `section-<name>` first (e.g., `section-gift shipping postal-code`) |

Token order: `section-*` -> `shipping`/`billing` -> field token -> `webauthn`. Applying accurate `autocomplete` tokens for user-personal fields is also required by WCAG 1.3.5 (Identify Input Purpose, AA).

## 4. Use-Case Templates

**Login (both passkey and password)**

```html
<form action="/login" method="post">
  <label for="username">Email address</label>
  <input id="username" name="username" type="email" autocomplete="username webauthn" required>
  <label for="password">Password</label>
  <input id="password" name="password" type="password" autocomplete="current-password" required>
  <button type="submit">Log in</button>
</form>
```

```js
// Surface passkeys in autofill suggestions (conditional mediation)
if (window.PublicKeyCredential?.isConditionalMediationAvailable &&
    await PublicKeyCredential.isConditionalMediationAvailable()) {
  const cred = await navigator.credentials.get({
    publicKey: await fetchChallengeFromServer(),   // challenge and rpId are issued by the server
    mediation: "conditional",
  });
}
```

**Registration / Password Change**: Use `autocomplete="new-password"`. Prefer a show/hide toggle (`<button type="button" aria-pressed="false">Show</button>`) over a second confirmation input. Never disable pasting passwords (WCAG 3.3.8).

**One-Time Code**

```html
<label for="otp">Verification code (6 digits)</label>
<input id="otp" name="otp" type="text" inputmode="numeric" autocomplete="one-time-code"
       pattern="[0-9]{6}" maxlength="6" required>
```

Do not split into six separate single-digit inputs (breaks pasting and SMS/OS autofill).

**Address**: Order `postal-code` -> `address-level1` -> `address-level2` -> `address-line1` -> `address-line2`. Even when auto-filling from postal code, keep fields editable by the user.

**Payment**: `cc-number` (`inputmode="numeric"`), `cc-exp`, `cc-csc`, `cc-name`. Payment fields are commonly embedded via a payment provider's `<iframe>`; follow the iframe guidance in `security.md`.

## 5. Validation and Error Display

- Start with native HTML constraints (`required`, `type`, `min`/`max`, `pattern`, `maxlength`). They work without JS, and JS can reuse them via `checkValidity()` / `validity`.
- Always repeat validation on the server (client-side validation is for UX, not security).
- Custom error presentation:

```html
<label for="zip">Postal code</label>
<input id="zip" name="zip" inputmode="numeric" autocomplete="postal-code"
       pattern="[0-9]{3}-?[0-9]{4}" required aria-describedby="zip-error" aria-invalid="true">
<p id="zip-error" class="error">Enter a postal code in the format 123-4567.</p>
```

- Error messages should state **what** is wrong and **how** to fix it (WCAG 3.3.1 / 3.3.3). Place them near the input and connect them with `aria-describedby`.
- On failed submit, either display an error summary at the top or move focus to the first invalid input.
- Do not show errors on every keystroke while typing; validate on `blur` / `change` or on submit.

## 6. What Not to Do

- Use `placeholder` alone as a label.
- Put `autocomplete="off"` on password fields or entire forms (most browsers ignore it and it only hinders password managers). Reserve `off` for one-off fields like CAPTCHAs.
- Block `paste` events.
- Build submit buttons with `<div>` or `<span onclick>`.
- Auto-advance focus between inputs without user action.
- Use `method="get"` for state-changing operations.

Sources: https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Attributes/autocomplete , https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/ , https://web.dev/learn/forms/autofill

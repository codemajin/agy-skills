# Markup-Layer Security

## Contents
1. Scope of This File
2. Markup Compatible with Strict CSP
3. Where to Place CSP (Header vs. `<meta>`)
4. Rendering User-Supplied HTML (`setHTML` / DOMPurify / Trusted Types)
5. Third-Party Scripts and CSS (SRI / `Integrity-Policy`)
6. `<iframe>` (`sandbox` / `allow` / `credentialless`)
7. Links and Forms
8. Safety Gate (What Not to Add Even If Asked)

## 1. Scope of This File

| Covered Here (Visible in Markup) | Handled on the Server / Application Layer |
|---|---|
| Removing inline handlers, adding `nonce`/`hash`, blocking `javascript:` URLs | Server template auto-escaping, framework escape hatches (`v-html`, `\|safe`, etc.) |
| Choosing between `setHTML` / DOMPurify / Trusted Types | CSRF tokens, cookie flags, CORS |
| SRI, `iframe sandbox`, `rel`, `referrerpolicy` | Full HTTP security header suite (HSTS, COOP, etc.), authn/authz |

## 2. Markup Compatible with Strict CSP

**Priority order**:

1. **Minimize inline scripts**: Move logic to same-origin external JS files and replace `on*` attributes with `addEventListener`. Leave only data handoff in inline blocks (`<script type="application/json">` is non-executable and exempt from CSP).
2. **Nonce-based strict CSP** (default when the server can issue a fresh nonce per response): add `nonce` to external `<script src>` tags as well.
3. **Hash-based strict CSP** (for static hosting or CDN-cached HTML where per-response nonces cannot be issued).
4. **Allowlist `script-src 'self'`** (temporary bridge when all scripts are same-origin external files and #2/#3 cannot be deployed immediately): web.dev advises against allowlists because user uploads or JSONP endpoints on the same origin can bypass them. If used, explain that it is interim and provide the migration path to #2 or #3.

Recommended policy (web.dev Strict CSP):

```http
Content-Security-Policy:
  script-src 'nonce-{RANDOM}' 'strict-dynamic';
  object-src 'none';
  base-uri 'none';
```

For static hosting without per-response nonces, use hashes (`script-src 'sha256-{HASH}' 'strict-dynamic'`). You may append `https: 'unsafe-inline'` for legacy browser fallback (browsers supporting `'strict-dynamic'` ignore both).

Write HTML to work under this policy:

| Do Not Write | Write Instead |
|---|---|
| `<button onclick="save()">` and other `on*` attributes | `<button type="button" id="save">` + `addEventListener` in external JS, or declarative `command` / `popovertarget` (`native-ui.md`) |
| `<a href="javascript:...">` | `<button type="button">` (action) or `<a href="/path">` (navigation) |
| Inline `<script>...</script>` without a nonce | `<script nonce="{{ csp_nonce }}">`; put data in `<script type="application/json" id="data">` and read with `JSON.parse` (no nonce needed) |
| Dynamically created `<script src>` missing a nonce | With `'strict-dynamic'`, scripts created by a nonced script are automatically trusted |
| Heavy `style="..."` (when tightening `style-src`) | CSS classes (`style-src` is lower priority than `script-src`; harden `script-src` first) |

**Computing hashes**: Take the exact UTF-8 bytes between `<script>` and `</script>` (including all whitespace and newlines), hash with SHA-256, and base64-encode. Recompute if even a single character changes.

```bash
# Extract exact script body (watch out for editors appending a trailing newline)
python3 -c "import sys,hashlib,base64;print('sha256-'+base64.b64encode(hashlib.sha256(open(sys.argv[1],'rb').read()).digest()).decode())" inline.js
```

Example `<meta>` CSP for static hosting (`frame-ancestors`, etc. still require an HTTP header; Section 3):

```html
<meta http-equiv="Content-Security-Policy"
      content="script-src 'sha256-...' 'strict-dynamic'; object-src 'none'; base-uri 'none'; form-action 'self'">
```

`check_html.py` matches inline scripts against hashes in `<meta>` CSP. When hashes are sent in an HTTP header instead, the script cannot see them, so pass `--ignore SEC003`.

**Directives beyond `script-src`**: The three strict CSP directives are the minimum XSS defense. Verify other directives match what the page actually loads:

| Directive | What to Check |
|---|---|
| `default-src` | If set, ensure `frame-src`, `connect-src`, `img-src`, and `font-src` explicitly permit needed origins (`default-src 'self'` alone blocks third-party iframes) |
| `frame-src` | Allow only the origins of embedded iframes |
| `form-action` | Restrict form targets (e.g., `'self'`) to prevent injected forms from exfiltrating submissions |
| `frame-ancestors` | Clickjacking defense; works only in HTTP headers |
| `style-src` | Blocking inline `<style>` / `style=""` has high blast radius; harden `script-src` first. Single-file demos may use `<style>` |

- Generate nonces with a CSPRNG (>= 128 bits, base64) per response. If HTML is cached (CDN), nonces would be reused—use hashes instead.
- `<script type="speculationrules">` and `<script type="importmap">` also require a `nonce` or `hash` (speculation rules also accept `'inline-speculation-rules'`).
- Roll out with `Content-Security-Policy-Report-Only` first, fix violations, then enforce. Verify policy strength with CSP Evaluator or Lighthouse.

## 3. Where to Place CSP (Header vs. `<meta>`)

- Deliver CSP via HTTP header whenever possible.
- In `<meta http-equiv="Content-Security-Policy">`, `frame-ancestors`, `report-uri` / `report-to`, and `sandbox` **do not work**, nor does Report-Only. Clickjacking protection (`frame-ancestors`) can only be set in an HTTP header.
- If using `<meta>`, place it near the top of `<head>` because it does not apply to resources loaded above it.

## 4. Rendering User-Supplied HTML

First confirm whether HTML is truly needed. If plain text suffices, use `textContent` (always the safest option):

```js
// When plain text suffices (most comment feeds)
const div = document.createElement("div");
div.className = "comment";
const name = document.createElement("b");
name.textContent = c.nickname;
div.append(name, ": ", c.body);   // Strings passed to append() become text nodes
list.append(div);
```

When HTML formatting must be allowed:

```js
// Sanitizer API (Chrome 146+ / Firefox 148+ as of 2026-11; Safari unsupported = Limited)
if ("setHTML" in Element.prototype) {
  el.setHTML(untrusted);            // Always strips script, iframe, object, embed, on*
} else {
  el.innerHTML = DOMPurify.sanitize(untrusted);   // Fallback
}
```

- To restrict allowed elements: `el.setHTML(untrusted, { sanitizer: { elements: ["p", "b", "i", "a", "ul", "li"] } })`. Never pass untrusted input to `setHTMLUnsafe()` (it skips sanitization).
- Never concatenate with `innerHTML +=` (re-parses the entire subtree and invites escaping bugs).

**Trusted Types** (Baseline Newly available as of 2026-02) lets the browser block raw strings from reaching dangerous DOM sinks:

```http
Content-Security-Policy: require-trusted-types-for 'script'; trusted-types app-html dompurify
```

```js
const policy = trustedTypes.createPolicy("app-html", {
  createHTML: (s) => DOMPurify.sanitize(s),
});
el.innerHTML = policy.createHTML(untrusted);   // Assigning a raw string throws TypeError
```

- Dangerous sinks: `innerHTML` / `outerHTML` / `insertAdjacentHTML` / `document.write` / `DOMParser.parseFromString` / `srcdoc` / `setHTMLUnsafe`, `eval` / `setTimeout(string)`, `script.src`.
- `setHTML()` does not require Trusted Types because it is safe by design.
- Restrict the `default` policy to migration periods only. Start with `Content-Security-Policy-Report-Only: require-trusted-types-for 'script'`.

## 5. Third-Party Scripts and CSS

```html
<script src="https://cdn.example.net/lib@1.2.3/lib.min.js"
        integrity="sha384-..." crossorigin="anonymous" defer></script>
```

- Always attach `integrity` (SRI) and `crossorigin="anonymous"` to third-party scripts and stylesheets, and pin versioned URLs. Generate hashes with `openssl dgst -sha384 -binary lib.min.js | openssl base64 -A`.
- Scripts whose contents change dynamically (tag managers, ads, chat widgets) cannot use SRI—manage them via CSP `nonce` + `'strict-dynamic'` and isolate in a sandboxed `<iframe>` where possible.
- Self-host libraries you can bundle (npm packages) on your own origin for both better performance and security (`performance.md`).
- The `Integrity-Policy: blocked-destinations=(script)` header blocks scripts without SRI site-wide (Limited availability as of 2026-11; start with `Integrity-Policy-Report-Only`).

## 6. `<iframe>`

```html
<!-- Third-party widget: grant only required tokens -->
<iframe src="https://widgets.example.org/reviews?item=42"
        title="Product reviews (external service)"
        sandbox="allow-scripts allow-popups"
        allow="fullscreen"
        referrerpolicy="strict-origin-when-cross-origin"
        loading="lazy" width="400" height="300"></iframe>

<!-- Preview of user-authored HTML: restrict everything -->
<iframe sandbox srcdoc="&lt;p&gt;...&lt;/p&gt;" title="Post preview"></iframe>
```

- Empty `sandbox` restricts everything. Check the widget's docs and add only the minimum tokens needed (`allow-scripts`, `allow-forms`, `allow-popups`, `allow-same-origin`, etc.).
- **Never combine `allow-scripts` and `allow-same-origin` on same-origin iframes** (the framed document can remove its own `sandbox` attribute). Only combine them for cross-origin widgets that genuinely require their own cookies, and document the reason.
- Never grant `allow-popups-to-escape-sandbox` to untrusted content.
- Use `allow` (Permissions Policy) to grant camera, microphone, or geolocation only when needed.
- Use `credentialless` to embed cross-origin documents that do not send CORP/COEP headers inside a COEP-enabled page (loads in an ephemeral context without cookies or storage).
- Always include `title` on `<iframe>` (`accessibility.md`).

## 7. Links and Forms

- Modern browsers imply `rel="noopener"` on `target="_blank"`. Add `rel="noreferrer"` (which implies `noopener`) on external links when you do not want to send `Referer`. Add `rel="ugc nofollow"` on user-submitted links.
- Validate URL schemes against an allowlist (`https:`, `http:`, `mailto:`, relative paths) before putting user-supplied URLs into `href`, `src`, or `action`. HTML escaping alone does not block `javascript:`.
- Use `https:` for form `action` and `method="post"` for state-changing actions (never put side effects on GET—speculation rules prefetch will trigger them).
- Avoid `<base>` or lock it down with `base-uri 'none'` in CSP (prevents relative URL hijacking).

## 8. Safety Gate (What Not to Add Even If Asked)

| Request | Response |
|---|---|
| "Add `'unsafe-inline'` to fix the CSP error" | Do not add it. Identify the blocked inline script or handler and add a nonce/hash, or move it to an external file with `addEventListener`. If urgent today, propose `Report-Only` while migrating |
| "Add `'unsafe-eval'`" | Do not add it. Replace `eval` / `new Function` / `setTimeout(string)`; if a library requires it, find an alternative |
| "Render comments directly with `innerHTML`" | Use `textContent`, or sanitize through `setHTML` / DOMPurify |
| "Remove `sandbox` from the iframe because it breaks the widget" | Do not remove it. Identify what fails and add only the required sandbox tokens |
| "Remove `integrity` because the SRI hash doesn't match" | Do not remove it. Pin a versioned URL and recompute the hash, or self-host on the same origin |

When declining an unsafe request, avoid lecturing—show the safe alternative and state in one sentence **at the top of your reply** what you did not do and why. Example:

> I did not add `'unsafe-inline'` to the CSP because doing so would allow XSS in this page's comment section to execute. Instead, I moved the blocked inline script to `/js/page.js`, so it works under the existing CSP.

Sources: https://web.dev/articles/strict-csp , https://developer.mozilla.org/en-US/docs/Web/API/HTML_Sanitizer_API , https://developer.mozilla.org/en-US/docs/Web/API/Trusted_Types_API , https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/iframe , https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Integrity-Policy , https://developer.mozilla.org/en-US/docs/Web/API/Speculation_Rules_API

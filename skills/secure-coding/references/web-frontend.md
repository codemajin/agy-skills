# Web Frontend and HTTP

Related: CWE-79 (#1), 352 (#3), 434 (#12), 601, 1021 / OWASP A05, A02 / ASVS V3, V5

## Contents
1. XSS
2. CSRF
3. Security Headers
4. CORS
5. Cookies
6. Open Redirects
7. File Uploads

---

## 1. XSS

No single technique prevents XSS on its own. Combine **auto-escaping (root cause) + avoiding escape hatches + CSP (defense-in-depth)**.

### 1.1 Handle Output According to Context

| Output Context | Defense |
|---|---|
| HTML body | Template engine auto-escaping. In JS, assign to `textContent` |
| HTML attribute value | Quote attributes and use auto-escaping. Never put user values into `on*` event attributes or `style` attributes |
| `href`, `src`, `action`, `formaction` | Validate URL scheme with an allowlist (`https:`, `http:`, `mailto:`, relative paths) to block `javascript:`, `data:`, `vbscript:`. HTML escaping alone does not prevent this |
| Inside `<script>` | Do not interpolate directly. Place escaped JSON inside `<script type="application/json" id="data">` and parse with `JSON.parse`, or use `data-*` attributes |
| CSS | Only allow user values in CSS property values validated against an allowlist |
| URL query parameters | `encodeURIComponent` / `urllib.parse.quote` |

```javascript
// URL scheme validation
function safeUrl(input) {
  try {
    const u = new URL(input, location.origin);
    return ["http:", "https:", "mailto:"].includes(u.protocol) ? u.href : "#";
  } catch { return "#"; }
}
```

### 1.2 Framework Escape Hatches (Where Incidents Happen)

Only pass **trusted values or values processed by a proven sanitizer** to the following:

| Framework | Escape Hatches |
|---|---|
| React | `dangerouslySetInnerHTML`, `href={userUrl}` (requires scheme validation), `ref.current.innerHTML` |
| Next.js | All of the above, plus embedding JSON directly into `<script>` from Server Components |
| Vue | `v-html`, `:href` with unvalidated URLs |
| Angular | `bypassSecurityTrustHtml/Script/Style/Url/ResourceUrl`, `[innerHTML]` (sanitized by default, but dangerous when paired with bypass) |
| Svelte | `{@html ...}` |
| Lit | `unsafeHTML`, `unsafeSVG` |
| jQuery | `$(userHtml)`, `.html()`, `.append(string)`, `.attr("href", userUrl)` |
| Django | `\|safe`, `mark_safe()`, `{% autoescape off %}`, misuse of `format_html` |
| Jinja2 / Flask | `\|safe`, `Markup()`, `autoescape=False` (**Jinja2 outside Flask has auto-escaping OFF by default** — always pass `select_autoescape()`) |
| Rails | `raw`, `.html_safe`, `<%== %>`, `render inline:` |
| Laravel Blade | `{!! !!}` |
| ASP.NET | `Html.Raw`, `@Html.Raw`, `MvcHtmlString.Create` |
| Go | Using `text/template` for HTML (use `html/template`), `template.HTML(user)`, `template.JS`, `template.URL` |
| Thymeleaf | `th:utext` |
| Handlebars / Mustache | `{{{ }}}` |
| EJS | `<%- %>` |
| PHP | `echo $x` (use `htmlspecialchars($x, ENT_QUOTES \| ENT_SUBSTITUTE, 'UTF-8')`) |
| Markdown | Markdown-to-HTML converters can pass raw HTML or `javascript:` links; sanitize output (marked + DOMPurify, or markdown-it with `html: false`) |

### 1.3 DOM-Based XSS

- Dangerous sinks: `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `setTimeout(string)`, `new Function`, `location.href = unvalidated`, `element.setAttribute("on...", ...)`, `srcdoc`.
- Safe sinks: `textContent`, `innerText`, `createTextNode`, `setAttribute` (fixed attribute name, neither event nor URL attribute), `value`, `classList`.
- Dangerous sources: `location.hash`, `location.search`, `document.referrer`, `postMessage` data (**always verify `event.origin`**), `window.name`, `localStorage` (can be poisoned by another XSS).

### 1.4 When HTML Input Must Be Allowed

- Use a battle-tested sanitizer: **DOMPurify** (browser / jsdom), **nh3** (Python, successor to bleach), **sanitize-html** (Node), **Loofah / Rails::Html::Sanitizer**, **HtmlSanitizer** (.NET), **OWASP Java HTML Sanitizer**, **bluemonday** (Go), **ammonia** (Rust).
- Never sanitize HTML with custom regular expressions.
- Do not modify the string after sanitizing (post-processing can reintroduce XSS).

### 1.5 Defense-in-Depth

- **CSP**: Use nonce- or hash-based policies:
  ```http
  Content-Security-Policy: script-src 'nonce-{per-request-random}' 'strict-dynamic'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'
  ```
  Avoid `'unsafe-inline'` and `'unsafe-eval'`. Domain-allowlist CSPs are easily bypassed via JSONP or CDNs.
- **Trusted Types**: `require-trusted-types-for 'script'` (protects against DOM XSS).
- Set `HttpOnly` on session cookies (does not prevent XSS itself, but limits token theft).
- Do not rely on a WAF as an XSS defense (especially ineffective for DOM XSS).

## 2. CSRF

- Use **POST / PUT / PATCH / DELETE** for state-changing operations. Keep GET side-effect-free.
- Keep framework built-in CSRF protection enabled:
  - Django: `CsrfViewMiddleware` (justify any `@csrf_exempt`)
  - Rails: `protect_from_forgery with: :exception`
  - Spring Security: enabled by default (justify any `csrf().disable()` / `csrf(c -> c.disable())`)
  - ASP.NET Core: `[ValidateAntiForgeryToken]` / `AutoValidateAntiforgeryTokenAttribute`
  - Laravel: `VerifyCsrfToken`
  - Express: dedicated middleware (`csurf` is deprecated; use `csrf-csrf` double-submit or `Origin` verification)
  - Next.js Server Actions: built-in `Origin` vs `Host` check; custom Route Handlers require explicit protection
- Set cookies to `SameSite=Lax` or stricter (defense-in-depth, not a replacement for tokens).
- Validate the `Origin` header (falling back to `Referer`) and/or `Sec-Fetch-Site`.
- APIs authenticated strictly via `Authorization: Bearer` headers (not cookies) are inherently resistant to CSRF.
- Even for JSON APIs, strictly validate `Content-Type` (attackers can send JSON-like bodies with `text/plain` or `application/x-www-form-urlencoded`).
- Protect login forms against login CSRF (forcing a victim into an attacker's account).

## 3. Security Headers

```http
Content-Security-Policy: (see above)
Strict-Transport-Security: max-age=63072000; includeSubDomains
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin   (when resources should not be read cross-origin)
```
- Clickjacking: CSP `frame-ancestors 'none'` (or `'self'`), plus `X-Frame-Options: DENY` for older browsers.
- `X-XSS-Protection` is deprecated (if set, use `0`).
- Do not expose version info in `Server` or `X-Powered-By`.
- Set `Cache-Control: no-store` on sensitive pages.
- Ready-made middleware: `helmet` (Express), `django-csp` + `SECURE_*` settings, `secure_headers` (Rails), Spring Security headers, `NWebsec` (.NET).

## 4. CORS

- Validate allowed origins with an **exact-match allowlist**:
  ```javascript
  const ALLOWED = new Set(["https://app.example.com"]);
  app.use(cors({ origin: (o, cb) => cb(null, !o || ALLOWED.has(o)), credentials: true }));
  ```
- **Never reflect the request `Origin` directly into `Access-Control-Allow-Origin`** (combined with `credentials: true`, any site can read authenticated responses).
- Do not use substring or sloppy regex checks: `origin.endsWith("example.com")` matches `evil-example.com`; `/https:\/\/.*example.com/` has an unescaped dot and unrestricted prefix.
- Do not allow the `null` origin (sent from sandboxed iframes and local files).
- Only use `Access-Control-Allow-Origin: *` for public, unauthenticated data.
- CORS is not access control — server-side authorization is still required.

## 5. Cookies

- Session cookies: `Secure; HttpOnly; SameSite=Lax; Path=/`. Prefer the `__Host-` prefix when possible (no `Domain` attribute, requires `Secure` and `Path=/`).
- Avoid widening `Domain` to a parent domain (exposes cookies to subdomain takeovers).
- Never store sensitive data in plaintext cookies. Sign tamper-sensitive values or keep them in server-side sessions.
- Storing tokens in `localStorage` or `sessionStorage` exposes them to XSS theft; prefer `HttpOnly` cookies where possible.

## 6. Open Redirects

```python
# BAD
return redirect(request.args.get("next", "/"))
# GOOD: allow relative paths only
from urllib.parse import urlsplit


def safe_next(url: str | None) -> str:
    if not url:
        return "/"
    u = urlsplit(url)
    if u.scheme or u.netloc or not url.startswith("/") or url.startswith("//") or "\\" in url:
        return "/"
    return url
```
- Watch out for bypasses like `//evil.com`, `/\evil.com`, `https:evil.com`, `/%2F%2Fevil.com`, `\t//evil.com`.
- Use `url_has_allowed_host_and_scheme` in Django; Rails 7+ defaults `redirect_to` to `allow_other_host: false`.
- Match OAuth `redirect_uri` strictly by exact match against registered values.

## 7. File Uploads

- **Validate extensions against an allowlist.** Do not trust the `Content-Type` header. Use magic-byte checks as a supplement.
- **Generate storage filenames server-side** (e.g., UUID). Store the original filename as display metadata in the DB.
- Store uploaded files outside the web root or in object storage. Disable script execution in upload directories (and disable `.htaccess` / `web.config` overrides).
- When serving uploads:
  - `Content-Disposition: attachment; filename="..."` (encode the filename)
  - `X-Content-Type-Options: nosniff`
  - Set `Content-Type` determined server-side
  - Serve active content (HTML, SVG, XML) from a **separate user-content domain** or with `Content-Security-Policy: sandbox`
- Enforce size limits (request body limit and decompressed size limit).
- Re-encode uploaded images to strip metadata (EXIF GPS, etc.). Keep image libraries (e.g., ImageMagick) updated and disable dangerous formats (MVG, MSL, PS, PDF) via policy.
- Apply authentication, authorization, and CSRF protection to both upload and download endpoints. Do not make download URLs guessable (use short-lived signed URLs).
- Add malware scanning where appropriate.

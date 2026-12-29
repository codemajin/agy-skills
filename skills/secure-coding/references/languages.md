# Dangerous APIs and Safe Alternatives by Language and Framework

Check the section for the language you are writing. For deeper rationale and defenses for each item, see the referenced files.

## Contents
- Python (Django / Flask / FastAPI)
- JavaScript / TypeScript (Node.js / Express / Next.js / React)
- Java / Kotlin (Spring)
- Go
- C# / .NET (ASP.NET Core)
- PHP (Laravel)
- Ruby (Rails)
- Rust
- C / C++
- Shell Scripts

---

## Python

| Dangerous | Safe Alternative |
|---|---|
| `cursor.execute(f"...{x}...")`, `"..." % x`, `.format()` | `cursor.execute("... %s", (x,))` (DB-API placeholders; `?` for sqlite3) |
| `os.system`, `os.popen`, `subprocess.*(..., shell=True)` | `subprocess.run([...], check=True, timeout=...)` |
| `eval`, `exec`, `compile`, `__import__(user)` | `ast.literal_eval`, allowlist dict |
| `pickle`, `dill`, `shelve`, `marshal`, `jsonpickle`, `yaml.load`, `torch.load(weights_only=False)`, `numpy.load(allow_pickle=True)` | `json`, `yaml.safe_load`, `torch.load(weights_only=True)`, safetensors |
| `xml.etree`, `xml.dom.minidom`, `lxml` (for untrusted XML) | `defusedxml` |
| `tarfile.extractall()` (no filter), `zipfile.extractall()` (unchecked paths) | `extractall(filter="data")` (3.12+), per-entry path validation |
| `random` (for tokens, etc.) | `secrets` |
| `hashlib.md5` / `sha1` (for passwords or signatures) | `argon2-cffi`, `hmac` + `sha256` |
| `requests.*(verify=False)`, `ssl._create_unverified_context` | Specify a CA bundle |
| `requests.*()` (no timeout) | `timeout=(3.05, 10)` |
| `tempfile.mktemp` | `tempfile.mkstemp`, `NamedTemporaryFile` |
| `os.path.join(base, user)` without verification | `Path.resolve()` + `is_relative_to` |
| `assert` for security checks | `if ...: raise` |
| `jinja2.Template(user)`, `render_template_string(user)` | Fixed template + variables |
| `jinja2.Environment()` (no autoescape specified) | `Environment(autoescape=select_autoescape())` |
| `re.compile(user)` | `re.escape(user)`, input length limit |

**Django**: Watch for `raw()` / `extra()` / `RawSQL` + string formatting, `mark_safe` / `|safe` / `{% autoescape off %}`, `@csrf_exempt`, `DEBUG = True`, `ALLOWED_HOSTS = ["*"]`, hardcoded `SECRET_KEY`, DRF `fields = "__all__"` or `permission_classes = [AllowAny]`, and `Model.objects.get(id=...)` without checking ownership. Run `python manage.py check --deploy` for production checks.

**Flask**: Watch for `app.run(debug=True)`, `render_template_string` with user input, hardcoded `SECRET_KEY`, `send_file(user_path)` (use `send_from_directory`), and `redirect(request.args["next"])`.

**FastAPI**: Watch for returning ORM objects without `response_model` (leaks internal fields), verifying auth `Depends` is enforced per router, and combining `allow_origins=["*"]` with `allow_credentials=True`.

**Tools**: Bandit, Ruff `S` rules (flake8-bandit), Semgrep, `pip-audit`.

## JavaScript / TypeScript

| Dangerous | Safe Alternative |
|---|---|
| Building SQL with template literals | Placeholders (`$1`, `?`), Prisma `$queryRaw` tagged template (never `$queryRawUnsafe`) |
| `child_process.exec`, `execSync`, `spawn(..., {shell: true})` | `execFile`, `spawn(cmd, args)` |
| `eval`, `new Function`, `setTimeout(string)`, `vm` (not a sandbox) | Avoid; if needed, use an isolated process or `isolated-vm` |
| `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` | `textContent`, DOMPurify |
| `Math.random()` (for tokens) | `crypto.randomBytes`, `crypto.randomUUID`, `crypto.getRandomValues` |
| `crypto.createCipher` (deprecated) | `createCipheriv("aes-256-gcm", ...)` |
| `===` / `==` for token comparison | `crypto.timingSafeEqual` |
| `jwt.decode` (no verification) | `jwt.verify(token, key, { algorithms: [...] })` |
| `rejectUnauthorized: false` | Specify `ca` or `NODE_EXTRA_CA_CERTS` |
| `fs.readFile(path.join(dir, user))` | `path.resolve` then check `startsWith(base + path.sep)` |
| `require(user)`, `import(user)` | Allowlist |
| Recursive merge (`_.merge`, `_.set`, custom `deepMerge`) on user JSON | Reject `__proto__` / `constructor` / `prototype`, use `Object.create(null)` or `Map` |
| `new RegExp(user)` | Escape input, or use `re2` |
| Passing `JSON.parse` output directly into MongoDB queries | Schema validation, enforce string types |
| `res.redirect(req.query.next)` | Allow relative paths only |
| `postMessage` listener without checking `event.origin` | `if (event.origin !== EXPECTED) return;` |
| `window.open(url)` | `noopener,noreferrer` |

- **TypeScript types do not exist at runtime.** Validate external input at runtime with `zod`, `valibot`, or `ajv`. Type assertions (`as User`) are not validation.
- **Express**: Use `helmet()`, `app.disable("x-powered-by")`, `express.json({ limit })`. Misconfigured `app.set("trust proxy", ...)` lets attackers spoof `req.ip` and bypass rate limits. `cors({ origin: true, credentials: true })` reflects any Origin and is dangerous.
- **Next.js**: **Every Server Action and Route Handler is a public endpoint** — enforce authn/authz inside each one, not only in middleware (CVE-2025-29927). Props passed from Server Components to Client Components are sent to the browser (never pass secrets or unnecessary fields; use `server-only` and the Taint API). `NEXT_PUBLIC_` variables are public. Keep `next/image` `remotePatterns` tight (SSRF).
- **React**: Watch `dangerouslySetInnerHTML`, `href={userUrl}` (validate scheme), and escaping `<` when embedding JSON into `<script>` during SSR (`serialize-javascript`, etc.).
- **Tools**: ESLint + `eslint-plugin-security` / `eslint-plugin-no-unsanitized`, Semgrep, `npm audit`, Socket.

## Java / Kotlin

| Dangerous | Safe Alternative |
|---|---|
| `Statement` + string concat, JPQL / HQL / Criteria string concat | `PreparedStatement`, named parameters (`:name`), Spring Data query methods |
| `Runtime.exec(String)`, `ProcessBuilder("sh", "-c", ...)` | `ProcessBuilder(List.of(cmd, arg1, ...))` |
| `ObjectInputStream.readObject`, `XMLDecoder`, Jackson default typing | JSON DTOs, `ObjectInputFilter` |
| Default `DocumentBuilderFactory` / `SAXParserFactory` / `XMLInputFactory` / `TransformerFactory` | Disable DTDs (see XXE in `injection-and-input.md`) |
| `java.util.Random`, `Math.random` | `SecureRandom` |
| `Cipher.getInstance("AES")` (may default to ECB), `"DES"`, unauthenticated `"AES/CBC/PKCS5Padding"` | `"AES/GCM/NoPadding"` |
| `MessageDigest.getInstance("MD5")` for passwords | `Argon2PasswordEncoder`, `BCryptPasswordEncoder` |
| Trust-all `TrustManager` / `HostnameVerifier` | Add CA to truststore |
| `@RequestBody Entity` (mass assignment) | DTO + Bean Validation (`@Valid`) |
| User input in SpEL / OGNL / MVEL / `ScriptEngine` | Avoid |
| `new File(base, user)` | `Path.normalize()` + `startsWith(base)` |
| `String.equals` for token comparison | `MessageDigest.isEqual` |

- **Spring Security**: Review any `csrf().disable()`, scope of `permitAll()` (avoid overly broad `/**`), missing `@PreAuthorize` / `@Secured`, ensuring `@EnableMethodSecurity` is active, Actuator exposure (never `management.endpoints.web.exposure.include=*`), and `server.error.include-stacktrace`.
- Use Log4j 2 ≥ 2.17.1.
- **Tools**: SpotBugs + FindSecBugs, Semgrep, CodeQL, OWASP Dependency-Check.

## Go

| Dangerous | Safe Alternative |
|---|---|
| `fmt.Sprintf` for SQL | `db.QueryContext(ctx, "... $1", x)` |
| `exec.Command("sh", "-c", user)`, `exec.Command("bash", "-c", ...)` | `exec.CommandContext(ctx, "prog", args...)` |
| `text/template` for HTML | `html/template` |
| `template.HTML(user)`, `template.JS(user)`, `template.URL(user)` | Avoid (these types bypass auto-escaping) |
| `math/rand`, `math/rand/v2` (for security) | `crypto/rand` |
| `tls.Config{InsecureSkipVerify: true}` | Add CA to `RootCAs` |
| `http.Get`, `http.DefaultClient` (no timeout) | `&http.Client{Timeout: ...}` |
| `http.ListenAndServe` (no timeouts; Slowloris) | `&http.Server{ReadHeaderTimeout: 5 * time.Second, ...}` |
| `io.ReadAll(r.Body)` (unbounded) | `http.MaxBytesReader`, `io.LimitReader` |
| `filepath.Join(base, user)` without checks | `os.OpenRoot` / `os.OpenInRoot` (Go 1.24+), `filepath.IsLocal` (Go 1.20+) |
| Using raw entry names in `archive/zip` / `archive/tar` | Check `filepath.IsLocal(name)`, extract via `os.Root` |
| `_ = err`, ignoring errors | Always handle errors |
| Bypassing type safety with `unsafe`, `reflect` | Avoid |
| `==` / `bytes.Equal` for token comparison | `subtle.ConstantTimeCompare`, `hmac.Equal` |

- Decoding JSON directly into a DB model struct causes mass assignment — use a separate input struct and `json.Decoder.DisallowUnknownFields()`.
- Do not spawn unbounded goroutines per request (use a semaphore or worker pool). Propagate cancellation and timeouts via `context`.
- **Tools**: `gosec`, `govulncheck`, `staticcheck`, `go vet`, `go test -race`, `go test -fuzz`.

## C# / .NET

| Dangerous | Safe Alternative |
|---|---|
| `SqlCommand` + string concat, `FromSqlRaw($"...{x}")`, `ExecuteSqlRaw` + interpolation | `SqlParameter`, `FromSql($"...{x}")` / `FromSqlInterpolated` (auto-parameterizes interpolation), LINQ |
| `Process.Start("cmd.exe", "/c " + x)` | Add each argument to `ProcessStartInfo.ArgumentList` with `UseShellExecute = false` |
| `BinaryFormatter`, `SoapFormatter`, `NetDataContractSerializer`, `LosFormatter`, Json.NET `TypeNameHandling.All / Auto / Objects` | `System.Text.Json`, `TypeNameHandling.None` |
| `Html.Raw(user)`, `MvcHtmlString.Create` | Razor auto-escaping, `HtmlSanitizer` |
| `System.Random` | `RandomNumberGenerator` |
| `ServerCertificateCustomValidationCallback = (...) => true` | Add certificate to trust store |
| `XmlDocument` / `XmlTextReader` (older .NET Framework defaults) | `DtdProcessing = Prohibit`, `XmlResolver = null` |
| `Path.Combine(base, user)` | `Path.GetFullPath` then `StartsWith(base + Path.DirectorySeparatorChar)` |
| `MD5` / `SHA1` for passwords | ASP.NET Core Identity `PasswordHasher`, `Konscious.Security.Cryptography` (Argon2) |

- **ASP.NET Core**: Review `[AllowAnonymous]` scope, set a global authorization `FallbackPolicy` requiring authentication, enforce `[ValidateAntiForgeryToken]`, disable `UseDeveloperExceptionPage` in production, prevent mass assignment in model binding (`[Bind]` or DTOs), and never combine `AllowAnyOrigin` with `AllowCredentials`.
- **Tools**: .NET Analyzers (CA2100, CA2300 series, CA5350 series), Security Code Scan, `dotnet list package --vulnerable`.

## PHP

| Dangerous | Safe Alternative |
|---|---|
| `mysqli_query($c, "... $x")`, `$pdo->query("... $x")` | PDO prepared statements (`ATTR_EMULATE_PREPARES => false`) |
| `system`, `exec`, `shell_exec`, `passthru`, `popen`, `proc_open` (string), backticks | Avoid; if needed, `proc_open` with array (PHP 7.4+) and `escapeshellarg` |
| `eval`, `assert("string")`, `create_function`, `preg_replace('/e')` | Avoid |
| `unserialize($user)` | `json_decode`, `['allowed_classes' => false]` |
| `include` / `require` with user input (LFI / RFI) | Allowlist; `allow_url_include = Off` |
| `extract($_POST)`, `parse_str($x)` (without 2nd arg) | Extract fields explicitly |
| `==` comparison (`"0e1" == "0e2"` is true) | `===`, `hash_equals` |
| `md5($password)`, `sha1($password)` | `password_hash($p, PASSWORD_ARGON2ID)` / `password_verify` |
| `rand`, `mt_rand`, `uniqid` | `random_bytes`, `random_int` |
| `echo $x` | `htmlspecialchars($x, ENT_QUOTES \| ENT_SUBSTITUTE, 'UTF-8')` |
| `file_get_contents($userUrl)` | Validate URL (SSRF), reject `phar://` and other wrappers |

- **Laravel**: Watch for `DB::raw` / `whereRaw` / `selectRaw` + concatenation, Blade `{!! !!}`, `$guarded = []` (mass assignment; use `$fillable`), `APP_DEBUG=true`, and leaking `APP_KEY`.
- **Tools**: Psalm (taint analysis), PHPStan, `composer audit`.

## Ruby / Rails

| Dangerous | Safe Alternative |
|---|---|
| `where("name = '#{x}'")`, `find_by_sql("... #{x}")`, `order(params[:sort])`, `pluck(params[:col])` | `where(name: x)`, `where("name = ?", x)`, allowlist |
| `system("cmd #{x}")`, `` `cmd #{x}` ``, `%x{}`, `exec("...")`, `Open3.capture2("...")`, `Kernel#open("\|...")` | `system("cmd", x)`, `Open3.capture2("cmd", x)`, `File.open` |
| `eval`, `instance_eval`, `class_eval`, `send(params[:m])`, `public_send(params[:m])`, `params[:klass].constantize` | Allowlist |
| `Marshal.load`, `YAML.load` (< Psych 4), `Oj.load` | `JSON.parse`, `YAML.safe_load` |
| `raw`, `.html_safe`, `<%==`, `render inline: params[:x]`, `render file: params[:x]` | Auto-escaping, `sanitize` |
| `params.permit!`, `Model.new(params[:model])` | `params.require(:m).permit(:a, :b)` |
| `redirect_to params[:url]` | `allow_other_host: false` (Rails 7 default), relative paths only |
| `Model.find(params[:id])` (no ownership check) | `current_user.models.find(params[:id])` |
| `rand`, `Random` | `SecureRandom` |

- **Tools**: Brakeman, `bundler-audit`, RuboCop Security cops.

## Rust

- Minimize `unsafe`, encapsulate it in small modules behind safe APIs, and document invariants with `// SAFETY:` comments on every `unsafe` block.
- Avoid `unwrap()` / `expect()` / unchecked indexing `v[i]` on untrusted input (panics cause DoS). Use `?`, `get(i)`, and `ok_or`.
- Integer overflow wraps silently in release builds. Use `checked_*` / `saturating_*` / `try_from` for amounts, sizes, and indices. Watch out for truncating `as` casts.
- `std::process::Command::new("prog").arg(x)` does not invoke a shell and is safe; `Command::new("sh").arg("-c").arg(user)` is dangerous.
- Add `#[serde(deny_unknown_fields)]` to structs deserializing untrusted input with `serde`, and cap input sizes.
- SQL: use `sqlx` `query!` / `query` + `bind`, or Diesel's query builder — never build SQL with `format!`.
- Randomness: use `rand::rngs::OsRng` or `rand::thread_rng()` (CSPRNG). Never use fixed-seed RNGs for security.
- Handle secrets with `zeroize` and `secrecy`; compare with `subtle`.
- At FFI boundaries, never trust pointers or lengths coming from C.
- **Tools**: `cargo audit`, `cargo deny`, `cargo geiger`, Clippy, Miri (testing `unsafe`), `cargo fuzz`.

## C / C++

| Dangerous | Safe Alternative |
|---|---|
| `gets` | `fgets` |
| `strcpy`, `strcat`, `sprintf`, `vsprintf` | `snprintf`, `strlcpy` / `strlcat` (if available), C++ `std::string` |
| `scanf("%s")` | Specify width (`%63s`), or `fgets` + parse |
| `printf(user)`, `syslog(pri, user)` | `printf("%s", user)` |
| `strtok` | `strtok_r` / `strtok_s` |
| `atoi`, `atol` (no error detection) | `strtol` + check `errno` and `endptr` |
| `malloc(n * size)` | `calloc(n, size)`, check with `__builtin_mul_overflow` |
| `system`, `popen` | `execve` / `posix_spawn` with argument array |
| `rand`, `srand(time(NULL))` | `getrandom`, `arc4random_buf` |
| `tmpnam`, `mktemp` | `mkstemp` |
| `memcmp` for comparing secrets | `CRYPTO_memcmp`, `timingsafe_bcmp` |
| `memset` for wiping secrets (optimized away) | `explicit_bzero`, `memset_s`, `SecureZeroMemory` |

- **C++**: Use `std::unique_ptr` / `std::make_unique` over raw `new` / `delete`; use `std::vector` / `std::array` / `std::span` with bounds-checked `.at()`; use `std::string` / `std::string_view` (watch `string_view` lifetimes). Beware use-after-free and iterator invalidation (e.g., references held across `vector::push_back`).
- Set pointers to `NULL` after `free` to prevent double-free; keep ownership rules explicit.
- Watch signed/unsigned comparisons, conversions to `size_t`, and signed `int` overflow (undefined behavior).
- **Compiler hardening** (OpenSSF Compiler Options Hardening Guide):
  ```text
  -O2 -Wall -Wformat -Wformat=2 -Wconversion -Wimplicit-fallthrough -Werror=format-security
  -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3 -D_GLIBCXX_ASSERTIONS
  -fstrict-flex-arrays=3 -fstack-clash-protection -fstack-protector-strong
  -Wl,-z,nodlopen -Wl,-z,noexecstack -Wl,-z,relro -Wl,-z,now
  -Wl,--as-needed -Wl,--no-copy-dt-needed-entries
  ```
  For executables add `-fPIE -pie`, `-fcf-protection=full` on x86_64, and `-mbranch-protection=standard` on AArch64. With libc++, add `-D_LIBCPP_HARDENING_MODE=_LIBCPP_HARDENING_MODE_FAST`.
- Testing: AddressSanitizer (`-fsanitize=address`), UndefinedBehaviorSanitizer (`-fsanitize=undefined`), MemorySanitizer, and fuzzing with libFuzzer / AFL++.
- For new components, consider memory-safe languages such as Rust (per CISA / NSA guidance).
- **Tools**: `clang-tidy` (`cert-*`, `bugprone-*`), `cppcheck`, CodeQL, Coverity.

## Shell Scripts

- Always double-quote variable expansions (`"$var"`, `"$@"`). Unquoted expansions trigger word splitting and glob expansion.
- Start scripts with `set -euo pipefail`.
- Never use `eval` or execute user input as a command.
- Use `--` so arguments are not interpreted as options (`rm -- "$file"`).
- Create temporary files with `mktemp` and clean them up with `trap 'rm -f "$tmp"' EXIT`.
- Never pass secrets as command-line arguments (visible in `ps`); pass via environment variables, stdin, or a file.
- Avoid `curl ... | sh`.
- **Tools**: ShellCheck.

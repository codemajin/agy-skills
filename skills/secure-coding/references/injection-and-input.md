# Input Validation and Injection

Related: OWASP A05:2025 Injection, A01:2025 (SSRF) / CWE-89, 78, 77, 22, 94, 502, 918, 20 / ASVS V1, V2, V5

## Contents
1. Principles
2. SQL / NoSQL
3. OS Commands
4. File Paths and Archives
5. Code Evaluation and Templates
6. XML (XXE)
7. Deserialization
8. SSRF (Server-Side Request Forgery)
9. Other (Headers, Logs, CSV, Regex, Prototype Pollution)

---

## 1. Principles

- Injection happens when **data is interpreted as syntax by an interpreter**. The root-cause fix is **structural separation of data and code** (parameterization, argument arrays, auto-escaping).
- Validate input using an **allowlist** (type, length, range, character set, format, enum values). Blocklists (stripping `'` or `<script>`) always have bypasses.
- Input validation is one layer of defense-in-depth — it does not replace sink-side defenses. Do both.
- Validate **server-side**. Client-side validation is for UX only.
- **Canonicalize before validating** (URL decoding, Unicode normalization, path resolution). Validating before decoding allows bypasses. Never double-decode.
- Use typed validation libraries at system boundaries: pydantic, zod, valibot, Joi, Bean Validation, go-playground/validator, FluentValidation, dry-validation. Remember that TypeScript types do not exist at runtime.

## 2. SQL / NoSQL

```python
# BAD
cur.execute(f"SELECT * FROM users WHERE email = '{email}'")
cur.execute("SELECT * FROM users WHERE email = '%s'" % email)
# GOOD
cur.execute("SELECT * FROM users WHERE email = %s", (email,))
```
```javascript
// BAD
db.query(`SELECT * FROM orders WHERE id = ${req.params.id}`);
// GOOD
db.query("SELECT * FROM orders WHERE id = $1", [req.params.id]);
```
```go
// GOOD
row := db.QueryRowContext(ctx, "SELECT name FROM users WHERE id = $1", id)
```
```java
// GOOD
PreparedStatement ps = conn.prepareStatement("SELECT * FROM users WHERE email = ?");
ps.setString(1, email);
```

- **Identifiers (table names, column names, `ORDER BY`, `ASC`/`DESC`) cannot be parameterized.** Map them from a fixed allowlist:
  ```python
  SORTABLE = {"name": "name", "created": "created_at"}
  order_col = SORTABLE.get(params.get("sort"), "created_at")
  direction = "DESC" if params.get("dir") == "desc" else "ASC"
  ```
- For `IN (...)`, generate one placeholder per element or use an array parameter (`= ANY($1)`).
- For `LIKE`, pass the value as a parameter and separately escape `%` and `_`.
- **ORM escape hatches**: Django `raw()` / `extra()` / `RawSQL`; SQLAlchemy `text()` with f-strings; Sequelize `literal` / `query` with interpolation; Prisma `$queryRawUnsafe` / `$executeRawUnsafe` (tagged template `$queryRaw` is safe); TypeORM `query()`; Knex `whereRaw` / `raw`; ActiveRecord `where("... #{x}")` / `find_by_sql`; EF Core `FromSqlRaw` with interpolation (`FromSqlInterpolated` is safe); Hibernate HQL concatenation.
- **NoSQL (MongoDB, etc.)**: In `{"username": req.body.username}`, if the value is an object `{"$ne": null}`, that causes operator injection. Validate that values are strings (schema validation, `String(x)`, `mongo-sanitize`). Never pass strings to `$where` or `mapReduce`.
- Defense-in-depth: Use a least-privilege DB user (no DDL privileges). Never return raw DB error details.

## 3. OS Commands

1. First look for a way to **avoid running a command altogether** (use libraries for file ops, image processing, compression, etc.).
2. When spawning a process, **pass an argument array without invoking a shell**:
   ```python
   # BAD
   os.system(f"convert {src} {dst}")
   subprocess.run(f"ping -c 1 {host}", shell=True)
   # GOOD
   subprocess.run(["convert", src, dst], check=True, timeout=30)
   ```
   ```javascript
   // BAD: exec runs through a shell
   exec(`git log ${branch}`);
   // GOOD
   execFile("git", ["log", "--", branch]);
   ```
   ```go
   cmd := exec.CommandContext(ctx, "git", "log", "--", branch) // GOOD (do not use "sh", "-c")
   ```
3. **Argument injection**: Values starting with `-` can be interpreted as flags (`--upload-pack=...`, `-o ProxyCommand=...`, `--output=/etc/...`). Insert `--` to terminate options or reject leading `-`. Validate values against an allowlist (hostname, branch name format, etc.).
4. Specify executables by absolute path or use a fixed `PATH`.
5. Dangerous APIs: `os.system`, `os.popen`, `subprocess.*(shell=True)`, `commands.*`; Node `child_process.exec` / `execSync`; Java `Runtime.getRuntime().exec(String)` (unexpected tokenization); PHP `system` / `exec` / `shell_exec` / `passthru` / `popen` / backticks; Ruby backticks / `%x{}` / `system("string")` / `Open3.*("string")` / `Kernel#open("|cmd")`; Perl 2-argument `open`.
6. If a shell is truly unavoidable, quote values with `shlex.quote` / `escapeshellarg` as a last resort.

## 4. File Paths and Archives

- Best practice: **never use user input in file paths.** Look up the stored path server-side from a DB ID.
- If you must use user input, **canonicalize and verify the resolved path stays inside the base directory**:
  ```python
  from pathlib import Path
  BASE = Path("/srv/files").resolve()
  target = (BASE / user_name).resolve()
  if not target.is_relative_to(BASE):   # Python 3.9+
      raise PermissionError("invalid path")
  ```
  ```javascript
  const base = path.resolve("/srv/files");
  const target = path.resolve(base, userName);
  if (!target.startsWith(base + path.sep)) throw new Error("invalid path");
  ```
  ```go
  // Go 1.24+: also resilient against symlink escapes
  root, err := os.OpenRoot("/srv/files")
  f, err := root.Open(userName)
  ```
  ```java
  Path base = Paths.get("/srv/files").toRealPath();
  Path target = base.resolve(userName).normalize();
  if (!target.startsWith(base)) throw new SecurityException();
  ```
- Pitfalls:
  - `os.path.join("/base", "/etc/passwd")` returns `/etc/passwd` (an absolute path discards preceding segments). Node's `path.join` and `path.resolve` behave similarly.
  - String prefix check `startsWith("/srv/files")` matches `/srv/files-secret`. Include the path separator.
  - Symlinks can escape the base directory. Resolve with `realpath` / `toRealPath`, use `O_NOFOLLOW`, or use `os.Root` in Go.
  - Windows: `\`, drive letters, UNC paths (`\\server\share`), reserved device names (`CON`, `NUL`), trailing dots/spaces, Alternate Data Streams (`file.txt::$DATA`).
  - NUL bytes (`file.php\0.jpg`).
- **Archive extraction (Zip Slip)**: Verify every entry's destination stays within the base directory before writing. Reject symlink entries. Enforce limits on total uncompressed size and file count (zip bomb defense). In Python 3.12+, use `tarfile.extractall(path, filter="data")`.
- When constructing filenames from user input, allowlist `[A-Za-z0-9._-]`, reject leading `.` and `-`, and enforce a length limit.

## 5. Code Evaluation and Templates

- Never pass user data to `eval`, `exec`, `compile`, `Function()`, `setTimeout("string")`, `setInterval("string")`, `vm.runInNewContext` (Node's `vm` is not a security sandbox), PHP `eval` / `assert("string")` / `create_function` / `preg_replace` with `/e`, Ruby `eval` / `instance_eval` / `class_eval`, Java `ScriptEngine.eval`, or SpEL / OGNL / MVEL evaluators.
- If expression evaluation is required, use a dedicated safe parser (in Python, `ast.literal_eval` for literals only, or a library like `simpleeval` for expressions).
- **Dynamic dispatch**: Replace `getattr(obj, user)`, `obj.send(user)`, `constantize`, `Class.forName(user)`, `require(user)`, `importlib.import_module(user)` with an explicit allowlist map.
- **SSTI (Server-Side Template Injection)**: Never embed user input into the **template string itself**; pass it as a template variable:
  ```python
  # BAD
  render_template_string(f"<h1>Hello {name}</h1>")
  jinja2.Template(user_template).render()
  # GOOD
  render_template_string("<h1>Hello {{ name }}</h1>", name=name)
  ```
  If users must author templates, use a sandbox (`jinja2.sandbox.SandboxedEnvironment`) or logic-less templates (Mustache / Liquid).

## 6. XML (XXE)

Disable **DTDs and external entities** in your XML parser:
```java
DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
dbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
dbf.setFeature("http://xml.org/sax/features/external-general-entities", false);
dbf.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
dbf.setXIncludeAware(false);
dbf.setExpandEntityReferences(false);
```
- Python: Use `defusedxml` for untrusted XML (instead of `xml.etree`, `minidom`, or raw `lxml`; if using `lxml`, set `resolve_entities=False, no_network=True`).
- .NET: `XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null }`.
- PHP: Safe by default in libxml 2.9+; never pass `LIBXML_NOENT`.
- Node: Never pass `noent: true` to `libxmljs`.
- Remember that SVG, DOCX, XLSX, SAML, SOAP, and RSS are also XML.
- These same settings also prevent Billion Laughs (exponential entity expansion DoS).

## 7. Deserialization

**Never deserialize untrusted data in a format that encodes arbitrary object types.** Attackers can instantiate gadget chains leading to remote code execution.

| Language | Dangerous | Safe Alternative |
|---|---|---|
| Python | `pickle` / `cPickle` / `dill` / `shelve` / `marshal`, `yaml.load` (`Loader=yaml.Loader` / `UnsafeLoader` / `FullLoader`), `jsonpickle`, `torch.load(weights_only=False)`, `joblib.load`, `numpy.load(allow_pickle=True)` | JSON, `yaml.safe_load`, `torch.load(weights_only=True)`, safetensors |
| Java | `ObjectInputStream.readObject`, `XMLDecoder`, old XStream, Jackson `enableDefaultTyping` / `@JsonTypeInfo(use=CLASS)`, SnakeYAML `new Yaml()` (< 2.0) | JSON DTOs, `ObjectInputFilter` allowlist, SnakeYAML `SafeConstructor` |
| .NET | `BinaryFormatter` (removed in .NET 9), `SoapFormatter`, `NetDataContractSerializer`, `LosFormatter`, `ObjectStateFormatter`, Json.NET `TypeNameHandling` != `None` | `System.Text.Json`, typed `DataContractSerializer` |
| PHP | `unserialize`, `phar://` stream wrappers (implicitly deserialize during file ops) | `json_decode`, `unserialize($x, ['allowed_classes' => false])` |
| Ruby | `Marshal.load`, `YAML.load` (< Psych 4), `Oj.load` (object mode) | `JSON.parse`, `YAML.safe_load` |
| JS | `node-serialize`, `eval` on `serialize-javascript` output, `funcster` | `JSON.parse` |

- If you must deserialize such a format, sign it with a server-side HMAC key and verify integrity before deserializing.
- Treat ML model files (`.pkl`, `.pt`, `.joblib`) as untrusted input.

## 8. SSRF (Server-Side Request Forgery)

Applies whenever a server fetches a user-supplied URL (webhooks, URL previews, image imports, PDF generation, OAuth metadata discovery, JWT `jku` / `x5u`).

1. **Fix the destination whenever possible**: Have users pass an ID or enum instead of a full URL, construct the URL server-side, and connect only to allowlisted hosts.
2. When arbitrary external destinations are required:
   - Allow only `https` (and `http` if strictly needed). Reject `file`, `gopher`, `ftp`, `dict`, `ldap`, `jar`, `netdoc`.
   - Resolve the hostname and verify **every resolved IP** is excluded from: loopback (`127.0.0.0/8`, `::1`), private (`10/8`, `172.16/12`, `192.168/16`), link-local (`169.254/16`, `fe80::/10`), CGNAT (`100.64/10`), ULA (`fc00::/7`), `0.0.0.0/8`, multicast, and IPv4-mapped IPv6 (`::ffff:127.0.0.1`).
   - **Connect directly to the validated IP** (prevents DNS rebinding). Do not resolve separately for validation and connection. Keep the original hostname for the `Host` header and TLS SNI.
   - **Disable automatic redirect following** (or re-run the full validation on every hop).
   - Never check IPs via string matching — representations like `0x7f000001`, `2130706433`, `0177.0.0.1`, `127.1` must be normalized by a standard IP parser.
   - Enforce timeouts, response size limits, and `Content-Type` validation.
   - Do not return raw response bodies directly to users (prevents internal info disclosure).
3. Block cloud metadata endpoints (`169.254.169.254`, `fd00:ec2::254`, `metadata.google.internal`). Require IMDSv2 on AWS (hop limit 1).
4. Restrict outbound traffic at the network layer as well (egress proxy, security groups).

```python
import ipaddress, socket
from urllib.parse import urlsplit

def resolve_public_ip(url: str) -> tuple[str, str]:
    u = urlsplit(url)
    if u.scheme not in ("https",) or not u.hostname:
        raise ValueError("scheme not allowed")
    infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    ips = {ipaddress.ip_address(i[4][0]) for i in infos}
    for ip in ips:
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            raise ValueError("destination not allowed")
    return u.hostname, str(next(iter(ips)))   # Connect to this IP (with redirects disabled)
```
Existing libraries/tools: Python `advocate` (check maintenance status), Node `ssrf-req-filter` / `request-filtering-agent`, Go `code.dny.dev/ssrf`, or a dedicated egress proxy (e.g., Smokescreen).

## 9. Other

- **HTTP / Email Header Injection**: Reject values containing CR/LF (`\r`, `\n`). Use framework header APIs and email library header APIs rather than raw string concatenation.
- **LDAP / XPath**: Use library escape functions or parameterized query APIs.
- **Log Injection**: Escape newlines and use structured logging (JSON).
- **CSV / Formula Injection**: Prefix exported cells starting with `=`, `+`, `-`, `@`, tab, or CR with `'`.
- **ReDoS**: Never run regexes with nested quantifiers (`(a+)+`, `(.*a){n}`) or overlapping alternations (`(a|a)*`) on untrusted input. Cap input length. Prefer linear-time engines (RE2, Go `regexp`, Rust `regex`). In .NET, use `RegexOptions.NonBacktracking` or a match timeout. Escape user input (`re.escape`) if building a regex from it.
- **Prototype Pollution (JS)**: In recursive merge, deep copy, or path-based assignment (`_.merge`, `_.set`, custom `deepMerge`) on user JSON, reject `__proto__`, `constructor`, and `prototype` keys. Use `Object.create(null)` or `Map` for dictionaries. Reject unknown keys via schema validation.
- **Mass Assignment**: → see `auth-and-access-control.md`.
- **Integer handling**: Validate types and bounds (negative numbers, zero, upper limits) for quantities and monetary amounts.

# Go Naming

Sources: Google Go Style Decisions https://google.github.io/styleguide/go/decisions / Go Code Review Comments https://go.dev/wiki/CodeReviewComments / Effective Go https://go.dev/doc/effective_go#names / Go Wiki Errors https://go.dev/wiki/Errors / revive https://revive.run/r#var-naming

## Casing & Visibility
- Leading uppercase = exported; leading lowercase = unexported. Multi-word identifiers use
  `MixedCaps` / `mixedCaps`.
- Avoid `_` in general. Exceptions: packages imported only by generated code, `Test`/`Benchmark`/
  `Example` functions in `*_test.go` (`TestParse_EmptyInput`), and low-level packages like `syscall`.
  Filenames are exempt.
| Kind | Form | Examples |
|---|---|---|
| Package | Short flat lowercase | `tabwriter` (not `tabWriter`, `tab_writer`) |
| Type, function, method, variable | MixedCaps (exported) / mixedCaps (unexported) | `Client`, `newRequest` |
| Constant | MixedCaps (never SCREAMING unlike other languages) | `MaxPacketSize`, `maxLength` (not `MAX_PACKET_SIZE`, `kMaxBufferSize`) |
| Receiver | 1–2 letter abbreviation of the type, identical across all methods | `func (c *Client)` (never `this`, `self`, `me`) |
| Constructor | `New` if the package exports a single type; `NewXxx` if multiple (Effective Go: `ring.New` because `Ring` is the only exported type) | `ring.New`, `bufio.NewReader` |
| Error type / error var | `XxxError` / `ErrXxx`, `errXxx` | `PathError`, `ErrNotFound` |
| Single-method interface | Method name + `-er` | `Reader`, `Stringer` |

## Initialisms
- Keep consistent case within an initialism: `URL` or `url` (never `Url`), `ID` (`appID`, not
  `appId`), `ServeHTTP`, `xmlHTTPRequest` / `XMLHTTPRequest`, `XMLAPI` / `xmlAPI`, `DB` / `db`.
- Naturally mixed-case terms: `iOS` (exported: `IOS`), `gRPC` (exported: `GRPC`), `DDoS` / `ddos`.
- Generated protobuf code is an exception; apply these rules to human-written code.

## Avoid Repetition
- Do not repeat the package name in identifiers (callers write `pkg.Name`): `chubby.File` (not
  `ChubbyFile`), `bufio.Reader`, `ring.New`, `widget.New` (not `widget.NewWidget`), `db.Load` (not
  `db.LoadFromDatabase`).
- Do not repeat the type name: `Project.Name()` (not `ProjectName()`); inside package `sqldb`, use
  `Connection` (not `DBConnection`).
- Do not encode types in variable names: `users` (not `userSlice`), `userCount` (not `numUsers`,
  `usersInt`), `name` (not `nameString`). Qualify only when two representations of the same value
  coexist (`limitRaw`, `limit`).

## Getters & Setters
- Omit `Get`: field `owner` → `Owner()` / `SetOwner()`. Allowed when `get` is inherently part of
  the concept (e.g., HTTP GET).
- Use `Compute` / `Fetch` for expensive, blocking, or fallible operations. Client methods calling
  external services fall in this category, so prefer `Fetch`-style names first.
- "Allowed when `get` is part of the concept" covers functions representing HTTP GET itself
  (`http.Get`). If an existing SDK or codebase consistently uses `Get`, follow existing code.
- Reserve standard names (`Read`, `Write`, `Close`, `String`) strictly for their standard signatures
  and semantics; stringification is `String`, never `ToString`.

## Variable Length
- Proportional to scope size, inversely proportional to frequency of use (rough guide: 1–7 lines
  small, 8–15 medium, 15–25 large, >25 extra large).
- Idiomatic short names: `i` (index), `r` (`io.Reader` / `*http.Request`), `w` (`io.Writer` /
  `http.ResponseWriter`), `ctx`, `err`, `ok`.
- Never drop letters just to shorten words (`Sandbox`, not `Sbx`).

## Package Names
- Short names describing contents. Avoid `util`, `utility`, `common`, `helper`, `model`, `misc`,
  `api`, `types`, `interfaces`, `testhelper`.
- Avoid names easily shadowed by common local variables (`usercount` over `count`).
- Pick names that don't require import renaming; if renaming is necessary, follow package naming
  rules (`urlpkg` to avoid collision, `pb` suffix for generated protobufs).
- External test packages use the `_test` suffix (`linkedlist_test`).

## Errors
- Error strings start with a lowercase letter and have no trailing punctuation
  (`fmt.Errorf("something bad")`). Does not apply to logs.

## Tooling
- revive `var-naming`: checks initialisms and naming idioms. Supports initialism allowlists/blocklists,
  `upper-case-const` (to allow `UPPER_CASE` constants), and `skip-initialism-name-checks`. Example:
  `arguments = [["ID"], ["VM"], [{ upper-case-const = true }]]`. Available via `golangci-lint`.

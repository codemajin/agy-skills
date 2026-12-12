# Casing Styles and Acronyms (Cross-Language Quick Reference)

## Casing Styles
| Style | Example | Aliases |
|---|---|---|
| lowerCamelCase | `userName` | camelCase, mixedCase, camelBack |
| UpperCamelCase | `UserName` | PascalCase, CapWords, StudlyCaps, CapitalCase |
| snake_case | `user_name` | lower_case_with_underscores |
| SCREAMING_SNAKE_CASE | `USER_NAME` | UPPER_CASE, CONSTANT_CASE |
| flat lowercase | `tabwriter` | Go/Java packages |
| kebab-case | `user-name` | Filenames, CLI flags, CSS (invalid in most language identifiers) |

## Identifier Kind × Language
| Kind | Python | JS/TS | Java | Kotlin | C# | Go | Rust | C++ (Google) | Swift | Ruby | PHP |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Type / Class | Upper | Upper | Upper | Upper | Upper | Upper (exported) / lower | Upper | Upper | Upper | Upper | Upper |
| Function / Method | snake | lowerCamel | lowerCamel | lowerCamel | Upper | Upper / lower (visibility) | snake | Upper (accessors: snake) | lowerCamel | snake | lowerCamel |
| Variable / Param | snake | lowerCamel | lowerCamel | lowerCamel | lowerCamel | lowerCamel | snake | snake | lowerCamel | snake | Unspecified (stay consistent) |
| Constant | SCREAMING | SCREAMING (module-level) | SCREAMING | SCREAMING | Upper | MixedCaps | SCREAMING | `kName` | lowerCamel | SCREAMING | SCREAMING (class const) |
| Enum value | SCREAMING (as constant) | SCREAMING | SCREAMING | SCREAMING or Upper | Upper | MixedCaps | Upper | `kName` | lowerCamel | — | — |
| Module / Package | lowercase (`snake` ok for module) | Per-project for files | flat lowercase | lowercase | Upper (namespace) | flat lowercase | snake | snake (namespace) | Upper (module) | snake (file) | Upper (namespace) |
- In Go, the leading letter's case determines visibility (uppercase = exported).
- Besides Google C++, C++ also has standard-library style (all `snake_case`) and C++ Core
  Guidelines NL.10 (recommends `underscore_style`). Always prioritize existing code.
- In C#, private fields use `_camelCase` (C# identifier names).

## Three Acronym / Initialism Schools
| School | Languages / Guides | Examples |
|---|---|---|
| Preserve uppercase | Python PEP 8, Go, Ruby, Swift (for typically all-caps acronyms) | `HTTPServerError`; Go `ServeHTTP` / `appID` / `URL` / `url`; Ruby `SomeXML`; Swift `userSMTPServer` / `utf8Bytes` |
| Treat as words | Google Java, Google TS, Google C++, Rust | `XmlHttpRequest`, `newCustomerId`, `loadHttpUrl`, `StartRpc`, `Uuid` |
| Uppercase 2-letter only | .NET, Kotlin | `IOStream` / `ioStream`, `HtmlTag`, `XmlFormatter` (.NET treats `Id`/`Ok` as words) |
- Go: Never mix case inside an initialism (`Url`, `Id` are invalid). When starting lowercase,
  lowercase the entire initialism (`urlPony`, `xmlAPI`).
- Leading acronym in lowerCamel: Java/TS `xmlHttpRequest`, .NET `ioStream`/`htmlTag`, Go
  `xmlHTTPRequest`.
- Platform and brand names may keep their original casing (TS `XMLHttpRequest`, Java
  `YouTubeImporter`, Go `iOS`/`gRPC`).

## Digits and Separators
- Rust: Single-letter words in `snake_case` appear only at the end (`btree_map`, `PI_2`). Ruby: do
  not separate digits with `_` (`var10`). Java: `turnOn2sv`.
- .NET: Never create names differing only in case. Never use `_` as a word separator.

# Java Naming (Google Java Style Guide §5)

Sources: https://google.github.io/styleguide/javaguide.html / Checkstyle: https://checkstyle.sourceforge.io/checks/naming/abbreviationaswordinname.html

## Casing
| Kind | Form | Examples |
|---|---|---|
| Package | Concatenated lowercase + digits, no `_` | `com.example.deepspace` |
| Class, interface, enum, record | UpperCamelCase; classes are nouns, interfaces may be adjectives | `OrderService`, `Readable` |
| Test class | Target + `Test` | `HashImplTest` |
| Method | lowerCamelCase, typically verbs | `sendInvoice` |
| Constant (`static final` & deeply immutable) | UPPER_SNAKE_CASE | `MAX_RETRIES` |
| Non-constant field, param, local | lowerCamelCase | `retryCount` |
| Type variable | Single uppercase letter (+ optional digit) or class name + `T` | `E`, `T2`, `RequestT` |
| Unused | `_` (on Java versions that support it) | |
- Constant rule: Do not use constant case for mutable objects or `final` local variables even if
  intended not to change.
- Test methods may use `_` to separate logical parts (`transferMoney_deductsFromSource`); there is
  no single mandated pattern.

## Acronyms
- Treat as words: `XmlHttpRequest`, `newCustomerId`, `supportsIpv6OnIos`, `YouTubeImporter`
  (`YoutubeImporter` is allowed but discouraged). Digits: `turnOn2sv`.

## Prefixes & Suffixes
- Do not use special prefixes or suffixes: `name_`, `mName`, `s_name`, `kName` are prohibited (§5.1).
- Do not prefix interfaces with `I`. For a single-implementation `XxxImpl`, consider naming by its
  distinguishing characteristic instead.

## Java-Specific Idioms
- Getters/setters: JavaBeans `getName()` / `isActive()` / `setName()` is widely used (Google Style
  itself does not mandate it). Frameworks (JPA, Jackson, etc.) often rely on this pattern, so match
  existing code. Record accessors use bare component names (`name()`).
- Avoid single-character parameter names in public methods.

## Tooling
- Checkstyle naming checks: `TypeName`, `MethodName`, `MemberName`, `ConstantName`,
  `LocalVariableName`, `AbbreviationAsWordInName` (limits consecutive capitals; default
  `allowedAbbreviationLength=3`, i.e., up to 4 capitals).

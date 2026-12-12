# PHP Naming (PSR-1)

Source: https://www.php-fig.org/psr/psr-1/

## Casing
| Kind | Form | Examples |
|---|---|---|
| Classes, interfaces, traits | StudlyCaps (PascalCase), MUST | `OrderService` |
| Class constants | Uppercase with `_`, MUST | `VERSION`, `DATE_APPROVED` |
| Methods | camelCase, MUST | `sendInvoice()` |
| Properties | Unspecified (`$StudlyCaps` / `$camelCase` / `$under_score`); pick one and stay consistent (SHOULD) | |
| Namespaces | Follow PSR-4 autoloading; one class per file, at least one top-level namespace | `Vendor\Package\OrderService` |

## Unspecified by PSR-1
- Function names, private member prefixes, interface suffixes (some projects append `Interface`),
  and acronym casing are not specified by PSR-1. Follow existing codebase and framework conventions
  (Laravel, Symfony, etc.) and choose words using `references/principles.md`.

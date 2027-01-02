# Review Guidelines

> Starter template for the repository root. Replace placeholders inside `<...>` and remove unused lines.
> Include only guidelines that change review behavior; keep general project background in `AGENTS.md` or `CONTRIBUTING.md`.
> Changes to this file itself must be reviewed, and reviews must always read the version on the default branch.

## Blocking Issues
- Incorrect behavior, data exposure or loss, or changes that prevent safe rollback
- Data access without authorization, or queries not scoped by `<tenant_id>`
- Backward-incompatible migrations or API changes without a documented rollout/migration path
- Weakening of CI, tests, or coverage thresholds without a clear explanation

## Non-Blocking Issues
- Naming, readability, and refactoring suggestions (at most 5 per review)

## Do Not Report
- Issues already enforced by CI (linting, formatting, type errors)
- Generated files under `<src/gen/>` — except manual edits to generated output or lockfile changes without matching manifest updates

## Always Verify
- Every new API endpoint has `<integration tests>`
- Logs never emit `<email addresses, tokens, request bodies>`
- Every behavioral finding cites concrete `file:line` evidence

## Domain Owners
- `<Authentication: @team>`, `<Billing: @team>`, `<Migrations: @team>`

# Chapter 9: Tooling / Chapter 10: Migration (Items 57–60)

## Contents
- Item 57: Run type-aware linting
- Item 58: Remove unused code
- Item 59: Migrate from JS incrementally
- Item 60: Watch compiler performance
- References

## Item 57: Run type-aware linting

Bugs that type checking misses (floating Promises, `any` propagation, unnecessary conditions) are caught by type-aware linting. Match the project's existing linter; for new projects, choose from the table below:

| Situation | Primary choice | Notes |
|---|---|---|
| TS 6.0 or earlier, or existing ESLint plugin ecosystem | `typescript-eslint` (`recommendedTypeChecked` + `stylisticTypeChecked`, `projectService: true`) | Template in `assets/eslint.config.mjs`. On TS 7, alias `@typescript/typescript6` for ESLint (`versions-and-toolchain.md`, Item 2) |
| TS 7.0 with speed as top priority | `oxlint` + `oxlint-tsgolint` (`oxlint --type-aware`; add `--type-check` to also surface `tsc` errors) | Requires TS 7.0+; does not support legacy options like `baseUrl`. Covers most `typescript-eslint` type-aware rules. Migrate with `npx @oxlint/migrate --type-aware` |
| Single unified formatter + linter | Biome v2 | Uses its own type inference rather than `tsc`; narrower type-aware rule coverage than `typescript-eslint`. Not a replacement for a type checker |

Choosing `typescript-eslint` presets:
- Start with `recommended(TypeChecked)`. `strict(TypeChecked)` is for teams deeply comfortable with TS and is not semver-stable (minor releases can add rules).
- Leave code formatting to a dedicated formatter (Prettier, Biome, dprint), not the linter.

## Item 58: Remove unused code

- Run `npx knip` to find unused files, exports, dependencies, and types (recommended by the *Effective TypeScript* author). Only delete within the requested scope, and report unused public API exports rather than deleting them silently.
- You may delegate `noUnusedLocals` / `noUnusedParameters` to the linter (`@typescript-eslint/no-unused-vars`).

## Item 59: Migrate from JS incrementally (Effective TS Items 79–83)

1. **Modernize the JavaScript**: ES modules, classes, `const`/`let`, `async`/`await`.
2. **Trial with `// @ts-check` and JSDoc**: enable file-by-file type checking (note: TS 7 no longer supports Closure-style JSDoc function types or `@enum`).
3. **Mix TS and JS with `allowJs`** (and optionally `checkJs`).
4. **Convert module by module from the bottom of the dependency graph up**: start with leaf utilities that have no internal dependencies and work upward. Tests can be migrated last.
   ```bash
   npx madge --image graph.svg src/   # visualize dependency graph (any tool works)
   ```
5. **Do not consider migration complete until `noImplicitAny` is enabled**: during migration, start with `strict: true` + `noImplicitAny: false`, then remove the override at the end.
- When you discover bugs during conversion, do not silently change behavior just to satisfy types—report them and fix them separately.
- Install `@types/*` for untyped third-party libraries, or write minimal `declare module` stubs when none exist.

## Item 60: Watch compiler performance (Effective TS Item 78)

- Consider TS 7.0 (native) first. Tune parallelism with `--checkers` / `--builders`, or `--singleThreaded` when memory is tight.
- Enable `skipLibCheck: true` and narrow `types` to only what is needed (defaults to `[]` in TS 6.0; official reports cite 20–50% faster builds when narrowed).
- Split large repositories with project references (`composite`, `tsc -b`) and incremental builds (`incremental`).
- Diagnose slow types with `tsc --extendedDiagnostics` and `tsc --generateTrace trace/`. Suspect huge unions, deep conditional types, and stacked `Pick`/`Omit` wrappers (Item 45).
- Verify that `include` does not pull in `node_modules` or build output directories.

## References
- https://typescript-eslint.io/users/configs
- https://typescript-eslint.io/getting-started/typed-linting
- https://oxc.rs/docs/guide/usage/linter/type-aware.html / https://oxc.rs/blog/2026-07-22-type-aware-linting-stable
- https://biomejs.dev/blog/biome-v2/
- https://effectivetypescript.com/ (knip recommendation, migration chapter)
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/

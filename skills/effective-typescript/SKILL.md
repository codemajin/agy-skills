---
name: effective-typescript
description: >
  Applies modern TypeScript best practices (TS 6.0 / 7.0, verified 2026-11) across 10 chapters and 60 items
  to author, review, refactor, and migrate TypeScript code and tsconfig files. Covers pairing TS 7 with
  API-dependent tools (typescript-eslint, Vue), tsconfig (strict, noUncheckedIndexedAccess, erasableSyntaxOnly,
  module settings), annotations/satisfies/as, narrowing and exhaustiveness, discriminated unions, enum
  alternatives, branded types, any/unknown, generics and type testing, runtime validation (Zod, Standard Schema),
  Node type stripping, library publishing, linting, and check_ts.py. Use when writing, fixing, or reviewing
  .ts/.tsx/.d.ts/tsconfig.json files, upgrading typescript/@types, migrating from JS, reducing any, or fixing
  type errors. Excludes framework architecture; pair with secure-coding, clean-architecture, and web-api-design.
---

# effective-typescript

A skill for writing, fixing, reviewing, and migrating TypeScript code by reasoning in order: **version check -> tsconfig -> typing and inference -> type design -> handling `any` -> generics -> runtime boundaries -> modules and publishing -> verification**.
The knowledge base is organized into 60 items (Item N) so review findings can be cited by item number. Each item maps to its counterpart in Dan Vanderkam's *Effective TypeScript, 2nd Edition* (O'Reilly 2024, 83 items). Primary sources are official TypeScript documentation (release notes, Handbook, TSConfig Reference, Microsoft DevBlogs), official Node.js docs, and official typescript-eslint docs. Research date: 2026-11-10 — current stable is TypeScript 7.0 (Go native), final JS-based release is 6.0, and 7.1 is in Beta.

## Core Principles

1. **Check the version first.** Defaults and supported options differ significantly across TS 5.x, 6.0, and 7.0 (`strict` is on by default in 6.0; `baseUrl` and `moduleResolution: node` are removed in 7.0). Moreover, 7.0 has no programmatic API, so `typescript-eslint` and Vue/Svelte/Astro language tools remain on 6.0. Never recommend settings or upgrades without checking versions and tools first (Items 1–3).
2. **Types vanish at runtime.** Types do not perform runtime validation. Treat external inputs (JSON, HTTP responses, environment variables, storage, LLM outputs) as `unknown`, validate them once with a schema at the boundary, and pass only validated types internally (Items 13, 46).
3. **Stay close to ECMAScript.** Do not write new syntax that cannot simply be erased—such as `enum`, value-emitting `namespace`, or parameter properties. Erasable syntax runs directly under Node.js type stripping and fast transpilers without diverging from standard JS. Removing an existing `enum` may break public APIs, so flag it as "Needs decision" (Items 25, 51).
4. **Rely on inference; annotate boundaries.** Let local variables be inferred, and annotate function parameters and public API return types. Use type annotations instead of `as` to assert a value's type, and `satisfies` when preserving literal types (Items 15, 16).
5. **Respect existing conventions and scope.** Follow the project's existing tsconfig, lint, and structural conventions. Report out-of-scope issues without silently fixing them. For public APIs with external callers (exported function parameters/return types/sync-vs-async, exported type shapes, enum values, persisted data formats), prefer backward-compatible fixes first. Make breaking changes only when necessary to fix a runtime crash (Critical); otherwise, propose them as "Needs decision" and list all impacts in either case. Never silence errors with `any` or `@ts-ignore`. If suppression is unavoidable, use a narrowly scoped `@ts-expect-error` with an explanation and list every remaining suppression (Items 34, 36).
6. **Back claims with automated checks.** Do not declare work complete until `tsc --noEmit` (or `tsc -b`), linter, tests (including type tests), and the bundled `scripts/check_ts.py` pass. Never claim a check passed if it was not run.
7. **Load knowledge from `references/`.** This `SKILL.md` contains only decision logic and workflow steps. Read the relevant reference chapters as needed via `read_file`.

## Safety Gates

| Action | Policy |
|---|---|
| Reading/writing files, `check_ts.py`, `tsc --noEmit`, lint, tests | Proceed autonomously |
| Adding/updating dependencies (`npm i -D typescript@...`, lockfile updates), editing `tsconfig` | Proceed if within the requested scope; report results |
| `npm publish` / `jsr publish`, changing registry tags, modifying CI/production configs | Only when explicitly instructed by the user; otherwise provide steps and commands only |

- When network access is unavailable or lockfiles should not be modified, do not run package installs—report the exact commands needed instead.
- In non-interactive contexts (such as subagents), do not execute gated operations; report the commands to run and any open decisions.

## Workflow

### Step 1: Assess the Context
| Item | How to check | Default when unknown |
|---|---|---|
| Request type | New code / Review / Refactor / Version upgrade / JS migration | Infer from the request |
| TS version | Lockfile, `package.json`, `npx tsc -v` | TS 7.0.x for new projects |
| Runtime environment | Bundler (Vite, etc.) / Node.js direct or `tsc` emit / npm library / browser | Infer from dependencies and scripts |
| API-dependent tools | `typescript-eslint`, Vue/Svelte/Astro/MDX, Angular, `ts-jest`, `ts-morph`, webpack loaders | If present, TS 6.0 API is required |
| Conventions | Existing `tsconfig`, lint config, test runner conventions | Match existing; use `assets/` templates for new projects |

When information is missing, proceed with defaults and state them under "Assumptions" at the top of the report.

### Step 2: Align Version and Toolchain
Read `references/versions-and-toolchain.md`.
- Choose features and settings supported by the target version. Explicitly mark 7.1 features (`import source`, content mappers, `es2026`, etc.) as Beta.
- Follow the upgrade path **5.x -> 6.0 (resolve deprecation errors without `ignoreDeprecations`, verify with `stableTypeOrdering`) -> 7.0**, running `tsc` at each stage. If API-dependent tools are present, pair TS 7 with `@typescript/typescript6` via npm alias.
Exit criteria: Target TS version, `tsc` binary for type checking, and TS API version for linters/tools are decided.

### Step 3: Configure or Audit `tsconfig`
Read `references/tsconfig.md`. For new projects, start from `assets/tsconfig/` templates (extend `base.json` and pick `app-bundler.json`, `node-app.json`, or `library.json`). For existing projects, audit with `check_ts.py`, replacing removed options and recommending missing flags. Introduce flags that trigger many errors in legacy codebases (such as `exactOptionalPropertyTypes`) incrementally.
Exit criteria: Module settings match the runtime environment, strict flags are enabled, and no removed options remain.

### Step 4: Write, Fix, or Review
Use the decision table below to read the relevant reference files and apply or cite the items. For reviews, work top-to-bottom through `references/review-checklist.md`, tagging each finding with `Item N` and severity.
- When writing code, follow each item's "Do" pattern. When in doubt, read the item's rationale and pick the fit for the context.
- When fixing code, list every behavioral change (runtime values, public types, thrown error types). Explicitly state when a change is type-only with no runtime impact.
- Determine severity by runtime environment. In projects running `.ts` directly on Node.js via type stripping (indicated by `check_ts.py` `TSC032` or `node src/*.ts` scripts), `enum`, parameter properties, value-emitting `namespace`, and `import =` fail at load time with `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX` and are **Critical**.

### Step 5: Verify
Run via `run_command`:
```bash
python3 <this-skill-dir>/scripts/check_ts.py <project-dir>   # also supports --format json, --min-severity medium
npx tsc --noEmit            # use npx tsc -b for project references
npx eslint .                # or npx oxlint --type-aware; use whatever the project configures
npx vitest run --typecheck  # if type tests exist; match the project's test runner
```
- `check_ts.py` source checks are regex-based heuristics. Treat findings as candidates and evaluate them in context.
- Without `erasableSyntaxOnly`, `tsc` accepts `enum` and similar syntax (zero `tsc` errors does not guarantee Node execution). For Node direct-execution setups, verify side-effect-free modules with `node --input-type=module -e "await import('./src/x.ts')"` (Node does not support `--check` on `.ts` files). When executing functions to test behavior, stub out external side effects (fetch, email, webhooks) first.
- If no linter is installed and network access is unavailable, manually inspect lint-dependent concerns (such as floating promises) and note "Lint: not run".
- Report any check that could not be executed (missing dependencies, offline environment) as "Not run" with the reason.

### Step 6: Report
Include: assumptions (version and runtime environment), changes or findings (item number and severity), behavioral changes, items needing decision, checks run and their results, and checks not run.

## Decision Table

| Cue | Reference to read | Key items |
|---|---|---|
| Versions, TS 7, `tsc6`, tools broken on TS 7, upgrades | `references/versions-and-toolchain.md` | 1–5 |
| `tsconfig`, `module` / `moduleResolution`, `strict`, removed options | `references/tsconfig.md` | 6–12 |
| Type annotations, `as`, `satisfies`, inference, narrowing, `switch` exhaustiveness | `references/type-system-and-inference.md` | 13–22 |
| Type shapes, boolean flag combinations, `null`, `enum`, ID mix-ups, optional properties | `references/type-design.md` | 23–32 |
| `any`, `unknown`, `@ts-ignore`, `!`, silencing type errors | `references/any-and-unsoundness.md` | 33–39 |
| Generics, conditional types, overloads, type testing | `references/generics-and-type-level.md` | 40–45 |
| External inputs (JSON, API, env vars), `catch`, resource cleanup, Promises | `references/runtime-boundaries.md` | 46–50 |
| `import`/`export`, ESM, running `.ts` directly on Node, npm publishing, `.d.ts` | `references/modules-and-publishing.md` | 51–56 |
| Linter choice, unused code, JS migration, slow builds | `references/tooling-and-migration.md` | 57–60 |
| General code review | `references/review-checklist.md` | All items |

## Item Index

- **Ch. 1 Versions & Toolchain**: 1 Check versions and tools first / 2 Separate TS 7 `tsc` from TS API-dependent tools / 3 Upgrade from 5.x via 6.0 / 4 Separate type checking from execution and transpilation / 5 Label Beta features with their version
- **Ch. 2 tsconfig**: 6 Keep `strict` enabled / 7 Enable `noUncheckedIndexedAccess` / 8 Separate type and value imports with `verbatimModuleSyntax` / 9 Choose `module` from the runtime environment / 10 Specify `types`, `rootDir`, and `lib` explicitly / 11 Enable extra strict flags on new projects; adopt incrementally on existing ones / 12 Replace removed options
- **Ch. 3 Type System & Inference**: 13 Types do not exist at runtime / 14 Design around structural typing / 15 Prefer annotations over `as`; use `satisfies` to preserve literals / 16 Omit inferable local types; annotate boundaries / 17 Prevent mutation with `readonly` / 18 Know when to use `type` vs `interface` / 19 Eliminate duplication with type operations / 20 Use narrowing; treat custom type predicates as a last resort / 21 Enforce exhaustiveness with `never` / 22 Construct objects all at once and use separate variables for different types
- **Ch. 4 Type Design**: 23 Represent only valid states / 24 Prefer precise types over `string` / 25 Prefer literal unions and `as const` over `enum` / 26 Push `null` to the perimeter / 27 Use distinct types for special values / 28 Minimize optional properties / 29 Be liberal in what you accept and strict in what you return / 30 Avoid adjacent parameters of the same type / 31 Use branded types only where mix-ups happen / 32 Prefer precise types over index signatures
- **Ch. 5 `any` & Soundness**: 33 Use `unknown` for unknown values / 34 Keep `any` as narrow as possible / 35 Encapsulate unsafe `as` inside typed functions / 36 Prefer explained `@ts-expect-error` over `@ts-ignore` / 37 Avoid non-null assertions / 38 Know the soundness holes / 39 Track type coverage
- **Ch. 6 Generics & Type-Level Programming**: 40 Add type parameters only when used at least twice / 41 Control inference with `const` type parameters and `NoInfer` / 42 Prefer conditional types over overloads and control distribution / 43 Express string relationships with template literal types / 44 Test your types / 45 Prefer codegen over overly complex types
- **Ch. 7 Runtime Boundaries**: 46 Validate external inputs with a schema at the boundary / 47 Keep `catch` errors `unknown` and narrow them / 48 Manage cleanup with `using` / 49 Never leave floating Promises / 50 Keep runtime environment types accurate
- **Ch. 8 Modules & Publishing**: 51 Write only erasable syntax (`erasableSyntaxOnly`) / 52 Follow Node direct-execution rules / 53 Export public API types and write TSDoc / 54 Configure `exports` properly and verify with `publint` and `attw` / 55 Put `typescript` and `@types` in the right dependency section / 56 Use `isolatedDeclarations` only when needed
- **Ch. 9 Tooling / Ch. 10 Migration**: 57 Run type-aware linting / 58 Remove unused code / 59 Migrate from JS incrementally / 60 Watch compiler performance

## Don'ts

- Recommending an upgrade to TS 7 or using options removed in 7.0 without checking versions and tools (`typescript-eslint`, Vue, etc.)
- Disabling `strict` or individual strict flags just to reduce error counts
- Silencing type errors in bulk with `any`, `as any`, `@ts-ignore`, or `// @ts-nocheck` (even if requested, do not apply in bulk; use minimal `@ts-expect-error` annotations with a summary list)
- Casting `JSON.parse` or `fetch().json()` results with `as T` and treating them as validated
- Writing `enum`, value-emitting `namespace`, or parameter properties in new code
- Setting `moduleResolution: bundler` in a library `tsconfig` and shipping imports that Node cannot resolve
- Performing out-of-scope refactoring or public API changes without reporting them
- Claiming "type-checked" when `tsc` or lint was never executed
- Running publishing actions such as `npm publish` without explicit user instruction

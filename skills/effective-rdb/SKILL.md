---
name: effective-rdb
description: >
  Designs, reviews, and evolves relational database schemas (PostgreSQL 18 primary, with MySQL 8.4/9.7,
  SQLite, and SQL Server differences) for maintainability, data integrity, and security. Covers normalization,
  naming, primary keys (identity, UUIDv7), types (timestamptz, numeric, text, jsonb), constraints (NOT NULL,
  CHECK, UNIQUE, FKs/indexes), antipatterns (comma-separated values, EAV, polymorphic associations, soft delete),
  zero-downtime migrations (expand/contract, lock_timeout, CONCURRENTLY, NOT VALID), least-privilege roles, RLS,
  PII protection, auditing, multitenancy, and history tables. Use when designing or reviewing tables, ER diagrams,
  DDL, ORM models (Prisma, Django, Rails, SQLAlchemy), or production migrations, or designing multitenant/PII
  schemas. Out of scope: query tuning (use effective-sql) and DB ops; pair with secure-coding, web-api-design,
  and clean-architecture.
---

# effective-rdb

A skill for designing and reviewing relational database schemas in order: **Context Gathering → Modeling → Columns & Constraints → Security → Migration Planning & Verification**.
Decisions are grounded in official DBMS documentation (PostgreSQL docs and the "Don't Do This" wiki, MySQL / SQLite manuals), RFC 9562, the OWASP Database Security Cheat Sheet, and production practices such as Strong Migrations. Reference URLs are cited in each reference file.

## Core Principles

1. **Enforce integrity with database constraints.** Declare `NOT NULL`, foreign keys, `CHECK`, and `UNIQUE` in the database. Application-level validation alone gets bypassed by concurrency, batch jobs, other services, and ad-hoc SQL.
2. **Default to 3NF; denormalize only with justification.** Denormalize only when all three hold: a measured performance bottleneck, a synchronization mechanism for duplicated values (generated columns, triggers, or materialized views), and a documented rationale. Storing point-in-time values (such as line-item unit prices) is not denormalization—it is a proper snapshot.
3. **Choose types by semantics.** Use `timestamptz` for timestamps, `numeric` (or integer minor units) plus a currency code for money, `text` + `CHECK` for strings, and `jsonb` for semi-structured data. Consult the references for DBMS-specific mappings.
4. **Default to surrogate primary keys and protect natural keys with UNIQUE.** Default to `bigint` identity; use UUIDv7 when IDs are exposed externally or generated in a distributed manner. Never rely on ID unpredictability as a substitute for authorization (RFC 9562 §8).
5. **Break production schema changes into backward-compatible steps.** Follow expand → migrate → contract so both old and new application versions work at every step. Bound lock waits (`lock_timeout`, `CONCURRENTLY`, `NOT VALID` → `VALIDATE`).
6. **Enforce least privilege inside the database.** Separate owner, migrator, application, and read-only roles; never make the application role the owner of database objects. Protect tenant isolation and PII with RLS, composite FKs, and column/table separation—not just application `WHERE` clauses.
7. **Confirm the DBMS and version first, and never state unverified facts.** Annotate version-dependent features (PostgreSQL 18 `uuidv7()`, MySQL 8.0.16+ `CHECK` enforcement, SQLite `PRAGMA foreign_keys`). Never claim a linter or test was run if it was not executed.

## Workflow

The steps you follow depend on the entry point (see Decision Table 1 below). Each step specifies its exit criteria before moving on.

### Step 1: Gather Context

Verify the following. Read project files (existing DDL, `schema.prisma`, `models.py`, `db/migrate/`, `migrations/`, `docker-compose` DB images) directly with `read_file` instead of asking questions whose answers are already in the repository.

- **Entry point**: New design / Existing schema review / Existing table modification
- **DBMS and version**: If unknown, assume PostgreSQL 18 and state this explicitly. For MySQL or SQLite, always consult the DBMS differences table in [references/keys-and-types.md](references/keys-and-types.md)
- **ORM and migration tool**: Match the output format (raw DDL vs. ORM models/migrations)
- **Scale and downtime tolerance**: Row count, write frequency, and whether a maintenance window is available (mandatory for schema changes)
- **Special requirements**: Multitenancy, PII/payment data, auditing/history, legal retention

If the user's request diverges from the actual files (for example, a migration file includes changes not mentioned in the prompt), treat the files as the source of truth, address everything in them, and explicitly call out the unmentioned items.

Ask the user only about things that cannot be determined from the files and that materially change the design (such as tenant isolation requirements or downtime tolerance). When you cannot ask (e.g., running as a subagent) or for minor points, proceed with defaults and list your assumptions at the top of the output.

**Exit criteria**: Entry point, DBMS and version, output format, and assumptions are stated.

### Step 2: Model the Domain

Determine entities, relationships, normalization, keys, and naming ([references/modeling.md](references/modeling.md); key strategies in [references/keys-and-types.md](references/keys-and-types.md)).

- Use junction tables for many-to-many relationships and dependent tables for multi-valued attributes (no comma-separated columns or `tag1..n`)
- Choose from the alternatives in [references/antipatterns.md](references/antipatterns.md) for variable attributes, multi-parent references, and hierarchies
- Follow existing naming conventions if present; otherwise use lowercase `snake_case`

**Exit criteria**: Table list, primary and natural keys per table, and relationships (1:N / N:M and FK directions) are defined.

### Step 3: Define Columns and Constraints

Specify types, nullability, `CHECK`, `UNIQUE`, FKs with `ON DELETE`, and indexes for every column ([references/keys-and-types.md](references/keys-and-types.md), [references/constraints.md](references/constraints.md)).

- For every nullable column, be able to state what `NULL` means; if not, make it `NOT NULL`
- Explicitly specify `ON DELETE` on every FK and verify that child-side FK columns are indexed (PostgreSQL and SQLite do not create these automatically)
- Choose between enum, `CHECK`, and lookup tables for statuses/categories using Decision Table 2

**Exit criteria**: Every column has a type and nullability, and every FK has an explicit `ON DELETE` action and indexing decision.

### Step 4: Design Security

Define roles and privileges, schema privileges, RLS, PII handling, and auditing ([references/security.md](references/security.md); multitenancy and history in [references/multitenancy-and-history.md](references/multitenancy-and-history.md)).

- For new designs, include role-setup DDL (owner, migrator, app, read-only). Even if told "the app connects with a single DB user," keep the owner and migrator roles separate (see section 1 of `security.md`)
- For shared-DB multitenancy, add composite keys/FKs including `tenant_id` and RLS (`ENABLE` + `FORCE`, `USING` + `WITH CHECK`)
- Evaluate separation, minimization, encryption, and retention periods for PII columns

**Exit criteria**: Application DB role privileges, tenant isolation mechanism, and PII storage strategy are defined (mark non-applicable items as "N/A").

### Step 5: Plan Changes and Verify

For changes to existing tables, break them into safe phases using the recipes in [references/migrations.md](references/migrations.md). For each phase, document the deploy unit, locking behavior, and rollback procedure.

When DDL or migration files exist, run the static checker via `run_command`:

```bash
python3 .agents/skills/effective-rdb/scripts/check_ddl.py --dialect postgres schema.sql   # mysql / sqlite also supported
python3 .agents/skills/effective-rdb/scripts/check_ddl.py --dialect postgres --format json migrations/*.sql
```

Exit codes: `0` = no findings, `1` = findings reported, `2` = input error. This is a regex-based lightweight checker and has both false positives and false negatives. Verify its results before adopting them (see section 3 of `review-checklist.md` for gaps and known false positives), and treat the severity criteria in `review-checklist.md` as authoritative. Perform semantic judgment (normalization, privilege soundness, etc.) using [references/review-checklist.md](references/review-checklist.md). If `squawk` or Atlas (`atlas migrate lint`) is installed in the project, recommend running it. If a check was not run, explicitly state "Not run."

Follow the output structure in [references/review-checklist.md](references/review-checklist.md) ("Output Formats"): DDL and design notes for new designs, severity-ranked findings table and revised DDL for reviews, or a phased migration plan for schema changes.

**Exit criteria**: Output is complete, executed vs. unexecuted checks are clearly reported, and assumptions are explicitly listed.

## Decision Tables

### 1. Entry Points and Steps

| Request Clue | Steps to Follow | Primary References |
|---|---|---|
| "Design tables", "ER diagram", "create schema", requirements only | 1 → 2 → 3 → 4 → 5 (verification only) | modeling, keys-and-types, constraints, security |
| Existing DDL or ORM models provided with "review this" | 1 → 5 (check) → review through Steps 2–4 | review-checklist, antipatterns, security |
| "Add/rename/change type of a column", migration file | 1 → 3 (new column design) → 5 (phasing) | migrations, constraints |
| Multitenancy, tenant isolation, RLS | Focus on 1 → 2 → 4 | multitenancy-and-history, security |
| History tracking, soft delete, audit log | 1 → 2 → 3 | multitenancy-and-history, antipatterns |

### 2. Defaults and Exceptions for Common Decisions

| Topic | Default | Exception (When to Choose Otherwise) |
|---|---|---|
| Primary key | `bigint GENERATED ALWAYS AS IDENTITY` | Exposed in URLs/APIs, distributed generation, or DB merges → UUIDv7 (`BINARY(16)` on InnoDB) |
| Unpredictable value needed (e.g., invite link) | Separate random token column + expiration | — (Never rely on ID unpredictability as authorization) |
| Status / category | Lookup table + FK (supports attributes and deprecation) | Small, static set → `CHECK (IN (...))`. Confirmed append-only (never remove) → PostgreSQL `enum` |
| Variable attributes | Normalize into columns | Auxiliary metadata not subject to search/constraints → `jsonb`. Do not use EAV |
| Deletion | Hard delete + audit table if needed | Recovery requirement or FK references must remain intact → Soft delete (always pair with partial `UNIQUE` index and retention period) |
| Timestamps | `timestamptz` (MySQL: `DATETIME` with UTC convention) | Timezone-less scheduled wall-clock time ("every day at 9 AM") → `time` + separate IANA timezone column |
| Money | `numeric(19,4)` + currency code column (`text` + `CHECK (currency ~ '^[A-Z]{3}$')`) | Single currency with fixed minor unit → `bigint` minor units |
| Tenancy model | Shared DB + `tenant_id` + composite FK + RLS | Strict isolation, per-tenant restore, or schema customization required → DB-per-tenant |
| Denormalization | Do not denormalize | Measured performance issue + synchronization mechanism → generated column, materialized view, or trigger |

## Safety Gates

- Never execute DDL, `DROP`, or data rewrites (including backfills) against production or staging databases yourself. Present the plan and scripts and leave execution to the user. Even if the user asks to "run this on production right now," present a safe phased plan first.
- Testing DDL in a local disposable environment (such as a Docker test DB or `:memory:` SQLite) is fine. If you are not sure whether a target connection is local, do not execute against it.
- Never include real data or real PII in examples. Use synthetic placeholder values.

## Do Not

- Omit database constraints on the grounds that "the application validates it"
- Use `timestamp` (without time zone), `money`, floating-point money, `serial`, `char(n)`, or MySQL `utf8` (`utf8mb3`) in new designs
- Adopt comma-separated multi-value columns, EAV, or `*_type` + `*_id` polymorphic associations without evaluating alternatives
- Add an FK without checking child-side indexing or leaving `ON DELETE` at an unexamined default
- Propose DDL without `lock_timeout`, `CREATE INDEX` without `CONCURRENTLY`, constraint additions without `NOT VALID`, or single-step renames/type changes on large production tables
- Grant object ownership, `GRANT ALL`, `SUPERUSER`, or `BYPASSRLS` to the application DB user
- Enable RLS without `FORCE`, ignore `WITH CHECK`, or test RLS as the table owner and claim "it works"
- Treat UUID/ID unpredictability as a substitute for authorization
- Use version-dependent features without confirming the DBMS version, or claim unexecuted checks as "verified"

## Reference Index

| File | Contents | When to Read |
|---|---|---|
| [modeling.md](references/modeling.md) | Normalization vs. denormalization, snapshots, naming, modeling relationships, documentation | Step 2 |
| [keys-and-types.md](references/keys-and-types.md) | Primary key selection, UUIDv7, type quick reference, DBMS differences table | Steps 2, 3; whenever using MySQL/SQLite |
| [constraints.md](references/constraints.md) | Rules and examples for `NOT NULL`, `CHECK`, `UNIQUE`, FK, `EXCLUDE`, and indexes | Step 3 |
| [antipatterns.md](references/antipatterns.md) | Antipattern detection clues, replacement DDL, soft delete | Steps 2, 3; reviews |
| [migrations.md](references/migrations.md) | Safe schema change recipes (PostgreSQL / MySQL / SQLite), migration tools | Step 5; modifying existing tables |
| [security.md](references/security.md) | Role-design DDL, schema privileges, RLS, authentication, PII, auditing | Step 4 |
| [multitenancy-and-history.md](references/multitenancy-and-history.md) | Tenancy model selection, composite FKs, history/audit tables, temporal data | Steps 2, 4 |
| [review-checklist.md](references/review-checklist.md) | Severity-ranked review criteria, script limitations, output formats | Step 5; reviews |

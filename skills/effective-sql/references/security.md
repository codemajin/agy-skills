# Chapter 8: Security (Query Layer)

## Contents
- Item 46 Bind variables / 47 Identifier allow-lists / 48 DB-side dynamic SQL / 49 Escaping `LIKE` / 50 `SECURITY DEFINER`
- Item 51 Least privilege / 52 Errors & logs / 53 LLM- or user-authored SQL

This chapter covers SQL-layer principles. For language-specific APIs and ORM escape hatches (Django `raw()`, SQLAlchemy `text()` with f-strings, Prisma `$queryRawUnsafe`, etc.), see `secure-coding`'s `references/injection-and-input.md` and `references/languages.md`. For role and RLS DDL, see `effective-rdb`'s `references/security.md`.

## Item 46: Pass All Values via Bind Variables
- **Rule**: Pass every data value through placeholders regardless of origin (user input, values read from the DB, other services, config, or LLM output). Never build SQL via string concatenation, interpolation, or manual escaping.
- **Why**: OWASP: "define the SQL structure separately from its data values, then bind those values through the database API." Manual escaping rules vary by dialect and server settings (e.g., MySQL `NO_BACKSLASH_ESCAPES`) and are strongly discouraged. Re-injecting values read from the DB causes second-order SQLi.
```python
# Bad
cur.execute(f"SELECT id FROM users WHERE email = '{email}'")
cur.execute("SELECT id FROM users WHERE email = '%s'" % email)
# Good (DB-API; placeholder syntax varies by driver: %s, ?, $1, :name)
cur.execute("SELECT id FROM users WHERE email = %s", (email,))
```
```sql
-- Good: variable-length IN via a single array parameter (PG)
SELECT id FROM orders WHERE id = ANY($1::bigint[]);
-- LIMIT / OFFSET can also be parameterized (PG, MySQL prepared, SQLite)
SELECT id FROM orders ORDER BY id LIMIT $1;
```
- Input validation complements binding—it never replaces it (OWASP). Casting to an integer still does not justify concatenation.
- Severity: Concatenating untrusted input is **Critical** (`review-checklist.md`).
- Source: https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html

## Item 47: Map Identifiers and Sort Directions via Allow-Lists
- **Rule**: For parts of SQL that cannot be parameterized—table names, column names, sort directions, aggregate functions—never use user input directly. Map it through a fixed application-defined lookup table and reject unknown keys (or fall back to a default).
- **Why**: OWASP: structural elements cannot be parameterized, so "allow-list input validation" is the right defense. Identifier quoting (`quote_ident`, `format('%I')`, `sql.Identifier`) prevents syntax breakage but does not restrict which tables or columns can be accessed. Avoid generic "table name validator" helpers—use narrow per-endpoint allow-lists.
```python
SORT_COLUMNS = {"created": "o.created_at", "total": "o.total", "id": "o.id"}
SORT_DIRS = {"asc": "ASC", "desc": "DESC"}

def list_orders(cur, sort: str, direction: str, after: tuple | None):
    col = SORT_COLUMNS.get(sort)
    dir_ = SORT_DIRS.get(direction.lower())
    if col is None or dir_ is None:
        raise ValueError("invalid sort")             # return 400
    # Only allow-listed constants are interpolated; all data values (after, limit) are bound
    sql = f"SELECT o.id, o.total FROM orders o ORDER BY {col} {dir_}, o.id {dir_} LIMIT %s"
    cur.execute(sql, (50,))
```
- Append the primary key (`o.id`) as a tie-breaker for deterministic order (Item 11), and check whether each sortable column needs an index (Item 20).
- Source: https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html

## Item 48: Use EXECUTE ... USING and format('%I') for DB-Side Dynamic SQL
- **Rule**: Inside PL/pgSQL or other DB functions building dynamic SQL, bind values with `EXECUTE ... USING` and quote identifiers with `format('%I', ...)` (restricting identifiers to an allow-list or catalog-verified objects in an allowed schema). Never concatenate values with `||`.
- **Why**: OWASP: "Binding procedure arguments protects the call, not dynamic SQL constructed inside the procedure." PostgreSQL docs: `USING` is "much less prone to SQL-injection attacks since there is no need for quoting or escaping."
```sql
-- Bad
EXECUTE 'SELECT count(*) FROM ' || tabname || ' WHERE owner = ''' || owner || '''' INTO c;
-- Good
EXECUTE format('SELECT count(*) FROM %I.%I WHERE owner = $1', 'app', tabname)
   INTO c USING owner;
```
- While `%L` (= `quote_nullable`) formats literals safely, `USING` is better (no type conversion or quoting pitfalls). Note `quote_literal` turns the whole statement into `NULL` if an argument is `NULL`.
- `EXECUTE` replans every invocation (no plan caching), which can actually help when optimal plans vary sharply by parameter values.
- **Dialects**: SQL Server uses `sp_executesql @sql, N'@owner nvarchar(100)', @owner = @owner` plus `QUOTENAME()`. MySQL stored procedures use `PREPARE stmt FROM @sql; EXECUTE stmt USING @v;`.
- Sources: https://www.postgresql.org/docs/18/plpgsql-statements.html, https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html

## Item 49: Escape LIKE Wildcards
- **Rule**: When embedding user input into a `LIKE` pattern, escape `\`, `%`, and `_` in addition to binding the parameter, and enforce a minimum input length.
- **Why**: Binding alone still lets `%` and `_` act as wildcards, enabling unintended matches (`a%`) or expensive backtracking/scans (`%_%_%_%`, DoS).
```python
def like_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

cur.execute("SELECT id, name FROM products WHERE name ILIKE %s ESCAPE '\\'", (f"%{like_escape(q)}%",))
```
- PostgreSQL's default escape character is backslash (overridable via `ESCAPE`; double it in literals if `standard_conforming_strings` is off). MySQL also defaults to backslash. SQL Server uses `ESCAPE` or bracket escaping (`[%]`).
- Source: https://www.postgresql.org/docs/18/functions-matching.html

## Item 50: Pin search_path and Revoke PUBLIC EXECUTE on SECURITY DEFINER
- **Rule**: On every `SECURITY DEFINER` function, attach `SET search_path = <trusted_schema>, pg_temp` (with `pg_temp` last), schema-qualify tables inside the body, and in the same transaction run `REVOKE ALL ... FROM PUBLIC` and `GRANT EXECUTE` only to required roles.
- **Why**: `pg_temp` is searched first by default and is writable by any user. Without a pinned `search_path`, a caller can shadow tables or functions in `pg_temp` and hijack the definer's privileges. New functions default to `PUBLIC` `EXECUTE`.
```sql
BEGIN;
CREATE FUNCTION app.check_password(uname text, pass text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = app, pg_temp
AS $$
DECLARE passed boolean;
BEGIN
  SELECT (pwd_hash = public.crypt(pass, pwd_hash)) INTO passed FROM app.pwds WHERE username = uname;
  RETURN coalesce(passed, false);
END $$;
REVOKE ALL ON FUNCTION app.check_password(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.check_password(text, text) TO app_login;
COMMIT;
```
- Pinning `search_path` hides extensions installed in `public` (e.g., `pgcrypto`'s `crypt`). Schema-qualify them (`public.crypt(...)`) or install extensions in a dedicated `extensions` schema and include it in `search_path` (verified on PG18: unqualified `crypt` fails with `function crypt(text, text) does not exist`).
- If the function creates roles, also pin `createrole_self_grant` in the `SET` clause. Note that attaching `SET` to a SQL-language function prevents inlining into caller queries (performance caveat).
- First ask whether `SECURITY DEFINER` is truly necessary—regular privileges, views, and RLS often suffice (Item 51).
- Source: https://www.postgresql.org/docs/18/sql-createfunction.html (example adapted from PG docs' `check_password` to replace plaintext comparison; assumes `pgcrypto` in `public`)

## Item 51: Use Least-Privilege Roles, Views, and RLS
- **Rule**: Application roles should hold only the required DML privileges (`SELECT`/`INSERT`/`UPDATE`/`DELETE`) on needed tables—never object ownership, DDL rights, `SUPERUSER`, or `BYPASSRLS`. Restrict visible columns/rows via views (consider `security_invoker` on PG15+) or RLS. Use read-only roles for reporting, analytics, and LLM workloads.
- **Why**: Least privilege does not prevent SQLi, but it limits damage if an injection occurs (OWASP). Note `SELECT ... FOR UPDATE` also requires `UPDATE` privilege.
- Full role and RLS DDL lives in `effective-rdb`'s `references/security.md`; in this skill, enumerate the exact privileges required by the queries.
- Sources: https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html, https://www.postgresql.org/docs/18/sql-select.html

## Item 52: Never Expose Raw SQL Errors or Log Secrets
- **Rule**: Never return DB error messages, SQL statements, or stack traces to end users—return a generic message and correlation ID. Handle expected errors (such as unique violations) by checking SQLSTATE (`23505`, etc.) and mapping to user-facing responses. When logging SQL, redact parameter values (passwords, tokens, PII).
- **Why**: Raw errors leak schema names and query structure, aiding blind SQLi. PostgreSQL's `log_min_error_statement` and ORM debug logs can capture sensitive bind values.
- See `secure-coding`'s `references/errors-logging-resources.md` for details.

## Item 53: Enforce DB Permissions as the Boundary for LLM- or User-Authored SQL
- **Rule**: For text-to-SQL or user-authored reporting features, combine these controls—prompt instructions ("only write SELECT") are not a security boundary:
  1. A read-only role restricted to explicitly allowed tables/views (audit access to system catalogs and dangerous functions too)
  2. RLS or tenant-filtered views
  3. `statement_timeout` and a cap on returned rows
  4. A read replica (isolating load and locks from the primary)
  5. Pre-execution SQL parsing confirming a single `SELECT` statement (defense in depth, not a replacement for DB permissions)
  6. Human approval before any write or large-export operation
- Sources: `secure-coding`'s `references/llm-applications.md` (SQL row), https://www.dpriver.com/blog/prompt-engineering-cannot-secure-llm-generated-sql/ (secondary analysis)

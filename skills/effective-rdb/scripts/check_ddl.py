#!/usr/bin/env python3
"""check_ddl.py - Lightweight static linter for RDB DDL and migration SQL (stdlib only).

Uses regular expressions to detect mechanically checkable issues across data types,
constraints, antipatterns, risky schema changes, and privileges.
Because it does not perform full SQL parsing, both false positives and false negatives
are possible—always verify findings manually before adopting them.
When squawk or Atlas (atlas migrate lint) is available, prefer those tools.

Usage:
  check_ddl.py [--dialect postgres|mysql|sqlite] [--format text|json]
               [--min-severity low|medium|high|critical] FILE [FILE ...]
  check_ddl.py --list-rules

Exit codes: 0 = no findings / 1 = findings reported / 2 = input error (missing/unreadable file or invalid args)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass

SEVERITIES = ["low", "medium", "high", "critical"]

RULES = {
    # id: (severity, dialects or None=all, summary)
    "TYPE001": ("high", {"postgres"}, "timestamp (without time zone) column; use timestamptz"),
    "TYPE002": (
        "high",
        {"mysql"},
        "MySQL TIMESTAMP only supports up to 2038-01-19; consider DATETIME(6) with UTC convention",
    ),
    "TYPE003": ("high", {"postgres"}, "money type; use numeric plus a currency code column"),
    "TYPE004": (
        "high",
        None,
        "Money-like column uses floating point (float/double/real); use numeric/DECIMAL or integer minor units",
    ),
    "TYPE005": ("medium", {"postgres"}, "serial/bigserial; use GENERATED ... AS IDENTITY"),
    "TYPE006": ("medium", {"postgres"}, "char(n); use text (+ CHECK)"),
    "TYPE007": ("low", {"postgres"}, "varchar(255); in PostgreSQL prefer text + CHECK when length is a business rule"),
    "TYPE008": ("medium", {"mysql"}, "utf8 / utf8mb3 (deprecated); use utf8mb4"),
    "TYPE009": ("medium", {"postgres"}, "json type; use jsonb in almost all cases"),
    "TYPE010": (
        "medium",
        {"postgres", "mysql"},
        "int/integer primary key; can be exhausted—consider bigint (or UUIDv7)",
    ),
    "TYPE011": (
        "low",
        {"postgres"},
        "Precision-limited timestamp(0)/timestamptz(0); rounding can produce future timestamps",
    ),
    "TYPE012": ("low", {"mysql"}, "ENUM type; consider a lookup table or CHECK if values may change"),
    "KEY001": ("high", None, "Table without a primary key"),
    "FK001": (
        "medium",
        {"postgres", "sqlite"},
        "No index on child-side FK column(s) (this DBMS does not create one automatically)",
    ),
    "FK002": ("low", None, "FK does not explicitly specify ON DELETE (confirm whether default NO ACTION is intended)"),
    "FK003": ("high", None, "*_id column without an FK (suspected Keyless Entry)"),
    "ANTI001": ("medium", None, "*_type and *_id pair (suspected Polymorphic Association; cannot declare FK)"),
    "ANTI002": ("medium", None, "Numbered repeating columns (tag1, tag2, ...); extract to a dependent table"),
    "ANTI003": (
        "medium",
        None,
        "Suspected multi-valued column (*_ids, or string tags/categories/labels/roles); use a junction table",
    ),
    "ANTI004": ("medium", None, "Suspected EAV pattern (attribute and value columns)"),
    "SEC001": ("critical", None, "GRANT ALL / ALL PRIVILEGES; grant only required privileges"),
    "SEC002": (
        "critical",
        None,
        "password column (name does not indicate hash); verify it is not plaintext or reversibly encrypted",
    ),
    "SEC003": (
        "critical",
        {"postgres"},
        "ENABLE ROW LEVEL SECURITY without matching FORCE ROW LEVEL SECURITY (table owner bypasses RLS)",
    ),
    "SEC004": (
        "low",
        {"postgres"},
        "CREATE POLICY without WITH CHECK (USING is reused; confirm write condition is intentional)",
    ),
    "SEC005": ("critical", {"mysql"}, "GRANT to root or '%'; use a dedicated application user with host restriction"),
    "MIG001": ("high", {"postgres"}, "CREATE INDEX on existing table without CONCURRENTLY (blocks writes)"),
    "MIG002": (
        "high",
        {"postgres"},
        "Adding FK/CHECK to existing table without NOT VALID (locks table during full scan)",
    ),
    "MIG003": ("critical", None, "Column or table RENAME; breaks running apps using the old name—use expand/contract"),
    "MIG004": ("critical", None, "DROP COLUMN / DROP TABLE; verify app references were removed in a prior deployment"),
    "MIG005": (
        "high",
        None,
        "Column type change; risks table rewrite and breaking old apps—consider adding a new column",
    ),
    "MIG006": (
        "high",
        {"postgres"},
        "SET NOT NULL on existing column; use CHECK NOT VALID -> VALIDATE -> SET NOT NULL",
    ),
    "MIG007": ("high", None, "ADD COLUMN ... NOT NULL without DEFAULT (fails if existing rows are present)"),
    "MIG008": ("high", None, "ALTER TABLE present without lock wait limit (lock_timeout / lock_wait_timeout)"),
    "MIG009": (
        "high",
        {"postgres"},
        "Direct ADD CONSTRAINT UNIQUE on existing table; create UNIQUE index CONCURRENTLY then ADD CONSTRAINT ... USING INDEX",
    ),
    "MIG010": (
        "medium",
        {"postgres"},
        "ADD COLUMN with volatile DEFAULT (function other than now()); add without default, set default, then backfill",
    ),
}

MONEY_NAME = re.compile(r"(amount|price|total|cost|fee|balance|salary|subtotal|tax|payment|charge)", re.I)
FLOAT_TYPE = re.compile(r"^(float|double|real|double\s+precision|float4|float8)\b", re.I)
DOLLAR_TAG = re.compile(r"\$[A-Za-z_]*\$")


@dataclass
class Finding:
    rule: str
    severity: str
    file: str
    line: int
    table: str
    message: str
    evidence: str


def strip_comments(sql: str) -> str:
    """Replace SQL comments and dollar-quoted $$ bodies with spaces of equal length (preserving line numbers). Keep string literals."""
    out = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if sql.startswith("--", i):
            j = sql.find("\n", i)
            j = n if j == -1 else j
            out.append(" " * (j - i))
            i = j
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append(re.sub(r"[^\n]", " ", sql[i:j]))
            i = j
        elif c == "$":
            m = DOLLAR_TAG.match(sql, i)
            if m:
                tag = m.group(0)
                j = sql.find(tag, i + len(tag))
                j = n if j == -1 else j + len(tag)
                out.append(re.sub(r"[^\n]", " ", sql[i:j]))
                i = j
            else:
                out.append(c)
                i += 1
        elif c == "'":
            j = i + 1
            while j < n:
                if sql[j] == "'" and j + 1 < n and sql[j + 1] == "'":
                    j += 2
                    continue
                if sql[j] == "'":
                    break
                j += 1
            out.append(sql[i : j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def split_statements(sql: str):
    """Return list of (start_offset, statement) split on top-level semicolons (ignoring semicolons in single-quoted strings)."""
    stmts, start, in_str = [], 0, False
    for i, c in enumerate(sql):
        if c == "'":
            in_str = not in_str
        elif c == ";" and not in_str:
            stmts.append((start, sql[start:i]))
            start = i + 1
    if sql[start:].strip():
        stmts.append((start, sql[start:]))
    return [(s + (len(t) - len(t.lstrip())), t.strip()) for s, t in stmts if t.strip()]


def split_top_level(body: str):
    parts, depth, cur = [], 0, []
    for c in body:
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return parts


def ident(s: str) -> str:
    s = s.strip().strip('`"[]')
    return s.split(".")[-1].strip('`"[]').lower()


def cols_of(s: str):
    return [ident(x) for x in s.split(",") if x.strip()]


NAME = r'((?:[`"\[]?[\w$]+[`"\]]?\.)?[`"\[]?[\w$]+[`"\]]?)'


class Checker:
    def __init__(self, dialect: str):
        self.dialect = dialect
        self.findings: list[Finding] = []
        self.created_tables: set[str] = set()
        self.tables = {}  # name -> dict(pk_lead, fks, cols, line, file)
        self.indexes = []  # (table, [cols])
        self.rls_enabled = {}  # table -> (file, line)
        self.rls_forced = set()
        self.timeout_reported = set()
        self.not_null_checks = set()  # (table, col): CHECK (col IS NOT NULL) already added

    def add(self, rule, file, line, table, evidence):
        sev, dialects, msg = RULES[rule]
        if dialects is not None and self.dialect not in dialects:
            return
        ev = re.sub(r"\s+", " ", evidence).strip()[:160]
        self.findings.append(Finding(rule, sev, file, line, table, msg, ev))

    @staticmethod
    def _find_matching_paren(stmt: str, start: int) -> int:
        depth = 0
        for i in range(start, len(stmt)):
            if stmt[i] == "(":
                depth += 1
            elif stmt[i] == ")":
                depth -= 1
                if depth == 0:
                    return i
        return len(stmt)

    def _record_fk(
        self, info: dict, cols: list[str], file: str, item_line: int, table: str, item: str, clause: str
    ) -> None:
        info["fks"].append((cols, item_line, item))
        if not re.search(r"on\s+delete", clause, re.I):
            self.add("FK002", file, item_line, table, item)

    def _handle_table_constraint(self, item: str, low: str, table: str, file: str, item_line: int, info: dict) -> bool:
        """Handle table-level constraints/indexes; return True if item was a constraint/index."""
        tm = re.match(r"(?:constraint\s+\S+\s+)?primary\s+key\s*\(([^)]*)\)", item, re.I)
        if tm:
            info["pk_lead"] = cols_of(tm.group(1))
            return True
        tm = re.match(r"(?:constraint\s+\S+\s+)?unique\s*(?:nulls\s+(?:not\s+)?distinct\s*)?\(([^)]*)\)", item, re.I)
        if tm:
            info["uniques"].append(cols_of(tm.group(1)))
            return True
        tm = re.match(r"(?:constraint\s+\S+\s+)?foreign\s+key\s*\(([^)]*)\)\s*references\s+" + NAME, item, re.I)
        if tm:
            self._record_fk(info, cols_of(tm.group(1)), file, item_line, table, item, item)
            return True
        if re.match(
            r"(constraint|check|exclude|index|key|unique\s+(index|key)|fulltext|spatial|period\s+for|like)\b", low
        ):
            if re.match(r"(index|key)\b", low):  # MySQL inline INDEX/KEY
                km = re.search(r"\(([^)]*)\)", item)
                if km:
                    self.indexes.append((table, cols_of(km.group(1))))
            return True
        return False

    def _handle_column_def(self, item: str, table: str, file: str, item_line: int, info: dict) -> None:
        """Parse a column definition and update table info."""
        cm = re.match(r'([`"\[]?[\w$]+[`"\]]?)\s+(.*)$', item, re.S)
        if not cm:
            return
        col, rest = ident(cm.group(1)), cm.group(2).strip()
        info["cols"][col] = (rest, item_line)
        self.check_column_type(col, rest, file, item_line, table, item)
        if re.search(r"\bprimary\s+key\b", rest, re.I):
            info["pk_lead"] = [col]
            if re.match(r"(int|integer|int4|serial|mediumint|smallint)\b", rest, re.I):
                self.add("TYPE010", file, item_line, table, item)
        if re.search(r"\bunique\b", rest, re.I):
            info["uniques"].append([col])
        if re.search(r"\breferences\s+" + NAME, rest, re.I):
            self._record_fk(info, [col], file, item_line, table, item, rest)

    # ---- CREATE TABLE ----
    def check_create_table(self, stmt, file, line_of):
        m = re.match(
            r"create\s+(?:(?:global\s+|local\s+)?(?:temporary|temp|unlogged)\s+)?table\s+(?:if\s+not\s+exists\s+)?"
            + NAME
            + r"\s*\(",
            stmt,
            re.I,
        )
        if not m:
            return
        table = ident(m.group(1))
        self.created_tables.add(table)
        start = m.end() - 1
        end = self._find_matching_paren(stmt, start)
        body, tail = stmt[start + 1 : end], stmt[end + 1 :]
        line = line_of(0)
        info = {"pk_lead": [], "fks": [], "cols": {}, "line": line, "file": file, "uniques": []}
        for item in split_top_level(body):
            item_line = line_of(stmt.find(item)) if stmt.find(item) >= 0 else line
            if self._handle_table_constraint(item, item.lower(), table, file, item_line, info):
                continue
            self._handle_column_def(item, table, file, item_line, info)
        if not info["pk_lead"]:
            self.add("KEY001", file, line, table, stmt[:80])
        self.check_table_antipatterns(table, info, file)
        if self.dialect == "mysql" and re.search(
            r"charset\s*=?\s*utf8(mb3)?\b|character\s+set\s*=?\s*utf8(mb3)?\b", tail, re.I
        ):
            self.add("TYPE008", file, line, table, tail)
        self.tables[table] = info

    def _check_postgres_column_type(self, t, file, line, table, item):
        if (
            re.match(r"timestamp\b(?!\s*with\s+time\s+zone)", t)
            or re.match(r"timestamp\s*\(\d\)\s*(?!with\s+time\s+zone)", t)
        ) and not re.match(r"timestamptz", t):
            self.add("TYPE001", file, line, table, item)
        if re.match(r"timestamptz\s*\(\s*\d\s*\)|timestamp\s*\(\s*\d\s*\)", t):
            self.add("TYPE011", file, line, table, item)
        if re.match(r"money\b", t):
            self.add("TYPE003", file, line, table, item)
        if re.match(r"(big|small)?serial\d?\b", t):
            self.add("TYPE005", file, line, table, item)
        if re.match(r"(char|character|bpchar)\s*\(\s*\d+\s*\)", t):
            self.add("TYPE006", file, line, table, item)
        if re.match(r"(varchar|character\s+varying)\s*\(\s*255\s*\)", t):
            self.add("TYPE007", file, line, table, item)
        if re.match(r"json\b(?!b)", t):
            self.add("TYPE009", file, line, table, item)

    def _check_mysql_column_type(self, t, file, line, table, item):
        if re.match(r"timestamp\b", t):
            self.add("TYPE002", file, line, table, item)
        if re.search(r"(charset|character\s+set)\s+utf8(mb3)?\b", t):
            self.add("TYPE008", file, line, table, item)
        if re.match(r"enum\s*\(", t):
            self.add("TYPE012", file, line, table, item)

    def check_column_type(self, col, rest, file, line, table, item):
        t = rest.lower()
        if self.dialect == "postgres":
            self._check_postgres_column_type(t, file, line, table, item)
        elif self.dialect == "mysql":
            self._check_mysql_column_type(t, file, line, table, item)
        if FLOAT_TYPE.match(t) and MONEY_NAME.search(col):
            self.add("TYPE004", file, line, table, item)
        if re.fullmatch(r"(password|passwd|pwd|pass)", col):
            self.add("SEC002", file, line, table, item)

    @staticmethod
    def _should_skip_fk_check(col: str, rest: str, table: str, cols: dict, fk_cols: set[str]) -> bool:
        if not col.endswith("_id") or col == "id" or col in fk_cols:
            return True
        if re.search(r"\breferences\b", rest, re.I):
            return True
        if (col[:-3] + "_type") in cols:
            return True  # already reported by ANTI001
        if col == "tenant_id" and table == "tenants":
            return True
        if re.search(r"external|stripe|provider|session|request|trace|correlation|entity|subject|object|target", col):
            return True  # external system IDs or audit target IDs (intentionally without FK)
        return bool(re.search(r"(audit|history|log|event)s?$", table))

    def _check_numbered_columns(self, table: str, cols: dict, file: str) -> None:
        numbered: dict[str, list[str]] = {}
        for col in cols:
            m = re.fullmatch(r"([a-z_]+?)_?(\d)", col)
            if m:
                numbered.setdefault(m.group(1), []).append(col)
        for cs in numbered.values():
            if len(cs) >= 2:
                self.add("ANTI002", file, cols[cs[0]][1], table, ", ".join(cs))

    def check_table_antipatterns(self, table, info, file):
        cols = info["cols"]
        fk_cols = {c for fk in info["fks"] for c in fk[0]}
        for col, (rest, line) in cols.items():
            if col.endswith("_type") and (col[:-5] + "_id") in cols:
                self.add("ANTI001", file, line, table, f"{col}, {col[:-5]}_id")
            if not self._should_skip_fk_check(col, rest, table, cols, fk_cols):
                self.add("FK003", file, line, table, f"{col} {rest}")
            if col.endswith("_ids") or (
                re.fullmatch(r"tags|categories|labels|roles", col)
                and re.match(r"(text|varchar|char|character|longtext|mediumtext)", rest, re.I)
            ):
                self.add("ANTI003", file, line, table, f"{col} {rest}")
        self._check_numbered_columns(table, cols, file)
        names = set(cols)
        if names & {"attribute", "attr", "attr_name", "attribute_name", "key", "field_name"} and names & {
            "value",
            "attr_value",
            "attribute_value",
            "field_value",
        }:
            self.add("ANTI004", file, info["line"], table, ", ".join(sorted(names)))

    def _check_alter_add_column(self, a: str, al: str, table: str, file: str, line: int, existing: bool) -> None:
        if re.search(r"\bnot\s+null\b", al) and not re.search(r"\bdefault\b", al) and existing:
            self.add("MIG007", file, line, table, a)
        dm = re.search(r"\bdefault\s+([\w.]+)\s*\(", al)
        if (
            dm
            and dm.group(1)
            not in ("now", "current_timestamp", "transaction_timestamp", "statement_timestamp", "localtimestamp")
            and existing
        ):
            self.add("MIG010", file, line, table, a)
        cm = re.match(r'add\s+(?:column\s+)?(?:if\s+not\s+exists\s+)?([`"\[]?[\w$]+[`"\]]?)\s+(.*)$', a, re.I | re.S)
        if cm:
            self.check_column_type(ident(cm.group(1)), cm.group(2), file, line, table, a)

    def _check_alter_add_constraint(self, a: str, al: str, table: str, file: str, line: int, existing: bool) -> bool:
        if re.match(r"add\s+(constraint\s+\S+\s+)?(foreign\s+key|check)\b", al):
            if existing and not re.search(r"not\s+valid", al):
                self.add("MIG002", file, line, table, a)
            fm = re.search(r"foreign\s+key\s*\(([^)]*)\)", a, re.I)
            if fm:
                self.tables.setdefault(
                    table, {"pk_lead": [], "fks": [], "cols": {}, "line": line, "file": file, "uniques": []}
                )
                self.tables[table]["fks"].append((cols_of(fm.group(1)), line, a))
            return True
        if re.match(r"add\s+(constraint\s+\S+\s+)?unique\b(?!.*using\s+index)", al):
            if existing:
                self.add("MIG009", file, line, table, a)
            return True
        return False

    def _check_alter_set_not_null(self, a: str, table: str, file: str, line: int, existing: bool) -> None:
        nm = re.search(r"alter\s+(?:column\s+)?([`\"]?[\w$]+[`\"]?)\s+set\s+not\s+null", a, re.I)
        if nm and (table, ident(nm.group(1))) in self.not_null_checks:
            return  # CHECK (col IS NOT NULL) already prepared in the same run (phased procedure)
        if existing:
            self.add("MIG006", file, line, table, a)

    def _check_alter_column_mutation(self, a: str, al: str, table: str, file: str, line: int, existing: bool) -> bool:
        if re.match(r"rename\b", al):
            self.add("MIG003", file, line, table, a)
            return True
        if re.match(r"(change)\s+(column\s+)?", al) and self.dialect == "mysql":
            self.add("MIG003", file, line, table, a)
            self.add("MIG005", file, line, table, a)
            return True
        if re.match(r"drop\s+(column\s+)?(?!constraint|index|key|foreign|primary|check|default|not\s+null)", al):
            if existing:
                self.add("MIG004", file, line, table, a)
            return True
        if re.search(r"alter\s+(column\s+)?\S+\s+(set\s+data\s+)?type\b", al) or (
            self.dialect == "mysql" and re.match(r"modify\b", al)
        ):
            if existing:
                self.add("MIG005", file, line, table, a)
            return True
        return False

    def _check_alter_action(self, action: str, table: str, file: str, line: int, existing: bool) -> None:
        a = action.strip()
        al = a.lower()
        if self._check_alter_column_mutation(a, al, table, file, line, existing):
            return
        if re.search(r"alter\s+(column\s+)?\S+\s+set\s+not\s+null", al) and not re.search(r"not\s+valid", al):
            self._check_alter_set_not_null(a, table, file, line, existing)
        elif self._check_alter_add_constraint(a, al, table, file, line, existing):
            return
        elif re.match(r"add\s+(column\s+)?(if\s+not\s+exists\s+)?", al) and not re.match(
            r"add\s+(constraint|primary|index|key|unique|foreign|check)", al
        ):
            self._check_alter_add_column(a, al, table, file, line, existing)

    def _check_alter_table(self, table: str, rest: str, stmt: str, file: str, line: int, has_timeout: bool) -> None:
        existing = table not in self.created_tables
        if re.search(r"\benable\s+row\s+level\s+security\b", rest, re.I):
            self.rls_enabled.setdefault(table, (file, line))
        if re.search(r"\bforce\s+row\s+level\s+security\b", rest, re.I) and not re.search(
            r"\bno\s+force\b", rest, re.I
        ):
            self.rls_forced.add(table)
        if (
            not has_timeout
            and existing
            and file not in self.timeout_reported
            and re.search(r"\b(add|drop|alter|rename|modify|change)\b", rest, re.I)
            and not re.search(r"row\s+level\s+security", rest, re.I)
        ):
            self.timeout_reported.add(file)  # report once per file
            self.add("MIG008", file, line, table, stmt)
        for action in split_top_level(rest):
            self._check_alter_action(action, table, file, line, existing)

    # ---- Other statements ----
    def check_statement(self, stmt, file, line_of, has_timeout):
        low = stmt.lower()
        line = line_of(0)
        if re.match(r"create\s+(?:(?:global\s+|local\s+)?(?:temporary|temp|unlogged)\s+)?table\b", low):
            self.check_create_table(stmt, file, line_of)
            return
        m = re.match(
            r"create\s+(unique\s+)?index\s+(concurrently\s+)?(?:if\s+not\s+exists\s+)?(?:\S+\s+)?on\s+(?:only\s+)?"
            + NAME
            + r"\s*(?:using\s+\w+\s*)?\(([^)]*)\)",
            stmt,
            re.I,
        )
        if m:
            table = ident(m.group(3))
            self.indexes.append((table, cols_of(re.sub(r"\([^)]*\)", "", m.group(4)))))
            if not m.group(2) and table not in self.created_tables:
                self.add("MIG001", file, line, table, stmt)
            return
        m = re.match(r"alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?" + NAME + r"\s+(.*)$", stmt, re.I | re.S)
        if m:
            self._check_alter_table(ident(m.group(1)), m.group(2), stmt, file, line, has_timeout)
            return
        self._check_misc_statement(stmt, low, file, line)

    def _check_misc_statement(self, stmt: str, low: str, file: str, line: int) -> None:
        if (
            re.match(r"create\s+(database|schema)\b", low)
            and self.dialect == "mysql"
            and re.search(r"(charset|character\s+set)\s*=?\s*utf8(mb3)?\b", low)
        ):
            self.add("TYPE008", file, line, "", stmt)
        elif re.match(r"drop\s+table\b", low):
            self.add("MIG004", file, line, "", stmt)
        elif re.match(r"grant\b", low):
            if re.search(r"\ball(\s+privileges)?\b\s+on\b", low):
                self.add("SEC001", file, line, "", stmt)
            if re.search(r"\bto\s+['`\"]?root['`\"]?|@\s*['`\"]%['`\"]", low):
                self.add("SEC005", file, line, "", stmt)
        else:
            m = re.match(r"create\s+policy\s+\S+\s+on\s+" + NAME, stmt, re.I)
            if m and not re.search(r"\bwith\s+check\b", low) and not re.search(r"\bfor\s+(select|delete)\b", low):
                self.add("SEC004", file, line, ident(m.group(1)), stmt)

    def finish(self):
        for table, (file, line) in self.rls_enabled.items():
            if table not in self.rls_forced:
                self.add("SEC003", file, line, table, f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        for table, info in self.tables.items():
            for cols, line, item in info["fks"]:
                if self.is_indexed(table, info, cols):
                    continue
                self.add("FK001", info["file"], line, table, item)

    def is_indexed(self, table, info, cols):
        n = len(cols)
        cands = [info["pk_lead"]] + info["uniques"] + [c for t, c in self.indexes if t == table]
        return any(idx and set(idx[:n]) == set(cols) for idx in cands)


def line_mapper(text, base):
    def f(offset):
        return text.count("\n", 0, base + max(offset, 0)) + 1

    return f


NOT_NULL_CHECK_RE = re.compile(
    r"alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?"
    + NAME
    + r"\s+add\s+constraint\s+\S+\s+check\s*\(\s*([`\"]?[\w$]+[`\"]?)\s+is\s+not\s+null\s*\)",
    re.I,
)


def run(files, dialect):
    checker = Checker(dialect)
    texts = []
    for path in files:
        try:
            with open(path, encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as e:
            print(f"error: {path}: {e.strerror}", file=sys.stderr)
            return None
        except UnicodeDecodeError:
            print(f"error: {path}: cannot decode as UTF-8", file=sys.stderr)
            return None
        texts.append((path, strip_comments(raw)))
    for (
        _,
        clean,
    ) in texts:  # collect CHECK (col IS NOT NULL) across all files first (supports multi-file phased migrations)
        for m in NOT_NULL_CHECK_RE.finditer(clean):
            checker.not_null_checks.add((ident(m.group(1)), ident(m.group(2))))
    for path, clean in texts:
        low = clean.lower()
        has_timeout = bool(re.search(r"lock_timeout|lock_wait_timeout", low))
        for base, stmt in split_statements(clean):
            checker.check_statement(stmt, path, line_mapper(clean, base), has_timeout)
    checker.finish()
    seen, uniq = set(), []
    for f in checker.findings:
        key = (f.rule, f.file, f.line, f.table, f.evidence)
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    uniq.sort(key=lambda f: (f.file, f.line, -SEVERITIES.index(f.severity), f.rule))
    return uniq


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Lightweight static linter for RDB DDL and migration SQL. Verify results manually (false positives/negatives possible).",
        epilog="Exit codes: 0=no findings, 1=findings reported, 2=input error",
    )
    p.add_argument("files", nargs="*", help=".sql files to check")
    p.add_argument(
        "--dialect", choices=["postgres", "mysql", "sqlite"], default="postgres", help="SQL dialect (default: postgres)"
    )
    p.add_argument("--format", choices=["text", "json"], default="text", help="Output format (default: text)")
    p.add_argument(
        "--min-severity",
        choices=SEVERITIES,
        default="low",
        help="Only report findings at or above this severity (default: low)",
    )
    p.add_argument("--list-rules", action="store_true", help="List all rules and exit")
    args = p.parse_args(argv)

    if args.list_rules:
        for rid, (sev, dialects, msg) in RULES.items():
            d = ",".join(sorted(dialects)) if dialects else "all"
            print(f"{rid}\t{sev}\t{d}\t{msg}")
        return 0
    if not args.files:
        p.print_usage(sys.stderr)
        print("error: specify at least one file", file=sys.stderr)
        return 2

    findings = run(args.files, args.dialect)
    if findings is None:
        return 2
    th = SEVERITIES.index(args.min_severity)
    findings = [f for f in findings if SEVERITIES.index(f.severity) >= th]

    if args.format == "json":
        print(
            json.dumps(
                {"dialect": args.dialect, "count": len(findings), "findings": [asdict(f) for f in findings]},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for f in findings:
            where = f"{f.file}:{f.line}"
            tbl = f" [{f.table}]" if f.table else ""
            print(f"{where}: {f.severity.upper()} {f.rule}{tbl} {f.message}\n    > {f.evidence}")
        counts = {s: sum(1 for f in findings if f.severity == s) for s in reversed(SEVERITIES)}
        summary = ", ".join(f"{s}={c}" for s, c in counts.items())
        print(
            f"\n{len(findings)} finding(s) ({summary}). dialect={args.dialect}. Lightweight regex check—verify manually for false positives/negatives."
        )
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

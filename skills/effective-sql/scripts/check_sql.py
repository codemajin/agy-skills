#!/usr/bin/env python3
"""check_sql.py - Lightweight SQL checker for the effective-sql skill (stdlib only).

Lexically scans .sql files and SQL string literals embedded in source code
(.py/.js/.ts/.go/.java/.kt/.rb, etc.) and reports findings with effective-sql item numbers.
Because it does not perform full SQL parsing, both false positives and false negatives
are possible—always verify findings manually before adopting them.

Usage:
  check_sql.py [--dialect postgres|mysql|sqlite|sqlserver] [--format text|json]
               [--min-severity info|low|medium|high|critical] PATH [PATH ...]
  check_sql.py --list-rules

Suppression: put `check-sql: ignore=SQL006,SQL007` (or `ignore=all`) on the flagged line or the line above it.
Exit codes: 0 = no findings / 1 = findings reported / 2 = input error
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITIES = ["info", "low", "medium", "high", "critical"]

RULES = {
    "SQL001": (
        "high",
        4,
        "`= NULL` / `<> NULL` always evaluates to NULL (falsy); use IS [NOT] NULL or IS [NOT] DISTINCT FROM",
    ),
    "SQL002": (
        "high",
        5,
        "NOT IN (SELECT ...) returns 0 rows if the subquery yields any NULL and cannot anti-join; use NOT EXISTS",
    ),
    "SQL003": (
        "medium",
        6,
        "BETWEEN on a timestamp column (inclusive on both ends); use a half-open interval `>= start AND < end` (fine for date columns)",
    ),
    "SQL004": (
        "medium",
        7,
        "Column from a LEFT JOINed table referenced in WHERE; move right-table filters to ON (or use INNER JOIN if intentional)",
    ),
    "SQL005": (
        "medium",
        11,
        "LIMIT / FETCH / TOP without ORDER BY returns an unpredictable subset; add a unique ORDER BY",
    ),
    "SQL006": ("low", 13, "SELECT *; list required columns explicitly (except inside EXISTS or ad-hoc queries)"),
    "SQL007": (
        "low",
        14,
        "Comma join; use explicit JOIN ... ON (omitting a WHERE predicate produces a Cartesian product)",
    ),
    "SQL008": (
        "medium",
        19,
        "Column wrapped in a function in WHERE / ON prevents normal index usage; rewrite as a range or add a matching expression index",
    ),
    "SQL009": (
        "medium",
        23,
        "Leading-wildcard LIKE cannot use a B-tree index; consider pg_trgm or full-text search and escape % _ \\ in input (#49)",
    ),
    "SQL010": ("medium", 33, "Large or parameterized OFFSET; use keyset (seek) pagination for deep pages"),
    "SQL011": (
        "medium",
        35,
        "ORDER BY random() / RAND() / NEWID() sorts the entire table; use an alternative on large tables",
    ),
    "SQL012": ("high", 54, "UPDATE / DELETE without WHERE affects every row; confirm this is intentional"),
    "SQL013": (
        "high",
        48,
        "Dynamic SQL string concatenation; pass values via EXECUTE ... USING / sp_executesql and identifiers via format('%I') + allow-list",
    ),
    "SQL014": (
        "high",
        50,
        "SECURITY DEFINER function missing pinned search_path (or pg_temp is not last); add SET search_path = <schema>, pg_temp",
    ),
    "SQL015": (
        "info",
        42,
        "MERGE can hit unique constraint violations under concurrent inserts; consider INSERT ... ON CONFLICT for upserts",
    ),
    "SQL016": (
        "critical",
        46,
        "Value interpolated or concatenated into SQL string (SQL injection); bind values via placeholders and pick identifiers from allow-lists",
    ),
    "SQL017": (
        "medium",
        50,
        "SECURITY DEFINER function does not revoke EXECUTE from PUBLIC (not found in the same file)",
    ),
    "SQL018": (
        "low",
        8,
        "LEFT JOIN with count(*) counts unmatched rows as 1; count a NOT NULL column on the right table instead",
    ),
    "SQL019": ("medium", 39, "NOLOCK / READ UNCOMMITTED can read uncommitted, duplicate, or missing rows"),
}

SQL_EXT = {".sql"}
CODE_EXT = {
    ".py": "py",
    ".js": "js",
    ".jsx": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".ts": "js",
    ".tsx": "js",
    ".go": "go",
    ".java": "java",
    ".kt": "kt",
    ".rb": "rb",
}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".tox", "vendor", "target"}

SQL_START = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH|MERGE)\b", re.I)
IGNORE_RE = re.compile(r"check-sql:\s*ignore=([A-Za-z0-9_,]+)")


@dataclass
class Finding:
    path: str
    line: int
    rule: str
    severity: str
    item: int
    message: str
    snippet: str


# ---------------------------------------------------------------- SQL lexing

DOLLAR_RE = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)?\$")


def _blank_sql_comment(text: str, i: int, code: list[str], masked: list[str]) -> int | None:
    n = len(text)
    nxt = text[i + 1] if i + 1 < n else ""
    if text[i] == "-" and nxt == "-":
        j = text.find("\n", i)
        j = n if j == -1 else j
        for k in range(i, j):
            code[k] = masked[k] = " "
        return j
    if text[i] == "/" and nxt == "*":
        j = text.find("*/", i + 2)
        j = n if j == -1 else j + 2
        for k in range(i, j):
            if text[k] != "\n":
                code[k] = masked[k] = " "
        return j
    return None


def _mask_single_quoted(text: str, i: int, masked: list[str]) -> int:
    n = len(text)
    backslash = i > 0 and text[i - 1] in "eE" and (i < 2 or not (text[i - 2].isalnum() or text[i - 2] == "_"))
    j = i + 1
    while j < n:
        if backslash and text[j] == "\\":
            j += 2
            continue
        if text[j] == "'":
            if j + 1 < n and text[j + 1] == "'":
                j += 2
                continue
            break
        j += 1
    for k in range(i + 1, min(j, n)):
        if text[k] != "\n":
            masked[k] = "x"
    return j + 1


def lex_sql(text: str):
    """Return (code, masked, dollar_regions) where code blanks comments and masked also replaces '...' contents with 'x'.
    Preserves string length and newline positions, and records dollar-quoted body ranges."""
    n = len(text)
    code = list(text)
    masked = list(text)
    dollar_regions = []
    i = 0
    dollar_tag = None
    dollar_start = 0
    while i < n:
        comment_end = _blank_sql_comment(text, i, code, masked)
        if comment_end is not None:
            i = comment_end
            continue
        c = text[i]
        if c == "'":
            i = _mask_single_quoted(text, i, masked)
            continue
        if c == "$":
            m = DOLLAR_RE.match(text, i)
            if m and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
                tag = m.group(0)
                if dollar_tag is None:
                    dollar_tag, dollar_start, i = tag, m.end(), m.end()
                    continue
                if tag == dollar_tag:
                    dollar_regions.append((dollar_start, i))
                    dollar_tag, i = None, m.end()
                    continue
        i += 1
    if dollar_tag is not None:
        dollar_regions.append((dollar_start, n))
    return "".join(code), "".join(masked), dollar_regions


def split_ranges(masked: str, start: int, end: int, skip_regions=()):
    """Split masked[start:end] on ';' into (s, e) ranges, ignoring semicolons inside skip_regions."""
    out = []
    s = start
    i = start
    regions = sorted(skip_regions)
    while i < end:
        inside = next(((a, b) for a, b in regions if a <= i < b), None)
        if inside:
            i = inside[1]
            continue
        if masked[i] == ";":
            out.append((s, i))
            s = i + 1
        i += 1
    if s < end:
        out.append((s, end))
    return [(a, b) for a, b in out if masked[a:b].strip()]


CLAUSE_KW = re.compile(
    r"\b(SELECT|WHERE|ON|HAVING|AND|OR|SET|WHEN|THEN|ELSE|GROUP\s+BY|ORDER\s+BY|RETURNING|VALUES|FROM|JOIN|USING)\b",
    re.I,
)
WHERE_CTX = {"WHERE", "ON", "HAVING", "AND", "OR"}
ALIAS_STOP = {
    "ON",
    "USING",
    "WHERE",
    "JOIN",
    "LEFT",
    "RIGHT",
    "INNER",
    "FULL",
    "CROSS",
    "NATURAL",
    "OUTER",
    "LATERAL",
    "SET",
    "GROUP",
    "ORDER",
    "LIMIT",
    "HAVING",
    "WINDOW",
    "UNION",
    "EXCEPT",
    "INTERSECT",
    "RETURNING",
    "FOR",
    "OFFSET",
    "FETCH",
    "VALUES",
    "AS",
    "SELECT",
    "FROM",
    "AND",
    "OR",
    "WITH",
}


def find_last_clause(masked: str, pos: int, lo: int, skip=()) -> str:
    last = ""
    for m in CLAUSE_KW.finditer(masked, lo, pos):
        kw = re.sub(r"\s+", " ", m.group(1).upper())
        if kw not in skip:
            last = kw
    return last


def depth_map(s: str):
    d = 0
    out = []
    for ch in s:
        if ch == "(":
            out.append(d)
            d += 1
        elif ch == ")":
            d = max(d - 1, 0)
            out.append(d)
        else:
            out.append(d)
    return out


FUNC_ON_COL = re.compile(
    r"\b(DATE|LOWER|UPPER|YEAR|MONTH|DAY|EXTRACT|DATE_TRUNC|DATE_FORMAT|TO_CHAR|TRIM|SUBSTR|SUBSTRING|COALESCE|"
    r"IFNULL|ISNULL|CAST|CONVERT|STRFTIME|LENGTH)\s*\(\s*(?:'[^']*'\s*,\s*|\w+\s+FROM\s+)?"
    r"((?:[A-Za-z_]\w*\.)?[A-Za-z_]\w*)(?:\s*,\s*[^()]*?|\s+AS\s+\w+(?:\s*\(\s*\d+\s*\))?)?\)\s*"
    r"(=|<>|!=|<=|>=|<|>|\bIN\b|\bBETWEEN\b|\bLIKE\b|\bILIKE\b)",
    re.I,
)
TIME_COL = re.compile(r"(_at|_time|time|timestamp|_ts|datetime|_dt)$", re.I)
CLAUSE_END = re.compile(
    r"\b(GROUP\s+BY|ORDER\s+BY|LIMIT|HAVING|WINDOW|UNION|EXCEPT|INTERSECT|RETURNING|OFFSET|FETCH|FOR\s+UPDATE|FOR\s+SHARE)\b",
    re.I,
)


def _check_null_and_subquery_rules(masked: str, seg: str, s: int, add) -> None:
    # SQL001 = NULL
    for m in re.finditer(r"(<>|!=)\s*NULL\b", seg, re.I):
        add("SQL001", s + m.start())
    for m in re.finditer(r"(?<![:<>!=])=\s*NULL\b", seg, re.I):
        last = find_last_clause(masked, s + m.start(), s)
        if last in ("THEN", "ELSE"):
            # After CASE value positions (THEN/ELSE), skip CASE keywords to inspect the enclosing clause (e.g. SET a = CASE ... END, b = NULL)
            last = find_last_clause(masked, s + m.start(), s, skip=("WHEN", "THEN", "ELSE"))
        if last not in ("SET", ""):
            add("SQL001", s + m.start())

    # SQL002 NOT IN (SELECT
    for m in re.finditer(r"\bNOT\s+IN\s*\(\s*SELECT\b", seg, re.I):
        add("SQL002", s + m.start())


def _check_predicate_rules(code: str, masked: str, seg: str, cseg: str, s: int, e: int, add) -> None:
    _check_null_and_subquery_rules(masked, seg, s, add)

    # SQL003 BETWEEN on time column
    for m in re.finditer(r"\b(?:\w+\.)?(\w+)\s+(?:NOT\s+)?BETWEEN\b", seg, re.I):
        col = m.group(1)
        tail = code[s + m.end() : min(e, s + m.end() + 160)]
        if TIME_COL.search(col) or re.search(r"\d{1,2}:\d{2}", tail.split("\n")[0]):
            add("SQL003", s + m.start())

    # SQL008 function on column in WHERE/ON
    for m in FUNC_ON_COL.finditer(seg):
        if find_last_clause(masked, s + m.start(), s) in WHERE_CTX:
            add("SQL008", s + m.start())

    # SQL009 leading wildcard LIKE (inspect code because literal contents matter)
    for m in re.finditer(r"\bI?LIKE\s+(?:N?'%|CONCAT\s*\(\s*'%'|'%'\s*\|\||'%'\s*\+)", cseg, re.I):
        add("SQL009", s + m.start())


def _check_pagination_and_select_rules(seg: str, s: int, add) -> None:
    # SQL010 OFFSET
    for m in re.finditer(r"\bOFFSET\s+(\d+)", seg, re.I):
        if int(m.group(1)) >= 1000:
            add("SQL010", s + m.start())
    for m in re.finditer(r"\bOFFSET\s+(\$\d+|\?|:\w+|%s|%\(\w+\)s|@\w+|\{)", seg, re.I):
        add("SQL010", s + m.start(), severity="low")
    for m in re.finditer(r"\bLIMIT\s+(\d+)\s*,\s*\d+", seg, re.I):
        if int(m.group(1)) >= 1000:
            add("SQL010", s + m.start())

    # SQL011 random ordering
    for m in re.finditer(r"\bORDER\s+BY\s+(RANDOM|RAND|NEWID)\s*\(\s*\)", seg, re.I):
        add("SQL011", s + m.start())

    # SQL006 SELECT *
    for m in re.finditer(r"\bSELECT\s+(?:DISTINCT\s+)?(?:\w+\.)?\*", seg, re.I):
        before = seg[: m.start()]
        if re.search(r"\bEXISTS\s*\(\s*$", before, re.I):
            continue
        add("SQL006", s + m.start())


def _check_join_and_hint_rules(seg: str, s: int, add) -> None:
    # SQL007 comma join
    for m in re.finditer(
        r"\bFROM\s+([A-Za-z_][\w.\"]*)(?:\s+(?:AS\s+)?([A-Za-z_]\w*))?\s*,\s*([A-Za-z_][\w.\"]*)", seg, re.I
    ):
        alias = (m.group(2) or "").upper()
        if alias in ALIAS_STOP:
            continue
        second = m.group(3).upper()
        rest = seg[m.end() :].lstrip()
        if second in ("LATERAL",) or rest.startswith("(") or seg[m.end(1) : m.end(1) + 1] == "(":
            continue
        add("SQL007", s + m.start())

    # SQL019 NOLOCK / READ UNCOMMITTED
    for m in re.finditer(r"\bNOLOCK\b|\bREAD\s+UNCOMMITTED\b", seg, re.I):
        add("SQL019", s + m.start())

    # SQL015 MERGE
    for m in re.finditer(r"\bMERGE\s+INTO\b", seg, re.I):
        add("SQL015", s + m.start())


def _check_dynamic_sql_rules(seg: str, cseg: str, s: int, add, ctx: dict) -> None:
    # SQL013 dynamic SQL concatenation (PL/pgSQL, T-SQL, MySQL)
    for m in re.finditer(r"\bEXECUTE\s+(?!IMMEDIATE\b)(?!format\s*\()[^;]*?\|\|", seg, re.I):
        add("SQL013", s + m.start())
    for m in re.finditer(r"\bEXECUTE\s+format\s*\(\s*'((?:[^']|'')*)'", cseg, re.I):
        if "%s" in m.group(1):
            add("SQL013", s + m.start())
    if ctx.get("has_execute"):
        for m in re.finditer(r":=\s*'[^']*'\s*\|\||\|\|\s*'[^']*'\s*;", seg):
            add("SQL013", s + m.start())
    if ctx.get("dialect") == "sqlserver" and ctx.get("has_exec"):
        for m in re.finditer(r"'\s*\+\s*@\w+|@\w+\s*\+\s*N?'", seg):
            add("SQL013", s + m.start())
    if ctx.get("dialect") == "mysql" and ctx.get("has_prepare"):
        for m in re.finditer(r"SET\s+@\w+\s*=\s*CONCAT\s*\(", seg, re.I):
            add("SQL013", s + m.start(), severity="medium")


def _check_dml_and_limit_rules(seg: str, s: int, add) -> None:
    # SQL012 UPDATE/DELETE without WHERE
    for m in re.finditer(
        r"\bUPDATE\s+(?:ONLY\s+)?([A-Za-z_`\[\"][\w.`\[\]\"]*)(?:\s+(?:AS\s+)?([A-Za-z_]\w*))?\s+SET\b", seg, re.I
    ):
        tbl = m.group(1).upper()
        if tbl in ("SET", "ON", "OF", "SKIP", "NOWAIT"):
            continue
        if not re.search(r"\bWHERE\b", seg[m.end() :], re.I):
            add("SQL012", s + m.start())
    for m in re.finditer(r"\bDELETE\s+FROM\s+[A-Za-z_`\[\"]", seg, re.I):
        if not re.search(r"\bWHERE\b", seg[m.end() :], re.I):
            add("SQL012", s + m.start())

    # SQL005 LIMIT without ORDER BY
    for m in re.finditer(r"\bLIMIT\s+(?!ALL\b)\S|\bFETCH\s+(?:FIRST|NEXT)\b|\bSELECT\s+TOP\b", seg, re.I):
        if not re.search(r"\bORDER\s+BY\b", seg[: m.start()] if "TOP" not in m.group(0).upper() else seg, re.I):
            add("SQL005", s + m.start())


def _find_where_clause_for_alias(seg: str, depths: list[int], pos: int, d: int) -> tuple[int, str] | None:
    wm = None
    for w in re.finditer(r"\bWHERE\b", seg[pos:], re.I):
        if depths[pos + w.start()] == d:
            wm = pos + w.start()
            break
    if wm is None:
        return None
    end = len(seg)
    for k in range(wm, len(seg)):
        if seg[k] == ")" and depths[k] < d:
            end = k
            break
    ce = CLAUSE_END.search(seg, wm, end)
    if ce:
        end = ce.start()
    return wm, seg[wm:end]


def _check_left_join_rules(seg: str, s: int, add) -> None:
    # SQL004 LEFT JOIN column in WHERE / SQL018 count(*)
    depths = depth_map(seg)
    left_aliases = []
    for m in re.finditer(
        r"\bLEFT\s+(?:OUTER\s+)?JOIN\s+(?!LATERAL\b)([A-Za-z_][\w.\"]*)(?:\s+(?:AS\s+)?([A-Za-z_]\w*))?", seg, re.I
    ):
        name = m.group(1)
        alias = m.group(2) if m.group(2) and m.group(2).upper() not in ALIAS_STOP else name.split(".")[-1]
        left_aliases.append((alias, m.start(), depths[m.start()]))
    for alias, pos, d in left_aliases:
        found_where = _find_where_clause_for_alias(seg, depths, pos, d)
        if found_where is None:
            continue
        wm, clause = found_where
        for cm in re.finditer(r"\b" + re.escape(alias) + r"\.(\w+)", clause):
            if re.match(r"\s+IS\s+(NOT\s+)?NULL\b", clause[cm.end() :], re.I):
                continue
            add("SQL004", s + wm + cm.start())
            break
    if left_aliases and re.search(r"\bGROUP\s+BY\b", seg, re.I):
        join_depths = {d for _, _, d in left_aliases}
        for m in re.finditer(r"\bCOUNT\s*\(\s*\*\s*\)", seg, re.I):
            if depths[m.start()] in join_depths:
                add("SQL018", s + m.start())
                break


def check_statement(code: str, masked: str, s: int, e: int, add, ctx: dict, structural: bool = True):
    """Inspect a single statement slice [s, e) of code/masked and report via add(rule, pos)."""
    seg = masked[s:e]
    cseg = code[s:e]
    _check_predicate_rules(code, masked, seg, cseg, s, e, add)
    _check_pagination_and_select_rules(seg, s, add)
    _check_join_and_hint_rules(seg, s, add)
    _check_dynamic_sql_rules(seg, cseg, s, add, ctx)
    if not structural:
        return
    _check_dml_and_limit_rules(seg, s, add)
    _check_left_join_rules(seg, s, add)


FUNC_HDR = re.compile(r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(FUNCTION|PROCEDURE)\s+([A-Za-z_][\w.\"]*)", re.I)


def _mask_inner_regions(masked: str, s: int, e: int, inner: list[tuple[int, int]]) -> str:
    outer_mask = list(masked[s:e])
    for a, b in inner:
        for k in range(a - s, min(b, e) - s):
            if outer_mask[k] != "\n":
                outer_mask[k] = " "
    return "".join(outer_mask)


def _check_security_definer(outer: str, masked: str, s: int, add) -> None:
    hm = FUNC_HDR.search(outer)
    if not (hm and re.search(r"\bSECURITY\s+DEFINER\b", outer, re.I)):
        return
    sp = re.search(r"\bSET\s+search_path\s*(?:=|TO)\s*([^\n;]+)", outer, re.I)
    if not sp:
        add("SQL014", s + hm.start())
    else:
        val = re.split(r"\b(AS|LANGUAGE|SECURITY|BEGIN|RETURNS|IMMUTABLE|STABLE|VOLATILE)\b", sp.group(1), flags=re.I)[
            0
        ]
        parts = [p.strip().strip("'\"").lower() for p in val.split(",") if p.strip()]
        if not parts or parts[-1] != "pg_temp":
            add("SQL014", s + hm.start(), "medium")
    fname = hm.group(2).split(".")[-1].strip('"')
    revoked = re.search(
        r"\bREVOKE\s+(?:ALL|EXECUTE)\b[^;]*\bON\s+(?:FUNCTION|PROCEDURE|ROUTINE)\s+(?:[\w\"]+\.)?\"?"
        + re.escape(fname)
        + r"\b[^;]*\bFROM\s+PUBLIC\b",
        masked,
        re.I,
    ) or re.search(r"\bREVOKE\s+EXECUTE\s+ON\s+(?:FUNCTIONS|ROUTINES)\s+FROM\s+PUBLIC\b", masked, re.I)
    if not revoked:
        add("SQL017", s + hm.start())


def check_sql_text(text: str, add_at, dialect: str, structural: bool = True):
    """Check SQL text and report findings via add_at(rule, offset, severity=None)."""
    code, masked, regions = lex_sql(text)
    ctx = {
        "dialect": dialect,
        "has_execute": bool(re.search(r"\bEXECUTE\b", masked, re.I)),
        "has_exec": bool(re.search(r"\bEXEC(UTE)?\b|sp_executesql", masked, re.I)),
        "has_prepare": bool(re.search(r"\bPREPARE\b", masked, re.I)),
    }

    def add(rule, pos, severity=None):
        add_at(rule, pos, severity)

    for s, e in split_ranges(masked, 0, len(masked), regions):
        inner = [(a, b) for a, b in regions if s <= a and b <= e + 1]
        for a, b in inner:
            for bs, be in split_ranges(masked, a, b):
                check_statement(code, masked, bs, be, add, ctx, structural)
        outer = _mask_inner_regions(masked, s, e, inner)
        if not inner:
            check_statement(code, masked, s, e, add, ctx, structural)
        _check_security_definer(outer, masked, s, add)


# ---------------------------------------------------------------- String literals in source code


@dataclass
class StringLiteral:
    start: int  # start offset of literal contents in file
    end: int  # offset immediately after closing quote
    content: str
    prefix: str
    quote: str
    open_pos: int  # start offset of opening quote (including prefix)


def _match_literal_open(src: str, i: int, lang: str) -> tuple[str, str | None, int]:
    if lang == "py":
        m = re.match(r"([rRbBuUfF]{0,2})(\"\"\"|'''|\"|')", src[i : i + 5])
        if m and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] == "_")):
            return m.group(1), m.group(2), i + len(m.group(1))
        return "", None, i
    if lang in ("java", "kt") and src.startswith('"""', i):
        return "", '"""', i
    c = src[i]
    if c in "\"'" or (c == "`" and lang in ("js", "go")):
        return "", c, i
    return "", None, i


def _scan_literal_end(src: str, start: int, quote: str, lang: str, raw: bool) -> int:
    n = len(src)
    j = start
    while j < n:
        if not raw and src[j] == "\\" and quote != "`":
            j += 2
            continue
        if lang == "js" and quote == "`" and src[j] == "\\":
            j += 2
            continue
        if src.startswith(quote, j):
            break
        if len(quote) == 1 and quote != "`" and src[j] == "\n" and lang != "rb":
            break
        j += 1
    return j


def scan_literals(src: str, lang: str):
    lits = []
    n = len(src)
    i = 0
    line_comment = "#" if lang in ("py", "rb") else "//"
    block = lang in ("js", "go", "java", "kt")
    while i < n:
        if src.startswith(line_comment, i):
            j = src.find("\n", i)
            i = n if j == -1 else j
            continue
        if block and src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j == -1 else j + 2
            continue
        open_pos = i
        prefix, quote, qpos = _match_literal_open(src, i, lang)
        if not quote:
            i += 1
            continue
        raw = (lang == "go" and quote == "`") or ("r" in prefix.lower())
        j = _scan_literal_end(src, qpos + len(quote), quote, lang, raw)
        lits.append(StringLiteral(qpos + len(quote), j, src[qpos + len(quote) : j], prefix, quote, open_pos))
        i = j + len(quote)
    return lits


def _py_interpolation_kind(lit: StringLiteral, after: str) -> str | None:
    if "f" in lit.prefix.lower() and re.search(r"(?<!\{)\{(?!\{)", lit.content):
        return "f-string"
    if re.match(r"\s*%\s*[\w(\[]", after):
        return "% formatting"
    if re.match(r"\s*\.format\s*\(", after):
        return ".format()"
    return None


def _lang_interpolation_kind(lit: StringLiteral, before: str, after: str, lang: str) -> tuple[bool, str | None]:
    content = lit.content
    if lang == "py":
        py_kind = _py_interpolation_kind(lit, after)
        return (py_kind is not None), py_kind
    if lang == "js" and lit.quote == "`" and "${" in content:
        tag = re.search(r"([A-Za-z_$][\w$.]*)\s*$", before)
        if tag and not before.rstrip().endswith(")") and not re.search(r"Unsafe$", tag.group(1)):
            return True, None  # tagged templates (sql`...`, Prisma.sql`...`, $queryRaw`...`) bind values
        return True, "template literal ${}"
    if lang == "kt" and re.search(r"\$\{|\$[A-Za-z_]", content):
        return True, "string template"
    if lang == "rb" and lit.quote == '"' and "#{" in content:
        return True, '"#{}" interpolation'
    if lang == "go" and re.search(r"Sprintf\s*\(\s*$", before) and re.search(r"%[svqd]", content):
        return True, "fmt.Sprintf"
    if lang in ("java", "kt") and re.search(r"String\.format\s*\(\s*$|\.formatted\s*\(", before + after):
        return True, "String.format"
    return False, None


def interpolation_kind(src: str, lit: StringLiteral, lang: str):
    after = src[lit.end + len(lit.quote) : lit.end + len(lit.quote) + 40]
    before = src[max(0, lit.open_pos - 40) : lit.open_pos]
    matched, kind = _lang_interpolation_kind(lit, before, after, lang)
    if matched:
        return kind
    m_after = re.match(r"\s*\+\s*(?![\"'`])([\w(][\w.]*)(\s*\()?", after)
    m_before = re.search(r"([\w.)\]]+)\s*\+\s*$", before)
    const = re.compile(
        r"^[A-Z][A-Z0-9_]*$"
    )  # do not treat concatenation of ALL-CAPS constants (e.g. SQL_BASE) as interpolation
    if m_after and not (const.match(m_after.group(1)) and not m_after.group(2)):
        return "+ concatenation"
    if m_before and not const.match(m_before.group(1)):
        return "+ concatenation"
    return None


def merge_adjacent_py(src: str, lits):
    """Merge implicitly concatenated adjacent Python string literals into one."""
    out = []
    for lit in lits:
        if (
            out
            and re.fullmatch(r"\s*", src[out[-1].end + len(out[-1].quote) : lit.open_pos])
            and "f" not in lit.prefix.lower()
            and "f" not in out[-1].prefix.lower()
        ):
            prev = out[-1]
            out[-1] = StringLiteral(
                prev.start,
                lit.end,
                prev.content + lit.content,
                prev.prefix,
                lit.quote,
                prev.open_pos,
            )
            continue
        out.append(lit)
    return out


def check_code(path: str, src: str, lang: str, dialect: str, emit):
    lits = scan_literals(src, lang)
    if lang == "py":
        lits = merge_adjacent_py(src, lits)
    for lit in lits:
        if not SQL_START.match(lit.content):
            continue
        if not re.search(r"\b(FROM|INTO|SET|VALUES|WHERE|AS)\b", lit.content, re.I):
            continue
        kind = interpolation_kind(src, lit, lang)
        if kind:
            emit("SQL016", lit.open_pos, None, extra=kind, anchor=lit.open_pos)
        structural = kind != "+ concatenation"

        def add_at(rule, off, severity=None, _lit=lit):
            emit(rule, _lit.start + off, severity, anchor=_lit.open_pos)

        check_sql_text(lit.content, add_at, dialect, structural)


# ---------------------------------------------------------------- Execution


def line_of(src: str, pos: int) -> int:
    return src.count("\n", 0, pos) + 1


def is_ignored(lines, lineno: int, rule: str) -> bool:
    for ln in (lineno, lineno - 1):
        if 1 <= ln <= len(lines):
            m = IGNORE_RE.search(lines[ln - 1])
            if m:
                ids = {x.strip().upper() for x in m.group(1).split(",")}
                if rule in ids or "ALL" in ids:
                    return True
    return False


def check_file(path: str, dialect: str):
    with open(path, encoding="utf-8", errors="replace") as f:
        src = f.read()
    lines = src.split("\n")
    findings = []
    seen = set()

    def emit(rule, pos, severity=None, extra=None, anchor=None):
        sev, item, msg = RULES[rule]
        sev = severity or sev
        ln = line_of(src, pos)
        key = (rule, ln)
        if key in seen or is_ignored(lines, ln, rule):
            return
        if anchor is not None:
            # For SQL inside code, also check comments on/before the line where the string starts and any line up to the finding
            aln = line_of(src, anchor)
            if is_ignored(lines, aln, rule) or any(is_ignored(lines, k, rule) for k in range(aln, ln + 1)):
                return
        seen.add(key)
        if extra:
            msg = f"{msg} ({extra})"
        snippet = lines[ln - 1].strip()[:160] if ln - 1 < len(lines) else ""
        findings.append(Finding(path, ln, rule, sev, item, msg, snippet))

    ext = os.path.splitext(path)[1].lower()
    if ext in SQL_EXT:
        check_sql_text(src, lambda r, p, severity=None: emit(r, p, severity), dialect)
    elif ext in CODE_EXT:
        check_code(path, src, CODE_EXT[ext], dialect, emit)
    return findings


def iter_files(paths):
    for p in paths:
        if os.path.isdir(p):
            base = Path(p).resolve()
            for root, dirs, files in os.walk(base):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(root) / d).is_symlink())
                for name in sorted(files):
                    ext = os.path.splitext(name)[1].lower()
                    if ext in SQL_EXT or ext in CODE_EXT:
                        cand = Path(root) / name
                        try:
                            resolved = cand.resolve()
                        except (OSError, RuntimeError) as exc:
                            print(f"warning: skipping unresolvable path {cand}: {exc}", file=sys.stderr)
                            continue
                        if not resolved.is_relative_to(base):
                            print(f"warning: skipping symlink outside root: {cand}", file=sys.stderr)
                            continue
                        yield str(resolved)
        else:
            yield p


def _collect_sql_files(paths: list[str]) -> list[str] | None:
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        for p in missing:
            print(f"error: not found: {p}", file=sys.stderr)
        return None
    files = list(iter_files(paths))
    unsupported = [f for f in files if os.path.splitext(f)[1].lower() not in SQL_EXT | set(CODE_EXT)]
    if unsupported:
        for f in unsupported:
            print(
                f"error: unsupported file extension: {f} (expected .sql or {', '.join(sorted(CODE_EXT))})",
                file=sys.stderr,
            )
        return None
    return files


def _render_sql_report(fmt: str, dialect: str, file_count: int, findings: list[Finding]) -> None:
    counts = {s: sum(1 for x in findings if x.severity == s) for s in reversed(SEVERITIES)}
    if fmt == "json":
        print(
            json.dumps(
                {
                    "dialect": dialect,
                    "files": file_count,
                    "summary": counts,
                    "findings": [asdict(x) for x in findings],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    for x in findings:
        print(f"{x.path}:{x.line}: [{x.severity}] {x.rule} (#{x.item}) {x.message}")
        if x.snippet:
            print(f"    {x.snippet}")
    summary = " ".join(f"{k}={v}" for k, v in counts.items())
    print(
        f"-- {file_count} files, {len(findings)} findings ({summary}). Lexical-level check—verify findings manually before adopting."
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="check_sql.py",
        description="Lightweight SQL checker for effective-sql. Scans .sql files and SQL strings in source code (lexical level; verify findings manually).",
        epilog="Exit codes: 0=no findings, 1=findings reported, 2=input error. Suppress with `check-sql: ignore=SQL006` on the flagged line or line above.",
    )
    ap.add_argument("paths", nargs="*", help="Files or directories to check")
    ap.add_argument("--dialect", default="postgres", choices=["postgres", "mysql", "sqlite", "sqlserver"])
    ap.add_argument("--format", default="text", choices=["text", "json"])
    ap.add_argument("--min-severity", default="info", choices=SEVERITIES)
    ap.add_argument("--list-rules", action="store_true", help="List all rules and exit")
    args = ap.parse_args(argv)

    if args.list_rules:
        for rid, (sev, item, msg) in RULES.items():
            print(f"{rid}  {sev:<8} #{item:<3} {msg}")
        return 0
    if not args.paths:
        print("error: specify at least one PATH (see --help)", file=sys.stderr)
        return 2

    files = _collect_sql_files(args.paths)
    if files is None:
        return 2

    floor = SEVERITIES.index(args.min_severity)
    findings = []
    for f in files:
        try:
            findings.extend(x for x in check_file(f, args.dialect) if SEVERITIES.index(x.severity) >= floor)
        except OSError as e:
            print(f"error: cannot read: {f}: {e}", file=sys.stderr)
            return 2

    findings.sort(key=lambda x: (x.path, x.line, -SEVERITIES.index(x.severity), x.rule))
    _render_sql_report(args.format, args.dialect, len(files), findings)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

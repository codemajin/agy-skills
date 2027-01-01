"""Unit and CLI tests for skills/effective-sql/scripts/check_sql.py."""

import json
from pathlib import Path
from typing import Any

import pytest
from _helpers import load_skill_module, run_skill_cli, write_files

mod: Any = load_skill_module("effective-sql", "check_sql.py")


def _check(tmp_path: Path, filename: str, content: str, dialect: str = "postgres") -> list[Any]:
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return mod.check_file(str(p), dialect)


def _rules(tmp_path: Path, filename: str, content: str, dialect: str = "postgres") -> set[str]:
    return {f.rule for f in _check(tmp_path, filename, content, dialect)}


class TestHelpers:
    def test_lex_sql_masks_strings_and_strips_comments(self) -> None:
        sql = "SELECT 'a;b' -- comment\n/* block */ FROM t WHERE body = $$x;y$$;"
        code, masked, regions = mod.lex_sql(sql)
        assert len(code) == len(sql)
        assert len(masked) == len(sql)
        assert "comment" not in code
        assert "'xxx'" in masked
        assert len(regions) == 1

    def test_split_ranges_skips_dollar_quoted_semicolons(self) -> None:
        sql = "CREATE FUNCTION f() RETURNS void AS $$ SELECT 1; SELECT 2; $$ LANGUAGE sql; SELECT 3;"
        _, masked, regions = mod.lex_sql(sql)
        ranges = mod.split_ranges(masked, 0, len(masked), regions)
        assert len(ranges) == 2


class TestCoreRules:
    def test_clean_sql_produces_no_findings(self, tmp_path: Path) -> None:
        sql = """
SELECT u.id, u.email
FROM users u
INNER JOIN orders o ON o.user_id = u.id
WHERE u.deleted_at IS NULL
  AND u.created_at >= '2026-01-01'
  AND u.created_at < '2026-02-01'
ORDER BY u.id
LIMIT 20;
"""
        assert _check(tmp_path, "clean.sql", sql) == []

    def test_sql_file_rules_sql001_through_sql019(self, tmp_path: Path) -> None:
        sql = """
SELECT * FROM users u, orders o WHERE u.id = NULL AND u.id NOT IN (SELECT user_id FROM bans)
  AND u.created_at BETWEEN '2026-01-01 00:00' AND '2026-01-02 00:00'
  AND LOWER(u.email) = 'a@b.com'
  AND u.name LIKE '%alice'
  LIMIT 10 OFFSET 2000;

SELECT u.id, COUNT(*)
FROM users u
LEFT JOIN orders o ON o.user_id = u.id
WHERE o.status = 'paid'
GROUP BY u.id
ORDER BY RANDOM();

UPDATE users SET active = false;
DELETE FROM sessions;
MERGE INTO items USING staging ON items.id = staging.id WHEN MATCHED THEN DO NOTHING;
SELECT id FROM accounts WITH (NOLOCK);

CREATE FUNCTION admin_fn() RETURNS void LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    EXECUTE 'DELETE FROM logs WHERE id = ' || '1';
END;
$$;
"""
        rules = _rules(tmp_path, "bad.sql", sql, dialect="postgres")
        expected = {
            "SQL001",
            "SQL002",
            "SQL003",
            "SQL004",
            "SQL005",
            "SQL006",
            "SQL007",
            "SQL008",
            "SQL009",
            "SQL010",
            "SQL011",
            "SQL012",
            "SQL013",
            "SQL014",
            "SQL015",
            "SQL017",
            "SQL018",
            "SQL019",
        }
        assert expected <= rules

    def test_embedded_sql_interpolation_in_python_and_js(self, tmp_path: Path) -> None:
        py_code = 'uid = 1\nq = f"SELECT id FROM users WHERE id = {uid}"\n'
        assert "SQL016" in _rules(tmp_path, "repo.py", py_code)

        # Safe parameterized Python query
        safe_py = 'q = "SELECT id FROM users WHERE id = %s"\n'
        assert "SQL016" not in _rules(tmp_path, "safe.py", safe_py)

        # JS untagged template literal triggers SQL016, tagged sql`` does not
        bad_js = "const q = `SELECT id FROM users WHERE id = ${uid}`;\n"
        assert "SQL016" in _rules(tmp_path, "bad.ts", bad_js)
        safe_js = "const q = sql`SELECT id FROM users WHERE id = ${uid}`;\n"
        assert "SQL016" not in _rules(tmp_path, "safe.ts", safe_js)

    def test_inline_ignore_comment_suppresses_finding(self, tmp_path: Path) -> None:
        sql = "-- check-sql: ignore=SQL006\nSELECT * FROM users;\n"
        assert "SQL006" not in _rules(tmp_path, "ignored.sql", sql)

    @pytest.mark.parametrize(
        ("sql", "expected_rules"),
        [
            ("SELECT id FROM users ORDER BY id LIMIT 10 OFFSET 999;\n", set()),
            ("SELECT id FROM users ORDER BY id LIMIT 10 OFFSET 1000;\n", {"SQL010"}),
            ("SELECT id FROM users ORDER BY id LIMIT 10 OFFSET $1;\n", {"SQL010"}),
        ],
    )
    def test_sql010_offset_boundaries(self, tmp_path: Path, sql: str, expected_rules: set[str]) -> None:
        assert _rules(tmp_path, "offset.sql", sql) == expected_rules

    def test_mysql_and_sqlserver_dialect_specific_sql013(self, tmp_path: Path) -> None:
        mysql_sql = "SET @q = CONCAT('SELECT id FROM users WHERE id = ', @uid);\nPREPARE stmt FROM @q;\n"
        assert "SQL013" in _rules(tmp_path, "dyn_mysql.sql", mysql_sql, dialect="mysql")
        assert "SQL013" not in _rules(tmp_path, "dyn_pg.sql", mysql_sql, dialect="postgres")

        tsql = "EXEC('SELECT id FROM users WHERE id = ' + @uid);\n"
        assert "SQL013" in _rules(tmp_path, "dyn_tsql.sql", tsql, dialect="sqlserver")

    def test_directory_traversal_scans_sql_and_code_files(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "queries/bad.sql": "DELETE FROM sessions;\n",
                "app/repo.py": 'q = f"SELECT id FROM users WHERE id = {uid}"\n',
                "node_modules/ignored.sql": "DELETE FROM ignored;\n",
            },
        )
        res = run_skill_cli("effective-sql", "check_sql.py", [str(tmp_path), "--format", "json"])
        assert res.returncode == 1
        data = json.loads(res.stdout)
        assert data["files"] == 2
        assert {"SQL012", "SQL016"} <= {f["rule"] for f in data["findings"]}


class TestCLI:
    def test_list_rules_and_json_with_min_severity(self, tmp_path: Path) -> None:
        res_rules = run_skill_cli("effective-sql", "check_sql.py", ["--list-rules"])
        assert res_rules.returncode == 0
        assert "SQL001" in res_rules.stdout
        assert "SQL019" in res_rules.stdout

        q = tmp_path / "q.sql"
        q.write_text("SELECT * FROM users;\nDELETE FROM users;\n", encoding="utf-8")

        res = run_skill_cli(
            "effective-sql",
            "check_sql.py",
            ["--format", "json", "--min-severity", "high", str(q)],
        )
        assert res.returncode == 1
        data = json.loads(res.stdout)
        assert data["dialect"] == "postgres"
        assert {f["rule"] for f in data["findings"]} == {"SQL012"}

    def test_error_exit_codes(self, tmp_path: Path) -> None:
        assert run_skill_cli("effective-sql", "check_sql.py", []).returncode == 2
        assert run_skill_cli("effective-sql", "check_sql.py", [str(tmp_path / "nope.sql")]).returncode == 2
        txt = tmp_path / "notes.txt"
        txt.write_text("hello\n", encoding="utf-8")
        res_ext = run_skill_cli("effective-sql", "check_sql.py", [str(txt)])
        assert res_ext.returncode == 2
        assert "unsupported file extension" in res_ext.stderr

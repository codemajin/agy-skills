"""Unit and CLI tests for skills/effective-rdb/scripts/check_ddl.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from conftest import load_skill_module, run_skill_cli

mod: Any = load_skill_module("effective-rdb", "check_ddl.py")


def _run_sql(tmp_path: Path, sql: str, dialect: str = "postgres") -> list[Any]:
    p = tmp_path / "schema.sql"
    p.write_text(sql, encoding="utf-8")
    res = mod.run([str(p)], dialect)
    assert res is not None
    return res


def _rules(tmp_path: Path, sql: str, dialect: str = "postgres") -> set[str]:
    return {f.rule for f in _run_sql(tmp_path, sql, dialect)}


class TestHelpers:
    def test_strip_comments_preserves_lines_and_string_literals(self) -> None:
        sql = "SELECT '--not-a-comment'; -- line comment\n/* block\ncomment */\nSELECT $$body$$;"
        cleaned = mod.strip_comments(sql)
        assert cleaned.count("\n") == sql.count("\n")
        assert "'--not-a-comment'" in cleaned
        assert "line comment" not in cleaned
        assert "block" not in cleaned
        assert "body" not in cleaned

    def test_split_statements_ignores_semicolons_in_strings(self) -> None:
        sql = "INSERT INTO t VALUES ('a;b');\nCREATE TABLE x (id bigint PRIMARY KEY);"
        stmts = mod.split_statements(sql)
        assert len(stmts) == 2
        assert "'a;b'" in stmts[0][1]
        assert stmts[1][1].startswith("CREATE TABLE x")


class TestCoreRules:
    def test_clean_postgres_schema_has_no_findings(self, tmp_path: Path) -> None:
        sql = """
CREATE TABLE users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE orders (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    amount numeric(12, 2) NOT NULL
);

CREATE INDEX idx_orders_user_id ON orders (user_id);
"""
        assert _run_sql(tmp_path, sql, dialect="postgres") == []

    def test_postgres_type_key_fk_and_antipattern_rules(self, tmp_path: Path) -> None:
        sql = """
CREATE TABLE bad_items (
    id serial PRIMARY KEY,
    ts timestamp,
    ts_short timestamptz(0),
    price float8,
    budget money,
    code char(5),
    title varchar(255),
    payload json,
    password text,
    customer_id bigint,
    commentable_type text,
    commentable_id bigint,
    tag1 text,
    tag2 text,
    tags text,
    attribute text,
    value text
);

CREATE TABLE no_pk (
    user_id bigint REFERENCES bad_items(id)
);
"""
        rules = _rules(tmp_path, sql, dialect="postgres")
        expected = {
            "TYPE001",
            "TYPE003",
            "TYPE004",
            "TYPE005",
            "TYPE006",
            "TYPE007",
            "TYPE009",
            "TYPE010",
            "TYPE011",
            "KEY001",
            "FK001",
            "FK002",
            "FK003",
            "ANTI001",
            "ANTI002",
            "ANTI003",
            "ANTI004",
            "SEC002",
        }
        assert expected <= rules

    def test_mysql_dialect_specific_rules(self, tmp_path: Path) -> None:
        sql = """
CREATE TABLE events (
    id int PRIMARY KEY,
    happened_at timestamp,
    status ENUM('open', 'closed')
) CHARACTER SET utf8mb3;

GRANT ALL PRIVILEGES ON app.* TO 'root'@'%';
"""
        rules = _rules(tmp_path, sql, dialect="mysql")
        assert {"TYPE002", "TYPE008", "TYPE010", "TYPE012", "SEC001", "SEC005"} <= rules
        # Postgres-only rules should not fire in MySQL mode
        assert "TYPE001" not in rules

    def test_postgres_migration_and_rls_rules(self, tmp_path: Path) -> None:
        sql = """
CREATE INDEX idx_orders_status ON orders (status);
ALTER TABLE orders ADD COLUMN note text NOT NULL;
ALTER TABLE orders ADD COLUMN token text DEFAULT gen_random_uuid();
ALTER TABLE orders ADD CONSTRAINT uq_code UNIQUE (code);
ALTER TABLE orders ADD CONSTRAINT fk_acc FOREIGN KEY (acc_id) REFERENCES accounts(id);
ALTER TABLE orders ALTER COLUMN amount SET NOT NULL;
ALTER TABLE orders ALTER COLUMN status TYPE int;
ALTER TABLE orders RENAME COLUMN old_col TO new_col;
ALTER TABLE orders DROP COLUMN legacy;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_orders ON orders USING (true);
"""
        rules = _rules(tmp_path, sql, dialect="postgres")
        expected = {
            "MIG001",
            "MIG002",
            "MIG003",
            "MIG004",
            "MIG005",
            "MIG006",
            "MIG007",
            "MIG008",
            "MIG009",
            "MIG010",
            "SEC003",
            "SEC004",
        }
        assert expected <= rules

    def test_phased_not_null_check_and_lock_timeout_suppress_mig006_and_mig008(self, tmp_path: Path) -> None:
        sql = """
SET lock_timeout = '3s';
ALTER TABLE orders ADD CONSTRAINT chk_nn CHECK (amount IS NOT NULL) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT chk_nn;
ALTER TABLE orders ALTER COLUMN amount SET NOT NULL;
"""
        rules = _rules(tmp_path, sql, dialect="postgres")
        assert "MIG006" not in rules
        assert "MIG008" not in rules


class TestCLI:
    def test_list_rules_and_json_with_min_severity(self, tmp_path: Path) -> None:
        res_list = run_skill_cli("effective-rdb", "check_ddl.py", ["--list-rules"])
        assert res_list.returncode == 0
        assert "TYPE001" in res_list.stdout
        assert "MIG010" in res_list.stdout

        ddl = tmp_path / "m.sql"
        ddl.write_text("DROP TABLE legacy;\nCREATE TABLE t (id bigint PRIMARY KEY, name varchar(255));\n", encoding="utf-8")

        res_all = run_skill_cli("effective-rdb", "check_ddl.py", ["--format", "json", str(ddl)])
        assert res_all.returncode == 1
        data = json.loads(res_all.stdout)
        assert data["dialect"] == "postgres"
        assert {"MIG004", "TYPE007"} <= {f["rule"] for f in data["findings"]}

        res_crit = run_skill_cli(
            "effective-rdb",
            "check_ddl.py",
            ["--min-severity", "critical", "--format", "json", str(ddl)],
        )
        assert res_crit.returncode == 1
        assert {f["rule"] for f in json.loads(res_crit.stdout)["findings"]} == {"MIG004"}

    def test_error_exit_codes(self, tmp_path: Path) -> None:
        assert run_skill_cli("effective-rdb", "check_ddl.py", []).returncode == 2
        assert run_skill_cli("effective-rdb", "check_ddl.py", [str(tmp_path / "missing.sql")]).returncode == 2

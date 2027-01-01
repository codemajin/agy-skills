"""Unit and CLI tests for skills/effective-fastapi/scripts/check_fastapi.py."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

from conftest import load_skill_module, run_skill_cli

mod: Any = load_skill_module("effective-fastapi", "check_fastapi.py")


def _check_src(source: str, path: str = "app/main.py") -> list[Any]:
    tree = ast.parse(source, filename=path)
    return mod.Checker(path, source).run(tree)


def _rule_ids(source: str, path: str = "app/main.py") -> set[str]:
    return {f.rule for f in _check_src(source, path)}


class TestCoreRules:
    def test_blocking_calls_in_async_def_trigger_fa001_and_sync_def_does_not(self) -> None:
        bad = """
import time
import requests

async def endpoint():
    time.sleep(1)
    return requests.get("https://example.com")
"""
        good = """
import time

def sync_endpoint():
    time.sleep(1)
    return {"ok": True}
"""
        assert "FA001" in _rule_ids(bad)
        assert "FA001" not in _rule_ids(good)

    def test_unawaited_db_call_in_async_def_triggers_fa002_and_awaited_is_clean(self) -> None:
        bad = """
async def get_items(session):
    return session.execute("SELECT 1")
"""
        good = """
async def get_items(session):
    return await session.execute("SELECT 1")
"""
        assert "FA002" in _rule_ids(bad)
        assert "FA002" not in _rule_ids(good)

    def test_deprecated_imports_and_apis_trigger_expected_rules(self) -> None:
        src = """
from fastapi import FastAPI, Depends, Query, HTTPException
from fastapi.responses import ORJSONResponse
from pydantic import v1, RootModel
import jose
from passlib.context import CryptContext

app = FastAPI(root_path="/api", strict_content_type=False)

@app.on_event("startup")
def on_start():
    Base.metadata.create_all(engine)

@app.exception_handler(HTTPException)
def handle_http(req, exc):
    return ORJSONResponse({"detail": str(exc)})

@app.api_route("/items", methods=["GET", "POST"])
def items(q: str = Query(..., regex="^a", unknown_extra=True), dep=Depends(get_dep)):
    return q

class Items(RootModel[list[str]]):
    pass
"""
        rules = _rule_ids(src)
        expected = {
            "FA003",
            "FA004",
            "FA005",
            "FA006",
            "FA007",
            "FA008",
            "FA009",
            "FA010",
            "FA011",
            "FA014",
            "FA015",
            "FA016",
            "FA018",
            "FA022",
            "FA023",
        }
        assert expected <= rules

    def test_security_rules_cors_jwt_secret_and_test_path_exemption(self) -> None:
        src = """
import jwt
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

SECRET_KEY = "supersecretvalue123"
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)

def verify(token: str):
    return jwt.decode(token, SECRET_KEY)
"""
        rules = _rule_ids(src, path="app/security.py")
        assert {"FA012", "FA019", "FA020"} <= rules

        # Test files are exempt from FA019 hardcoded secret checks
        test_rules = _rule_ids('SECRET_KEY = "supersecretvalue123"\n', path="tests/test_auth.py")
        assert "FA019" not in test_rules

        # Safe jwt.decode with explicit algorithms
        safe_jwt = 'import jwt\njwt.decode(tok, key, algorithms=["HS256"])\n'
        assert "FA020" not in _rule_ids(safe_jwt)

    def test_yield_dependency_swallowing_exception_triggers_fa013(self) -> None:
        bad = """
def get_db():
    try:
        yield "db"
    except Exception:
        print("swallowed")
"""
        good = """
def get_db():
    try:
        yield "db"
    except Exception:
        raise
"""
        assert "FA013" in _rule_ids(bad)
        assert "FA013" not in _rule_ids(good)

    def test_depends_class_fa017_and_response_model_include_fa021(self) -> None:
        src = """
from typing import Annotated
from fastapi import Depends, FastAPI
from fastapi.security import OAuth2PasswordRequestForm

app = FastAPI()

class MyService:
    pass

@app.get("/a", response_model_exclude={"secret"})
def route(svc: Annotated[MyService, Depends()], form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    return svc
"""
        rules = _rule_ids(src)
        assert "FA017" in rules
        assert "FA021" in rules
        # OAuth2PasswordRequestForm is an official FastAPI dependency class so only MyService triggers FA017
        fa017 = [f for f in _check_src(src) if f.rule == "FA017"]
        assert len(fa017) == 1
        assert "MyService" in fa017[0].message

    def test_inline_ignore_comment_suppresses_rule(self) -> None:
        src = """
import time

async def endpoint():
    time.sleep(1)  # fastapi-check: ignore[FA001] intentional test
"""
        assert "FA001" not in _rule_ids(src)


class TestCLI:
    def test_list_rules_exits_zero(self) -> None:
        res = run_skill_cli("effective-fastapi", "check_fastapi.py", ["--list-rules"])
        assert res.returncode == 0
        assert "FA001" in res.stdout
        assert "FA023" in res.stdout

    def test_clean_file_exits_zero_and_json_output(self, tmp_path: Path) -> None:
        clean = tmp_path / "clean.py"
        clean.write_text("async def health() -> dict[str, bool]:\n    return {'ok': True}\n", encoding="utf-8")

        res = run_skill_cli("effective-fastapi", "check_fastapi.py", [str(clean), "--format", "json"])
        assert res.returncode == 0
        data = json.loads(res.stdout)
        assert data["files"] == 1
        assert data["findings"] == []
        assert data["errors"] == []

    def test_findings_filtering_ignore_and_min_severity(self, tmp_path: Path) -> None:
        app_file = tmp_path / "app.py"
        app_file.write_text(
            "import time\nfrom fastapi import FastAPI\n"
            "app = FastAPI(root_path='/api')\n"
            "async def f():\n    time.sleep(1)\n",
            encoding="utf-8",
        )

        # Default reports both FA001 (high) and FA005 (low)
        res_all = run_skill_cli("effective-fastapi", "check_fastapi.py", [str(app_file), "--format", "json"])
        assert res_all.returncode == 1
        rules_all = {f["rule"] for f in json.loads(res_all.stdout)["findings"]}
        assert rules_all == {"FA001", "FA005"}

        # --min-severity high filters out FA005
        res_high = run_skill_cli(
            "effective-fastapi",
            "check_fastapi.py",
            [str(app_file), "--min-severity", "high", "--format", "json"],
        )
        assert res_high.returncode == 1
        assert {f["rule"] for f in json.loads(res_high.stdout)["findings"]} == {"FA001"}

        # --ignore FA001,FA005 results in clean exit 0
        res_ignored = run_skill_cli(
            "effective-fastapi",
            "check_fastapi.py",
            [str(app_file), "--ignore", "FA001,FA005"],
        )
        assert res_ignored.returncode == 0
        assert "high=0 medium=0 low=0" in res_ignored.stdout

    def test_error_exit_codes_for_missing_path_unknown_ignore_and_syntax_error(self, tmp_path: Path) -> None:
        # No paths
        assert run_skill_cli("effective-fastapi", "check_fastapi.py", []).returncode == 2
        # Unknown rule in --ignore
        res_unk = run_skill_cli("effective-fastapi", "check_fastapi.py", [str(tmp_path), "--ignore", "FA999"])
        assert res_unk.returncode == 2
        assert "unknown rule ID" in res_unk.stderr
        # Missing path
        res_missing = run_skill_cli("effective-fastapi", "check_fastapi.py", [str(tmp_path / "nope.py")])
        assert res_missing.returncode == 2
        # Syntax error
        broken = tmp_path / "broken.py"
        broken.write_text("def broken(:\n", encoding="utf-8")
        res_syn = run_skill_cli("effective-fastapi", "check_fastapi.py", [str(broken)])
        assert res_syn.returncode == 2
        assert "SyntaxError" in res_syn.stderr

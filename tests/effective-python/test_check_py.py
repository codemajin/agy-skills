"""Unit and CLI tests for skills/effective-python/scripts/check_py.py."""

import argparse
import ast
import json
from pathlib import Path
from typing import Any

import pytest
from _helpers import load_skill_module, run_skill_cli, write_files

mod: Any = load_skill_module("effective-python", "check_py.py")


def _check_src(source: str, *, target: tuple[int, int] = (3, 14), is_test: bool = False) -> list[Any]:
    tree = ast.parse(source, filename="sample.py")
    mod.AssignTagger().visit(tree)
    checker = mod.Checker("sample.py", target, is_test)
    checker.visit(tree)
    return checker.findings


def _ids(source: str, *, target: tuple[int, int] = (3, 14)) -> set[str]:
    return {f.id for f in _check_src(source, target=target)}


class TestHelpers:
    def test_parse_lower_bound_and_parse_version(self) -> None:
        assert mod.parse_lower_bound(">=3.12") == (3, 12)
        assert mod.parse_lower_bound("~=3.11.0") == (3, 11)
        assert mod.parse_lower_bound("==3.13.*") == (3, 13)
        assert mod.parse_lower_bound("invalid") is None

        assert mod.parse_version("3.12") == (3, 12)
        with pytest.raises(argparse.ArgumentTypeError, match=r"X\.Y format"):
            mod.parse_version("3.12.1")


class TestCoreRules:
    def test_correctness_rules_py001_through_py009(self) -> None:
        src = """
from datetime import datetime

def bad(items=[], ts=datetime.now()):
    f = open("data.txt")
    if items == None:
        pass
    try:
        x = datetime.utcnow()
    except:
        pass
    try:
        y = 1
    except BaseException:
        print(y)
    try:
        z = 1
    except ValueError as err:
        raise RuntimeError("boom")
    finally:
        return x
"""
        ids = _ids(src, target=(3, 13))
        assert {"PY001", "PY002", "PY003", "PY004", "PY005", "PY006", "PY007", "PY008", "PY009"} <= ids

        clean = """
from datetime import UTC, datetime

def good(items: list[str] | None = None) -> datetime:
    if items is None:
        items = []
    with open("data.txt", encoding="utf-8") as fh:
        _ = fh.read()
    return datetime.now(UTC)
"""
        assert _check_src(clean, target=(3, 13)) == []

    def test_security_rules_py020_through_py031(self) -> None:
        src = """
import hashlib
import os
import pickle
import random
import requests
import subprocess
import tarfile
import tempfile
import yaml

def generate_token(user_expr, cmd, uid, cur):
    token = random.randint(1, 100)
    pickle.loads(b"data")
    yaml.load("a: 1", Loader=yaml.Loader)
    eval(user_expr)
    subprocess.run(f"echo {cmd}", shell=True)
    os.system(cmd)
    requests.get("https://example.com", verify=False)
    with tarfile.open("a.tar") as tf:
        tf.extractall("/tmp")
    hashlib.md5(b"abc")
    tempfile.mktemp()
    cur.execute(f"SELECT * FROM users WHERE id = {uid}")
    return token
"""
        ids = _ids(src, target=(3, 13))
        expected = {
            "PY020",
            "PY021",
            "PY022",
            "PY023",
            "PY024",
            "PY025",
            "PY026",
            "PY027",
            "PY028",
            "PY029",
            "PY030",
            "PY031",
        }
        assert expected <= ids

        # Safe equivalents should not trigger
        safe = """
import hashlib
import requests
import tarfile
import yaml

def safe_fn(cur, uid):
    yaml.safe_load("a: 1")
    requests.get("https://example.com", timeout=5)
    with tarfile.open("a.tar") as tf:
        tf.extractall("/tmp", filter="data")
    hashlib.md5(b"abc", usedforsecurity=False)
    cur.execute("SELECT * FROM users WHERE id = ?", (uid,))
"""
        assert _check_src(safe, target=(3, 13)) == []

    def test_concurrency_performance_and_style_rules(self) -> None:
        src = """
from __future__ import annotations
import asyncio
import logging
import requests
import time
from typing import List, Optional

logger = logging.getLogger(__name__)

async def worker(items: List[str], name: Optional[str]):
    time.sleep(1)
    requests.get("https://example.com", timeout=3)
    asyncio.create_task(asyncio.sleep(0))
    out = ""
    seen = []
    for item in items:
        out += item
        if item in seen:
            logger.info(f"dup {name}")
"""
        ids = _ids(src, target=(3, 14))
        assert {"PY040", "PY041", "PY042", "PY050", "PY051", "PY060", "PY061", "PY062"} <= ids

        # Target 3.13 should not flag PY062 (future annotations)
        assert "PY062" not in _ids("from __future__ import annotations\n", target=(3, 13))

        # logger.log(level, f"...") should also trigger PY061
        log_src = 'import logging\nlogger = logging.getLogger(__name__)\nlogger.log(logging.INFO, f"val={1}")\n'
        assert "PY061" in _ids(log_src)


class TestPyprojectAudit:
    def test_pyproject_rules_py070_through_py074(self, tmp_path: Path) -> None:
        bad_toml = tmp_path / "pyproject.toml"
        bad_toml.write_text(
            '[project]\nname = "demo"\nrequires-python = ">=3.9,<4"\nlicense = {text = "MIT"}\n',
            encoding="utf-8",
        )
        findings, lower = mod.check_pyproject(bad_toml)
        assert lower == (3, 9)
        assert {"PY070", "PY072", "PY073", "PY074"} <= {f.id for f in findings}

        missing_rp = tmp_path / "missing_rp.toml"
        missing_rp.write_text('[project]\nname = "demo"\n[tool.uv]\npackage = false\n', encoding="utf-8")
        findings2, lower2 = mod.check_pyproject(missing_rp)
        assert lower2 is None
        assert {f.id for f in findings2} == {"PY071"}


class TestCLI:
    def test_json_output_min_severity_exclude_and_no_pyproject(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "pyproject.toml": '[project]\nname = "demo"\nrequires-python = ">=3.14"\n[tool.uv]\npackage = false\n',
                "app.py": "def f(x=[]):\n    if x == None:\n        pass\n",
                "ignored_mod.py": "eval(user_input)\n",
            },
        )

        res = run_skill_cli(
            "effective-python",
            "check_py.py",
            [
                str(tmp_path),
                "--format",
                "json",
                "--exclude",
                "ignored_mod.py",
                "--min-severity",
                "medium",
            ],
        )
        assert res.returncode == 1
        data = json.loads(res.stdout)
        assert data["target_version"] == "3.14"
        assert {f["id"] for f in data["findings"]} == {"PY001"}

        # --no-pyproject with clean file exits 0
        clean = tmp_path / "clean.py"
        clean.write_text("x: int = 1\n", encoding="utf-8")
        res_clean = run_skill_cli("effective-python", "check_py.py", [str(clean), "--no-pyproject"])
        assert res_clean.returncode == 0
        assert "# Total 0:" in res_clean.stdout

    def test_error_exit_codes_missing_path_and_syntax_error(self, tmp_path: Path) -> None:
        assert run_skill_cli("effective-python", "check_py.py", [str(tmp_path / "missing.py")]).returncode == 2

        broken = tmp_path / "broken.py"
        broken.write_text("def broken(:\n", encoding="utf-8")
        res = run_skill_cli("effective-python", "check_py.py", [str(broken), "--no-pyproject", "--format", "json"])
        assert res.returncode == 2
        assert {f["id"] for f in json.loads(res.stdout)["findings"]} == {"PY000"}

    def test_invalid_pyproject_toml_exits_two(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "pyproject.toml": "[project\nbroken = true\n",
                "app.py": "x = 1\n",
            },
        )
        res = run_skill_cli("effective-python", "check_py.py", [str(tmp_path)])
        assert res.returncode == 2
        assert "cannot read pyproject.toml" in res.stderr

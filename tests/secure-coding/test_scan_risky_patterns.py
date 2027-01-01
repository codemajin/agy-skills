"""Unit and CLI tests for skills/secure-coding/scripts/scan_risky_patterns.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from conftest import load_skill_module, run_skill_cli, write_files

mod: Any = load_skill_module("secure-coding", "scan_risky_patterns.py")


def _scan(tmp_path: Path, filename: str, content: str, *, min_sev: str = "low") -> list[Any]:
    p = tmp_path / filename
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return mod.scan_file(str(p), mod.SEVERITY_ORDER[min_sev])


def _rules(tmp_path: Path, filename: str, content: str, *, min_sev: str = "low") -> set[str]:
    return {f.rule for f in _scan(tmp_path, filename, content, min_sev=min_sev)}


class TestHelpers:
    def test_detect_lang_maps_extensions_and_special_files(self) -> None:
        assert mod.detect_lang("app.py") == "python"
        assert mod.detect_lang("index.tsx") == "js"
        assert mod.detect_lang("Dockerfile") == "docker"
        assert mod.detect_lang("prod.dockerfile") == "docker"
        assert mod.detect_lang(".env.production") == "config"
        assert mod.detect_lang("workflow.yml") == "yaml"
        assert mod.detect_lang("README.md") is None


class TestCoreRules:
    def test_clean_python_file_has_no_findings(self, tmp_path: Path) -> None:
        clean = "import os\n\ndef greet(name: str) -> str:\n    return f'Hello, {name}'\n"
        assert _scan(tmp_path, "clean.py", clean) == []

    def test_secret_and_python_rules(self, tmp_path: Path) -> None:
        py = (
            'import os\n'
            'SECRET_KEY = "supersecret123"\n'
            'key = os.getenv("API_SECRET", "fallback-secret")\n'
            'os.chmod("/tmp/x", 0o777)\n'
        )
        rules = _rules(tmp_path, "app.py", py)
        assert {"secret.hardcoded-assignment", "secret.default-fallback", "perm.chmod-777"} <= rules

    def test_js_docker_and_ci_yaml_rules(self, tmp_path: Path) -> None:
        js = (
            "obj['__proto__'] = 1;\n"
            "window.addEventListener('message', (e) => console.log(e.data));\n"
            "db.users.find({ $where: 'this.a == 1' });\n"
        )
        assert {"js.proto-pollution", "js.postmessage", "js.nosql-where"} <= _rules(tmp_path, "app.js", js)

        dockerfile = (
            "FROM python:latest\n"
            "ENV API_SECRET=123456\n"
            "RUN curl -sSL https://example.com/install.sh | bash\n"
        )
        assert {"docker.latest", "docker.secret-env", "docker.curl-pipe-sh"} <= _rules(
            tmp_path, "Dockerfile", dockerfile
        )

        workflow = (
            "on:\n"
            "  pull_request_target:\n"
            "permissions: write-all\n"
            "jobs:\n"
            "  test:\n"
            "    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - run: echo ${{ github.event.issue.title }}\n"
        )
        assert {"ci.pr-target", "ci.write-all", "ci.unpinned-action", "ci.script-injection"} <= _rules(
            tmp_path, "ci.yml", workflow
        )

    def test_binary_file_and_skipped_dirs_are_ignored(self, tmp_path: Path) -> None:
        binary = tmp_path / "bin.py"
        binary.write_bytes(b"\x00\x01\x02SECRET_KEY = 'abcdef123456'\n")
        assert mod.scan_file(str(binary), 0) == []

        write_files(
            tmp_path,
            {
                "node_modules/pkg/index.js": "db.x.find({ $where: '1' });\n",
                "src/ok.py": "x = 1\n",
            },
        )
        found_files = [Path(p).name for p in mod.iter_files([str(tmp_path)])]
        assert "ok.py" in found_files
        assert "index.js" not in found_files


class TestCLI:
    def test_json_output_min_severity_and_always_exits_zero(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "app.js": (
                    "window.addEventListener('message', fn);\n"
                    "db.users.find({ $where: 'this.a == 1' });\n"
                ),
            },
        )

        # Tool intentionally exits 0 even when hotspots are found
        res_all = run_skill_cli("secure-coding", "scan_risky_patterns.py", [str(tmp_path), "--format", "json"])
        assert res_all.returncode == 0
        data_all = json.loads(res_all.stdout)
        assert data_all["scanned_files"] == 1
        assert {"js.postmessage", "js.nosql-where"} <= {f["rule"] for f in data_all["findings"]}

        # --min-severity high filters out low-severity js.postmessage
        res_high = run_skill_cli(
            "secure-coding",
            "scan_risky_patterns.py",
            [str(tmp_path), "--format", "json", "--min-severity", "high"],
        )
        assert res_high.returncode == 0
        assert {f["rule"] for f in json.loads(res_high.stdout)["findings"]} == {"js.nosql-where"}

    def test_text_output_and_missing_args_exit_two(self, tmp_path: Path) -> None:
        f = tmp_path / "ok.py"
        f.write_text("x = 1\n", encoding="utf-8")
        res = run_skill_cli("secure-coding", "scan_risky_patterns.py", [str(f)])
        assert res.returncode == 0
        assert "scanned 1 files: 0 hotspots" in res.stdout

        assert run_skill_cli("secure-coding", "scan_risky_patterns.py", []).returncode == 2

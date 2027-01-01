"""Unit and CLI tests for skills/secure-coding/scripts/scan_risky_patterns.py."""

import json
from pathlib import Path
from typing import Any

import pytest
from _helpers import load_skill_module, run_skill_cli, write_files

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
        assert mod.detect_lang("main.go") == "go"
        assert mod.detect_lang("App.java") == "java"
        assert mod.detect_lang("lib.rs") == "rust"
        assert mod.detect_lang("index.php") == "php"
        assert mod.detect_lang("util.c") == "c"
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
            "import os\n"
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

        dockerfile = "FROM python:latest\nENV API_SECRET=123456\nRUN curl -sSL https://example.com/install.sh | bash\n"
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

    @pytest.mark.parametrize(
        ("filename", "snippet", "expected_rule"),
        [
            ("q.py", 'cur.execute(f"SELECT * FROM users WHERE id = {uid}")\n', "sql.fstring"),
            ("cmd.py", "subprocess.run(cmd, shell=True)\n", "cmd.python-shell"),
            ("deser.py", "pickle.loads(data)\n", "deser.python-pickle"),
            ("tls.py", 'requests.get("https://example.com", verify=False)\n', "tls.verify-disabled"),
            ("jwt_bad.py", "jwt.decode(tok, key, verify=False)\n", "jwt.no-verify-python"),
            ("crypto.py", "hashlib.md5(b'abc')\n", "crypto.weak-hash"),
            ("tar.py", "tf.extractall('/tmp/out')\n", "path.archive-extract"),
            ("xml_bad.py", "import xml.etree.ElementTree as ET\n", "xxe.python"),
            ("view.tsx", "const el = <div dangerouslySetInnerHTML={{ __html: html }} />;\n", "xss.react"),
        ],
    )
    def test_major_vulnerability_categories_positive(
        self,
        tmp_path: Path,
        filename: str,
        snippet: str,
        expected_rule: str,
    ) -> None:
        assert expected_rule in _rules(tmp_path, filename, snippet)

    def test_safe_archive_extract_and_max_file_bytes_boundary(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # filter="data" suppresses path.archive-extract
        assert "path.archive-extract" not in _rules(tmp_path, "safe_tar.py", "tf.extractall('/tmp', filter='data')\n")

        # MAX_FILE_BYTES boundary: exact limit is scanned, limit + 1 is skipped
        monkeypatch.setattr(mod, "MAX_FILE_BYTES", 32)
        payload = "pickle.loads(x)\n"  # 16 bytes <= 32
        assert "deser.python-pickle" in _rules(tmp_path, "small.py", payload)
        oversized = ("# " + "a" * 30 + "\n") + payload  # > 32 bytes
        assert _scan(tmp_path, "large.py", oversized) == []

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

    def test_secret_findings_redact_code_and_skip_outside_symlinks(self, tmp_path: Path) -> None:
        secret_findings = _scan(tmp_path, "secrets.py", 'SECRET_KEY = "supersecret123"\n')
        assert any(f.rule == "secret.hardcoded-assignment" and f.code == "<redacted>" for f in secret_findings)

        outside = tmp_path / "outside.py"
        outside.write_text('SECRET_KEY = "leaked_secret_value"\n', encoding="utf-8")
        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "safe.py").write_text("x = 1\n", encoding="utf-8")
        (repo / "escape.py").symlink_to(outside)

        found_names = [Path(p).name for p in mod.iter_files([str(repo)])]
        assert "safe.py" in found_names
        assert "escape.py" not in found_names
        assert "outside.py" not in found_names


class TestCLI:
    def test_json_output_min_severity_and_always_exits_zero(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "app.js": ("window.addEventListener('message', fn);\ndb.users.find({ $where: 'this.a == 1' });\n"),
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

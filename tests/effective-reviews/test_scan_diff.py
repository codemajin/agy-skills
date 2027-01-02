"""Unit and CLI tests for skills/effective-reviews/scripts/scan_diff.py."""

import json
from pathlib import Path
from typing import Any

import pytest
from _helpers import load_skill_module, run_skill_cli

mod: Any = load_skill_module("effective-reviews", "scan_diff.py")


def _make_git_diff(
    path: str,
    *,
    added: list[str] | None = None,
    removed: list[str] | None = None,
    status: str = "modified",
    mode: str | None = None,
    old_path: str | None = None,
    binary: bool = False,
) -> str:
    """Build a minimal valid unified git diff for a single file."""
    old_p = old_path or path
    lines = [f"diff --git a/{old_p} b/{path}"]
    if status == "added":
        lines.append(f"new file mode {mode or '100644'}")
    elif status == "deleted":
        lines.append(f"deleted file mode {mode or '100644'}")
    elif mode:
        lines.append(f"new mode {mode}")
    if old_path:
        lines.append(f"rename from {old_path}")
        lines.append(f"rename to {path}")
    if binary:
        lines.append(f"Binary files a/{old_p} and b/{path} differ")
        return "\n".join(lines) + "\n"

    rem = removed or []
    add = added or []
    lines.append("--- /dev/null" if status == "added" else f"--- a/{old_p}")
    lines.append("+++ /dev/null" if status == "deleted" else f"+++ b/{path}")
    if rem or add:
        old_start = 0 if not rem and status == "added" else 1
        new_start = 0 if not add and status == "deleted" else 1
        lines.append(f"@@ -{old_start},{len(rem)} +{new_start},{len(add)} @@")
        lines.extend(f"-{line}" for line in rem)
        lines.extend(f"+{line}" for line in add)
    return "\n".join(lines) + "\n"


def _signals_for(diff_text: str) -> list[dict[str, Any]]:
    return mod.scan(mod.parse(diff_text.removesuffix("\n")))


def _signal_ids(diff_text: str) -> set[str]:
    return {s["id"] for s in _signals_for(diff_text)}


class TestHelpers:
    def test_unquote_decodes_octal_utf8_and_escapes(self) -> None:
        # "日本語.txt" in git octal quoting
        quoted = r'"\346\227\245\346\234\254\350\252\236.txt"'
        assert mod.unquote(quoted) == "日本語.txt"
        assert mod.unquote(r'"a\tb\"c\\d.py"') == 'a\tb"c\\d.py'
        assert mod.unquote("plain/path.py\t") == "plain/path.py"

    def test_strip_prefix(self) -> None:
        assert mod.strip_prefix("a/src/app.py") == "src/app.py"
        assert mod.strip_prefix("b/src/app.py") == "src/app.py"
        assert mod.strip_prefix("i/src/app.py") == "src/app.py"
        assert mod.strip_prefix("src/app.py") == "src/app.py"

    def test_show_sanitizes_control_and_hidden_chars_and_truncates(self) -> None:
        raw = "  hello\u202eworld\x1b[31mred  "
        rendered = mod.show(raw)
        assert "<U+202E>" in rendered
        assert "<U+001B>" in rendered
        assert "\x1b" not in rendered
        assert mod.show("a" * 20, limit=10) == "a" * 10 + "…"

    def test_mixed_script_detects_homoglyphs_and_ignores_clean_text(self) -> None:
        # Latin + Cyrillic small letter a (U+0430)
        assert mod.mixed_script("p\u0430ypal") == "p\u0430ypal"
        # Latin + Greek omicron (U+03BF)
        assert mod.mixed_script("l\u03bfgin") == "l\u03bfgin"
        assert mod.mixed_script("normal_ascii_identifier") is None
        assert mod.mixed_script("日本語コメント") is None

    @pytest.mark.parametrize(
        ("line", "expected"),
        [
            ("def test_login():", "def test_login"),
            ("async def test_fetch_data():", "async def test_fetch_data"),
            ("it.skip('handles timeout', () => {", "it('handles timeout'"),
            ("func TestServer(t *testing.T) {", "func TestServer"),
            ("#[test]", "#[test]"),
            ("def helper_fn():", None),
        ],
    )
    def test_test_name_extracts_normalized_name(self, line: str, expected: str | None) -> None:
        assert mod.test_name(line) == expected


class TestParse:
    def test_parses_standard_git_diff_with_renames_modes_and_binary(self) -> None:
        diff = (
            _make_git_diff("src/new.py", added=["x = 1", "y = 2"], status="added")
            + _make_git_diff("src/old.py", removed=["old = 1"], status="deleted")
            + _make_git_diff("src/renamed.py", old_path="src/orig.py", added=["a = 1"], removed=["a = 0"])
            + _make_git_diff("assets/logo.png", binary=True)
            + _make_git_diff("link.txt", added=["target.txt"], status="added", mode="120000")
        )
        files = mod.parse(diff.removesuffix("\n"))
        assert len(files) == 5
        assert files[0].status == "added"
        assert len(files[0].added) == 2
        assert files[1].status == "deleted"
        assert len(files[1].removed) == 1
        assert files[2].status == "renamed"
        assert files[2].old_path == "src/orig.py"
        assert files[3].binary is True
        assert files[4].mode == "120000"

    def test_parses_plain_unified_diff_without_git_header(self) -> None:
        diff = "--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,1 @@\n-old()\n+new()\n"
        files = mod.parse(diff.removesuffix("\n"))
        assert len(files) == 1
        assert files[0].path == "app.py"
        assert files[0].removed == [(1, "old()")]
        assert files[0].added == [(1, "new()")]

    def test_parses_quoted_non_ascii_path(self) -> None:
        diff = (
            'diff --git "a/\\346\\227\\245.py" "b/\\346\\227\\245.py"\n'
            '--- "a/\\346\\227\\245.py"\n'
            '+++ "b/\\346\\227\\245.py"\n'
            "@@ -1,1 +1,1 @@\n-a = 1\n+a = 2\n"
        )
        files = mod.parse(diff.removesuffix("\n"))
        assert files[0].path == "日.py"

    def test_hunk_payload_looking_like_headers_is_not_misread(self) -> None:
        diff = _make_git_diff(
            "docs/example.py",
            added=["+++ b/fake.py", "--- a/fake.py", "diff --git a/x b/x"],
            status="added",
        )
        files = mod.parse(diff.removesuffix("\n"))
        assert len(files) == 1
        assert files[0].path == "docs/example.py"
        assert len(files[0].added) == 3

    def test_truncated_hunk_exits_with_code_2(self) -> None:
        diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,3 @@\n+only_one_line"
        with pytest.raises(SystemExit) as exc:
            mod.parse(diff)
        assert exc.value.code == 2

    def test_invalid_hunk_tag_exits_with_code_2(self) -> None:
        diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,1 @@\n!corrupted"
        with pytest.raises(SystemExit) as exc:
            mod.parse(diff)
        assert exc.value.code == 2


class TestCategorizationAndSummary:
    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            (".agents/AGENTS.md", "agent-config"),
            (".agents/hooks/auto_lint.py", "agent-config"),
            ("AGENTS.md", "agent-config"),
            ("GEMINI.md", "agent-config"),
            (".gemini/settings.json", "agent-config"),
            ("CLAUDE.md", "agent-config"),
            ("REVIEW.md", "agent-config"),
            (".github/workflows/ci.yml", "ci"),
            ("uv.lock", "lockfile"),
            ("dist/bundle.min.js", "generated"),
            ("tests/test_app.py", "test"),
            ("migrations/001_init.sql", "migration"),
            ("pyproject.toml", "dependency"),
            ("src/auth/login.py", "security"),
            ("README.md", "docs"),
            ("Dockerfile", "infra"),
            ("config/settings.yaml", "config"),
            ("src/service.py", "core"),
        ],
    )
    def test_category_classification(self, path: str, expected: str) -> None:
        diff = _make_git_diff(path, added=["x = 1"], status="added")
        files = mod.parse(diff.removesuffix("\n"))
        assert files[0].category == expected

    def test_review_lines_excludes_lockfile_and_generated_and_counts_deleted_as_one(self) -> None:
        diff = (
            _make_git_diff("src/app.py", added=["a", "b", "c"], status="added")  # 3 lines
            + _make_git_diff("src/old.py", removed=["x"] * 50, status="deleted")  # 1 line
            + _make_git_diff("uv.lock", added=["l"] * 200, status="added")  # excluded
            + _make_git_diff("dist/app.min.js", added=["g"] * 200, status="added")  # excluded
        )
        summary = mod.summarize(mod.parse(diff.removesuffix("\n")))
        assert summary["review_lines"] == 4
        assert summary["review_files"] == 2
        assert summary["files"] == 4
        assert summary["size"] == "S"

    @pytest.mark.parametrize(
        ("line_count", "expected_size"),
        [(100, "S"), (101, "M"), (400, "M"), (401, "L"), (1000, "L"), (1001, "XL")],
    )
    def test_size_tier_boundaries(self, line_count: int, expected_size: str) -> None:
        diff = _make_git_diff("src/app.py", added=["x = 1"] * line_count, status="added")
        summary = mod.summarize(mod.parse(diff.removesuffix("\n")))
        assert summary["size"] == expected_size

    def test_reading_order_prioritizes_high_signals_and_pushes_lockfiles_last(self) -> None:
        diff = (
            _make_git_diff("uv.lock", added=["lock"], status="added")
            + _make_git_diff("README.md", added=["docs"], status="added")
            + _make_git_diff("src/normal.py", added=["x = 1"], status="added")
            + _make_git_diff("src/risky.py", added=["requests.get(url, verify=False)"], status="added")
        )
        summary = mod.summarize(mod.parse(diff.removesuffix("\n")))
        order = [entry["file"] for entry in summary["reading_order"]]
        assert order[0] == "src/risky.py"
        assert order[-1] == "uv.lock"


class TestSignalDetectors:
    def test_hidden_unicode_and_bom_exception(self) -> None:
        # UTF-8 BOM on line 1 is allowed
        bom_diff = _make_git_diff("src/clean.py", added=["\ufeffx = 1"], status="added")
        assert "hidden-unicode" not in _signal_ids(bom_diff)

        # Bidi override on line 1 is flagged
        bidi_diff = _make_git_diff("src/evil.py", added=["if is_admin:\u202e pass"], status="added")
        assert "hidden-unicode" in _signal_ids(bidi_diff)

        # Hidden char in filename is flagged
        path_diff = _make_git_diff("src/ev\u200bil.py", added=["x = 1"], status="added")
        assert "hidden-unicode" in _signal_ids(path_diff)

    def test_mixed_script_in_code_vs_docs(self) -> None:
        code_diff = _make_git_diff("src/app.py", added=["p\u0430ss = True"], status="added")
        assert "mixed-script" in _signal_ids(code_diff)

        docs_diff = _make_git_diff("README.md", added=["p\u0430ss = True"], status="added")
        assert "mixed-script" not in _signal_ids(docs_diff)

    def test_file_level_signals(self) -> None:
        diff = (
            _make_git_diff(".agents/AGENTS.md", added=["# Rule"], status="added")
            + _make_git_diff("blob.bin", binary=True)
            + _make_git_diff("tests/conftest.py", added=["import os"], status="added")
            + _make_git_diff("sym", added=["/etc/passwd"], status="added", mode="120000")
            + _make_git_diff("tests/test_old.py", removed=["def test_a(): pass"], status="deleted")
            + _make_git_diff(".github/workflows/ci.yml", removed=["name: ci"], status="deleted")
        )
        ids = _signal_ids(diff)
        assert {"agent-config-changed", "binary", "autoload-code", "symlink", "test-removed", "ci-removed"} <= ids

    def test_test_weakening_signals_and_moved_test_negative(self) -> None:
        weak_diff = _make_git_diff(
            "tests/test_api.py",
            removed=["def test_auth():", "    assert res == 200", "    assert res.ok"],
            added=["@pytest.mark.skip", "def test_other():", "    assert True"],
        )
        sigs = _signals_for(weak_diff)
        ids = {s["id"] for s in sigs}
        assert {"test-skipped", "test-removed", "assertion-reduced"} <= ids
        removed_sig = next(s for s in sigs if s["id"] == "test-removed")
        assert removed_sig["side"] == "old"

        # Moving a test to another file should not trigger test-removed
        moved_diff = _make_git_diff(
            "tests/test_a.py", removed=["def test_moved():", "    assert True"]
        ) + _make_git_diff("tests/test_b.py", added=["def test_moved():", "    assert True"], status="added")
        assert "test-removed" not in _signal_ids(moved_diff)

    def test_ci_security_rules_positive_and_pinned_action_negative(self) -> None:
        ci_diff = _make_git_diff(
            ".github/workflows/pr.yml",
            added=[
                "on: pull_request_target",
                "permissions: write-all",
                "  - uses: actions/checkout@v4",
                "    with:",
                "      allow-unsafe-pr-checkout: true",
                "  - run: echo ${{ github.event.pull_request.title }} || true",
            ],
            status="added",
        )
        ids = _signal_ids(ci_diff)
        assert {
            "workflow-privileged-trigger",
            "workflow-permission",
            "action-not-pinned",
            "workflow-unsafe-checkout",
            "workflow-injection",
            "check-bypass",
        } <= ids

        pinned_diff = _make_git_diff(
            ".github/workflows/safe.yml",
            added=["  - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567"],
            status="added",
        )
        assert "action-not-pinned" not in _signal_ids(pinned_diff)

    def test_supply_chain_security_migration_and_suppression_rules(self) -> None:
        diff = (
            _make_git_diff("package.json", added=['  "postinstall": "node evil.js"'], status="added")
            + _make_git_diff("src/client.py", added=["requests.get(url, verify=False)  # noqa: S501"], status="added")
            + _make_git_diff("pyproject.toml", added=["fail_under = 50"], status="added")
            + _make_git_diff("migrations/002_drop.sql", added=["DROP TABLE users;"], status="added")
        )
        ids = _signal_ids(diff)
        assert {
            "install-script",
            "tls-or-check-disabled",
            "suppression",
            "coverage-threshold",
            "destructive-migration",
        } <= ids

    def test_lockfile_only_positive_and_negative(self) -> None:
        lock_only = _make_git_diff("uv.lock", added=["version = 1"], status="added")
        assert "lockfile-only" in _signal_ids(lock_only)

        lock_with_manifest = _make_git_diff(
            "pyproject.toml", added=['dependencies = ["httpx"]'], status="added"
        ) + _make_git_diff("uv.lock", added=["version = 1"], status="added")
        assert "lockfile-only" not in _signal_ids(lock_with_manifest)

    def test_secret_detection_redacts_value_and_ignores_placeholders(self) -> None:
        aws_example_id = "AKIAIOSFODNN7EXAMPLE"
        diff = _make_git_diff("src/cfg.py", added=[f'AWS_KEY = "{aws_example_id}"'], status="added")
        sigs = _signals_for(diff)
        secret_sig = next(s for s in sigs if s["id"] == "secret")
        assert aws_example_id not in secret_sig["text"]
        assert "AKIA***" in secret_sig["text"]

        placeholder_diff = _make_git_diff("src/cfg.py", added=['password = "example_password"'], status="added")
        assert "secret" not in _signal_ids(placeholder_diff)

    def test_guard_removed_positive_and_safe_negatives(self) -> None:
        removed_guard = _make_git_diff(
            "src/views.py",
            removed=["if not user.is_admin: raise PermissionError()"],
            added=["pass"],
        )
        sigs = _signals_for(removed_guard)
        guard_sig = next(s for s in sigs if s["id"] == "guard-removed")
        assert guard_sig["side"] == "old"

        # Moved guard (still present in added lines) or comment/import should not trigger
        moved_and_comment = _make_git_diff(
            "src/views.py",
            removed=[
                "from auth import require_auth",
                "# verify token here",
                "require_auth(user)",
            ],
            added=["require_auth(user)"],
        )
        assert "guard-removed" not in _signal_ids(moved_and_comment)


class TestCli:
    def test_cli_json_and_stdin(self) -> None:
        diff = _make_git_diff("src/app.py", added=["requests.get(u, verify=False)"], status="added")
        res = run_skill_cli("effective-reviews", "scan_diff.py", ["-", "--format", "json"], stdin=diff)
        assert res.returncode == 0
        payload = json.loads(res.stdout)
        assert payload["size"] == "S"
        assert payload["review_lines"] == 1
        assert any(s["id"] == "tls-or-check-disabled" for s in payload["signals"])

    def test_cli_text_format_and_max_signals_truncation(self, tmp_path: Path) -> None:
        diff = _make_git_diff(
            "src/app.py",
            added=[
                "requests.get(u, verify=False)",
                "ssl_verify = False",
                "x = 1  # noqa",
            ],
            status="added",
        )
        diff_file = tmp_path / "pr.diff"
        diff_file.write_text(diff, encoding="utf-8")
        res = run_skill_cli("effective-reviews", "scan_diff.py", [str(diff_file), "--max-signals", "1"])
        assert res.returncode == 0
        assert "Size: S" in res.stdout
        assert "more signals omitted" in res.stdout

    @pytest.mark.parametrize(
        ("args", "stdin"),
        [
            (["-"], ""),
            (["-"], "   \n\t\n"),
            (["-"], "not a unified diff at all\n"),
            (["-"], "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1,2 +1,2 @@\n+cut_short\n"),
            (["/nonexistent/path/to/missing.diff"], None),
        ],
    )
    def test_cli_error_cases_exit_with_code_2(self, args: list[str], stdin: str | None) -> None:
        res = run_skill_cli("effective-reviews", "scan_diff.py", args, stdin=stdin)
        assert res.returncode == 2
        assert "Error:" in res.stderr

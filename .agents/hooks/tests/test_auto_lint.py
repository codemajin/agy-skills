"""Unit and scenario tests for .agents/hooks/auto_lint.py and .agents/hooks.json."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

import auto_lint
import pytest
from pytest_mock import MockerFixture

REPO_ROOT = Path(__file__).resolve().parents[3]
HOOKS_JSON = REPO_ROOT / ".agents" / "hooks.json"


def _touch_file(path: Path, *, executable: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    if executable:
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


class TestResolveBinaryPosix:
    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_resolve_repo_local_binary(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "posix")
        local_bin = _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=True)
        mocker.patch.object(auto_lint.shutil, "which", side_effect=lambda name: "/usr/bin/node" if name == "node" else None)

        assert auto_lint.resolve_binary(tool, tmp_path) == str(local_bin)

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_return_none_without_node(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "posix")
        _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=True)
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary(tool, tmp_path) is None

    def test_non_executable_local_binary_falls_back_to_path(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "posix")
        _touch_file(tmp_path / ".venv" / "bin" / "ruff", executable=False)
        mocker.patch.object(auto_lint.shutil, "which", return_value="/usr/local/bin/ruff")

        assert auto_lint.resolve_binary("ruff", tmp_path) == "/usr/local/bin/ruff"

    @pytest.mark.parametrize("tool", ["ruff", "pyright"])
    def test_python_tools_resolve_venv_bin(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "posix")
        local_bin = _touch_file(tmp_path / ".venv" / "bin" / tool, executable=True)
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary(tool, tmp_path) == str(local_bin)

    def test_actionlint_resolves_gopath_single_and_multi(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "posix")
        first_gopath = tmp_path / "go1"
        second_gopath = tmp_path / "go2"
        actionlint_bin = _touch_file(second_gopath / "bin" / "actionlint", executable=True)
        monkeypatch.setenv("GOPATH", f"{first_gopath}:{second_gopath}")
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path) == str(actionlint_bin)

    def test_actionlint_resolves_home_go_bin(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "posix")
        monkeypatch.delenv("GOPATH", raising=False)
        fake_home = tmp_path / "home"
        actionlint_bin = _touch_file(fake_home / "go" / "bin" / "actionlint", executable=True)
        mocker.patch.object(auto_lint.Path, "home", return_value=fake_home)
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path) == str(actionlint_bin)


class TestResolveBinaryWindows:
    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_resolve_cmd_shim(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        # Create both POSIX shim and Windows .cmd shim without POSIX +x bits.
        _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=False)
        cmd_bin = _touch_file(tmp_path / "node_modules" / ".bin" / f"{tool}.cmd", executable=False)
        mocker.patch.object(
            auto_lint.shutil,
            "which",
            side_effect=lambda name: r"C:\Program Files\nodejs\node.exe" if name == "node" else None,
        )

        assert auto_lint.resolve_binary(tool, tmp_path) == str(cmd_bin)

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_ignore_extensionless_posix_shim(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=True)
        mocker.patch.object(
            auto_lint.shutil,
            "which",
            side_effect=lambda name: r"C:\Program Files\nodejs\node.exe" if name == "node" else None,
        )

        assert auto_lint.resolve_binary(tool, tmp_path) is None

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_return_none_without_node(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        _touch_file(tmp_path / "node_modules" / ".bin" / f"{tool}.cmd", executable=False)
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary(tool, tmp_path) is None

    @pytest.mark.parametrize("tool", ["ruff", "pyright"])
    def test_python_tools_resolve_venv_scripts_exe(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        _touch_file(tmp_path / ".venv" / "bin" / tool, executable=True)
        exe_bin = _touch_file(tmp_path / ".venv" / "Scripts" / f"{tool}.exe", executable=False)
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary(tool, tmp_path) == str(exe_bin)

    @pytest.mark.parametrize("tool", ["ruff", "pyright"])
    def test_python_tools_ignore_posix_venv_bin_and_fallback_to_path(
        self,
        tool: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        _touch_file(tmp_path / ".venv" / "bin" / tool, executable=True)
        fallback = rf"C:\Tools\{tool}.exe"
        mocker.patch.object(auto_lint.shutil, "which", return_value=fallback)

        assert auto_lint.resolve_binary(tool, tmp_path) == fallback

    def test_actionlint_resolves_gopath_exe_multi(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        first_gopath = tmp_path / "go1"
        second_gopath = tmp_path / "go2"
        actionlint_exe = _touch_file(second_gopath / "bin" / "actionlint.exe", executable=False)
        monkeypatch.setenv("GOPATH", f"{first_gopath};{second_gopath}")
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path) == str(actionlint_exe)

    def test_actionlint_resolves_userprofile_go_bin_exe(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        monkeypatch.delenv("GOPATH", raising=False)
        fake_profile = tmp_path / "Users" / "dev"
        actionlint_exe = _touch_file(fake_profile / "go" / "bin" / "actionlint.exe", executable=False)
        monkeypatch.setenv("USERPROFILE", str(fake_profile))
        mocker.patch.object(auto_lint.shutil, "which", return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path) == str(actionlint_exe)

    def test_actionlint_falls_back_to_path_when_missing(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setattr(auto_lint.os, "name", "nt")
        monkeypatch.delenv("GOPATH", raising=False)
        monkeypatch.setenv("USERPROFILE", str(tmp_path / "empty-profile"))
        mocker.patch.object(auto_lint.shutil, "which", return_value=r"C:\Go\bin\actionlint.exe")

        assert auto_lint.resolve_binary("actionlint", tmp_path) == r"C:\Go\bin\actionlint.exe"


class TestHooksJsonConfig:
    def test_hooks_json_uses_cross_platform_command(self) -> None:
        data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        hooks = data["skill-auto-lint"]["PostToolUse"][0]["hooks"]
        command = hooks[0]["command"]

        assert "python3 hooks/auto_lint.py" in command
        assert "python hooks/auto_lint.py" in command
        assert "py -3 hooks/auto_lint.py" in command
        assert "./hooks/" not in command

    @pytest.mark.skipif(os.name == "nt", reason="POSIX sh smoke test")
    def test_hooks_json_command_runs_via_posix_sh(self) -> None:
        data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        command = data["skill-auto-lint"]["PostToolUse"][0]["hooks"][0]["command"]

        res = subprocess.run(
            ["sh", "-c", command],
            cwd=str(REPO_ROOT / ".agents"),
            input="",
            capture_output=True,
            text=True,
            timeout=15,
        )

        assert res.returncode == 0
        assert json.loads(res.stdout) == {}

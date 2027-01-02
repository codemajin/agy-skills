"""Unit and scenario tests for .agents/hooks/auto_lint.py and .agents/hooks.json."""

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
    @pytest.fixture(autouse=True)
    def _isolate_env(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("GOPATH", raising=False)
        monkeypatch.delenv("USERPROFILE", raising=False)
        monkeypatch.delenv("MISE_DATA_DIR", raising=False)
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        monkeypatch.delenv("LOCALAPPDATA", raising=False)
        isolated_home = tmp_path / "_isolated_home"
        monkeypatch.setattr(auto_lint.Path, "home", classmethod(lambda cls: isolated_home))

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_prefer_repo_local_binary_over_path(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        local_bin = _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=True)
        which_spy = mocker.patch.object(
            auto_lint.shutil,
            "which",
            autospec=True,
            side_effect=lambda name: f"/usr/bin/{name}",
        )

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=False) == str(local_bin)
        which_spy.assert_called_once_with("node")

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_fallback_to_path_when_local_missing(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        mocker.patch.object(
            auto_lint.shutil,
            "which",
            autospec=True,
            side_effect=lambda name: f"/usr/local/bin/{name}",
        )

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=False) == f"/usr/local/bin/{tool}"

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_return_none_without_node(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=True)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=False) is None

    @pytest.mark.parametrize("shim_source", ["mise_data_dir", "xdg_data_home", "default_home"])
    def test_node_tools_resolve_via_mise_shims(
        self,
        shim_source: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        local_bin = _touch_file(tmp_path / "node_modules" / ".bin" / "markdownlint-cli2", executable=True)
        if shim_source == "mise_data_dir":
            mise_dir = tmp_path / "custom_mise"
            monkeypatch.setenv("MISE_DATA_DIR", str(mise_dir))
            shim_dir = mise_dir / "shims"
        elif shim_source == "xdg_data_home":
            xdg_dir = tmp_path / "xdg_data"
            monkeypatch.setenv("XDG_DATA_HOME", str(xdg_dir))
            shim_dir = xdg_dir / "mise" / "shims"
        else:
            shim_dir = tmp_path / "_isolated_home" / ".local" / "share" / "mise" / "shims"

        _touch_file(shim_dir / "node", executable=True)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("markdownlint-cli2", tmp_path, is_windows=False) == str(local_bin)
        assert auto_lint._find_node_extra_path(is_windows=False) == (True, str(shim_dir))

    def test_non_executable_local_binary_falls_back_to_path(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / ".venv" / "bin" / "ruff", executable=False)
        mocker.patch.object(auto_lint.os, "access", autospec=True, return_value=False)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value="/usr/local/bin/ruff")

        assert auto_lint.resolve_binary("ruff", tmp_path, is_windows=False) == "/usr/local/bin/ruff"

    @pytest.mark.skipif(os.name == "nt", reason="POSIX execute permission bit check")
    def test_non_executable_local_binary_uses_real_posix_access(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / ".venv" / "bin" / "ruff", executable=False)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value="/usr/local/bin/ruff")

        assert auto_lint.resolve_binary("ruff", tmp_path, is_windows=False) == "/usr/local/bin/ruff"

    def test_directory_at_candidate_path_is_ignored(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        (tmp_path / ".venv" / "bin" / "ruff").mkdir(parents=True)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value="/usr/local/bin/ruff")

        assert auto_lint.resolve_binary("ruff", tmp_path, is_windows=False) == "/usr/local/bin/ruff"

    def test_is_file_oserror_falls_back_to_path(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        mocker.patch.object(auto_lint.Path, "is_file", autospec=True, side_effect=OSError("invalid path"))
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value="/usr/local/bin/ruff")

        assert auto_lint.resolve_binary("ruff", tmp_path, is_windows=False) == "/usr/local/bin/ruff"

    @pytest.mark.parametrize("tool", ["ruff", "pyright"])
    def test_python_tools_prefer_venv_bin_over_path(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        local_bin = _touch_file(tmp_path / ".venv" / "bin" / tool, executable=True)
        which_spy = mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=f"/usr/bin/{tool}")

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=False) == str(local_bin)
        which_spy.assert_not_called()

    @pytest.mark.parametrize("gopath_layout", ["single", "multi", "whitespace_and_empty"])
    def test_actionlint_resolves_gopath_layouts(
        self,
        gopath_layout: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        first_gopath = tmp_path / "go1"
        second_gopath = tmp_path / "go2"
        actionlint_bin = _touch_file(second_gopath / "bin" / "actionlint", executable=True)
        if gopath_layout == "single":
            monkeypatch.setenv("GOPATH", str(second_gopath))
        elif gopath_layout == "multi":
            monkeypatch.setenv("GOPATH", f"{first_gopath}:{second_gopath}")
        else:
            monkeypatch.setenv("GOPATH", f" : {first_gopath} :  {second_gopath}  : ")
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=False) == str(actionlint_bin)

    def test_actionlint_prefers_first_gopath_entry_over_later_and_home(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        first_bin = _touch_file(tmp_path / "go1" / "bin" / "actionlint", executable=True)
        _touch_file(tmp_path / "go2" / "bin" / "actionlint", executable=True)
        _touch_file(tmp_path / "_isolated_home" / "go" / "bin" / "actionlint", executable=True)
        monkeypatch.setenv("GOPATH", f"{tmp_path / 'go1'}:{tmp_path / 'go2'}")
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value="/usr/local/bin/actionlint")

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=False) == str(first_bin)

    @pytest.mark.parametrize("gopath_value", [None, "", "   "])
    def test_actionlint_resolves_home_go_bin_and_ignores_userprofile(
        self,
        gopath_value: str | None,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        if gopath_value is not None:
            monkeypatch.setenv("GOPATH", gopath_value)
        _touch_file(tmp_path / "win_profile" / "go" / "bin" / "actionlint", executable=True)
        monkeypatch.setenv("USERPROFILE", str(tmp_path / "win_profile"))
        home_bin = _touch_file(tmp_path / "_isolated_home" / "go" / "bin" / "actionlint", executable=True)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=False) == str(home_bin)

    def test_actionlint_falls_back_to_home_when_gopath_has_no_binary(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setenv("GOPATH", str(tmp_path / "empty_gopath"))
        home_bin = _touch_file(tmp_path / "_isolated_home" / "go" / "bin" / "actionlint", executable=True)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=False) == str(home_bin)

    def test_actionlint_handles_home_runtime_error(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        mocker.patch.object(auto_lint.Path, "home", autospec=True, side_effect=RuntimeError("no home"))
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value="/usr/local/bin/actionlint")

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=False) == "/usr/local/bin/actionlint"

    @pytest.mark.parametrize(
        ("tool", "which_result"),
        [
            ("agy", "/usr/local/bin/agy"),
            ("shellcheck", "/usr/bin/shellcheck"),
            ("shellcheck", None),
        ],
    )
    def test_other_binaries_delegate_directly_to_path(
        self,
        tool: str,
        which_result: str | None,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        which_spy = mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=which_result)

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=False) == which_result
        which_spy.assert_called_once_with(tool)

    def test_default_is_windows_uses_host_platform(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        which_spy = mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value="/usr/bin/agy")

        assert auto_lint.resolve_binary("agy", tmp_path) == "/usr/bin/agy"
        which_spy.assert_called_once_with("agy")


class TestResolveBinaryWindows:
    @pytest.fixture(autouse=True)
    def _isolate_env(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("GOPATH", raising=False)
        monkeypatch.delenv("USERPROFILE", raising=False)
        monkeypatch.delenv("MISE_DATA_DIR", raising=False)
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        monkeypatch.delenv("LOCALAPPDATA", raising=False)
        isolated_home = tmp_path / "_isolated_home"
        monkeypatch.setattr(auto_lint.Path, "home", classmethod(lambda cls: isolated_home))

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_prefer_cmd_shim_over_path(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=False)
        cmd_bin = _touch_file(tmp_path / "node_modules" / ".bin" / f"{tool}.cmd", executable=False)
        which_spy = mocker.patch.object(
            auto_lint.shutil,
            "which",
            autospec=True,
            side_effect=lambda name: rf"C:\Tools\{name}.cmd" if name != "node" else r"C:\Program Files\nodejs\node.exe",
        )

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=True) == str(cmd_bin)
        which_spy.assert_called_once_with("node")

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_ignore_extensionless_posix_shim_and_fallback_to_path(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / "node_modules" / ".bin" / tool, executable=True)
        mocker.patch.object(
            auto_lint.shutil,
            "which",
            autospec=True,
            side_effect=lambda name: (
                r"C:\Program Files\nodejs\node.exe" if name == "node" else rf"C:\Global\{name}.cmd"
            ),
        )

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=True) == rf"C:\Global\{tool}.cmd"

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_ignore_directory_named_cmd(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        (tmp_path / "node_modules" / ".bin" / f"{tool}.cmd").mkdir(parents=True)
        mocker.patch.object(
            auto_lint.shutil,
            "which",
            autospec=True,
            side_effect=lambda name: r"C:\Program Files\nodejs\node.exe" if name == "node" else None,
        )

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=True) is None

    @pytest.mark.parametrize("tool", ["markdownlint-cli2", "textlint"])
    def test_node_tools_return_none_without_node(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / "node_modules" / ".bin" / f"{tool}.cmd", executable=False)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=True) is None

    @pytest.mark.parametrize("shim_source", ["mise_data_dir", "local_app_data", "default_home"])
    def test_node_tools_resolve_via_mise_shims_on_windows(
        self,
        shim_source: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        cmd_bin = _touch_file(tmp_path / "node_modules" / ".bin" / "textlint.cmd", executable=False)
        if shim_source == "mise_data_dir":
            mise_dir = tmp_path / "custom_mise"
            monkeypatch.setenv("MISE_DATA_DIR", str(mise_dir))
            shim_dir = mise_dir / "shims"
        elif shim_source == "local_app_data":
            local_app = tmp_path / "LocalAppData"
            monkeypatch.setenv("LOCALAPPDATA", str(local_app))
            shim_dir = local_app / "mise" / "shims"
        else:
            shim_dir = tmp_path / "_isolated_home" / "AppData" / "Local" / "mise" / "shims"

        _touch_file(shim_dir / "node.exe", executable=False)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("textlint", tmp_path, is_windows=True) == str(cmd_bin)
        assert auto_lint._find_node_extra_path(is_windows=True) == (True, str(shim_dir))

    @pytest.mark.parametrize("tool", ["ruff", "pyright"])
    def test_python_tools_prefer_venv_scripts_exe_over_path(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / ".venv" / "bin" / tool, executable=True)
        exe_bin = _touch_file(tmp_path / ".venv" / "Scripts" / f"{tool}.exe", executable=False)
        which_spy = mocker.patch.object(
            auto_lint.shutil,
            "which",
            autospec=True,
            return_value=rf"C:\Tools\{tool}.exe",
        )

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=True) == str(exe_bin)
        which_spy.assert_not_called()

    @pytest.mark.parametrize("tool", ["ruff", "pyright"])
    def test_python_tools_ignore_posix_venv_bin_and_fallback_to_path(
        self,
        tool: str,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        _touch_file(tmp_path / ".venv" / "bin" / tool, executable=True)
        fallback = rf"C:\Tools\{tool}.exe"
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=fallback)

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=True) == fallback

    @pytest.mark.parametrize("gopath_layout", ["single", "multi", "whitespace_and_empty"])
    def test_actionlint_resolves_gopath_exe_layouts(
        self,
        gopath_layout: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        first_gopath = tmp_path / "go1"
        second_gopath = tmp_path / "go2"
        actionlint_exe = _touch_file(second_gopath / "bin" / "actionlint.exe", executable=False)
        if gopath_layout == "single":
            monkeypatch.setenv("GOPATH", str(second_gopath))
        elif gopath_layout == "multi":
            monkeypatch.setenv("GOPATH", f"{first_gopath};{second_gopath}")
        else:
            monkeypatch.setenv("GOPATH", f" ; {first_gopath} ;  {second_gopath}  ; ")
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=True) == str(actionlint_exe)

    def test_actionlint_prefers_first_gopath_over_userprofile_and_path(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        first_exe = _touch_file(tmp_path / "go1" / "bin" / "actionlint.exe", executable=False)
        _touch_file(tmp_path / "go2" / "bin" / "actionlint.exe", executable=False)
        profile = tmp_path / "Users" / "dev"
        _touch_file(profile / "go" / "bin" / "actionlint.exe", executable=False)
        monkeypatch.setenv("GOPATH", f"{tmp_path / 'go1'};{tmp_path / 'go2'}")
        monkeypatch.setenv("USERPROFILE", str(profile))
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=r"C:\Go\bin\actionlint.exe")

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=True) == str(first_exe)

    def test_actionlint_resolves_userprofile_go_bin_exe(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        fake_profile = tmp_path / "Users" / "dev"
        actionlint_exe = _touch_file(fake_profile / "go" / "bin" / "actionlint.exe", executable=False)
        monkeypatch.setenv("USERPROFILE", f" {fake_profile} ")
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=True) == str(actionlint_exe)

    @pytest.mark.parametrize("userprofile_value", [None, "", "   "])
    def test_actionlint_falls_back_to_path_home_when_userprofile_unset_or_blank(
        self,
        userprofile_value: str | None,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        if userprofile_value is not None:
            monkeypatch.setenv("USERPROFILE", userprofile_value)
        home_exe = _touch_file(tmp_path / "_isolated_home" / "go" / "bin" / "actionlint.exe", executable=False)
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=None)

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=True) == str(home_exe)

    def test_actionlint_falls_back_to_path_when_missing(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setenv("USERPROFILE", str(tmp_path / "empty-profile"))
        mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=r"C:\Go\bin\actionlint.exe")

        assert auto_lint.resolve_binary("actionlint", tmp_path, is_windows=True) == r"C:\Go\bin\actionlint.exe"

    @pytest.mark.parametrize(
        ("tool", "which_result"),
        [
            ("agy", r"C:\Tools\agy.exe"),
            ("shellcheck", r"C:\Tools\shellcheck.exe"),
            ("shellcheck", None),
        ],
    )
    def test_other_binaries_delegate_directly_to_path(
        self,
        tool: str,
        which_result: str | None,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        which_spy = mocker.patch.object(auto_lint.shutil, "which", autospec=True, return_value=which_result)

        assert auto_lint.resolve_binary(tool, tmp_path, is_windows=True) == which_result
        which_spy.assert_called_once_with(tool)


class TestRunOptionalCmdIntegration:
    def test_passes_resolved_windows_binary_to_run_cmd(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        resolved = r"C:\repo\.venv\Scripts\ruff.exe"
        mocker.patch.object(auto_lint, "_resolve_binary_with_path", autospec=True, return_value=(resolved, None))
        run_cmd_spy = mocker.patch.object(auto_lint, "run_cmd", autospec=True)
        findings: list[tuple[str, str]] = []
        skipped: list[str] = []

        auto_lint.run_optional_cmd(
            "ruff",
            ["check", "sample.py"],
            cwd=tmp_path,
            label="ruff",
            findings=findings,
            skipped=skipped,
            deadline=999999.0,
        )

        run_cmd_spy.assert_called_once_with(
            [resolved, "check", "sample.py"],
            cwd=tmp_path,
            label="ruff",
            findings=findings,
            deadline=999999.0,
        )
        assert skipped == []

    def test_skips_missing_binary_and_logs_setup_hint_once(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        mocker.patch.object(auto_lint, "_resolve_binary_with_path", autospec=True, return_value=(None, None))
        run_cmd_spy = mocker.patch.object(auto_lint, "run_cmd", autospec=True)
        findings: list[tuple[str, str]] = []
        skipped: list[str] = []

        for _ in range(2):
            auto_lint.run_optional_cmd(
                "ruff",
                ["check", "sample.py"],
                cwd=tmp_path,
                label="ruff",
                findings=findings,
                skipped=skipped,
                deadline=999999.0,
            )

        run_cmd_spy.assert_not_called()
        assert skipped == ["ruff"]
        stderr_lines = [line for line in capsys.readouterr().err.splitlines() if line.strip()]
        assert len(stderr_lines) == 1
        assert "Optional linter 'ruff' not found" in stderr_lines[0]
        assert "uv sync" in stderr_lines[0]

    def test_node_tool_passes_mise_extra_path_to_run_cmd(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        bin_name = "markdownlint-cli2.cmd" if os.name == "nt" else "markdownlint-cli2"
        local_bin = _touch_file(tmp_path / "node_modules" / ".bin" / bin_name, executable=True)
        shims_dir = str(tmp_path / "mise" / "shims")
        node_spy = mocker.patch.object(
            auto_lint,
            "_find_node_extra_path",
            autospec=True,
            return_value=(True, shims_dir),
        )
        run_cmd_spy = mocker.patch.object(auto_lint, "run_cmd", autospec=True)
        findings: list[tuple[str, str]] = []
        skipped: list[str] = []

        auto_lint.run_optional_cmd(
            "markdownlint-cli2",
            ["README.md"],
            cwd=tmp_path,
            label="markdownlint-cli2",
            findings=findings,
            skipped=skipped,
            deadline=999999.0,
        )

        node_spy.assert_called_once()
        run_cmd_spy.assert_called_once_with(
            [str(local_bin), "README.md"],
            cwd=tmp_path,
            label="markdownlint-cli2",
            findings=findings,
            deadline=999999.0,
            extra_path=shims_dir,
        )

    def test_run_cmd_prepends_extra_path_to_subprocess_env(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
    ) -> None:
        monkeypatch.setenv("PATH", "/usr/bin")
        fake_res = subprocess.CompletedProcess(args=["tool"], returncode=0, stdout="", stderr="")
        run_spy = mocker.patch.object(auto_lint.subprocess, "run", autospec=True, return_value=fake_res)
        findings: list[tuple[str, str]] = []

        auto_lint.run_cmd(
            ["tool", "README.md"],
            cwd=tmp_path,
            label="markdownlint-cli2",
            findings=findings,
            deadline=auto_lint.time.monotonic() + 30.0,
            extra_path="/opt/mise/shims",
        )

        env = run_spy.call_args.kwargs["env"]
        assert env is not None
        assert env["PATH"] == f"/opt/mise/shims{os.pathsep}/usr/bin"
        assert findings == []


class TestHooksJsonConfig:
    def test_hooks_json_uses_cross_platform_fallback_order(self) -> None:
        data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        hooks = data["skill-auto-lint"]["PostToolUse"][0]["hooks"]
        command = hooks[0]["command"]
        chain = [part.strip() for part in command.split("||")]

        assert chain == [
            "python3 hooks/auto_lint.py",
            "python hooks/auto_lint.py",
            "py -3 hooks/auto_lint.py",
        ]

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
            encoding="utf-8",
            timeout=15,
        )

        assert res.returncode == 0
        assert json.loads(res.stdout) == {}

    @pytest.mark.skipif(os.name != "nt", reason="Windows cmd smoke test")
    def test_hooks_json_command_runs_via_windows_cmd(self) -> None:
        data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        command = data["skill-auto-lint"]["PostToolUse"][0]["hooks"][0]["command"]

        res = subprocess.run(
            ["cmd", "/c", command],
            cwd=str(REPO_ROOT / ".agents"),
            input="",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )

        assert res.returncode == 0
        assert json.loads(res.stdout) == {}


class TestTestsDirectoryLinting:
    @pytest.fixture
    def fake_repo(self, tmp_path: Path, mocker: MockerFixture) -> Path:
        repo = tmp_path / "repo"
        fake_hook = repo / ".agents" / "hooks" / "auto_lint.py"
        fake_hook.parent.mkdir(parents=True, exist_ok=True)
        fake_hook.write_text("", encoding="utf-8")
        mocker.patch.object(auto_lint, "__file__", str(fake_hook))
        return repo

    @pytest.mark.parametrize(
        "rel_path",
        [
            "tests/conftest.py",
            "tests/effective-python/test_check_py.py",
        ],
    )
    def test_tests_python_file_triggers_check_python_file(
        self,
        rel_path: str,
        fake_repo: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        test_file = fake_repo / rel_path
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text("assert True\n", encoding="utf-8")

        check_py_spy = mocker.patch.object(auto_lint, "check_python_file", autospec=True)
        payload = json.dumps({"toolCall": {"name": "write_file", "args": {"Path": str(test_file)}}})
        mocker.patch.object(auto_lint.sys, "stdin", auto_lint.io.StringIO(payload))

        rc = auto_lint.main()

        assert rc == 0
        assert json.loads(capsys.readouterr().out) == {}
        check_py_spy.assert_called_once()
        assert check_py_spy.call_args.args[0] == test_file.resolve()

    @pytest.mark.parametrize(
        "rel_path",
        [
            "tests/fixtures/sample.txt",
            "tests_extra/foo.py",
        ],
    )
    def test_non_target_files_are_skipped(
        self,
        rel_path: str,
        fake_repo: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        target = fake_repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x = 1\n", encoding="utf-8")

        check_py_spy = mocker.patch.object(auto_lint, "check_python_file", autospec=True)
        payload = json.dumps({"toolCall": {"name": "write_file", "args": {"Path": str(target)}}})
        mocker.patch.object(auto_lint.sys, "stdin", auto_lint.io.StringIO(payload))

        rc = auto_lint.main()

        assert rc == 0
        assert json.loads(capsys.readouterr().out) == {}
        check_py_spy.assert_not_called()

    def test_tests_python_finding_emits_overwrite_result_json(
        self,
        fake_repo: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        test_file = fake_repo / "tests" / "sample.py"
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text("def broken(:\n", encoding="utf-8")

        def fake_check(target: Path, *, repo_root: Path, findings: list[tuple[str, str]], **kwargs: object) -> None:
            findings.append(("py_compile", "SyntaxError: invalid syntax"))

        mocker.patch.object(auto_lint, "check_python_file", side_effect=fake_check)
        payload = json.dumps({"toolCall": {"name": "edit_file", "args": {"Path": str(test_file)}}})
        mocker.patch.object(auto_lint.sys, "stdin", auto_lint.io.StringIO(payload))

        rc = auto_lint.main()

        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert "overwriteResult" in out
        assert "tests/sample.py" in out["overwriteResult"]
        assert "[py_compile]" in out["overwriteResult"]


class TestPythonFormattingCheck:
    def test_check_python_file_runs_py_compile_ruff_check_ruff_format_and_pyright(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        target = tmp_path / "sample.py"
        target.write_text("x = 1\n", encoding="utf-8")
        py_compile_spy = mocker.patch.object(auto_lint, "check_py_compile", autospec=True)
        run_opt_spy = mocker.patch.object(auto_lint, "run_optional_cmd", autospec=True)
        findings: list[tuple[str, str]] = []
        skipped: list[str] = []

        auto_lint.check_python_file(
            target,
            repo_root=tmp_path,
            findings=findings,
            skipped=skipped,
            deadline=999999.0,
        )

        py_compile_spy.assert_called_once_with(target, findings)
        assert [(c.args[0], c.args[1], c.kwargs["label"]) for c in run_opt_spy.call_args_list] == [
            ("ruff", ["check", str(target)], "ruff"),
            ("ruff", ["format", "--check", "--diff", str(target)], "ruff format"),
            ("pyright", [str(target)], "pyright"),
        ]

    def test_ruff_format_finding_emits_overwrite_result_json(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        repo = tmp_path / "repo"
        fake_hook = repo / ".agents" / "hooks" / "auto_lint.py"
        fake_hook.parent.mkdir(parents=True, exist_ok=True)
        fake_hook.write_text("", encoding="utf-8")
        mocker.patch.object(auto_lint, "__file__", str(fake_hook))

        target = repo / "tests" / "unformatted.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x=1\n", encoding="utf-8")

        def fake_optional(
            binary: str,
            args: list[str],
            *,
            label: str,
            findings: list[tuple[str, str]],
            **kwargs: object,
        ) -> None:
            if label == "ruff format":
                findings.append((label, "Would reformat: tests/unformatted.py"))

        mocker.patch.object(auto_lint, "run_optional_cmd", side_effect=fake_optional)
        payload = json.dumps({"toolCall": {"name": "edit_file", "args": {"Path": str(target)}}})
        mocker.patch.object(auto_lint.sys, "stdin", auto_lint.io.StringIO(payload))

        rc = auto_lint.main()

        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert "overwriteResult" in out
        assert "[ruff format]" in out["overwriteResult"]
        assert "tests/unformatted.py" in out["overwriteResult"]


class TestMarkdownDirectoryLinting:
    @pytest.fixture
    def fake_repo(self, tmp_path: Path, mocker: MockerFixture) -> Path:
        repo = tmp_path / "repo"
        fake_hook = repo / ".agents" / "hooks" / "auto_lint.py"
        fake_hook.parent.mkdir(parents=True, exist_ok=True)
        fake_hook.write_text("", encoding="utf-8")
        mocker.patch.object(auto_lint, "__file__", str(fake_hook))
        return repo

    @pytest.mark.parametrize(
        "rel_path",
        [
            "README.md",
            "DEVELOPMENT.md",
            "SECURITY.md",
            ".agents/AGENTS.md",
            ".agents/rules/versioning.md",
            ".agents/agents/pr-skill-reviewer.md",
            ".agents/hooks/README.md",
            ".github/PULL_REQUEST_TEMPLATE.md",
        ],
    )
    def test_repo_markdown_files_trigger_check_markdown_file(
        self,
        rel_path: str,
        fake_repo: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        md_file = fake_repo / rel_path
        md_file.parent.mkdir(parents=True, exist_ok=True)
        md_file.write_text("# Heading\n", encoding="utf-8")

        check_md_spy = mocker.patch.object(auto_lint, "check_markdown_file", autospec=True)
        payload = json.dumps({"toolCall": {"name": "edit_file", "args": {"Path": str(md_file)}}})
        mocker.patch.object(auto_lint.sys, "stdin", auto_lint.io.StringIO(payload))

        rc = auto_lint.main()

        assert rc == 0
        assert json.loads(capsys.readouterr().out) == {}
        check_md_spy.assert_called_once()
        assert check_md_spy.call_args.args[0] == md_file.resolve()

    @pytest.mark.parametrize(
        "rel_path",
        [
            "skills/demo/SKILL.md",
            ".agents/skills/demo/SKILL.md",
        ],
    )
    def test_skill_markdown_runs_check_skill_and_check_markdown_file(
        self,
        rel_path: str,
        fake_repo: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        checker = fake_repo / "skills" / "effective-skills" / "scripts" / "check_skill.py"
        checker.parent.mkdir(parents=True, exist_ok=True)
        checker.write_text("# checker\n", encoding="utf-8")

        md_file = fake_repo / rel_path
        md_file.parent.mkdir(parents=True, exist_ok=True)
        md_file.write_text("---\nname: demo\ndescription: demo\n---\n", encoding="utf-8")

        run_cmd_spy = mocker.patch.object(auto_lint, "run_cmd", autospec=True)
        check_md_spy = mocker.patch.object(auto_lint, "check_markdown_file", autospec=True)
        run_opt_spy = mocker.patch.object(auto_lint, "run_optional_cmd", autospec=True)
        payload = json.dumps({"toolCall": {"name": "edit_file", "args": {"Path": str(md_file)}}})
        mocker.patch.object(auto_lint.sys, "stdin", auto_lint.io.StringIO(payload))

        rc = auto_lint.main()

        assert rc == 0
        assert json.loads(capsys.readouterr().out) == {}
        run_cmd_spy.assert_called_once()
        assert run_cmd_spy.call_args.kwargs["label"] == "check_skill.py"
        check_md_spy.assert_called_once()
        assert check_md_spy.call_args.args[0] == md_file.resolve()
        if rel_path.startswith("skills/"):
            run_opt_spy.assert_called_once()
            assert run_opt_spy.call_args.args[0] == "agy"
        else:
            run_opt_spy.assert_not_called()

    @pytest.mark.parametrize(
        "rel_path",
        [
            "issues/notes.md",
            "research/draft.md",
            "tests/fixtures/sample.md",
            "docs_extra/foo.md",
        ],
    )
    def test_non_target_markdown_files_are_skipped(
        self,
        rel_path: str,
        fake_repo: Path,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        md_file = fake_repo / rel_path
        md_file.parent.mkdir(parents=True, exist_ok=True)
        md_file.write_text("# Draft\n", encoding="utf-8")

        check_md_spy = mocker.patch.object(auto_lint, "check_markdown_file", autospec=True)
        payload = json.dumps({"toolCall": {"name": "edit_file", "args": {"Path": str(md_file)}}})
        mocker.patch.object(auto_lint.sys, "stdin", auto_lint.io.StringIO(payload))

        rc = auto_lint.main()

        assert rc == 0
        assert json.loads(capsys.readouterr().out) == {}
        check_md_spy.assert_not_called()

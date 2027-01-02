#!/usr/bin/env python3
"""Antigravity PostToolUse hook for auto-linting Agent Skills and repo configs.

Runs in check-only mode (never mutates edited files in place). Reads camelCase
protojson hook input from stdin and writes strict protojson to stdout:
- "{}" when the tool failed, the edited file is not a lint target, or all checks pass.
- {"overwriteResult": "..."} when one or more linters report violations.

Optional external linters (markdownlint-cli2, textlint, ruff, pyright, agy,
shellcheck, actionlint) degrade gracefully with a setup hint on stderr when not
installed. Repo-local binaries under node_modules/.bin and .venv/bin (or
.venv/Scripts on Windows), plus mise shims for Node.js, are resolved automatically.
"""

import io
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAX_OUTPUT_CHARS = 6000
SUBPROCESS_TIMEOUT_SECS = 15.0
TOTAL_BUDGET_SECS = 35.0
_CMD_METACHARS = frozenset("&|<>^%!")
_NODE_TOOLS = frozenset({"markdownlint-cli2", "textlint"})

INSTALL_HINTS: dict[str, str] = {
    "markdownlint-cli2": "mise install && npm install  (see DEVELOPMENT.md)",
    "textlint": "mise install && npm install  (see DEVELOPMENT.md)",
    "ruff": "uv sync  (see DEVELOPMENT.md)",
    "pyright": "uv sync  (see DEVELOPMENT.md)",
    "agy": "Install Antigravity CLI and ensure 'agy' is on PATH",
    "shellcheck": "Install shellcheck via your package manager  (see DEVELOPMENT.md)",
    "actionlint": "mise install && go install github.com/rhysd/actionlint/cmd/actionlint@latest  (see DEVELOPMENT.md)",
}


def emit(obj: dict[str, object]) -> int:
    """Emit strict protojson to stdout and return exit code 0."""
    sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n")
    return 0


def _is_executable(candidate: Path, *, is_windows: bool) -> bool:
    """Return True if candidate is an executable file for the target platform.

    On Windows, callers are expected to append executable extensions (e.g. .exe, .cmd)
    before checking, so only regular-file existence is verified.
    """
    try:
        if not candidate.is_file():
            return False
    except OSError:
        return False
    if is_windows:
        return True
    return os.access(candidate, os.X_OK)


def _home_dir(*, is_windows: bool) -> Path | None:
    """Return the user's home directory, preferring USERPROFILE on Windows."""
    userprofile = (os.environ.get("USERPROFILE") or "").strip() if is_windows else ""
    if userprofile:
        return Path(userprofile)
    try:
        return Path.home()
    except RuntimeError:
        return None


def _actionlint_candidates(*, is_windows: bool) -> list[Path]:
    """Return candidate paths for actionlint under GOPATH/bin and ~/go/bin."""
    bin_name = "actionlint.exe" if is_windows else "actionlint"
    candidates: list[Path] = []
    gopath = os.environ.get("GOPATH")
    if gopath:
        sep = ";" if is_windows else ":"
        for raw_entry in gopath.split(sep):
            entry = raw_entry.strip()
            if entry:
                candidates.append(Path(entry) / "bin" / bin_name)

    home_dir = _home_dir(is_windows=is_windows)
    if home_dir is not None:
        candidates.append(home_dir / "go" / "bin" / bin_name)
    return candidates


def _mise_shims_candidates(*, is_windows: bool) -> list[Path]:
    """Return candidate mise shims directories for locating Node.js."""
    candidates: list[Path] = []
    mise_data_dir = (os.environ.get("MISE_DATA_DIR") or "").strip()
    if mise_data_dir:
        candidates.append(Path(mise_data_dir) / "shims")

    home_dir = _home_dir(is_windows=is_windows)
    if is_windows:
        local_app_data = (os.environ.get("LOCALAPPDATA") or "").strip()
        if local_app_data:
            candidates.append(Path(local_app_data) / "mise" / "shims")
        if home_dir is not None:
            candidates.append(home_dir / "AppData" / "Local" / "mise" / "shims")
    else:
        xdg_data_home = (os.environ.get("XDG_DATA_HOME") or "").strip()
        if xdg_data_home:
            candidates.append(Path(xdg_data_home) / "mise" / "shims")
        if home_dir is not None:
            candidates.append(home_dir / ".local" / "share" / "mise" / "shims")
    return candidates


def _find_node_extra_path(*, is_windows: bool) -> tuple[bool, str | None]:
    """Check if node is available on PATH or in mise shims.

    Returns (is_available, extra_path_dir). When node is already on PATH,
    returns (True, None). When found only under mise shims, returns
    (True, str(shims_dir)) so callers can prepend it to subprocess PATH.
    """
    if shutil.which("node") is not None:
        return True, None
    node_bin = "node.exe" if is_windows else "node"
    for shims_dir in _mise_shims_candidates(is_windows=is_windows):
        if _is_executable(shims_dir / node_bin, is_windows=is_windows):
            return True, str(shims_dir)
    return False, None


def _local_candidates(binary: str, repo_root: Path, *, is_windows: bool) -> list[Path]:
    """Return repo-local / tool-dir candidates for a linter binary."""
    if binary in _NODE_TOOLS:
        bin_name = f"{binary}.cmd" if is_windows else binary
        return [repo_root / "node_modules" / ".bin" / bin_name]
    if binary in {"ruff", "pyright"}:
        if is_windows:
            return [repo_root / ".venv" / "Scripts" / f"{binary}.exe"]
        return [repo_root / ".venv" / "bin" / binary]
    if binary == "actionlint":
        return _actionlint_candidates(is_windows=is_windows)
    return []


def _resolve_binary_with_path(
    binary: str,
    repo_root: Path,
    *,
    is_windows: bool | None = None,
) -> tuple[str | None, str | None]:
    """Resolve a linter binary and optional extra PATH dir (e.g. mise shims)."""
    if is_windows is None:
        is_windows = os.name == "nt"
    extra_path: str | None = None
    if binary in _NODE_TOOLS:
        node_available, extra_path = _find_node_extra_path(is_windows=is_windows)
        if not node_available:
            return None, None

    for candidate in _local_candidates(binary, repo_root, is_windows=is_windows):
        if _is_executable(candidate, is_windows=is_windows):
            return str(candidate), extra_path

    return shutil.which(binary), extra_path


def resolve_binary(
    binary: str,
    repo_root: Path,
    *,
    is_windows: bool | None = None,
) -> str | None:
    """Resolve a linter binary from repo-local tool dirs, GOPATH/bin, or PATH."""
    resolved, _ = _resolve_binary_with_path(binary, repo_root, is_windows=is_windows)
    return resolved


def _build_env(extra_path: str | None) -> dict[str, str] | None:
    """Return a subprocess environment with extra_path prepended to PATH, or None."""
    if not extra_path:
        return None
    env = os.environ.copy()
    current_path = env.get("PATH", "")
    env["PATH"] = f"{extra_path}{os.pathsep}{current_path}" if current_path else extra_path
    return env


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path,
    label: str,
    findings: list[tuple[str, str]],
    deadline: float,
    extra_path: str | None = None,
) -> None:
    """Run a command within the remaining time budget and record lint findings."""
    if cmd and cmd[0].lower().endswith((".cmd", ".bat")) and any(ch in arg for arg in cmd[1:] for ch in _CMD_METACHARS):
        sys.stderr.write(f"[auto-lint] Skipping {label}: unsafe cmd.exe metacharacter in argument.\n")
        return

    remaining = deadline - time.monotonic()
    if remaining <= 0.5:
        sys.stderr.write(f"[auto-lint] Skipping {label}: total hook time budget exhausted.\n")
        return

    timeout = min(SUBPROCESS_TIMEOUT_SECS, remaining)
    try:
        res = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=_build_env(extra_path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        sys.stderr.write(f"[auto-lint] Timed out running {label} after {timeout:.1f}s.\n")
        return
    except OSError as exc:
        sys.stderr.write(f"[auto-lint] Failed to run {label}: {exc}\n")
        return

    if res.returncode == 127:
        sys.stderr.write(f"[auto-lint] Command or interpreter not found while running {label} (exit 127); skipping.\n")
        return

    if res.returncode != 0:
        combined = "\n".join(part.strip() for part in (res.stdout, res.stderr) if part.strip())
        if not combined:
            combined = f"Exited with status {res.returncode}"
        findings.append((label, combined))


def run_optional_cmd(
    binary: str,
    args: list[str],
    *,
    cwd: Path,
    label: str,
    findings: list[tuple[str, str]],
    skipped: list[str],
    deadline: float,
) -> None:
    """Run an optional external linter if installed; otherwise log a setup hint."""
    resolved, extra_path = _resolve_binary_with_path(binary, cwd)
    if resolved is None:
        if binary not in skipped:
            skipped.append(binary)
            hint = INSTALL_HINTS.get(binary, f"Install '{binary}' (see DEVELOPMENT.md)")
            sys.stderr.write(f"[auto-lint] Optional linter '{binary}' not found; skipping {label}. Setup: {hint}.\n")
        return
    if extra_path:
        run_cmd([resolved, *args], cwd=cwd, label=label, findings=findings, deadline=deadline, extra_path=extra_path)
    else:
        run_cmd([resolved, *args], cwd=cwd, label=label, findings=findings, deadline=deadline)


def check_py_compile(target: Path, findings: list[tuple[str, str]]) -> None:
    """Syntax-check a Python file without leaving __pycache__ in the repository."""
    try:
        with tempfile.TemporaryDirectory(prefix="agy-auto-lint-") as tmpdir:
            cfile = str(Path(tmpdir) / "check.pyc")
            py_compile.compile(str(target), cfile=cfile, doraise=True)
    except py_compile.PyCompileError as exc:
        findings.append(("py_compile", str(exc).strip()))


def check_python_file(
    target: Path,
    *,
    repo_root: Path,
    findings: list[tuple[str, str]],
    skipped: list[str],
    deadline: float,
) -> None:
    """Run built-in py_compile plus optional ruff check, ruff format, and pyright."""
    check_py_compile(target, findings)
    run_optional_cmd(
        "ruff",
        ["check", str(target)],
        cwd=repo_root,
        label="ruff",
        findings=findings,
        skipped=skipped,
        deadline=deadline,
    )
    run_optional_cmd(
        "ruff",
        ["format", "--check", "--diff", str(target)],
        cwd=repo_root,
        label="ruff format",
        findings=findings,
        skipped=skipped,
        deadline=deadline,
    )
    run_optional_cmd(
        "pyright",
        [str(target)],
        cwd=repo_root,
        label="pyright",
        findings=findings,
        skipped=skipped,
        deadline=deadline,
    )


def check_markdown_file(
    target: Path,
    *,
    repo_root: Path,
    findings: list[tuple[str, str]],
    skipped: list[str],
    deadline: float,
) -> None:
    """Run optional markdownlint-cli2 and textlint checks on a Markdown file."""
    run_optional_cmd(
        "markdownlint-cli2",
        [str(target)],
        cwd=repo_root,
        label="markdownlint-cli2",
        findings=findings,
        skipped=skipped,
        deadline=deadline,
    )
    run_optional_cmd(
        "textlint",
        [str(target)],
        cwd=repo_root,
        label="textlint",
        findings=findings,
        skipped=skipped,
        deadline=deadline,
    )


def _is_repo_markdown_target(rel_parts: tuple[str, ...], suffix: str) -> bool:
    """Return True if a non-skill file is a tracked repository Markdown lint target."""
    if suffix != ".md":
        return False
    if len(rel_parts) == 1:
        return True
    return rel_parts[0] in {".agents", ".github"}


def check_json_file(
    target: Path,
    *,
    required_non_empty_keys: tuple[str, ...] = (),
    findings: list[tuple[str, str]],
) -> None:
    """Validate JSON syntax and optional required non-empty top-level keys."""
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        findings.append(("json", f"{target.name}: {exc}"))
        return

    if required_non_empty_keys:
        if not isinstance(data, dict):
            findings.append(("json", f"{target.name}: top-level value must be a JSON object"))
            return
        missing = [k for k in required_non_empty_keys if not data.get(k)]
        if missing:
            findings.append(("json", f"{target.name}: missing or empty required field(s): {', '.join(missing)}"))


def resolve_target(raw_path: str, payload: dict[str, object], repo_root: Path) -> Path | None:
    """Resolve an edited file path and confirm it is an existing file inside repo_root."""
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        base = payload.get("cwd")
        base_dir = Path(base) if isinstance(base, str) and base else repo_root
        candidate = base_dir / candidate

    try:
        resolved = candidate.resolve()
    except OSError:
        return None

    if not resolved.is_file():
        return None

    try:
        resolved.relative_to(repo_root)
    except ValueError:
        return None

    return resolved


def find_skill_dir(rel_parts: tuple[str, ...], repo_root: Path) -> tuple[Path | None, bool]:
    """Return (skill_dir, is_public_skill) if rel_parts is inside skills/ or .agents/skills/."""
    if len(rel_parts) >= 3 and rel_parts[0] == "skills":
        return repo_root / "skills" / rel_parts[1], True
    if len(rel_parts) >= 4 and rel_parts[0] == ".agents" and rel_parts[1] == "skills":
        return repo_root / ".agents" / "skills" / rel_parts[2], False
    return None, False


def _parse_hook_request() -> tuple[str, str, dict[str, object]] | None:
    """Read and validate hook stdin JSON; return (tool_name, raw_path, payload) or None."""
    if isinstance(sys.stdin, io.TextIOWrapper):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    raw_stdin = sys.stdin.read()
    if not raw_stdin.strip():
        return None

    try:
        payload = json.loads(raw_stdin)
    except json.JSONDecodeError:
        return None

    # Never overwrite the tool result when the tool call itself failed.
    if not isinstance(payload, dict) or payload.get("error"):
        return None

    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return None

    args = tool_call.get("args")
    if not isinstance(args, dict):
        return None

    raw_path = args.get("Path") or args.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None

    tool_name = str(tool_call.get("name") or "file edit")
    return tool_name, raw_path.strip(), payload


def _lint_skill_file(
    target: Path,
    skill_dir: Path,
    *,
    is_public_skill: bool,
    repo_root: Path,
    findings: list[tuple[str, str]],
    skipped: list[str],
    deadline: float,
) -> None:
    """Run skill-scoped linters for a file inside skills/ or .agents/skills/."""
    checker = repo_root / "skills" / "effective-skills" / "scripts" / "check_skill.py"
    if checker.is_file():
        run_cmd(
            [
                sys.executable,
                str(checker),
                str(skill_dir),
                "--target",
                "antigravity",
                "--min-severity",
                "medium",
            ],
            cwd=repo_root,
            label="check_skill.py",
            findings=findings,
            deadline=deadline,
        )

    suffix = target.suffix.lower()
    if suffix == ".py":
        check_python_file(target, repo_root=repo_root, findings=findings, skipped=skipped, deadline=deadline)
    elif suffix == ".md":
        check_markdown_file(target, repo_root=repo_root, findings=findings, skipped=skipped, deadline=deadline)
    elif suffix == ".sh":
        run_optional_cmd(
            "shellcheck",
            [str(target)],
            cwd=repo_root,
            label="shellcheck",
            findings=findings,
            skipped=skipped,
            deadline=deadline,
        )

    if is_public_skill and target.name == "SKILL.md":
        run_optional_cmd(
            "agy",
            ["plugin", "validate", "--strict"],
            cwd=repo_root,
            label="agy plugin validate --strict",
            findings=findings,
            skipped=skipped,
            deadline=deadline,
        )


def _lint_hook_file(
    target: Path,
    *,
    repo_root: Path,
    findings: list[tuple[str, str]],
    skipped: list[str],
    deadline: float,
) -> None:
    """Lint files under .agents/hooks/."""
    suffix = target.suffix.lower()
    if suffix == ".py":
        check_python_file(target, repo_root=repo_root, findings=findings, skipped=skipped, deadline=deadline)
    elif suffix == ".md":
        check_markdown_file(target, repo_root=repo_root, findings=findings, skipped=skipped, deadline=deadline)
    elif suffix == ".sh":
        run_optional_cmd(
            "shellcheck",
            [str(target)],
            cwd=repo_root,
            label="shellcheck",
            findings=findings,
            skipped=skipped,
            deadline=deadline,
        )


def _dispatch_checks(
    target: Path,
    rel_path: Path,
    *,
    repo_root: Path,
    findings: list[tuple[str, str]],
    skipped: list[str],
    deadline: float,
) -> None:
    """Dispatch target-specific linters for repo files."""
    rel_posix = rel_path.as_posix()
    rel_parts = rel_path.parts
    suffix = target.suffix.lower()

    skill_dir, is_public_skill = find_skill_dir(rel_parts, repo_root)
    if skill_dir is not None:
        _lint_skill_file(
            target,
            skill_dir,
            is_public_skill=is_public_skill,
            repo_root=repo_root,
            findings=findings,
            skipped=skipped,
            deadline=deadline,
        )
        return

    if rel_posix == "plugin.json":
        check_json_file(target, required_non_empty_keys=("name", "version"), findings=findings)
        run_optional_cmd(
            "agy",
            ["plugin", "validate", "--strict"],
            cwd=repo_root,
            label="agy plugin validate --strict",
            findings=findings,
            skipped=skipped,
            deadline=deadline,
        )
        return

    if rel_posix == ".agents/hooks.json":
        check_json_file(target, findings=findings)
        return

    if len(rel_parts) >= 3 and rel_parts[0] == ".agents" and rel_parts[1] == "hooks":
        _lint_hook_file(target, repo_root=repo_root, findings=findings, skipped=skipped, deadline=deadline)
        return

    if len(rel_parts) >= 2 and rel_parts[0] == "tests" and suffix == ".py":
        check_python_file(target, repo_root=repo_root, findings=findings, skipped=skipped, deadline=deadline)
        return

    if (
        len(rel_parts) >= 3
        and rel_parts[0] == ".github"
        and rel_parts[1] == "workflows"
        and suffix in {".yml", ".yaml"}
    ):
        run_optional_cmd(
            "actionlint",
            [str(target)],
            cwd=repo_root,
            label="actionlint",
            findings=findings,
            skipped=skipped,
            deadline=deadline,
        )
        return

    if _is_repo_markdown_target(rel_parts, suffix):
        check_markdown_file(target, repo_root=repo_root, findings=findings, skipped=skipped, deadline=deadline)


def _format_findings_message(
    rel_posix: str,
    tool_name: str,
    findings: list[tuple[str, str]],
    skipped: list[str],
) -> str:
    """Format lint findings into the overwriteResult message."""
    sections = [f"Saved {rel_posix} via {tool_name}, but auto-lint reported issues:"]
    for label, output in findings:
        sections.append(f"[{label}]\n{output}")

    if skipped:
        sections.append(
            f"(Skipped optional linter(s) not installed: {', '.join(skipped)} — see DEVELOPMENT.md for setup.)"
        )

    sections.append("Please review and fix the reported issues above.")
    message = "\n\n".join(sections)
    if len(message) > MAX_OUTPUT_CHARS:
        message = message[:MAX_OUTPUT_CHARS] + "\n... (output truncated)"
    return message


def main() -> int:
    parsed = _parse_hook_request()
    if parsed is None:
        return emit({})

    tool_name, raw_path, payload = parsed
    repo_root = Path(__file__).resolve().parents[2]
    target = resolve_target(raw_path, payload, repo_root)
    if target is None:
        return emit({})

    rel_path = target.relative_to(repo_root)
    findings: list[tuple[str, str]] = []
    skipped: list[str] = []
    deadline = time.monotonic() + TOTAL_BUDGET_SECS

    _dispatch_checks(
        target,
        rel_path,
        repo_root=repo_root,
        findings=findings,
        skipped=skipped,
        deadline=deadline,
    )
    if not findings:
        return emit({})

    message = _format_findings_message(rel_path.as_posix(), tool_name, findings, skipped)
    return emit({"overwriteResult": message})


if __name__ == "__main__":
    raise SystemExit(main())

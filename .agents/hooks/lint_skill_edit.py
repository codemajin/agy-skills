#!/usr/bin/env python3
"""Report local skill authoring diagnostics after a successful Antigravity edit."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def edited_skill_file(event: dict, root: Path) -> tuple[Path, Path] | None:
    call = event.get("toolCall")
    if event.get("error") or not isinstance(call, dict) or call.get("name") not in {"write_file", "edit_file"}:
        return None
    args = call.get("args")
    raw = args.get("Path") if isinstance(args, dict) else None
    if not isinstance(raw, str) or not raw or "\0" in raw:
        return None

    cwd = event.get("cwd")
    parent = Path(cwd) if isinstance(cwd, str) and Path(cwd).is_absolute() else root
    candidate = parent / raw
    path = Path(os.path.abspath(candidate))
    for scope in (root / "skills", root / ".agents" / "skills"):
        if not path.is_relative_to(scope):
            continue
        relative = path.relative_to(scope)
        if len(relative.parts) < 2:
            return None
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError):
            return None
        if resolved != path or not resolved.is_file():
            return None
        return resolved, Path(*relative.parts[1:])
    return None


def run_check(args: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=4, check=False)


def lint_skill(path: Path, root: Path) -> list[str]:
    name = path.relative_to(root).as_posix()
    checker = root / "skills/effective-skills/scripts/check_skill.py"
    notes = []
    try:
        check = run_check(
            [sys.executable, str(checker), str(path), "--target", "antigravity", "--min-severity", "medium", "--format", "json"],
            root,
        )
        for item in json.loads(check.stdout)["findings"]:
            notes.append(f"{item['id']} {path.parent.relative_to(root).as_posix()}/{item['file']}:{item['line']} {item['message']}")
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        notes.append("check_skill.py could not report results. Run the native skill check documented in README.md.")

    lintlang = shutil.which("lintlang")
    if not lintlang:
        notes.append("Optional strict SKILL.md check skipped. Install LintLang with uv tool install lintlang==0.10.0.")
        return notes
    strict_notes = []
    try:
        check = run_check([lintlang, "scan", str(path), "--patterns", "H1", "--fail-on", "fail", "--format", "json"], root)
        result = json.loads(check.stdout)[0]
        if result["input_error"]:
            strict_notes.append(f"LintLang {name}: {result['input_error']}")
        for item in result["structural_findings"]:
            strict_notes.append(f"LintLang {item['code']} {name}:{item['line']} {item['description']}")
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, IndexError):
        notes.append("LintLang could not report results. Run lintlang scan on the edited SKILL.md directly.")
    return strict_notes + notes


def lint_markdown(path: Path, root: Path) -> list[str]:
    rumdl = shutil.which("rumdl")
    if not rumdl:
        return ["Optional Markdown check skipped. Install rumdl with uv tool install rumdl==0.4.2."]
    try:
        check = run_check([rumdl, "check", "--config", str(root / ".agents/rumdl.toml"), str(path)], root)
    except (OSError, subprocess.TimeoutExpired):
        return ["rumdl could not run. Check that the binary is available on the hook's PATH."]
    if check.returncode:
        return (check.stdout or check.stderr or "rumdl could not report results.").strip().splitlines()
    return []


def response(event: dict, root: Path) -> dict[str, str]:
    result = event.get("result")
    if not isinstance(result, str):
        return {}
    edited = edited_skill_file(event, root)
    if edited is None:
        return {}
    path, relative = edited
    if relative.as_posix() == "SKILL.md":
        messages = lint_skill(path, root) + lint_markdown(path, root)
    elif path.suffix.lower() == ".md":
        messages = lint_markdown(path, root)
    elif relative.parts[0] == "scripts" and path.suffix == ".py":
        try:
            compile(path.read_bytes(), path.relative_to(root).as_posix(), "exec", dont_inherit=True)
            return {}
        except SyntaxError as exc:
            messages = [f"{path.relative_to(root).as_posix()}:{exc.lineno}: {exc.msg}"]
        except (OSError, ValueError):
            messages = [f"Could not check syntax for {path.relative_to(root).as_posix()}."]
    else:
        return {}
    if not messages:
        return {}
    report = "\n".join(messages[:12])
    if len(messages) > 12:
        report += "\nRun the linter directly for the remaining diagnostics."
    return {"overwriteResult": "\n\n".join(filter(None, (result, f"Skill authoring checks:\n{report}")))}


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (UnicodeError, ValueError):
        event = None
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(response(event, root) if isinstance(event, dict) else {}))


if __name__ == "__main__":
    main()

"""Shared helper functions for testing bundled Python scripts in skills/."""

import importlib.util
import itertools
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
_FRESH_COUNTER = itertools.count(1)


def skill_script_path(skill_name: str, script_name: str) -> Path:
    """Return the absolute path to a bundled script under skills/<skill_name>/scripts/."""
    path = SKILLS_DIR / skill_name / "scripts" / script_name
    if not path.is_file():
        raise FileNotFoundError(f"Bundled skill script not found: {path}")
    return path


def load_skill_module(skill_name: str, script_name: str, *, fresh: bool = False) -> ModuleType:
    """Load a bundled skill script by file path without mutating skills/.

    Modules are cached in ``sys.modules`` by default. Tests that mutate module
    attributes should use ``monkeypatch`` or pass ``fresh=True``.
    """
    script_path = skill_script_path(skill_name, script_name)
    mod_name = f"_agy_skill_{skill_name.replace('-', '_')}_{script_path.stem}"
    if not fresh:
        existing = sys.modules.get(mod_name)
        if existing is not None:
            return existing
    else:
        mod_name = f"{mod_name}_fresh_{next(_FRESH_COUNTER)}"

    spec = importlib.util.spec_from_file_location(mod_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not create module spec for {script_path}")

    module = importlib.util.module_from_spec(spec)
    # Register before exec_module so dataclasses/typing can resolve cls.__module__.
    sys.modules[mod_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(mod_name, None)
        raise
    return module


def run_skill_cli(
    skill_name: str,
    script_name: str,
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    stdin: str | None = None,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    """Run a bundled skill script as a subprocess with bytecode writing disabled."""
    script_path = skill_script_path(skill_name, script_name)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(script_path), *args],
        cwd=str(cwd) if cwd is not None else str(REPO_ROOT),
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
    )


def write_files(base: Path, files: Mapping[str, str]) -> Path:
    """Create a tree of UTF-8 text files under base and return base."""
    for rel, content in files.items():
        target = base / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return base

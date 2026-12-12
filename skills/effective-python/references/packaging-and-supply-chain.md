# Chapter 11: Packaging and Collaboration (Items 73–80)

Based on the PyPA Packaging User Guide, PyPI documentation, Astral (`uv`) docs, and Chapter 14 (Collaboration) of *Effective Python, 3rd Edition*.

## Contents
- Item 73: Define `build-system`, `requires-python`, and SPDX `license` in `pyproject.toml`
- Item 74: Use `dependency-groups` for dev deps and PEP 723 for standalone scripts
- Item 75: Use hashed lockfiles and release cooldowns
- Item 76: Verify package existence, maintenance, and audits before adding
- Item 77: Publish with Trusted Publishing; pin GitHub Actions by SHA
- Item 78: Define stable APIs with docstrings and `__all__`
- Item 79: Eliminate circular imports
- Item 80: Deprecate gradually with `warnings`

## Item 73: Define `build-system`, `requires-python`, and SPDX `license` (Book Item 119)
Templates: [../assets/pyproject/app.toml](../assets/pyproject/app.toml) (apps) and [../assets/pyproject/library.toml](../assets/pyproject/library.toml) (libraries).
```toml
[build-system]
requires = ["uv_build>=0.13,<0.14"]      # or hatchling>=1.27 / setuptools>=77.0.3
build-backend = "uv_build"

[project]
name = "mypkg"
version = "0.1.0"
requires-python = ">=3.12"               # Do not set an upper bound (e.g. <4)
license = "MIT"                          # SPDX expression (PEP 639)
license-files = ["LICENSE"]
dependencies = ["httpx>=0.28"]
```
- Always include `[build-system]` for installable packages. Use an SPDX license string plus `license-files`—table-style `license = {text = "MIT"}` / `{file = ...}` and `License ::` classifiers are deprecated (requires `hatchling>=1.27`, `setuptools>=77.0.3`, or `uv_build>=0.7.19`).
- In libraries, specify only lower bounds (`>=`) in `dependencies`; upper bounds break downstream dependency resolution. Pin exact versions via lockfiles in applications.
- Do not create new `setup.py` files.
- Source: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/

## Item 74: Use `dependency-groups` for Dev Deps and PEP 723 for Standalone Scripts
- Put test, lint, and type-check tools in `[dependency-groups]` (PEP 735)—they are not published as package metadata. Reserve `[project.optional-dependencies]` (extras) for user-facing optional features.
```bash
uv add --dev pytest mypy         # dev group
uv add --group docs mkdocs       # named group
uv sync --locked --no-dev        # production image
```
- For single-file scripts, declare inline metadata using PEP 723:
```python
#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.28"]
# [tool.uv]
# exclude-newer = "7d"
# ///
```
  Lock standalone scripts with `uv lock --script tool.py` (creates `tool.py.lock`).
- Sources: https://docs.astral.sh/uv/concepts/projects/dependencies/, https://docs.astral.sh/uv/guides/scripts/

## Item 75: Use Hashed Lockfiles and Release Cooldowns
- Install applications, CI, and production environments from lockfiles (`uv.lock`, `poetry.lock`, `pylock.toml`, or `pip-compile --generate-hashes`). Because PyPI allows uploading additional files to an existing release for up to 14 days, pin hashes—not just version numbers (`uv.lock` includes hashes).
- In CI, run `uv sync --locked` (or set `UV_LOCKED=1`) so stale lockfiles fail the build.
- Configure a release cooldown to avoid brand-new compromised releases until the community flags and yanks them:
```toml
[tool.uv]
exclude-newer = "3d"
no-build = true                 # Disallow sdist builds (arbitrary code execution); exempt specific packages with no-binary-package if needed
```
  For Dependabot use `cooldown: {default-days: 3}`; for Renovate use `security:minimumReleaseAgePypi`.
- Source: https://astral.sh/blog/securing-from-supply-chain-attacks

## Item 76: Verify Package Existence, Maintenance, and Audits Before Adding (Book Item 116)
1. Check whether the standard library already solves it (`tomllib`, `zoneinfo`, `pathlib`, `concurrent.futures`, `sqlite3`).
2. Verify exact spelling on PyPI (guard against typosquatting and hallucinated package names), checking release recency, maintainers, downloads, and license.
3. Add with `uv add <pkg>` and inspect the lockfile diff.
4. Audit known vulnerabilities: `uvx pip-audit` (against requirements or environment). `uv audit` is in preview as of 2026-11 (check flags via `uv audit --help`).
- Source: https://astral.sh/blog/uv-audit

## Item 77: Publish via Trusted Publishing; Pin GitHub Actions by SHA
- Publish to PyPI using Trusted Publishing (OIDC) instead of long-lived API tokens. Tokens are project-scoped and expire in 15 minutes, and uploads automatically gain PEP 740 attestations linking artifacts to the CI workflow:
```yaml
jobs:
  publish:
    runs-on: ubuntu-latest
    environment: pypi                  # Require manual approval on this environment
    permissions:
      id-token: write
      contents: read
    steps:
      - uses: actions/checkout@<40-char-SHA>  # e.g., v5 in comment
      - uses: astral-sh/setup-uv@<40-char-SHA>
      - run: uv build
      - run: uv publish                # or pypa/gh-action-pypi-publish
```
- Pin GitHub Actions to full 40-character commit SHAs (mutable tags can be moved) and keep them updated with Dependabot or Renovate. Audit workflows with `zizmor` (catches risky triggers like `pull_request_target`).
- Never execute publishing steps unless explicitly instructed by the user (see Safety Gate in `SKILL.md`).
- Sources: https://docs.pypi.org/trusted-publishers/, https://docs.pypi.org/attestations/, https://astral.sh/blog/securing-from-supply-chain-attacks

## Item 78: Define Stable APIs with Docstrings and `__all__` (Book Items 118, 119)
- Write docstrings on public modules, classes, and functions: one-line summary followed by parameters, return values, and raised exceptions (match existing Google / NumPy / reST style).
- Re-export public symbols in `__init__.py` and declare `__all__`. Prefix internal modules with `_` (e.g., `_internal.py`).
- Libraries exporting type hints must ship `py.typed`.

## Item 79: Eliminate Circular Imports (Book Item 122)
- When two modules import each other, extract shared definitions into a third module so dependencies stay acyclic and unidirectional.
- Guard imports used solely for type annotations with `if TYPE_CHECKING:` (on 3.14+, deferred annotation evaluation means annotation-only names are not needed at runtime).
- Treat function-local imports as a last resort.

## Item 80: Deprecate Gradually with `warnings` (Book Item 123)
```python
def old_name(*args, **kwargs):
    warnings.warn("old_name is deprecated; use new_name", DeprecationWarning, stacklevel=2)
    return new_name(*args, **kwargs)
```
- When changing a public API, warn for at least one release cycle, document it in `CHANGELOG`, and remove it in the next major release. On Python 3.13+, decorate with `@warnings.deprecated("...")` so type checkers also flag usage.
- Pass `stacklevel=2` so the warning points to the caller's line. Consumers catch deprecations early by treating warnings as errors in tests (Item 71).

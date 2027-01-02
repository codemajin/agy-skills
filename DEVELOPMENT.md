# Development Setup

This guide explains how to set up a consistent, OS-independent local development and linting environment for `agy-skills`.

Toolchains are split cleanly by ecosystem:

- **`mise`** (`mise.toml`) — manages **Node.js** (for `markdownlint-cli2` and `textlint`) and **Go** (for `actionlint`).
- **`uv`** (`pyproject.toml`) — manages the **Python** virtual environment (`.venv/`) with `ruff` and `pyright`.
- **`shellcheck`** — checks shell scripts (`*.sh`).

Built-in checks (`check_skill.py`, `py_compile`, and JSON validation) require only Python 3.14+ (standard library). Optional linters are picked up automatically by the Antigravity `PostToolUse` hook (`.agents/hooks/auto_lint.py`) once installed.

## Prerequisites

Install the following base tools once on your machine:

- [mise](https://mise.jdx.dev/) — runtime version manager for Node.js and Go
- [uv](https://docs.astral.sh/uv/) — Python environment and dependency manager
- [ShellCheck](https://www.shellcheck.net/) — static analysis for shell scripts
- [Antigravity CLI (`agy`)](https://github.com/codemajin/agy-skills#installation) — for `agy plugin validate --strict`

## Setup Steps

Run all commands from the repository root:

### 1. Install Node.js and Go via `mise`

```bash
mise install
```

This installs the Node.js and Go versions declared in `mise.toml`.

### 2. Install Markdown and English Prose Linters (`npm`)

```bash
npm install
```

This installs the following dev tools into `node_modules/.bin/`:

- `markdownlint-cli2` — Markdown structure/style linter (configured in `.markdownlint-cli2.jsonc`)
- `textlint` with `textlint-rule-common-misspellings` and `textlint-rule-write-good` — English spelling and prose checker (configured in `.textlintrc.json`)

### 3. Install `actionlint` (Go)

```bash
go install github.com/rhysd/actionlint/cmd/actionlint@latest
```

Ensure `$(go env GOPATH)/bin` (typically `~/go/bin` on POSIX or `%USERPROFILE%\go\bin` on Windows) is on your `PATH`. The auto-lint hook also checks `~/go/bin/actionlint` (or `%USERPROFILE%\go\bin\actionlint.exe` on Windows) automatically.

### 4. Install Python Linter and Type Checker (`uv`)

```bash
uv sync
```

This creates `.venv/` from `pyproject.toml` and installs:

- `ruff` — fast Python linter and formatter
- `pyright` — static type checker for Python scripts
- `pytest` (`pytest-mock`, `pytest-cov`) — unit and CLI test runner for `.agents/hooks/tests/` and `tests/`

## Supply-Chain Cooldown Policy

To reduce exposure to freshly compromised package releases, both `npm` and `uv` enforce a **7-day minimum release age** by default:

- **npm** (`.npmrc` + `package.json`): sets `min-release-age=7` (requires `npm >= 11.10.0`, enforced via `engine-strict=true`) and `ignore-scripts=true` to block install-time lifecycle scripts. Verify with `npm config get before`.
- **uv** (`pyproject.toml`): sets `[tool.uv] exclude-newer = "7 days"` so `uv sync` / `uv lock` ignores PyPI distributions published within the last 7 days.

## Auto-Lint Lifecycle Hook

`.agents/hooks.json` registers `.agents/hooks/auto_lint.py` on `PostToolUse` (`write_file|edit_file`).

- **Check-only mode**: The hook never mutates edited files in place. Instead, it runs checks (`ruff check`, `ruff format --check --diff`, `pyright`, `markdownlint-cli2`, `textlint`, `check_skill.py`, `shellcheck`, `actionlint`, `agy plugin validate --strict`) and returns any diagnostics to the agent via `overwriteResult`.
- **Coverage**: Python checks cover `skills/**/*.py`, `.agents/skills/**/*.py`, `.agents/hooks/**/*.py`, and `tests/**/*.py`. Markdown and prose checks cover `skills/**/*.md`, `.agents/skills/**/*.md`, root `*.md` docs (`README.md`, `DEVELOPMENT.md`, `SECURITY.md`), `.agents/**/*.md`, and `.github/**/*.md`.
- **Tool resolution**: Repo-local binaries under `node_modules/.bin/` (`.cmd` on Windows), `.venv/bin/` (`.venv/Scripts/*.exe` on Windows), and `GOPATH/bin` (`%USERPROFILE%\go\bin\actionlint.exe` on Windows) are detected automatically without activating `.venv`. When `node` is managed by `mise` and not on the non-login shell `PATH`, the hook automatically checks `mise` shims (`$MISE_DATA_DIR/shims`, `$XDG_DATA_HOME/mise/shims`, `~/.local/share/mise/shims`, or `%LOCALAPPDATA%\mise\shims` on Windows) and prepends the directory to `PATH` for Node-based linters. For interactive shells, you can also add `mise` shims to `PATH` (or run `eval "$(mise activate ...)"`).
- `.agents/hooks.json` launches `hooks/auto_lint.py` via `python3 || python || py -3`, supporting both POSIX (`sh -c`) and Windows (`cmd /c`). On Windows, if the Microsoft Store `python3.exe` App Execution Alias intercepts `python3`, disable it in Windows Settings or ensure `python` / `py` is available on `PATH`.
- Any optional linter that is not yet installed degrades gracefully with a setup hint on `stderr` without blocking edits.

## Manual Verification Commands

```bash
# Validate the Antigravity plugin manifest and all bundled skills
agy plugin validate --strict

# Check an individual skill (include low-severity suggestions)
python3 skills/effective-skills/scripts/check_skill.py skills/<skill-name> --target antigravity

# Markdown and English prose checks (auto-fix Markdown formatting with lint:md:fix)
npm run lint:md
npm run lint:md:fix
npm run lint:text

# Python lint, format check, type check, and unit/CLI tests (both .agents/hooks/tests/ and tests/)
uv run ruff check .agents/hooks skills tests
uv run ruff format --check .agents/hooks skills tests
uv run pyright
uv run pytest -v

# GitHub Actions workflow check
actionlint .github/workflows/*.yml
```

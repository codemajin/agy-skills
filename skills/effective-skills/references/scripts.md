# Chapter 6: Scripts (Items 29–33)

## Item 29: Bundle Deterministic Logic Only

- **Bundle a script when:** the agent keeps rewriting the same boilerplate every run, output must be exact/repeatable, or manual implementation is error-prone.
- **Do not bundle a script when:** an existing CLI solves it in one command, or the logic should adapt freely to each request.
- High-performing skills frequently pair concise instructions with runnable scripts that have well-tuned defaults, rather than explaining algorithms in prose (arXiv 2602.12670, Appendix F.4).

## Item 30: Non-Interactive, `--help`, and Exit Codes

- Never use interactive prompts (`input()`, `read`, `inquirer`)—the agent's `run_command` shell cannot answer them and will hang until timeout. Accept inputs via CLI flags, environment variables, or stdin.
- Default side-effecting scripts to dry-run mode; require an explicit flag such as `--apply`, `--send`, or `--force` to execute mutations.
- Use distinct exit codes documented in `--help`, and make scripts idempotent so re-running after a partial failure is safe.
- Write actionable error messages stating what failed, what was expected, and how to fix it:
```text
Error: --env is required. Options: staging, production.
Usage: deploy.py --env staging --tag v1.2.3
```

## Item 31: Structured, Bounded Output

- Write structured data (e.g., JSON) to `stdout` and progress/warnings to `stderr`.
- All command output enters the context window and gets truncated if too large. Default to a concise summary and offer `--offset`, `--limit`, or `--output <file>` for full details.

## Item 32: Declare and Pin Dependencies

For Python scripts, declare inline PEP 723 metadata so they run reproducibly with `uv run`:

```python
# /// script
# requires-python = ">=3.12"
# dependencies = ["beautifulsoup4>=4.12,<5"]
# ///
```

- Pin versions on one-off package runners (e.g., `uvx ruff@0.8.0`, `npx prettier@3.4.2`). Unpinned runners break reproducibility and expose users to supply-chain attacks if a newer release is compromised.
- Document required runtimes or tools in `SKILL.md` (or `compatibility` for portable skills). Avoid requiring global package installs in the user's environment.
- Explain non-obvious constants with inline comments (`TIMEOUT = 30  # typical response is <10s`).

## Item 33: Clarify Paths and Run vs. Read

- Distinguish clearly between **"Run `scripts/x.py`"** (only its output enters context) and **"Read `scripts/x.py`"** (the entire source enters context).
- Write paths relative to the skill root using forward slashes (`/`). Because `run_command` executes in the workspace directory (not the skill directory), instruct the agent to resolve the script path relative to the `SKILL.md` location shown in the skills list (e.g., `python3 <skill-dir>/scripts/x.py`).
- Do not use `${CLAUDE_SKILL_DIR}` in Antigravity-only skills—Antigravity does not expand it.
- When referencing MCP tools, note that Antigravity invokes lazy-loaded MCP tools via `call_mcp_tool` and eager tools via `mcp_<server>_<tool>` (whereas Claude Code uses `mcp__<server>__<tool>`).

Sources:
- https://agentskills.io/skill-creation/using-scripts
- https://antigravity.google/docs/skills/

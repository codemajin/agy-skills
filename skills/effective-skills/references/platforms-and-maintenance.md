# Chapter 10: Cross-Platform Distribution and Maintenance (Items 47–48)

Numbers and platform behaviors in this chapter were verified on 2026-12-12. Re-check primary sources before making high-stakes decisions.

## Item 47: Account for Platform Differences

| Feature | **Antigravity CLI** (Primary) | Agent Skills Spec (`agentskills.io`) | Claude Code | claude.ai / Claude API | Codex |
|---|---|---|---|---|---|
| Required frontmatter | `name`, `description` (`name` may fall back to folder name, but include both) | `name`, `description` | None (`description` recommended) | `name`, `description` | `name`, `description` |
| Extra frontmatter keys | Not supported (use `name` and `description` only) | 6 spec keys (`license`, `compatibility`, `metadata`, `allowed-tools`) | Proprietary extensions supported; unknown keys ignored | **Rejected on upload** | Separate config in `agents/openai.yaml` |
| Discovery paths | `.agents/skills/`, `~/.gemini/config/skills/`, `<plugin>/skills/` | Convention: `.agents/skills/` | `.claude/skills/`, `~/.claude/skills/`, plugin | Uploaded individually (API < 30 MB total) | `.agents/skills/`, `~/.agents/skills/` |
| Disable auto-trigger | Not available via frontmatter | — | `disable-model-invocation: true` | — | `policy.allow_implicit_invocation: false` |
| Argument substitution | Not supported (use natural language) | — | `$ARGUMENTS`, `$0`, `$1`, `${CLAUDE_SKILL_DIR}` | Not expanded | — |
| Reload command | `/skills reload` | — | `/reload-skills` | Re-upload | — |
| Network access | Host environment (sandboxed by default in `run_command`) | Document in `compatibility` | Host environment | No network in API; configurable in claude.ai | Environment-dependent |

### Key Portability Rules

- **Antigravity-native skills:** Keep frontmatter strictly to `name` and `description`. Do not rely on Claude Code extensions (`allowed-tools`, `disallowed-tools`, `disable-model-invocation`, `user-invocable`, `when_to_use`, `argument-hint`, `arguments`, `model`, `effort`, `context`, `agent`, `background`, `hooks`, `paths`, `shell`), `$ARGUMENTS`, `${CLAUDE_SKILL_DIR}`, or `!`cmd`` dynamic injection.
- **Cross-platform (portable) skills:** Stick to the 6 Agent Skills spec keys (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`) only when targeting non-Antigravity hosts; store custom info under `metadata`. If Antigravity CLI is the primary target, prefer `name` and `description` only and document prerequisites in `SKILL.md`.
- **Dual-compatible plugin repos:** A single repository can support both Antigravity CLI (`plugin.json`, `mcp_config.json`, `hooks.json`, `rules/`, `skills/`) and Claude Code (`.claude-plugin/plugin.json`, `.mcp.json`). Antigravity ignores `.claude-plugin/` and `.mcp.json` (with warnings from `agy plugin validate`).
- **Frontmatter syntax:** Always place `---` on line 1. If YAML fails to parse, the skill may fail to register for automatic triggering. Quote values containing a colon followed by a space (`:` + space) or use a block scalar (`>`).
- **Tool name mapping:** When porting instructions from Claude Code to Antigravity CLI, update tool names: `Read`/`Glob`/`Grep` -> `read_file`, `Edit`/`MultiEdit` -> `edit_file`, `Write` -> `write_file`, `Bash` -> `run_command` / `manage_task`, `WebSearch`/`WebFetch` -> `search_web`, `Agent` -> `invoke_subagent`, `AskUserQuestion` -> `ask_question`.
- **Single source of truth:** Keep skills in Git rather than relying on cross-surface auto-sync.

### Validation Commands

```bash
# Primary static check (default target: antigravity)
python3 <effective-skills-dir>/scripts/check_skill.py <skill-or-skills-dir>
python3 <effective-skills-dir>/scripts/check_skill.py <skill-or-skills-dir> --target portable

# Antigravity plugin manifest & structure check (secondary)
agy plugin validate <plugin-dir> --strict
agy plugin validate <plugin-dir> --json
```

`agy plugin validate` validates plugin packaging and manifests, not skill instruction quality or security. Always pair it with `check_skill.py` and manual review.

### Distributing to Hosted Surfaces (claude.ai / Claude API)

- Zip a single skill directory without backups or eval output directories.
- Local repos, `git`, and `gh` are typically unavailable—add a fallback ("if unavailable, ask the user to paste the list") and note requirements.
- Verify no internal URLs or tokens remain before uploading; flag any uncertain internal references as "needs decision" (and move secrets to environment variables).

## Item 48: Assign Owner, Version, and Review Cadence

- For shared or team skills, record purpose, owner, version, dependencies, and last evaluation date (in a registry or plugin manifest). Retire skills nobody uses.
- Pin versions in production APIs and plugin deployments so updates do not roll out silently; keep the previous version available for rollback.
- Re-run evals after model upgrades and prune outdated model-specific workarounds:

| Outdated Pattern | Why to Remove or Replace |
|---|---|
| Asking the model to print its internal reasoning / chain of thought | May be refused or degrade output; ask for a brief rationale or decision summary instead |
| Heavy hype words (`CRITICAL`, `MUST`, "when in doubt, always use") | Causes over-triggering and rigid behavior on modern models |
| Unconditional "always delegate to subagent" rules | Wastes latency and tokens on trivial lookups |
| "Don't overthink" / "think less" prose | Often ineffective; simplify the workflow instead |
| Unexplained prohibitions or stacked stop conditions | Stalls autonomous execution; remove if the original reason no longer applies |

Sources:
- https://antigravity.google/docs/skills/
- https://antigravity.google/docs/plugins/
- https://antigravity.google/docs/migration/claude-code/
- https://agentskills.io/specification
- https://code.claude.com/docs/en/skills
- https://learn.chatgpt.com/docs/build-skills

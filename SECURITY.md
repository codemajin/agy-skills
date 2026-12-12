# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in this repository (including in any bundled skill instructions, scripts, or templates), please **do not** open a public GitHub issue.

Instead, report it privately using GitHub's **Private Vulnerability Reporting**:

1. Go to the **Security** tab of `codemajin/agy-skills`.
2. Select **Advisories** -> **Report a vulnerability**.
3. Provide a clear description of the issue, affected files, and reproduction steps.

## Scope

This policy covers:
- `plugin.json` and plugin packaging
- Skill documentation (`skills/*/SKILL.md` and `skills/*/references/*`) — including prompt injection or unsafe command guidance
- Bundled helper scripts (`skills/*/scripts/*`) and templates (`skills/*/assets/*`)
- CI workflows (`.github/workflows/*`)

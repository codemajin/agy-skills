# Review Checklist

## Contents
- Severity Levels
- Checklist
- Interpreting `check_skill.py` Output
- Report Template

Cite each finding as `Item N` + Severity. Codes in parentheses are `check_skill.py` finding IDs.

## Severity Levels

| Severity | Criteria |
|---|---|
| **Critical** | Malicious instructions, data exfiltration, leaked secrets |
| **High** | Fails to load or trigger, hangs mid-run, allows dangerous actions without confirmation, exceeds single-read limit on `SKILL.md` |
| **Medium** | Trigger misfires, wasted tokens, unsupported platform features, misleading instructions |
| **Low** | Formatting, maintainability, minor style issues |

`check_skill.py` severities are defaults—adjust them based on target platform and context (e.g., security patterns documented inside an audit guide are benign; internal URLs left in a public skill are High).

## Checklist

**Spec & Discovery**
- [ ] Frontmatter parses cleanly and contains only keys supported by the target platform (`name` and `description` for Antigravity) (Items 6, 47 / SK001–010)
- [ ] `description` states both "what" and "when," front-loads key terms, names adjacent exclusions, and avoids hype words (Items 7–10 / SK011–013)
- [ ] For "will not trigger" reports, checked discovery path, `/skills reload`, and the 20,000-token listing budget (Item 34)

**Fit & Value**
- [ ] Skill is the right mechanism (not a hook or `AGENTS.md`/`GEMINI.md` rule) and does not overlap existing skills (Items 1, 4, 5)
- [ ] With/without difference is verified, or explicitly marked "unmeasured" (Items 2, 45)

**Structure & Instructions**
- [ ] `SKILL.md` stays within 500 lines / ~5,000 tokens (and well under Antigravity's 800-line / 45 KiB `read_file` cap), with critical rules near the top (Items 13, 36 / SK020)
- [ ] References are one hop deep, exist, and specify read conditions; >100-line references have a TOC (Items 14–16 / SK021–025)
- [ ] No generic filler; concrete facts and pitfalls are in `SKILL.md` (Items 17, 21, 35)
- [ ] One clear default, reasons stated, scope and lightweight path defined (Items 18–20, 23)
- [ ] Explicit user requests and project conventions override templates (Item 22)
- [ ] Completion criteria and verification loop included; confirmation gates narrowed (Items 25–28)
- [ ] No outdated model workarounds, dated prose, or unsupported `$ARGUMENTS` placeholders (Items 24, 47, 48 / SK030–033)

**Scripts**
- [ ] Non-interactive; side effects require explicit flags (Item 30 / SK040)
- [ ] Dependencies declared and pinned; run vs. read is explicit (Items 32, 33 / SK041)

**Security**
- [ ] No embedded secrets; least privilege respected (Items 39, 40 / SK060, SK066)
- [ ] No runtime remote instruction fetching; side effects guarded by confirmation/dry-run (Items 41, 42 / SK064, SK067, SK068)
- [ ] Third-party skills audited read-only across every file per `references/security.md` (Item 43 / SK061–074)

## Interpreting `check_skill.py` Output

- Findings are candidates, not automatic failures. Security documentation and static-analysis scripts naturally match patterns such as SK063, SK064, or SK070; verify in context and explain benign matches in your report.
- For your own skills, suppress verified benign matches via `--ignore 'SK064:references/security.md'`. Never suppress findings before reading the files during a third-party audit.
- Dated expressions isolated inside a `## Legacy` section are acceptable even if SK032 flags them.
- Estimated token counts are rough (ASCII chars / 4 + non-ASCII chars). Use them for before/after comparisons, not as exact tokenizer counts.

## Report Template

For small requests, include only the applicable sections.

```markdown
**Context**: Request type, target platform, target model
**Verdict**: (For audits: Do not install / Fix before installing / Safe to install)

| # | Location | Severity | Item | Finding & Evidence | Action (Fixed / Needs Decision / Report Only) |
|---|---|---|---|---|---|

**Size**: Body N -> M lines, ~N -> ~M est. tokens, description N -> M chars
**Preserved Concrete Facts**: ...
**Behavioral Changes / Needs Decision**: ...
**Audit Summary** (audits only): Safety verdict, install status (including if skipped due to collision), brief non-security limitations, remediation if already run, alternatives, content hash (omit Size and Preserved Concrete Facts rows)
**Checks**: `check_skill.py` (before -> after, rationale for remaining findings), `agy plugin validate` (if applicable), with/without eval
**Skipped / Unmeasured**: What was not run and why
```

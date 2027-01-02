# Reading Strategy and Workflow (Items 1–13, 45, 47)

## Contents
1. Purpose & Standards / 2. Preparation & Size / 3. Reading Strategy / 4. Size-Tier Playbooks / 5. Response SLA & Emergencies

## 1. Purpose and Standards
**Item 1: Favor approval on net improvement.** Ask whether merging the change clearly improves overall codebase health, not whether it is perfect. Do not approve changes that degrade codebase health except in true emergencies. If a feature itself is undesirable, decline it early with an alternative—even if the code is well written.

**Item 2: Shared understanding is an outcome.** Reviews are not only for bug hunting; they build shared team understanding. Code that is hard to read during review will be hard to read for future maintainers. Ask for clearer code rather than an explanation in a comment thread.

**Item 3: Ground feedback in facts, rules, and principles; label preferences as nits.** Priority order: facts and data → documented conventions → design principles → consistency with surrounding code. Anything outside these is personal preference: accept the author's choice or mark it as a `nit`. When multiple equivalent designs exist, the author decides.

**Item 4: State review scope explicitly.** If you only inspected part of the diff or a single perspective, say so. When a change touches domains outside your expertise (legal, cryptography, specialized business logic), state that a domain specialist should review it.

References: [The Standard of Code Review](https://google.github.io/eng-practices/review/reviewer/standard.html), [What to look for](https://google.github.io/eng-practices/review/reviewer/looking-for.html)

## 2. Preparation and Size
**Item 5: Do not dive in before stating the purpose in one sentence.** If you cannot extract "what and why" from the PR description, linked issue, or commits, ask before reading deeply. A one-sentence summary chained with multiple "and" clauses is a signal to suggest splitting the PR.

**Item 6: Chunk at 200–400 lines.** Human review effectiveness drops beyond 200–400 lines at a time, 500 lines per hour, or 60 minutes without a break (originally from a 2006 vendor study—treat as a practical guideline). LLM review accuracy also degrades sharply above ~150 lines. Split large diffs into logical units and run Step 3 per unit.

**Item 7: Scale depth to risk.** Review deeply when touching authentication/authorization, billing, data migrations, concurrency, public APIs, CI/CD, cryptography, or widely shared utilities. Skim when reviewing documentation, trusted automated codemods, or whole-file deletions (still search for dangling references).

**Item 8: Leave mechanical checks to automation.** Linting, type checking, formatting, and known-vulnerability scanning belong in CI. Read CI results when available, or suggest adding automation if missing. Do not spend manual review comments on mechanical style violations.

References: [SmartBear](https://smartbear.com/learn/code-review/best-practices-for-peer-code-review/), [Small CLs](https://google.github.io/eng-practices/review/developer/small-cls.html), [arXiv 2606.15689](https://arxiv.org/abs/2606.15689)

## 3. Reading Strategy
**Item 9: Evaluate necessity and design first.** Confirm whether the change is needed, lives in the right place, and should happen now. If there is a major design flaw, report it immediately because downstream code will be rewritten.

**Item 10: Read core and high-risk files first.** Reading in display order (usually alphabetical) causes missed defects in later files (some defect classes show a 64% drop in detection odds when placed last). Recommended order:
1. Agent configs and CI definitions (they can undermine all subsequent checks)
2. Core change files (files directly implementing the purpose—even small changes to billing or authz come first) and high-risk areas (auth, migrations)
3. Callers and callees of the core logic
4. Tests (reading tests first is also fine when clarifying intent)
5. Configuration, documentation, and dependencies

**Item 11: Read outside the diff.** Check every modified identifier across the repository:
```bash
git grep -n -w '<identifier>' <head>      # All references at head; no checkout needed
git show <head>:<path>                    # Full modified file
git log --oneline -5 <base> -- <path>     # Recent history; check for repeated fixes in the same area
```
Changes to return shapes, key names, exception types, defaults, nullability, units, ordering, or execution timing often slip past type checkers. Also consider dynamic references (string keys, templates, config files, SQL, external repositories).

**Item 12: Trace critical paths end-to-end.** Pick one critical path and trace `input → validation → transformation → storage/transmission → response`, testing each stage mentally against empty, zero, maximum, duplicate, failure, and unauthorized inputs.

**Item 13: Track per-file coverage.** Record every file as `Read`, `Skimmed`, or `Not read`. Re-check files read near the end of a long review when time allows.

References: [Navigating a CL](https://google.github.io/eng-practices/review/reviewer/navigate.html), [arXiv 2208.04259](https://arxiv.org/abs/2208.04259), [arXiv 2609.22610](https://arxiv.org/abs/2609.22610)

## 4. Size-Tier Playbooks (`scan_diff.py` Tiers)
| Tier | Review Lines | Approach |
|---|---|---|
| S | <= 100 | Read every line end-to-end |
| M | 101–400 | Read every line starting from core and high-risk files |
| L | 401–1000 | Split into logical units (feature, layer, commit), review each unit, then check cross-unit consistency; suggest splitting if feasible |
| XL | > 1000 | Report design and high-risk findings first and recommend splitting; if continuing, review by unit and explicitly list unread sections |

- File count also reflects size: 200 lines scattered across dozens of files behaves like one tier larger.
- Good split axes: separate refactoring from behavior changes, split by architectural layer, split vertically by feature, or land preparatory changes first as stacked PRs.
- Use `git diff -M --color-moved` to separate moved/renamed code from edits hidden inside moves.

## 5. Response SLA and Emergencies
**Item 45: Respond within one business day.** First response latency matters more than total time to approval. If you cannot finish the full review immediately, reply with when you will review it or share early design feedback. Do not break deep focus just to answer instantly.

**Item 47: Follow up after emergency reviews.** True emergencies include production outages, critical vulnerabilities, or binding contractual deadlines—not "we want to ship this week" or "it is Friday afternoon". During an emergency, focus strictly on three questions: Does it fix the incident? Does it avoid making things worse? Can it be rolled back? List every skipped check and schedule a post-incident follow-up review.

References: [Speed of Code Reviews](https://google.github.io/eng-practices/review/reviewer/speed.html), [Emergencies](https://google.github.io/eng-practices/review/emergencies.html)

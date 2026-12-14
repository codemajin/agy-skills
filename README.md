# agy-skills

A plugin repository providing practical Agent Skills for **Antigravity CLI**, covering software architecture, secure coding, testing, API design, skill authoring, and language/framework best practices.

## Installation

### Install as an Antigravity Plugin (Recommended)

Install directly from GitHub:

```bash
agy plugin install https://github.com/codemajin/agy-skills
```

Or install from a local clone:

```bash
git clone https://github.com/codemajin/agy-skills.git
agy plugin install ./agy-skills
```

Verify installation:

```bash
agy plugin list
```

### Usage

Skills are discovered automatically once the plugin is enabled. Antigravity loads a skill on demand based on your request, or you can invoke one explicitly with:

```text
/agy-skills:<skill-name>
```

To manage the plugin:

```bash
agy plugin disable agy-skills
agy plugin enable agy-skills
agy plugin uninstall agy-skills
```

## Included Skills (19)

### Architecture, Design & Quality
| Skill | Description |
| :--- | :--- |
| [`clean-architecture`](skills/clean-architecture/SKILL.md) | Dependency Rule, layer boundaries, component principles, packaging, and refactoring toward Clean Architecture |
| [`coding-principles`](skills/coding-principles/SKILL.md) | SOLID, YAGNI, KISS, DRY, Law of Demeter, composition over inheritance, and clean code design across OOP and systems languages |
| [`naming-rule`](skills/naming-rule/SKILL.md) | Language-idiomatic naming conventions, casing/acronyms, semantic patterns, and naming review across 11 languages |
| [`secure-coding`](skills/secure-coding/SKILL.md) | Defensive coding and security review covering injection, auth, crypto, secrets, frontend, LLM apps, supply chain, plus a static scanner |
| [`test-design`](skills/test-design/SKILL.md) | Systematic test design across unit, integration, contract, E2E, and non-functional testing levels |
| [`monkey-test`](skills/monkey-test/SKILL.md) | Exploratory and randomized fuzz/monkey testing for Web UIs, CLIs/APIs, Android, and desktop GUIs with safety guardrails |
| [`web-api-design`](skills/web-api-design/SKILL.md) | HTTP/REST API design, RFC 9457 Problem Details, pagination, idempotency, OpenAPI/Spectral, security, and evolution |

### Agent Skills & Tooling
| Skill | Description |
| :--- | :--- |
| [`effective-skills`](skills/effective-skills/SKILL.md) | Authoring, reviewing, optimizing, and auditing Antigravity CLI Agent Skills (48 items + `check_skill.py`) |
| [`colab-operator`](skills/colab-operator/SKILL.md) | Operating Google Colab GPU/TPU sessions, remote execution, file sync, and notebook export via the `colab` CLI |

### Backend, Data & Infrastructure
| Skill | Description |
| :--- | :--- |
| [`effective-python`](skills/effective-python/SKILL.md) | Modern Python idioms, typing, concurrency, error handling, packaging, security, and static checks (`check_py.py`) |
| [`effective-fastapi`](skills/effective-fastapi/SKILL.md) | FastAPI application architecture, Pydantic v2, async/DB patterns, DI, security, testing, app skeleton, and `check_fastapi.py` |
| [`effective-rust`](skills/effective-rust/SKILL.md) | Idiomatic Rust types, traits, ownership/borrowing concepts, dependencies, Cargo tooling, and ecosystem practices |
| [`effective-rdb`](skills/effective-rdb/SKILL.md) | Relational database schema modeling, keys/types, constraints, zero-downtime migrations, multitenancy, and DDL checks (`check_ddl.py`) |
| [`effective-sql`](skills/effective-sql/SKILL.md) | SQL query correctness, indexing, execution plans, transactions, safe data changes, security, and SQL checks (`check_sql.py`) |
| [`effective-terraform`](skills/effective-terraform/SKILL.md) | Terraform module design, state management, refactoring, testing, CI workflows, security, and module skeleton |

### Frontend & Web
| Skill | Description |
| :--- | :--- |
| [`effective-html`](skills/effective-html/SKILL.md) | Semantic HTML, accessibility (WCAG), forms, native UI elements, Baseline status, performance, security, and `check_html.py` |
| [`effective-typescript`](skills/effective-typescript/SKILL.md) | Strict `tsconfig`, type design, soundness, generics, runtime validation boundaries, tooling, and `check_ts.py` |
| [`effective-react`](skills/effective-react/SKILL.md) | React 19 & Next.js App Router patterns, Server/Client boundaries, Compiler, state/effects, security, and `check_react.py` |
| [`effective-vuejs`](skills/effective-vuejs/SKILL.md) | Vue 3 & Nuxt 3/4 reactivity, composables, SSR, data fetching, server security, testing, and `check_vue.py` |

## Development & Validation

Validate the plugin manifest and all bundled skills with Antigravity CLI:

```bash
agy plugin validate --strict
```

Run the bundled skill linter on individual skills:

```bash
python3 skills/effective-skills/scripts/check_skill.py skills/<skill-name>
```

### Edit-time skill checks

Antigravity CLI 1.5.22 or later runs the workspace hook after successful skill edits. The native validator needs Python 3.10 or later on the hook's PATH. The hook keeps the tool's original result and appends any findings. It checks an edited `SKILL.md` with the native Python validator and compiles edited skill scripts in memory to check syntax.

Optional tools are discovered on the hook's PATH. LintLang adds an independent YAML parse and H1 routing checks for `SKILL.md`, including when the native checker uses its standard-library fallback. rumdl checks the edited Markdown file with `.agents/rumdl.toml`.

```bash
uv tool install lintlang==0.10.0
uv tool install rumdl==0.4.2
```

Restart Antigravity after adding a tool to PATH. Open `/hooks` to check that `skill-edit-lint` is loaded. The same tools can also be run after editing outside Antigravity.

```bash
python3 skills/effective-skills/scripts/check_skill.py skills/effective-skills --target antigravity
lintlang scan skills/effective-skills/SKILL.md --patterns H1 --fail-on fail
rumdl check --config .agents/rumdl.toml skills/effective-skills/SKILL.md
python3 -m unittest discover -s .agents/hooks
```

#!/usr/bin/env python3
"""check_ts.py — Static checker for the effective-typescript skill (stdlib only).

Audits tsconfig.json (JSONC, resolving relative and node_modules `extends`)
and scans TypeScript source files for common anti-patterns using regular expressions.

  tsconfig checks: options removed in TS 7.0, disabled strict flags, missing recommended
                   flags, bundler resolution in libraries, leftover ignoreDeprecations
  source checks  : enum / legacy module syntax / parameter properties / import = require /
                   as any / as unknown as / casting JSON.parse or res.json() with as /
                   catch (e: any) / @ts-ignore & @ts-nocheck / unexplained @ts-expect-error /
                   forEach(async ...) / import assert / non-null assertions

Source checks are heuristic (no AST). Treat results as candidates and judge in context.

Usage:
  check_ts.py <directory | tsconfig.json> [--format text|json] [--min-severity low|medium|high|critical]
              [--no-source] [--max-files N]

Exit codes: 0 = no findings >= min-severity / 1 = findings reported / 2 = argument or read error
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITIES = ["low", "medium", "high", "critical"]
SKIP_DIRS = {"node_modules", "dist", "build", "out", "coverage", ".git", ".next", ".turbo", ".svelte-kit", ".nuxt"}
SOURCE_EXTS = {".ts", ".tsx", ".mts", ".cts"}


@dataclass
class Finding:
    id: str
    severity: str
    item: str
    file: str
    line: int
    message: str
    fix: str


# ---------------------------------------------------------------- JSONC
def strip_jsonc(text: str) -> str:
    """Strip comments and trailing commas while preserving string literals."""
    out = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            seg = text[i:] if end == -1 else text[i : end + 2]
            out.append("\n" * seg.count("\n"))
            i = n if end == -1 else end + 2
        else:
            out.append(c)
            i += 1
    s = "".join(out)
    return re.sub(r",(\s*[}\]])", r"\1", s)


def load_jsonc(path: Path) -> dict:
    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(strip_jsonc(text))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top-level value is not an object")
    return data


MAX_EXTENDS_DEPTH = 20


def _resolve_candidate_in_root(cand: Path, root_resolved: Path) -> Path | None:
    with contextlib.suppress(OSError, RuntimeError):
        resolved = cand.resolve()
        if resolved.is_file() and resolved.is_relative_to(root_resolved):
            return resolved
    return None


def resolve_extends(spec: str, base_dir: Path, root: Path | None = None) -> Path | None:
    if not isinstance(spec, str) or not spec or "\x00" in spec:
        return None
    root_resolved = (root or base_dir).resolve()
    if spec.startswith("."):
        p = base_dir / spec
        for cand in (p, p.with_name(p.name + ".json"), p / "tsconfig.json"):
            hit = _resolve_candidate_in_root(cand, root_resolved)
            if hit is not None:
                return hit
        return None
    if spec.startswith("/") or ".." in Path(spec).parts:
        return None
    d = base_dir.resolve()
    while d.is_relative_to(root_resolved):
        nm = d / "node_modules" / spec
        for cand in (nm, nm.with_name(nm.name + ".json"), nm / "tsconfig.json"):
            hit = _resolve_candidate_in_root(cand, root_resolved)
            if hit is not None:
                return hit
        if d == root_resolved or d.parent == d:
            break
        d = d.parent
    return None


def load_tsconfig(
    path: Path,
    notes: list[str],
    seen: set[Path] | frozenset[Path] | None = None,
    root: Path | None = None,
    depth: int = 0,
) -> tuple[dict, dict]:
    """Return (merged compilerOptions, map of each option key to the file that defined it)."""
    seen_paths = frozenset(seen) if seen else frozenset()
    path = path.resolve()
    root_dir = root or path.parent
    if path in seen_paths:
        notes.append(f"Circular extends detected: {path}")
        return {}, {}
    if depth >= MAX_EXTENDS_DEPTH:
        notes.append(f"Max extends depth ({MAX_EXTENDS_DEPTH}) reached at {path}")
        return {}, {}
    next_seen = seen_paths | {path}
    data = load_jsonc(path)
    opts: dict = {}
    origin: dict = {}
    ext = data.get("extends")
    specs = [ext] if isinstance(ext, str) else (ext if isinstance(ext, list) else [])
    for spec in specs:
        if not isinstance(spec, str):
            notes.append(f"Invalid extends entry in {path.name}; skipped")
            continue
        target = resolve_extends(spec, path.parent, root_dir)
        if target is None:
            notes.append(f"Could not resolve extends '{spec}' (in {path.name}); its options were not checked")
            continue
        o, g = load_tsconfig(target, notes, next_seen, root_dir, depth + 1)
        opts.update(o)
        origin.update(g)
    compiler_opts = data.get("compilerOptions")
    if isinstance(compiler_opts, dict):
        for k, v in compiler_opts.items():
            opts[k] = v
            origin[k] = str(path)
    return opts, origin


# ---------------------------------------------------------------- versions
def _detect_ts_from_package_json(pkg: Path) -> str | None:
    if not pkg.is_file():
        return None
    with contextlib.suppress(OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        p = json.loads(pkg.read_text(encoding="utf-8"))
        if not isinstance(p, dict):
            return None
        deps_raw = p.get("dependencies")
        dev_raw = p.get("devDependencies")
        deps: dict[str, object] = {}
        if isinstance(deps_raw, dict):
            deps.update(deps_raw)
        if isinstance(dev_raw, dict):
            deps.update(dev_raw)
        native, ts = deps.get("@typescript/native"), deps.get("typescript")

        def clean(v: object) -> str | None:
            return re.sub(r"^npm:(@typescript/typescript6|typescript)@", "", str(v)) if v else None

        if native or ts:
            return f"{clean(native)} (tsc) / {clean(ts)} (typescript API)" if native and ts else clean(native or ts)
    return None


def detect_ts_version(root: Path) -> str | None:
    """Return the tsc version used for type checking. Prefers @typescript/native (TS 7 alias),
    and reports both when typescript is aliased to @typescript/typescript6."""

    def installed(d: Path, name: str) -> str | None:
        pj = d / "node_modules" / name / "package.json"
        if not pj.is_file():
            return None
        with contextlib.suppress(OSError, UnicodeDecodeError, json.JSONDecodeError):
            data = json.loads(pj.read_text(encoding="utf-8"))
            ver = data.get("version") if isinstance(data, dict) else None
            if isinstance(ver, str):
                return ver
        return None

    d = root.resolve()
    while True:
        native, ts = installed(d, "@typescript/native"), installed(d, "typescript")
        if native or ts:
            return f"{native} (tsc) / {ts} (typescript API)" if native and ts and native != ts else (native or ts)
        from_pkg = _detect_ts_from_package_json(d / "package.json")
        if from_pkg is not None:
            return from_pkg
        if d.parent == d:
            return None
        d = d.parent


def parse_major_version(v: str | None) -> int | None:
    if not v:
        return None
    m = re.search(r"(\d+)\.", v) or re.search(r"(\d+)", v)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- tsconfig rules
REMOVED_IN_TS_7_0 = {
    # option: (bad predicate, fix)
    "target": (
        lambda v: str(v).lower() in {"es3", "es5"},
        "Raise to es2015 or higher (use a bundler if ES5 output is required)",
    ),
    "downlevelIteration": (lambda v: v is not None, "Remove (raise target to es2015 or higher)"),
    "moduleResolution": (
        lambda v: str(v).lower() in {"node", "node10", "classic"},
        "Use nodenext for Node, or bundler for bundlers/Bun",
    ),
    "module": (
        lambda v: str(v).lower() in {"amd", "umd", "system", "systemjs", "none"},
        "Use esnext / nodenext / preserve with a bundler",
    ),
    "baseUrl": (
        lambda v: v is not None,
        'Move prefix into paths with ./ values ("@app/*": ["./src/app/*"]); use package.json imports for Node direct execution',
    ),
    "esModuleInterop": (lambda v: v is False, "Remove the false setting"),
    "allowSyntheticDefaultImports": (lambda v: v is False, "Remove the false setting"),
    "alwaysStrict": (lambda v: v is False, "Remove the false setting"),
    "outFile": (lambda v: v is not None, "Use a bundler instead"),
    "out": (lambda v: v is not None, "Remove (use outDir or a bundler)"),
}
REMOVED_IN_TS_5_5 = [
    "importsNotUsedAsValues",
    "preserveValueImports",
    "suppressExcessPropertyErrors",
    "suppressImplicitAnyIndexErrors",
    "noStrictGenericChecks",
    "keyofStringsOnly",
    "charset",
    "prepend",
]
STRICT_FAMILY = [
    "strictNullChecks",
    "noImplicitAny",
    "strictFunctionTypes",
    "strictBindCallApply",
    "strictPropertyInitialization",
    "noImplicitThis",
    "useUnknownInCatchVariables",
    "alwaysStrict",
    "strictBuiltinIteratorReturn",
]


def _check_removed_and_deprecated_opts(opts: dict, add) -> None:
    for k, (bad, fix) in REMOVED_IN_TS_7_0.items():
        if k in opts and bad(opts[k]):
            add(
                "TSC001",
                "high",
                "12",
                k,
                f"`{k}: {json.dumps(opts[k])}` is deprecated in TS 6.0 and removed in TS 7.0",
                fix,
            )
    for k in REMOVED_IN_TS_5_5:
        if k in opts:
            add(
                "TSC002",
                "high",
                "12",
                k,
                f"`{k}` was removed in TS 5.5",
                "Remove (replace importsNotUsedAsValues / preserveValueImports with verbatimModuleSyntax)",
            )
    paths = opts.get("paths")
    if isinstance(paths, dict) and "baseUrl" not in opts:
        bad = [
            v
            for vs in paths.values()
            for v in (vs if isinstance(vs, list) else [vs])
            if isinstance(v, str) and not v.startswith(("./", "../", "/"))
        ]
        if bad:
            add(
                "TSC004",
                "high",
                "12",
                "paths",
                f"paths without baseUrl contains non-relative entries: {bad[:3]} (TS5090)",
                'Prefix values with ./ (e.g., "./src/*")',
            )
    if "ignoreDeprecations" in opts:
        add(
            "TSC003",
            "medium",
            "3",
            "ignoreDeprecations",
            f"`ignoreDeprecations: {json.dumps(opts['ignoreDeprecations'])}` is still present (not supported in 7.0)",
            "Replace deprecated options first, then remove this flag",
        )


def _check_strict_opts(opts: dict, ts_major: int | None, add) -> None:
    strict = opts.get("strict")
    if strict is False:
        add(
            "TSC010",
            "high",
            "6",
            "strict",
            "`strict: false`",
            "Set strict: true; if migrating, temporarily disable individual flags with a TODO",
        )
    elif strict is None:
        if ts_major is not None and ts_major >= 6:
            add(
                "TSC011",
                "low",
                "6",
                None,
                "`strict` is not explicitly set (defaults to true in TS 6.0+)",
                'Explicitly set "strict": true',
            )
        else:
            add(
                "TSC011",
                "high",
                "6",
                None,
                "`strict` is disabled (defaults to false in TS 5.x and earlier)",
                'Set "strict": true',
            )
    for k in STRICT_FAMILY:
        if opts.get(k) is False and k != "alwaysStrict":
            add(
                "TSC012",
                "high" if k in ("strictNullChecks", "noImplicitAny") else "medium",
                "6",
                k,
                f"Strict family flag `{k}` is false",
                "Restore to true; if migrating, document a cleanup plan",
            )


def _check_recommended_and_module_opts(opts: dict, ts_major: int | None, add) -> None:
    recommended = [
        ("noUncheckedIndexedAccess", "medium", "7", "include undefined on indexed access"),
        ("verbatimModuleSyntax", "low", "8", "require import type for type-only imports"),
        (
            "isolatedModules",
            "low",
            "8",
            "disallow syntax that breaks single-file transpilation (optional if verbatimModuleSyntax is enabled)",
        ),
        ("skipLibCheck", "low", "60", "skip checking node_modules .d.ts files for faster builds"),
    ]
    for k, sev, item, why in recommended:
        if k == "isolatedModules" and opts.get("verbatimModuleSyntax") is True:
            continue
        if opts.get(k) is not True:
            add(
                "TSC020",
                sev,
                item,
                k if k in opts else None,
                f"Recommended flag `{k}` is not enabled",
                f'Enable "{k}": true ({why}). Adopt incrementally in existing codebases (Item 11)',
            )
    if "types" not in opts:
        sev = "medium" if (ts_major is not None and ts_major >= 6) else "low"
        add(
            "TSC021",
            sev,
            "10",
            None,
            "`types` is omitted (defaults to [] in TS 6.0+, so globals like @types/node are not loaded)",
            'Explicitly list required types, e.g., "types": ["node"]',
        )

    mr = str(opts.get("moduleResolution", "")).lower()
    mod = str(opts.get("module", "")).lower()
    if (
        (opts.get("declaration") is True or opts.get("composite") is True)
        and (mr == "bundler" or mod == "preserve")
        and opts.get("emitDeclarationOnly") is not True
        and opts.get("noEmit") is not True
    ):
        add(
            "TSC030",
            "medium",
            "54",
            "moduleResolution" if "moduleResolution" in opts else "module",
            "Using bundler resolution while emitting declarations (a library may ship imports that Node cannot resolve)",
            "Use module: nodenext for unbundled libraries; if bundling, bundle .d.ts files too",
        )
    if opts.get("allowImportingTsExtensions") is True and not (opts.get("noEmit") or opts.get("emitDeclarationOnly")):
        add(
            "TSC031",
            "medium",
            "52",
            "allowImportingTsExtensions",
            "allowImportingTsExtensions requires noEmit or emitDeclarationOnly",
            "Use rewriteRelativeImportExtensions when emitting",
        )
    if (
        mod in ("nodenext", "node16", "node18", "node20")
        and opts.get("allowImportingTsExtensions") is True
        and opts.get("erasableSyntaxOnly") is not True
    ):
        add(
            "TSC032",
            "low",
            "51",
            None,
            f"Looks like Node direct .ts execution (module {mod} + allowImportingTsExtensions) without `erasableSyntaxOnly`",
            'Set "erasableSyntaxOnly": true to catch syntax unsupported by type stripping (enum, parameter properties, etc.)',
        )


def check_tsconfig(cfg_path: Path, root: Path, ts_major: int | None, notes: list[str]) -> list[Finding]:
    f: list[Finding] = []
    opts, origin = load_tsconfig(cfg_path, notes, root=root)
    shown = os.path.relpath(cfg_path, root)

    def add(id_, sev, item, key, msg, fix):
        loc = os.path.relpath(origin.get(key, str(cfg_path)), root) if key else shown
        f.append(Finding(id_, sev, item, loc, 0, msg, fix))

    _check_removed_and_deprecated_opts(opts, add)
    _check_strict_opts(opts, ts_major, add)
    _check_recommended_and_module_opts(opts, ts_major, add)
    return f


# ---------------------------------------------------------------- source rules
def blank_code(text: str) -> str:
    """Replace comments and string literal contents with spaces while preserving newlines. Blanks template literals completely."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j == -1 else j
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        elif c in "\"'`":
            q = c
            j = i + 1
            while j < n and text[j] != q:
                if text[j] == "\\":
                    j += 1
                elif q != "`" and text[j] == "\n":
                    break
                j += 1
            j = min(j + 1, n)
            seg = text[i:j]
            out.append(q + re.sub(r"[^\n]", " ", seg[1:-1]) + (q if len(seg) > 1 else ""))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


CODE_RULES = [
    (
        "SRC001",
        "medium",
        "25",
        re.compile(r"^[ \t]*(?:export\s+)?(?:declare\s+)?(?:const\s+)?enum\s+\w+", re.M),
        "enum (unsupported by type stripping and erasableSyntaxOnly)",
        "Use a literal union or `as const` object; mark as Needs decision if part of a public API or persisted values",
    ),
    (
        "SRC002",
        "high",
        "12",
        re.compile(r"^[ \t]*(?:export\s+)?(?:declare\s+)?module\s+[A-Za-z_$][\w$.]*\s*\{", re.M),
        "`module Foo {}` syntax (error in TS 6.0)",
        "Convert to `namespace` or ES modules",
    ),
    (
        "SRC003",
        "low",
        "51",
        re.compile(r"^[ \t]*(?:export\s+)?namespace\s+[A-Za-z_$][\w$.]*\s*\{", re.M),
        "namespace (unsupported by type stripping if it contains runtime values)",
        "Split into ES modules; type-only namespaces are fine",
    ),
    (
        "SRC010",
        "high",
        "51",
        re.compile(r"\bimport\s+\w+\s*=\s*require\s*\(|^[ \t]*export\s*=", re.M),
        "`import = require` / `export =` (not erasable)",
        "Replace with standard import / export",
    ),
    (
        "SRC020",
        "high",
        "34",
        re.compile(r"\bas\s+any\b|<any>\s*[\w(]"),
        "`as any`",
        "Use unknown with narrowing or schema validation; if kept, limit to a single expression and document why",
    ),
    (
        "SRC021",
        "medium",
        "34",
        re.compile(
            r"(?<![\w$])(?:[\w$]+\??\s*:\s*any\b(?!\s*\[\])|:\s*any\[\]|Array<any>|Record<\s*string\s*,\s*any\s*>)"
        ),
        "`any` annotation",
        "Replace with unknown or a specific type",
    ),
    (
        "SRC022",
        "high",
        "35",
        re.compile(r"\bas\s+unknown\s+as\b"),
        "Double assertion `as unknown as`",
        "Validate at the boundary or encapsulate inside a typed function (Item 35)",
    ),
    (
        "SRC030",
        "high",
        "46",
        re.compile(r"(?:JSON\.parse\([^;\n]*?\)|\.json\(\s*\)\)?)\s*as\s+(?!unknown\b|const\b)[A-Za-z_$]"),
        "Casting JSON.parse / res.json() result with `as` (unvalidated)",
        "Receive as unknown and validate with a schema (e.g., Zod)",
    ),
    (
        "SRC032",
        "medium",
        "33",
        re.compile(r"(?:\b(?:const|let|var)\s+[\w$]+\s*=|\breturn)\s*JSON\.parse\((?![^;\n]*\)\s*as\b)"),
        "Using JSON.parse return value (any) directly",
        "Assign to `const x: unknown = JSON.parse(...)` and validate",
    ),
    (
        "SRC031",
        "high",
        "47",
        re.compile(r"\bcatch\s*\(\s*\w+\s*:\s*any\s*\)"),
        "`catch (e: any)`",
        "Keep unknown and narrow with `instanceof Error`, etc.",
    ),
    (
        "SRC040",
        "medium",
        "49",
        re.compile(r"\.forEach\(\s*async\b"),
        "`forEach(async ...)` (does not await Promises)",
        "Use `for...of` with `await`, or `await Promise.all(xs.map(...))`",
    ),
    (
        "SRC041",
        "high",
        "12",
        re.compile(r"\bfrom\s+['\"][^'\"]*['\"]\s+assert\s*\{|\bimport\s+['\"][^'\"]*['\"]\s+assert\s*\{"),
        "Import assertions `assert {}` (error in TS 6.0)",
        'Replace with `with { type: "json" }`',
    ),
    (
        "SRC050",
        "low",
        "37",
        re.compile(r"[\w$)\]]!(?=[.\[;,)]|\s*[;,)])(?!=)"),
        "Non-null assertion `!`",
        "Check if narrowing, early return, or a discriminated union removes the need for `!`",
    ),
]
PARAM_PROP = re.compile(r"\bconstructor\s*\(")
PARAM_PROP_MOD = re.compile(
    r"(?:^|[,(])\s*(?:@\w+(?:\([^)]*\))?\s*)*(?:public|private|protected|readonly)\s+[\w$]+", re.M
)
TS_IGNORE = re.compile(r"^[ \t]*(?://|/\*+)\s*@ts-(ignore|nocheck)\b", re.M)
TS_EXPECT = re.compile(r"^[ \t]*//\s*@ts-expect-error\b(.*)$", re.M)


def iter_sources(root: Path, max_files: int, skip_dirs: set[str] | frozenset[str] = SKIP_DIRS):
    count = 0
    root_resolved = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = [
            d for d in dirnames if d not in skip_dirs and not d.startswith(".") and not (Path(dirpath) / d).is_symlink()
        ]
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.suffix in SOURCE_EXTS and not name.endswith(".d.ts"):
                try:
                    resolved = p.resolve()
                except (OSError, RuntimeError) as exc:
                    print(f"warning: skipping unresolvable path {p}: {exc}", file=sys.stderr)
                    continue
                if not resolved.is_relative_to(root_resolved):
                    print(f"warning: skipping symlink outside root: {p}", file=sys.stderr)
                    continue
                yield resolved
                count += 1
                if count >= max_files:
                    return


def line_of(text: str, idx: int) -> int:
    return text.count("\n", 0, idx) + 1


def check_source(path: Path, root: Path) -> list[Finding]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    code = blank_code(raw)
    rel = os.path.relpath(path, root)
    out: list[Finding] = []
    for id_, sev, item, rx, msg, fix in CODE_RULES:
        for m in rx.finditer(code):
            out.append(Finding(id_, sev, item, rel, line_of(code, m.start()), msg, fix))
    for m in PARAM_PROP.finditer(code):
        depth, j = 1, m.end()
        while j < len(code) and depth:
            depth += {"(": 1, ")": -1}.get(code[j], 0)
            j += 1
        params = re.sub(r"@\w+(?:\.\w+)*\s*(?:\([^()]*\))?", "", code[m.end() : j - 1])
        if PARAM_PROP_MOD.search("(" + params):
            out.append(
                Finding(
                    "SRC004",
                    "medium",
                    "51",
                    rel,
                    line_of(code, m.start()),
                    "Parameter property (not erasable)",
                    "Use explicit field declarations and constructor assignments",
                )
            )
    for m in TS_IGNORE.finditer(raw):
        kind = m.group(1)
        out.append(
            Finding(
                "SRC060",
                "high",
                "36",
                rel,
                line_of(raw, m.start()),
                f"`@ts-{kind}`",
                "Fix the root cause; if kept, use a line-level @ts-expect-error with an explanation",
            )
        )
    for m in TS_EXPECT.finditer(raw):
        desc = re.sub(r"^[\s:\-]*", "", m.group(1)).strip()
        if len(desc) < 3:
            out.append(
                Finding(
                    "SRC061",
                    "low",
                    "36",
                    rel,
                    line_of(raw, m.start()),
                    "Unexplained `@ts-expect-error`",
                    "Add a reason on the same line (e.g., // @ts-expect-error -- upstream type bug #123)",
                )
            )
    return out


# ---------------------------------------------------------------- main
ERASABLE_IDS = {"SRC001", "SRC004", "SRC010"}


def _load_package_scripts(root: Path) -> dict | None:
    pkg = root / "package.json"
    if not pkg.is_file():
        return None
    with contextlib.suppress(OSError, UnicodeDecodeError, json.JSONDecodeError):
        data = json.loads(pkg.read_text(encoding="utf-8"))
        scripts = data.get("scripts") if isinstance(data, dict) else None
        if isinstance(scripts, dict):
            return scripts
    return None


def find_tsconfigs(root: Path, skip_dirs: set[str] | frozenset[str] = SKIP_DIRS) -> list[Path]:
    found = []
    root_resolved = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = [
            d for d in dirnames if d not in skip_dirs and not d.startswith(".") and not (Path(dirpath) / d).is_symlink()
        ]
        for name in sorted(filenames):
            if re.fullmatch(r"tsconfig(\.[\w-]+)?\.json", name):
                cand = Path(dirpath) / name
                try:
                    resolved = cand.resolve()
                except (OSError, RuntimeError) as exc:
                    print(f"warning: skipping unresolvable path {cand}: {exc}", file=sys.stderr)
                    continue
                if resolved.is_relative_to(root_resolved):
                    found.append(resolved)
    return found


def _elevate_node_direct_findings(root: Path, findings: list[Finding], notes: list[str]) -> None:
    node_direct = any(x.id == "TSC032" for x in findings) or any(
        re.search(r"(?:^|\s|&&)node\s+(?:--[\w-]+\s+)*[\w./-]+\.[mc]?ts\b", str(s))
        for s in (_load_package_scripts(root) or {}).values()
    )
    if not node_direct:
        return
    for x in findings:
        if x.id in ERASABLE_IDS:
            x.severity = "critical"
            x.message += " (throws ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX on load under Node type stripping)"
    notes.append("Detected Node direct .ts execution; elevated non-erasable syntax findings to critical")


def _render_output(
    fmt: str,
    ts_version: str | None,
    configs: list[Path],
    root: Path,
    scanned: int,
    notes: list[str],
    shown: list[Finding],
) -> None:
    if fmt == "json":
        print(
            json.dumps(
                {
                    "typescript_version": ts_version,
                    "tsconfigs": [os.path.relpath(c, root) for c in configs],
                    "source_files_scanned": scanned,
                    "notes": notes,
                    "heuristic": True,
                    "findings": [asdict(x) for x in shown],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    print(
        f"TypeScript: {ts_version or 'unknown'} / tsconfig: {len(configs)} / sources: {scanned} files (excluding .d.ts)"
    )
    for n in notes:
        print(f"note: {n}")
    for x in shown:
        loc = f"{x.file}:{x.line}" if x.line else x.file
        print(f"[{x.severity.upper():8}] {x.id} Item{x.item:>3} {loc}\n    {x.message}\n    -> {x.fix}")
    counts = {s: sum(1 for x in shown if x.severity == s) for s in reversed(SEVERITIES)}
    print(
        "Total: "
        + ", ".join(f"{k} {v}" for k, v in counts.items())
        + " (source checks are heuristic; judge in context)"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="Project directory or path to tsconfig.json")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument(
        "--min-severity",
        choices=SEVERITIES,
        default="low",
        help="Minimum severity to display and fail on (default: low)",
    )
    ap.add_argument("--no-source", action="store_true", help="Audit tsconfig only; skip source file checks")
    ap.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="DIR",
        help="Directory name to exclude from scanning (repeatable); node_modules, dist, build, dot-dirs are excluded by default",
    )
    ap.add_argument(
        "--max-files", type=int, default=5000, help="Maximum number of source files to scan (default: 5000)"
    )
    a = ap.parse_args(argv)
    skip_dirs = SKIP_DIRS | set(a.exclude)

    target = Path(a.target)
    if not target.exists():
        print(f"error: {target} not found", file=sys.stderr)
        return 2
    root = target if target.is_dir() else target.parent
    configs = [target] if target.is_file() else find_tsconfigs(root, skip_dirs)
    notes: list[str] = []
    ts_version = detect_ts_version(root)
    ts_major = parse_major_version(ts_version)
    findings: list[Finding] = []
    try:
        for c in configs:
            findings += check_tsconfig(c, root, ts_major, notes)
    except (json.JSONDecodeError, ValueError, OSError) as e:
        print(f"error: failed to read tsconfig: {e}", file=sys.stderr)
        return 2
    if not configs:
        notes.append("No tsconfig*.json files found")
    scanned = 0
    if not a.no_source and target.is_dir():
        for p in iter_sources(root, a.max_files, skip_dirs):
            try:
                findings += check_source(p, root)
            except OSError as e:
                print(f"warning: skipping unreadable file {p}: {e}", file=sys.stderr)
                continue
            scanned += 1

    _elevate_node_direct_findings(root, findings, notes)

    floor = SEVERITIES.index(a.min_severity)
    shown = [x for x in findings if SEVERITIES.index(x.severity) >= floor]
    shown.sort(key=lambda x: (-SEVERITIES.index(x.severity), x.file, x.line, x.id))
    _render_output(a.format, ts_version, configs, root, scanned, notes, shown)
    return 1 if shown else 0


if __name__ == "__main__":
    sys.exit(main())

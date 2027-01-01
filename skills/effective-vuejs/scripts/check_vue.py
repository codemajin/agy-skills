#!/usr/bin/env python3
"""check_vue.py — Static checker for the effective-vuejs skill (standard library only).

Scans a Vue 3 / Nuxt 4 project with regex heuristics for common issues:

  package.json : Nuxt 3 (EOL) / vulnerable 4.x, vue-tsc with TypeScript 7, vue < 3.5,
                 vuex, pinia and @pinia/nuxt version mismatch
  nuxt.config  : secret-like names in runtimeConfig.public, boolean dedupe, removed generate
  .vue / .ts   : v-html, v-if and v-for on the same element, v-for without :key,
                 module-scoped state (Nuxt), top-level await $fetch in setup,
                 unreturned navigateTo, next() in guards, destructured prop passed directly
                 to watch, direct store / reactive destructuring, Nuxt 3 style data === null /
                 pending, legacy createError property names, Options API / mixins,
                 top-level browser APIs and setInterval in setup, unsupported Vapor features,
                 unvalidated readBody on server, process.env in app code

Checks are heuristic (no AST). Treat findings as candidates and verify them in context.
Each finding is tagged with its SKILL.md item number.

Usage:
  check_vue.py <project-dir> [--format text|json] [--min-severity low|medium|high|critical]
               [--exclude DIR ...] [--max-files N]

Exit codes: 0 = no findings at/above min-severity / 1 = findings detected / 2 = argument or read error
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITIES = ["low", "medium", "high", "critical"]
DEFAULT_EXCLUDES = {"node_modules", ".nuxt", ".output", "dist", "coverage", ".git", ".vercel", ".netlify"}
SOURCE_EXT = {".vue", ".ts", ".js", ".mjs", ".mts"}


@dataclass
class Finding:
    rule: str
    severity: str
    item: int
    file: str
    line: int
    message: str


class Checker:
    def __init__(self, root: str, excludes: set[str], max_files: int):
        self.root = root
        self.excludes = excludes
        self.max_files = max_files
        self.findings: list[Finding] = []
        self.is_nuxt = False
        self.files_scanned = 0

    # ---------- helpers ----------
    def add(self, rule, sev, item, path, line, msg):
        self.findings.append(Finding(rule, sev, item, os.path.relpath(path, self.root), line, msg))

    @staticmethod
    def line_of(text: str, pos: int) -> int:
        return text.count("\n", 0, pos) + 1

    @staticmethod
    def major_minor_patch(spec: str):
        """Parse (4, 6, 4) from specs like '^4.6.4' or '~3.21.0'. Returns None if unreadable."""
        if not spec or spec.startswith(("npm:", "workspace:", "file:", "link:", "git", "http")):
            return None
        if spec.strip() in ("latest", "*", "next"):
            return ("latest",)
        m = re.search(r"(\d+)(?:\.(\d+|x))?(?:\.(\d+|x))?", spec)
        if not m:
            return None
        p0 = int(m.group(1))
        p1 = int(m.group(2)) if m.group(2) and m.group(2).isdigit() else 0
        p2 = int(m.group(3)) if m.group(3) and m.group(3).isdigit() else 0
        return (p0, p1, p2)

    def _check_nuxt_dep(self, deps: dict[str, str], path: str, line_for) -> None:
        if "nuxt" not in deps:
            return
        self.is_nuxt = True
        v = self.major_minor_patch(deps["nuxt"])
        if not (v and len(v) == 3):
            return
        if v[0] < 4:
            self.add(
                "VUE001",
                "high",
                2,
                path,
                line_for("nuxt"),
                f"nuxt {deps['nuxt']}: Nuxt 3 and earlier are EOL (Nuxt 3 EOL: 2026-07-31). Migrate to Nuxt 4",
            )
        elif v < (4, 5, 1):
            self.add(
                "VUE006",
                "high",
                6,
                path,
                line_for("nuxt"),
                f"nuxt {deps['nuxt']}: versions below 4.5.1 lack server-side RCE and related fixes. Upgrade to latest 4.x",
            )
        elif v < (4, 6, 4):
            self.add(
                "VUE006",
                "medium",
                6,
                path,
                line_for("nuxt"),
                f"nuxt {deps['nuxt']}: may lack 4.6.3 / 4.6.4 security fixes. Check for the latest patch",
            )

    def _check_vue_and_ecosystem_deps(self, deps: dict[str, str], path: str, line_for) -> None:
        if "vue" in deps:
            v = self.major_minor_patch(deps["vue"])
            if v and len(v) == 3 and (v[0] < 3 or (v[0] == 3 and v[1] < 5)):
                self.add(
                    "VUE004",
                    "medium",
                    1,
                    path,
                    line_for("vue"),
                    f"vue {deps['vue']}: below 3.5, reactive props destructure, useTemplateRef, and useId are unavailable (or behave differently)",
                )
        ts = deps.get("typescript")
        if ts and ("vue-tsc" in deps or self.is_nuxt):
            v = self.major_minor_patch(ts)
            if not ts.startswith("npm:@typescript/typescript6") and v and (len(v) == 1 or v[0] >= 7):
                self.add(
                    "VUE002",
                    "high",
                    3,
                    path,
                    line_for("typescript"),
                    f"typescript {ts} with vue-tsc / nuxi typecheck: vue-tsc fails with "
                    "ERR_PACKAGE_PATH_NOT_EXPORTED on TypeScript 7. Pin ~6.0.3 or alias typescript to @typescript/typescript6",
                )
        if "vuex" in deps:
            self.add(
                "VUE003",
                "low",
                35,
                path,
                line_for("vuex"),
                "vuex is in maintenance mode. Use Pinia for new code; only propose migrating existing stores",
            )
        if "@pinia/nuxt" in deps and "pinia" in deps:
            pn = self.major_minor_patch(deps["@pinia/nuxt"])
            p = self.major_minor_patch(deps["pinia"])
            if pn and p and len(pn) == 3 and len(p) == 3 and pn[0] >= 1 and p < (4, 1, 0):
                self.add(
                    "VUE005",
                    "medium",
                    34,
                    path,
                    line_for("@pinia/nuxt"),
                    f"@pinia/nuxt {deps['@pinia/nuxt']} requires pinia ^4.1.0 (found pinia {deps['pinia']})",
                )

    # ---------- package.json ----------
    def check_package(self):
        path = os.path.join(self.root, "package.json")
        if not os.path.isfile(path):
            return
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            pkg = json.loads(text)
            if not isinstance(pkg, dict):
                raise ValueError("top-level value is not an object")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as e:
            raise ValueError(f"Failed to read package.json: {e}") from e
        deps: dict[str, str] = {}
        for k in ("dependencies", "devDependencies", "peerDependencies"):
            section = pkg.get(k)
            if isinstance(section, dict):
                deps.update({dk: dv for dk, dv in section.items() if isinstance(dv, str)})

        def line_for(name):
            i = text.find(f'"{name}"')
            return self.line_of(text, i) if i >= 0 else 1

        self._check_nuxt_dep(deps, path, line_for)
        self._check_vue_and_ecosystem_deps(deps, path, line_for)

    # ---------- nuxt.config ----------
    def check_nuxt_config(self):
        for name in ("nuxt.config.ts", "nuxt.config.js", "nuxt.config.mjs"):
            path = os.path.join(self.root, name)
            if not os.path.isfile(path):
                continue
            self.is_nuxt = True
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
            except (OSError, UnicodeDecodeError) as exc:
                print(f"warning: skipping unreadable config {path}: {exc}", file=sys.stderr)
                continue
            m = re.search(r"runtimeConfig\s*:\s*\{", text)
            if m:
                block = self._brace_block(text, m.end() - 1)
                pm = re.search(r"\bpublic\s*:\s*\{", block)
                if pm:
                    pub = self._brace_block(block, pm.end() - 1)
                    base = m.end() - 1 + pm.end() - 1
                    for km in re.finditer(r"([A-Za-z_$][\w$]*)\s*:", pub):
                        key = km.group(1)
                        if re.search(
                            r"secret|token|password|passwd|private|api_?key|apikey|credential", key, re.I
                        ) and not re.search(r"public_?key|publishable|site_?key", key, re.I):
                            self.add(
                                "VUE113",
                                "critical",
                                57,
                                path,
                                self.line_of(text, base + km.start()),
                                f"runtimeConfig.public.{key}: public values are sent to the client. Move secrets to top-level (private) runtimeConfig",
                            )
            self._check_dedupe(path, text)
            gm = re.search(r"^\s{2}generate\s*:", text, re.M)
            if gm:
                self.add(
                    "VUE120",
                    "medium",
                    2,
                    path,
                    self.line_of(text, gm.start()),
                    "Top-level generate was removed in Nuxt 4. Use nitro.prerender.routes / ignore (or routeRules prerender)",
                )

    @staticmethod
    def _brace_block(text: str, open_pos: int) -> str:
        depth = 0
        for i in range(open_pos, len(text)):
            c = text[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return text[open_pos : i + 1]
        return text[open_pos:]

    def _check_dedupe(self, path, text, offset: int = 0):
        for m in re.finditer(r"^(?!\s*(?://|\*))[^\n]*?\bdedupe\s*:\s*(true|false)\b", text, re.M):
            if "//" in m.group(0)[: m.group(0).rfind("dedupe")]:
                continue
            self.add(
                "VUE111",
                "medium",
                2,
                path,
                offset + self.line_of(text, m.start()),
                f"dedupe: {m.group(1)} was removed in Nuxt 4. Use 'cancel' instead of true, 'defer' instead of false",
            )

    # ---------- source files ----------
    def iter_files(self):
        count = 0
        root_resolved = Path(self.root).resolve()
        for dirpath, dirnames, filenames in os.walk(root_resolved):
            dirnames[:] = [d for d in dirnames if d not in self.excludes and not (Path(dirpath) / d).is_symlink()]
            for fn in sorted(filenames):
                if (
                    os.path.splitext(fn)[1] in SOURCE_EXT
                    and not fn.startswith(("nuxt.config", "eslint.config", "vitest.config", "vite.config"))
                    and not fn.endswith(".d.ts")
                ):
                    cand = Path(dirpath) / fn
                    try:
                        resolved = cand.resolve()
                    except (OSError, RuntimeError) as exc:
                        print(f"warning: skipping unresolvable path {cand}: {exc}", file=sys.stderr)
                        continue
                    if not resolved.is_relative_to(root_resolved):
                        print(f"warning: skipping symlink outside root: {cand}", file=sys.stderr)
                        continue
                    count += 1
                    if count > self.max_files:
                        return
                    yield str(resolved)

    def check_sources(self):
        for path in self.iter_files():
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
            except (OSError, UnicodeDecodeError) as exc:
                print(f"warning: skipping unreadable file {path}: {exc}", file=sys.stderr)
                continue
            self.files_scanned += 1
            rel = os.path.relpath(path, self.root).replace(os.sep, "/")
            if path.endswith(".vue"):
                self.check_vue_file(path, rel, text)
            else:
                self.check_script(path, rel, text, 0, setup=False, sfc=False)

    def check_vue_file(self, path, rel, text):
        scripts = list(re.finditer(r"<script\b([^>]*)>(.*?)</script>", text, re.S))
        vapor = bool(re.search(r"<(script|template)\b[^>]*\bvapor\b", text))
        for m in scripts:
            attrs, body = m.group(1), m.group(2)
            offset = self.line_of(text, m.start(2)) - 1
            setup = "setup" in attrs or "vapor" in attrs
            self.check_script(path, rel, body, offset, setup=setup, sfc=True)
            if (
                not setup
                and re.search(r"export\s+default\s+(defineComponent\s*\()?\s*\{", body)
                and re.search(r"^\s+(data\s*\(|methods\s*:|computed\s*:|mixins\s*:|watch\s*:)", body, re.M)
            ):
                self.add(
                    "VUE114",
                    "high" if vapor else "low",
                    4 if vapor else 15,
                    path,
                    offset + 1,
                    'Options API. Use <script setup lang="ts"> for new code (only propose migration for existing code)'
                    + (". Options API is not supported in Vapor Mode" if vapor else ""),
                )
        tm = re.search(r"<template\b[^>]*>(.*)</template>", text, re.S)
        if tm:
            self.check_template(path, text, tm.start(1), tm.group(1), vapor)
            if self.is_nuxt and any(re.search(r"\buse(Lazy)?(Fetch|AsyncData)\b", s.group(2)) for s in scripts):
                for m in re.finditer(r"[!=]==\s*null\b", tm.group(1)):
                    self.add(
                        "VUE110",
                        "high",
                        43,
                        path,
                        self.line_of(text, tm.start(1) + m.start()),
                        "Template === null check: in Nuxt 4, useFetch data / error default to undefined. Check status or !data",
                    )
        if vapor:
            self.add(
                "VUE007",
                "low",
                4,
                path,
                1,
                "Vapor Mode is a Vue 3.6 RC feature. Adoption requires a decision; pin versions and limit scope",
            )

    TAG_RE = re.compile(r"<([A-Za-z][\w.-]*)((?:\s+[^\s>=/]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?)*)\s*/?>", re.S)

    def check_template(self, path, text, base, tpl, vapor):
        for m in self.TAG_RE.finditer(tpl):
            tag, attrs = m.group(1), m.group(2)
            line = self.line_of(text, base + m.start())
            if re.search(r"(^|\s)v-html\s*=", attrs):
                self.add(
                    "VUE101",
                    "high",
                    59,
                    path,
                    line,
                    "v-html: XSS (Critical) if content is user-derived. Sanitize or avoid v-html",
                )
            has_for = re.search(r"(^|\s)v-for\s*=", attrs)
            if has_for and re.search(r"(^|\s)v-if\s*=", attrs):
                self.add(
                    "VUE102",
                    "medium",
                    23,
                    path,
                    line,
                    "v-if and v-for on the same element. Filter via computed or place v-if inside <template v-for>",
                )
            if has_for and tag != "template" and not re.search(r"(^|\s)(:key|v-bind:key)\s*=", attrs):
                self.add("VUE103", "medium", 23, path, line, "v-for without :key. Bind a stable ID to :key")
            if vapor and re.search(r"(^|\s)v-memo\s*=", attrs):
                self.add("VUE118", "high", 4, path, line, "v-memo has no effect in Vapor Mode")

    TOP_FETCH = re.compile(r"^(?!\s)[^\n]*?\bawait\s+\$fetch\s*[(<]", re.M)

    def _check_nuxt_ssr_and_middleware(self, path, rel, body, ln, setup, sfc, in_server) -> None:
        in_state_dir = re.search(r"(^|/)(composables|utils|stores|store)/", rel) is not None
        is_middleware = re.search(r"(^|/)middleware/", rel) is not None and not in_server

        # VUE104 Module-scoped state (Nuxt)
        if self.is_nuxt and not in_server and (in_state_dir or (sfc and not setup)):
            for m in re.finditer(
                r"^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*(?::[^=\n]+)?=\s*(ref|reactive|shallowRef|shallowReactive)\s*[<(]",
                body,
                re.M,
            ):
                self.add(
                    "VUE104",
                    "critical",
                    31,
                    path,
                    ln(m.start()),
                    f"Module-scoped {m.group(2)} ({m.group(1)}): shared across all SSR requests and leaks between users. Use useState(key) or Pinia",
                )

        # VUE105 Top-level await $fetch in setup (Nuxt)
        if self.is_nuxt and sfc and setup:
            for m in self.TOP_FETCH.finditer(body):
                self.add(
                    "VUE105",
                    "high",
                    41,
                    path,
                    ln(m.start()),
                    "Top-level await $fetch in setup: fetches twice (SSR + hydration) and is not serialized in payload. Use useFetch / useAsyncData for initial data",
                )

        # VUE106 Unreturned navigateTo / abortNavigation (middleware)
        if is_middleware or "defineNuxtRouteMiddleware" in body:
            for m in re.finditer(r"^([^\n]*?)\b(navigateTo|abortNavigation)\s*\(", body, re.M):
                before = m.group(1)
                if not re.search(r"\breturn\b|=>\s*$|\?\s*$|:\s*$|\(\s*$", before) and not before.strip().startswith(
                    ("//", "*")
                ):
                    self.add(
                        "VUE106",
                        "high",
                        40,
                        path,
                        ln(m.start()),
                        f"{m.group(2)}() in middleware is not returned. Without return, navigation will not stop",
                    )

    def _check_reactivity_and_router(self, path, body, ln) -> None:
        # VUE107 next() in navigation guards
        for m in re.finditer(
            r"\b(beforeEach|beforeResolve|beforeEnter|beforeRouteEnter|beforeRouteUpdate|beforeRouteLeave)\s*[(:]\s*(?:async\s*)?(?:function\s*)?\(?\s*\w+\s*,\s*\w+\s*,\s*next\b",
            body,
        ):
            self.add(
                "VUE107",
                "medium",
                37,
                path,
                ln(m.start()),
                "next() in navigation guards is deprecated since Vue Router 5.0.3. Return a value instead (false / route location / undefined)",
            )

        # VUE108 Passing destructured prop directly to watch
        dm = re.search(r"const\s*\{([^}]*)\}\s*=\s*defineProps\b", body, re.S)
        if dm:
            names = [re.split(r"[=:]", p)[0].strip() for p in dm.group(1).split(",")]
            names = [n for n in names if re.fullmatch(r"[A-Za-z_$][\w$]*", n or "")]
            for n in names:
                for m in re.finditer(rf"\bwatch\s*\(\s*{re.escape(n)}\s*,", body):
                    self.add(
                        "VUE108",
                        "medium",
                        16,
                        path,
                        ln(m.start()),
                        f"watch({n}, ...) passes the value, not a reactive source. Use watch(() => {n}, ...)",
                    )

        # VUE109 Direct store destructuring
        for m in re.finditer(r"const\s*\{[^}]*\}\s*=\s*(use\w+Store)\s*\(\s*\)", body):
            self.add(
                "VUE109",
                "medium",
                35,
                path,
                ln(m.start()),
                f"Directly destructuring {m.group(1)}() breaks reactivity. Use storeToRefs for state and getters (actions can be destructured directly)",
            )
        # VUE117 reactive destructuring
        for m in re.finditer(r"(?:const|let)\s*\{[^}]*\}\s*=\s*reactive\s*[<(]", body):
            self.add(
                "VUE117",
                "medium",
                8,
                path,
                ln(m.start()),
                "Destructuring reactive() breaks reactivity. Use ref or toRefs",
            )

    def _check_nuxt4_migrations(self, path, body, ln, offset: int) -> None:
        # VUE110 Nuxt 3 style checks
        if self.is_nuxt and re.search(r"\buse(Lazy)?(Fetch|AsyncData)\b", body):
            for m in re.finditer(r"\.value\s*[!=]==\s*null\b", body):
                self.add(
                    "VUE110",
                    "high",
                    43,
                    path,
                    ln(m.start()),
                    "In Nuxt 4, data / error default to undefined. === null never matches (e.g., 404 checks fail). Check status or !data.value",
                )
            for m in re.finditer(r"\{[^}]*\bpending\b[^}]*\}\s*=\s*(?:await\s+)?use(Lazy)?(Fetch|AsyncData)\b", body):
                self.add(
                    "VUE110",
                    "low",
                    43,
                    path,
                    ln(m.start()),
                    "In Nuxt 4, pending is true only when status === 'pending'. Branch on status instead",
                )
        if self.is_nuxt:
            self._check_dedupe(path, body, offset)

        # VUE112 Legacy createError property names
        for m in re.finditer(r"createError\s*\(\s*\{[^}]*\b(statusCode|statusMessage)\b", body, re.S):
            self.add(
                "VUE112",
                "low",
                61,
                path,
                ln(m.start()),
                f"createError property {m.group(1)} is legacy. Use status / statusText in Nuxt 4 (required with nuxt/server)",
            )

    def _check_setup_and_mixins(self, path, body, ln, setup, sfc) -> None:
        # VUE114 mixins (including defineComponent in .ts)
        if not sfc:
            for m in re.finditer(r"\bmixins\s*:\s*\[", body):
                self.add("VUE114", "low", 29, path, ln(m.start()), "mixins: replace with composables in Vue 3")
            return

        # VUE115 / VUE116 Top-level browser APIs / setInterval in setup
        if not setup:
            return
        if self.is_nuxt:
            for m in re.finditer(
                r"^(?!\s)(?!//)(?!if\s*\(\s*import\.meta\.client)[^\n]*\b(window\.|document\.|localStorage|sessionStorage|navigator\.)",
                body,
                re.M,
            ):
                self.add(
                    "VUE115",
                    "high",
                    49,
                    path,
                    ln(m.start()),
                    f"Top-level {m.group(1).rstrip('.')} in setup: unavailable during SSR. Move inside onMounted or use useCookie, etc.",
                )
        for m in re.finditer(r"^(?!\s)[^\n]*\bsetInterval\s*\(", body, re.M):
            self.add(
                "VUE116",
                "medium",
                49,
                path,
                ln(m.start()),
                "Top-level setInterval in setup: never stops during SSR. Start in onMounted and clear in onUnmounted",
            )

    def _check_server_and_env(self, path, rel, body, ln, in_server) -> None:
        # VUE119 Unvalidated readBody on server
        if in_server:
            for m in re.finditer(r"\breadBody\s*[(<]", body):
                self.add(
                    "VUE119",
                    "medium",
                    55,
                    path,
                    ln(m.start()),
                    "readBody value may be unvalidated. Use readValidatedBody with a schema",
                )
            return

        # VUE122 process.env in app code (Nuxt)
        if self.is_nuxt and not rel.startswith(("scripts/", "test/", "tests/")):
            for m in re.finditer(r"\bprocess\.env\.\w+", body):
                self.add(
                    "VUE122",
                    "medium",
                    57,
                    path,
                    ln(m.start()),
                    f"{m.group(0)} in app code: inlined at build time or undefined on client. Use useRuntimeConfig()",
                )

    def check_script(self, path, rel, body, offset, setup, sfc):
        def ln(pos):
            return offset + self.line_of(body, pos)

        in_server = rel.startswith("server/") or "/server/" in rel
        self._check_nuxt_ssr_and_middleware(path, rel, body, ln, setup, sfc, in_server)
        self._check_reactivity_and_router(path, body, ln)
        self._check_nuxt4_migrations(path, body, ln, offset)
        self._check_setup_and_mixins(path, body, ln, setup, sfc)
        self._check_server_and_env(path, rel, body, ln, in_server)

    def run(self):
        self.check_package()
        self.check_nuxt_config()
        self.check_sources()
        # Deduplicate findings at the same location
        seen, uniq = set(), []
        for f in self.findings:
            k = (f.rule, f.file, f.line)
            if k not in seen:
                seen.add(k)
                uniq.append(f)
        self.findings = sorted(uniq, key=lambda f: (-SEVERITIES.index(f.severity), f.file, f.line))
        return self.findings


def main(argv=None):
    doc = __doc__ or ""
    ap = argparse.ArgumentParser(
        description=doc.split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=doc.split("\n", 2)[2],
    )
    ap.add_argument("target", help="Project directory (containing package.json / nuxt.config)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--min-severity", choices=SEVERITIES, default="low")
    ap.add_argument(
        "--exclude", action="append", default=[], metavar="DIR", help="Directory name to exclude (repeatable)"
    )
    ap.add_argument("--max-files", type=int, default=5000)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    root = os.path.abspath(args.target)
    if not os.path.isdir(root):
        print(f"Error: not a directory: {args.target}", file=sys.stderr)
        return 2
    checker = Checker(root, DEFAULT_EXCLUDES | set(args.exclude), args.max_files)
    try:
        findings = checker.run()
    except (ValueError, SystemExit) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    th = SEVERITIES.index(args.min_severity)
    shown = [f for f in findings if SEVERITIES.index(f.severity) >= th]
    if args.format == "json":
        print(
            json.dumps(
                {
                    "target": root,
                    "nuxt": checker.is_nuxt,
                    "files_scanned": checker.files_scanned,
                    "findings": [asdict(f) for f in shown],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        kind = "Nuxt" if checker.is_nuxt else "Vue"
        print(f"check_vue: {root} ({kind}, {checker.files_scanned} files)")
        for f in shown:
            print(f"[{f.severity.upper()}] {f.rule} Item {f.item} {f.file}:{f.line} {f.message}")
        counts = {s: sum(1 for f in shown if f.severity == s) for s in reversed(SEVERITIES)}
        print("Total: " + ", ".join(f"{s} {n}" for s, n in counts.items()) + " (candidates; verify in context)")
    return 1 if shown else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""check_react.py — Static checker for the effective-react skill (standard library only)

Scans a React 19 / Next.js 16 project using regex and bracket matching to detect common issues:

  package.json / lock : next/react below security-patched baseline, Next 14 or older (EOL),
                        React 18 or older, TypeScript 7 combined with useTypeScriptCli: false
  next.config         : removed runtimeConfig, experimental.ppr / dynamicIO, images.domains,
                        dangerouslyAllowLocalIP / dangerouslyAllowSVG, cacheComponents status
  .env*               : secret-like names prefixed with NEXT_PUBLIC_
  Source files        : Next 16 breaking changes (middleware.ts, single-arg revalidateTag,
                        sync cookies()/headers()/params, parallel route slots without default.js,
                        next/image priority), boundaries (hooks/handlers in app/ without 'use client',
                        'use client' on entire layout/page, secret process.env in 'use client'),
                        security (Server Actions without visible auth calls, dangerouslySetInnerHTML,
                        javascript: URLs), caching (cookies()/headers() inside use cache, use cache
                        without cacheLife, mixing use cache and unstable_cache, legacy segment configs
                        dynamic/revalidate/fetchCache/dynamicParams/runtime under Cache Components),
                        error.js, React anti-patterns (synchronous setState at top of Effect, Effect
                        fetch without cleanup, index key, nested component definitions, removed/deprecated
                        React 19 APIs, suppressHydrationWarning)

Detection is heuristic (no AST). Treat results as candidates and judge in context.
Each finding includes the SKILL.md item number. Security baselines are as of 2026-11-11.

Usage:
  check_react.py <project-dir> [--format text|json] [--min-severity low|medium|high|critical]
                 [--exclude DIR ...] [--max-files N]

Exit codes: 0 = no findings at/above min-severity / 1 = findings detected / 2 = argument or I/O error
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
DEFAULT_EXCLUDES = {"node_modules", ".next", "out", "dist", "build", "coverage", ".git", ".vercel", ".turbo", "evals"}
SOURCE_EXT = {".tsx", ".jsx", ".ts", ".js", ".mjs", ".mts", ".cjs"}

# Minimum security-patched versions (as of 2026-11-11; check https://nextjs.org/blog to update)
NEXT_PATCHED = {16: (16, 4, 5), 15: (15, 5, 29)}
REACT_PATCHED = {(19, 0): (19, 0, 9), (19, 1): (19, 1, 10), (19, 2): (19, 2, 9), (19, 3): (19, 3, 1)}

HOOK_RE = re.compile(
    r"\buse(State|Effect|LayoutEffect|Reducer|Ref|Transition|Optimistic|ActionState|FormStatus|"
    r"DeferredValue|SyncExternalStore|EffectEvent|Context|Router|Pathname|SearchParams|Params)\s*\("
)
EVENT_RE = re.compile(r"\bon(Click|Change|Submit|Input|KeyDown|KeyUp|MouseEnter|MouseLeave|Focus|Blur)\s*=\s*\{")
AUTH_RE = re.compile(
    r"\b(auth\w*|get\w*[Ss]ession|\w*[Ss]ession\w*|verify\w*|require\w*|assert\w*|ensure\w*|authorize\w*|"
    r"currentUser|getUser|getCurrentUser|validateRequest|can[A-Z]\w*|is(Admin|Authenticated|Authorized)\w*)\s*\("
)
SECRET_CRIT = re.compile(r"SECRET|PRIVATE|PASSWORD|PASSWD|DATABASE_URL|DB_URL|SERVICE_ROLE|CLIENT_SECRET")
SECRET_HIGH = re.compile(r"TOKEN|API_KEY|APIKEY|ACCESS_KEY|AUTH_KEY")
SECRET_OK = re.compile(r"PUBLISHABLE|ANON|PUBLIC_KEY|SITE_KEY|MEASUREMENT|GA_ID|ANALYTICS")


@dataclass
class Finding:
    rule: str
    severity: str
    item: int
    file: str
    line: int
    message: str


def strip_comments(src: str) -> str:
    """Replace comments with spaces (preserving strings, template literals, positions, and newlines)."""
    out = []
    i, n = 0, len(src)
    mode = None  # None / quote char
    while i < n:
        c = src[i]
        if mode:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(src[i + 1])
                i += 2
                continue
            if c == mode:
                mode = None
            i += 1
            continue
        if c in "'\"`":
            mode = c
            out.append(c)
            i += 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j == -1 else j
            out.append(" " * (j - i))
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append(re.sub(r"[^\n]", " ", src[i:j]))
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


def match_close(text: str, open_pos: int, open_ch: str = "{", close_ch: str = "}") -> int:
    """Return the index of the closing bracket matching open_pos, skipping strings, or len(text)."""
    depth, i, n, mode = 0, open_pos, len(text), None
    while i < n:
        c = text[i]
        if mode:
            if c == "\\":
                i += 2
                continue
            if c == mode:
                mode = None
            i += 1
            continue
        if c in "'\"`":
            mode = c
        elif c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n


def has_directive(text: str, name: str) -> bool:
    """Check for a top-of-file 'use client' / 'use server' / 'use cache' directive (after comments/whitespace)."""
    m = re.match(r"\s*(['\"])(use [a-z: ]+)\1", text)
    return bool(m and m.group(2).strip() == name)


def parse_version(spec: str | None):
    if not spec or spec.startswith(("npm:", "workspace:", "file:", "link:", "git", "http")):
        return None
    if spec.strip() in ("latest", "*", "next", "canary", "rc", "beta"):
        return ("latest",)
    m = re.search(r"(\d+)(?:\.(\d+|x))?(?:\.(\d+|x))?", spec)
    if not m:
        return None
    p0 = int(m.group(1))
    p1 = int(m.group(2)) if m.group(2) and m.group(2).isdigit() else 0
    p2 = int(m.group(3)) if m.group(3) and m.group(3).isdigit() else 0
    return (p0, p1, p2)


class Checker:
    def __init__(self, root: str, excludes: set[str], max_files: int):
        self.root = root
        self.excludes = excludes
        self.max_files = max_files
        self.findings: list[Finding] = []
        self.files_scanned = 0
        self.is_next = False
        self.next_ver = None
        self._ts_major: int | None = None
        self.cache_components = False
        self.use_cache_locations = []  # (path, line)
        self.unstable_cache_locations = []

    def add(self, rule, sev, item, path, line, msg):
        rel = os.path.relpath(path, self.root) if os.path.isabs(path) or os.path.exists(path) else path
        self.findings.append(Finding(rule, sev, item, rel, line, msg))

    @staticmethod
    def ln(text: str, pos: int) -> int:
        return text.count("\n", 0, pos) + 1

    def next_at_least(self, *v) -> bool:
        return self.next_ver is not None and (self.next_ver == ("latest",) or self.next_ver >= v)

    def adjust_for_next16(self, sev: str, msg: str):
        """Next 16 breaking change: keep severity on 16+, downgrade as migration note on 15, low on <=14."""
        if self.next_ver is None or self.next_at_least(16, 0, 0):
            return sev, msg
        down = {"critical": "high", "high": "medium", "medium": "low", "low": "low"}[sev]
        return (down if self.next_ver[0] == 15 else "low"), "(Required when migrating to Next 16) " + msg

    # ---------- package.json / lock ----------
    def load_locked_versions(self):
        """Return resolved versions from lockfile if present, else empty dict."""
        res = {}
        lock = os.path.join(self.root, "package-lock.json")
        if os.path.isfile(lock):
            with contextlib.suppress(OSError, ValueError):
                with open(lock, encoding="utf-8") as f:
                    data = json.load(f)
                packages = data.get("packages") if isinstance(data, dict) else None
                if isinstance(packages, dict):
                    for name in ("next", "react", "react-dom", "typescript"):
                        entry = packages.get(f"node_modules/{name}")
                        v = entry.get("version") if isinstance(entry, dict) else None
                        if isinstance(v, str) and v:
                            res[name] = v
        return res

    def _check_next_dep(self, deps, path, line_for, ver) -> None:
        if "next" not in deps:
            return
        self.is_next = True
        v, shown = ver("next")
        self.next_ver = v
        if not (v and len(v) == 3):
            return
        major = v[0]
        if major <= 14:
            self.add(
                "next-eol",
                "critical",
                2,
                path,
                line_for("next"),
                f"next {shown} is EOL (<=14) with no security fixes. Upgrade to >=15.5.29 or >=16.4.5",
            )
        elif major in NEXT_PATCHED and v < NEXT_PATCHED[major]:
            need = ".".join(map(str, NEXT_PATCHED[major]))
            self.add(
                "next-vulnerable",
                "critical",
                2,
                path,
                line_for("next"),
                f"next {shown} is below the security-patched baseline {need} (2026-10/11 RCE, cache leak, etc.). Upgrade immediately",
            )

    def _check_react_deps(self, deps, path, line_for, ver) -> None:
        for name in ("react", "react-dom"):
            if name not in deps:
                continue
            v, shown = ver(name)
            if not v or len(v) != 3:
                continue
            if v[0] < 19:
                self.add(
                    "react-old",
                    "medium",
                    4,
                    path,
                    line_for(name),
                    f"{name} {shown} is 18 or older. React 19 patterns (ref as prop, Actions, etc.) are unavailable. Consider upgrading to 19",
                )
            elif (v[0], v[1]) in REACT_PATCHED and v < REACT_PATCHED[(v[0], v[1])]:
                need = ".".join(map(str, REACT_PATCHED[(v[0], v[1])]))
                sev = "critical" if self.is_next or any(k.startswith("react-server-dom") for k in deps) else "low"
                self.add(
                    "react-vulnerable",
                    sev,
                    2,
                    path,
                    line_for(name),
                    f"{name} {shown} is below the RSC security-patched baseline {need} (Critical when using Server Components)",
                )

    @staticmethod
    def _merge_package_deps(pkg: dict) -> dict[str, str]:
        deps: dict[str, str] = {}
        for key in ("devDependencies", "dependencies"):
            section = pkg.get(key)
            if isinstance(section, dict):
                deps.update({k: v for k, v in section.items() if isinstance(v, str)})
        return deps

    def _check_package_scripts(self, pkg: dict, path: str, line_for) -> None:
        scripts = pkg.get("scripts")
        if not isinstance(scripts, dict):
            return
        for sname, cmd in scripts.items():
            if re.search(r"\bnext\s+lint\b", str(cmd)):
                sev, msg = self.adjust_for_next16(
                    "medium",
                    f"next lint in scripts.{sname} was removed in Next 16 (use eslint .; codemod: next-lint-to-eslint-cli)",
                )
                self.add("next-lint-removed", sev, 67, path, line_for(sname), msg)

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
        except (OSError, ValueError) as e:
            self.add("package-json-invalid", "medium", 1, path, 1, f"Unable to read package.json: {e}")
            return
        deps = self._merge_package_deps(pkg)
        locked = self.load_locked_versions()

        def line_for(name):
            m = re.search(rf'"{re.escape(name)}"\s*:', text)
            return self.ln(text, m.start()) if m else 1

        def ver(name):
            if name in locked:
                return parse_version(locked[name]), f"{locked[name]} (lock)"
            spec = deps.get(name)
            label = (
                " (package.json)"
                if spec and re.fullmatch(r"\d+\.\d+\.\d+", spec.strip())
                else " (package.json range lower bound)"
            )
            return parse_version(spec), (f"{spec}{label}" if spec else None)

        self._check_next_dep(deps, path, line_for, ver)
        self._check_react_deps(deps, path, line_for, ver)
        self._check_package_scripts(pkg, path, line_for)
        ts, _ = ver("typescript") if "typescript" in deps else (None, None)
        self._ts_major = ts[0] if ts and len(ts) == 3 else None

    # ---------- next.config ----------
    def _inspect_next_config(self, path: str, text: str) -> None:
        if re.search(r"\bcacheComponents\s*:\s*true", text):
            self.cache_components = True
        for m in re.finditer(r"\b(serverRuntimeConfig|publicRuntimeConfig)\b", text):
            sev, msg = self.adjust_for_next16(
                "high",
                f"{m.group(1)} was removed in Next 16. Replace with environment variables (after await connection() on the server)",
            )
            self.add("runtime-config-removed", sev, 3, path, self.ln(text, m.start()), msg)
        for m in re.finditer(r"\beslint\s*:\s*\{", text):
            sev, msg = self.adjust_for_next16(
                "low", "The eslint option in next.config was removed in Next 16 (run ESLint CLI separately)"
            )
            self.add("next-config-eslint", sev, 67, path, self.ln(text, m.start()), msg)
        for m in re.finditer(r"\b(dynamicIO|ppr)\s*:", text):
            self.add(
                "experimental-removed",
                "medium",
                49,
                path,
                self.ln(text, m.start()),
                f"experimental.{m.group(1)} was removed in Next 16 (replaced by cacheComponents; requires decision due to behavioral changes)",
            )
        for m in re.finditer(r"\bdomains\s*:\s*\[", text):
            self.add(
                "images-domains",
                "low",
                62,
                path,
                self.ln(text, m.start()),
                "images.domains is deprecated. Use remotePatterns with explicit protocol, hostname, and pathname",
            )
        for m in re.finditer(r"\b(dangerouslyAllowLocalIP|dangerouslyAllowSVG)\s*:\s*true", text):
            self.add(
                "images-dangerous",
                "medium",
                62,
                path,
                self.ln(text, m.start()),
                f"images.{m.group(1)} is enabled. Confirm it is necessary with full awareness of SSRF / SVG parser risks",
            )
        m = re.search(r"\buseTypeScriptCli\s*:\s*false", text)
        if m and self._ts_major is not None and self._ts_major >= 7:
            self.add(
                "ts7-api-checker",
                "high",
                5,
                path,
                self.ln(text, m.start()),
                "Setting useTypeScriptCli: false with TypeScript 7 causes next build to fail",
            )

    def check_next_config(self):
        for name in ("next.config.ts", "next.config.mjs", "next.config.js", "next.config.mts", "next.config.cjs"):
            path = os.path.join(self.root, name)
            if not os.path.isfile(path):
                continue
            self.is_next = True
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = strip_comments(f.read())
            except OSError as exc:
                print(f"warning: skipping unreadable config {path}: {exc}", file=sys.stderr)
                continue
            self._inspect_next_config(path, text)
            break

    # ---------- .env ----------
    def check_env_files(self):
        for name in sorted(os.listdir(self.root)):
            if not name.startswith(".env"):
                continue
            path = os.path.join(self.root, name)
            if not os.path.isfile(path):
                continue
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        m = re.match(r"\s*(NEXT_PUBLIC_[A-Z0-9_]+)\s*=", line)
                        if m:
                            self._check_public_secret_name(m.group(1), path, i)
            except OSError as exc:
                print(f"warning: skipping unreadable env file {path}: {exc}", file=sys.stderr)

    def _check_public_secret_name(self, var, path, line):
        rest = var[len("NEXT_PUBLIC_") :]
        if SECRET_OK.search(rest):
            return
        if SECRET_CRIT.search(rest):
            self.add(
                "public-secret",
                "critical",
                59,
                path,
                line,
                f"{var} looks like a secret but uses NEXT_PUBLIC_, which embeds it into client JS",
            )
        elif SECRET_HIGH.search(rest):
            self.add(
                "public-secret",
                "high",
                59,
                path,
                line,
                f"{var} is exposed to the client via NEXT_PUBLIC_. Verify it is intended to be public (if secret, remove prefix and use server-side only)",
            )

    # ---------- files ----------
    def iter_files(self):
        count = 0
        root_resolved = Path(self.root).resolve()
        for dirpath, dirnames, filenames in os.walk(root_resolved):
            dirnames[:] = [
                d
                for d in dirnames
                if d not in self.excludes and not d.startswith(".") and not (Path(dirpath) / d).is_symlink()
            ]
            for f in sorted(filenames):
                if os.path.splitext(f)[1] in SOURCE_EXT and not f.endswith(".d.ts"):
                    cand = Path(dirpath) / f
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

    def check_structure(self):
        if not self.is_next:
            return
        for base in ("", "src"):
            for mw in ("middleware.ts", "middleware.js"):
                path = os.path.join(self.root, base, mw)
                if os.path.isfile(path):
                    with open(path, encoding="utf-8", errors="replace") as f:
                        body = f.read()
                    edge = re.search(r"@vercel/edge|edge-config|runtime\s*:\s*['\"]edge|\bgeo\b|\bEdgeRuntime\b", body)
                    sev, msg = self.adjust_for_next16(
                        "medium",
                        "middleware is deprecated in Next 16. Migrate to proxy.ts (export function proxy, Node runtime only). "
                        "If it depends on edge-only features, keep middleware.ts and flag as a decision needed"
                        + (". This file appears to use edge-specific APIs" if edge else ""),
                    )
                    self.add("middleware-deprecated", sev, 3, path, 1, msg)
        app_dirs = [os.path.join(self.root, d) for d in ("app", "src/app") if os.path.isdir(os.path.join(self.root, d))]
        if self.next_ver is not None:
            for app in app_dirs:
                for dirpath, dirnames, filenames in os.walk(app):
                    dirnames[:] = [d for d in dirnames if d not in self.excludes]
                    if os.path.basename(dirpath).startswith("@") and not any(
                        re.match(r"default\.(tsx|jsx|ts|js)$", f) for f in filenames
                    ):
                        sev, msg = self.adjust_for_next16(
                            "high", "Parallel route slot is missing default.js (fails next build in Next 16)"
                        )
                        self.add("slot-default-missing", sev, 3, dirpath, 1, msg)

    def check_sources(self):
        for path in self.iter_files():
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    raw = f.read()
            except OSError as exc:
                print(f"warning: skipping unreadable file {path}: {exc}", file=sys.stderr)
                continue
            self.files_scanned += 1
            self.check_source(path, strip_comments(raw))
        if self.use_cache_locations and self.unstable_cache_locations:
            p, line = self.unstable_cache_locations[0]
            self.add(
                "use-cache-with-unstable-cache",
                "medium",
                47,
                p,
                line,
                "Both use cache and unstable_cache are used. Calling the same use cache function from inside unstable_cache "
                "leaked cache across tenants on unpatched versions (2026-11 advisory). Separate code paths or consolidate on use cache",
            )

    def _check_boundaries(self, path, base, stem, text, in_app, is_client, is_server_file) -> None:
        if self.is_next and in_app and not is_client and not is_server_file:
            m = HOOK_RE.search(text) or EVENT_RE.search(text)
            if m:
                self.add(
                    "missing-use-client",
                    "high",
                    37,
                    path,
                    self.ln(text, m.start()),
                    "This file under app/ uses hooks or event handlers without 'use client' (build error in Server Components). "
                    "Extract only the interactive part into a 'use client' leaf component",
                )
        if self.is_next and in_app and is_client and stem in ("layout", "page"):
            self.add(
                "client-page",
                "medium",
                37,
                path,
                1,
                f"Entire {base} is marked 'use client'. This forfeits server fetching and secret isolation and increases JS bundle size. Extract interactive leaves instead",
            )
        if self.is_next and is_client:
            for m in re.finditer(r"process\.env\.([A-Z0-9_]+)", text):
                var = m.group(1)
                if not var.startswith("NEXT_PUBLIC_") and var != "NODE_ENV":
                    self.add(
                        "client-env",
                        "high",
                        59,
                        path,
                        self.ln(text, m.start()),
                        f"Reading process.env.{var} in a 'use client' file (undefined/empty on the client; keep secrets on the server and pass only needed values)",
                    )
        for m in re.finditer(r"process\.env\.(NEXT_PUBLIC_[A-Z0-9_]+)", text):
            self._check_public_secret_name(m.group(1), path, self.ln(text, m.start()))

    @staticmethod
    def _has_top_level_comma(args: str) -> bool:
        depth = 0
        for ch in args:
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            elif ch == "," and depth == 0:
                return True
        return False

    def _check_next16_breaking(self, path, stem, text, in_app, is_client) -> None:
        if not self.is_next:
            return
        for m in re.finditer(r"\brevalidateTag\s*\(", text):
            close = match_close(text, m.end() - 1, "(", ")")
            args = text[m.end() : close]
            if args.strip() and not self._has_top_level_comma(args):
                sev, msg = self.adjust_for_next16(
                    "medium",
                    "Single-argument revalidateTag is deprecated in Next 16. Use revalidateTag(tag, 'max'), or updateTag(tag) in a Server Action for read-your-writes",
                )
                self.add("revalidate-tag-one-arg", sev, 48, path, self.ln(text, m.start()), msg)
        for m in re.finditer(r"(?<![\w.])(cookies|headers|draftMode)\s*\(\s*\)\s*\.", text):
            before = text[max(0, m.start() - 12) : m.start()]
            if "await" not in before and "use(" not in before:
                sev, msg = self.adjust_for_next16(
                    "high",
                    f"Calling {m.group(1)}() without await. Synchronous access was removed in Next 16 (use await {m.group(1)}())",
                )
                self.add("sync-request-api", sev, 3, path, self.ln(text, m.start()), msg)
        if in_app and stem in ("page", "layout", "route", "default") and not is_client:
            for m in re.finditer(r"(?<![\w.])(params|searchParams)\s*\.\s*[a-zA-Z_]\w*(?!\s*\()", text):
                before = text[max(0, m.start() - 30) : m.start()]
                if "await" in before or ".then" in text[m.start() : m.start() + 20]:
                    continue
                sev, msg = self.adjust_for_next16(
                    "medium",
                    f"Possible synchronous property access on {m.group(1)}. In Next 16 it is a Promise (const {{ ... }} = await {m.group(1)})",
                )
                self.add("sync-params", sev, 3, path, self.ln(text, m.start()), msg)
                break
        for m in re.finditer(r"<Image\b[^>]*?\spriority(\s|=|/|>)", text, re.S):
            sev, msg = self.adjust_for_next16(
                "low",
                'next/image priority prop is deprecated in Next 16. Use preload, or loading="eager" / fetchPriority="high"',
            )
            self.add("image-priority", sev, 63, path, self.ln(text, m.start()), msg)

    def _check_cache_components(self, path, text, in_app) -> None:
        if not self.is_next:
            return
        for m in re.finditer(r"\bunstable_cache\b", text):
            self.unstable_cache_locations.append((path, self.ln(text, m.start())))
            break
        file_level_cache = has_directive(text, "use cache")
        for m in re.finditer(r"(['\"])use cache\1", text):
            self.use_cache_locations.append((path, self.ln(text, m.start())))
            if file_level_cache and m.start() < 20:
                body, start = text, 0
            else:
                open_pos = text.rfind("{", 0, m.start())
                if open_pos == -1:
                    continue
                body = text[open_pos : match_close(text, open_pos) + 1]
                start = open_pos
            rm = re.search(r"(?<![\w.])(cookies|headers)\s*\(", body)
            if rm:
                self.add(
                    "runtime-api-in-use-cache",
                    "high",
                    46,
                    path,
                    self.ln(text, start + rm.start()),
                    f"Calling {rm.group(1)}() inside 'use cache' (causes an error). Read it outside and pass values as arguments, or use 'use cache: private'",
                )
            if not re.search(r"\bcacheLife\s*\(", body):
                self.add(
                    "use-cache-no-cachelife",
                    "medium",
                    45,
                    path,
                    self.ln(text, m.start()),
                    "'use cache' is missing cacheLife (falls back to the default profile). Specify an explicit lifetime",
                )
        if self.cache_components and in_app:
            for m in re.finditer(r"export\s+const\s+(dynamic|revalidate|fetchCache|dynamicParams|runtime)\s*=", text):
                self.add(
                    "segment-config-with-cache-components",
                    "high",
                    49,
                    path,
                    self.ln(text, m.start()),
                    f"export const {m.group(1)} is incompatible with cacheComponents (build error). Replace with use cache / cacheLife / Suspense",
                )

    def _check_server_actions(self, path, text, is_server_file) -> None:
        if is_server_file:
            for m in re.finditer(r"export\s+(?:default\s+)?async\s+function\s+(\w+)\s*\(", text):
                open_pos = text.find("{", match_close(text, m.end() - 1, "(", ")"))
                if open_pos == -1:
                    continue
                body = text[open_pos : match_close(text, open_pos) + 1]
                if not AUTH_RE.search(body):
                    destructive = re.search(
                        r"\.(delete|deleteMany|update|updateMany|upsert|create|destroy|remove)\s*\(", body
                    )
                    self.add(
                        "action-no-auth",
                        "critical" if destructive else "high",
                        56,
                        path,
                        self.ln(text, m.start()),
                        f"No auth/authorization call found in Server Action {m.group(1)} (reachable via direct POST). "
                        + (
                            "Mutates data, so Critical. "
                            if destructive
                            else "Verify whether this action is intentionally public. "
                        )
                        + "Call verifySession and check resource ownership inside the action",
                    )
            return
        for m in re.finditer(r"(['\"])use server\1", text):
            open_pos = text.rfind("{", 0, m.start())
            if open_pos == -1:
                continue
            body = text[open_pos : match_close(text, open_pos) + 1]
            if not AUTH_RE.search(body):
                self.add(
                    "action-no-auth",
                    "medium",
                    56,
                    path,
                    self.ln(text, m.start()),
                    "No auth/authorization call found in inline Server Action. Page-level checks do not protect the action",
                )

    def _check_error_and_xss(self, path, base, stem, text, in_app, is_client) -> None:
        if self.is_next and in_app and stem in ("error", "global-error"):
            if not is_client:
                self.add(
                    "error-not-client",
                    "high",
                    54,
                    path,
                    1,
                    f"{base} requires 'use client' (error boundaries must be Client Components)",
                )
            elif re.search(r"\breset\b", text) and not re.search(r"\bretry\b", text) and self.next_at_least(16, 3, 0):
                self.add(
                    "error-reset",
                    "low",
                    54,
                    path,
                    1,
                    "In Next 16.3+, retry (refetches and re-renders) is recommended over reset (which does not refetch)",
                )

        for m in re.finditer(r"dangerouslySetInnerHTML", text):
            self.add(
                "dangerously-set-inner-html",
                "high",
                60,
                path,
                self.ln(text, m.start()),
                "Uses dangerouslySetInnerHTML. Critical if content is user-controlled (must sanitize); Low if trusted static HTML",
            )
        for m in re.finditer(r"\b(href|src)\s*=\s*\{?\s*['\"`]\s*javascript:", text, re.I):
            self.add(
                "javascript-url",
                "high",
                60,
                path,
                self.ln(text, m.start()),
                "Uses a javascript: URL. React 19 throws on these. Replace with an event handler",
            )

    def _check_react_effects(self, path, text) -> None:
        for m in re.finditer(r"\buseEffect\s*\(\s*(?:async\s*)?\(\s*\)\s*=>\s*\{", text):
            open_pos = m.end() - 1
            close = match_close(text, open_pos)
            body = text[open_pos + 1 : close]
            first = body.strip()
            if re.match(r"set[A-Z]\w*\s*\(", first) and not re.match(r"set(Timeout|Interval)\b", first):
                self.add(
                    "set-state-in-effect",
                    "medium",
                    15,
                    path,
                    self.ln(text, m.start()),
                    "Synchronous setState at the top of an Effect. Compute derived values during render, use key to reset, or move event logic to a handler",
                )
            if (
                re.search(r"\bfetch\s*\(|\.then\s*\(|\bawait\b", body)
                and not re.search(r"\breturn\s*(\(\s*\)\s*=>|function|\w+\.abort|\(\)\s*\{)", body)
                and "AbortController" not in body
                and "ignore" not in body
                and "cancel" not in body
            ):
                self.add(
                    "effect-fetch-no-cleanup",
                    "medium",
                    20,
                    path,
                    self.ln(text, m.start()),
                    "Fetching in an Effect without cleanup. Stale responses can overwrite newer results (use AbortController or an ignore flag)",
                )

    def _check_react_patterns(self, path, text, is_jsx) -> None:
        for m in re.finditer(r"\.map\s*\(\s*\(?\s*\w+\s*,\s*(\w+)\s*\)?\s*=>", text):
            idx = m.group(1)
            seg = text[m.end() : m.end() + 400]
            km = re.search(rf"key\s*=\s*\{{\s*{re.escape(idx)}\s*\}}", seg)
            if km:
                self.add(
                    "index-key",
                    "low",
                    11,
                    path,
                    self.ln(text, m.end() + km.start()),
                    f"Using array index ({idx}) as key. High if the list can reorder or insert items. Use a stable ID",
                )
        for m in re.finditer(
            r"^([ \t]+)(?:function\s+([A-Z]\w*)\s*\(|const\s+([A-Z]\w*)\s*=\s*(?:\([^)]*\)|\w+)\s*=>)", text, re.M
        ):
            name = m.group(2) or m.group(3)
            outer = text[: m.start()]
            if re.search(r"(function\s+[A-Z]\w*\s*\(|const\s+[A-Z]\w*\s*=)", outer) and is_jsx:
                self.add(
                    "nested-component",
                    "medium",
                    10,
                    path,
                    self.ln(text, m.start()),
                    f"{name} may be defined inside another component (recreates component identity on every render, resetting state). Move to top level",
                )
        for m in re.finditer(r"\bforwardRef\s*[<(]", text):
            self.add(
                "forward-ref",
                "low",
                13,
                path,
                self.ln(text, m.start()),
                "In React 19, ref is a regular prop. New components don't need forwardRef (no need to bulk-rewrite existing ones)",
            )
        for m in re.finditer(r"<\w+\.Provider\b", text):
            self.add(
                "context-provider",
                "low",
                13,
                path,
                self.ln(text, m.start()),
                "In React 19, you can render <Context value> directly (<Context.Provider> will be deprecated)",
            )
        for m in re.finditer(r"\b(ReactDOM\.render|ReactDOM\.hydrate|findDOMNode|unmountComponentAtNode)\s*\(", text):
            self.add(
                "react19-removed",
                "high",
                4,
                path,
                self.ln(text, m.start()),
                f"{m.group(1)} was removed in React 19 (use createRoot / hydrateRoot / ref)",
            )
        for m in re.finditer(r"\.\s*(propTypes|defaultProps)\s*=", text):
            self.add(
                "react19-props-meta",
                "medium",
                14,
                path,
                self.ln(text, m.start()),
                f"{m.group(1)} is ignored on function components in React 19 (use destructuring defaults and TypeScript types)",
            )
        for m in re.finditer(r"\bsuppressHydrationWarning\b", text):
            self.add(
                "suppress-hydration",
                "low",
                64,
                path,
                self.ln(text, m.start()),
                "Use suppressHydrationWarning only on a single element with an unavoidable mismatch (e.g., timestamps). Verify the root cause was addressed",
            )

    def check_source(self, path, text):
        rel = os.path.relpath(path, self.root).replace(os.sep, "/")
        base = os.path.basename(path)
        stem = os.path.splitext(base)[0]
        in_app = bool(re.match(r"(src/)?app/", rel))
        is_client = has_directive(text, "use client")
        is_server_file = has_directive(text, "use server")
        is_jsx = path.endswith((".tsx", ".jsx")) or bool(re.search(r"<[A-Za-z][\w.]*[\s>/]", text))

        self._check_boundaries(path, base, stem, text, in_app, is_client, is_server_file)
        self._check_next16_breaking(path, stem, text, in_app, is_client)
        self._check_cache_components(path, text, in_app)
        self._check_server_actions(path, text, is_server_file)
        self._check_error_and_xss(path, base, stem, text, in_app, is_client)
        if not is_jsx and not HOOK_RE.search(text):
            return
        self._check_react_effects(path, text)
        self._check_react_patterns(path, text, is_jsx)

    def run(self):
        self.check_package()
        self.check_next_config()
        if self.is_next:
            self.check_env_files()
        self.check_structure()
        self.check_sources()
        order = {s: i for i, s in enumerate(SEVERITIES)}
        self.findings.sort(key=lambda f: (-order[f.severity], f.file, f.line))
        return self.findings


def _render_output(fmt: str, root: str, checker: Checker, shown: list[Finding], summary: dict[str, int]) -> None:
    if fmt == "json":
        print(
            json.dumps(
                {
                    "target": root,
                    "next": checker.is_next,
                    "cacheComponents": checker.cache_components,
                    "files_scanned": checker.files_scanned,
                    "summary": summary,
                    "findings": [asdict(f) for f in shown],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    kind = "Next.js" if checker.is_next else "React"
    print(f"check_react: {root} ({kind}, cacheComponents={checker.cache_components}, {checker.files_scanned} files)")
    for f in shown:
        print(f"[{f.severity.upper()}] Item {f.item} {f.rule} {f.file}:{f.line}\n    {f.message}")
    print("Total: " + ", ".join(f"{k} {v}" for k, v in summary.items()))
    if not shown:
        print("No findings (heuristic scan only; manual review with the checklist is still required)")


def main(argv=None):
    doc = __doc__ or ""
    ap = argparse.ArgumentParser(
        description=doc.split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=doc.split("\n", 2)[2],
    )
    ap.add_argument("target", help="Project directory (where package.json lives)")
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
        print(f"error: not a directory: {args.target}", file=sys.stderr)
        return 2
    checker = Checker(root, DEFAULT_EXCLUDES | set(args.exclude), args.max_files)
    try:
        findings = checker.run()
    except OSError as e:
        print(f"error: failed during scan: {e}", file=sys.stderr)
        return 2
    min_i = SEVERITIES.index(args.min_severity)
    shown = [f for f in findings if SEVERITIES.index(f.severity) >= min_i]
    summary = {s: sum(1 for f in shown if f.severity == s) for s in reversed(SEVERITIES)}
    _render_output(args.format, root, checker, shown, summary)
    return 1 if shown else 0


if __name__ == "__main__":
    sys.exit(main())

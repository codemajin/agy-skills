#!/usr/bin/env python3
"""check_html.py - Static HTML checker (Python standard library only)

Self-verification tool for the effective-html skill. Detects mechanically
checkable issues across document semantics, accessibility, markup-layer
security, performance, and forms.

Usage:
  python3 check_html.py page.html [more.html ...]
  python3 check_html.py --format json templates/*.html
  python3 check_html.py --ignore PERF003,DOC006 page.html
  python3 check_html.py --list-rules

Exit codes:
  0 = no findings
  1 = findings reported
  2 = input error (missing/unreadable file or invalid arguments)

Notes:
- Uses regex and html.parser for lightweight static checks; does not evaluate
  browser rendering or CSS.
- Skips checks on attribute values containing template syntax ({{ }}, {% %}, <% %>).
- JSX / Vue SFCs are out of scope (use html-validate or html-eslint).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path

RULES: dict[str, tuple[str, str]] = {
    # id: (severity, description)
    "DOC001": (
        "medium",
        "<html> is missing a lang attribute (needed for screen-reader language detection; WCAG 3.1.1)",
    ),
    "DOC002": ("low", "<meta charset> is missing or not the first element in <head>"),
    "DOC003": ("low", "<meta name=viewport> is missing"),
    "DOC004": ("medium", "viewport disables zooming (user-scalable=no or maximum-scale<2; WCAG 1.4.4)"),
    "DOC005": ("low", "Multiple visible <main> elements (keep only one non-hidden <main>)"),
    "DOC006": ("low", "Skipped heading level (e.g., h2 followed by h4)"),
    "DOC007": ("low", "Obsolete/deprecated element used (center, font, marquee, etc.)"),
    "DOC008": ("medium", "Duplicate id attribute (breaks label[for] and aria-* references)"),
    "DOC009": ("low", "<title> is missing or empty"),
    "A11Y001": ("high", '<img> is missing alt attribute (use alt="" if decorative)'),
    "A11Y002": ("high", "Non-interactive element (div/span/etc.) has onclick handler; use <button> or <a href>"),
    "A11Y003": ("medium", "Positive tabindex breaks focus order (use only 0 or -1)"),
    "A11Y004": ("low", "<dialog> should not have a tabindex attribute"),
    "A11Y005": ("high", "Form control has no accessible label (<label>, aria-label, or aria-labelledby)"),
    "A11Y006": ("medium", "<iframe> is missing a title attribute"),
    "A11Y007": ("high", 'Focusable element has aria-hidden="true" or role=presentation/none'),
    "A11Y008": ("medium", "<a> without href used as a click control (use <button>)"),
    "A11Y009": ("medium", "Button or link has no accessible name (no text, aria-label, or image with alt)"),
    "SEC001": ("medium", "Inline event handler attribute (on*); incompatible with strict CSP (use addEventListener)"),
    "SEC002": ("high", "javascript: URL in href / src / action / formaction"),
    "SEC003": (
        "medium",
        "Inline <script> without nonce or matching meta CSP hash (blocked by strict CSP; use --ignore SEC003 if allowed via HTTP header hash)",
    ),
    "SEC004": ("medium", "Third-party script or stylesheet is missing integrity (SRI)"),
    "SEC005": ("medium", "Third-party resource with integrity is missing crossorigin (SRI verification will fail)"),
    "SEC006": ("medium", "<iframe> is missing sandbox attribute (third-party origin or srcdoc)"),
    "SEC007": (
        "medium",
        "sandbox combines allow-scripts and allow-same-origin (same-origin frames can escape sandbox)",
    ),
    "SEC008": (
        "medium",
        "<meta> CSP contains frame-ancestors / report-uri / sandbox (ignored in <meta>; send via HTTP header)",
    ),
    "SEC009": ("high", "CSP contains 'unsafe-inline' (without nonce/hash) or 'unsafe-eval'"),
    "SEC010": ("medium", "Insecure http:// subresource or form action (mixed content / plaintext transmission)"),
    "SEC011": (
        "medium",
        "Inline script uses an HTML injection sink (innerHTML / outerHTML / insertAdjacentHTML / document.write); use textContent or setHTML / DOMPurify for untrusted values",
    ),
    "PERF001": (
        "high",
        "Likely LCP candidate image has loading=lazy (fetchpriority=high, hero-like class, or first content image)",
    ),
    "PERF002": ("low", "3 or more images have fetchpriority=high (limit to 1-2)"),
    "PERF003": ("low", "<img> is missing width or height (causes CLS)"),
    "PERF004": ("medium", "Synchronous external <script> in <head> (add defer, async, or type=module)"),
    "PERF005": ("medium", "unload handler breaks bfcache (use pagehide instead)"),
    "PERF006": ("low", "srcset uses w descriptors without a sizes attribute"),
    "FORM001": ("low", "Password input is missing autocomplete (current-password / new-password)"),
    "FORM002": ("low", "<button> inside <form> is missing type attribute (defaults to submit)"),
    "FORM003": ("low", "Password input uses autocomplete=off (ignored by most browsers; use a proper token)"),
}

SEVERITY_SORT_ORDER = {"high": 0, "medium": 1, "low": 2}
OBSOLETE = {
    "center",
    "font",
    "marquee",
    "blink",
    "big",
    "strike",
    "tt",
    "frame",
    "frameset",
    "acronym",
    "applet",
    "basefont",
    "dir",
    "isindex",
    "nobr",
}
NON_INTERACTIVE_CLICKABLE = {"div", "span", "li", "td", "tr", "p", "img", "section", "article", "label", "i", "svg"}
LABELABLE_SKIP_TYPES = {"hidden", "submit", "button", "reset", "image"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
TEMPLATE_RE = re.compile(r"\{\{|\{%|<%|\$\{|@\{|\[\[")
DATA_SCRIPT_TYPES = {"application/json", "application/ld+json", "text/template", "text/x-template", "text/html"}


@dataclass
class Finding:
    file: str
    line: int
    rule: str
    severity: str
    message: str
    detail: str = ""


def is_templated(value: str | None) -> bool:
    return bool(value) and bool(TEMPLATE_RE.search(value))


def is_cross_origin(url: str | None) -> bool:
    if not url or is_templated(url):
        return False
    u = url.strip().lower()
    return u.startswith("http://") or u.startswith("https://") or u.startswith("//")


class Checker(HTMLParser):
    def __init__(self, filename: str, ignore: set[str]):
        super().__init__(convert_charrefs=True)
        self.file = filename
        self.ignore = ignore
        self.findings: list[Finding] = []
        self.stack: list[str] = []
        self.has_html = False
        self.html_lang = None
        self.in_head = False
        self.seen_body = False
        self.head_first_tag_seen = False
        self.charset_ok = False
        self.charset_seen = False
        self.viewport_seen = False
        self.title_text: str | None = None
        self.in_title = False
        self.main_count = 0
        self.last_heading = 0
        self.ids: dict[str, int] = {}
        self.label_for_ids: set[str] = set()
        self.controls: list[tuple[int, str, dict, bool]] = []  # (line, tag, attrs, wrapped_in_label)
        self.label_depth = 0
        self.form_depth = 0
        self.first_body_img_seen = False
        self.high_fetchpriority_count = 0
        self.current_script: dict | None = None
        self.script_buf: list[str] = []
        # accessible-name tracking for button / a[href]
        self.name_stack: list[dict] = []
        self.csp_hashes: set[str] = set()
        self.pending_inline_scripts: list[tuple[int, str, str]] = []  # (line, label, body) inline scripts without nonce

    # ---- helpers ----
    def add(self, rule: str, line: int, detail: str = ""):
        if rule in self.ignore:
            return
        sev, msg = RULES[rule]
        self.findings.append(Finding(self.file, line, rule, sev, msg, detail))

    @property
    def line(self) -> int:
        return self.getpos()[0]

    def _update_document_section(self, tag: str, a: dict[str, str], ln: int) -> None:
        if tag == "html":
            self.has_html = True
            self.html_lang = a.get("lang")
        elif tag == "head":
            self.in_head = True
        elif tag == "body":
            self.in_head = False
            self.seen_body = True
            if "onunload" in a:
                self.add("PERF005", ln, "<body onunload>")

        if self.in_head and tag != "head" and not self.head_first_tag_seen:
            self.head_first_tag_seen = True
            if tag == "meta" and "charset" in a:
                self.charset_ok = True

    def _update_accessible_name(self, tag: str, a: dict[str, str]) -> None:
        if not self.name_stack:
            return
        if (
            (tag == "img" and a.get("alt", "").strip())
            or (tag == "svg" and (a.get("aria-label") or a.get("aria-labelledby")))
            or (tag == "title" and "svg" in self.stack)
        ):
            self.name_stack[-1]["named"] = True

    # ---- parser callbacks ----
    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        ln = self.line
        self._common_attr_checks(tag, a, ln)
        self._update_document_section(tag, a, ln)

        handler = getattr(self, f"_start_{tag}", None)
        if handler:
            handler(a, ln)

        if tag in OBSOLETE:
            self.add("DOC007", ln, f"<{tag}>")

        if re.fullmatch(r"h[1-6]", tag):
            lvl = int(tag[1])
            if self.last_heading and lvl > self.last_heading + 1:
                self.add("DOC006", ln, f"h{self.last_heading} -> h{lvl}")
            self.last_heading = lvl

        self._update_accessible_name(tag, a)

        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1] == tag:
            self.handle_endtag(tag)

    def _close_name_stack_entry(self, tag: str) -> None:
        if tag in ("button", "a") and self.name_stack and self.name_stack[-1]["tag"] == tag:
            info = self.name_stack.pop()
            if not info["named"]:
                self.add("A11Y009", info["line"], f"<{tag}>")
            elif self.name_stack:
                self.name_stack[-1]["named"] = True

    def _pop_tag_stack(self, tag: str) -> None:
        if tag not in self.stack:
            return
        while self.stack:
            if self.stack.pop() == tag:
                break

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        elif tag == "title":
            self.in_title = False
        elif tag == "label":
            self.label_depth = max(0, self.label_depth - 1)
        elif tag == "form":
            self.form_depth = max(0, self.form_depth - 1)
        elif tag == "script" and self.current_script is not None:
            self._end_script("".join(self.script_buf))
            self.current_script = None
            self.script_buf = []
        self._close_name_stack_entry(tag)
        self._pop_tag_stack(tag)

    def handle_data(self, data):
        if self.in_title:
            self.title_text = (self.title_text or "") + data
        if self.current_script is not None:
            self.script_buf.append(data)
        if self.name_stack and data.strip():
            self.name_stack[-1]["named"] = True

    # ---- element handlers ----
    def _start_meta(self, a, ln):
        if "charset" in a:
            self.charset_seen = True
        name = a.get("name", "").lower()
        if name == "viewport":
            self.viewport_seen = True
            content = a.get("content", "").lower().replace(" ", "")
            m = re.search(r"maximum-scale=(\d+(?:\.\d+)?|\.\d+)", content)
            if "user-scalable=no" in content or "user-scalable=0" in content or (m and float(m.group(1)) < 2):
                self.add("DOC004", ln, a.get("content", ""))
        if a.get("http-equiv", "").lower() == "content-security-policy":
            self._check_csp(a.get("content", ""), ln)

    def _start_title(self, a, ln):
        self.in_title = True
        self.title_text = self.title_text or ""

    def _start_main(self, a, ln):
        if "hidden" not in a:
            self.main_count += 1
            if self.main_count == 2:
                self.add("DOC005", ln)

    def _start_img(self, a, ln):
        if "alt" not in a:
            self.add("A11Y001", ln, a.get("src", "")[:80])
        if "width" not in a or "height" not in a:
            self.add("PERF003", ln, a.get("src", "")[:80])
        lazy = a.get("loading", "").lower() == "lazy"
        high = a.get("fetchpriority", "").lower() == "high"
        if high:
            self.high_fetchpriority_count += 1
            if self.high_fetchpriority_count == 3:
                self.add("PERF002", ln)
        hint = " ".join([a.get("class", ""), a.get("id", ""), a.get("src", "")]).lower()
        decorative = bool(re.search(r"logo|icon|avatar|sprite|badge", hint)) or any(
            t in self.stack for t in ("header", "nav", "footer")
        )
        hero_like = bool(re.search(r"hero|banner|main-visual|mainvisual|\bkv\b|cover", hint))
        first_content = self.seen_body and not decorative and not self.first_body_img_seen
        if first_content:
            self.first_body_img_seen = True
        if lazy and (high or hero_like or first_content):
            why = (
                "fetchpriority=high"
                if high
                else (
                    "hero-like class/id"
                    if hero_like
                    else "first content image in body (safe to ignore if below the fold)"
                )
            )
            self.add("PERF001", ln, why)
        self._check_srcset(a, ln)
        self._check_http(a.get("src"), ln)

    def _start_source(self, a, ln):
        self._check_srcset(a, ln)

    def _start_iframe(self, a, ln):
        if not a.get("title", "").strip() and not a.get("aria-label") and "aria-hidden" not in a:
            self.add("A11Y006", ln, a.get("src", "")[:80])
        src = a.get("src")
        if "sandbox" not in a and ("srcdoc" in a or is_cross_origin(src)):
            self.add("SEC006", ln, (src or "srcdoc")[:80])
        if "sandbox" in a:
            toks = set(a["sandbox"].split())
            if {"allow-scripts", "allow-same-origin"} <= toks:
                self.add("SEC007", ln, a["sandbox"])
        self._check_http(src, ln)

    def _start_script(self, a, ln):
        typ = a.get("type", "").lower()
        src = a.get("src")
        self.current_script = {"line": ln, "attrs": a}
        self.script_buf = []
        if src:
            self._check_sri(src, a, ln)
            if (
                self.in_head
                and "defer" not in a
                and "async" not in a
                and typ != "module"
                and typ not in DATA_SCRIPT_TYPES
                and typ != "speculationrules"
            ):
                self.add("PERF004", ln, src[:80])
            self._check_http(src, ln)

    def _end_script(self, body: str):
        info = self.current_script
        if info is None:
            return
        a = info["attrs"]
        typ = a.get("type", "").lower()
        if not a.get("src") and body.strip() and typ not in DATA_SCRIPT_TYPES and "nonce" not in a:
            self.pending_inline_scripts.append(
                (info["line"], (typ or "classic") + ": " + body.strip()[:50].replace("\n", " "), body)
            )
        if not a.get("src") and typ not in DATA_SCRIPT_TYPES and typ != "speculationrules":
            m = re.search(r"\.(innerHTML|outerHTML)\s*\+?=|\.insertAdjacentHTML\s*\(|document\.write(ln)?\s*\(", body)
            if m:
                self.add("SEC011", info["line"], m.group(0))
        if re.search(r"addEventListener\(\s*['\"]unload['\"]|\bonunload\s*=", body):
            self.add("PERF005", info["line"], "unload handler in script")

    def _start_link(self, a, ln):
        rel = a.get("rel", "").lower().split()
        href = a.get("href")
        if "stylesheet" in rel or "modulepreload" in rel:
            self._check_sri(href, a, ln)
        if "stylesheet" in rel or "preload" in rel or "icon" in rel:
            self._check_http(href, ln)

    def _start_a(self, a, ln):
        if "href" not in a:
            if any(k.startswith("on") for k in a) or a.get("role") == "button":
                self.add("A11Y008", ln)
        else:
            self._push_name("a", a, ln)

    def _start_button(self, a, ln):
        if "select" in self.stack:
            return  # <button><selectedcontent> inside customizable <select> inherits the select's label
        if self.form_depth and "type" not in a:
            self.add("FORM002", ln)
        self._push_name("button", a, ln)

    def _start_form(self, a, ln):
        self.form_depth += 1
        self._check_http(a.get("action"), ln)

    def _start_label(self, a, ln):
        self.label_depth += 1
        if a.get("for"):
            self.label_for_ids.add(a["for"])

    def _start_input(self, a, ln):
        typ = a.get("type", "text").lower()
        if typ not in LABELABLE_SKIP_TYPES:
            self.controls.append((ln, "input", a, self.label_depth > 0))
        if typ == "button" and not (a.get("value") or a.get("aria-label")):
            self.add("A11Y009", ln, "<input type=button> has no value")
        if typ == "image" and "alt" not in a:
            self.add("A11Y001", ln, "<input type=image>")
        if typ == "password":
            ac = a.get("autocomplete")
            if ac is None:
                self.add("FORM001", ln)
            elif ac.strip().lower() == "off":
                self.add("FORM003", ln)

    def _start_select(self, a, ln):
        self.controls.append((ln, "select", a, self.label_depth > 0))

    def _start_textarea(self, a, ln):
        self.controls.append((ln, "textarea", a, self.label_depth > 0))

    def _start_dialog(self, a, ln):
        if "tabindex" in a:
            self.add("A11Y004", ln)

    # ---- shared checks ----
    def _push_name(self, tag, a, ln):
        named = bool(a.get("aria-label", "").strip() or a.get("aria-labelledby") or a.get("title", "").strip())
        if is_templated(" ".join(a.values())):
            named = True
        self.name_stack.append({"tag": tag, "line": ln, "named": named})

    def _common_attr_checks(self, tag, a, ln):
        if "id" in a and a["id"] and not is_templated(a["id"]):
            if a["id"] in self.ids:
                self.add("DOC008", ln, f'id="{a["id"]}" (first seen at line {self.ids[a["id"]]})')
            else:
                self.ids[a["id"]] = ln
        handlers = [k for k in a if k.startswith("on") and len(k) > 2]
        if handlers:
            self.add("SEC001", ln, f"<{tag} {' '.join(handlers)}>")
            if "onclick" in a and tag in NON_INTERACTIVE_CLICKABLE and a.get("role") not in ("button", "link"):
                self.add("A11Y002", ln, f"<{tag} onclick>")
            if "onunload" in a and tag != "body":
                self.add("PERF005", ln, f"<{tag} onunload>")
        for attr in ("href", "src", "action", "formaction", "xlink:href"):
            v = a.get(attr)
            if v and re.match(r"^\s*javascript:", v, re.I):
                self.add("SEC002", ln, f'{attr}="{v[:40]}"')
        ti = a.get("tabindex")
        if ti and re.fullmatch(r"\s*[1-9][0-9]*\s*", ti):
            self.add("A11Y003", ln, f'<{tag} tabindex="{ti.strip()}">')
        focusable = (
            tag in ("button", "select", "textarea")
            or (tag == "a" and "href" in a)
            or (tag == "input" and a.get("type", "").lower() != "hidden")
            or (ti is not None and ti.strip() not in ("", "-1"))
        ) and "disabled" not in a
        if focusable and (a.get("aria-hidden", "").lower() == "true" or a.get("role") in ("presentation", "none")):
            self.add("A11Y007", ln, f"<{tag}>")

    def _check_srcset(self, a, ln):
        srcset = a.get("srcset", "")
        if srcset and re.search(r"\s\d+w\s*(,|$)", srcset) and "sizes" not in a:
            self.add("PERF006", ln)

    def _check_sri(self, url: str | None, a: dict[str, str], ln: int) -> None:
        if not url or not is_cross_origin(url):
            return
        if "integrity" not in a:
            self.add("SEC004", ln, url[:80])
        elif "crossorigin" not in a:
            self.add("SEC005", ln, url[:80])

    def _check_http(self, url, ln):
        if (
            url
            and url.strip().lower().startswith("http://")
            and not re.match(r"http://(localhost|127\.0\.0\.1)", url.strip(), re.I)
        ):
            self.add("SEC010", ln, url[:80])

    def _check_csp(self, policy: str, ln: int):
        for h in re.findall(r"'(sha(?:256|384|512)-[A-Za-z0-9+/=_-]+)'", policy):
            self.csp_hashes.add(h)
        p = policy.lower()
        bad = [d for d in ("frame-ancestors", "report-uri", "sandbox") if re.search(rf"(^|;)\s*{d}\b", p)]
        if bad:
            self.add("SEC008", ln, ", ".join(bad))
        for directive in re.split(r";", p):
            parts = directive.split()
            if not parts or parts[0] not in ("script-src", "default-src", "script-src-elem", "script-src-attr"):
                continue
            has_nonce_hash = any(t.startswith("'nonce-") or t.startswith("'sha") for t in parts)
            if "'unsafe-inline'" in parts and not has_nonce_hash:
                self.add("SEC009", ln, f"{parts[0]} 'unsafe-inline'")
            if "'unsafe-eval'" in parts:
                self.add("SEC009", ln, f"{parts[0]} 'unsafe-eval'")

    def _is_hash_allowed(self, body: str) -> bool:
        if not self.csp_hashes:
            return False
        data = body.encode("utf-8")
        for alg in ("sha256", "sha384", "sha512"):
            digest = base64.b64encode(hashlib.new(alg, data).digest()).decode()
            if f"{alg}-{digest}" in self.csp_hashes:
                return True
        return False

    def _check_document_metadata(self) -> None:
        if not self.has_html:
            return
        if not (self.html_lang or "").strip():
            self.add("DOC001", 1)
        if not self.charset_seen or not self.charset_ok:
            self.add("DOC002", 1)
        if not self.viewport_seen:
            self.add("DOC003", 1)
        if not (self.title_text or "").strip():
            self.add("DOC009", 1)

    def _check_unlabeled_controls(self) -> None:
        for ln, tag, a, wrapped in self.controls:
            named = (
                wrapped
                or (a.get("id") and a["id"] in self.label_for_ids)
                or a.get("aria-label", "").strip()
                or a.get("aria-labelledby")
                or a.get("title", "").strip()
                or is_templated(a.get("id"))
            )
            if not named:
                self.add("A11Y005", ln, f'<{tag} name="{a.get("name", "")}">')

    # ---- finalize ----
    def finish(self):
        if self.current_script is not None:
            self._end_script("".join(self.script_buf))
        for ln, label, body in self.pending_inline_scripts:
            if not self._is_hash_allowed(body):
                self.add("SEC003", ln, label)
        self._check_document_metadata()
        self._check_unlabeled_controls()


def check_file(path: Path, ignore: set[str]) -> list[Finding]:
    text = path.read_text(encoding="utf-8", errors="replace")
    # Replace template block tags (<% %>, {% %}, {# #}) with spaces so they are not parsed as HTML tags (preserving line numbers)
    text = re.sub(r"<%.*?%>|\{%.*?%\}|\{#.*?#\}", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    c = Checker(str(path), ignore)
    c.feed(text)
    c.close()
    c.finish()
    return sorted(c.findings, key=lambda f: (f.file, f.line, SEVERITY_SORT_ORDER[f.severity], f.rule))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Static HTML checker (effective-html skill). Exit codes: 0=no findings, 1=findings, 2=input error",
    )
    ap.add_argument("files", nargs="*", help="HTML files (or templates) to check")
    ap.add_argument("--format", choices=["text", "json"], default="text", help="Output format (default: text)")
    ap.add_argument("--ignore", default="", help="Comma-separated rule IDs to ignore (e.g., PERF003,DOC006)")
    ap.add_argument("--list-rules", action="store_true", help="List all rules and exit")
    args = ap.parse_args(argv)

    if args.list_rules:
        for rid, (sev, desc) in RULES.items():
            print(f"{rid}\t{sev}\t{desc}")
        return 0
    if not args.files:
        print("error: specify at least one file to check (see --help)", file=sys.stderr)
        return 2
    ignore = {r.strip().upper() for r in args.ignore.split(",") if r.strip()}
    unknown = ignore - RULES.keys()
    if unknown:
        print(f"error: unknown rule ID(s): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2

    findings: list[Finding] = []
    for f in args.files:
        p = Path(f)
        if not p.is_file():
            print(f"error: file not found: {f}", file=sys.stderr)
            return 2
        try:
            findings.extend(check_file(p, ignore))
        except (OSError, UnicodeError) as e:
            print(f"error: cannot read {f}: {e}", file=sys.stderr)
            return 2

    if args.format == "json":
        print(json.dumps([asdict(x) for x in findings], ensure_ascii=False, indent=2))
    else:
        for x in findings:
            d = f" -- {x.detail}" if x.detail else ""
            print(f"{x.file}:{x.line}: [{x.severity}] {x.rule} {x.message}{d}")
        counts = {s: sum(1 for x in findings if x.severity == s) for s in ("high", "medium", "low")}
        print(f"\n{len(findings)} finding(s) (high {counts['high']} / medium {counts['medium']} / low {counts['low']})")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

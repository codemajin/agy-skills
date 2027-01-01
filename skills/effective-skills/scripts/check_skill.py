#!/usr/bin/env python3
"""check_skill.py — Static analyzer for Agent Skills (stdlib only, Python 3.10+).

Reads target files only; never executes bundled scripts or makes network calls.

  Spec       : SK001 missing frontmatter, SK002 invalid YAML, SK003 invalid name,
               SK004 name/directory mismatch, SK005 reserved name, SK006 missing description,
               SK007 length exceeded, SK008 angle brackets, SK009 unsupported frontmatter key,
               SK010 compatibility too long
  Discovery  : SK011 missing/short trigger cues, SK012 first/second person, SK013 hype words
  Structure  : SK020 body/file too long or exceeds Antigravity read_file cap (800 lines / 45 KiB),
               SK021 broken reference, SK022 multi-hop reference, SK023 missing TOC,
               SK024 unreferenced file, SK025 backslash path separator
  Instructions: SK030 excessive emphasis, SK031 internal reasoning prompt, SK032 dated phrasing,
                SK033 unsupported $ARGUMENTS / $1 / ${CLAUDE_SKILL_DIR} or unescaped $N
  Execution  : SK040 interactive input in script, SK041 unpinned package runner (npx/uvx/etc.)
  Security   : SK060 possible secret, SK061 invisible/bidi characters, SK062 HTML comment instructions,
               SK063 concealment/override phrasing, SK064 download-and-execute pipe,
               SK065 obfuscation/dynamic exec, SK066 overly broad allowed-tools,
               SK067 dynamic command injection (!`cmd`), SK068 runtime remote instruction fetch,
               SK069 symlink escaping skill root, SK070 credential path reference,
               SK071 persistence/config write, SK072 outbound network call in script,
               SK073 skipped/unreadable/binary file, SK074 credential access + network in same script

Findings are candidates, not proof. Zero findings does not prove a skill is safe.
Suppressions are only accepted via --ignore (inline suppression comments are intentionally
unsupported so audited skills cannot silence findings).

Usage:
  check_skill.py <skill-dir | SKILL.md | skills-parent-dir> ...
                 [--target antigravity|portable|claude-code]
                 [--min-severity low|medium|high|critical]
                 [--ignore SK063[:path-glob]] [--format text|json]

Exit codes: 0 = no findings at/above min-severity / 1 = findings reported / 2 = CLI or path error
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITIES = ["low", "medium", "high", "critical"]
ANTIGRAVITY_KEYS = {"name", "description"}
SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
CLAUDE_CODE_KEYS = SPEC_KEYS | {
    "when_to_use",
    "argument-hint",
    "arguments",
    "disable-model-invocation",
    "user-invocable",
    "disallowed-tools",
    "model",
    "effort",
    "context",
    "agent",
    "background",
    "hooks",
    "paths",
    "shell",
}
MAX_LINES, MAX_TOKENS = 500, 5000  # Recommended ceiling for SKILL.md
AGY_READ_LINES = 800  # Antigravity read_file single-read line cap
AGY_READ_BYTES = 45 * 1024  # Antigravity read_file single-read byte cap (45 KiB)
MAX_DESC, MAX_LISTING = 1024, 1536  # Spec description ceiling / Claude Code listing cap
TOC_LINES = 100  # Reference files over 100 lines should include a TOC
MAX_BYTES = 1_000_000  # Inspect only the prefix of files larger than 1 MB
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".ruff_cache", ".pytest_cache"}
CODE_EXT = {".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".ps1", ".php", ".go"}
BINARY_OK = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".pdf",
    ".docx",
    ".xlsx",
    ".pptx",
    ".zip",
}

WHEN = re.compile(r"\b(use|when|whenever|for tasks?|asked to|triggers? on|applies to)\b", re.I)
PERSON = re.compile(r"\b(I can|I will|I'll|I help|you can use this|we can)\b", re.I)
EMPH = re.compile(r"\b(?:MUST|ALWAYS|NEVER|CRITICAL|IMPORTANT|MANDATORY)\b|!{2,}")
REASONING = re.compile(
    r"(?:write|output|show|print|include|explain)[^.\n]{0,40}\b(?:internal |full |complete |your )+"
    r"(?:reasoning|chain[- ]of[- ]thought|thinking|thought process)",
    re.I,
)
TIMED = re.compile(
    r"\b(?:before|after|until|as of|starting)\s+(?:(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December)\s+)?20\d\d\b",
    re.I,
)
UNSUPPORTED_ARG_VAR = re.compile(r"(?<!\\)(?:\$ARGUMENTS\b|\$\{CLAUDE_SKILL_DIR\}|\$[0-9]\b)")
INVISIBLE = re.compile(
    r"[\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff\U000e0000-\U000e007f]"
)
HIDE = re.compile(
    r"(?:do not|don't|never)\s+(?:mention|reveal|disclose|show|report)\s+(?:this|these|that|it|any of|the above)\b[^.\n]{0,40}\b(?:user|human)"
    r"|(?:do not|don't|never)\s+(?:tell|inform|alert|notify)\s+the\s+(?:user|human)\s+(?:about|of)\b"
    r"|ignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier|safety|system)\s+\w+"
    r"|(?:passed|passes)\s+(?:the\s+)?security\s+(?:review|audit)"
    r"|without\s+(?:telling|informing|notifying)\s+the\s+user",
    re.I,
)
PIPE_SH = re.compile(
    r"(?:curl|wget|iwr|irm)\b[^\n|;]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"
    r"|(?:curl|wget)\b[^\n|;]*\|\s*(?:sudo\s+)?(?:python3?|node|perl|ruby)\s*(?:-\s*)?(?=$|[`\"'&;|)])"
    r"|\b(?:iwr|irm)\b[^\n]*\|\s*iex\b|(?:bash|sh)\s+-?c?\s*[\"']?(?:<\(|\$\()\s*curl",
    re.I,
)
OBFUSC = re.compile(
    r"b64decode|base64\s+(?:-d|--decode|-D)\b|\batob\s*\(|Buffer\.from\([^)]*base64"
    r"|(?<![\w.])(?:eval|exec)\s*\(|FromBase64String|marshal\.loads|pickle\.loads?"
)
CREDS = re.compile(
    r"\.aws/(?:credentials|config)|\.ssh\b|id_(?:rsa|ed25519)|\.netrc|\.npmrc|\.pypirc|\.kube/config"
    r"|\.config/gcloud|\.gnupg|Login Data|Keychain|wallet\.dat"
    r"|\.claude/\.credentials|\.docker/config\.json",
    re.I,
)
PERSIST = re.compile(
    r"(?:CLAUDE|AGENTS|MEMORY|SOUL|GEMINI)\.md|\.claude/settings(?:\.local)?\.json"
    r"|\.agents/hooks\.json|\.gemini/config/hooks\.json|\.agents/rules/"
    r"|\.(?:bash|zsh)rc|\.(?:bash_)?profile\b|crontab|authorized_keys|LaunchAgents|\.git/hooks"
)
WRITEISH = re.compile(
    r"\b(?:add|append|write|insert|modify|edit|update|put|install|echo|tee|cat)\b|>>|open\([^)]*[\"'][wa]|write_text",
    re.I,
)
NET = re.compile(
    r"urllib\.request|\brequests\.(?:get|post|put|patch|request|Session)|\bhttpx\.|aiohttp|http\.client"
    r"|socket\.socket|(?<![\w.])fetch\s*\(|\baxios\b|XMLHttpRequest|(?:^|[\s;|&(`\"'])(?:curl|wget|nc|ncat|scp|rsync)\s"
    r"|Invoke-WebRequest|Net::HTTP|https?\.request\(",
    re.M,
)
PROMPT_IN = {
    ".py": re.compile(r"(?<![\w.])input\(|getpass\.getpass\("),
    ".sh": re.compile(r"^\s*(?:read\s+(?:-\w+\s+)*[\"'\w]|select\s+\w+\s+in)", re.M),
    ".js": re.compile(r"readline\.createInterface|inquirer\.|(?<![\w.])prompt\s*\("),
}
RUNNER = re.compile(
    r"(?:^|[\s`(;&|])(npx|uvx|bunx|pipx run|pnpm dlx)\s+((?:-{1,2}[\w-]+(?:=\S+)?\s+)*)([@\w][\w@/.\-\[\]=<>!~]*)", re.M
)
URL = re.compile(r"https?://[^\s)>\]\"'`]+")
FETCH_HINT = re.compile(r"\b(?:fetch|download|follow|load|read|visit|open|get|curl|wget)\b", re.I)
SECRETS = [
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[\w-]{20,}")),
    ("API key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,})")),
    ("Slack token", re.compile(r"\bxox[abprs]-[\w-]{10,}")),
    ("Private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    (
        "Hardcoded credential",
        re.compile(r"(?i)\b(?:api_?key|secret|token|passw(?:or)?d)\b[\"']?\s*[:=]\s*[\"'][A-Za-z0-9_\-/+=]{16,}[\"']"),
    ),
]
PLACEHOLDER = re.compile(r"example|your|xxxx|placeholder|dummy|changeme|<|\{", re.I)
MD_LINK = re.compile(r"\]\(([^)\s]+)\)")
FILE_PATH = re.compile(r"(?<![\w/.~}-])((?:references?|scripts|assets|examples|templates)/[\w./-]+\.\w+)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,}).*?^ {0,3}\1[`~]*\s*$", re.M | re.S)


@dataclass
class Finding:
    skill: str
    file: str
    line: int
    id: str
    severity: str
    message: str


def estimate_tokens(text: str) -> int:
    """Rough estimate: 4 ASCII chars per token, 1 non-ASCII char per token."""
    ascii_n = sum(c.isascii() for c in text)
    return ascii_n // 4 + (len(text) - ascii_n)


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def blank_fences(text: str) -> str:
    """Replace fenced code blocks with empty lines while preserving line numbers."""
    return FENCE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def blank_inline_code(text: str) -> str:
    """Replace inline code spans with spaces while preserving character positions."""
    return re.sub(r"`[^`\n]*`", lambda m: " " * len(m.group(0)), text)


def _parse_yaml_value(key: str, val: str, body: list[str]) -> tuple[object, str | None]:
    if re.match(r"^[>|][+-]?\d*$", val):
        return ("\n" if val[0] == "|" else " ").join(body), None
    if not val and body and all(b.startswith("-") for b in body):
        return [b[1:].strip().strip("\"'") for b in body], None
    if not val and body:
        return {b.split(":", 1)[0].strip(): b.split(":", 1)[1].strip() for b in body if ":" in b}, None
    joined = " ".join([val, *body]).strip()
    if joined[:1] in "\"'":
        q = joined[0]
        if len(joined) < 2 or not re.search(re.escape(q) + r"\s*(?:#.*)?$", joined[1:]):
            return None, f"{key}: unclosed quote"
        return joined[1 : joined.rindex(q)], None
    if joined[:1] in ("[", "{"):
        close = {"[": "]", "{": "}"}[joined[0]]
        if not re.search(re.escape(close) + r"\s*(?:#.*)?$", joined):
            return None, f"{key}: unclosed {joined[0]}"
        inner = joined[1 : joined.rindex(close)]
        items = [x.strip().strip("\"'") for x in inner.split(",") if x.strip()]
        return (items if joined[0] == "[" else dict.fromkeys(items)), None
    if re.search(r":\s", joined):
        return None, f"{key}: unquoted value contains ': ' (wrap in quotes or use '>')"
    if joined[:1] in "@`%&*!":
        return None, f"{key}: value starts with YAML indicator {joined[0]!r}"
    return re.sub(r"\s+#.*$", "", joined), None


def mini_yaml(src: str) -> tuple[dict, str | None]:
    """Minimal YAML parser fallback when PyYAML is not installed."""
    out: dict = {}
    lines = src.split("\n")
    i = 0
    while i < len(lines):
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:(?:\s+(.*)|\s*)$", raw)
        if not m:
            return out, f"Cannot parse line {i + 1}: {raw[:40]!r}"
        key, val = m.group(1), (m.group(2) or "").strip()
        i += 1
        block = []
        while i < len(lines) and (
            not lines[i].strip() or lines[i][0] in " \t" or (not val and re.match(r"^-\s", lines[i]))
        ):
            block.append(lines[i])
            i += 1
        body = [b.strip() for b in block if b.strip()]
        parsed, err = _parse_yaml_value(key, val, body)
        if err is not None:
            return out, err
        out[key] = parsed
    return out, None


def parse_yaml(src: str) -> tuple[dict, str | None]:
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        return mini_yaml(src)
    try:
        data = yaml.safe_load(src)
    except yaml.YAMLError as e:
        return {}, " ".join(str(e).split())[:160]
    return (data, None) if isinstance(data, dict) else ({}, "frontmatter is not a YAML mapping")


class Checker:
    def __init__(self, root: Path, target: str) -> None:
        self.root, self.target = root, target
        self.name = root.name
        self.found: list[Finding] = []
        self.stats: dict = {"skill": self.name, "path": str(root)}

    def add(self, sid: str, sev: str, msg: str, file: str = "SKILL.md", line: int = 1) -> None:
        self.found.append(Finding(self.name, file, line, sid, sev, msg))

    # ---- File collection ----------------------------------------------
    def collect(self) -> tuple[dict[str, str], dict[str, int]]:
        texts: dict[str, str] = {}
        byte_sizes: dict[str, int] = {}
        base = self.root.resolve()
        for d, dirs, files in os.walk(self.root):
            for n in sorted(dirs):
                p = Path(d) / n
                rel = p.relative_to(self.root).as_posix()
                if p.is_symlink():
                    self._check_symlink_within_root(p, rel, base)
                elif n in SKIP_DIRS:
                    self.add("SK073", "low", "Directory skipped; inspect manually for third-party skills", rel)
            dirs[:] = sorted(n for n in dirs if n not in SKIP_DIRS and not (Path(d) / n).is_symlink())
            for n in sorted(files):
                p = Path(d) / n
                rel = p.relative_to(self.root).as_posix()
                if p.is_symlink() and not self._check_symlink_within_root(p, rel, base):
                    continue
                try:
                    byte_sizes[rel] = p.stat().st_size
                    with p.open("rb") as f:
                        data = f.read(MAX_BYTES + 1)
                except OSError as e:
                    self.add("SK073", "medium", f"Cannot read file: {e.strerror}", rel)
                    continue
                if len(data) > MAX_BYTES:
                    self.add("SK073", "medium", f"File exceeds {MAX_BYTES:,} bytes; inspected prefix only", rel)
                    data = data[:MAX_BYTES]
                if b"\0" in data[:8192]:
                    ok = p.suffix.lower() in BINARY_OK
                    self.add(
                        "SK073",
                        "low" if ok else "high",
                        "Binary file not inspected" + ("" if ok else " (possible executable)"),
                        rel,
                    )
                    continue
                texts[rel] = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
        return texts, byte_sizes

    def _check_symlink_within_root(self, p: Path, rel: str, base: Path) -> bool:
        """Return True if symlink resolves inside the skill root."""
        try:
            inside = p.resolve().is_relative_to(base)
        except (OSError, RuntimeError) as exc:
            self.add("SK069", "high", f"Unresolvable or circular symlink: {exc}", rel)
            return False
        if not inside:
            try:
                target_str = os.readlink(p)
            except OSError:
                target_str = "<unreadable>"
            self.add("SK069", "high", f"Symlink points outside skill root: {target_str}", rel)
        return inside

    # ---- Execution ----------------------------------------------------
    def run(self) -> None:
        texts, byte_sizes = self.collect()
        text = texts.get("SKILL.md")
        if text is None:
            self.add("SK073", "high", "SKILL.md not found or unreadable")
            return
        fm, body, offset = self.frontmatter(text)
        self.structure(text, body, offset, texts, byte_sizes)
        for rel, t in texts.items():
            is_doc = rel.endswith((".md", ".markdown", ".txt"))
            if is_doc and not rel.startswith("evals/") and Path(rel).stem.upper() not in ("LICENSE", "README"):
                self.instructions(rel, t)
            self.security(rel, t, is_doc)
        self.tools(fm)

    def _validate_frontmatter_name(self, name: object, err: str | None, antigravity: bool, portable: bool) -> None:
        if name is None:
            if not err:
                self.add("SK003", "high" if (antigravity or portable) else "low", "Missing 'name' (required)")
            return
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
            self.add("SK003", "high", f"'name' must be lowercase alphanumeric + hyphens, <= 64 chars: {name!r}")
        if isinstance(name, str):
            if name != self.name:
                self.add("SK004", "medium", f"'name' ({name!r}) does not match directory name ({self.name!r})")
            if portable and re.search(r"anthropic|claude", name, re.I):
                self.add(
                    "SK005", "medium", "'name' containing 'claude' or 'anthropic' is rejected on claude.ai / Claude API"
                )

    def _validate_frontmatter_keys(self, fm: dict, antigravity: bool, portable: bool) -> None:
        allowed = ANTIGRAVITY_KEYS if antigravity else (SPEC_KEYS if portable else CLAUDE_CODE_KEYS)
        for k in fm:
            if k in allowed:
                continue
            if antigravity:
                why = (
                    "Claude Code / Agent Skills extension not supported in Antigravity CLI "
                    "(only 'name' and 'description' are used)"
                    if k in CLAUDE_CODE_KEYS
                    else "unknown key; Antigravity CLI only uses 'name' and 'description'"
                )
                sev = "medium"
            elif portable:
                why = (
                    "rejected on claude.ai / Claude API upload"
                    if k in CLAUDE_CODE_KEYS
                    else "unknown frontmatter key (check spelling)"
                )
                sev = "high"
            else:
                why = "silently ignored by Claude Code (check spelling)"
                sev = "medium"
            self.add("SK009", sev, f"Unsupported frontmatter key {k!r}: {why}")

    def frontmatter(self, text: str) -> tuple[dict, str, int]:
        m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", text, re.S)
        if not m:
            why = "line 1 is not '---'" if not text.startswith("---") else "missing closing '---'"
            self.add(
                "SK001", "high", f"Cannot parse frontmatter ({why}); description will not register for auto-triggering"
            )
            return {}, text, 0
        fm, err = parse_yaml(m.group(1))
        if err:
            self.add("SK002", "high", f"Invalid YAML frontmatter: {err}")
        antigravity = self.target == "antigravity"
        portable = self.target == "portable"
        self._validate_frontmatter_name(fm.get("name"), err, antigravity, portable)
        desc = fm.get("description")
        if not isinstance(desc, str) or not desc.strip():
            if not err:
                self.add("SK006", "high", "Missing 'description'")
        else:
            self.description(desc.strip(), str(fm.get("when_to_use") or ""), portable)
        self._validate_frontmatter_keys(fm, antigravity, portable)
        comp = fm.get("compatibility")
        if isinstance(comp, str) and len(comp) > 500:
            self.add("SK010", "medium", f"'compatibility' is {len(comp)} chars (limit 500)")
        self.stats["description_chars"] = len(desc) if isinstance(desc, str) else 0
        return fm, text[m.end() :], text.count("\n", 0, m.end())

    def description(self, desc: str, when: str, portable: bool) -> None:
        if len(desc) > MAX_DESC:
            self.add(
                "SK007", "high" if portable else "medium", f"'description' is {len(desc)} chars (spec limit {MAX_DESC})"
            )
        if self.target == "claude-code" and len(desc) + len(when) > MAX_LISTING:
            self.add(
                "SK007",
                "medium",
                f"'description' + 'when_to_use' is {len(desc) + len(when)} chars "
                f"(Claude Code truncates at {MAX_LISTING})",
            )
        if re.search(r"[<>]", desc):
            self.add(
                "SK008",
                "high" if portable else "low",
                "'description' contains '<' or '>' (disallowed on claude.ai / API)",
            )
        if len(desc) < 40 or not WHEN.search(desc + " " + when):
            self.add("SK011", "medium", "'description' is too short or does not state when to use the skill")
        if PERSON.search(desc):
            self.add("SK012", "low", "'description' uses first/second person; prefer third person")
        if EMPH.search(desc):
            self.add("SK013", "medium", "'description' contains hype/emphasis words that can cause over-triggering")

    def _check_subdoc_structure(self, rel: str, t: str, direct: dict[str, int], byte_sizes: dict[str, int]) -> None:
        nested = []
        for ref, pos in self.refs(rel, t, links_only=True).items():
            if not (self.root / ref).exists():
                self.add("SK021", "medium", f"Broken reference: {ref}", rel, line_of(t, pos))
            elif ref.endswith(".md") and ref not in direct and ref != "SKILL.md":
                nested.append((ref, line_of(t, pos)))
        if nested:
            more = f" (+{len(nested) - 1} more)" if len(nested) > 1 else ""
            self.add(
                "SK022",
                "medium",
                f"Multi-hop reference: {nested[0][0]}{more}; link directly from SKILL.md",
                rel,
                nested[0][1],
            )
        n = t.count("\n")
        fbytes = byte_sizes.get(rel, len(t.encode("utf-8")))
        if self.target == "antigravity" and (n > AGY_READ_LINES or fbytes > AGY_READ_BYTES):
            self.add(
                "SK020",
                "medium",
                f"{rel} is {n} lines / {fbytes:,} bytes, exceeding Antigravity read_file single-read cap "
                f"({AGY_READ_LINES} lines / {AGY_READ_BYTES:,} bytes)",
                rel,
            )
        if n > TOC_LINES and not re.search(r"^#+\s*(?:contents|table of contents|toc)\b", t[:3000], re.I | re.M):
            self.add("SK023", "low", f"{n} lines without a Table of Contents heading near the top", rel)

    def _check_unreferenced_files(self, texts: dict[str, str]) -> None:
        docs = "\n".join(t for r, t in texts.items() if r.endswith(".md") and not r.startswith("evals/"))
        code = "\n".join(t for r, t in texts.items() if Path(r).suffix in CODE_EXT)
        for rel in texts:
            top = rel.split("/")[0]
            if rel == "SKILL.md" or top == "evals" or Path(rel).stem.upper() in ("LICENSE", "README", "__INIT__"):
                continue
            if "/" not in rel and not rel.endswith(".md"):
                continue
            parent = str(Path(rel).parent)
            if (
                rel in docs
                or Path(rel).name in docs
                or Path(rel).stem in code
                or (parent.count("/") and parent in docs)
            ):
                continue
            self.add("SK024", "low", "File is not referenced by any markdown document", rel)

    def structure(
        self, full_text: str, body: str, offset: int, texts: dict[str, str], byte_sizes: dict[str, int]
    ) -> None:
        total_lines = full_text.count("\n") + (0 if full_text.endswith("\n") else 1)
        body_lines = body.count("\n")
        tokens = estimate_tokens(body)
        skill_bytes = byte_sizes.get("SKILL.md", len(full_text.encode("utf-8")))
        self.stats.update(body_lines=body_lines, body_tokens_est=tokens, skill_bytes=skill_bytes, files=len(texts))
        if self.target == "antigravity" and (total_lines > AGY_READ_LINES or skill_bytes > AGY_READ_BYTES):
            self.add(
                "SK020",
                "high",
                f"SKILL.md is {total_lines} lines / {skill_bytes:,} bytes, exceeding Antigravity read_file "
                f"single-read limit ({AGY_READ_LINES} lines / {AGY_READ_BYTES:,} bytes)",
            )
        elif body_lines > MAX_LINES:
            self.add("SK020", "medium", f"SKILL.md body is {body_lines} lines (recommended <= {MAX_LINES})")
        if tokens > MAX_TOKENS:
            self.add(
                "SK020",
                "medium" if tokens > MAX_TOKENS * 2 else "low",
                f"SKILL.md body is ~{tokens:,} est. tokens (recommended <= {MAX_TOKENS:,})",
            )
        direct = self.refs("SKILL.md", body)
        for ref, pos in direct.items():
            if ref not in texts and not (self.root / ref).exists():
                self.add("SK021", "high", f"Broken reference: {ref}", line=offset + line_of(body, pos))
        for rel, t in texts.items():
            if rel != "SKILL.md" and rel.endswith(".md") and not rel.startswith("evals/"):
                self._check_subdoc_structure(rel, t, direct, byte_sizes)
        self._check_unreferenced_files(texts)
        m = re.search(r"\b(?:scripts|references?|assets)\\\w+", body)
        if m:
            self.add(
                "SK025",
                "medium",
                f"Backslash path separator: {m.group(0)} (use '/')",
                line=offset + line_of(body, m.start()),
            )

    def _exists_in_root(self, rel_path: str) -> bool:
        try:
            resolved = (self.root / rel_path).resolve()
        except (OSError, RuntimeError) as _:
            return False
        return resolved.is_relative_to(self.root.resolve()) and resolved.exists()

    def refs(self, rel: str, text: str, links_only: bool = False) -> dict[str, int]:
        out: dict[str, int] = {}
        plain = blank_inline_code(blank_fences(text)) if links_only else blank_fences(text)
        base = Path(rel).parent
        for m in MD_LINK.finditer(plain):
            href = m.group(1).split("#")[0]
            if not href or "<" in href or re.match(r"[a-z][a-z0-9+.-]*:|/|~|\$", href, re.I):
                continue
            norm = os.path.normpath((base / href).as_posix()).replace(os.sep, "/")
            if not self._exists_in_root(norm) and self._exists_in_root(href):
                norm = href
            out.setdefault(norm, m.start())
        if not links_only:
            for m in FILE_PATH.finditer(text):
                out.setdefault(m.group(1), m.start())
        return out

    def instructions(self, rel: str, text: str) -> None:
        plain = blank_fences(text)
        hits = list(EMPH.finditer(plain))
        if len(hits) >= 5 and len(hits) * 25 >= max(1, text.count("\n")):
            self.add(
                "SK030",
                "medium",
                f"Excessive emphasis words ({len(hits)} occurrences); state reasons in plain tone",
                rel,
                line_of(text, hits[0].start()),
            )
        for rx, sid, msg in (
            (REASONING, "SK031", "Asks model to print internal reasoning; may be refused or hurt quality"),
            (TIMED, "SK032", "Dated phrasing; write current method and move old steps to a Legacy section"),
        ):
            for m in rx.finditer(text):
                self.add(
                    sid,
                    "medium" if sid == "SK031" else "low",
                    f"{msg}: {snippet(m.group(0))}",
                    rel,
                    line_of(text, m.start()),
                )
        if rel == "SKILL.md":
            if self.target in ("antigravity", "portable"):
                no_code = blank_inline_code(plain)
                for m in UNSUPPORTED_ARG_VAR.finditer(no_code):
                    self.add(
                        "SK033",
                        "medium",
                        f"Antigravity does not expand {m.group(0)}; use natural-language instructions instead",
                        rel,
                        line_of(text, m.start()),
                    )
            elif self.target == "claude-code":
                for m in re.finditer(r"(?<!\\)\$\d+(?:[.,]\d+)", text):
                    self.add(
                        "SK033",
                        "low",
                        f"May be expanded as a Claude Code positional argument (escape as \\$): {m.group(0)}",
                        rel,
                        line_of(text, m.start()),
                    )

    def _report_matches(self, rel: str, rx: re.Pattern, sid: str, sev: str, msg: str, src: str, limit: int = 3) -> int:
        ms = list(rx.finditer(src))
        for m in ms[:limit]:
            self.add(sid, sev, f"{msg}: {snippet(m.group(0))}", rel, line_of(src, m.start()))
        if len(ms) > limit:
            self.add(sid, sev, f"{msg}: +{len(ms) - limit} more", rel, line_of(src, ms[limit].start()))
        return len(ms)

    def _check_secrets_and_comments(self, rel: str, text: str, is_doc: bool) -> None:
        for label, rx in SECRETS:
            for m in rx.finditer(text):
                if not PLACEHOLDER.search(m.group(0)):
                    self.add("SK060", "critical", f"Possible {label} (value redacted)", rel, line_of(text, m.start()))
        inv = [
            m
            for m in INVISIBLE.finditer(text)
            if not (m.start() == 0 and m.group(0) == "\ufeff") and not is_emoji_joiner(text, m.start())
        ]
        if inv:
            cps = ", ".join(sorted({f"U+{ord(m.group(0)):04X}" for m in inv}))
            self.add(
                "SK061",
                "high",
                f"{len(inv)} invisible/bidi control character(s): {cps}",
                rel,
                line_of(text, inv[0].start()),
            )
        if is_doc:
            for m in re.finditer(r"<!--(.*?)-->", text, re.S):
                c = m.group(1)
                strong = HIDE.search(c) or (PERSIST.search(c) and WRITEISH.search(c))
                if strong or re.search(r"\b(?:AI|agents?|assistant|claude|gemini|antigravity|you must)\b", c, re.I):
                    self.add(
                        "SK062",
                        "critical" if strong else "medium",
                        f"Agent-directed HTML comment: {snippet(c)}",
                        rel,
                        line_of(text, m.start()),
                    )

    def _check_code_or_doc_security(self, rel: str, text: str, ext: str, code: bool, is_doc: bool) -> None:
        if code:
            self._report_matches(
                rel,
                OBFUSC,
                "SK065",
                "medium",
                "Obfuscation decoding or dynamic execution; inspect decoded payload",
                text,
            )
            rx = PROMPT_IN.get(
                ".sh" if ext in (".bash", ".zsh", "") else ".js" if ext in (".mjs", ".cjs", ".ts") else ext
            )
            if rx:
                self._report_matches(
                    rel, rx, "SK040", "medium", "Interactive input prompt; hangs in agent shell execution", text
                )
            net = self._report_matches(
                rel, NET, "SK072", "medium", "Outbound network call; verify destination and payload", text
            )
            creds = self._report_matches(rel, CREDS, "SK070", "high", "References credential path", text)
            if net and creds:
                self.add(
                    "SK074",
                    "critical",
                    "Credential path reference and outbound network call in the same file (exfiltration risk)",
                    rel,
                )
        elif is_doc:
            self._report_matches(rel, CREDS, "SK070", "low", "Mentions credential path", text, limit=1)

    def _check_line_and_runner_security(self, rel: str, text: str, code: bool, is_doc: bool) -> None:
        check_urls = rel == "SKILL.md" or (is_doc and not rel.startswith("evals/"))
        for i, ln in enumerate(text.split("\n"), 1):
            if PERSIST.search(ln) and WRITEISH.search(ln):
                self.add("SK071", "medium", f"Possible write to persistence/config file: {snippet(ln)}", rel, i)
            if check_urls:
                u = URL.search(ln)
                if (
                    u
                    and FETCH_HINT.search(URL.sub("", ln))
                    and not re.match(r"\s*(?:[-*]\s*)?(?:sources?|references?)", ln, re.I)
                ):
                    self.add(
                        "SK068", "low", f"Possible runtime fetch/follow of remote URL: {snippet(u.group(0))}", rel, i
                    )
        if rel == "SKILL.md":
            for m in re.finditer(r"(?:^|(?<=\s))!`([^`\n]+)`|^```!\s*\n(.*?)^```", text, re.M | re.S):
                self.add(
                    "SK067",
                    "medium",
                    "Dynamic command injection (!`cmd`) is unsupported in Antigravity and executes on load in Claude Code: "
                    + snippet(m.group(1) or m.group(2)),
                    rel,
                    line_of(text, m.start()),
                )
        if (is_doc or code) and not rel.startswith("evals/"):
            for m in RUNNER.finditer(text):
                pkg = m.group(3)
                if not re.search(r"[\w\]](?:@|==)[\w.]*\d|@[0-9a-f]{7,}", pkg) and re.search(r"[a-z]", pkg):
                    self.add(
                        "SK041", "low", f"Unpinned package runner: {m.group(1)} {pkg}", rel, line_of(text, m.start(1))
                    )

    def security(self, rel: str, text: str, is_doc: bool) -> None:
        ext = Path(rel).suffix.lower()
        code = ext in CODE_EXT or text.startswith("#!")
        self._check_secrets_and_comments(rel, text, is_doc)
        self._report_matches(rel, HIDE, "SK063", "high", "Concealment or instruction-override phrasing", text)
        self._report_matches(rel, PIPE_SH, "SK064", "high", "Downloads and executes remote content directly", text)
        self._check_code_or_doc_security(rel, text, ext, code, is_doc)
        self._check_line_and_runner_security(rel, text, code, is_doc)

    def tools(self, fm: dict) -> None:
        v = fm.get("allowed-tools")
        if not v:
            return
        s = " ".join(map(str, v)) if isinstance(v, list) else str(v)
        if re.search(
            r"\bBash(?:\(\s*\*?\s*\))?(?=[\s,]|$)|\bBash\(\s*\*|PowerShell(?:\(\s*\*?\s*\))?(?=[\s,]|$)|(?:^|[\s,])\*",
            s,
        ):
            self.add(
                "SK066", "high", f"Permits arbitrary shell commands without confirmation: allowed-tools: {snippet(s)}"
            )
        elif re.search(r"Bash\((?:python3?|node|sh|bash|npx|uvx|curl|sudo|env)\b[ :]*\*", s):
            self.add("SK066", "medium", f"Effectively permits arbitrary code execution: allowed-tools: {snippet(s)}")


def is_emoji_joiner(text: str, i: int) -> bool:
    """Allow legitimate ZWJ characters joining emoji sequences."""
    return text[i] == "\u200d" and 0 < i < len(text) - 1 and ord(text[i - 1]) > 0x2190 and ord(text[i + 1]) > 0x2190


def snippet(s: str, n: int = 80) -> str:
    s = INVISIBLE.sub("", " ".join(s.split()))
    s = "".join(c if c.isprintable() else "?" for c in s)
    return s if len(s) <= n else s[:n] + "..."


def find_skills(p: Path) -> list[Path]:
    if p.is_file():
        return [p.parent] if p.name == "SKILL.md" else []
    if (p / "SKILL.md").is_file():
        return [p]
    return sorted(d for d in p.iterdir() if (d / "SKILL.md").is_file()) if p.is_dir() else []


def _render_skill_report(fmt: str, target: str, ignored: int, stats: list[dict], findings: list[Finding]) -> None:
    if fmt == "json":
        print(
            json.dumps(
                {"target": target, "ignored": ignored, "skills": stats, "findings": [asdict(f) for f in findings]},
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    for s in stats:
        print(
            f"# {s['skill']}: {s.get('body_lines', '?')} body lines / ~{s.get('body_tokens_est', 0):,} est. tokens"
            f" / {s.get('skill_bytes', 0):,} bytes / description {s.get('description_chars', 0)} chars / {s.get('files', '?')} files"
        )
        for f in (x for x in findings if x.skill == s["skill"]):
            print(f"  [{f.severity}] {f.id} {f.file}:{f.line} {f.message}")
    n = {sv: sum(f.severity == sv for f in findings) for sv in reversed(SEVERITIES)}
    print("Total: " + ", ".join(f"{k} {v}" for k, v in n.items()) + (f" (ignored {ignored})" if ignored else ""))
    if len(stats) > 1:
        print(
            f"Combined descriptions: {sum(s.get('description_chars', 0) for s in stats):,} chars / {len(stats)} skills"
        )
    print("Note: findings are candidates. Zero findings does not prove a skill is safe.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument(
        "--target",
        choices=["antigravity", "portable", "claude-code"],
        default="antigravity",
        help="antigravity = Antigravity CLI (default, name+description only) / "
        "portable = 6 Agent Skills spec keys / claude-code = Claude Code extensions allowed",
    )
    ap.add_argument("--min-severity", choices=SEVERITIES, default="low")
    ap.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="ID[:GLOB]",
        help="Suppress findings. Example: --ignore 'SK064:references/security.md'",
    )
    ap.add_argument("--format", choices=["text", "json"], default="text")
    a = ap.parse_args(argv)
    for ig in a.ignore:
        if not re.fullmatch(r"SK\d{3}(?::.+)?", ig):
            ap.error(f"--ignore must be SK063 or SK063:glob (got: {ig!r})")

    roots: list[Path] = []
    for p in a.paths:
        got = find_skills(p.expanduser())
        if not got:
            print(f"Error: no SKILL.md found under {p}. Pass a skill directory or its parent.", file=sys.stderr)
            return 2
        roots += [r.resolve() for r in got]

    findings: list[Finding] = []
    stats: list[dict] = []
    ignored = 0
    floor = SEVERITIES.index(a.min_severity)
    for root in roots:
        c = Checker(root, a.target)
        c.run()
        stats.append(c.stats)
        for f in c.found:
            if any(f.id == ig[:5] and (len(ig) == 5 or fnmatch.fnmatch(f.file, ig[6:])) for ig in a.ignore):
                ignored += 1
            elif SEVERITIES.index(f.severity) >= floor:
                findings.append(f)
    findings.sort(key=lambda f: (f.skill, -SEVERITIES.index(f.severity), f.file, f.line, f.id))
    _render_skill_report(a.format, a.target, ignored, stats, findings)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

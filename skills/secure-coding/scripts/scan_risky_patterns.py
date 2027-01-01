#!/usr/bin/env python3
"""Lightweight regex scanner for surfacing potentially risky code patterns (hotspots).

This tool finds locations worth reviewing — it does NOT determine whether a
vulnerability actually exists. For each hit, read the code to check whether
untrusted input (source) can reach a dangerous operation (sink).
Zero hits does not guarantee safety (in particular, missing authorization
cannot be detected by regex).

Usage:
    python3 scan_risky_patterns.py <path> [<path> ...] [--format text|json] [--min-severity low|medium|high]

Uses only the Python standard library. Always exits with code 0 (not intended as a CI gate).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2}

EXT_LANG = {
    ".py": "python",
    ".js": "js",
    ".jsx": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".ts": "js",
    ".tsx": "js",
    ".vue": "js",
    ".svelte": "js",
    ".java": "java",
    ".kt": "java",
    ".kts": "java",
    ".go": "go",
    ".cs": "csharp",
    ".cshtml": "csharp",
    ".razor": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".erb": "ruby",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cc": "c",
    ".cpp": "c",
    ".cxx": "c",
    ".hpp": "c",
    ".hh": "c",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
    ".html": "template",
    ".htm": "template",
    ".jinja": "template",
    ".jinja2": "template",
    ".j2": "template",
    ".hbs": "template",
    ".ejs": "template",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".env": "config",
    ".ini": "config",
    ".cfg": "config",
    ".toml": "config",
    ".properties": "config",
    ".json": "config",
    ".tf": "config",
}
SPECIAL_FILES = {"Dockerfile": "docker", "dockerfile": "docker", ".env": "config"}

SKIP_DIRS = {
    ".git",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "out",
    "target",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".next",
    ".nuxt",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    "coverage",
    ".idea",
    ".vscode",
    "bower_components",
    ".terraform",
}
MAX_FILE_BYTES = 2_000_000


@dataclass
class Rule:
    id: str
    langs: tuple[str, ...]  # "*" matches all languages
    pattern: re.Pattern
    severity: str
    message: str
    ref: str  # Reference file to consult


def R(rule_id, langs, pattern, severity, message, ref, flags=0):
    if isinstance(langs, str):
        langs = (langs,)
    return Rule(rule_id, tuple(langs), re.compile(pattern, flags), severity, message, ref)


INJ = "injection-and-input.md"
WEB = "web-frontend.md"
AUTH = "auth-and-access-control.md"
CRY = "crypto-and-secrets.md"
ERR = "errors-logging-resources.md"
SUP = "supply-chain-and-ci.md"
LANG = "languages.md"

RULES: list[Rule] = [
    # ---------- Common: Secrets ----------
    R(
        "secret.private-key",
        "*",
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY",
        "high",
        "Private key embedded in file",
        CRY,
    ),
    R("secret.aws-key", "*", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", "high", "Possible AWS access key ID", CRY),
    R(
        "secret.token-literal",
        "*",
        r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50,}|xox[baprs]-[A-Za-z0-9-]{10,}|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|sk_live_[0-9a-zA-Z]{24,})",
        "high",
        "Possible API token literal (GitHub / Slack / OpenAI / Anthropic / Google / Stripe)",
        CRY,
    ),
    R(
        "secret.hardcoded-assignment",
        "*",
        r"""(?i)\b(?:password|passwd|pwd|secret|secret_key|api_?key|access_?token|auth_?token|client_secret|private_key)\b\s*[:=]\s*["'][^"'\s]{6,}["']""",
        "medium",
        "Possible hardcoded secret (verify if dummy; load from env vars or a secret manager)",
        CRY,
    ),
    R(
        "secret.default-fallback",
        ("python",),
        r"""os\.(?:environ\.get|getenv)\(\s*["'][A-Z_]*(?:SECRET|KEY|TOKEN|PASSWORD)[A-Z_]*["']\s*,\s*["'][^"']+["']""",
        "medium",
        "Secret has a default fallback value (app starts even when unset)",
        CRY,
    ),
    R(
        "secret.default-fallback-js",
        ("js",),
        r"""process\.env\.[A-Z_]*(?:SECRET|KEY|TOKEN|PASSWORD)[A-Z_]*\s*(?:\|\||\?\?)\s*["'][^"']+["']""",
        "medium",
        "Secret has a default fallback value (app starts even when unset)",
        CRY,
    ),
    R(
        "secret.public-env",
        ("js", "config"),
        r"\b(?:NEXT_PUBLIC|VITE|REACT_APP|EXPO_PUBLIC|NUXT_PUBLIC)_[A-Z0-9_]*(?:SECRET|PRIVATE|PASSWORD|TOKEN|API_KEY)\b",
        "medium",
        "Secret-like name in client-exposed public environment variable",
        CRY,
    ),
    # ---------- Common: TLS ----------
    R(
        "tls.verify-disabled",
        ("python",),
        r"verify\s*=\s*False|_create_unverified_context|CERT_NONE|check_hostname\s*=\s*False",
        "high",
        "TLS certificate verification is disabled",
        CRY,
    ),
    R(
        "tls.verify-disabled-js",
        ("js",),
        r"rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED",
        "high",
        "TLS certificate verification is disabled",
        CRY,
    ),
    R(
        "tls.verify-disabled-go",
        ("go",),
        r"InsecureSkipVerify\s*:\s*true",
        "high",
        "TLS certificate verification is disabled",
        CRY,
    ),
    R(
        "tls.verify-disabled-cs",
        ("csharp",),
        r"ServerCertificate(?:Custom)?ValidationCallback\s*=.*=>\s*true|DangerousAcceptAnyServerCertificateValidator",
        "high",
        "TLS certificate verification is disabled",
        CRY,
    ),
    R(
        "tls.verify-disabled-java",
        ("java",),
        r"NoopHostnameVerifier|TrustAllCerts|X509TrustManager\s*\(\s*\)\s*\{|verify\s*\([^)]*\)\s*\{\s*return\s+true",
        "high",
        "Possible disabled TLS certificate/hostname verification",
        CRY,
    ),
    R(
        "tls.verify-disabled-php",
        ("php",),
        r"CURLOPT_SSL_VERIFY(?:PEER|HOST)\s*,\s*(?:false|0)",
        "high",
        "TLS certificate verification is disabled",
        CRY,
    ),
    R("tls.verify-disabled-ruby", ("ruby",), r"VERIFY_NONE", "high", "TLS certificate verification is disabled", CRY),
    R(
        "tls.curl-insecure",
        ("shell", "docker", "yaml"),
        r"\bcurl\b[^\n]*\s(?:-k|--insecure)\b|--no-check-certificate",
        "medium",
        "curl / wget certificate verification is disabled",
        CRY,
    ),
    # ---------- SQL ----------
    R(
        "sql.fstring",
        ("python",),
        r"""\.(?:execute|executemany|raw|extra)\(\s*f["'][^"']*\b(?:SELECT|INSERT|UPDATE|DELETE|WHERE|FROM)\b""",
        "high",
        "SQL constructed with f-string (use placeholders)",
        INJ,
        re.I,
    ),
    R(
        "sql.format",
        ("python",),
        r"""\.(?:execute|executemany|raw)\(\s*(?:"[^"\n]*\b(?:SELECT|INSERT|UPDATE|DELETE|WHERE)\b[^"\n]*"|'[^'\n]*\b(?:SELECT|INSERT|UPDATE|DELETE|WHERE)\b[^'\n]*')\s*(?:%|\.format\(|\+)""",
        "high",
        "SQL constructed with % or .format (use placeholders)",
        INJ,
        re.I,
    ),
    R(
        "sql.fstring-any",
        ("python",),
        r"""\bf(?:"[^"\n]*\b(?:SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b[^"\n]*\{|'[^'\n]*\b(?:SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b[^'\n]*\{)""",
        "medium",
        "SQL string constructed with f-string (check if passed to execute later)",
        INJ,
        re.I,
    ),
    R(
        "sql.template-literal-any",
        ("js",),
        r"""(?<![\w$])`[^`]*\b(?:SELECT\s[\s\S]+?\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b[^`]*\$\{""",
        "medium",
        "SQL string constructed with template literal (dangerous unless tagged template)",
        INJ,
        re.I,
    ),
    R(
        "sql.sqlalchemy-text-fstring",
        ("python",),
        r"""\btext\(\s*f["']""",
        "high",
        "f-string passed to SQLAlchemy text()",
        INJ,
    ),
    R(
        "sql.template-literal",
        ("js",),
        r"""\.(?:query|execute|raw|whereRaw|\$queryRawUnsafe|\$executeRawUnsafe)\(\s*`[^`]*\b(?:SELECT|INSERT|UPDATE|DELETE|WHERE)\b[^`]*\$\{""",
        "high",
        "SQL constructed with template literal (use placeholders)",
        INJ,
        re.I,
    ),
    R(
        "sql.prisma-unsafe",
        ("js",),
        r"\$(?:queryRawUnsafe|executeRawUnsafe)\(",
        "medium",
        "Prisma Unsafe API (verify arguments are parameterized)",
        INJ,
    ),
    R(
        "sql.concat",
        ("js", "java", "csharp", "php", "go"),
        r"""(?:"[^"\n]*\b(?:SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|WHERE)\b[^"\n]*"|'[^'\n]*\b(?:SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|WHERE)\b[^'\n]*')\s*(?:\+|\.)\s*\$?\w""",
        "high",
        "SQL constructed via string concatenation (use placeholders)",
        INJ,
        re.I,
    ),
    R(
        "sql.go-sprintf",
        ("go",),
        r"""fmt\.Sprintf\(\s*"[^"]*\b(?:SELECT|INSERT|UPDATE|DELETE|WHERE)\b""",
        "high",
        "SQL constructed with fmt.Sprintf (use placeholders)",
        INJ,
        re.I,
    ),
    R(
        "sql.java-statement",
        ("java",),
        r"\.createStatement\(\)|\.(?:executeQuery|executeUpdate|execute)\(\s*\w*\s*\+",
        "medium",
        "SQL execution via Statement / concatenation (use PreparedStatement)",
        INJ,
    ),
    R(
        "sql.cs-raw",
        ("csharp",),
        r"(?:FromSqlRaw|ExecuteSqlRaw)\(\s*\$\"",
        "high",
        "Interpolated string passed to FromSqlRaw / ExecuteSqlRaw (use FromSql / FromSqlInterpolated)",
        INJ,
    ),
    R(
        "sql.php-interp",
        ("php",),
        r"""(?:mysqli_query|->query|->exec)\s*\([^;]*["'][^"']*\$\w+""",
        "high",
        "Variable interpolated into SQL (use PDO prepared statements)",
        INJ,
    ),
    R(
        "sql.ruby-interp",
        ("ruby",),
        r"""\.(?:where|find_by_sql|order|select|joins|group|having|pluck|exists\?)\(\s*["'][^"']*#\{""",
        "high",
        "String interpolation in ActiveRecord (use hash conditions or ? placeholders)",
        INJ,
    ),
    # ---------- OS Commands ----------
    R(
        "cmd.python-shell",
        ("python",),
        r"shell\s*=\s*True",
        "high",
        "subprocess with shell=True (pass an argument list instead)",
        INJ,
    ),
    R(
        "cmd.python-system",
        ("python",),
        r"\bos\.(?:system|popen|exec[lv]p?e?)\(|\bcommands\.getoutput\(",
        "high",
        "os.system / os.popen (use subprocess.run with an argument list)",
        INJ,
    ),
    R(
        "cmd.js-exec",
        ("js",),
        r"""\b(?:child_process\.)?exec(?:Sync)?\(\s*(?:`[^`]*\$\{|[^,)]*\+)""",
        "high",
        "Dynamic string passed to child_process.exec (use execFile / spawn with argument array)",
        INJ,
    ),
    R("cmd.js-shell-true", ("js",), r"shell\s*:\s*true", "medium", "spawn with shell: true", INJ),
    R(
        "cmd.go-sh-c",
        ("go",),
        r"""exec\.Command(?:Context)?\([^)]*"(?:sh|bash|cmd(?:\.exe)?|/bin/sh|/bin/bash|powershell)"\s*,\s*"(?:-c|/c|-Command)\"""",
        "high",
        "Executing command through a shell",
        INJ,
    ),
    R(
        "cmd.java-exec",
        ("java",),
        r"Runtime\.getRuntime\(\)\.exec\(",
        "medium",
        "Runtime.exec (use ProcessBuilder with an argument list)",
        INJ,
    ),
    R(
        "cmd.php",
        ("php",),
        r"\b(?:system|exec|shell_exec|passthru|popen|proc_open|pcntl_exec)\s*\(|`[^`]*\$\w+[^`]*`",
        "high",
        "OS command execution function",
        INJ,
    ),
    R(
        "cmd.ruby",
        ("ruby",),
        r"""`[^`]*#\{|%x\{|\bsystem\(\s*["'][^"']*#\{|\bexec\(\s*["'][^"']*#\{|Open3\.\w+\(\s*["'][^"']*#\{|\bopen\(\s*["']\|""",
        "high",
        "Shell execution with string interpolation (pass arguments separately)",
        INJ,
    ),
    R(
        "cmd.cs",
        ("csharp",),
        r"""Process\.Start\(\s*"(?:cmd(?:\.exe)?|powershell(?:\.exe)?|/bin/sh|bash)\"""",
        "medium",
        "Launching process through a shell",
        INJ,
    ),
    R(
        "cmd.c-system",
        ("c",),
        r"\b(?:system|popen)\s*\(",
        "medium",
        "system / popen (use execve / posix_spawn with argument array)",
        INJ,
    ),
    R(
        "cmd.rust-sh-c",
        ("rust",),
        r"""Command::new\(\s*"(?:sh|bash|cmd)"\s*\)[\s\S]{0,40}\.arg\(\s*"(?:-c|/C)"\s*\)""",
        "high",
        "Executing command through a shell",
        INJ,
    ),
    R("cmd.shell-eval", ("shell",), r"^\s*eval\s", "medium", "Use of eval in shell script", LANG, re.M),
    # ---------- Code Evaluation / Templates ----------
    R(
        "code.eval-python",
        ("python",),
        r"(?<![\w.])(?:eval|exec)\s*\(",
        "high",
        "eval / exec (verify user input cannot reach it; consider ast.literal_eval)",
        INJ,
    ),
    R(
        "code.eval-js",
        ("js",),
        r"(?<![\w.])eval\s*\(|new\s+Function\s*\(|set(?:Timeout|Interval)\(\s*[\"'`]",
        "high",
        "eval / new Function / string-based setTimeout",
        INJ,
    ),
    R("code.js-vm", ("js",), r"\bvm\.(?:runIn\w*Context|Script)\b", "medium", "node:vm is not a security sandbox", INJ),
    R(
        "code.eval-php",
        ("php",),
        r"\b(?:eval|assert|create_function)\s*\(|preg_replace\s*\(\s*['\"](.).*\1[a-z]*e[a-z]*['\"]",
        "high",
        "eval / assert / create_function / preg_replace /e modifier",
        INJ,
    ),
    R(
        "code.eval-ruby",
        ("ruby",),
        r"\b(?:eval|instance_eval|class_eval|module_eval)\s*[\(\s]|\.constantize\b|\.(?:send|public_send)\(\s*params",
        "high",
        "eval family / constantize / dynamic send from user input",
        INJ,
    ),
    R(
        "code.ssti-python",
        ("python",),
        r"render_template_string\(\s*(?!['\"])|render_template_string\(\s*f['\"]|jinja2\.Template\(\s*(?!['\"])",
        "high",
        "Dynamic template string (possible SSTI)",
        INJ,
    ),
    R(
        "code.java-script",
        ("java",),
        r"ScriptEngine\w*\.eval\(|SpelExpressionParser|parseExpression\(",
        "medium",
        "Script / expression language evaluation (verify user input cannot reach it)",
        INJ,
    ),
    R(
        "code.dynamic-import-py",
        ("python",),
        r"__import__\(\s*(?!['\"])|importlib\.import_module\(\s*(?!['\"])",
        "medium",
        "Dynamic import (use an allowlist)",
        INJ,
    ),
    # ---------- Deserialization ----------
    R(
        "deser.python-pickle",
        ("python",),
        r"\b(?:pickle|cPickle|dill|shelve|marshal|joblib)\.loads?\(|\bjsonpickle\.decode\(",
        "high",
        "pickle-family deserialization (unsafe for untrusted data)",
        INJ,
    ),
    R(
        "deser.python-yaml",
        ("python",),
        r"yaml\.load\((?![^)]*Loader\s*=\s*yaml\.(?:Safe|CSafe)Loader)|yaml\.unsafe_load|Loader\s*=\s*yaml\.(?:Loader|UnsafeLoader|FullLoader)",
        "high",
        "Unsafe YAML loading (use yaml.safe_load)",
        INJ,
    ),
    R(
        "deser.torch-load",
        ("python",),
        r"torch\.load\((?![^)]*weights_only\s*=\s*True)",
        "medium",
        "torch.load without weights_only=True",
        INJ,
    ),
    R("deser.numpy-pickle", ("python",), r"allow_pickle\s*=\s*True", "medium", "numpy allow_pickle=True", INJ),
    R(
        "deser.java",
        ("java",),
        r"\bObjectInputStream\b|\bXMLDecoder\b|enableDefaultTyping|activateDefaultTyping|new\s+Yaml\(\s*\)",
        "high",
        "Java native / polymorphic deserialization",
        INJ,
    ),
    R(
        "deser.dotnet",
        ("csharp",),
        r"\b(?:BinaryFormatter|SoapFormatter|NetDataContractSerializer|LosFormatter|ObjectStateFormatter)\b|TypeNameHandling\s*=\s*TypeNameHandling\.(?:All|Auto|Objects|Arrays)",
        "high",
        "Unsafe .NET serializer / TypeNameHandling",
        INJ,
    ),
    R("deser.php", ("php",), r"\bunserialize\s*\(", "high", "unserialize (use json_decode)", INJ),
    R(
        "deser.ruby",
        ("ruby",),
        r"\bMarshal\.load\b|\bYAML\.load\b(?!_file)|\bYAML\.unsafe_load\b|\bOj\.load\b",
        "high",
        "Marshal.load / YAML.load",
        INJ,
    ),
    R(
        "deser.js",
        ("js",),
        r"require\(\s*['\"]node-serialize['\"]\s*\)|\bunserialize\s*\(",
        "high",
        "node-serialize (arbitrary code execution)",
        INJ,
    ),
    # ---------- XML ----------
    R(
        "xxe.python",
        ("python",),
        r"\bfrom\s+xml\.(?:etree|dom|sax)\b|\bimport\s+xml\.(?:etree|dom|sax)\b|lxml\.etree\.(?:parse|fromstring|XMLParser)\(",
        "low",
        "Standard XML parser (use defusedxml for untrusted XML)",
        INJ,
    ),
    R(
        "xxe.java",
        ("java",),
        r"\b(?:DocumentBuilderFactory|SAXParserFactory|XMLInputFactory|TransformerFactory|SchemaFactory|SAXReader|SAXBuilder)\.new",
        "medium",
        "XML parser instantiation (verify DTD / external entities are disabled)",
        INJ,
    ),
    R(
        "xxe.php",
        ("php",),
        r"LIBXML_NOENT|libxml_disable_entity_loader\(\s*false",
        "high",
        "XML external entity expansion enabled",
        INJ,
    ),
    R(
        "xxe.dotnet",
        ("csharp",),
        r"DtdProcessing\s*=\s*DtdProcessing\.Parse|XmlResolver\s*=\s*new\s+XmlUrlResolver",
        "high",
        "XML DTD processing / resolver enabled",
        INJ,
    ),
    # ---------- Path ----------
    R(
        "path.archive-extract",
        ("python",),
        r"\.extractall\((?![^)]*filter\s*=)",
        "medium",
        "Archive extraction (Zip Slip: use filter='data' for tarfile, validate entries for zipfile)",
        INJ,
    ),
    R(
        "path.send-file",
        ("python",),
        r"\bsend_file\(\s*(?!['\"])",
        "medium",
        "Dynamic path passed to send_file (use send_from_directory)",
        INJ,
    ),
    R(
        "path.php-include",
        ("php",),
        r"\b(?:include|require)(?:_once)?\s*\(?\s*\$_(?:GET|POST|REQUEST|COOKIE)",
        "high",
        "include/require from user input (LFI / RFI)",
        INJ,
    ),
    R(
        "path.node-user-path",
        ("js",),
        r"(?:readFile|readFileSync|createReadStream|sendFile|unlink|writeFile)\(\s*(?:path\.join\()?[^)]*req\.(?:query|params|body)",
        "high",
        "Request value used directly in file path",
        INJ,
    ),
    R(
        "path.python-request-path",
        ("python",),
        r"open\([^)]*request\.(?:args|form|GET|POST|values|json)",
        "high",
        "Request value used directly in file path",
        INJ,
    ),
    # ---------- XSS ----------
    R(
        "xss.react",
        ("js",),
        r"dangerouslySetInnerHTML",
        "medium",
        "dangerouslySetInnerHTML (verify input is sanitized)",
        WEB,
    ),
    R(
        "xss.dom-sink",
        ("js", "template"),
        r"\.(?:innerHTML|outerHTML)\s*[+]?=(?!=)|\.insertAdjacentHTML\(|document\.write(?:ln)?\(",
        "medium",
        "HTML-parsing DOM sink (use textContent or DOMPurify)",
        WEB,
    ),
    R("xss.vue", ("js", "template"), r"\bv-html\s*=", "medium", "v-html (verify input is sanitized)", WEB),
    R("xss.svelte", ("js",), r"\{@html\s", "medium", "{@html} (verify input is sanitized)", WEB),
    R(
        "xss.angular",
        ("js",),
        r"bypassSecurityTrust(?:Html|Script|Style|Url|ResourceUrl)",
        "high",
        "Bypassing Angular sanitization",
        WEB,
    ),
    R("xss.jquery", ("js",), r"\.html\(\s*(?!\s*\))|\$\(\s*['\"`]\s*<", "low", "jQuery .html() / HTML string", WEB),
    R(
        "xss.django-safe",
        ("python", "template"),
        r"\bmark_safe\(|\|\s*safe\b|\{%\s*autoescape\s+off",
        "medium",
        "Auto-escaping disabled (verify value is trusted)",
        WEB,
    ),
    R(
        "xss.jinja-autoescape",
        ("python",),
        r"Environment\((?![^)]*autoescape)|autoescape\s*=\s*False",
        "medium",
        "Jinja2 auto-escaping disabled (specify select_autoescape())",
        WEB,
    ),
    R("xss.markup", ("python",), r"\bMarkup\(\s*(?!['\"])", "medium", "Dynamic value passed to Markup()", WEB),
    R(
        "xss.rails",
        ("ruby",),
        r"\.html_safe\b|\braw\(|<%==",
        "medium",
        "html_safe / raw (verify value is trusted)",
        WEB,
    ),
    R("xss.blade", ("php", "template"), r"\{!!.*!!\}", "medium", "Blade unescaped output", WEB),
    R(
        "xss.php-echo",
        ("php",),
        r"\becho\s+\$_(?:GET|POST|REQUEST|COOKIE|SERVER)",
        "high",
        "Echoing user input directly",
        WEB,
    ),
    R("xss.razor", ("csharp",), r"Html\.Raw\(", "medium", "Html.Raw (verify value is trusted)", WEB),
    R(
        "xss.go-template-types",
        ("go",),
        r"template\.(?:HTML|JS|URL|CSS|HTMLAttr)\(",
        "medium",
        "Type that bypasses html/template auto-escaping",
        WEB,
    ),
    R(
        "xss.go-text-template",
        ("go",),
        r"\"text/template\"",
        "low",
        "text/template (use html/template when outputting HTML)",
        WEB,
    ),
    R("xss.template-raw", ("template",), r"\{\{\{[^}]+\}\}\}|<%-|th:utext", "medium", "Unescaped template output", WEB),
    R("xss.lit", ("js",), r"\bunsafe(?:HTML|SVG)\(", "medium", "Lit unsafeHTML / unsafeSVG", WEB),
    # ---------- CSRF / CORS / Redirect / Cookie ----------
    R(
        "csrf.disabled",
        ("python", "java", "ruby", "csharp", "php", "js"),
        r"@csrf_exempt|csrf\(\)\.disable\(\)|csrf\s*\(\s*\w+\s*->\s*\w+\.disable\(\)\)|AbstractHttpConfigurer::disable|skip_before_action\s+:verify_authenticity_token|protect_from_forgery\s+with:\s*:null_session|IgnoreAntiforgeryToken",
        "medium",
        "CSRF protection disabled (verify justification)",
        WEB,
    ),
    R(
        "cors.wildcard-credentials",
        "*",
        r"(?i)(?:allow_origins\s*=\s*\[\s*['\"]\*['\"]|Access-Control-Allow-Origin['\"]?\s*[:,]\s*['\"]\*|origin\s*:\s*(?:true|['\"]\*['\"])|AllowAnyOrigin\(\)|CORS_ORIGIN_ALLOW_ALL\s*=\s*True|CORS_ALLOW_ALL_ORIGINS\s*=\s*True)",
        "medium",
        "CORS allows all origins or reflects Origin (dangerous with credentials)",
        WEB,
    ),
    R(
        "redirect.open",
        ("python", "js", "ruby", "php", "java"),
        r"redirect(?:_to)?\(\s*(?:request\.(?:args|GET|POST|form|query_params)|req\.(?:query|body|params)|params\[)|sendRedirect\(\s*request\.getParameter|header\(\s*['\"]Location:\s*['\"]\s*\.\s*\$_",
        "medium",
        "Redirect target from user input (possible open redirect)",
        WEB,
    ),
    R(
        "cookie.insecure",
        "*",
        r"(?i)(?:httponly|http_only)\s*[:=]\s*false|(?<![\w-])secure\s*[:=]\s*false",
        "low",
        "Cookie HttpOnly or Secure flag disabled",
        WEB,
    ),
    # ---------- Auth / Tokens ----------
    R(
        "jwt.no-verify-python",
        ("python",),
        r"verify_signature['\"]?\s*:\s*False|jwt\.decode\([^)]*verify\s*=\s*False",
        "high",
        "JWT signature verification disabled",
        AUTH,
    ),
    R(
        "jwt.decode-js",
        ("js",),
        r"\bjwt\.decode\(",
        "medium",
        "jwt.decode does not verify signatures (use jwt.verify)",
        AUTH,
    ),
    R("jwt.none-alg", "*", r"""(?i)algorithms?\s*[:=]\s*\[?\s*['"]none['"]""", "high", "JWT 'none' algorithm", AUTH),
    R(
        "auth.mass-assign-python",
        ("python",),
        r"\w+\(\s*\*\*\s*request\.(?:json|data|form|POST)|\.update\(\s*\*\*\s*request\.|fields\s*=\s*['\"]__all__['\"]",
        "medium",
        "Passing entire request payload to model (mass assignment)",
        AUTH,
    ),
    R(
        "auth.mass-assign-js",
        ("js",),
        r"Object\.assign\(\s*\w+\s*,\s*req\.body|\.(?:create|update|updateOne|findByIdAndUpdate|save)\(\s*req\.body\s*[,)]|data\s*:\s*req\.body\b",
        "medium",
        "Passing entire request body to model (mass assignment)",
        AUTH,
    ),
    R(
        "auth.mass-assign-rails",
        ("ruby",),
        r"\.permit!|\.(?:new|create|update)\(\s*params\[:?\w+\]?\s*\)",
        "medium",
        "params.permit! or passing raw params to model (mass assignment)",
        AUTH,
    ),
    R("auth.laravel-guarded", ("php",), r"\$guarded\s*=\s*\[\s*\]", "medium", "$guarded = [] (mass assignment)", AUTH),
    R(
        "auth.allow-any",
        ("python", "csharp", "java"),
        r"AllowAny\b|\[AllowAnonymous\]|permitAll\(\)",
        "low",
        "Unauthenticated access allowed (verify scope is intentional)",
        AUTH,
    ),
    # ---------- Crypto / Randomness ----------
    R(
        "crypto.weak-hash",
        ("python",),
        r"hashlib\.(?:md5|sha1)\(|hashlib\.new\(\s*['\"](?:md5|sha1)['\"]",
        "low",
        "MD5 / SHA-1 (unsafe for passwords or signatures)",
        CRY,
    ),
    R(
        "crypto.weak-hash-js",
        ("js",),
        r"createHash\(\s*['\"](?:md5|sha1)['\"]",
        "low",
        "MD5 / SHA-1 (unsafe for security uses)",
        CRY,
    ),
    R(
        "crypto.weak-hash-java",
        ("java",),
        r"MessageDigest\.getInstance\(\s*\"(?:MD5|SHA-?1)\"",
        "low",
        "MD5 / SHA-1",
        CRY,
    ),
    R(
        "crypto.weak-hash-php",
        ("php",),
        r"\b(?:md5|sha1)\s*\(\s*\$(?:pass|pwd|password)",
        "high",
        "Hashing password with MD5 / SHA-1",
        CRY,
    ),
    R("crypto.weak-hash-go", ("go",), r"\"crypto/(?:md5|sha1)\"", "low", "MD5 / SHA-1", CRY),
    R("crypto.weak-hash-cs", ("csharp",), r"\b(?:MD5|SHA1)\.(?:Create|HashData)\(", "low", "MD5 / SHA-1", CRY),
    R(
        "crypto.ecb",
        "*",
        r"(?i)AES/ECB|MODE_ECB|modes\.ECB\(|aes-\d+-ecb|CipherMode\.ECB|Cipher\.getInstance\(\s*\"AES\"\s*\)",
        "high",
        "ECB cipher mode (use AES-GCM)",
        CRY,
    ),
    R(
        "crypto.weak-cipher",
        "*",
        r"(?i)\b(?:DES|3DES|TripleDES|DESede|RC4|ARC4|Blowfish)\b(?:\.new|/|\(|Cipher|CryptoServiceProvider)",
        "high",
        "Weak cipher algorithm",
        CRY,
    ),
    R(
        "crypto.node-createcipher",
        ("js",),
        r"\bcreate(?:Cipher|Decipher)\(",
        "high",
        "Deprecated createCipher (use createCipheriv + GCM)",
        CRY,
    ),
    R(
        "rand.python",
        ("python",),
        r"\brandom\.(?:random|randint|choice|choices|randrange|getrandbits|sample)\(",
        "low",
        "random module (use secrets for tokens or security-sensitive randomness)",
        CRY,
    ),
    R(
        "rand.js",
        ("js",),
        r"Math\.random\(\)",
        "low",
        "Math.random (use crypto for security-sensitive randomness)",
        CRY,
    ),
    R(
        "rand.java",
        ("java",),
        r"new\s+Random\(|Math\.random\(\)",
        "low",
        "java.util.Random (use SecureRandom for security uses)",
        CRY,
    ),
    R("rand.go", ("go",), r"\"math/rand(?:/v2)?\"", "low", "math/rand (use crypto/rand for security uses)", CRY),
    R(
        "rand.cs",
        ("csharp",),
        r"new\s+Random\(",
        "low",
        "System.Random (use RandomNumberGenerator for security uses)",
        CRY,
    ),
    R(
        "rand.php",
        ("php",),
        r"\b(?:rand|mt_rand|uniqid|lcg_value)\s*\(",
        "low",
        "Predictable RNG (use random_bytes / random_int)",
        CRY,
    ),
    R("rand.c", ("c",), r"\bs?rand\s*\(", "low", "rand / srand (use getrandom / arc4random_buf)", CRY),
    # ---------- Error Handling / Configuration ----------
    R(
        "err.python-bare-except-pass",
        ("python",),
        r"except(?:\s+Exception)?\s*:\s*(?:\n\s*)?pass\b",
        "low",
        "Swallowed exception (check for fail-open behavior)",
        ERR,
    ),
    R(
        "err.fail-open-python",
        ("python",),
        r"except[^:\n]*:\s*\n\s*return\s+True\b",
        "high",
        "Returning True on exception (possible fail-open)",
        ERR,
    ),
    R(
        "err.js-empty-catch",
        ("js", "java", "csharp", "php"),
        r"catch\s*(?:\([^)]*\))?\s*\{\s*\}",
        "low",
        "Empty catch block (check for fail-open behavior)",
        ERR,
    ),
    R(
        "err.go-ignored",
        ("go",),
        r"^\s*_\s*(?:,\s*_\s*)?=\s*\w+[\w.]*\(|,\s*_\s*:?=\s*(?:jwt|verify|Verify|Validate|auth)\w*",
        "low",
        "Ignored error return value",
        ERR,
        re.M,
    ),
    R(
        "cfg.debug-python",
        ("python",),
        r"^\s*DEBUG\s*=\s*True\b|\.run\([^)]*debug\s*=\s*True",
        "medium",
        "Debug mode enabled (verify disabled in production)",
        ERR,
        re.M,
    ),
    R(
        "cfg.allowed-hosts",
        ("python",),
        r"ALLOWED_HOSTS\s*=\s*\[\s*['\"]\*['\"]",
        "medium",
        "ALLOWED_HOSTS = ['*']",
        ERR,
    ),
    R(
        "cfg.dev-exception",
        ("csharp",),
        r"UseDeveloperExceptionPage\(",
        "low",
        "Developer exception page (verify disabled in production)",
        ERR,
    ),
    R(
        "cfg.actuator",
        ("config",),
        r"management\.endpoints\.web\.exposure\.include\s*[=:]\s*['\"]?\*",
        "high",
        "All Spring Boot Actuator endpoints exposed",
        ERR,
    ),
    R(
        "cfg.php-debug",
        ("config", "php"),
        r"APP_DEBUG\s*=\s*true|display_errors\s*=\s*On",
        "medium",
        "Debug display enabled (verify disabled in production)",
        ERR,
    ),
    R(
        "security.assert-python",
        ("python",),
        r"^\s*assert\s+[^\n]*(?:is_admin|is_authenticated|has_perm|authorized|permission|role|owner)",
        "medium",
        "Security check using assert (stripped with python -O)",
        ERR,
        re.M,
    ),
    R(
        "security.suppressed",
        "*",
        r"#\s*nosec\b|//\s*NOSONAR|eslint-disable[^\n]*security|@SuppressWarnings\(\s*\"(?:security|java:S)|#\s*noqa:\s*S\d+",
        "low",
        "Security warning suppressed (verify justification)",
        ERR,
    ),
    # ---------- Resources ----------
    R(
        "dos.requests-no-timeout",
        ("python",),
        r"\brequests\.(?:get|post|put|delete|patch|head|request)\((?![^)]*timeout\s*=)[^)]*\)",
        "low",
        "requests call without timeout",
        ERR,
    ),
    R(
        "dos.go-default-client",
        ("go",),
        r"\bhttp\.(?:Get|Post|PostForm|Head)\(|http\.DefaultClient|http\.ListenAndServe(?:TLS)?\(",
        "low",
        "HTTP client/server without timeouts",
        ERR,
    ),
    R(
        "dos.go-readall",
        ("go",),
        r"io(?:util)?\.ReadAll\(\s*r(?:eq)?\.Body\s*\)",
        "low",
        "Reading request body without size limit (use http.MaxBytesReader)",
        ERR,
    ),
    R(
        "dos.regex-user",
        ("js",),
        r"new\s+RegExp\(\s*req\.",
        "medium",
        "Constructing RegExp from user input (ReDoS / injection)",
        INJ,
    ),
    R(
        "dos.regex-user-py",
        ("python",),
        r"re\.(?:compile|match|search|fullmatch|findall|sub)\(\s*request\.",
        "medium",
        "Constructing regex from user input",
        INJ,
    ),
    # ---------- Temporary Files ----------
    R("tmp.mktemp", ("python",), r"tempfile\.mktemp\(", "medium", "tempfile.mktemp (race condition; use mkstemp)", ERR),
    R(
        "tmp.c",
        ("c",),
        r"\b(?:tmpnam|tempnam|mktemp)\s*\(",
        "medium",
        "Predictable temporary file name (use mkstemp)",
        ERR,
    ),
    # ---------- C / C++ ----------
    R("c.gets", ("c",), r"\bgets\s*\(", "high", "gets (use fgets)", LANG),
    R(
        "c.unsafe-str",
        ("c",),
        r"\b(?:strcpy|strcat|sprintf|vsprintf|wcscpy|wcscat)\s*\(",
        "medium",
        "Unbounded string function (use snprintf, etc.)",
        LANG,
    ),
    R("c.scanf-s", ("c",), r"scanf\s*\([^)]*\"[^\"]*%s", "medium", "scanf %s without field width", LANG),
    R(
        "c.format-string",
        ("c",),
        r"\b(?:printf|syslog|fprintf\s*\(\s*\w+\s*,)\s*\(?\s*[a-z_]\w*\s*\)",
        "medium",
        'Variable format string (use printf("%s", x))',
        LANG,
    ),
    R(
        "c.alloc-mul",
        ("c",),
        r"\bmalloc\s*\([^)]*\*[^)]*\)",
        "low",
        "Multiplication in malloc size (check overflow or use calloc)",
        LANG,
    ),
    # ---------- Rust ----------
    R("rust.unsafe", ("rust",), r"\bunsafe\s*\{", "low", "unsafe block (verify SAFETY comment and invariants)", LANG),
    # ---------- JS-specific ----------
    R(
        "js.proto-pollution",
        ("js",),
        r"\[\s*['\"]__proto__['\"]\s*\]|\b(?:_\.merge|_\.set|_\.defaultsDeep|deepmerge|merge)\(\s*\w+\s*,\s*req\.body",
        "medium",
        "Possible prototype pollution",
        INJ,
    ),
    R(
        "js.postmessage",
        ("js",),
        r"addEventListener\(\s*['\"]message['\"]",
        "low",
        "postMessage listener (verify event.origin is checked)",
        WEB,
    ),
    R("js.nosql-where", ("js",), r"\$where\s*:", "high", "MongoDB $where operator", INJ),
    # ---------- CI / Containers ----------
    R(
        "ci.unpinned-action",
        ("yaml",),
        r"^\s*-?\s*uses:\s*(?!\./|docker://)[\w.-]+/[\w./-]+@(?![0-9a-f]{40}\b)[\w.-]+",
        "medium",
        "GitHub Action not pinned to a full commit SHA",
        SUP,
        re.M,
    ),
    R(
        "ci.pr-target",
        ("yaml",),
        r"^\s*(?:pull_request_target|workflow_run)\s*:",
        "medium",
        "pull_request_target / workflow_run (verify untrusted fork code is not run with secrets)",
        SUP,
        re.M,
    ),
    R(
        "ci.script-injection",
        ("yaml",),
        r"run:.*\$\{\{\s*github\.(?:event\.(?:issue|pull_request|comment|review|review_comment|discussion|pages|commits|head_commit)[\w.\[\]*]*\.(?:title|body|message|name|email|label|ref)|head_ref)",
        "high",
        "Untrusted value interpolated directly into run: (pass via env: instead)",
        SUP,
    ),
    R("ci.write-all", ("yaml",), r"permissions:\s*write-all", "medium", "permissions: write-all", SUP),
    R(
        "docker.curl-pipe-sh",
        ("docker", "shell", "yaml"),
        r"curl[^|\n]*\|\s*(?:sudo\s+)?(?:ba)?sh\b|wget[^|\n]*\|\s*(?:sudo\s+)?(?:ba)?sh\b",
        "medium",
        "curl/wget piped directly to shell without verification",
        SUP,
    ),
    R(
        "docker.secret-env",
        ("docker",),
        r"^\s*(?:ENV|ARG)\s+\w*(?:PASSWORD|SECRET|TOKEN|API_KEY|PRIVATE_KEY)\w*[\s=]",
        "medium",
        "Secret in Dockerfile ENV / ARG (persists in image layers)",
        SUP,
        re.M,
    ),
    R(
        "docker.latest",
        ("docker",),
        r"^\s*FROM\s+[^\s@]+(?::latest)?\s*(?:AS\s+\w+)?\s*$",
        "low",
        "Base image not pinned to a digest",
        SUP,
        re.M | re.I,
    ),
    R(
        "container.privileged",
        ("yaml", "shell"),
        r"privileged:\s*true|--privileged\b|/var/run/docker\.sock",
        "medium",
        "Privileged container or Docker socket mount",
        SUP,
    ),
    R(
        "perm.chmod-777",
        "*",
        r"chmod\s+(?:-R\s+)?0?777|os\.chmod\([^)]*0o?777|0777\b",
        "medium",
        "World-writable permissions (777)",
        ERR,
    ),
]


@dataclass
class Finding:
    path: str
    line: int
    severity: str
    rule: str
    message: str
    ref: str
    code: str


def detect_lang(path: str) -> str | None:
    name = os.path.basename(path)
    if name in SPECIAL_FILES:
        return SPECIAL_FILES[name]
    if name.startswith("Dockerfile") or name.endswith(".dockerfile"):
        return "docker"
    if name.startswith(".env"):
        return "config"
    _, ext = os.path.splitext(name)
    return EXT_LANG.get(ext.lower())


def iter_files(paths: list[str]):
    for p in paths:
        path_obj = Path(p)
        if not path_obj.exists():
            print(f"warning: path not found: {p}", file=sys.stderr)
            continue
        if path_obj.is_file():
            yield str(path_obj)
            continue
        base = path_obj.resolve()
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (Path(root) / d).is_symlink()]
            for f in files:
                cand = Path(root) / f
                try:
                    resolved = cand.resolve()
                except (OSError, RuntimeError) as exc:
                    print(f"warning: skipping unresolvable path {cand}: {exc}", file=sys.stderr)
                    continue
                if not resolved.is_relative_to(base):
                    print(f"warning: skipping symlink outside root: {cand}", file=sys.stderr)
                    continue
                yield str(resolved)


def _read_scannable_text(path: str) -> str | None:
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            print(f"warning: skipping oversized file (>{MAX_FILE_BYTES} bytes): {path}", file=sys.stderr)
            return None
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"warning: skipping unreadable file {path}: {exc}", file=sys.stderr)
        return None
    if "\0" in text[:4096]:
        return None
    return text


def _scan_rule_matches(
    rule: Rule,
    path: str,
    text: str,
    lines: list[str],
    seen: set[tuple[int, str]],
) -> list[Finding]:
    matched: list[Finding] = []
    redact = rule.id.startswith("secret.")
    for m in rule.pattern.finditer(text):
        line_no = text.count("\n", 0, m.start()) + 1
        key = (line_no, rule.id)
        if key in seen:
            continue
        seen.add(key)
        if redact:
            code = "<redacted>"
        else:
            code = lines[line_no - 1].strip() if line_no - 1 < len(lines) else ""
            if len(code) > 160:
                code = code[:157] + "..."
        matched.append(Finding(path, line_no, rule.severity, rule.id, rule.message, rule.ref, code))
    return matched


def scan_file(path: str, min_sev: int, lang: str | None = None) -> list[Finding]:
    resolved_lang = lang if lang is not None else detect_lang(path)
    if resolved_lang is None:
        return []
    text = _read_scannable_text(path)
    if text is None:
        return []
    lines = text.splitlines()
    findings: list[Finding] = []
    seen: set[tuple[int, str]] = set()
    for rule in RULES:
        if SEVERITY_ORDER[rule.severity] < min_sev:
            continue
        if "*" not in rule.langs and resolved_lang not in rule.langs:
            continue
        findings.extend(_scan_rule_matches(rule, path, text, lines, seen))
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Lightweight regex scanner for risky code patterns (hotspot discovery, not vulnerability proof)"
    )
    ap.add_argument("paths", nargs="+", help="Files or directories to scan")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--min-severity", choices=tuple(SEVERITY_ORDER), default="low")
    args = ap.parse_args(argv)

    min_sev = SEVERITY_ORDER[args.min_severity]
    all_findings: list[Finding] = []
    scanned = 0
    for f in iter_files(args.paths):
        lang = detect_lang(f)
        if lang is None:
            continue
        scanned += 1
        all_findings.extend(scan_file(f, min_sev, lang=lang))

    all_findings.sort(key=lambda x: (-SEVERITY_ORDER[x.severity], x.path, x.line))

    if args.format == "json":
        json.dump(
            {"scanned_files": scanned, "findings": [asdict(x) for x in all_findings]},
            sys.stdout,
            ensure_ascii=False,
            indent=2,
        )
        print()
        return 0

    for x in all_findings:
        print(f"{x.path}:{x.line} [{x.severity.upper()}] {x.rule}: {x.message}  (-> references/{x.ref})")
        if x.code:
            print(f"    {x.code}")
    counts = {s: sum(1 for x in all_findings if x.severity == s) for s in ("high", "medium", "low")}
    print()
    print(
        f"scanned {scanned} files: {len(all_findings)} hotspots "
        f"(high={counts['high']}, medium={counts['medium']}, low={counts['low']})"
    )
    print(
        "Note: These are review candidates. For each hit, trace whether untrusted input can reach the sink. "
        "Zero hits does not imply safety (e.g., missing authorization cannot be detected)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Static analyzer for FastAPI code (bundled with the effective-fastapi skill).

Runs using only the Python standard library `ast` module. Reports version-migration,
security, and dependency-injection issues not covered by Ruff's FAST/ASYNC rules,
annotated with effective-fastapi item numbers.

Usage:
    python3 check_fastapi.py PATH [PATH ...] [--format text|json] [--ignore FA003,FA007]
                             [--min-severity low|medium|high]

Exit codes:
    0  No findings (none at or above --min-severity)
    1  Findings reported
    2  Invalid arguments, missing path, or unreadable file (syntax/encoding error)

Line suppression: add `# fastapi-check: ignore[FA001]` (with a reason) on the flagged line
(first line for multi-line statements).
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2}
SKIP_DIRS = {
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    "site-packages",
    ".git",
    ".tox",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "build",
    "dist",
}

# (rule ID, severity, item number, description)
RULES: dict[str, tuple[str, int, str]] = {
    "FA001": (
        "high",
        26,
        "Blocking call inside async def stalls the entire event loop. Use def, an awaitable equivalent, or run_in_threadpool/asyncify",
    ),
    "FA002": ("high", 26, "Unawaited DB-like call inside async def (likely a sync Session). Use def for sync ORMs"),
    "FA003": (
        "medium",
        3,
        "on_event is deprecated. Migrate to lifespan (on_event is ignored when lifespan is provided)",
    ),
    "FA004": (
        "low",
        30,
        "ORJSONResponse/UJSONResponse deprecated in 0.131. Declare a return type or response_model for fast Pydantic Rust serialization",
    ),
    "FA005": ("low", 50, "FastAPI(root_path=...) deprecated in 0.146. Pass `fastapi run --root-path ...` instead"),
    "FA006": ("high", 3, "pydantic.v1 was removed in FastAPI 0.128. Migrate to Pydantic v2 APIs"),
    "FA007": ("low", 10, "Ellipsis (...) for required fields/params is unnecessary. Omit the default value instead"),
    "FA008": ("low", 9, "Depends/Security used as a default value. Use an Annotated[T, Depends(...)] type alias"),
    "FA009": ("low", 15, "Prefer type annotations such as Annotated[list[T], Field(...)] over RootModel"),
    "FA010": ("high", 36, "Do not use python-jose. Use PyJWT (jwt.decode(..., algorithms=[...]))"),
    "FA011": (
        "medium",
        36,
        "Do not use passlib for new hashes. Use pwdlib (Argon2); keep passlib only for verifying legacy hashes if needed",
    ),
    "FA012": (
        "high",
        38,
        "CORS combines allow_credentials=True with '*'. Explicitly enumerate origins, methods, and headers",
    ),
    "FA013": (
        "high",
        22,
        "yield dependency except block does not re-raise. Swallowing exceptions hides errors from server logs; use `raise` or raise HTTPException",
    ),
    "FA014": (
        "medium",
        40,
        "strict_content_type=False disables CSRF-like protection. Only disable when legacy clients cannot send Content-Type",
    ),
    "FA015": (
        "medium",
        35,
        "create_all called during startup/lifespan. Manage production schema changes with migrations (e.g., Alembic)",
    ),
    "FA016": ("low", 16, "Single function handles multiple HTTP methods. Split into one function per HTTP method"),
    "FA017": ("low", 24, "Class passed directly via Depends(). Prefer a function dependency returning an instance"),
    "FA018": (
        "low",
        42,
        "Exception handler registered for fastapi.HTTPException. Register on starlette.exceptions.HTTPException to catch Starlette errors too",
    ),
    "FA019": (
        "high",
        36,
        "Hardcoded secret-like string literal. Load secrets from environment variables via pydantic-settings",
    ),
    "FA020": ("high", 36, "jwt.decode called without algorithms=. Explicitly specify allowed algorithms"),
    "FA021": (
        "low",
        11,
        "response_model_include/exclude still exposes all fields in OpenAPI. Define a separate public model",
    ),
    "FA022": (
        "medium",
        3,
        "Unknown keyword argument (**extra) passed to Query/Path/Body/etc. Raises TypeError in 0.155+; use json_schema_extra={...}",
    ),
    "FA023": ("low", 3, "regex= is deprecated (FastAPIDeprecationWarning). Use pattern= instead"),
}

# Client construction (httpx.Client(), requests.Session()) does not perform I/O and is excluded.
# Method calls on constructed client instances lack static type info here (supplement with Ruff ASYNC210 and review).
BLOCKING_CALLS = {
    "time.sleep",
    "requests.get",
    "requests.post",
    "requests.put",
    "requests.patch",
    "requests.delete",
    "requests.head",
    "requests.request",
    "urllib.request.urlopen",
    "urlopen",
    "httpx.get",
    "httpx.post",
    "httpx.put",
    "httpx.patch",
    "httpx.delete",
    "httpx.request",
    "subprocess.run",
    "subprocess.call",
    "subprocess.check_output",
    "subprocess.check_call",
    "os.system",
    "smtplib.SMTP",
    "psycopg2.connect",
    "sqlite3.connect",
    "pymysql.connect",
}
DB_METHODS = {"exec", "execute", "query", "commit", "refresh", "flush", "scalars", "scalar", "rollback"}
PARAM_FUNCS = {"Query", "Path", "Body", "Header", "Cookie", "Form", "File", "Field"}
PARAM_KWARGS = {
    "default",
    "default_factory",
    "alias",
    "alias_priority",
    "validation_alias",
    "serialization_alias",
    "title",
    "description",
    "gt",
    "ge",
    "lt",
    "le",
    "min_length",
    "max_length",
    "pattern",
    "regex",
    "discriminator",
    "strict",
    "multiple_of",
    "allow_inf_nan",
    "max_digits",
    "decimal_places",
    "examples",
    "example",
    "openapi_examples",
    "deprecated",
    "include_in_schema",
    "json_schema_extra",
    "embed",
    "media_type",
    "convert_underscores",
    "kind",
    "validate_default",
    "union_mode",
    "fail_fast",
    "coerce_numbers_to_str",
    "frozen",
    "exclude",
    "repr",
    "init",
    "init_var",
    "kw_only",
    "field_title_generator",
    "exclude_if",
    "metadata",
    "ser_json_timedelta",
}
SECRET_NAME = re.compile(r"(SECRET|PASSWORD|PASSWD|API_KEY|PRIVATE_KEY|TOKEN)", re.I)
IGNORE_MARK = re.compile(r"fastapi-check:\s*ignore\[([A-Z0-9, ]+)\]")


@dataclass
class Finding:
    path: str
    line: int
    col: int
    rule: str
    severity: str
    item: int
    message: str


def dotted(node: ast.AST) -> str:
    """Convert Name/Attribute nodes into 'a.b.c'; return '' for other nodes."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return ""


def call_name(node: ast.Call) -> str:
    return dotted(node.func)


def contains_wildcard(node: ast.AST | None) -> bool:
    return isinstance(node, (ast.List, ast.Tuple, ast.Set)) and any(
        isinstance(e, ast.Constant) and e.value == "*" for e in node.elts
    )


class Checker(ast.NodeVisitor):
    def __init__(self, path: str, source: str) -> None:
        self.path = path
        self.lines = source.splitlines()
        self.findings: list[Finding] = []
        self.async_scope_stack: list[bool] = []  # Tracks whether each nested function scope is async
        self.imports_fastapi_http_exception = False
        self.fastapi_names: set[str] = set()  # Names imported from fastapi.* (official dependency classes)
        self.depends_target: dict[ast.AST, ast.AST] = {}  # Depends() node -> target type annotation
        self.parents: dict[ast.AST, ast.AST] = {}
        parts = Path(path).parts
        # Hardcoded test fixtures (passwords/keys) are not real secrets; exclude from FA019
        self.is_test = (
            "tests" in parts
            or "test" in parts
            or Path(path).name.startswith("test_")
            or Path(path).name == "conftest.py"
        )

    # ---- Common ----
    def add(self, node: ast.AST, rule: str, extra: str = "") -> None:
        line = getattr(node, "lineno", 1)
        text = self.lines[line - 1] if 0 < line <= len(self.lines) else ""
        m = IGNORE_MARK.search(text)
        if m and rule in {r.strip() for r in m.group(1).split(",")}:
            return
        sev, item, msg = RULES[rule]
        self.findings.append(
            Finding(
                self.path,
                line,
                getattr(node, "col_offset", 0) + 1,
                rule,
                sev,
                item,
                msg + (f" ({extra})" if extra else ""),
            )
        )

    def run(self, tree: ast.AST) -> list[Finding]:
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                self.parents[child] = parent
        self.visit(tree)
        return self.findings

    @property
    def in_async(self) -> bool:
        return bool(self.async_scope_stack) and self.async_scope_stack[-1]

    # ---- Imports ----
    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self._check_module(node, alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        self._check_module(node, mod)
        names = {a.name for a in node.names}
        if mod == "pydantic" and "v1" in names:
            self.add(node, "FA006")
        if mod == "fastapi" or mod.startswith("fastapi."):
            self.fastapi_names |= {a.asname or a.name for a in node.names}
        if mod == "fastapi" and "HTTPException" in names:
            self.imports_fastapi_http_exception = True
        if mod == "pydantic" and "RootModel" in names:
            self.add(node, "FA009")
        if names & {"ORJSONResponse", "UJSONResponse"}:
            self.add(node, "FA004")
        self.generic_visit(node)

    def _check_module(self, node: ast.AST, mod: str) -> None:
        if mod == "pydantic.v1" or mod.startswith("pydantic.v1."):
            self.add(node, "FA006")
        elif mod == "jose" or mod.startswith("jose."):
            self.add(node, "FA010")
        elif mod == "passlib" or mod.startswith("passlib."):
            self.add(node, "FA011")

    # ---- Functions ----
    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool) -> None:
        self._check_decorators(node)
        self._check_defaults(node)
        self._check_yield_dependency(node)
        self._check_startup_create_all(node)
        self.async_scope_stack.append(is_async)
        self.generic_visit(node)
        self.async_scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node, False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node, True)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self.async_scope_stack.append(False)
        self.generic_visit(node)
        self.async_scope_stack.pop()

    def _check_decorators(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            name = call_name(dec)
            if name.endswith(".on_event"):
                self.add(dec, "FA003")
            if name.endswith(".api_route"):
                for kw in dec.keywords:
                    if (
                        kw.arg == "methods"
                        and isinstance(kw.value, (ast.List, ast.Tuple, ast.Set))
                        and len(kw.value.elts) > 1
                    ):
                        self.add(dec, "FA016")
            if (
                name.endswith(".exception_handler")
                and dec.args
                and self.imports_fastapi_http_exception
                and dotted(dec.args[0]) == "HTTPException"
            ):
                self.add(dec, "FA018")

    def _check_defaults(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
        positional = node.args.posonlyargs + node.args.args
        pairs = list(zip(positional[len(positional) - len(node.args.defaults) :], node.args.defaults, strict=True))
        pairs += [(a, d) for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True) if d is not None]
        for arg, d in pairs:
            if isinstance(d, ast.Call) and arg.annotation is not None:
                self.depends_target[d] = arg.annotation
        for d in defaults:
            if isinstance(d, ast.Constant) and d.value is Ellipsis:
                self.add(d, "FA007")
            if isinstance(d, ast.Call) and call_name(d).split(".")[-1] in {"Depends", "Security"}:
                self.add(d, "FA008")

    def _check_yield_dependency(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if any(dotted(d).endswith("contextmanager") for d in node.decorator_list):
            return  # Exclude contextlib context managers (e.g., lifespan)
        has_yield = any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in self._own_nodes(node))
        if not has_yield:
            return
        for n in self._own_nodes(node):
            if isinstance(n, ast.Try) and any(
                isinstance(x, (ast.Yield, ast.YieldFrom)) for s in n.body for x in ast.walk(s)
            ):
                for handler in n.handlers:
                    if not any(isinstance(x, ast.Raise) for s in handler.body for x in ast.walk(s)):
                        self.add(handler, "FA013")

    def _check_startup_create_all(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        contains_wildcardtup = (
            node.name == "lifespan"
            or any(dotted(d).endswith("asynccontextmanager") for d in node.decorator_list)
            or any(
                isinstance(d, ast.Call)
                and call_name(d).endswith(".on_event")
                and d.args
                and isinstance(d.args[0], ast.Constant)
                and d.args[0].value == "startup"
                for d in node.decorator_list
            )
        )
        if not contains_wildcardtup:
            return
        for n in ast.walk(node):
            if isinstance(n, ast.Call) and call_name(n).endswith("create_all"):
                self.add(n, "FA015")

    @staticmethod
    def _own_nodes(func: ast.AST):
        """Yield AST nodes in func's own body without descending into nested functions/classes."""
        stack = list(ast.iter_child_nodes(func))
        while stack:
            n = stack.pop()
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                continue
            yield n
            stack.extend(ast.iter_child_nodes(n))

    # ---- Calls ----
    def visit_Subscript(self, node: ast.Subscript) -> None:
        # Record Cls from Annotated[Cls, Depends()]
        if dotted(node.value).split(".")[-1] == "Annotated" and isinstance(node.slice, ast.Tuple) and node.slice.elts:
            for e in node.slice.elts[1:]:
                if isinstance(e, ast.Call):
                    self.depends_target[e] = node.slice.elts[0]
        self.generic_visit(node)

    def _check_async_call(self, node: ast.Call, name: str) -> None:
        if name in BLOCKING_CALLS:
            self.add(node, "FA001", name)
        elif (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in DB_METHODS
            and not isinstance(self.parents.get(node), ast.Await)
            and dotted(node.func.value).split(".")[-1].lower() in {"session", "db", "s", "conn", "connection"}
        ):
            self.add(node, "FA002", name)

    def _check_fastapi_call(self, node: ast.Call, kwargs: dict[str, ast.expr]) -> None:
        if "root_path" in kwargs:
            self.add(node, "FA005")
        sct = kwargs.get("strict_content_type")
        if isinstance(sct, ast.Constant) and sct.value is False:
            self.add(node, "FA014")

    def _check_cors_middleware(self, node: ast.Call, kwargs: dict[str, ast.expr]) -> None:
        if not (node.args and dotted(node.args[0]).endswith("CORSMiddleware")):
            return
        cred = kwargs.get("allow_credentials")
        if (
            isinstance(cred, ast.Constant)
            and cred.value is True
            and any(contains_wildcard(kwargs.get(k)) for k in ("allow_origins", "allow_methods", "allow_headers"))
        ):
            self.add(node, "FA012")

    def _check_param_func(self, node: ast.Call, last: str, kwargs: dict[str, ast.expr]) -> None:
        if node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value is Ellipsis:
            self.add(node, "FA007")
        if "regex" in kwargs:
            self.add(node, "FA023")
        if last != "Field":
            unknown = sorted(k for k in kwargs if k not in PARAM_KWARGS)
            if unknown:
                self.add(node, "FA022", ", ".join(unknown))

    def _check_depends_call(self, node: ast.Call, kwargs: dict[str, ast.expr]) -> None:
        if node.args or "dependency" in kwargs:
            return
        target = dotted(self.depends_target.get(node, ast.Constant(None))).split(".")[-1]
        if target not in self.fastapi_names:  # Exclude official FastAPI classes like OAuth2PasswordRequestForm
            self.add(node, "FA017", target or "")

    def visit_Call(self, node: ast.Call) -> None:
        name = call_name(node)
        last = name.split(".")[-1]
        kwargs = {kw.arg: kw.value for kw in node.keywords if kw.arg}

        if self.in_async:
            self._check_async_call(node, name)
        if last == "FastAPI":
            self._check_fastapi_call(node, kwargs)
        elif last == "add_middleware":
            self._check_cors_middleware(node, kwargs)
        elif last in {"ORJSONResponse", "UJSONResponse"}:
            self.add(node, "FA004")
        elif last in PARAM_FUNCS:
            self._check_param_func(node, last, kwargs)
        elif last == "Depends":
            self._check_depends_call(node, kwargs)

        if name == "jwt.decode" and "algorithms" not in kwargs:
            self.add(node, "FA020")
        if "response_model_include" in kwargs or "response_model_exclude" in kwargs:
            self.add(node, "FA021")

        self.generic_visit(node)

    # ---- Classes & Assignments ----
    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if any(
            dotted(b).split(".")[-1] == "RootModel"
            or (isinstance(b, ast.Subscript) and dotted(b.value).split(".")[-1] == "RootModel")
            for b in node.bases
        ):
            self.add(node, "FA009")
        for stmt in node.body:
            if (
                isinstance(stmt, ast.AnnAssign)
                and isinstance(stmt.value, ast.Constant)
                and stmt.value.value is Ellipsis
            ):
                self.add(stmt, "FA007")
        self.async_scope_stack.append(False)
        self.generic_visit(node)
        self.async_scope_stack.pop()

    def visit_Assign(self, node: ast.Assign) -> None:
        self._check_secret(node, node.targets, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self._check_secret(node, [node.target], node.value)
        self.generic_visit(node)

    def _check_secret(self, node: ast.AST, targets: Sequence[ast.AST], value: ast.AST) -> None:
        if self.is_test:
            return
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str) and len(value.value) >= 8):
            return
        if value.value.startswith(("http://", "https://", "/")) or " " in value.value:
            return
        for t in targets:
            name = t.id if isinstance(t, ast.Name) else t.attr if isinstance(t, ast.Attribute) else ""
            if name and SECRET_NAME.search(name) and not name.lower().endswith(("_url", "_name", "_header", "_path")):
                self.add(node, "FA019", name)


def collect_files(paths: list[str]) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    missing: list[str] = []
    for p in paths:
        path = Path(p)
        if not path.exists():
            missing.append(p)
        elif path.is_file():
            files.append(path)
        else:
            root_resolved = path.resolve()
            for f in sorted(path.rglob("*.py")):
                if any(part in SKIP_DIRS for part in f.relative_to(path).parts):
                    continue
                try:
                    resolved = f.resolve()
                except (OSError, RuntimeError) as exc:
                    print(f"warning: skipping unresolvable path {f}: {exc}", file=sys.stderr)
                    continue
                if not resolved.is_relative_to(root_resolved):
                    print(f"warning: skipping symlink outside root: {f}", file=sys.stderr)
                    continue
                files.append(f)
    return files, missing


def _scan_files(files: list[Path]) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    errors: list[str] = []
    for f in files:
        try:
            source = f.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(f))
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as e:
            errors.append(f"{f}: unreadable ({e.__class__.__name__}: {e})")
            continue
        findings.extend(Checker(str(f), source).run(tree))
    return findings, errors


def _render_output(fmt: str, file_count: int, findings: list[Finding], errors: list[str]) -> None:
    if fmt == "json":
        print(
            json.dumps(
                {"files": file_count, "findings": [asdict(x) for x in findings], "errors": errors},
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    for x in findings:
        print(f"{x.path}:{x.line}:{x.col}: {x.rule} [{x.severity}] (Item {x.item}) {x.message}")
    counts = {s: sum(1 for x in findings if x.severity == s) for s in ("high", "medium", "low")}
    print(f"-- {file_count} files, high={counts['high']} medium={counts['medium']} low={counts['low']}")
    for e in errors:
        print(f"error: {e}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Static analyzer for FastAPI code (with effective-fastapi item numbers).",
        epilog="List rules: --list-rules. Exit codes: 0=no findings, 1=findings, 2=arg/path/syntax error",
    )
    parser.add_argument("paths", nargs="*", help="Files or directories to check")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--ignore", default="", help="Comma-separated rule IDs to ignore, e.g. FA007,FA008")
    parser.add_argument(
        "--min-severity",
        choices=list(SEVERITY_ORDER),
        default="low",
        help="Minimum severity to report and reflect in exit code (default: low)",
    )
    parser.add_argument("--list-rules", action="store_true", help="Print all rules and exit")
    args = parser.parse_args(argv)

    if args.list_rules:
        for rid, (sev, item, msg) in RULES.items():
            print(f"{rid}  {sev:<6} Item {item:>2}  {msg}")
        return 0
    if not args.paths:
        parser.print_usage(sys.stderr)
        print("error: specify at least one path to check", file=sys.stderr)
        return 2

    ignore = {r.strip().upper() for r in args.ignore.split(",") if r.strip()}
    unknown = ignore - RULES.keys()
    if unknown:
        print(f"error: unknown rule ID(s): {', '.join(sorted(unknown))} (use --list-rules)", file=sys.stderr)
        return 2

    files, missing = collect_files(args.paths)
    findings, scan_errors = _scan_files(files)
    errors: list[str] = [f"path not found: {m}" for m in missing] + scan_errors

    threshold = SEVERITY_ORDER[args.min_severity]
    findings = [x for x in findings if x.rule not in ignore and SEVERITY_ORDER[x.severity] >= threshold]
    findings.sort(key=lambda x: (-SEVERITY_ORDER[x.severity], x.path, x.line, x.rule))
    _render_output(args.format, len(files), findings, errors)

    if errors:
        return 2
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

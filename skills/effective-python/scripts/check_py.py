#!/usr/bin/env python3
"""check_py.py — Static checker for the effective-python skill (stdlib only, Python 3.11+).

Parses Python source files with `ast` to flag common pitfalls, and audits `pyproject.toml` when present:

  Correctness : PY001 mutable/definition-time default args, PY002 bare except,
                PY003 except BaseException without re-raise, PY004 silent except swallowing,
                PY005 return/break/continue inside finally, PY006 == None,
                PY007 datetime.utcnow, PY008 open() without encoding,
                PY009 raise without `from` inside except
  Security    : PY020 pickle/shelve/marshal load, PY021 yaml.load, PY022 eval/exec,
                PY023 shell=True, PY024 os.system/os.popen, PY025 HTTP call without timeout,
                PY026 disabled TLS certificate verification, PY027 tarfile extract without filter,
                PY028 random used for secrets/tokens, PY029 md5/sha1 or raw hash for passwords,
                PY030 tempfile.mktemp, PY031 string-built SQL
  Concurrency : PY040 time.sleep in async, PY041 blocking call in async,
                PY042 discarded asyncio.create_task return value
  Performance : PY050 str += inside loop, PY051 list membership check inside loop
  Style       : PY060 legacy typing names, PY061 f-string in logging,
                PY062 unnecessary `from __future__ import annotations`
  pyproject   : PY070 missing build-system, PY071 missing requires-python,
                PY072 legacy license table/classifier conflict, PY073 allows EOL Python,
                PY074 upper bound on requires-python
  Parsing     : PY000 syntax error (cannot parse with the running Python version)

Checks are heuristic (no data-flow analysis). Treat findings as candidates and evaluate in context.
Because parsing uses the running Python's grammar, run with a Python version >= the target version.

Usage:
  check_py.py <path ...> [--format text|json] [--min-severity low|medium|high|critical]
              [--target-version 3.12] [--exclude pattern ...] [--no-pyproject]

Exit codes: 0 = no findings >= min-severity / 1 = findings reported / 2 = CLI, I/O, or parse error
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 and earlier
    tomllib = None  # type: ignore[assignment]

SEVERITIES = ["low", "medium", "high", "critical"]
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "build",
    "dist",
    ".tox",
    ".nox",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "site-packages",
}
EOL_MINOR = 10  # 3.10 and earlier reached EOL (2026-10-01)

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "request"}
SECRET_NAME = re.compile(r"token|secret|passw|nonce|salt|otp|api_?key|session|csrf|reset", re.I)
SQL_START = re.compile(r"^\s*(select|insert|update|delete|replace|with|create|drop|alter)\b", re.I)
LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log"}
OLD_TYPING = {
    "List": (3, 9),
    "Dict": (3, 9),
    "Set": (3, 9),
    "FrozenSet": (3, 9),
    "Tuple": (3, 9),
    "Type": (3, 9),
    "Deque": (3, 9),
    "DefaultDict": (3, 9),
    "Optional": (3, 10),
    "Union": (3, 10),
    "Callable": (3, 9),
    "Iterable": (3, 9),
    "Iterator": (3, 9),
    "Sequence": (3, 9),
    "Mapping": (3, 9),
    "MutableMapping": (3, 9),
}
BUILTIN_NEW = {
    "List": "list",
    "Dict": "dict",
    "Set": "set",
    "FrozenSet": "frozenset",
    "Tuple": "tuple",
    "Type": "type",
    "Deque": "collections.deque",
    "DefaultDict": "collections.defaultdict",
    "Optional": "X | None",
    "Union": "X | Y",
}


@dataclass
class Finding:
    id: str
    severity: str
    item: str
    file: str
    line: int
    message: str
    fix: str


def dotted(node: ast.AST) -> str:
    """Convert Call.func or attribute chain to 'a.b.c', or '' if not resolvable."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def kw(call: ast.Call, name: str) -> ast.keyword | None:
    for k in call.keywords:
        if k.arg == name:
            return k
    return None


def has_kwargs_splat(call: ast.Call) -> bool:
    return any(k.arg is None for k in call.keywords)


def is_const(node: ast.AST | None, value: object) -> bool:
    return isinstance(node, ast.Constant) and node.value is value


def is_str_build(node: ast.AST) -> bool:
    """Return True if node builds a string via f-string, %, .format(), or + concatenation."""
    if isinstance(node, ast.JoinedStr):
        return any(isinstance(v, ast.FormattedValue) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mod, ast.Add)):
        left = node.left
        return (
            (isinstance(left, ast.Constant) and isinstance(left.value, str))
            or isinstance(left, ast.JoinedStr)
            or is_str_build(left)
        )
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str)
    return False


def literal_text(node: ast.AST) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
    if isinstance(node, ast.BinOp):
        return literal_text(node.left)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        return literal_text(node.func.value)
    return ""


class Checker(ast.NodeVisitor):
    def __init__(self, path: str, target: tuple[int, int], is_test: bool) -> None:
        self.path = path
        self.target = target
        self.is_test = is_test
        self.findings: list[Finding] = []
        self.imports: dict[str, str] = {}  # alias -> full name (import x as y / from x import y)
        self.func_stack: list[ast.AST] = []
        self.loop_depth = 0
        self.str_vars: list[set[str]] = [set()]
        self.list_vars: list[set[str]] = [set()]
        self.handler_stack: list[ast.ExceptHandler] = []
        self.tar_vars: set[str] = set()

    # ---------------------------------------------------------------- helpers
    def add(self, fid: str, sev: str, item: str, node: ast.AST, msg: str, fix: str) -> None:
        self.findings.append(Finding(fid, sev, item, self.path, getattr(node, "lineno", 0), msg, fix))

    def resolve(self, name: str) -> str:
        if not name:
            return ""
        head, _, rest = name.partition(".")
        real = self.imports.get(head, head)
        return f"{real}.{rest}" if rest else real

    def in_async(self) -> bool:
        for f in reversed(self.func_stack):
            if isinstance(f, ast.AsyncFunctionDef):
                return True
            if isinstance(f, (ast.FunctionDef, ast.Lambda)):
                return False
        return False

    def func_name(self) -> str:
        for f in reversed(self.func_stack):
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return f.name
        return ""

    # ---------------------------------------------------------------- imports
    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            self.imports[(a.asname or a.name).split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        for a in node.names:
            self.imports[a.asname or a.name] = f"{mod}.{a.name}" if mod else a.name
            if mod == "typing" and a.name in OLD_TYPING and self.target >= OLD_TYPING[a.name]:
                new = BUILTIN_NEW.get(a.name, f"collections.abc.{a.name}")
                self.add(
                    "PY060",
                    "low",
                    "Item 37",
                    node,
                    f"typing.{a.name} is legacy syntax",
                    f"Use {new} (auto-fixable with ruff UP006/UP007/UP035)",
                )
            if mod == "__future__" and a.name == "annotations" and self.target >= (3, 14):
                self.add(
                    "PY062",
                    "low",
                    "Item 37",
                    node,
                    "In Python 3.14+, annotations are lazily evaluated so `from __future__ import annotations` is unnecessary (planned for removal)",
                    "Remove it if requires-python is >=3.14",
                )
        self.generic_visit(node)

    # ---------------------------------------------------------------- functions
    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
        for d in defaults:
            bad = isinstance(d, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp))
            name = self.resolve(dotted(d.func)) if isinstance(d, ast.Call) else ""
            if name in {
                "list",
                "dict",
                "set",
                "collections.defaultdict",
                "collections.Counter",
                "collections.OrderedDict",
                "collections.deque",
                "bytearray",
            }:
                bad = True
            if bad:
                self.add(
                    "PY001",
                    "medium",
                    "Item 17",
                    d,
                    f"Default argument in {node.name}() is a mutable object shared across calls",
                    "Default to None and create inside the function (document behavior in docstring)",
                )
            elif name in {
                "datetime.datetime.now",
                "datetime.datetime.utcnow",
                "datetime.date.today",
                "time.time",
                "uuid.uuid4",
                "random.random",
            } or name.endswith(".now"):
                self.add(
                    "PY001",
                    "medium",
                    "Item 17",
                    d,
                    f"Default value {name}() in {node.name}() is evaluated once at definition time",
                    "Default to None and call inside the function",
                )
        self.func_stack.append(node)
        self.str_vars.append(set())
        self.list_vars.append(set())
        saved = self.loop_depth
        self.loop_depth = 0
        self.generic_visit(node)
        self.loop_depth = saved
        self.str_vars.pop()
        self.list_vars.pop()
        self.func_stack.pop()

    visit_FunctionDef = _visit_func
    visit_AsyncFunctionDef = _visit_func

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self.func_stack.append(node)
        self.generic_visit(node)
        self.func_stack.pop()

    # ---------------------------------------------------------------- loops
    def _visit_loop(self, node: ast.AST) -> None:
        self.loop_depth += 1
        self.generic_visit(node)
        self.loop_depth -= 1

    visit_For = _visit_loop
    visit_AsyncFor = _visit_loop
    visit_While = _visit_loop

    def _record_assigned_value(self, targets: list[ast.expr], value: ast.AST) -> None:
        if self._is_tar_open(value):
            self.tar_vars.update(t.id for t in targets if isinstance(t, ast.Name))
        if self.loop_depth != 0:
            return
        is_str = isinstance(value, (ast.Constant, ast.JoinedStr)) and isinstance(getattr(value, "value", ""), str)
        is_list = isinstance(value, ast.List) or (isinstance(value, ast.Call) and dotted(value.func) == "list")
        for t in targets:
            if isinstance(t, ast.Name):
                if is_str:
                    self.str_vars[-1].add(t.id)
                if is_list:
                    self.list_vars[-1].add(t.id)

    def visit_Assign(self, node: ast.Assign) -> None:
        self._record_assigned_value(node.targets, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self._record_assigned_value([node.target], node.value)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        if (
            self.loop_depth > 0
            and isinstance(node.op, ast.Add)
            and isinstance(node.target, ast.Name)
            and node.target.id in self.str_vars[-1]
        ):
            self.add(
                "PY050",
                "medium",
                "Item 58",
                node,
                f"Using += on string `{node.target.id}` inside a loop (can degrade to quadratic time)",
                "Collect parts in a list and use ''.join(), or stream directly to a file",
            )
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        for op, comp in zip(node.ops, node.comparators, strict=True):
            if isinstance(op, (ast.Eq, ast.NotEq)) and (is_const(comp, None) or is_const(node.left, None)):
                self.add(
                    "PY006", "low", "Item 7", node, "Comparing to None with == / !=", "Use `is None` / `is not None`"
                )
            if (
                isinstance(op, (ast.In, ast.NotIn))
                and self.loop_depth > 0
                and isinstance(comp, ast.Name)
                and comp.id in self.list_vars[-1]
            ):
                self.add(
                    "PY051",
                    "medium",
                    "Item 57",
                    node,
                    f"Membership check `in` on list `{comp.id}` inside a loop (can become O(n^2) overall)",
                    "Use a set (or dict / set+list pair if order matters)",
                )
        self.generic_visit(node)

    # ---------------------------------------------------------------- exceptions
    def visit_Try(self, node: ast.Try) -> None:
        for h in node.handlers:
            self._check_handler(h)
        for stmt in node.body + node.orelse:
            self.visit(stmt)
        for h in node.handlers:
            self.handler_stack.append(h)
            self.visit(h)
            self.handler_stack.pop()
        for stmt in node.finalbody:
            self._check_finally(stmt)
            self.visit(stmt)

    def visit_TryStar(self, node: ast.AST) -> None:  # Python 3.11+ except*
        self.visit_Try(node)  # type: ignore[arg-type]  # Try and TryStar share the same fields

    def _check_handler(self, h: ast.ExceptHandler) -> None:
        reraises = any(isinstance(n, ast.Raise) for n in ast.walk(h))
        if h.type is None:
            self.add(
                "PY002",
                "high",
                "Item 42",
                h,
                "Bare `except:` also catches KeyboardInterrupt and SystemExit",
                "Catch a specific exception type (or `except Exception` at top-level boundaries)",
            )
        elif dotted(h.type) == "BaseException" and not reraises:
            self.add(
                "PY003",
                "high",
                "Item 42",
                h,
                "`except BaseException` without re-raising breaks Ctrl-C and cancellation",
                "Use `except Exception` or re-raise after cleanup",
            )
        body = [
            s
            for s in h.body
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str))
        ]
        if all(
            isinstance(s, (ast.Pass, ast.Continue)) or (isinstance(s, ast.Expr) and is_const(s.value, ...))
            for s in body
        ):
            names = (dotted(h.type) or "exception") if h.type is not None else "all exceptions"
            sev = "medium" if h.type is not None and dotted(h.type) not in {"Exception", "BaseException"} else "high"
            self.add(
                "PY004",
                sev,
                "Item 42",
                h,
                f"Catching {names} and doing nothing (silently hides failures)",
                "Do not catch if you cannot handle it; otherwise log and comment why (or use contextlib.suppress)",
            )

    def _check_finally(self, stmt: ast.stmt) -> None:
        for n in ast.walk(stmt):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                return
            if isinstance(n, (ast.Return, ast.Break, ast.Continue)):
                self.add(
                    "PY005",
                    "high",
                    "Item 46",
                    n,
                    "return/break/continue inside `finally` suppresses active exceptions (SyntaxWarning in 3.14)",
                    "Keep only cleanup in `finally` and return outside `try`",
                )
                return

    def visit_Raise(self, node: ast.Raise) -> None:
        if self.handler_stack and node.exc is not None and node.cause is None:
            h = self.handler_stack[-1]
            is_reraise = isinstance(node.exc, ast.Name) and h.name is not None and node.exc.id == h.name
            if not is_reraise and isinstance(node.exc, ast.Call):
                self.add(
                    "PY009",
                    "low",
                    "Item 43",
                    node,
                    "Raising a new exception inside `except` without `from` obscures the causal chain",
                    "Use `raise NewError(...) from exc` (or `from None` to hide the cause)",
                )
        self.generic_visit(node)

    # ---------------------------------------------------------------- tarfile tracking
    def _is_tar_open(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.resolve(dotted(node.func)) in {
            "tarfile.open",
            "tarfile.TarFile",
            "tarfile.TarFile.open",
        }

    def _is_tar_receiver(self, node: ast.Call) -> bool:
        if not isinstance(node.func, ast.Attribute):
            return False
        recv = node.func.value
        if self._is_tar_open(recv):
            return True
        return isinstance(recv, ast.Name) and recv.id in self.tar_vars

    def visit_With(self, node: ast.With | ast.AsyncWith) -> None:
        for item in node.items:
            if self._is_tar_open(item.context_expr) and isinstance(item.optional_vars, ast.Name):
                self.tar_vars.add(item.optional_vars.id)
        self.generic_visit(node)

    visit_AsyncWith = visit_With  # type: ignore[assignment]

    # ---------------------------------------------------------------- calls
    def visit_Expr(self, node: ast.Expr) -> None:
        if isinstance(node.value, ast.Call):
            name = self.resolve(dotted(node.value.func))
            if name in {"asyncio.create_task", "asyncio.ensure_future"}:
                self.add(
                    "PY042",
                    "medium",
                    "Item 53",
                    node,
                    f"Return value of {name}() is discarded (task may be garbage-collected mid-flight)",
                    "Use asyncio.TaskGroup, or store tasks in a set with add_done_callback(set.discard)",
                )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        raw = dotted(node.func)
        name = self.resolve(raw)
        attr = node.func.attr if isinstance(node.func, ast.Attribute) else raw
        self._check_call(node, name, attr)
        self.generic_visit(node)

    def _check_correctness_call(self, node: ast.Call, name: str, attr: str) -> None:
        if name in {"datetime.datetime.utcnow", "datetime.datetime.utcfromtimestamp"} or (
            attr in {"utcnow", "utcfromtimestamp"} and "datetime" in dotted(node.func)
        ):
            self.add(
                "PY007",
                "medium",
                "Item 48",
                node,
                f"{attr}() returns a naive datetime and was deprecated in Python 3.12",
                "Use datetime.now(UTC) / datetime.fromtimestamp(ts, tz=UTC)",
            )
        if name in {"open", "io.open"} or (attr in {"open", "read_text", "write_text"} and name.startswith("pathlib")):
            mode_kw = kw(node, "mode")
            mode = node.args[1] if len(node.args) > 1 else (mode_kw.value if mode_kw else None)
            binary = isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value
            if (
                not binary
                and kw(node, "encoding") is None
                and not has_kwargs_splat(node)
                and len(node.args) < 4
                and self.target < (3, 15)
            ):
                self.add(
                    "PY008",
                    "low",
                    "Item 11",
                    node,
                    "open() without `encoding` is locale-dependent in Python 3.14 and earlier (mojibake on Windows)",
                    'Specify encoding="utf-8"',
                )

    def _check_deserialization_and_eval_call(self, node: ast.Call, name: str) -> None:
        if name in {
            "pickle.load",
            "pickle.loads",
            "pickle.Unpickler",
            "cPickle.loads",
            "dill.load",
            "dill.loads",
            "shelve.open",
            "marshal.load",
            "marshal.loads",
            "joblib.load",
            "pandas.read_pickle",
        }:
            self.add(
                "PY020",
                "high",
                "Item 62",
                node,
                f"{name}() can execute arbitrary code during deserialization (Critical if data is untrusted)",
                "Use JSON + validation for untrusted data; for internal caches verify file permissions and HMAC signatures",
            )
        if name in {"yaml.load", "yaml.load_all"}:
            loader = kw(node, "Loader") or (
                ast.keyword(arg="Loader", value=node.args[1]) if len(node.args) > 1 else None
            )
            lname = dotted(loader.value) if loader else ""
            if not lname.endswith(("SafeLoader", "CSafeLoader", "BaseLoader")):
                self.add(
                    "PY021",
                    "high",
                    "Item 62",
                    node,
                    "yaml.load with an unsafe Loader can construct arbitrary objects",
                    "Use yaml.safe_load()",
                )
        if name in {"yaml.unsafe_load", "yaml.full_load"}:
            self.add(
                "PY021",
                "high",
                "Item 62",
                node,
                f"{name}() allows constructing arbitrary objects",
                "Use yaml.safe_load()",
            )
        if name in {"eval", "exec"} and node.args and not isinstance(node.args[0], ast.Constant):
            self.add(
                "PY022",
                "high",
                "Item 63",
                node,
                f"Dynamic value passed to {name}() (Critical if attacker-controlled input reaches it)",
                "Use ast.literal_eval, json.loads, or a dedicated parser",
            )

    def _check_shell_call(self, node: ast.Call, name: str) -> None:
        if name.startswith(("subprocess.", "asyncio.create_subprocess_shell")):
            shell = kw(node, "shell")
            dynamic = bool(node.args) and not isinstance(node.args[0], (ast.Constant, ast.List, ast.Tuple))
            if (shell is not None and not is_const(shell.value, False)) or name == "asyncio.create_subprocess_shell":
                sev = "high" if dynamic or (node.args and is_str_build(node.args[0])) else "low"
                self.add(
                    "PY023",
                    sev,
                    "Item 64",
                    node,
                    "Running command via shell (command injection risk if external values are interpolated)",
                    'Pass an argument list: subprocess.run(["cmd", arg], check=True)',
                )
            if (
                name in {"subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output"}
                and kw(node, "timeout") is None
                and self.in_async()
            ):
                self.add(
                    "PY041",
                    "medium",
                    "Item 52",
                    node,
                    f"{name}() blocks the event loop inside an async function",
                    "Use asyncio.create_subprocess_exec or wrap with asyncio.to_thread",
                )
        if name in {"os.system", "os.popen", "os.popen2", "os.popen3", "commands.getoutput"}:
            sev = "high" if node.args and not isinstance(node.args[0], ast.Constant) else "medium"
            self.add(
                "PY024",
                sev,
                "Item 64",
                node,
                f"{name}() executes commands through a shell",
                'Use subprocess.run(["cmd", arg], check=True, timeout=...)',
            )

    def _check_http_and_tls_call(self, node: ast.Call, name: str) -> None:
        is_requests = name.startswith("requests.") and name.split(".")[-1] in HTTP_METHODS
        is_urlopen = name in {"urllib.request.urlopen", "urllib2.urlopen"}
        if (is_requests or is_urlopen) and kw(node, "timeout") is None and not has_kwargs_splat(node):
            self.add(
                "PY025",
                "high",
                "Item 65",
                node,
                f"{name}() has no timeout (can hang indefinitely if the peer does not respond)",
                "Always pass a timeout, e.g. timeout=(3.05, 27)",
            )
        if is_requests and self.in_async():
            self.add(
                "PY041",
                "high",
                "Item 52",
                node,
                f"{name}() blocks the event loop inside an async function",
                "Use httpx.AsyncClient / aiohttp, or wrap with await asyncio.to_thread(...)",
            )
        if is_urlopen and self.in_async():
            self.add(
                "PY041",
                "high",
                "Item 52",
                node,
                "urlopen() blocks the event loop inside an async function",
                "Use an async HTTP client",
            )
        v = kw(node, "verify")
        if v is not None and is_const(v.value, False):
            self.add(
                "PY026",
                "high",
                "Item 65",
                node,
                "verify=False disables TLS certificate and hostname verification (MITM risk)",
                'For internal CAs use verify="/path/ca.pem"; fix the underlying certificate issue',
            )
        if name in {"ssl._create_unverified_context", "ssl._create_stdlib_context"}:
            self.add(
                "PY026",
                "high",
                "Item 65",
                node,
                f"{name}() does not verify TLS certificates",
                "Use ssl.create_default_context()",
            )

    def _check_crypto_and_io_security_call(self, node: ast.Call, name: str, attr: str) -> None:
        if attr in {"extractall", "extract"} and kw(node, "filter") is None and self._is_tar_receiver(node):
            sev = "high" if self.target < (3, 14) else "medium"
            self.add(
                "PY027",
                sev,
                "Item 66",
                node,
                "tarfile extraction without `filter=` (defaults to fully trusted in Python <=3.13; path traversal risk)",
                'Use extractall(dest, filter="data"); also cap total size and member count for untrusted archives',
            )
        if name.startswith("random.") and name.split(".")[-1] in {
            "random",
            "randint",
            "randrange",
            "choice",
            "choices",
            "getrandbits",
            "randbytes",
            "sample",
            "shuffle",
        }:
            ctx = self.func_name()
            parent_target = getattr(node, "_assign_target", "")
            if SECRET_NAME.search(ctx) or SECRET_NAME.search(parent_target):
                self.add(
                    "PY028",
                    "high",
                    "Item 67",
                    node,
                    f"Using `random` to generate secret value ({ctx or parent_target}); output is predictable",
                    "Use secrets.token_urlsafe(32) / secrets.choice",
                )
        if (
            name in {"hashlib.md5", "hashlib.sha1"}
            or (
                name == "hashlib.new"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and str(node.args[0].value).lower() in {"md5", "sha1"}
            )
        ) and kw(node, "usedforsecurity") is None:
            ctx = self.func_name()
            sev = "high" if SECRET_NAME.search(ctx) or "password" in ctx.lower() else "medium"
            self.add(
                "PY029",
                sev,
                "Item 67",
                node,
                f"{name}() is not collision-resistant and unsuitable for security",
                "Pass usedforsecurity=False for checksums; use scrypt/argon2 for passwords, hmac+sha256 for MACs",
            )
        if name in {"hashlib.sha256", "hashlib.sha512"} and "passw" in self.func_name().lower():
            self.add(
                "PY029",
                "high",
                "Item 67",
                node,
                "Hashing passwords with a raw digest (vulnerable to brute-force attacks)",
                "Use hashlib.scrypt, argon2-cffi, or bcrypt",
            )
        if name == "tempfile.mktemp":
            self.add(
                "PY030",
                "medium",
                "Item 66",
                node,
                "tempfile.mktemp() is vulnerable to race conditions (deprecated)",
                "Use NamedTemporaryFile, mkstemp, or TemporaryDirectory",
            )

    def _check_call(self, node: ast.Call, name: str, attr: str) -> None:
        self._check_correctness_call(node, name, attr)
        self._check_deserialization_and_eval_call(node, name)
        self._check_shell_call(node, name)
        self._check_http_and_tls_call(node, name)
        self._check_crypto_and_io_security_call(node, name, attr)
        if (
            attr in {"execute", "executemany", "executescript", "raw", "text"}
            and node.args
            and is_str_build(node.args[0])
            and (SQL_START.search(literal_text(node.args[0])) or attr in {"execute", "executemany", "executescript"})
        ):
            self.add(
                "PY031",
                "high",
                "Item 68",
                node,
                "SQL query built with f-string / % / format / + (SQL injection risk)",
                'Use parameterized queries: cur.execute("... WHERE id = ?", (uid,))',
            )
        if name == "time.sleep" and self.in_async():
            self.add(
                "PY040",
                "high",
                "Item 52",
                node,
                "time.sleep() inside an async function blocks the entire event loop",
                "Use `await asyncio.sleep(...)`",
            )
        # --- style
        if attr in LOG_METHODS and node.args:
            recv = dotted(node.func.value) if isinstance(node.func, ast.Attribute) else ""
            if "log" in recv.lower():
                arg_i = 1 if attr == "log" else 0
                if len(node.args) > arg_i and isinstance(node.args[arg_i], ast.JoinedStr):
                    self.add(
                        "PY061",
                        "low",
                        "Item 47",
                        node,
                        "Passing an f-string to logging formats the message even when the level is disabled",
                        'Pass arguments lazily: logger.info("x=%s", x)',
                    )


class AssignTagger(ast.NodeVisitor):
    """Tag Call nodes on the RHS of assignments with target variable names (for PY028)."""

    def visit_Assign(self, node: ast.Assign) -> None:
        names = " ".join(dotted(t) or (t.id if isinstance(t, ast.Name) else "") for t in node.targets)
        for n in ast.walk(node.value):
            if isinstance(n, ast.Call):
                n._assign_target = names  # type: ignore[attr-defined]
        self.generic_visit(node)


# ---------------------------------------------------------------- pyproject
def parse_lower_bound(spec: str) -> tuple[int, int] | None:
    m = re.search(r">=?\s*(\d+)\.(\d+)", spec)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"~=\s*(\d+)\.(\d+)", spec) or re.search(r"==\s*(\d+)\.(\d+)", spec)
    return (int(m.group(1)), int(m.group(2))) if m else None


def check_pyproject(path: Path) -> tuple[list[Finding], tuple[int, int] | None]:
    out: list[Finding] = []
    if tomllib is None:
        print(
            "warning: tomllib is unavailable in this Python; skipping pyproject.toml audit (use Python 3.11+)",
            file=sys.stderr,
        )
        return out, None
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"{path}: cannot read pyproject.toml: {exc}") from exc
    project = data.get("project")
    if not isinstance(project, dict):
        return out, None
    p = str(path)
    is_package = "build-system" in data
    tool_uv = data.get("tool", {}).get("uv", {}) if isinstance(data.get("tool"), dict) else {}
    if not is_package and not (isinstance(tool_uv, dict) and tool_uv.get("package") is False):
        out.append(
            Finding(
                "PY070",
                "low",
                "Item 73",
                p,
                1,
                "Missing [build-system] (cannot build or install as a package)",
                "Add [build-system] (uv_build / hatchling) for libraries or CLIs, or set `[tool.uv] package = false` for non-packaged apps",
            )
        )
    rp = project.get("requires-python")
    lower = None
    if not rp:
        out.append(
            Finding(
                "PY071",
                "medium",
                "Item 1",
                p,
                1,
                "Missing requires-python (target Python version is ambiguous)",
                'Add `requires-python = ">=3.12"` (or appropriate floor)',
            )
        )
    else:
        lower = parse_lower_bound(str(rp))
        if lower and lower[0] == 3 and lower[1] <= EOL_MINOR:
            out.append(
                Finding(
                    "PY073",
                    "high",
                    "Item 1",
                    p,
                    1,
                    f"requires-python = {rp!r} allows EOL Python versions (3.10 and earlier reached EOL 2026-10-01)",
                    "Consider raising the floor to >=3.11 (>=3.12 for new projects); confirm user impact first",
                )
            )
        if re.search(r"<\s*4|<=\s*3\.\d+|<\s*3\.\d+", str(rp)):
            out.append(
                Finding(
                    "PY074",
                    "low",
                    "Item 73",
                    p,
                    1,
                    f"requires-python = {rp!r} sets an upper bound (breaks dependency resolution on newer Python versions)",
                    "Remove the upper bound and specify only the lower bound",
                )
            )
    lic = project.get("license")
    if isinstance(lic, dict):
        out.append(
            Finding(
                "PY072",
                "low",
                "Item 73",
                p,
                1,
                "Table-style `license` is deprecated under PEP 639",
                'Use an SPDX expression like `license = "MIT"` with `license-files = ["LICENSE"]`',
            )
        )
    classifiers = project.get("classifiers", [])
    if (
        isinstance(classifiers, list)
        and any(str(c).startswith("License ::") for c in classifiers)
        and isinstance(lic, str)
    ):
        out.append(
            Finding(
                "PY072",
                "low",
                "Item 73",
                p,
                1,
                "SPDX `license` and legacy `License ::` classifier are both present",
                "Remove the `License ::` classifier",
            )
        )
    return out, lower


# ---------------------------------------------------------------- traversal
def collect_python_files(paths: list[Path], excludes: list[str]) -> list[Path]:
    files: list[Path] = []
    for root in paths:
        if root.is_file():
            files.append(root)
            continue
        root_resolved = root.resolve()
        for p in sorted(root.rglob("*.py")):
            rel_path = p.relative_to(root)
            if any(part in SKIP_DIRS for part in rel_path.parts):
                continue
            rel = str(rel_path)
            if any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(p.name, pat) for pat in excludes):
                continue
            try:
                resolved = p.resolve()
            except (OSError, RuntimeError) as exc:
                print(f"warning: skipping unresolvable path {p}: {exc}", file=sys.stderr)
                continue
            if not resolved.is_relative_to(root_resolved):
                print(f"warning: skipping symlink outside root: {p}", file=sys.stderr)
                continue
            files.append(p)
    return files


def find_pyproject(paths: list[Path]) -> Path | None:
    for root in paths:
        d = root if root.is_dir() else root.parent
        for cand in [d, *d.parents][:4]:
            if (cand / "pyproject.toml").is_file():
                return cand / "pyproject.toml"
    return None


def parse_version(s: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+)\.(\d+)", s.strip())
    if not m:
        raise argparse.ArgumentTypeError(f"Specify version in X.Y format (e.g., 3.12): {s!r}")
    return int(m.group(1)), int(m.group(2))


def _scan_python_files(files: list[Path], target: tuple[int, int]) -> tuple[list[Finding], bool]:
    findings: list[Finding] = []
    parse_failed = False
    for f in files:
        try:
            src = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"error: cannot read {f}: {exc}", file=sys.stderr)
            parse_failed = True
            continue
        try:
            tree = ast.parse(src, filename=str(f))
        except (SyntaxError, ValueError) as exc:
            lineno = exc.lineno or 0 if isinstance(exc, SyntaxError) else 0
            msg = exc.msg if isinstance(exc, SyntaxError) else str(exc)
            findings.append(
                Finding(
                    "PY000",
                    "high",
                    "Item 6",
                    str(f),
                    lineno,
                    f"Cannot parse with Python {sys.version_info.major}.{sys.version_info.minor}: {msg}",
                    "Fix the syntax error, or run check_py.py with the target Python version if using newer syntax",
                )
            )
            parse_failed = True
            continue
        AssignTagger().visit(tree)
        is_test = f.name.startswith("test_") or "tests" in f.parts
        c = Checker(str(f), target, is_test)
        c.visit(tree)
        findings.extend(c.findings)
    return findings, parse_failed


def _render_report(
    fmt: str,
    target: tuple[int, int],
    file_count: int,
    pyproject: Path | None,
    shown: list[Finding],
) -> None:
    if fmt == "json":
        print(
            json.dumps(
                {
                    "target_version": f"{target[0]}.{target[1]}",
                    "python": f"{sys.version_info.major}.{sys.version_info.minor}",
                    "files": file_count,
                    "pyproject": str(pyproject) if pyproject else None,
                    "findings": [asdict(x) for x in shown],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    print(
        f"# check_py: target Python {target[0]}.{target[1]} / parsed with Python "
        f"{sys.version_info.major}.{sys.version_info.minor} / {file_count} files"
        + (f" / {pyproject}" if pyproject else "")
    )
    print("# Findings are heuristic candidates; evaluate in context.")
    for x in shown:
        print(f"[{x.severity.upper()}] {x.id} {x.file}:{x.line} ({x.item}) {x.message}\n    -> {x.fix}")
    counts = {s: sum(1 for x in shown if x.severity == s) for s in reversed(SEVERITIES)}
    print(f"# Total {len(shown)}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Detect common pitfalls in Python source files and pyproject.toml (effective-python skill).",
        epilog="Exit codes: 0=no findings, 1=findings reported, 2=CLI, I/O, or parse error",
    )
    ap.add_argument("paths", nargs="+", type=Path, help="Files or directories to check")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--min-severity", choices=SEVERITIES, default="low")
    ap.add_argument(
        "--target-version",
        type=parse_version,
        default=None,
        help="Target Python version (default: lower bound from pyproject.toml, else running Python)",
    )
    ap.add_argument("--exclude", nargs="*", default=[], help="Glob patterns to exclude (e.g. 'tests/*' 'migrations/*')")
    ap.add_argument("--no-pyproject", action="store_true", help="Skip pyproject.toml audit")
    args = ap.parse_args(argv)

    for p in args.paths:
        if not p.exists():
            print(f"error: path does not exist: {p}", file=sys.stderr)
            return 2

    findings: list[Finding] = []
    lower = None
    pyproject = None if args.no_pyproject else find_pyproject(args.paths)
    if pyproject is not None:
        try:
            pf, lower = check_pyproject(pyproject)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        findings.extend(pf)
    target = args.target_version or lower or (sys.version_info.major, sys.version_info.minor)

    files = collect_python_files(args.paths, args.exclude)
    file_findings, parse_failed = _scan_python_files(files, target)
    findings.extend(file_findings)

    min_i = SEVERITIES.index(args.min_severity)
    shown = [x for x in findings if SEVERITIES.index(x.severity) >= min_i]
    shown.sort(key=lambda x: (-SEVERITIES.index(x.severity), x.file, x.line))
    _render_report(args.format, target, len(files), pyproject, shown)

    if parse_failed:
        return 2
    return 1 if shown else 0


if __name__ == "__main__":
    sys.exit(main())

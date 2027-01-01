#!/usr/bin/env python3
"""CLI monkey tester: run a command many times with random args/stdin, detect crashes, shrink failures.

Usage:
  python3 cli_monkey.py --config monkey.json [--seed N] [--runs N] [--max-seconds S] [--out DIR] [--no-shrink]
  python3 cli_monkey.py --config monkey.json --replay DIR/failures.json

Exit code: 0 = no failures, 1 = failures found, 2 = usage/config error.
Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import random
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_ERROR_PATTERNS = [
    "Traceback (most recent call last)",
    "panic:",
    "Segmentation fault",
    "AddressSanitizer",
    "core dumped",
    "Fatal error",
    "Unhandled exception",
]

INT_EDGES = [0, 1, -1, 2, 7, 255, 256, 65535, 65536, 2**31 - 1, 2**31, -(2**31), 2**63, -(2**63) - 1, 10**100]
FLOAT_EDGES = ["0", "-0.0", "1e309", "-1e309", "nan", "inf", "1e-320", "3.14", "0.1", "-1.5"]
STR_EDGES = [
    "",
    " ",
    "a",
    "A" * 10000,
    "😀",
    "é",
    "שלום",
    "\x00",
    "\n",
    "'",
    '"',
    "\\",
    "$(id)",
    "`id`",
    "%s%n%x",
    "../../../../etc/passwd",
    "<script>",
    "-",
    "--",
    "-1",
    "null",
    "None",
    "true",
    "{}",
    "[]",
]


def print_stderr(*args):
    print(*args, file=sys.stderr)


class Gen:
    def __init__(self, rng: random.Random, workdir: Path):
        self.rng = rng
        self.workdir = workdir
        self.file_no = 0

    def rand_text(self, maxlen=64) -> str:
        r = self.rng
        alphabet = r.choice(
            [
                "abcdefghijklmnopqrstuvwxyz",
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
                "0123456789-+.e",
                " \t\n!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~",
                "あいうえお漢字😀éש\u200b\u202e",  # Multibyte/Unicode edge cases (CJK, emoji, accented, RTL, ZWSP, RLO)
            ]
        )
        return "".join(r.choice(alphabet) for _ in range(r.randint(0, maxlen)))

    def value(self, typ):
        # argv cannot contain NUL bytes; strip them (stdin can still carry them)
        return self._value(typ).replace("\x00", "")

    def _enum_value(self, choices: list) -> str:
        if not choices:
            return self.rand_text()
        r = self.rng
        if r.random() < 0.8:
            return str(r.choice(choices))
        return r.choice([*STR_EDGES, str(choices[0]).upper(), str(choices[0]) + "x"])

    def _int_value(self, p: float) -> str:
        r = self.rng
        if p < 0.4:
            return str(r.choice(INT_EDGES))
        if p < 0.85:
            return str(r.randint(-1000, 1000))
        return r.choice(["1.5", "abc", "", "0x10", "1e3", " 1"])

    def _float_value(self, p: float) -> str:
        r = self.rng
        if p < 0.4:
            return r.choice(FLOAT_EDGES)
        if p < 0.85:
            return repr(r.uniform(-1e6, 1e6))
        return r.choice(["abc", "", "1,5", "--1"])

    def _value(self, typ):
        if isinstance(typ, list):  # enumeration
            return self._enum_value(typ)
        t = typ.rstrip("?")
        p = self.rng.random()
        if t == "int":
            return self._int_value(p)
        if t == "float":
            return self._float_value(p)
        if t == "path":
            return self.create_input_file()
        # str and anything unknown
        if p < 0.35:
            return self.rng.choice(STR_EDGES)
        return self.rand_text()

    def create_input_file(self) -> str:
        r = self.rng
        p = r.random()
        if p < 0.15:
            return str(self.workdir / "does-not-exist.txt")
        if p < 0.25:
            return str(self.workdir)  # a directory instead of a file
        self.file_no += 1
        f = self.workdir / f"input-{self.file_no}.txt"
        kind = r.random()
        if kind < 0.2:
            f.write_bytes(b"")
        elif kind < 0.4:
            f.write_bytes(bytes(r.randrange(256) for _ in range(r.randint(1, 512))))
        else:
            f.write_text(self.stdin_text("lines"), encoding="utf-8", errors="surrogatepass")
        return str(f)

    def rand_json(self, depth=0):
        r = self.rng
        kinds = ["int", "float", "str", "bool", "null"] + (["list", "dict"] if depth < 3 else [])
        k = r.choice(kinds)
        if k == "int":
            return r.choice([*INT_EDGES, r.randint(-100, 100)])
        if k == "float":
            return r.uniform(-1e9, 1e9)
        if k == "str":
            return r.choice([*STR_EDGES[:12], self.rand_text(16)])
        if k == "bool":
            return r.random() < 0.5
        if k == "null":
            return None
        if k == "list":
            return [self.rand_json(depth + 1) for _ in range(r.randint(0, 4))]
        return {self.rand_text(8): self.rand_json(depth + 1) for _ in range(r.randint(0, 4))}

    def stdin_text(self, mode) -> str:
        r = self.rng
        if mode == "json":
            s = json.dumps(self.rand_json(), ensure_ascii=r.random() < 0.5)
            if r.random() < 0.2 and s:  # corrupt it
                i = r.randrange(len(s))
                s = s[:i] + r.choice(["", "{", "]", "\x00", '"']) + s[i + 1 :]
            return s
        if mode == "lines":
            return "\n".join(
                self.value("str") if r.random() < 0.3 else self.rand_text(40) for _ in range(r.randint(0, 20))
            )
        return r.choice(STR_EDGES) if r.random() < 0.3 else self.rand_text(256)

    def stdin(self, mode):
        if mode in (None, "none"):
            return None
        if mode == "bytes":
            return bytes(self.rng.randrange(256) for _ in range(self.rng.randint(0, 1024)))
        return self.stdin_text(mode).encode("utf-8", errors="surrogatepass")

    def case(self, cfg):
        r = self.rng
        groups = []  # each group is a list of tokens that must stay together (flag + value)
        for flag, typ in cfg.get("flags", {}).items():
            if r.random() < 0.5:
                continue
            if typ == "bool":
                groups.append([flag])
            else:
                groups.append([flag, self.value(typ)])
            if r.random() < 0.05:  # occasionally repeat a flag
                groups.append(list(groups[-1]))
        r.shuffle(groups)
        for typ in cfg.get("positional", []):
            if isinstance(typ, str) and typ.endswith("?") and r.random() < 0.3:
                continue
            groups.append([self.value(typ)])
        if r.random() < 0.05:
            groups.append([r.choice(["--unknown-flag", "-Z", "--", "-"])])
        mode = cfg.get("stdin", "none")
        if isinstance(mode, list):
            mode = r.choice(mode)
        return {"args": groups, "stdin": self.stdin(mode)}


def normalize(msg: str) -> str:
    msg = re.sub(r"0x[0-9a-fA-F]+", "<ADDR>", msg)
    msg = re.sub(r"\d+", "<N>", msg)
    msg = re.sub(r"'[^']{0,200}'|\"[^\"]{0,200}\"", "<S>", msg)
    return msg.strip()[:200]


def _frame_key(frame_line: str) -> str:
    m = re.match(r'File "([^"]+)", line \d+, in (\S+)', frame_line)
    return f"{os.path.basename(m.group(1))}:{m.group(2)}" if m else normalize(frame_line)


def signature(kind: str, out: str, err: str) -> str:
    """Coarse bucket: kind + exception type + top user frame. Messages differ too much to key on."""
    text = err + "\n" + out
    if "Traceback (most recent call last)" in text:
        lines = [line for line in text.splitlines() if line.strip()]
        frames = [
            line.strip()
            for line in lines
            if line.strip().startswith("File ") and not line.strip().startswith('File "<')
        ]
        exc = next(
            (
                line
                for line in reversed(lines)
                if re.match(r"^[\w.]+(Error|Exception|Exit|Interrupt|Warning)\b", line) or re.match(r"^[\w.]+: ", line)
            ),
            lines[-1] if lines else "",
        )
        exc_type = exc.split(":", 1)[0].strip()
        return f"{kind}|{exc_type}|{_frame_key(frames[-1]) if frames else ''}"
    m = re.search(r"panic: .*", text)
    if m:
        return f"{kind}|{normalize(m.group(0))[:80]}"
    last = next((line for line in reversed(err.splitlines()) if line.strip()), "")
    return f"{kind}|{normalize(last)[:80]}"


def first_error_line(err: str) -> str:
    lines = [line for line in err.splitlines() if line.strip()]
    return lines[-1][:300] if lines else ""


def _signal_name(sig_num: int) -> str | int:
    try:
        return signal.Signals(sig_num).name
    except ValueError:
        return sig_num


def _execute_subprocess(argv: list[str], stdin_data: bytes | None, workdir: Path, env: dict[str, str], timeout: float):
    try:
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=workdir,
            env=env,
            start_new_session=True,
        )
    except FileNotFoundError as e:
        raise SystemExit(f"command not found: {e}") from e
    try:
        out_b, err_b = proc.communicate(input=stdin_data, timeout=timeout)
        return proc.returncode, out_b.decode("utf-8", "replace"), err_b.decode("utf-8", "replace"), False
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
        out_b, err_b = proc.communicate()
        return None, out_b.decode("utf-8", "replace"), err_b.decode("utf-8", "replace"), True


def run_case(cfg, case, workdir: Path, patterns, ignore):
    argv = list(cfg["command"]) + [t for g in case["args"] for t in g]
    env = dict(os.environ)
    env.update(cfg.get("env", {}))
    t0 = time.monotonic()
    rc, out, err, timed_out = _execute_subprocess(argv, case["stdin"], workdir, env, cfg.get("timeout", 5))
    dt = round(time.monotonic() - t0, 3)
    ok_codes = cfg.get("ok_exit_codes", [0])
    combined = out + err
    kind = None
    if timed_out or rc is None:
        kind = "hang"
    elif rc < 0:
        kind = f"signal:{_signal_name(-rc)}"
    elif rc >= 128 and rc - 128 in (4, 6, 7, 8, 11):  # shell-style signal exit (SIGILL/ABRT/BUS/FPE/SEGV)
        kind = f"signal:{rc - 128}"
    elif any(pat in out or pat in err for pat in patterns):
        kind = "error-output"
    elif rc not in ok_codes:
        kind = f"exit:{rc}"
    if kind and any(re.search(ig, combined) for ig in ignore):
        kind = None
    return {
        "argv": argv,
        "rc": rc,
        "seconds": dt,
        "kind": kind,
        "signature": signature(kind, out, err) if kind else None,
        "message": first_error_line(err) if kind else None,
        "stdout_tail": out[-1500:],
        "stderr_tail": err[-3000:],
    }


def ddmin(items, test, budget):
    """Classic ddmin. test(subset) -> True if failure still reproduces. Returns (minimal, tests_used)."""
    used = 0
    n = 2
    while len(items) >= 2 and used < budget:
        chunk = max(1, len(items) // n)
        subsets = [items[i : i + chunk] for i in range(0, len(items), chunk)]
        reduced = False
        for i, s in enumerate(subsets):
            used += 1
            if test(s):
                items, n, reduced = s, 2, True
                break
            comp = [x for j, sub in enumerate(subsets) if j != i for x in sub]
            used += 1
            if len(subsets) > 2 and test(comp):
                items, n, reduced = comp, max(n - 1, 2), True
                break
            if used >= budget:
                break
        if not reduced:
            if n >= len(items):
                break
            n = min(n * 2, len(items))
    if len(items) == 1 and used < budget:
        used += 1
        if test([]):
            items = []
    return items, used


def shrink(cfg, case, sig, workdir, patterns, ignore, budget=200):
    def fails(c):
        r = run_case(cfg, c, workdir, patterns, ignore)
        return r["signature"] == sig

    args, used = ddmin([list(g) for g in case["args"]], lambda g: fails({"args": g, "stdin": case["stdin"]}), budget)
    stdin = case["stdin"]
    if stdin:
        lines = stdin.split(b"\n")
        if len(lines) > 1:
            lines, u = ddmin(lines, lambda ls: fails({"args": args, "stdin": b"\n".join(ls)}), budget - used)
            used += u
            stdin = b"\n".join(lines)
        if len(stdin) <= 2048 and used < budget:
            chars = [bytes([b]) for b in stdin]
            chars, u = ddmin(chars, lambda cs: fails({"args": args, "stdin": b"".join(cs)}), budget - used)
            used += u
            stdin = b"".join(chars)
    # simplify values: try replacing each value token with a shorter one
    for g in args:
        if len(g) == 2 and len(g[1]) > 8 and used < budget:
            for cand in (g[1][: len(g[1]) // 2], g[1][:8], "a"):
                used += 1
                old = g[1]
                g[1] = cand
                if fails({"args": args, "stdin": stdin}):
                    break
                g[1] = old
    return {"args": args, "stdin": stdin}, used


def encode_case(cfg, case):
    argv = list(cfg["command"]) + [t for g in case["args"] for t in g]
    stdin = case["stdin"]
    d = {"args": case["args"], "command_line": shlex.join(argv)}
    if stdin is not None:
        try:
            d["stdin_text"] = stdin.decode("utf-8")
        except UnicodeDecodeError:
            d["stdin_hex"] = stdin.hex()
    return d


def decode_case(d):
    stdin = None
    if "stdin_text" in d:
        stdin = d["stdin_text"].encode("utf-8", errors="surrogatepass")
    elif "stdin_hex" in d:
        stdin = bytes.fromhex(d["stdin_hex"])
    return {"args": d["args"], "stdin": stdin}


def replay(cfg, args, patterns, ignore):
    """Re-run recorded failures. Exit 1 if any still reproduces."""
    replay_path = Path(args.replay).resolve()
    try:
        data = json.loads(replay_path.read_text(encoding="utf-8"))
        fails = data["failures"]
        if not isinstance(fails, list):
            raise TypeError("failures must be a list")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as e:
        print_stderr(f"replay error: {e}")
        return 2
    workdir = replay_path.parent / "work"
    workdir.mkdir(parents=True, exist_ok=True)
    reproduced = 0
    for f in fails:
        case = decode_case(f["minimal"] or f["original"])
        r = run_case(cfg, case, workdir, patterns, ignore)
        same = r["signature"] == f["signature"]
        reproduced += same
        print(json.dumps({"signature": f["signature"], "reproduced": same, "got": r["signature"]}, ensure_ascii=False))
    print(f"reproduced {reproduced}/{len(fails)}")
    return 1 if reproduced else 0


def _run_fuzz_loop(
    cfg, args, out: Path, workdir: Path, gen: Gen, patterns, ignore, t0: float
) -> tuple[dict[str, dict], int]:
    failures: dict[str, dict] = {}
    done = 0
    with open(out / "runs.jsonl", "w", encoding="utf-8") as log:
        for i in range(args.runs):
            if time.monotonic() - t0 > args.max_seconds:
                print_stderr("[cli_monkey] time budget reached")
                break
            case = gen.case(cfg)
            r = run_case(cfg, case, workdir, patterns, ignore)
            done += 1
            log.write(
                json.dumps(
                    {"run": i, "kind": r["kind"], "rc": r["rc"], "seconds": r["seconds"], **encode_case(cfg, case)},
                    ensure_ascii=False,
                )
                + "\n"
            )
            if r["kind"]:
                f = failures.setdefault(
                    r["signature"],
                    {
                        "signature": r["signature"],
                        "kind": r["kind"],
                        "count": 0,
                        "first_run": i,
                        "original": encode_case(cfg, case),
                        "message": r["message"],
                        "stderr_tail": r["stderr_tail"],
                        "_case": case,
                    },
                )
                f["count"] += 1
    return failures, done


def _shrink_failures(cfg, args, workdir: Path, failures: dict[str, dict], patterns, ignore) -> None:
    for f in failures.values():
        case = f.pop("_case")
        if args.no_shrink:
            f["minimal"] = None
            continue
        mcase, used = shrink(
            cfg,
            {"args": [list(g) for g in case["args"]], "stdin": case["stdin"]},
            f["signature"],
            workdir,
            patterns,
            ignore,
            args.shrink_budget,
        )
        f["minimal"] = encode_case(cfg, mcase)
        f["shrink_tests"] = used
        # reproducibility of minimal case (3 tries)
        f["reproduce_rate"] = (
            f"{sum(run_case(cfg, mcase, workdir, patterns, ignore)['signature'] == f['signature'] for _ in range(3))}/3"
        )


def _write_and_print_summary(cfg, out: Path, seed: int, done: int, elapsed: float, failures: dict[str, dict]) -> None:
    summary: dict[str, object] = {
        "seed": seed,
        "runs": done,
        "seconds": round(elapsed, 1),
        "failures": len(failures),
        "by_kind": {},
        "command": cfg["command"],
        "out": str(out),
    }
    by_kind: dict[str, int] = {}
    for f in failures.values():
        by_kind[f["kind"]] = by_kind.get(f["kind"], 0) + f["count"]
    summary["by_kind"] = by_kind
    (out / "failures.json").write_text(
        json.dumps({"seed": seed, "failures": list(failures.values())}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for f in failures.values():
        m = f["minimal"] or f["original"]
        print(
            f"\n[{f['kind']}] x{f['count']}  {f['signature']}\n  message: {f.get('message') or ''}\n  repro: {m['command_line']}"
            + (
                f"  <<< stdin {m.get('stdin_text', m.get('stdin_hex', ''))[:200]!r}"
                if ("stdin_text" in m or "stdin_hex" in m)
                else ""
            )
        )


def run(cfg, args, patterns, ignore):
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(1, 2**31)
    out = Path(args.out or f"monkey-runs/{time.strftime('%Y%m%d-%H%M%S')}-seed{seed}")
    # Generated input files live in <out>/work so that repro commands stay valid after the run.
    workdir = (out / "work").resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    print_stderr(f"[cli_monkey] seed={seed} runs={args.runs} out={out}")
    gen = Gen(random.Random(seed), workdir)
    t0 = time.monotonic()
    failures, done = _run_fuzz_loop(cfg, args, out, workdir, gen, patterns, ignore, t0)
    _shrink_failures(cfg, args, workdir, failures, patterns, ignore)
    _write_and_print_summary(cfg, out, seed, done, time.monotonic() - t0, failures)
    return 1 if failures else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--runs", type=int, default=300)
    ap.add_argument("--max-seconds", type=float, default=300)
    ap.add_argument("--out")
    ap.add_argument("--no-shrink", action="store_true")
    ap.add_argument("--shrink-budget", type=int, default=200)
    ap.add_argument("--replay", help="failures.json to re-run (minimal cases)")
    args = ap.parse_args()

    try:
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        if not isinstance(cfg, dict) or not (isinstance(cfg.get("command"), list) and cfg["command"]):
            raise ValueError("config.command must be a non-empty list")
        ignore = cfg.get("ignore_patterns", [])
        if not isinstance(ignore, list) or not all(isinstance(p, str) for p in ignore):
            raise ValueError("config.ignore_patterns must be a list of regex strings")
        for pat in ignore:
            re.compile(pat)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, re.error) as e:
        print_stderr(f"config error: {e}")
        return 2
    patterns = cfg.get("error_patterns", DEFAULT_ERROR_PATTERNS)

    return replay(cfg, args, patterns, ignore) if args.replay else run(cfg, args, patterns, ignore)


if __name__ == "__main__":
    sys.exit(main())

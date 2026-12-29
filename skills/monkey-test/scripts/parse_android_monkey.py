#!/usr/bin/env python3
"""Summarize an `adb shell monkey -v -v -v` log (and optionally a logcat dump) as JSON.

Usage: python3 parse_android_monkey.py monkey.log [--logcat logcat.txt]
Exit code: 0 = no crash/ANR found, 1 = crash/ANR found, 2 = file error.
"""

import argparse
import json
import re
import sys
from pathlib import Path


def norm(s):
    return re.sub(r"\d+", "<N>", re.sub(r"0x[0-9a-fA-F]+", "<ADDR>", s)).strip()[:200]


def parse_monkey(text):
    lines = text.splitlines()
    res = {
        "seed": None,
        "count": None,
        "events_injected": None,
        "finished": "// Monkey finished" in text,
        "crashes": [],
        "anrs": [],
        "last_events_before_failure": [],
    }
    m = re.search(r":Monkey: seed=(-?\d+) count=(\d+)", text)
    if m:
        res["seed"], res["count"] = int(m.group(1)), int(m.group(2))
    m = re.findall(r"Events injected: (\d+)", text)
    if m:
        res["events_injected"] = int(m[-1])
    events = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith(":Sending") or line.startswith("    // Rejecting") or line.startswith(":Switch"):
            events.append(line.strip())
            events = events[-15:]
        if line.startswith("// CRASH:"):
            block = [line]
            j = i + 1
            while j < len(lines) and lines[j].startswith("//") and not lines[j].startswith("// CRASH:"):
                block.append(lines[j])
                j += 1
            short = next((b[len("// Short Msg: ") :] for b in block if b.startswith("// Short Msg:")), "")
            long_ = next((b[len("// Long Msg: ") :] for b in block if b.startswith("// Long Msg:")), "")
            frame = next((b[2:].strip() for b in block if "\tat " in b), "")
            res["crashes"].append(
                {
                    "header": line,
                    "short_msg": short,
                    "long_msg": long_,
                    "top_frame": frame.strip(),
                    "signature": f"crash|{norm(long_ or short)}|{norm(frame)}",
                    "stack": "\n".join(block[:40]),
                }
            )
            res["last_events_before_failure"] = list(events)
            i = j
            continue
        if line.startswith("// NOT RESPONDING:"):
            block = lines[i : i + 30]
            reason = next((b for b in block if b.startswith("Reason:") or "Reason:" in b), "")
            res["anrs"].append({"header": line, "reason": reason.strip(), "signature": f"anr|{norm(line)}"})
            res["last_events_before_failure"] = list(events)
        i += 1
    return res


def parse_logcat(text):
    out = {"fatal_exceptions": [], "anr_in": [], "native_crashes": 0}
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "FATAL EXCEPTION" in line:
            out["fatal_exceptions"].append("\n".join(lines[i : i + 12]))
        elif "ANR in" in line:
            out["anr_in"].append(line.strip())
        elif "*** *** *** *** ***" in line:
            out["native_crashes"] += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("monkey_log")
    ap.add_argument("--logcat")
    a = ap.parse_args()
    try:
        res = parse_monkey(Path(a.monkey_log).read_text(errors="replace"))
        if a.logcat:
            res["logcat"] = parse_logcat(Path(a.logcat).read_text(errors="replace"))
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    sigs = {}
    for c in res["crashes"] + res["anrs"]:
        sigs[c["signature"]] = sigs.get(c["signature"], 0) + 1
    res["unique_signatures"] = sigs
    if res["seed"] is not None:
        res["reproduce_hint"] = f"adb shell monkey -s {res['seed']} <same options> {res['count']}"
    print(json.dumps(res, ensure_ascii=False, indent=2))
    found = (
        res["crashes"]
        or res["anrs"]
        or (
            a.logcat
            and (res["logcat"]["fatal_exceptions"] or res["logcat"]["anr_in"] or res["logcat"]["native_crashes"])
        )
    )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

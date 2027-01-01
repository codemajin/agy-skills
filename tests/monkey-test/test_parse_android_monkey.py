"""Unit and CLI tests for skills/monkey-test/scripts/parse_android_monkey.py."""

import json
from pathlib import Path
from typing import Any

from _helpers import load_skill_module, run_skill_cli

mod: Any = load_skill_module("monkey-test", "parse_android_monkey.py")

CLEAN_MONKEY_LOG = """:Monkey: seed=42 count=1000
:Sending Touch (ACTION_DOWN): 0:(100.0,200.0)
Events injected: 1000
// Monkey finished
"""

CRASH_AND_ANR_LOG = """:Monkey: seed=99 count=500
:Sending Touch (ACTION_DOWN): 0:(10.0,20.0)
:Switch: #Intent;action=android.intent.action.MAIN;end
// CRASH: com.example.app (pid 1234)
// Short Msg: java.lang.NullPointerException
// Long Msg: java.lang.NullPointerException: Attempt to invoke virtual method on object 0x7f1234
// \tat com.example.app.MainActivity.onCreate(MainActivity.java:42)
:Sending Key (ACTION_DOWN): 23
// NOT RESPONDING: com.example.app (pid 1234)
Reason: Input dispatching timed out
Events injected: 250
"""

SAMPLE_LOGCAT = """01-01 12:00:00.000 E/AndroidRuntime: FATAL EXCEPTION: main
Process: com.example.app, PID: 1234
java.lang.IllegalStateException: Boom
01-01 12:00:01.000 E/ActivityManager: ANR in com.example.app
01-01 12:00:02.000 F/DEBUG: *** *** *** *** *** *** *** *** ***
"""


class TestUnitParsers:
    def test_norm_replaces_addresses_and_numbers(self) -> None:
        assert mod.norm("Error at 0xdeadbeef line 42") == "Error at <ADDR> line <N>"

    def test_parse_monkey_extracts_seed_events_crashes_and_anrs(self) -> None:
        res = mod.parse_monkey(CRASH_AND_ANR_LOG)
        assert res["seed"] == 99
        assert res["count"] == 500
        assert res["events_injected"] == 250
        assert res["finished"] is False
        assert len(res["crashes"]) == 1
        assert res["crashes"][0]["short_msg"] == "java.lang.NullPointerException"
        assert "MainActivity.java:<N>" in res["crashes"][0]["signature"]
        assert len(res["anrs"]) == 1
        assert "Input dispatching timed out" in res["anrs"][0]["reason"]
        assert len(res["last_events_before_failure"]) == 3

    def test_parse_logcat_counts_fatal_anr_and_native_crashes(self) -> None:
        lc = mod.parse_logcat(SAMPLE_LOGCAT)
        assert len(lc["fatal_exceptions"]) == 1
        assert len(lc["anr_in"]) == 1
        assert lc["native_crashes"] == 1

    def test_parse_monkey_boundaries_empty_negative_seed_event_cap_and_duplicates(self) -> None:
        empty = mod.parse_monkey("")
        assert empty["seed"] is None
        assert empty["finished"] is False
        assert empty["crashes"] == []

        events = "\n".join(f":Sending Touch (ACTION_DOWN): 0:({i}.0,0.0)" for i in range(20))
        log = (
            ":Monkey: seed=-12345 count=100\n"
            f"{events}\n"
            "// CRASH: com.example.app (pid 1)\n"
            "// Short Msg: java.lang.RuntimeException\n"
            "// \tat com.example.A.run(A.java:10)\n"
            ":Sending Key (ACTION_DOWN): 4\n"
            "// CRASH: com.example.app (pid 2)\n"
            "// Short Msg: java.lang.RuntimeException\n"
            "// \tat com.example.A.run(A.java:99)\n"
        )
        res = mod.parse_monkey(log)
        assert res["seed"] == -12345
        assert len(res["crashes"]) == 2
        assert res["crashes"][0]["signature"] == res["crashes"][1]["signature"]
        assert len(res["last_events_before_failure"]) == 15


class TestCLI:
    def test_clean_log_exits_zero(self, tmp_path: Path) -> None:
        log = tmp_path / "clean.log"
        log.write_text(CLEAN_MONKEY_LOG, encoding="utf-8")

        res = run_skill_cli("monkey-test", "parse_android_monkey.py", [str(log)])
        assert res.returncode == 0
        data = json.loads(res.stdout)
        assert data["finished"] is True
        assert data["crashes"] == []
        assert data["anrs"] == []
        assert data["reproduce_hint"] == "adb shell monkey -s 42 <same options> 1000"

    def test_crash_and_logcat_exit_one(self, tmp_path: Path) -> None:
        log = tmp_path / "crash.log"
        log.write_text(CRASH_AND_ANR_LOG, encoding="utf-8")
        lc = tmp_path / "logcat.txt"
        lc.write_text(SAMPLE_LOGCAT, encoding="utf-8")

        res = run_skill_cli("monkey-test", "parse_android_monkey.py", [str(log), "--logcat", str(lc)])
        assert res.returncode == 1
        data = json.loads(res.stdout)
        assert len(data["unique_signatures"]) == 2
        assert data["logcat"]["native_crashes"] == 1

    def test_missing_file_exits_two(self, tmp_path: Path) -> None:
        res = run_skill_cli("monkey-test", "parse_android_monkey.py", [str(tmp_path / "missing.log")])
        assert res.returncode == 2
        assert "error:" in res.stderr

    def test_clean_monkey_with_failing_logcat_and_missing_logcat_and_invalid_utf8(self, tmp_path: Path) -> None:
        clean_log = tmp_path / "clean.log"
        clean_log.write_bytes(b"invalid utf8: \xff\xfe\n// Monkey finished\n")
        lc = tmp_path / "logcat.txt"
        lc.write_text(SAMPLE_LOGCAT, encoding="utf-8")

        # Clean monkey log without seed omits reproduce_hint; failing logcat triggers exit 1
        res_lc = run_skill_cli("monkey-test", "parse_android_monkey.py", [str(clean_log), "--logcat", str(lc)])
        assert res_lc.returncode == 1
        data = json.loads(res_lc.stdout)
        assert "reproduce_hint" not in data
        assert data["logcat"]["native_crashes"] == 1

        # Missing --logcat file triggers exit 2
        res_missing_lc = run_skill_cli(
            "monkey-test",
            "parse_android_monkey.py",
            [str(clean_log), "--logcat", str(tmp_path / "no-logcat.txt")],
        )
        assert res_missing_lc.returncode == 2

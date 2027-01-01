"""Unit and CLI tests for skills/monkey-test/scripts/cli_monkey.py."""

import json
import random
import sys
from pathlib import Path
from typing import Any

import pytest
from _helpers import load_skill_module, run_skill_cli

mod: Any = load_skill_module("monkey-test", "cli_monkey.py")


class TestHelpers:
    def test_normalize_signature_and_first_error_line(self) -> None:
        assert mod.normalize("Crash at 0x7ff01234 line 42 'foo'") == "Crash at <ADDR> line <N> <S>"

        tb = (
            "Traceback (most recent call last):\n"
            '  File "/tmp/app.py", line 12, in parse\n'
            "    return int(x)\n"
            "ValueError: invalid literal for int()\n"
        )
        assert mod.signature("exit:1", "", tb) == "exit:1|ValueError|app.py:parse"
        assert mod.first_error_line(tb) == "ValueError: invalid literal for int()"

    def test_ddmin_shrinks_to_minimal_failing_subset(self) -> None:
        items = ["a", "b", "BOOM", "c", "d", "e"]
        minimal, used = mod.ddmin(items, lambda sub: "BOOM" in sub, budget=50)
        assert minimal == ["BOOM"]
        assert used > 0

    def test_ddmin_loop_boundaries_empty_single_and_budget_limit(self) -> None:
        # 0 items
        assert mod.ddmin([], lambda sub: True, budget=10) == ([], 0)
        # 1 item that still fails on empty subset -> shrinks to []
        assert mod.ddmin(["x"], lambda sub: True, budget=10) == ([], 1)
        # 1 item that does not fail on empty subset -> stays ["x"]
        assert mod.ddmin(["x"], lambda sub: sub == ["x"], budget=10) == (["x"], 1)
        # Budget exhaustion stops early without exceeding budget
        _, used = mod.ddmin(list(range(10)), lambda sub: False, budget=2)
        assert used <= 2

    def test_run_case_hang_ok_exit_codes_and_ignore_patterns(self, tmp_path: Path) -> None:
        # Timeout -> kind == "hang"
        hang_cfg = {"command": [sys.executable, "-c", "import time; time.sleep(5)"], "timeout": 0.1}
        res_hang = mod.run_case(hang_cfg, {"args": [], "stdin": None}, tmp_path, [], [])
        assert res_hang["kind"] == "hang"

        # Non-zero exit code allowed via ok_exit_codes -> kind is None
        ok_cfg = {"command": [sys.executable, "-c", "import sys; sys.exit(2)"], "ok_exit_codes": [0, 2]}
        res_ok = mod.run_case(ok_cfg, {"args": [], "stdin": None}, tmp_path, [], [])
        assert res_ok["kind"] is None

        # Error pattern suppressed by ignore_patterns -> kind is None
        ign_cfg = {"command": [sys.executable, "-c", "import sys; sys.stderr.write('Fatal error: benign\\n')"]}
        res_ign = mod.run_case(ign_cfg, {"args": [], "stdin": None}, tmp_path, ["Fatal error"], ["benign"])
        assert res_ign["kind"] is None

    def test_encode_and_decode_case_roundtrip_text_and_binary(self) -> None:
        cfg = {"command": ["echo"]}
        text_case = {"args": [["--flag", "val"]], "stdin": b"hello\n"}
        enc_text = mod.encode_case(cfg, text_case)
        assert enc_text["stdin_text"] == "hello\n"
        assert mod.decode_case(enc_text) == text_case

        bin_case = {"args": [["x"]], "stdin": b"\xff\xfe\x00"}
        enc_bin = mod.encode_case(cfg, bin_case)
        assert "stdin_hex" in enc_bin
        assert mod.decode_case(enc_bin) == bin_case

    def test_gen_is_deterministic_for_same_seed(self, tmp_path: Path) -> None:
        cfg = {
            "flags": {"--num": "int", "--flag": "bool", "--mode": ["a", "b"]},
            "positional": ["str?"],
            "stdin": "json",
        }
        g1 = mod.Gen(random.Random(12345), tmp_path / "w1")  # noqa: S311
        g2 = mod.Gen(random.Random(12345), tmp_path / "w2")  # noqa: S311
        assert g1.case(cfg) == g2.case(cfg)


class TestCLI:
    def test_passing_target_exits_zero_and_writes_artifacts(self, tmp_path: Path) -> None:
        target = tmp_path / "ok_cli.py"
        target.write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
        cfg_path = tmp_path / "monkey.json"
        cfg_path.write_text(
            json.dumps(
                {
                    "command": [sys.executable, str(target)],
                    "flags": {"--count": "int"},
                    "stdin": "none",
                }
            ),
            encoding="utf-8",
        )
        out_dir = tmp_path / "out-pass"

        res = run_skill_cli(
            "monkey-test",
            "cli_monkey.py",
            ["--config", str(cfg_path), "--seed", "7", "--runs", "5", "--out", str(out_dir)],
        )
        assert res.returncode == 0
        summary = json.loads(res.stdout)
        assert summary["seed"] == 7
        assert summary["runs"] == 5
        assert summary["failures"] == 0
        assert (out_dir / "summary.json").is_file()
        assert (out_dir / "failures.json").is_file()
        assert len((out_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines()) == 5

    def test_failing_target_detects_shrinks_and_replays(self, tmp_path: Path) -> None:
        target = tmp_path / "buggy_cli.py"
        target.write_text(
            "import sys\nif '--boom' in sys.argv:\n    raise ValueError('triggered boom')\nsys.exit(0)\n",
            encoding="utf-8",
        )
        cfg_path = tmp_path / "monkey.json"
        cfg_path.write_text(
            json.dumps(
                {
                    "command": [sys.executable, str(target)],
                    "flags": {"--boom": "bool", "--noise": "str"},
                    "stdin": "none",
                }
            ),
            encoding="utf-8",
        )
        out_dir = tmp_path / "out-fail"

        res = run_skill_cli(
            "monkey-test",
            "cli_monkey.py",
            [
                "--config",
                str(cfg_path),
                "--seed",
                "1",
                "--runs",
                "15",
                "--shrink-budget",
                "30",
                "--out",
                str(out_dir),
            ],
        )
        assert res.returncode == 1
        failures_data = json.loads((out_dir / "failures.json").read_text(encoding="utf-8"))
        assert len(failures_data["failures"]) >= 1
        f0 = failures_data["failures"][0]
        assert "ValueError" in f0["signature"]
        assert f0["minimal"]["args"] == [["--boom"]]

        # Replay recorded failures and confirm reproduction (exit 1)
        res_replay = run_skill_cli(
            "monkey-test",
            "cli_monkey.py",
            ["--config", str(cfg_path), "--replay", str(out_dir / "failures.json")],
        )
        assert res_replay.returncode == 1
        assert "reproduced 1/1" in res_replay.stdout

    def test_invalid_config_exits_two(self, tmp_path: Path) -> None:
        bad_cfg = tmp_path / "bad.json"
        bad_cfg.write_text(json.dumps({"command": []}), encoding="utf-8")
        res = run_skill_cli("monkey-test", "cli_monkey.py", ["--config", str(bad_cfg)])
        assert res.returncode == 2
        assert "config error" in res.stderr

    @pytest.mark.parametrize(
        ("script_body", "expected_rc", "expected_summary"),
        [
            ("import sys\nif '--boom' in sys.argv:\n    sys.exit(3)\n", 1, "reproduced 1/1"),
            ("import sys\nsys.exit(0)\n", 0, "reproduced 0/1"),
        ],
    )
    def test_replay_with_fixed_failures_json(
        self,
        tmp_path: Path,
        script_body: str,
        expected_rc: int,
        expected_summary: str,
    ) -> None:
        target = tmp_path / "target.py"
        target.write_text(script_body, encoding="utf-8")
        cfg_path = tmp_path / "monkey.json"
        cfg_path.write_text(json.dumps({"command": [sys.executable, str(target)]}), encoding="utf-8")
        failures_path = tmp_path / "failures.json"
        failures_path.write_text(
            json.dumps(
                {
                    "seed": 1,
                    "failures": [
                        {
                            "signature": "exit:3|",
                            "minimal": {"args": [["--boom"]]},
                            "original": {"args": [["--boom"]]},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        res = run_skill_cli(
            "monkey-test",
            "cli_monkey.py",
            ["--config", str(cfg_path), "--replay", str(failures_path)],
        )
        assert res.returncode == expected_rc
        assert expected_summary in res.stdout

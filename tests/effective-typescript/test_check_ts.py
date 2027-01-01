"""Unit and CLI tests for skills/effective-typescript/scripts/check_ts.py."""

import json
from pathlib import Path
from typing import Any

from _helpers import load_skill_module, run_skill_cli, write_files

mod: Any = load_skill_module("effective-typescript", "check_ts.py")


class TestHelpers:
    def test_strip_jsonc_and_resolve_extends(self, tmp_path: Path) -> None:
        raw = '{\n  // line comment\n  "compilerOptions": {\n    /* block */\n    "strict": true,\n  },\n}\n'
        parsed = json.loads(mod.strip_jsonc(raw))
        assert parsed == {"compilerOptions": {"strict": True}}

        write_files(
            tmp_path,
            {
                "tsconfig.base.json": json.dumps({"compilerOptions": {"strict": True, "skipLibCheck": True}}),
                "tsconfig.json": json.dumps(
                    {
                        "extends": "./tsconfig.base",
                        "compilerOptions": {"noUncheckedIndexedAccess": True},
                    }
                ),
            },
        )
        notes: list[str] = []
        opts, origin = mod.load_tsconfig(tmp_path / "tsconfig.json", notes)
        assert opts["strict"] is True
        assert opts["noUncheckedIndexedAccess"] is True
        assert origin["strict"].endswith("tsconfig.base.json")
        assert notes == []

    def test_missing_and_circular_extends_record_notes(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "tsconfig.missing.json": json.dumps({"extends": "./does-not-exist.json", "compilerOptions": {}}),
                "tsconfig.a.json": json.dumps({"extends": "./tsconfig.b.json", "compilerOptions": {}}),
                "tsconfig.b.json": json.dumps({"extends": "./tsconfig.a.json", "compilerOptions": {}}),
            },
        )
        missing_notes: list[str] = []
        mod.load_tsconfig(tmp_path / "tsconfig.missing.json", missing_notes)
        assert any("Could not resolve extends" in n for n in missing_notes)

        cycle_notes: list[str] = []
        mod.load_tsconfig(tmp_path / "tsconfig.a.json", cycle_notes)
        assert any("Circular extends" in n for n in cycle_notes)

    def test_diamond_extends_and_traversal_confinement(self, tmp_path: Path) -> None:
        outside = tmp_path / "outside.json"
        outside.write_text(json.dumps({"compilerOptions": {"strict": True}}), encoding="utf-8")
        project = tmp_path / "proj"
        write_files(
            project,
            {
                "tsconfig.base.json": json.dumps({"compilerOptions": {"strict": True}}),
                "tsconfig.a.json": json.dumps({"extends": "./tsconfig.base.json", "compilerOptions": {"noEmit": True}}),
                "tsconfig.b.json": json.dumps(
                    {"extends": "./tsconfig.base.json", "compilerOptions": {"skipLibCheck": True}}
                ),
                "tsconfig.diamond.json": json.dumps({"extends": ["./tsconfig.a.json", "./tsconfig.b.json"]}),
                "tsconfig.escape.json": json.dumps({"extends": "../outside.json"}),
            },
        )
        diamond_notes: list[str] = []
        opts, _ = mod.load_tsconfig(project / "tsconfig.diamond.json", diamond_notes, root=project)
        assert opts["strict"] is True
        assert opts["noEmit"] is True
        assert opts["skipLibCheck"] is True
        assert diamond_notes == []

        escape_notes: list[str] = []
        esc_opts, _ = mod.load_tsconfig(project / "tsconfig.escape.json", escape_notes, root=project)
        assert esc_opts == {}
        assert any("Could not resolve extends" in n for n in escape_notes)

    def test_blank_code_preserves_lines_and_blanks_strings_and_comments(self) -> None:
        src = 'const s = "as any"; // as any\n/* enum X {} */\nconst x = 1 as any;\n'
        blanked = mod.blank_code(src)
        assert blanked.count("\n") == src.count("\n")
        assert blanked.count("as any") == 1
        assert "enum" not in blanked


class TestCoreRules:
    def test_clean_strict_tsconfig_and_source_have_no_findings(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps({"devDependencies": {"typescript": "6.0.0"}}),
                "tsconfig.json": json.dumps(
                    {
                        "compilerOptions": {
                            "strict": True,
                            "noUncheckedIndexedAccess": True,
                            "verbatimModuleSyntax": True,
                            "skipLibCheck": True,
                            "types": ["node"],
                        }
                    }
                ),
                "src/index.ts": "export function greet(name: string): string {\n  return `Hello, ${name}`;\n}\n",
            },
        )
        notes: list[str] = []
        assert mod.check_tsconfig(tmp_path / "tsconfig.json", tmp_path, 6, notes) == []
        assert mod.check_source(tmp_path / "src/index.ts", tmp_path) == []

    def test_tsconfig_rules_tsc001_through_tsc032(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "tsconfig.json": json.dumps(
                    {
                        "compilerOptions": {
                            "target": "es5",
                            "importsNotUsedAsValues": "error",
                            "ignoreDeprecations": "5.0",
                            "strict": False,
                            "strictNullChecks": False,
                            "paths": {"@app/*": ["src/app/*"]},
                            "module": "nodenext",
                            "allowImportingTsExtensions": True,
                        }
                    }
                )
            },
        )
        notes: list[str] = []
        ids = {f.id for f in mod.check_tsconfig(tmp_path / "tsconfig.json", tmp_path, 6, notes)}
        expected = {"TSC001", "TSC002", "TSC003", "TSC004", "TSC010", "TSC012", "TSC020", "TSC021", "TSC031", "TSC032"}
        assert expected <= ids

    def test_source_rules_src001_through_src061(self, tmp_path: Path) -> None:
        src = """
// @ts-ignore
// @ts-expect-error
import cfg from './cfg.json' assert { type: 'json' };
import fs = require('fs');
enum Color { Red, Blue }
module Legacy { export const x = 1; }
namespace Utils { export const y = 2; }
class Service {
  constructor(private readonly name: string) {}
}
const a: any = 1 as any;
const b = a as unknown as string;
const c = JSON.parse(raw) as User;
const d = JSON.parse(raw);
try {
  items.forEach(async (item) => { console.log(item!); });
} catch (e: any) {
  console.log(e);
}
"""
        p = tmp_path / "bad.ts"
        p.write_text(src, encoding="utf-8")
        ids = {f.id for f in mod.check_source(p, tmp_path)}
        expected = {
            "SRC001",
            "SRC002",
            "SRC003",
            "SRC004",
            "SRC010",
            "SRC020",
            "SRC021",
            "SRC022",
            "SRC030",
            "SRC031",
            "SRC032",
            "SRC040",
            "SRC041",
            "SRC050",
            "SRC060",
            "SRC061",
        }
        assert expected <= ids


class TestCLI:
    def test_json_output_no_source_and_node_direct_elevation(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps(
                    {
                        "scripts": {"start": "node src/index.ts"},
                        "devDependencies": {"typescript": "6.0.0"},
                    }
                ),
                "tsconfig.json": json.dumps(
                    {
                        "compilerOptions": {
                            "strict": True,
                            "noUncheckedIndexedAccess": True,
                            "verbatimModuleSyntax": True,
                            "skipLibCheck": True,
                            "types": ["node"],
                        }
                    }
                ),
                "src/index.ts": "enum Mode { Fast, Safe }\n",
            },
        )

        # With source scan: SRC001 is elevated to critical due to `node src/index.ts`
        res = run_skill_cli("effective-typescript", "check_ts.py", [str(tmp_path), "--format", "json"])
        assert res.returncode == 1
        data = json.loads(res.stdout)
        assert data["source_files_scanned"] == 1
        assert any(f["id"] == "SRC001" and f["severity"] == "critical" for f in data["findings"])

        # --no-source skips source scan and exits 0 on clean tsconfig
        res_nosrc = run_skill_cli("effective-typescript", "check_ts.py", [str(tmp_path), "--no-source"])
        assert res_nosrc.returncode == 0

    def test_error_exit_codes(self, tmp_path: Path) -> None:
        assert run_skill_cli("effective-typescript", "check_ts.py", [str(tmp_path / "missing")]).returncode == 2
        bad_cfg = tmp_path / "tsconfig.json"
        bad_cfg.write_text("{invalid json", encoding="utf-8")
        assert run_skill_cli("effective-typescript", "check_ts.py", [str(bad_cfg)]).returncode == 2

"""Unit and CLI tests for skills/effective-react/scripts/check_react.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from conftest import load_skill_module, run_skill_cli, write_files

mod: Any = load_skill_module("effective-react", "check_react.py")


def _scan(root: Path, *, excludes: set[str] | None = None, max_files: int = 5000) -> list[Any]:
    checker = mod.Checker(str(root), mod.DEFAULT_EXCLUDES | (excludes or set()), max_files)
    return checker.run()


def _rules(root: Path) -> set[str]:
    return {f.rule for f in _scan(root)}


class TestHelpers:
    def test_strip_comments_has_directive_and_parse_version(self) -> None:
        src = "// comment\n/* multi\nline */\n'use client';\nconst s = '// keep';"
        cleaned = mod.strip_comments(src)
        assert cleaned.count("\n") == src.count("\n")
        assert "'// keep'" in cleaned
        assert mod.has_directive(cleaned, "use client") is True
        assert mod.has_directive(cleaned, "use server") is False

        assert mod.parse_version("^16.4.5") == (16, 4, 5)
        assert mod.parse_version("latest") == ("latest",)
        assert mod.parse_version("workspace:*") is None


class TestCoreRules:
    def test_clean_react19_next16_project_has_no_findings(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps(
                    {
                        "dependencies": {"next": "16.4.5", "react": "19.3.1", "react-dom": "19.3.1"},
                        "scripts": {"lint": "eslint ."},
                    }
                ),
                "app/page.tsx": "export default async function Page({ params }) {\n  const { id } = await params;\n  return <main>{id}</main>;\n}\n",
                "app/components/Counter.tsx": "'use client';\nimport { useState } from 'react';\nexport function Counter() {\n  const [n, setN] = useState(0);\n  return <button onClick={() => setN(n + 1)}>{n}</button>;\n}\n",
            },
        )
        assert _scan(tmp_path) == []

    def test_package_next_config_and_env_findings(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps(
                    {
                        "dependencies": {"next": "16.0.0", "react": "18.2.0", "typescript": "7.0.0"},
                        "scripts": {"lint": "next lint"},
                    }
                ),
                "next.config.ts": (
                    "export default {\n"
                    "  cacheComponents: true,\n"
                    "  publicRuntimeConfig: {},\n"
                    "  experimental: { ppr: true },\n"
                    "  images: { domains: ['a.com'], dangerouslyAllowSVG: true },\n"
                    "  typescript: { useTypeScriptCli: false },\n"
                    "};\n"
                ),
                ".env.local": "NEXT_PUBLIC_API_SECRET=shh\nNEXT_PUBLIC_PUBLISHABLE_KEY=ok\n",
                "middleware.ts": "export function middleware() {}\n",
                "app/@modal/page.tsx": "export default function Modal() { return <div />; }\n",
            },
        )
        rules = _rules(tmp_path)
        expected = {
            "next-vulnerable",
            "react-old",
            "next-lint-removed",
            "runtime-config-removed",
            "experimental-removed",
            "images-domains",
            "images-dangerous",
            "ts7-api-checker",
            "public-secret",
            "middleware-deprecated",
            "slot-default-missing",
        }
        assert expected <= rules

    def test_boundaries_actions_cache_xss_and_react_antipatterns(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps({"dependencies": {"next": "16.4.5", "react": "19.3.1"}}),
                "next.config.ts": "export default { cacheComponents: true };\n",
                "app/page.tsx": (
                    "import { useState } from 'react';\n"
                    "export const dynamic = 'force-dynamic';\n"
                    "export default function Page({ params }) {\n"
                    "  const [x] = useState(0);\n"
                    "  const id = params.id;\n"
                    "  const c = cookies().get('a');\n"
                    "  revalidateTag('posts');\n"
                    "  return <Image src='/a.png' priority />;\n"
                    "}\n"
                ),
                "app/actions.ts": (
                    "'use server';\n"
                    "export async function removeUser(id: string) {\n"
                    "  await db.user.delete({ where: { id } });\n"
                    "}\n"
                ),
                "app/cached.ts": (
                    "'use cache';\n"
                    "export async function getData() {\n"
                    "  const c = cookies();\n"
                    "  return c;\n"
                    "}\n"
                ),
                "app/error.tsx": "export default function Err() { return <p>err</p>; }\n",
                "components/Bad.tsx": (
                    "'use client';\n"
                    "import { useEffect, forwardRef } from 'react';\n"
                    "const secret = process.env.DATABASE_SECRET;\n"
                    "export const Bad = forwardRef(function Bad({ items, html }) {\n"
                    "  useEffect(() => {\n"
                    "    setCount(1);\n"
                    "    fetch('/api');\n"
                    "  }, []);\n"
                    "  return (\n"
                    "    <div dangerouslySetInnerHTML={{ __html: html }}>\n"
                    "      <a href='javascript:alert(1)'>x</a>\n"
                    "      {items.map((it, idx) => <li key={idx}>{it}</li>)}\n"
                    "    </div>\n"
                    "  );\n"
                    "});\n"
                ),
            },
        )
        rules = _rules(tmp_path)
        expected = {
            "missing-use-client",
            "segment-config-with-cache-components",
            "sync-params",
            "sync-request-api",
            "revalidate-tag-one-arg",
            "image-priority",
            "action-no-auth",
            "runtime-api-in-use-cache",
            "use-cache-no-cachelife",
            "error-not-client",
            "client-env",
            "forward-ref",
            "set-state-in-effect",
            "effect-fetch-no-cleanup",
            "dangerously-set-inner-html",
            "javascript-url",
            "index-key",
        }
        assert expected <= rules


class TestCLI:
    def test_json_output_min_severity_and_exclude(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps({"dependencies": {"next": "14.2.0", "react": "19.3.1"}}),
                "ignored/Bad.tsx": "export function Bad() { return <a href='javascript:void(0)'>x</a>; }\n",
            },
        )

        res = run_skill_cli(
            "effective-react",
            "check_react.py",
            [str(tmp_path), "--format", "json", "--min-severity", "critical", "--exclude", "ignored"],
        )
        assert res.returncode == 1
        data = json.loads(res.stdout)
        assert data["next"] is True
        assert {f["rule"] for f in data["findings"]} == {"next-eol"}

    def test_clean_exit_zero_and_missing_dir_exit_two(self, tmp_path: Path) -> None:
        res_clean = run_skill_cli("effective-react", "check_react.py", [str(tmp_path)])
        assert res_clean.returncode == 0
        assert "No findings" in res_clean.stdout

        res_missing = run_skill_cli("effective-react", "check_react.py", [str(tmp_path / "does-not-exist")])
        assert res_missing.returncode == 2
        assert "not a directory" in res_missing.stderr

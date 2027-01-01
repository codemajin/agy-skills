"""Unit and CLI tests for skills/effective-vuejs/scripts/check_vue.py."""

import json
from pathlib import Path
from typing import Any

import pytest
from _helpers import load_skill_module, run_skill_cli, write_files

mod: Any = load_skill_module("effective-vuejs", "check_vue.py")


def _scan(root: Path, *, excludes: set[str] | None = None, max_files: int = 5000) -> list[Any]:
    checker = mod.Checker(str(root), mod.DEFAULT_EXCLUDES | (excludes or set()), max_files)
    return checker.run()


def _rules(root: Path) -> set[str]:
    return {f.rule for f in _scan(root)}


class TestHelpers:
    def test_major_minor_patch_parsing(self) -> None:
        assert mod.Checker.major_minor_patch("^4.6.4") == (4, 6, 4)
        assert mod.Checker.major_minor_patch("~3.5.0") == (3, 5, 0)
        assert mod.Checker.major_minor_patch("latest") == ("latest",)
        assert mod.Checker.major_minor_patch("workspace:*") is None


class TestCoreRules:
    def test_clean_vue35_nuxt4_project_has_no_findings(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps(
                    {
                        "dependencies": {"nuxt": "4.6.4", "vue": "3.5.13", "pinia": "4.1.0", "@pinia/nuxt": "1.0.0"},
                        "devDependencies": {"typescript": "6.0.3"},
                    }
                ),
                "nuxt.config.ts": "export default defineNuxtConfig({ runtimeConfig: { apiSecret: '', public: { siteKey: '' } } })\n",
                "app/pages/index.vue": (
                    "<script setup lang='ts'>\n"
                    "const items = [{ id: 1, label: 'A' }]\n"
                    "</script>\n"
                    "<template>\n"
                    "  <ul><li v-for='it in items' :key='it.id'>{{ it.label }}</li></ul>\n"
                    "</template>\n"
                ),
            },
        )
        assert _scan(tmp_path) == []

    def test_package_and_nuxt_config_rules(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps(
                    {
                        "dependencies": {
                            "nuxt": "3.15.0",
                            "vue": "3.4.0",
                            "vuex": "4.0.0",
                            "pinia": "3.0.0",
                            "@pinia/nuxt": "1.0.0",
                        },
                        "devDependencies": {"typescript": "7.0.0", "vue-tsc": "2.0.0"},
                    }
                ),
                "nuxt.config.ts": (
                    "export default defineNuxtConfig({\n"
                    "  runtimeConfig: {\n"
                    "    public: {\n"
                    "      apiSecret: 'oops',\n"
                    "    },\n"
                    "  },\n"
                    "  generate: { routes: ['/'] },\n"
                    "  dedupe: true,\n"
                    "})\n"
                ),
            },
        )
        rules = _rules(tmp_path)
        assert {"VUE001", "VUE002", "VUE003", "VUE004", "VUE005", "VUE111", "VUE113", "VUE120"} <= rules

        # Vulnerable Nuxt 4.x triggers VUE006
        vuln_dir = tmp_path / "nuxt4-vuln"
        write_files(vuln_dir, {"package.json": json.dumps({"dependencies": {"nuxt": "4.4.0"}})})
        assert "VUE006" in _rules(vuln_dir)

    @pytest.mark.parametrize(
        ("nuxt_ver", "expected_sev"),
        [
            ("4.5.0", "high"),
            ("4.5.1", "medium"),
            ("4.6.3", "medium"),
            ("4.6.4", None),
        ],
    )
    def test_vue006_nuxt4_version_boundaries(
        self,
        tmp_path: Path,
        nuxt_ver: str,
        expected_sev: str | None,
    ) -> None:
        proj = write_files(
            tmp_path / f"nuxt-{nuxt_ver}",
            {"package.json": json.dumps({"dependencies": {"nuxt": nuxt_ver}})},
        )
        vue006 = [f for f in _scan(proj) if f.rule == "VUE006"]
        if expected_sev is None:
            assert vue006 == []
        else:
            assert len(vue006) == 1
            assert vue006[0].severity == expected_sev

    @pytest.mark.parametrize(
        ("pinia_ver", "expect_vue005"),
        [
            ("4.0.9", True),
            ("4.1.0", False),
        ],
    )
    def test_vue005_pinia_version_boundary(
        self,
        tmp_path: Path,
        pinia_ver: str,
        expect_vue005: bool,
    ) -> None:
        proj = write_files(
            tmp_path / f"pinia-{pinia_ver}",
            {"package.json": json.dumps({"dependencies": {"pinia": pinia_ver, "@pinia/nuxt": "1.0.0"}})},
        )
        assert ("VUE005" in _rules(proj)) is expect_vue005

    def test_sfc_template_and_script_rules(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps({"dependencies": {"nuxt": "4.6.4", "vue": "3.5.13"}}),
                "composables/state.ts": "export const shared = ref(0)\n",
                "middleware/auth.ts": "export default defineNuxtRouteMiddleware(() => {\n  navigateTo('/login')\n})\n",
                "server/api/users.post.ts": "export default defineEventHandler(async (e) => await readBody(e))\n",
                "router.ts": "router.beforeEach((to, from, next) => { next() })\n",
                "pages/bad.vue": (
                    "<script setup lang='ts'>\n"
                    "const { id } = defineProps<{ id: string }>()\n"
                    "watch(id, () => {})\n"
                    "const { user } = useAuthStore()\n"
                    "const { count } = reactive({ count: 0 })\n"
                    "const { data, pending } = await useFetch('/api/x', { dedupe: false })\n"
                    "if (data.value === null) { throw createError({ statusCode: 404 }) }\n"
                    "await $fetch('/api/y')\n"
                    "const host = window.location.host\n"
                    "const secret = process.env.MY_KEY\n"
                    "setInterval(() => {}, 1000)\n"
                    "</script>\n"
                    "<template>\n"
                    "  <div v-html='raw'></div>\n"
                    "  <li v-for='item in items' v-if='item.ok'>{{ item }}</li>\n"
                    "  <span v-if='data === null'>empty</span>\n"
                    "</template>\n"
                ),
            },
        )
        rules = _rules(tmp_path)
        expected = {
            "VUE101",
            "VUE102",
            "VUE103",
            "VUE104",
            "VUE105",
            "VUE106",
            "VUE107",
            "VUE108",
            "VUE109",
            "VUE110",
            "VUE111",
            "VUE112",
            "VUE115",
            "VUE116",
            "VUE117",
            "VUE119",
            "VUE122",
        }
        assert expected <= rules


class TestCLI:
    def test_json_output_min_severity_and_exclude(self, tmp_path: Path) -> None:
        write_files(
            tmp_path,
            {
                "package.json": json.dumps({"dependencies": {"nuxt": "4.6.4", "vue": "3.5.13"}}),
                "composables/leak.ts": "export const leaked = ref(1)\n",
                "ignored/bad.vue": "<template><div v-html='x'></div></template>\n",
            },
        )

        res = run_skill_cli(
            "effective-vuejs",
            "check_vue.py",
            [str(tmp_path), "--format", "json", "--min-severity", "critical", "--exclude", "ignored"],
        )
        assert res.returncode == 1
        data = json.loads(res.stdout)
        assert data["nuxt"] is True
        assert {f["rule"] for f in data["findings"]} == {"VUE104"}

    def test_clean_exit_zero_and_error_exit_two(self, tmp_path: Path) -> None:
        res_ok = run_skill_cli("effective-vuejs", "check_vue.py", [str(tmp_path)])
        assert res_ok.returncode == 0

        res_missing = run_skill_cli("effective-vuejs", "check_vue.py", [str(tmp_path / "missing")])
        assert res_missing.returncode == 2
        assert "not a directory" in res_missing.stderr

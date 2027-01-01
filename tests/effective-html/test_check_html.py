"""Unit and CLI tests for skills/effective-html/scripts/check_html.py."""

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from _helpers import load_skill_module, run_skill_cli

mod: Any = load_skill_module("effective-html", "check_html.py")

CLEAN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Accessible Page</title>
  <script defer src="/static/app.js"></script>
</head>
<body>
  <main>
    <h1>Welcome</h1>
    <h2>Section</h2>
    <img src="/hero.jpg" alt="Hero image" width="800" height="400">
    <form action="/login" method="post">
      <label for="pw">Password</label>
      <input id="pw" type="password" autocomplete="current-password">
      <button type="submit">Sign in</button>
    </form>
  </main>
</body>
</html>
"""


def _check_html(tmp_path: Path, html: str, ignore: set[str] | None = None) -> list[Any]:
    p = tmp_path / "page.html"
    p.write_text(html, encoding="utf-8")
    return mod.check_file(p, ignore or set())


def _rule_ids(tmp_path: Path, html: str, ignore: set[str] | None = None) -> set[str]:
    return {f.rule for f in _check_html(tmp_path, html, ignore)}


class TestHelpers:
    def test_is_templated_and_is_cross_origin(self) -> None:
        assert mod.is_templated("{{ user_id }}") is True
        assert mod.is_templated("{% url 'home' %}") is True
        assert mod.is_templated("plain-id") is False
        assert mod.is_templated(None) is False

        assert mod.is_cross_origin("https://cdn.example.com/lib.js") is True
        assert mod.is_cross_origin("//cdn.example.com/lib.js") is True
        assert mod.is_cross_origin("/static/app.js") is False
        assert mod.is_cross_origin("{{ asset_url }}") is False


class TestCoreRules:
    def test_clean_html_produces_no_findings(self, tmp_path: Path) -> None:
        assert _check_html(tmp_path, CLEAN_HTML) == []

    def test_document_rules_doc001_through_doc009(self, tmp_path: Path) -> None:
        html = """<!DOCTYPE html>
<html>
<head>
  <title></title>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, user-scalable=no">
</head>
<body>
  <main><h1>Title</h1><h3>Skipped</h3><center id="dup">Old</center></main>
  <main><p id="dup">Second main</p></main>
</body>
</html>
"""
        rules = _rule_ids(tmp_path, html)
        assert {"DOC001", "DOC002", "DOC004", "DOC005", "DOC006", "DOC007", "DOC008", "DOC009"} <= rules

        no_viewport = (
            "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>T</title></head><body></body></html>"
        )
        assert "DOC003" in _rule_ids(tmp_path, no_viewport)

    def test_accessibility_rules_a11y001_through_a11y009(self, tmp_path: Path) -> None:
        html = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>A11y</title></head>
<body>
  <img src="/a.png" width="10" height="10">
  <div onclick="run()">Click</div>
  <button tabindex="2" aria-hidden="true"></button>
  <dialog tabindex="0">Hi</dialog>
  <input type="text" name="email">
  <iframe src="/embed"></iframe>
  <a onclick="go()">Fake link</a>
</body>
</html>
"""
        rules = _rule_ids(tmp_path, html)
        expected = {"A11Y001", "A11Y002", "A11Y003", "A11Y004", "A11Y005", "A11Y006", "A11Y007", "A11Y008", "A11Y009"}
        assert expected <= rules

    def test_security_rules_and_csp_hash_allowance(self, tmp_path: Path) -> None:
        inline_body = "console.log('ok');"
        digest = base64.b64encode(hashlib.sha256(inline_body.encode("utf-8")).digest()).decode()
        allowed_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width">
  <meta http-equiv="Content-Security-Policy" content="script-src 'sha256-{digest}'">
  <title>CSP</title>
</head>
<body><script>{inline_body}</script></body>
</html>
"""
        assert "SEC003" not in _rule_ids(tmp_path, allowed_html)

        bad_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width">
  <meta http-equiv="Content-Security-Policy" content="frame-ancestors 'none'; script-src 'unsafe-inline' 'unsafe-eval'">
  <title>Sec</title>
  <script defer src="https://cdn.example.com/a.js"></script>
  <script defer src="https://cdn.example.com/b.js" integrity="sha384-abc"></script>
</head>
<body>
  <a href="javascript:alert(1)" onclick="x()">Bad</a>
  <iframe title="ext" src="https://evil.example.com/frame"></iframe>
  <iframe title="bad-sb" srcdoc="<p>hi</p>" sandbox="allow-scripts allow-same-origin"></iframe>
  <form action="http://insecure.example.com/submit"><button type="submit">Send</button></form>
  <script>el.innerHTML = userInput;</script>
</body>
</html>
"""
        rules = _rule_ids(tmp_path, bad_html)
        expected = {
            "SEC001",
            "SEC002",
            "SEC003",
            "SEC004",
            "SEC005",
            "SEC006",
            "SEC007",
            "SEC008",
            "SEC009",
            "SEC010",
            "SEC011",
        }
        assert expected <= rules

    def test_performance_and_form_rules(self, tmp_path: Path) -> None:
        html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width">
  <title>Perf</title>
  <script src="/sync.js"></script>
</head>
<body onunload="bye()">
  <img class="hero" src="/h.jpg" alt="Hero" loading="lazy" fetchpriority="high">
  <img src="/a.jpg" alt="A" width="10" height="10" fetchpriority="high" srcset="/a.jpg 400w">
  <img src="/b.jpg" alt="B" width="10" height="10" fetchpriority="high">
  <form>
    <label for="p1">P1</label><input id="p1" type="password">
    <label for="p2">P2</label><input id="p2" type="password" autocomplete="off">
    <button>Submit</button>
  </form>
</body>
</html>
"""
        rules = _rule_ids(tmp_path, html)
        assert {
            "PERF001",
            "PERF002",
            "PERF003",
            "PERF004",
            "PERF005",
            "PERF006",
            "FORM001",
            "FORM002",
            "FORM003",
        } <= rules


class TestCLI:
    def test_list_rules_and_clean_exit(self, tmp_path: Path) -> None:
        res_rules = run_skill_cli("effective-html", "check_html.py", ["--list-rules"])
        assert res_rules.returncode == 0
        assert "DOC001" in res_rules.stdout
        assert "FORM003" in res_rules.stdout

        clean = tmp_path / "clean.html"
        clean.write_text(CLEAN_HTML, encoding="utf-8")
        res_clean = run_skill_cli("effective-html", "check_html.py", [str(clean)])
        assert res_clean.returncode == 0
        assert "0 finding(s)" in res_clean.stdout

    def test_json_output_and_ignore_option(self, tmp_path: Path) -> None:
        page = tmp_path / "bad.html"
        page.write_text("<html><head><title>T</title></head><body></body></html>", encoding="utf-8")

        res = run_skill_cli("effective-html", "check_html.py", ["--format", "json", str(page)])
        assert res.returncode == 1
        items = json.loads(res.stdout)
        rules = {item["rule"] for item in items}
        assert {"DOC001", "DOC002", "DOC003"} <= rules

        res_ign = run_skill_cli(
            "effective-html",
            "check_html.py",
            ["--ignore", "DOC001,DOC002,DOC003", str(page)],
        )
        assert res_ign.returncode == 0

    def test_error_exit_codes(self, tmp_path: Path) -> None:
        assert run_skill_cli("effective-html", "check_html.py", []).returncode == 2
        assert run_skill_cli("effective-html", "check_html.py", [str(tmp_path / "missing.html")]).returncode == 2
        page = tmp_path / "ok.html"
        page.write_text(CLEAN_HTML, encoding="utf-8")
        res_unk = run_skill_cli("effective-html", "check_html.py", ["--ignore", "NOPE999", str(page)])
        assert res_unk.returncode == 2
        assert "unknown rule ID" in res_unk.stderr

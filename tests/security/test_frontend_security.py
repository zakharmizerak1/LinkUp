"""Frontend security regressions (XSS sinks, CSP compatibility, token storage, safe module delivery).

Static checks run on the shipped files in app/static. Behavioural JS tests live in tests/frontend/*.test.mjs
(Node's built-in runner, no dependencies) and are executed here when `node` is available.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "app" / "static"
ROOT = STATIC.parents[1]
JS_FILES = sorted(p for p in STATIC.rglob("*.js") if p.is_file())
HTML_FILES = sorted(STATIC.glob("*.html"))


def _code_without_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))


def test_frontend_sources_exist():
    assert (STATIC / "app.js").exists() and len(JS_FILES) >= 20


@pytest.mark.parametrize("path", JS_FILES, ids=lambda p: str(p.relative_to(STATIC)))
def test_no_dangerous_dom_sinks(path):
    code = _code_without_comments(path.read_text(encoding="utf-8"))
    forbidden = {
        "innerHTML": r"\.innerHTML\s*[+]?=",
        "outerHTML": r"\.outerHTML\s*=",
        "insertAdjacentHTML": r"insertAdjacentHTML\s*\(",
        "document.write": r"document\.write(ln)?\s*\(",
        "eval": r"(?<![\w.])eval\s*\(",
        "new Function": r"new\s+Function\s*\(",
        "string timer": r"set(Timeout|Interval)\s*\(\s*['\"`]",
        "javascript: URL": r"['\"`]javascript:",
    }
    hits = {name: pattern for name, pattern in forbidden.items() if re.search(pattern, code)}
    assert not hits, f"{path.name}: {sorted(hits)}"


@pytest.mark.parametrize("path", JS_FILES, ids=lambda p: str(p.relative_to(STATIC)))
def test_token_never_written_to_local_storage(path):
    code = _code_without_comments(path.read_text(encoding="utf-8"))
    assert not re.search(r"localStorage\.setItem\(\s*TOKEN_KEY|localStorage\.setItem\(\s*['\"]linkup_token", code)


@pytest.mark.parametrize("path", HTML_FILES, ids=lambda p: p.name)
def test_html_is_compatible_with_strict_csp(path):
    html = path.read_text(encoding="utf-8")
    inline_scripts = list(re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>", html))
    assert not inline_scripts, "inline <script> is blocked by CSP script-src 'self'"
    assert not re.search(r"\son[a-z]+\s*=", html), "inline event handler attributes are not allowed"
    assert 'style="' not in html, "inline styles block removing style-src 'unsafe-inline'"
    for src in re.findall(r"<(?:script|link)[^>]+(?:src|href)=\"([^\"]+)\"", html):
        assert src.startswith("/static/"), f"external or non-static resource: {src}"


def test_js_does_not_set_inline_style_attributes():
    for path in JS_FILES:
        code = _code_without_comments(path.read_text(encoding="utf-8"))
        assert not re.search(r"setAttribute\(\s*['\"]style['\"]|\.style\.cssText\s*=", code), path.name


def test_static_assets_served_with_safe_types(client):
    module = client.get("/static/app.js")
    assert module.status_code == 200
    assert "javascript" in module.headers["content-type"], "ES modules need a JavaScript MIME type"
    assert module.headers["x-content-type-options"] == "nosniff"
    for path in ["/static/js/core/dom.js", "/static/css/tokens.css", "/static/icons.svg", "/static/favicon.svg",
                 "/static/fonts/onest-cyrillic-wght-normal.woff2", "/static/img/photos/view-1280.webp", "/static/design-system.html"]:
        assert client.get(path).status_code == 200, path


def test_index_keeps_csp_and_loads_only_local_modules(client):
    response = client.get("/")
    csp = response.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "unsafe-eval" not in csp
    assert '<script type="module" src="/static/app.js"></script>' in response.text
    assert "cdn" not in response.text.lower()


def test_third_party_assets_ship_with_licenses():
    assert "SIL Open Font License" in (STATIC / "fonts" / "OFL-Onest.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License" in (STATIC / "fonts" / "OFL-Literata.txt").read_text(encoding="utf-8")
    assert "ISC License" in (STATIC / "LICENSE-lucide.txt").read_text(encoding="utf-8")
    credits = (STATIC / "img" / "photos" / "CREDITS.txt").read_text(encoding="utf-8")
    for name in ["cafe", "park", "square", "view"]:
        assert name in credits
    assert credits.count("CC BY-SA") == 4


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_frontend_node_suite_passes():
    result = subprocess.run(["node", "--test", "tests/frontend/"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    assert re.search(r"ℹ fail 0|# fail 0", result.stdout)

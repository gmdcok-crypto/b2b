from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_netlify_shell_uses_relative_assets() -> None:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'href="css/app.css"' in html
    assert 'src="config.js"' in html
    assert 'src="js/app.js"' in html
    assert 'rel="manifest"' in html
    assert (ROOT / "web" / "sw.js").is_file()
    assert (ROOT / "web" / "manifest.webmanifest").is_file()
    assert (ROOT / "web" / "manifest-supplier.webmanifest").is_file()
    assert "b2bpart.netlify.app" in (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    assert "url_for" not in html
    js = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    assert "po-sheet-202610.json" not in js
    assert "/po-sheet" in js
    assert 'data-orders-view="poitems"' in html
    assert "발주품목" in html
    assert "isPoItemsView" in js
    assert 'hide($("nav-smd"), reqOnly || salesOnly);' in js
    assert 'hide($("nav-smd"), limited);' not in js
    assert 'hide($("nav-sales"), smdOnly || reqOnly);' in js
    assert "isSalesGroupOnly" in js
    assert not (ROOT / "web" / "data" / "po-sheet-202610.json").exists()
    assert (ROOT / "web" / "css" / "app.css").is_file()
    assert (ROOT / "web" / "js" / "app.js").is_file()
    assert (ROOT / "netlify.toml").is_file()

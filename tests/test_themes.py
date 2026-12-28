import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("validate_themes", Path(__file__).parents[1] / "tools" / "validate_themes.py")
vt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vt)


def test_every_theme_is_valid():
    themes = vt.load_all()
    assert "pixel-portal" in themes
    for tid in themes:
        errors, _ = vt.check(tid, themes)
        assert not errors, f"{tid}: {errors}"


def test_every_console_has_every_casing():
    import json
    root = Path(__file__).parents[1] / "consoles"
    ids = [c["id"] for c in json.loads((root / "consoles.json").read_text(encoding="utf-8"))["consoles"]]
    for k in json.loads((root / "casings.json").read_text(encoding="utf-8"))["casings"]:
        for c in ids:
            assert (root / "badges" / "smooth" / "casings" / k["id"] / f"{c}.svg").exists(), (k["id"], c)
            assert c == "other" or (root / "badges" / "photo" / "casings" / k["id"] / f"{c}.webp").exists(), (k["id"], c)


def test_every_console_has_a_badge():
    import json
    root = Path(__file__).parents[1]
    consoles = json.loads((root / "consoles" / "consoles.json").read_text())["consoles"]
    for c in consoles:
        assert (root / "consoles" / "badges" / f"{c['id']}.svg").exists(), c["id"]
        for style in (root / "consoles" / "badges").iterdir():
            if style.name == "photo":       # "other" has no photo: the app shows its smooth drawing
                assert c["id"] == "other" or (style / f"{c['id']}.webp").exists(), f"photo/{c['id']}"
                assert c["id"] == "other" or f"| {c['id']} |" in (style / "CREDITS.md").read_text(encoding="utf-8")
            elif style.is_dir():
                assert (style / f"{c['id']}.svg").exists(), f"{style.name}/{c['id']}"

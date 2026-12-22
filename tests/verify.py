# /// script
# dependencies = ["nbformat"]
# ///
"""Lightweight repository integrity check for AniLab / VibeImage.

Run from the project root:
    uv run tests/verify.py
"""

from __future__ import annotations

import json
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NB_DIR = ROOT / "notebooks"
WEB_DIR = ROOT / "web"
DATA_DIR = ROOT / "data"
SRC_DIR = ROOT / "src"
SCRIPTS_DIR = ROOT / "scripts"


def main() -> None:
    # 1. Compile all Python source, script, and test files
    py_files = sorted(
        list(SRC_DIR.glob("*.py"))
        + list(SCRIPTS_DIR.glob("*.py"))
        + [Path(__file__).resolve()]
    )
    for pf in py_files:
        py_compile.compile(str(pf), doraise=True)
    print(f"PASS py_compile: {len(py_files)} Python files")

    # 2. Validate all notebooks as nbformat v4
    nbs = sorted(NB_DIR.glob("*.ipynb"))
    assert nbs, "No notebooks found under notebooks/"
    try:
        import nbformat

        for nb_path in nbs:
            nb = nbformat.read(nb_path, as_version=4)
            nbformat.validate(nb)
    except ImportError:
        for nb_path in nbs:
            nb = json.loads(nb_path.read_text(encoding="utf-8"))
            assert nb.get("nbformat") == 4, f"Unexpected nbformat in {nb_path.name}"
            assert isinstance(nb.get("cells"), list) and nb["cells"]
    print(f"PASS notebooks: {len(nbs)} notebooks valid (v4)")

    # 3. Validate JSON manifests
    json_files = sorted(DATA_DIR.rglob("*.json"))
    assert json_files, "No JSON manifests found under data/"
    for jf in json_files:
        json.loads(jf.read_text(encoding="utf-8"))
    print(f"PASS data manifests: {len(json_files)} JSON files valid")

    # 4. Verify src/anima_core.py loads artists catalog
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))
    import anima_core

    artists = anima_core.load_artists()
    assert len(artists) > 0, "Expected non-empty artist preset catalog"
    print(f"PASS anima_core: loaded {len(artists)} artist presets")

    # 5. Verify comparison gallery entry point
    gallery = WEB_DIR / "index.html"
    assert gallery.exists(), "Missing web/index.html comparison gallery"
    html = gallery.read_text(encoding="utf-8")
    for marker in ("AniLab Compare", "dirInput", "compareModal", "abModeBtn"):
        assert marker in html, f"Missing expected marker in web/index.html: {marker}"
    print("PASS web: AniLab Compare gallery present and intact")


if __name__ == "__main__":
    main()

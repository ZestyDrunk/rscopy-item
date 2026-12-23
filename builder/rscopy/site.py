# -*- coding: utf-8 -*-
"""Static site writer (GitHub Pages friendly, also works from file://)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Callable, Dict, Optional

from . import smi as smi_mod
from .extract import ExtractResult, default_paths

TOOL_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = TOOL_DIR / "web"
ASSETS_DIR = TOOL_DIR / "assets"

ICON_COLS = 80


def _dumps(obj) -> str:
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    # make the payload safe to embed in a JS file
    return s.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def write_site(
    result: ExtractResult,
    out_dir: str,
    icon_smi_path: Optional[str] = None,
    progress: Optional[Callable[[str, float], None]] = None,
) -> Dict[str, str]:
    def step(msg: str, frac: float) -> None:
        if progress:
            progress(msg, frac)

    out = Path(out_dir)
    (out / "assets").mkdir(parents=True, exist_ok=True)
    (out / "data").mkdir(parents=True, exist_ok=True)

    step("テンプレートをコピー中...", 0.05)
    shutil.copyfile(WEB_DIR / "index.html", out / "index.html")
    shutil.copyfile(WEB_DIR / "assets" / "style.css", out / "assets" / "style.css")
    shutil.copyfile(WEB_DIR / "assets" / "app.js", out / "assets" / "app.js")
    for name in ("chest.svg", "icon.svg", "icon-256.png", "icon-64.png", "icon-32.png", "chest-256.png", "item-badges.png"):
        src = ASSETS_DIR / name
        if src.exists():
            shutil.copyfile(src, out / "assets" / name)

    # ---- item icon tiles (iconItem.smi -> assets/item-icons/tile-X-Y.png) ----
    # Small tile PNGs are decoded on demand for visible icons only; the old
    # single 9.5MB sheet took ~135ms to decode even for a few icons.
    icons = None
    icons_dir = out / "assets" / "item-icons"
    if icons_dir.exists():
        shutil.rmtree(icons_dir)
    old_sheet = out / "assets" / "item-icons.png"
    if old_sheet.exists():
        old_sheet.unlink()
    if icon_smi_path and os.path.exists(icon_smi_path):
        step("アイテムアイコンを変換中...", 0.15)
        try:
            smi = smi_mod.load(icon_smi_path)
            info = smi_mod.build_tiles(smi, str(icons_dir), cols=ICON_COLS)
            icons = info
        except Exception as ex:  # icons are optional; keep building without them
            result.warnings.append("アイテムアイコンを作成できませんでした: %s" % ex)
    else:
        result.warnings.append("iconItem.smi が見つかりません: %s" % (icon_smi_path or "(未指定)"))
    result.meta["icons"] = icons

    step("データ (meta / items / prefixes) を書き出し中...", 0.6)
    (out / "data" / "meta.js").write_text("window.RS_META = " + _dumps(result.meta) + ";\n", encoding="utf-8")
    (out / "data" / "items.js").write_text("window.RS_ITEMS = " + _dumps(result.items) + ";\n", encoding="utf-8")
    (out / "data" / "prefixes.js").write_text("window.RS_PREFIXES = " + _dumps(result.prefixes) + ";\n", encoding="utf-8")

    step("完了", 1.0)
    return {
        "index": str(out / "index.html"),
        "items_js": str(out / "data" / "items.js"),
        "prefixes_js": str(out / "data" / "prefixes.js"),
        "meta_js": str(out / "data" / "meta.js"),
        "icons_dir": str(icons_dir) if icons else "",
    }


def build_site(
    item_path: str,
    llt_path: Optional[str],
    catalog_path: str,
    game_dir: str,
    out_dir: str,
    icon_smi_path: Optional[str] = None,
    progress: Optional[Callable[[str, float], None]] = None,
) -> Dict[str, object]:
    from .extract import extract

    if not icon_smi_path:
        icon_smi_path = default_paths(game_dir).get("icon_smi")

    def ex_progress(msg: str, frac: float) -> None:
        if progress:
            progress(msg, 0.0 + frac * 0.7)

    result = extract(item_path, llt_path, catalog_path, game_dir, progress=ex_progress)

    def site_progress(msg: str, frac: float) -> None:
        if progress:
            progress(msg, 0.7 + frac * 0.3)

    files = write_site(result, out_dir, icon_smi_path=icon_smi_path, progress=site_progress)
    return {"result": result, "files": files}

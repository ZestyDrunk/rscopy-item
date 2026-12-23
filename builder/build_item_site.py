# -*- coding: utf-8 -*-
"""RSCopy item data site builder.

Usage:
    python builder/build_item_site.py                 # launch the simple GUI
    python builder/build_item_site.py --cli --game-dir C:\\RSCopy
    python builder/build_item_site.py --cli --item ... --llt ... --catalog ... --game-dir ... --out ...
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))


def run_cli(argv) -> int:
    from rscopy import extract as extract_mod
    from rscopy import site as site_mod

    ap = argparse.ArgumentParser(description="RSCopy item data site builder (CLI)")
    ap.add_argument("--game-dir", default=r"C:\RSCopy", help="RSCopy game folder (default: C:\\RSCopy)")
    ap.add_argument("--item", default="", help="item_utf8.dat (default: <game-dir>/data/Scenario/Red Stone/item_utf8.dat)")
    ap.add_argument("--llt", default="", help="japanese.llt (default: <game-dir>/data/language/japanese.llt)")
    ap.add_argument("--catalog", default="", help="catalog.json (default: <game-dir>/data/Localization/catalog.json)")
    ap.add_argument("--icon-smi", default="", help="iconItem.smi (default: <game-dir>/data/Misc/iconItem.smi)")
    ap.add_argument("--out", default=str(TOOL_DIR.parent),
                    help="output folder (default: repository root = parent of builder/, ready for GitHub Pages)")
    args = ap.parse_args(argv)

    p = extract_mod.default_paths(args.game_dir)
    item = args.item or p["item"]
    llt = args.llt or p["llt"]
    cat = args.catalog or p["catalog"]
    icon = args.icon_smi or p["icon_smi"]
    out = args.out

    last = [""]

    def progress(msg: str, frac: float) -> None:
        line = "[%3d%%] %s" % (int(frac * 100), msg)
        if line != last[0]:
            print(line)
            last[0] = line

    res = site_mod.build_site(item, llt, cat, args.game_dir, out, icon_smi_path=icon, progress=progress)
    r = res["result"]
    print("version :", r.meta.get("display_version"))
    print("items   :", len(r.items))
    print("prefixes:", len(r.prefixes))
    ic = r.meta.get("icons")
    print("icons   :", ("%s icons (%sx%s grid, %sx%s tiles)" % (ic.get("count"), ic.get("cols"), ic.get("rows"), ic.get("tileCols"), ic.get("tileRows"))) if ic else "none")
    for w in r.warnings:
        print("warning :", w)
    print("index   :", res["files"]["index"])
    return 0


def main() -> int:
    if "--cli" in sys.argv[1:]:
        argv = [a for a in sys.argv[1:] if a != "--cli"]
        return run_cli(argv)
    from gui import main as gui_main
    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())

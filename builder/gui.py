# -*- coding: utf-8 -*-
"""Simple tkinter GUI for the RSCopy item data site builder."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

TOOL_DIR = Path(__file__).resolve().parent
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

from rscopy import extract as extract_mod  # noqa: E402
from rscopy import site as site_mod  # noqa: E402


def guess_game_dir() -> str:
    # builder/ は <game>/tools/item_data_site/builder などに置かれ得る。
    # 祖先フォルダを最大 5 階層たどって item_utf8.dat があるフォルダを探す。
    cur = TOOL_DIR
    for _ in range(5):
        cur = cur.parent
        p = extract_mod.default_paths(str(cur))
        if os.path.exists(p["item"]):
            return str(cur)
    for g in (r"C:\RSCopy",):
        pp = extract_mod.default_paths(g)
        if os.path.exists(pp["item"]):
            return g
    return ""


class BuilderGui:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("RSCopy アイテムデータ ビルダー")
        self.root.geometry("860x640")
        self.root.minsize(760, 560)
        self.q: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self.photo = None
        self._build_style()
        self._build_ui()
        self._set_defaults()
        self.root.after(100, self._poll_queue)

    # ------------------------------------------------------------------ UI
    def _build_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Yu Gothic UI", 16, "bold"))
        style.configure("Sub.TLabel", font=("Yu Gothic UI", 9), foreground="#555555")
        style.configure("TLabelframe.Label", font=("Yu Gothic UI", 10, "bold"))
        style.configure("Run.TButton", font=("Yu Gothic UI", 11, "bold"), padding=(18, 8))

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 4}

        head = ttk.Frame(self.root, padding=(14, 12, 14, 4))
        head.pack(fill="x")
        icon_path = TOOL_DIR / "assets" / "icon-64.png"
        try:
            self.photo = tk.PhotoImage(file=str(icon_path))
            ttk.Label(head, image=self.photo).pack(side="left", padx=(0, 12))
        except Exception:
            pass
        tbox = ttk.Frame(head)
        tbox.pack(side="left", fill="x", expand=True)
        ttk.Label(tbox, text="RSCopy アイテムデータ ビルダー", style="Title.TLabel").pack(anchor="w")
        self.lbl_version = ttk.Label(tbox, text="ゲームフォルダを選択すると、必要なファイルを自動で探します。", style="Sub.TLabel")
        self.lbl_version.pack(anchor="w")

        # --- input frame ---
        frm = ttk.LabelFrame(self.root, text="入力ファイル", padding=8)
        frm.pack(fill="x", padx=14, pady=6)
        frm.columnconfigure(1, weight=1)

        self.var_game = tk.StringVar()
        self.var_item = tk.StringVar()
        self.var_llt = tk.StringVar()
        self.var_cat = tk.StringVar()
        self.var_icon = tk.StringVar()
        self.var_out = tk.StringVar()

        self._row(frm, 0, "ゲームフォルダ", self.var_game, self._browse_game, "フォルダを選択（例: C:\\RSCopy）")
        self._row(frm, 1, "item_utf8.dat", self.var_item, lambda: self._browse_file(self.var_item, "item_utf8.dat を選択", [("DAT", "*.dat"), ("すべて", "*.*")], "Scenario"))
        self._row(frm, 2, "japanese.llt", self.var_llt, lambda: self._browse_file(self.var_llt, "japanese.llt を選択", [("LLT", "*.llt"), ("すべて", "*.*")], "language"))
        self._row(frm, 3, "catalog.json", self.var_cat, lambda: self._browse_file(self.var_cat, "catalog.json を選択", [("JSON", "*.json"), ("すべて", "*.*")], "Localization"))
        self._row(frm, 4, "iconItem.smi", self.var_icon, lambda: self._browse_file(self.var_icon, "iconItem.smi を選択", [("SMI", "*.smi"), ("すべて", "*.*")], "Misc"))
        self._row(frm, 5, "出力フォルダ", self.var_out, self._browse_out, "index.html などを出力するフォルダ")

        # --- options ---
        opt = ttk.Frame(self.root, padding=(14, 2))
        opt.pack(fill="x")
        self.var_open = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="変換後にブラウザでサイトを開く", variable=self.var_open).pack(side="left")

        # --- run buttons ---
        btns = ttk.Frame(self.root, padding=(14, 8))
        btns.pack(fill="x")
        self.btn_run = ttk.Button(btns, text="変換を実行", style="Run.TButton", command=self._run)
        self.btn_run.pack(side="left")
        self.btn_open_site = ttk.Button(btns, text="サイトを開く", command=self._open_site, state="disabled")
        self.btn_open_site.pack(side="left", padx=(8, 0))
        self.btn_open_dir = ttk.Button(btns, text="出力フォルダを開く", command=self._open_out_dir)
        self.btn_open_dir.pack(side="left", padx=(8, 0))

        # --- progress ---
        prog = ttk.Frame(self.root, padding=(14, 2))
        prog.pack(fill="x")
        self.var_status = tk.StringVar(value="待機中")
        ttk.Label(prog, textvariable=self.var_status).pack(anchor="w")
        self.pbar = ttk.Progressbar(prog, mode="determinate", maximum=1000)
        self.pbar.pack(fill="x", pady=(3, 4))

        # --- log ---
        logfrm = ttk.LabelFrame(self.root, text="ログ", padding=6)
        logfrm.pack(fill="both", expand=True, padx=14, pady=(4, 12))
        self.txt_log = tk.Text(logfrm, height=10, wrap="word", font=("Yu Gothic UI", 9), state="disabled", background="#fbfcfe")
        sb = ttk.Scrollbar(logfrm, orient="vertical", command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=sb.set)
        self.txt_log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _row(self, parent, row: int, label: str, var: tk.StringVar, cmd, hint: str = "") -> None:
        ttk.Label(parent, text=label, width=14).grid(row=row, column=0, sticky="w", padx=(0, 6), pady=3)
        ent = ttk.Entry(parent, textvariable=var)
        ent.grid(row=row, column=1, sticky="ew", pady=3)
        ttk.Button(parent, text="参照...", width=8, command=cmd).grid(row=row, column=2, sticky="e", padx=(6, 0), pady=3)

    # ------------------------------------------------------------ defaults
    def _set_defaults(self) -> None:
        g = guess_game_dir()
        # 既定の出力先はリポジトリ直下（GitHub Pages 公開フォルダ）
        out_default = TOOL_DIR.parent
        self.var_out.set(str(out_default))
        if g:
            self.var_game.set(g)
            self._apply_game_dir(g)

    def _apply_game_dir(self, g: str) -> None:
        p = extract_mod.default_paths(g)
        self.var_item.set(p["item"] if os.path.exists(p["item"]) else "")
        self.var_llt.set(p["llt"] if os.path.exists(p["llt"]) else "")
        self.var_cat.set(p["catalog"] if os.path.exists(p["catalog"]) else "")
        self.var_icon.set(p["icon_smi"] if os.path.exists(p["icon_smi"]) else "")
        ver = extract_mod.detect_version(p)
        parts = []
        if ver.get("client_version"):
            parts.append("version %s" % ver["client_version"])
        if ver.get("client_rev"):
            parts.append("rev %s" % ver["client_rev"])
        if ver.get("patch"):
            parts.append("Patch %s (%s)" % (ver["patch"], ver.get("patch_date", "")))
        self.lbl_version.configure(text=("検出: " + " / ".join(parts)) if parts else "ゲームフォルダを選択すると、必要なファイルを自動で探します。")

    # -------------------------------------------------------------- browse
    def _browse_game(self) -> None:
        init = self.var_game.get() or "C:\\"
        d = filedialog.askdirectory(title="RSCopy のゲームフォルダを選択", initialdir=init)
        if not d:
            return
        self.var_game.set(d)
        self._apply_game_dir(d)
        self._log("ゲームフォルダ: " + d)

    def _browse_file(self, var: tk.StringVar, title: str, types, subdir: str) -> None:
        cur = var.get()
        init = os.path.dirname(cur) if cur else self.var_game.get()
        if init and not os.path.isdir(init):
            init = ""
        path = filedialog.askopenfilename(title=title, initialdir=init or None, filetypes=types)
        if path:
            var.set(path)

    def _browse_out(self) -> None:
        d = filedialog.askdirectory(title="出力フォルダを選択", initialdir=self.var_out.get() or str(TOOL_DIR))
        if d:
            self.var_out.set(d)

    # ---------------------------------------------------------------- log
    def _log(self, msg: str) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _set_progress(self, msg: str, frac: float) -> None:
        self.var_status.set(msg)
        self.pbar["value"] = max(0, min(1000, int(frac * 1000)))

    # ----------------------------------------------------------------- run
    def _run(self) -> None:
        if self.busy:
            return
        item = self.var_item.get().strip()
        llt = self.var_llt.get().strip()
        cat = self.var_cat.get().strip()
        game = self.var_game.get().strip()
        out = self.var_out.get().strip()
        if not item or not os.path.exists(item):
            messagebox.showwarning("確認", "item_utf8.dat が見つかりません。パスを確認してください。")
            return
        if not cat or not os.path.exists(cat):
            messagebox.showwarning("確認", "catalog.json が見つかりません。パスを確認してください。")
            return
        if not out:
            messagebox.showwarning("確認", "出力フォルダを指定してください。")
            return
        if not llt or not os.path.exists(llt):
            if not messagebox.askyesno("確認", "japanese.llt が見つかりません。\n日本語なし（韓国語フォールバック）で続行しますか？"):
                return
            llt = ""
        icon = self.var_icon.get().strip()
        if not icon or not os.path.exists(icon):
            icon = ""
            self._log("[情報] iconItem.smi が見つかりません。アイコンなしで出力します。")
        self.busy = True
        self.btn_run.configure(state="disabled")
        self.btn_open_site.configure(state="disabled")
        self._log("----- 変換開始 -----")
        self._set_progress("開始...", 0.0)
        t = threading.Thread(target=self._worker, args=(item, llt, cat, game or str(TOOL_DIR), out, icon), daemon=True)
        t.start()

    def _worker(self, item: str, llt: str, cat: str, game: str, out: str, icon: str) -> None:
        try:
            def progress(msg: str, frac: float) -> None:
                self.q.put(("progress", msg, frac))

            res = site_mod.build_site(item, llt, cat, game, out, icon_smi_path=(icon or None), progress=progress)
            self.q.put(("done", res, out))
        except Exception as ex:  # noqa: BLE001
            self.q.put(("error", str(ex), traceback.format_exc()))

    def _poll_queue(self) -> None:
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    self._set_progress(msg[1], msg[2])
                elif kind == "done":
                    self._on_done(msg[1], msg[2])
                elif kind == "error":
                    self._on_error(msg[1], msg[2])
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _on_done(self, res: dict, out: str) -> None:
        self.busy = False
        self.btn_run.configure(state="normal")
        self.btn_open_site.configure(state="normal")
        result = res["result"]
        meta = result.meta
        self._set_progress("完了", 1.0)
        self._log("完了: %s" % meta.get("display_version", ""))
        c = meta.get("counts", {})
        self._log("  アイテム: %s 件 / オプション: %s 件" % (c.get("items"), c.get("prefixes")))
        ic = (meta.get("icons") or {})
        if ic:
            self._log("  アイコン: %s 枚（スプライトシート %s×%s）" % (ic.get("count"), ic.get("cols"), ic.get("rows")))
        self._log("  出力: %s" % res["files"]["index"])
        for w in result.warnings:
            self._log("  [警告] " + w)
        if self.var_open.get():
            self._open_site()
        messagebox.showinfo("完了", "変換が完了しました。\n\nアイテム: %s 件\nオプション: %s 件\n\n%s" % (
            c.get("items"), c.get("prefixes"), res["files"]["index"]))

    def _on_error(self, msg: str, tb: str) -> None:
        self.busy = False
        self.btn_run.configure(state="normal")
        self._set_progress("エラー", 0.0)
        self._log("[エラー] " + msg)
        self._log(tb)
        messagebox.showerror("エラー", "変換に失敗しました:\n\n" + msg)

    # -------------------------------------------------------------- actions
    def _open_site(self) -> None:
        idx = Path(self.var_out.get().strip()) / "index.html"
        if idx.exists():
            webbrowser.open(idx.resolve().as_uri())
        else:
            messagebox.showinfo("確認", "index.html がまだありません。先に変換を実行してください。")

    def _open_out_dir(self) -> None:
        out = self.var_out.get().strip()
        if out and os.path.isdir(out):
            try:
                os.startfile(out)  # type: ignore[attr-defined]
            except Exception:
                subprocess.Popen(["explorer", out])
        else:
            messagebox.showinfo("確認", "出力フォルダが存在しません。")


def main() -> int:
    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.25)
    except tk.TclError:
        pass
    BuilderGui(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

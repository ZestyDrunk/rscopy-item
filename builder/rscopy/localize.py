# -*- coding: utf-8 -*-
"""Localisation resolution (Japanese first, Korean fallback).

RSCopy keeps the original Korean strings in the data files and replaces them
at load time with the texts from ``.llt`` packs (item names = pack 67,
descriptions = 68, effect lines = 22, prefix effect lines = 23 ...).
``catalog.json`` is a newer trilingual dump of those packs and is preferred
when available (it also covers the newest items that the installed
``japanese.llt`` does not have yet).
"""
from __future__ import annotations

from typing import Dict, List, Optional

from . import llt as llt_mod
from . import rsentut as rsentut_mod
from . import textfmt
from .catalog import Catalog

JOB_COUNT = 26


def _decode_rs_text(e: "rsentut_mod.TextEntry") -> str:
    """Decode an RSENTUT1 text entry (UTF-8 s1, CP949 s3 fallback)."""
    s = e.s1.decode("utf-8", errors="replace")
    if "\ufffd" in s and e.s3:
        alt = e.s3.decode("cp949", errors="replace").rstrip("\x00")
        if alt and "\ufffd" not in alt:
            return alt
        # strip leading replacement bytes when the CP949 data itself is damaged
        alt2 = e.s3.decode("cp949", errors="ignore").lstrip("\ufffd").rstrip("\x00")
        if len(alt2) > len(s):
            return alt2
    return s


class Localizer:
    def __init__(self, rs: "rsentut_mod.RsentutFile", jllt: Optional["llt_mod.LltFile"], catalog: Catalog):
        self.rs = rs
        self.llt = jllt
        self.cat = catalog
        self._rs_packs = rs.packs()
        self._rs_text_maps: Dict[int, Dict[int, "rsentut_mod.TextEntry"]] = {}
        self._rs_sub_maps: Dict[int, Dict[tuple, "rsentut_mod.TextEntry"]] = {}
        for pk, arr in self._rs_packs.items():
            self._rs_text_maps[pk] = {e.id: e for e in arr if e.sub == 0}
            self._rs_sub_maps[pk] = {(e.id, e.sub): e for e in arr}
        self._cat_cache: Dict[int, Dict[int, tuple]] = {}
        for c in catalog.categories():
            if c in (67, 68, 163, 22, 23, 30, 74, 75, 25, 9):
                self._cat_cache[c] = catalog.map_key1(c)
        self._llt_maps: Dict[int, Dict[int, str]] = {}
        if jllt is not None:
            for pk in (22, 23, 30, 67, 68, 74, 75, 69, 70, 71, 72, 73, 2, 25, 9):
                self._llt_maps[pk] = jllt.text_map(pk)
        self.stats: Dict[str, int] = {}

    # -- generic helpers -------------------------------------------------
    def _cat(self, cat: int) -> Dict[int, tuple]:
        return self._cat_cache.get(cat, {})

    def _ja_cat(self, cat: int, key: int) -> Optional[str]:
        v = self._cat(cat).get(key)
        if v and v[0]:
            return v[0]
        return None

    def _llt(self, pack: int, key: int) -> Optional[str]:
        m = self._llt_maps.get(pack)
        if m:
            v = m.get(key)
            if v:
                return v
        return None

    def _rs(self, pack: int, key: int) -> Optional[str]:
        e = self._rs_text_maps.get(pack, {}).get(key)
        if e is not None:
            return _decode_rs_text(e)
        return None

    # -- item texts ------------------------------------------------------
    def item_name_raw(self, item_id: int) -> str:
        for src, val in (("catalog", self._ja_cat(67, item_id)), ("llt", self._llt(67, item_id)), ("data", self._rs(67, item_id))):
            if val:
                return val.strip()
        return "ITEM_%d" % item_id

    def item_name(self, item_id: int) -> str:
        return textfmt.strip_color_tags(self.item_name_raw(item_id)).strip()

    def item_desc(self, item_id: int) -> str:
        for val in (self._ja_cat(68, item_id), self._llt(68, item_id), self._rs(68, item_id)):
            if val:
                s = textfmt.clean_text(val)
                if s:
                    return s
        return ""

    # -- master texts ----------------------------------------------------
    def job_name(self, idx: int) -> str:
        v = self._ja_cat(30, idx) or self._llt(30, idx)
        return textfmt.strip_color_tags(v).strip() if v else "JOB_%d" % idx

    def job_names(self) -> List[str]:
        return [self.job_name(i) for i in range(JOB_COUNT)]

    def type_name(self, type_id: int) -> str:
        v = self._ja_cat(163, type_id)
        return textfmt.strip_color_tags(v).strip() if v else "種別%d" % type_id

    def message(self, msg_id: int, default: str = "") -> str:
        """Game message text (catalog 25 / LLT pack 25), e.g. stat names."""
        v = self._ja_cat(25, msg_id) or self._llt(25, msg_id)
        return textfmt.strip_color_tags(v).strip() if v else default

    def carpet_name(self, idx: int) -> Optional[str]:
        """Magic carpet name (catalog 9 / LLT pack 9) used for GenerateData [carpet0]."""
        v = self._ja_cat(9, idx) or self._llt(9, idx)
        return textfmt.strip_color_tags(v).strip() if v else None

    def effect_template(self, code: int) -> Optional[str]:
        v = self._ja_cat(22, code) or self._llt(22, code)
        return v

    def builtin_effect_template(self, code: int) -> Optional[str]:
        """textData.dat table template (LLT pack 23) for +794 unique-option codes
        that bypass the remap table (RSCopy FUN_1402cb900 -> FUN_1402cac70 -> FUN_1403fa770)."""
        v = self._ja_cat(23, code) or self._llt(23, code)
        return v

    def effect_line(self, code: int, values: List[int]) -> str:
        tmpl = self.effect_template(code)
        if tmpl:
            s = textfmt.format_template(tmpl, values)
            s = textfmt.strip_color_tags(s).strip()
            if s:
                return s
        # no text: show code + provided values
        used = [str(v) for v in values if v not in (0, 0xFFFF)]
        suffix = (" (" + ", ".join(used) + ")") if used else ""
        return "効果コード %d%s" % (code, suffix)

    # -- prefix (option) texts ------------------------------------------
    def prefix_name(self, idx: int, fallback2: bool = False) -> str:
        if fallback2:
            for val in (self._ja_cat(75, idx), self._llt(75, idx), self._rs(75, idx)):
                if val:
                    return textfmt.strip_color_tags(val).strip()
        for val in (self._ja_cat(74, idx), self._llt(74, idx), self._rs(74, idx)):
            if val:
                return textfmt.strip_color_tags(val).strip()
        return "PREFIX_%d" % idx

    def prefix_template(self, type_id: int) -> Optional[str]:
        return self._ja_cat(23, type_id) or self._llt(23, type_id)

# -*- coding: utf-8 -*-
"""Reader for RSCopy ``data/Localization/catalog.json``.

Structure::

    {"v": 1,
     "n": [[category, key1, key2, [ja, en, ko]], ...],
     "k": [[group, idString, [ja, en, ko]], ...],
     "t": []}

The meaning of key1/key2 differs per category (measured on RSCopy 2.4 beta):

* category 67/68 (item names / descriptions): key = key1 (item serial), key2='0'
* category 22/23/30/74/75/69/... (LLT pack dump): key = key1 (pack entry id)
* category 2 (option names): key = key2, key1 = 1
* category 163 (item type names): key = key1 (0..83)
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, List, Optional, Tuple

LANG_JA, LANG_EN, LANG_KO = 0, 1, 2


class Catalog:
    def __init__(self, path: str):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.path = path
        self._rows = data.get("n", [])  # type: List[list]
        self._by_cat: Dict[int, List[list]] = {}
        for row in self._rows:
            if not row:
                continue
            self._by_cat.setdefault(row[0], []).append(row)
        self._maps: Dict[int, Dict[int, Tuple[str, str, str]]] = {}

    def categories(self) -> List[int]:
        return sorted(self._by_cat)

    def _build(self, cat: int, key_index: int) -> Dict[int, Tuple[str, str, str]]:
        cache_key = cat * 10 + key_index
        m = self._maps.get(cache_key)
        if m is None:
            m = {}
            for row in self._by_cat.get(cat, []):
                try:
                    k = int(row[key_index])
                except (TypeError, ValueError):
                    k = row[key_index]
                texts = row[3] if len(row) > 3 and isinstance(row[3], list) else []
                ja = texts[0] if len(texts) > 0 and texts[0] is not None else ""
                en = texts[1] if len(texts) > 1 and texts[1] is not None else ""
                ko = texts[2] if len(texts) > 2 and texts[2] is not None else ""
                m.setdefault(k, (ja, en, ko))
            self._maps[cache_key] = m
        return m

    def map_key1(self, cat: int) -> Dict[int, Tuple[str, str, str]]:
        """Categories where the entry id is key1 (item id / LLT id)."""
        return self._build(cat, 1)

    def map_key2(self, cat: int) -> Dict[int, Tuple[str, str, str]]:
        """Categories where the entry id is key2 (category 2)."""
        return self._build(cat, 2)

    def text(self, cat: int, key: int, lang: int = LANG_JA) -> Optional[str]:
        m = self.map_key1(cat)
        v = m.get(key)
        return v[lang] if v else None

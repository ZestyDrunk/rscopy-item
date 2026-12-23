# -*- coding: utf-8 -*-
"""Build the site data (items / prefixes / meta) from RSCopy data files."""
from __future__ import annotations

import datetime
import hashlib
import os
import re
import struct
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from . import itemdb, llt as llt_mod, rsentut as rsentut_mod, textfmt
from .catalog import Catalog
from .localize import JOB_COUNT, Localizer

REQ_LABELS = ("力", "敏捷", "健康", "知恵", "知識", "カリスマ", "幸運")
# Item kind groups for the JP 2.4 type table (0..83; cf. 2019build c_aItemEquipPlace)
WEAPON_LIKE = {18, 20, 21, 22, 23, 24, 25, 26, 28, 29, 30, 32, 33, 54, 55, 56, 57, 58, 61, 63, 68, 70, 80, 82}
ARMOR_LIKE = {0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 59}
SUPPORT_LIKE = {3, 19, 27, 31, 64, 69, 79, 81, 83}
COSTUME_KIND = 59
# Kinds that occupy an equipment slot (weapons / armor / accessories / shields / ammo)
EQUIP_KINDS = (WEAPON_LIKE | ARMOR_LIKE | SUPPORT_LIKE) - {53, 59, 79}
# Consumable/material item kinds that get a スタック不可 badge when the stack limit is 1:
# gems(34), potions(35-40), keys(41), portal stones(42), scrolls(43), food/other(44),
# boosters(45), enhancers(46), magic gems(47), enchant items(51).
CONSUMABLE_KINDS = frozenset((34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 51))
ALL_JOB_MASK = (1 << JOB_COUNT) - 1

# Mini-pet feed classification (2019build Client/Red Stone/CItem.cpp getMiniPetFeedType)
FEED_SPECIAL = {252: "精霊型", 253: "自然型", 254: "神霊型"}
FEED_SPIRIT_KINDS = WEAPON_LIKE | {27, 31, 64}   # Bio    (精霊型): weapons / arrows / bullets
FEED_NATURE_KINDS = {0, 2, 6, 7, 11, 16, 17}     # Energy (自然型): armor / helm / glove / belt / boots / cloak
# other equipment kinds (accessories, shield, ...) -> Mineral (神霊型)

GENDER_LABELS = {"shared": "共用", "male": "男性専用", "female": "女性専用", "none": "指定なし"}
GENDER_RESTRICTED = ("male", "female")   # 明示的な性別制限がある値のみ表示・絞り込み対象にする
GENDERS = [["male", "男性専用"], ["female", "女性専用"]]
DROP_COEF_OFF = 438   # CBasicItemData::m_wCorrectDropChance (2.4 tail layout)
# Quick filter presets (single-select buttons).
# Level bands are exact required levels, excluding 非規格装備 (which has its own button;
# its req 1750 tier is the only req 1750 content, so there is no separate 1750 button).
QUICK_LEVEL_BANDS = (775, 800, 900, 1000, 1100, 1250, 1500)
# Raw record +0x206 (u16): bit3 (0x0008) marks Black Fire Unique / relic items.
# Requiring reqLv == 775 keeps exactly the 17 BFU base items (relics are req 800).
BFU_FLAG_OFF = 0x206
BFU_FLAG_BIT = 0x0008
# Raw record +0x210 (u16) == 0x000B marks 非規格装備 (204 items: IDs 14200..14403,
# 68 systems x req 1250/1500/1750).  No other item has this value.
HIKIKAKU_FLAG_OFF = 0x210
HIKIKAKU_FLAG_VALUE = 0x000B
# Item-name bracket tags that are excluded from the site entirely:
# - special/event/shop versions of base equipment ([E] event, [R] req30, [G] req100,
#   [D] req300, [NC]/[PC] req50-700, [A]/[B] event badges/logins, [SV] starter items)
# - identical copies differing only by trade/upgrade flags
# Kept on purpose: [Nx], [遺物], [S], [Plus], [プラチナ], [HF] (collab), [N]/[P]/[U] etc.
EXCLUDED_ITEM_TAGS = frozenset((
    "E", "R", "G", "D", "NC", "A", "B", "PC", "SV",
    "GL", "NT", "取引不可", "強化不可", "NoBank", "Trade", "追加分",
))
_ITEM_TAG_RE = re.compile(r"\[([^\]]+)\]")
QUICK_FILTERS = [
    {"id": "lv775", "label": "775", "title": "要求Lv 775（775UMU以外も含む）",
     "hint": "775UMUのみ表示するには、このDropLv775ボタンを押してください（DXU・ドロップ無しを除外）",
     "dropLinks": [775]},
    {"id": "bfu", "label": "BFU", "title": "ブラックファイヤーユニーク＋[遺物]（ノーマル17・遺物17）※3種比較は遺物Nxも含む"},
    {"id": "lv800", "label": "800", "title": "要求Lv 800"},
    {"id": "lv900", "label": "900", "title": "要求Lv 900"},
    {"id": "lv1000", "label": "1000", "title": "要求Lv 1000"},
    {"id": "lv1100", "label": "1100", "title": "要求Lv 1100"},
    {"id": "lv1250", "label": "1250", "title": "要求Lv 1250（非規格装備を除く）"},
    {"id": "lv1500", "label": "1500", "title": "要求Lv 1500（非規格装備を除く）"},
    {"id": "hikikaku", "label": "非規格", "title": "非規格装備（要求Lv 1250/1500/1750・全204件）",
     "hint": "非規格は 1250 / 1500 / 1750 で絞り込めます（数字をクリックで要求Lv指定）",
     "reqLinks": [1250, 1500, 1750]},
    {"id": "nx", "label": "Nx", "title": "[Nx] 版アイテム"},
]

# RSCopy 2.4 unique-option effect-code -> template-id remap table
# (client FUN_140285c70, table DAT_14061b730; index = effect code 0..366).
# Values are LLT pack 22 template ids, -1 = no remap (raw/built-in template id).
UNIQUE_REMAP = (
    63, 67, 66, 64, 65, 68, 69, -1, -1, -1, -1, -1, -1, -1, 796, 797,
    798, 799, 800, 801, 802, 460, 721, 722, 351, 0, 352, 725, 353, 1068, -1, 72,
    110, -1, 70, -1, 1043, 1042, -1, 467, 302, 74, -1, 73, -1, -1, -1, -1,
    -1, -1, 803, 730, -1, -1, 37, 40, -1, 45, -1, -1, 44, -1, 42, -1,
    43, -1, -1, 38, 79, 82, 81, 80, 83, 84, 86, -1, -1, -1, -1, -1,
    -1, 789, -1, -1, -1, -1, -1, -1, -1, -1, -1, 77, 76, 75, 78, 87,
    88, 89, 60, -1, -1, -1, -1, 1074, 109, -1, -1, -1, -1, -1, 981, -1,
    -1, -1, -1, 578, 579, -1, 982, -1, -1, -1, -1, -1, -1, -1, -1, -1,
    496, -1, 930, -1, 188, 189, 190, 191, 192, 193, 194, 195, 196, 197, 198, 199,
    200, 201, -1, -1, -1, -1, -1, -1, -1, -1, -1, 52, 53, 54, 55, 56,
    59, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 327, -1, 462, 724,
    -1, -1, -1, -1, -1, -1, 464, 466, 463, 465, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, 658, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, 923, -1, -1, 924, -1, -1, 925, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, 926, -1, -1, 928, 927, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 929, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 804, -1, -1, -1,
    461, -1, 623, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 717, 716,
    695, 719, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 921, 729, -1, 727,
    728, 723, -1, -1, -1, -1, -1, -1, -1, 683, -1, -1, -1, -1, -1, 472,
    473, 656, -1, -1, -1, -1, 922, -1, 657, -1, -1, -1, 673, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
)
# RSCopy 2.4's main unique-option loop (FUN_14027ac60) skips these codes;
# they belong to separate tooltip sections handled elsewhere in the client.
SKIPPED_UNIQUE_CODES = (0xAB,) + tuple(range(0x426, 0x42E))


def resolve_unique_template(code: int) -> int:
    """Map a 2.4 unique-option effect code to its template id (FUN_1402cb900)."""
    if code in (0x24, 0x25):      # 36 / 37: client bypasses the remap table
        return code
    if code < 0x16F:
        mapped = UNIQUE_REMAP[code]
        if mapped >= 0:
            return mapped
    return code


def uses_builtin_unique_template(code: int) -> bool:
    """True when RSCopy 2.4 reads the textData.dat table (LLT pack 23) for this code.

    FUN_1402cb900 dispatch:
    * codes 36/37 (0x24/0x25) bypass the remap table;
    * codes < 0x16f whose UNIQUE_REMAP entry is -1 (and 36/37) search the
      textData.dat table (367 entries, code == index) and localise the entry
      via LLT pack 23 (FUN_1403fa770);
    * remapped codes and codes >= 0x16f use LLT pack 22
      (FUN_1402ca7c0 -> FUN_1402cab60 -> FUN_1400987c0).
    """
    if code >= 0x16F:
        return False
    if code in (0x24, 0x25):
        return True
    return UNIQUE_REMAP[code] < 0

UNIQUE_ARRAY_OFF = 794      # 12 slots x 34 bytes (effect u16 + 8 x int32) - what the 2.4 client reads
UNIQUE_SLOTS = 12
GEN_PAIRS_OFF = 150         # m_aValue[2][2] (min/max pairs)
# GenerateData effects 1013/1014 (0x3F5/0x3F6) embed the carpet name instead of
# "[carpet0]" (FUN_140282c70 special branch).  The carpet index is the u32 at
# raw +0x262 + (selector0 & 0xf) * 4 and the name comes from catalog/LLT pack 9.
GEN_CARPET_EFFECTS = (0x3F5, 0x3F6)
GEN_CARPET_OFF = 0x262


class ExtractError(Exception):
    pass


@dataclass
class ExtractResult:
    meta: Dict[str, object]
    items: List[Dict[str, object]]
    prefixes: List[Dict[str, object]]
    warnings: List[str] = field(default_factory=list)


def default_paths(game_dir: str) -> Dict[str, str]:
    return {
        "item": os.path.join(game_dir, "data", "Scenario", "Red Stone", "item_utf8.dat"),
        "llt": os.path.join(game_dir, "data", "language", "japanese.llt"),
        "catalog": os.path.join(game_dir, "data", "Localization", "catalog.json"),
        "icon_smi": os.path.join(game_dir, "data", "Misc", "iconItem.smi"),
        "log": os.path.join(game_dir, "log.txt"),
        "update": os.path.join(game_dir, "update.txt"),
        "exe": os.path.join(game_dir, "Red Stone.exe"),
    }


def detect_version(paths: Dict[str, str]) -> Dict[str, object]:
    info: Dict[str, object] = {"client_version": "", "client_rev": "", "client_date": "", "patch": "", "patch_date": ""}
    log_path = paths.get("log")
    if log_path and os.path.exists(log_path):
        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                head = f.read(65536)
            m = re.search(r"\[version\s+([0-9.]+)\]", head)
            if m:
                info["client_version"] = m.group(1)
            m = re.search(r"\[date:([^\]]+)\]", head)
            if m:
                info["client_date"] = m.group(1).strip()
            m = re.search(r"\[rev:(\d+)\]", head)
            if m:
                info["client_rev"] = m.group(1)
        except OSError:
            pass
    upd_path = paths.get("update")
    if upd_path and os.path.exists(upd_path):
        try:
            with open(upd_path, "r", encoding="utf-8", errors="replace") as f:
                head = f.read(4096)
            m = re.search(r"-Patch\s+(\d+)", head)
            if m:
                info["patch"] = m.group(1)
            m = re.search(r"(\d{4}/\d{1,2}/\d{1,2})", head)
            if m:
                info["patch_date"] = m.group(1)
        except OSError:
            pass
    return info


def _u16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<H", buf, off)[0]


def _i16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<h", buf, off)[0]


def _u32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def _i32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<i", buf, off)[0]


def normalize_job_mask(mask: int) -> int:
    """Same normalisation as the RSCopy 2.4 client (FUN_14035cce0)."""
    mask &= 0xFFFFFFFF
    if (mask & 0xFFFFF) == 0xFFFFF:
        mask |= 0x3FFFFFF
    return mask


def gender_code(raw: bytes, kind: int) -> str:
    # record +464: bit4 = male equippable, bit5 = female equippable.
    # type 59 (costume) records carry 0 there; the client forces 0x30 (shared).
    v = _u16(raw, 464) & 0x30
    if kind == 59:
        return "shared"
    if v == 0x30:
        return "shared"
    if v == 0x10:
        return "male"
    if v == 0x20:
        return "female"
    return "none"


def read_unique_slots(raw: bytes) -> List[Tuple[int, List[int]]]:
    """Unique options from the 12x34 array at +794 (authoritative for 2.4)."""
    slots: List[Tuple[int, List[int]]] = []
    for i in range(UNIQUE_SLOTS):
        base = UNIQUE_ARRAY_OFF + i * 34
        effect = _u16(raw, base)
        if effect == 0xFFFF:
            continue
        vals = [_i32(raw, base + 2 + j * 4) for j in range(8)]
        slots.append((effect, vals))
    return slots


# ---- icon overlay badges (data/interface/game/itemType.sad, RSCopy 2.4) ----
# Animation indices in itemType.sad (23 animations):
#   0 RARE, 1 UNIQUE, 2 SUPER, 3 QUEST, 4 DX, 5..14 EXTRA_10..EXTRA_1,
#   15 EXTRA_SPECIAL, 16 EXTRA_ABSOLUTE, 17 EXTRA_UNLIMITED, 18 SET,
#   19 ULTIMATE, 20 N (Nx / 非規格), 21 P (costume P/Plus), 22 NT (unused in 2.4 code)
# RSCopy 2.4 FUN_1401cd9c0 (cItem icon draw) + FUN_1402c#### predicates.
ICON_UNIQUE_OPTION_KINDS = frozenset((
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
    22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 54, 55, 56, 57, 58, 61, 63, 64,
    68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 80, 81, 82, 83,
))  # kinds where *(uint*)(DAT_14055b0d0 + kind*4) < 10 in FUN_1402c68b0
ICON_COSTUME_TOP_LEFT = {1: 0, 2: 1, 3: 21, 4: 2, 5: 2}  # raw +0x286 & 0xf -> anm


def icon_badges(raw: bytes, kind: int) -> Optional[Dict[str, int]]:
    """Return RSCopy 2.4 icon overlay badge animation indices (tl/br) or None."""
    flags = _u16(raw, 528)
    # DX (anm 4) / ULTIMATE (anm 19) at the bottom-right; ULTIMATE wins if both.
    br = 19 if (flags & 0x2) else (4 if (flags & 0x1) else None)
    tl: Optional[int] = None
    if kind == 59:
        # Costumes use raw +0x286 subtype (full-size icon branch).
        tl = ICON_COSTUME_TOP_LEFT.get(_u16(raw, 0x286) & 0xF)
    elif raw[0x1eb] > 0x7F and _i32(raw, 0x28E) != 0:
        # FUN_1402c5fc0: Nx items and 非規格装備 get the N badge (anm 20).
        tl = 20
    elif (_u16(raw, 0x90) >> 2) != 9999:
        # FUN_1402c6330: quest/drop-assigned items get Q (anm 3).
        tl = 3
    else:
        extra = _u16(raw, 442)  # runtime +0x27a (extra grade 0..12; 0xffff none)
        if extra == 0xFFFF:
            # FUN_1402c68b0: item has +794 options and an allowed kind -> U (anm 1)
            if kind in ICON_UNIQUE_OPTION_KINDS and _u16(raw, 794) != 0xFFFF:
                tl = 1
        elif extra <= 12:
            tl = 5 + extra  # EXTRA_10..EXTRA_1 / SPECIAL / ABSOLUTE / UNLIMITED
    out: Dict[str, int] = {}
    if tl is not None:
        out["tl"] = tl
    if br is not None:
        out["br"] = br
    return out or None


# ---- base-record tooltip notes / restriction flags (RSCopy 2.4 FUN_1402b6c90) ----
# All of these come from the 1212B item_utf8.dat record (shared by every copy);
# individual/post-attached data (sealed options, titles, etc.) is out of scope.
def base_limits(raw: bytes, kind: int) -> List[str]:
    """Restriction badges derived from the base record, in display order."""
    out: List[str] = []
    flags = _u32(raw, 0x1A0)
    if flags & 0x4000:          # 取引不可アイテム (FUN_1402c4f10)
        out.append("trade")
    if flags & 0x1000:          # 銀行取引不可
        out.append("bank")
    mask = raw[0x282]
    if mask & 0x01:             # 製錬不可
        out.append("seiren")
    if mask & 0x04:             # 錬成不可
        out.append("rensei")
    if (kind != 59 and (_u32(raw, 0x1FC) & 0x2000)) or (kind == 59 and (mask & 0x20)):
        out.append("bunkai")    # 分解不可
    if _u16(raw, 0x1A4) > 1999:  # 有効期間あり (year at +0x1A4)
        out.append("expiry")
    if mask & 0x08:             # ブラックファイヤー装備強化不可
        out.append("bf")
    if mask & 0x10:             # オプション強化不可
        out.append("op")
    if kind == 59 and (mask & 0x40):  # コスチューム保管ボックス使用不可
        out.append("cosmo")
    qkey = _u16(raw, 0x90)
    if (qkey & 3) in (0, 1) and (qkey >> 2) != 9999:  # クエスト関連物品
        out.append("quest")
    if kind in CONSUMABLE_KINDS and _u16(raw, 146) == 1:
        out.append("nostack")   # 消耗品系でスタック上限1（スタック不可）
    return out


def base_tooltip_notes(raw: bytes) -> List[str]:
    """In-game tooltip text lines that come from the base item record."""
    notes: List[str] = []
    limit = (_u32(raw, 0x1C0) >> 25) & 7   # 装備数制限 (upper bound y; x is runtime equip count)
    if limit:
        notes.append("装備数制限(0/%d)" % limit)
    flags = _u16(raw, 0x212)
    if flags & 0x4000:
        notes.append("混沌の大地専用")
    if flags & 0x8000:
        notes.append("ギルド戦専用")
    if _u32(raw, 0x1A0) & 0x02000000:
        notes.append("初心者用のアイテムです。レベル20を越えると効果が減少します。")
    return notes


def read_generate_slots(raw: bytes) -> List[Tuple[int, List[int]]]:
    """GenerateData 4 x 10 bytes at +158: effect u16 + 4 selector u16."""
    slots: List[Tuple[int, List[int]]] = []
    for i in range(4):
        base = 158 + i * 10
        effect = _u16(raw, base)
        if effect == 0xFFFF:
            continue
        slots.append((effect, [_u16(raw, base + 2 + j * 2) for j in range(4)]))
    return slots


def read_pairs(raw: bytes) -> List[Tuple[int, int]]:
    return [(_u16(raw, GEN_PAIRS_OFF), _u16(raw, GEN_PAIRS_OFF + 2)),
            (_u16(raw, GEN_PAIRS_OFF + 4), _u16(raw, GEN_PAIRS_OFF + 6))]


def _feed_type(kind: int, gen_slots: List[Tuple[int, List[int]]]) -> Optional[str]:
    first = gen_slots[0][0] if gen_slots else 0xFFFF
    if first in FEED_SPECIAL:
        return FEED_SPECIAL[first]
    if kind in FEED_SPIRIT_KINDS:
        return "精霊型"
    if kind in FEED_NATURE_KINDS:
        return "自然型"
    if kind in EQUIP_KINDS:
        return "神霊型"
    return None


def _job_text(loc: Localizer, mask: int) -> str:
    if (mask & ALL_JOB_MASK) == ALL_JOB_MASK or mask == 0:
        return "全職業"
    enabled = [i for i in range(JOB_COUNT) if (mask >> i) & 1]
    if not enabled:
        return "なし"
    if len(enabled) >= 20:
        excluded = [loc.job_name(i) for i in range(JOB_COUNT) if not ((mask >> i) & 1)]
        return "全職業（%s を除く）" % "、".join(excluded)
    return "、".join(loc.job_name(i) for i in enabled)


def _glyph_effect(loc: Localizer, effect: int, values: List[int]) -> str:
    tmpl = loc.effect_template(effect)
    if tmpl:
        s = textfmt.strip_color_tags(textfmt.format_template(tmpl, values)).strip()
        if s:
            return s
    return "効果コード %d" % effect


def _format_gen_carpet(raw: bytes, tmpl: str, selectors: List[int], loc: Localizer) -> Optional[str]:
    """FUN_140282c70's 0x3F5/0x3F6 branch: replace "[carpet0]" with the carpet name."""
    if "[carpet0]" not in tmpl:
        return None
    sel = selectors[0] if selectors else 0
    off = GEN_CARPET_OFF + (sel & 0xF) * 4
    if off + 4 > len(raw):
        return None
    cidx = struct.unpack_from("<I", raw, off)[0]
    if cidx < 1 or cidx > 0x7E:
        return None
    cname = loc.carpet_name(cidx)
    if not cname:
        return None
    s = textfmt.strip_color_tags(tmpl.replace("[carpet0]", cname)).strip()
    return s or None


def _build_item_sections(rec: itemdb.ItemRecord, loc: Localizer) -> Tuple[List[List[object]], Dict[str, str], List[int]]:
    raw = rec.raw
    kind = _u16(raw, 76)
    sections: List[List[object]] = []
    colored: Dict[str, str] = {}
    gen_slots = read_generate_slots(raw)
    pairs = read_pairs(raw)

    # Basic stats (site-readable subset; drop info stays next to the ID)
    lines: List[str] = []
    durability = _u16(raw, 112)
    if durability:
        lines.append("耐久力: %d" % durability)
    feed = _feed_type(kind, gen_slots)
    if feed:
        lines.append("ミニペットエサ分類: %s" % feed)
    ap_min, ap_max = _u16(raw, 108), _u16(raw, 110)
    if ap_min or ap_max:
        if ap_min == ap_max:
            s = "攻撃力: %d" % ap_min
        else:
            s = "攻撃力: %d~%d" % (min(ap_min, ap_max), max(ap_min, ap_max))
        speed = _u16(raw, 106)
        if speed:
            s += " (攻撃速度 %.2f 秒)" % (speed / 100.0)
        lines.append(s)
        rng = _u16(raw, 102)
        if rng:
            lines.append("射程: %d" % rng)
    # Site-only fields (price / stack limit) are NOT part of the in-game tooltip.
    # They go to the separate <補足情報> section instead of 基本情報.
    supp_lines: List[str] = []
    price = _i32(raw, 96)
    if price:
        supp_lines.append("価格: %s G" % format(price, ","))
    stack = _u16(raw, 146)
    if stack > 1:
        supp_lines.append("スタック上限 %d" % stack)

    # ---- GenerateData 4 slots (all slots, including effect 0 = defense) ----
    # RSCopy 2.4 prints these inside <基本情報> before the 12-slot option array.
    eff_lines: List[str] = []
    eff_raw: Dict[int, str] = {}
    for effect, selectors in gen_slots:
        tmpl = loc.effect_template(effect)
        if not tmpl:
            eff_lines.append("防御力" if effect == 0 else ("効果コード %d" % effect))
            continue
        if effect in GEN_CARPET_EFFECTS:
            s = _format_gen_carpet(raw, tmpl, selectors, loc)
            if s:
                eff_lines.append(s)
            continue
        formatted = textfmt.format_template_gen(tmpl, selectors, pairs, code=effect)
        if formatted is None:
            # RSCopy 2.4 の GenerateData パーサが中断（添字 4 以上・選択子 2 以上・数字なし）→ 行を出さない
            continue
        raw_line = formatted.strip()
        s = textfmt.strip_color_tags(raw_line).strip()
        if s:
            if raw_line != s:
                eff_raw[len(eff_lines)] = raw_line
            eff_lines.append(s)

    # ---- +794 option array (12 slots; copied to runtime +198 by the loader) ----
    # 2.4 の効果コードはクライアント側でテンプレートを切り替える（FUN_1402cb900）:
    #   * リマップあり／0x16F 以上 -> リマップ先（または生コード）の LLT pack 22
    #   * 36/37 と リマップ -1 のコード -> textData.dat 表（コード==添字）→ LLT pack 23
    # 生コードに pack 22 を引くと別効果になる（例: code 167 は pack22=ギルドのレベル、
    # 実際は pack23=風ダメージ [0]~[1]）。
    uni_lines: List[str] = []
    uni_raw: Dict[int, str] = {}
    for effect, values in read_unique_slots(raw):
        if effect in SKIPPED_UNIQUE_CODES:
            continue
        if uses_builtin_unique_template(effect):
            tmpl = loc.builtin_effect_template(effect)
        else:
            tmpl_id = resolve_unique_template(effect)
            tmpl = loc.effect_template(tmpl_id)
        if tmpl:
            formatted = textfmt.format_template_unique(tmpl, values, effect)
            if formatted is None:
                # RSCopy 2.4 のパーサがプレースホルダを解釈できずコメント生成を中断 → 行を出さない
                continue
            raw_line = formatted.strip()
            line = textfmt.strip_color_tags(raw_line).strip()
            if not line:
                continue
            if raw_line != line:
                uni_raw[len(uni_lines)] = raw_line
        else:
            line = "効果コード %d" % effect
        uni_lines.append(line)

    # ---- 基本情報: stats -> GenerateData effects -> +794 options ----
    # In RSCopy 2.4 both option groups are rendered inside the single
    # <基本情報> section (FUN_1402b6c90): GenerateData loop first, then +794.
    base_count = len(lines)
    eff_count = len(eff_lines)
    uni_count = len(uni_lines)
    note_lines = base_tooltip_notes(raw)
    note_count = len(note_lines)
    lines.extend(eff_lines)
    lines.extend(uni_lines)
    lines.extend(note_lines)
    basic_groups = [base_count, eff_count, uni_count, note_count]
    if lines:
        si = len(sections)
        sections.append(["基本情報", lines])
        for li, raw_line in eff_raw.items():
            colored["%d:%d" % (si, base_count + li)] = raw_line
        uni_base = base_count + eff_count
        for li, raw_line in uni_raw.items():
            colored["%d:%d" % (si, uni_base + li)] = raw_line

    # ---- 要求能力値 (要求レベルはゲーム内ツールチップと同じくここに通常項目として出す) ----
    req_lines: List[str] = []
    req_lv = _u16(raw, 120)
    if req_lv:
        req_lines.append("レベル: %d" % req_lv)
    for i, label in enumerate(REQ_LABELS):
        v = _u16(raw, 122 + i * 2)
        if v:
            req_lines.append("%s: %d" % (label, v))
    if req_lines:
        sections.append(["要求能力値", req_lines])

    # ---- 着用・使用可能な職業 / 性別 ----
    # 性別は「男性専用」「女性専用」と明示されている場合だけ表示する。
    # 共用 (0x30) / 指定なし (0) は制限なしなので何も書かない
    # （例: 剣士専用の剣は職業マスクだけで男性に限定されるため「共用」表示は誤り）。
    mask = normalize_job_mask(_u32(raw, 466))
    gcode = gender_code(raw, kind)
    all_jobs = (mask & ALL_JOB_MASK) == ALL_JOB_MASK or mask == 0
    equippable = kind in EQUIP_KINDS or kind == COSTUME_KIND
    if equippable or not all_jobs or gcode in GENDER_RESTRICTED:
        sec_lines = ["職業: %s" % _job_text(loc, mask)]
        if gcode in GENDER_RESTRICTED:
            sec_lines.append("性別: %s" % GENDER_LABELS[gcode])
        sections.append(["着用・使用可能な職業", sec_lines])

    # ---- 補足情報 (site-only: price, stack limit >= 2, etc.) ----
    if supp_lines:
        sections.append(["補足情報", supp_lines])

    return sections, colored, basic_groups


# ---- Prefix (option) effect text: RSCopy 2.4 cITEM_PREFIX_MANAGER ----
# The client resolves a prefix definition's template from its type code (+4):
#   * type < 0x16f: remap through DAT_14061b730 (same table as unique options)
#     -> LLT pack 22 template id; remap == -1 (or type 36/37) -> legacy
#     built-in table (LLT pack 23, keyed by the table index == type code)
#   * type >= 0x16f: LLT pack 22 template id = type code (FUN_140285150)
PREFIX_NO_REMAP_TYPES = (0x24, 0x25)     # 36 / 37: client bypasses the remap table
PREFIX_JOB_SKILL_TYPE = 0x67             # 103: special "job skill level" wording
PREFIX_STAT_TYPES = (0x433, 0x434)       # 1075 / 1076: first placeholder is a stat name (single mode)
# Game message ids (LLT pack 25 / catalog 25) for the 7 stats used by types 1075/1076
PREFIX_STAT_MSG_IDS = (0x47, 0x4B, 0x48, 0x4C, 0x49, 0x4A, 0x4D)
PREFIX_STAT_FALLBACK = ("力", "敏捷", "健康", "知識", "知恵", "カリスマ", "運")
PREFIX_SKILL_LEVEL_MSG = 0x363          # 867: "スキルレベル"


def resolve_prefix_template(type_code: int) -> Tuple[Optional[int], Optional[int]]:
    """Map a prefix type code (+4) to (LLT pack, template id) per RSCopy 2.4."""
    if type_code < 0x16F:
        if type_code in PREFIX_NO_REMAP_TYPES:
            return (23, type_code)
        mapped = UNIQUE_REMAP[type_code]
        if mapped >= 0:
            return (22, mapped)
        return (23, type_code)
    return (22, type_code)


def _build_prefix_entry(pre: itemdb.PrefixRecord, loc: Localizer) -> Dict[str, object]:
    raw = pre.raw
    type_raw = pre.type_id
    pack, tmpl_id = resolve_prefix_template(type_raw)
    tmpl = None
    if pack == 22 and tmpl_id is not None:
        tmpl = loc.effect_template(tmpl_id)
    elif pack == 23 and tmpl_id is not None:
        tmpl = loc.prefix_template(tmpl_id)
    type_ref = ("%d:%d" % (pack, tmpl_id)) if (pack is not None and tmpl_id is not None) else None
    effect = ""
    if type_raw == PREFIX_JOB_SKILL_TYPE:
        # FUN_1402852b0's dedicated 0x67 branch: "<job> スキルレベル +min~max".
        # The job index is the low byte of raw +0x0C (the client's synthetic
        # definition entry uses raw +0x08 / raw +0x0C as bytes +2 / +3).
        job_idx = raw[0x0C] if len(raw) > 0x0C else 0xFF
        if job_idx < JOB_COUNT:
            label = loc.message(PREFIX_SKILL_LEVEL_MSG, "スキルレベル")
            effect = "%s %s +%d~%d" % (loc.job_name(job_idx), label, _i16(raw, 0x06), _i16(raw, 0x08))
        type_ref = "job"
    elif tmpl is not None:
        pairs = [(_i16(raw, 0x06), _i16(raw, 0x08)), (_i16(raw, 0x0A), _i16(raw, 0x0C))]
        bases = (_i16(raw, 0x80), _i16(raw, 0x82)) if len(raw) > 0x82 else (0, 0)
        # FUN_140286480 builds the synthetic entry bytes from raw +0x08 / +0x0C
        entry_bytes = (raw[0x08] & 0xFF, raw[0x0C] & 0xFF)
        stat_names = [loc.message(mid, fb) for mid, fb in zip(PREFIX_STAT_MSG_IDS, PREFIX_STAT_FALLBACK)]
        formatted = textfmt.format_template_prefix(
            tmpl,
            pairs,
            _i16(raw, 0x0E),
            bases,
            entry_bytes,
            code=type_raw,
            range_mode=True,
            stat_names=stat_names,
        )
        if formatted is not None:
            effect = textfmt.strip_color_tags(formatted).strip()
    name = loc.prefix_name(pre.index)
    return {
        "id": pre.serial,
        "name": name,
        "code": pre.code,
        "type": type_raw,
        "typeText": type_raw,
        "typeRef": type_ref,
        "effect": effect,
        "dropLv": pre.u16(0x38),
        "price": struct.unpack_from("<I", raw, 0x3C)[0],
    }


_NX_TAG = "[Nx]"
_OTHER_TAG_RE = re.compile(r"\[[A-Za-z]+\]")


def _norm_name(s: str) -> str:
    return re.sub(r"\s+", "", s.replace("\u3000", " ").replace(_NX_TAG, ""))


def _link_nx(items: List[Dict[str, object]]) -> None:
    """Attach base <-> [Nx] navigation links (Nx items are separate records).

    Nx versions are standalone items whose records differ from their base item
    (req level, attack power, unique option values, drop level, ...).  The base
    is resolved by name (``X[Nx]`` -> ``X``), tolerating whitespace, ``[E]`` /
    ``[R]`` / ``[NT]`` suffix differences and stray brackets.
    """
    bases = [it for it in items if _NX_TAG not in str(it["name"])]
    by_exact: Dict[str, List[Dict[str, object]]] = {}
    by_norm: Dict[str, List[Dict[str, object]]] = {}
    for b in bases:
        name = str(b["name"]).strip()
        by_exact.setdefault(name, []).append(b)
        by_norm.setdefault(_norm_name(name), []).append(b)

    def find(cands: List[Dict[str, object]], nx: Dict[str, object]) -> Optional[Dict[str, object]]:
        cands = [b for b in cands if b is not nx]
        same = [b for b in cands if b["type"] == nx["type"]]
        if same:
            return same[0]
        return cands[0] if len(cands) == 1 else None

    for it in items:
        name = str(it["name"]).strip()
        if _NX_TAG not in name:
            continue
        base_name = name.replace(_NX_TAG, "").strip()
        base = None
        # 1) exact name, 2) ignoring whitespace
        base = find(by_exact.get(base_name, []), it) or find(by_norm.get(_norm_name(base_name), []), it)
        # 3) drop the other bracket tags ([E], [R], [B], [NT], ...)
        if base is None:
            stripped = _OTHER_TAG_RE.sub("", base_name).strip()
            if stripped != base_name:
                base = find(by_exact.get(stripped, []), it) or find(by_norm.get(_norm_name(stripped), []), it)
        # 4) stray / unbalanced brackets such as "X[[Nx]"
        if base is None:
            cleaned = base_name.replace("[[", "[").replace("]]", "]").strip("[] ")
            if cleaned != base_name:
                base = find(by_exact.get(cleaned, []), it) or find(by_norm.get(_norm_name(cleaned), []), it)
        if base is not None:
            it["nxBase"] = base["id"]
            base.setdefault("nxIds", []).append(it["id"])


def _link_bfu(items: List[Dict[str, object]]) -> None:
    """Attach BFU 3-variant groups: [normal, relic ([遺物]), relic Nx].

    BFU normal items (req 775) have no Nx record; their [遺物] counterparts
    (req 800) have their own [Nx] record.  All three records share bfuVariants
    so the viewer can show them side by side.
    """
    by_name = {str(it["name"]).strip(): it for it in items}
    by_id = {it["id"]: it for it in items}
    for it in items:
        if "bfu" not in (it.get("q") or []):
            continue
        name = str(it["name"]).strip()
        if name.startswith("[遺物]") or _NX_TAG in name:
            continue
        relic = by_name.get("[遺物]" + name)
        if relic is None:
            continue
        ids = [it["id"], relic["id"]]
        relic_nx = by_name.get("[遺物]" + name + _NX_TAG)
        if relic_nx is None:
            nx_ids = relic.get("nxIds") or []
            relic_nx = by_id.get(nx_ids[0]) if nx_ids else None
        if relic_nx is not None:
            ids.append(relic_nx["id"])
        for i in ids:
            by_id[i]["bfuVariants"] = list(ids)


def extract(
    item_path: str,
    llt_path: Optional[str],
    catalog_path: str,
    game_dir: Optional[str] = None,
    progress: Optional[Callable[[str, float], None]] = None,
) -> ExtractResult:
    def step(msg: str, frac: float) -> None:
        if progress:
            progress(msg, frac)

    warnings: List[str] = []
    if not os.path.exists(item_path):
        raise ExtractError("item_utf8.dat が見つかりません: %s" % item_path)
    if not os.path.exists(catalog_path):
        raise ExtractError("catalog.json が見つかりません: %s" % catalog_path)

    step("item_utf8.dat を読み込み中...", 0.05)
    rs = rsentut_mod.load(item_path)
    if rs.header.kind != rsentut_mod.KIND_ITEM:
        raise ExtractError("item_utf8.dat ではありません (RSENTUT1 kind=%d)" % rs.header.kind)

    step("ネイティブ形式へ復元中...", 0.2)
    native = rsentut_mod.build_native_placeholder(rs)
    db = itemdb.parse_native(native)

    step("catalog.json を読み込み中...", 0.3)
    catalog = Catalog(catalog_path)

    jllt = None
    if llt_path and os.path.exists(llt_path):
        step("japanese.llt を読み込み中...", 0.4)
        try:
            jllt = llt_mod.load(llt_path)
        except Exception as ex:  # keep going with catalog + data fallbacks
            warnings.append("japanese.llt を読めませんでした: %s" % ex)
            jllt = None
    else:
        warnings.append("japanese.llt が見つかりません: %s" % (llt_path or "(未指定)"))

    loc = Localizer(rs, jllt, catalog)
    job_names = loc.job_names()

    step("アイテムを変換中...", 0.5)
    real = db.real_items()
    total = len(real)
    items: List[Dict[str, object]] = []
    type_used: Dict[int, int] = {}
    for n, rec in enumerate(real):
        serial = rec.serial
        raw_name = loc.item_name_raw(serial)
        name = textfmt.strip_color_tags(raw_name).strip()
        tags = _ITEM_TAG_RE.findall(name)
        if any(t in EXCLUDED_ITEM_TAGS for t in tags):
            continue
        kind = _u16(rec.raw, 76)
        type_used[kind] = type_used.get(kind, 0) + 1
        tname = loc.type_name(kind)
        mask = normalize_job_mask(_u32(rec.raw, 466))
        req = _u16(rec.raw, 120)
        q: List[str] = []
        hikikaku = _u16(rec.raw, HIKIKAKU_FLAG_OFF) == HIKIKAKU_FLAG_VALUE
        relic = "遺物" in tags
        is_nx = "[Nx]" in name
        # BFU quick filter: BFU base items (req 775) + BFU relics ([遺物], req 800)
        is_bfu = bool(_u16(rec.raw, BFU_FLAG_OFF) & BFU_FLAG_BIT) and (req == 775 or relic)
        # Quick filters are mutually exclusive (filter buckets): an item belongs to at most
        # one button.  Nx wins over its family (BFU relic Nx is only in Nx; 3-way compare
        # still links all 3 BFU variants via bfuVariants).
        if is_nx:
            q.append("nx")
        elif is_bfu:
            q.append("bfu")
        elif hikikaku:
            q.append("hikikaku")
        elif req in QUICK_LEVEL_BANDS and not relic:
            q.append("lv%d" % req)
        # RSCopy 2.4 item-name colour class (cItem::getName / palette):
        #   Nx = REDBROWN, 非規格 = MINT, unique (+0x210 bit 0x4) = GOLDYELLOW, others = WHITE.
        if is_nx:
            name_color = "nx"
        elif hikikaku:
            name_color = "mint"
        elif _u16(rec.raw, 528) & 0x0004:
            name_color = "unique"
        else:
            name_color = "normal"
        sections, colored, basic_groups = _build_item_sections(rec, loc)
        item: Dict[str, object] = {
            "id": serial,
            "name": name,
            "nameColor": name_color,
            "basicGroups": basic_groups,
            "type": kind,
            "req": req,
            "drop": _u16(rec.raw, 148),
            "dropCoef": _u16(rec.raw, DROP_COEF_OFF),
            "costumeId": (_u16(rec.raw, 650) if kind == COSTUME_KIND else None),
            "jobMask": mask,
            "gender": gender_code(rec.raw, kind),
            "shape": _u16(rec.raw, 138),
            "sections": sections,
            "q": q,
        }
        if colored:
            item["colored"] = colored
        if "<c:" in raw_name:
            item["coloredName"] = raw_name
        if hikikaku:
            item["nonstandard"] = True
        if relic:
            item["relic"] = True
        limits = base_limits(rec.raw, kind)
        if limits:
            item["limits"] = limits
        badges = icon_badges(rec.raw, kind)
        if badges:
            item["iconBadges"] = badges
        items.append(item)
        if progress and (n % 1500 == 0):
            step("アイテムを変換中... %d / %d" % (n, total), 0.5 + 0.35 * n / max(1, total))

    _link_nx(items)
    _link_bfu(items)

    step("オプション（プレフィックス）を変換中...", 0.88)
    prefixes = [_build_prefix_entry(p, loc) for p in db.prefixes]

    # ---------------- meta ----------------
    step("メタデータを作成中...", 0.95)
    gdir = game_dir or os.path.dirname(os.path.dirname(os.path.dirname(item_path)))
    paths = default_paths(gdir)
    ver = detect_version(paths)
    type_names: Dict[str, str] = {}
    for t in range(0, 84):
        type_names[str(t)] = loc.type_name(t)

    def in_group(tset):
        return [t for t in range(0, 84) if t in tset]

    groups = [
        {"label": "武器", "types": in_group(WEAPON_LIKE)},
        {"label": "防具", "types": in_group(ARMOR_LIKE)},
        {"label": "補助装備", "types": in_group(SUPPORT_LIKE)},
    ]
    used_other = [t for t in sorted(type_used) if t not in WEAPON_LIKE and t not in ARMOR_LIKE and t not in SUPPORT_LIKE]
    groups.append({"label": "その他", "types": used_other})

    def sha256_file(path: str) -> str:
        try:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            return h.hexdigest()
        except OSError:
            return ""

    meta: Dict[str, object] = {
        "title": "RSCopy アイテムデータ",
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "client_version": ver["client_version"],
        "client_rev": ver["client_rev"],
        "client_date": ver["client_date"],
        "patch": ver["patch"],
        "patch_date": ver["patch_date"],
        "display_version": "RSCopy %s%s%s" % (
            ver["client_version"] or "?",
            (" rev" + str(ver["client_rev"])) if ver["client_rev"] else "",
            (" / Patch " + str(ver["patch"])) if ver["patch"] else "",
        ),
        "source": {
            "item_utf8_dat": {"file": os.path.basename(item_path), "size": os.path.getsize(item_path), "sha256": sha256_file(item_path)},
            "japanese_llt": ({"file": os.path.basename(llt_path), "size": os.path.getsize(llt_path), "sha256": sha256_file(llt_path)} if (llt_path and os.path.exists(llt_path)) else None),
            "catalog_json": {"file": os.path.basename(catalog_path), "size": os.path.getsize(catalog_path), "sha256": sha256_file(catalog_path)},
        },
        "rsentut": {
            "format_tag": rs.header.format_tag,
            "native_size": rs.header.native_size,
            "slot_count": rs.header.slot_count,
            "text_count": rs.header.text_count,
        },
        "counts": {
            "items": len(items),
            "prefixes": len(prefixes),
            "slots": db.record_count,
            "custom": db.tail.custom_count,
            "set": db.tail.set_count,
            "piece": db.tail.d2_count,
        },
        "jobs": job_names,
        "types": type_names,
        "typeGroups": groups,
        "genders": GENDERS,
        "quickFilters": QUICK_FILTERS,
    }
    step("完了", 1.0)
    return ExtractResult(meta=meta, items=items, prefixes=prefixes, warnings=warnings)


if __name__ == "__main__":
    import json
    import sys
    game = sys.argv[1] if len(sys.argv) > 1 else r"C:\RSCopy"
    p = default_paths(game)
    r = extract(p["item"], p["llt"], p["catalog"], game)
    print(json.dumps(r.meta, ensure_ascii=False, indent=2)[:2000])
    print("items", len(r.items), "prefixes", len(r.prefixes), "warnings", r.warnings)

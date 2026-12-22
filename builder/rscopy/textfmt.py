# -*- coding: utf-8 -*-
"""Text helpers: RSCopy colour tags and ``[0]`` / ``[+0]`` effect templates."""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

_COLOR_TAG = re.compile(r"<c:[^>]+>|<n>")
_PH_RE = re.compile(r"\[([+-]?)(\d+)([^\]]*)\]")
_UNIT_END = set(" \t、。，．,.)）]】」』")
_MISSING = (None, -1, 0xFFFF, 0xFFFFFFFF)


def strip_color_tags(text: Optional[str]) -> str:
    if not text:
        return ""
    return _COLOR_TAG.sub("", text)


def clean_text(text: Optional[str]) -> str:
    """Strip colour tags and normalise line endings / trailing spaces."""
    s = strip_color_tags(text).replace("\r\n", "\n").replace("\r", "\n")
    return s.strip()


def _cleanup(s: str) -> str:
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\+\s*-", "-", s)
    s = re.sub(r"\s+([、。，．,])", r"\1", s)
    # widen "value duration" gaps such as "健康 +4 1秒" so that they are not
    # misread as a single number ("+41秒")
    s = re.sub(r"(?<=\d) (?=\d+[^\d\s])", "\u3000", s)
    return s.strip()


def _skip_unit(template: str, pos: int) -> int:
    """Consume the unit word that directly follows an omitted placeholder."""
    n = len(template)
    j = pos
    if j < n and template[j] not in _UNIT_END:
        while j < n and template[j] not in _UNIT_END:
            j += 1
    return j


def _signed16(x: int) -> int:
    x = int(x)
    return x - 0x10000 if x >= 0x8000 else x


def _signed32(x: int) -> int:
    x = int(x)
    return x - 0x100000000 if x >= 0x80000000 else x


# ---------------------------------------------------------------------------
# Direct value templates (unique options, prefix effects)
# ---------------------------------------------------------------------------
def _dir_value(values: Sequence[int], idx: int) -> Optional[int]:
    if not (0 <= idx < len(values)):
        return None
    v = values[idx]
    if v is None:
        return None
    v = int(v)
    if v in _MISSING:
        return None
    # trailing zero slots are "unused" as well (e.g. (20, 0, 0, 0))
    if v == 0 and idx >= 1:
        return None
    return v


def format_template(template: Optional[str], values: Sequence[int]) -> str:
    """Fill ``[n]`` / ``[+n]`` / ``[-n]`` placeholders of an LLT effect text.

    ``values`` are signed integers (negative values are allowed; -1 / 0xFFFF /
    0xFFFFFFFF mean "unused").  Placeholders may carry a trailing suffix
    (``[+1%]`` = value[1] + ``%``).  Unused slots are omitted together with
    the unit text that directly follows them (e.g. ``[1]秒``).

    A few JP LLT templates start with ``[1]`` while the data stores the value
    in slot 0 (e.g. code 25 ``攻撃力 [+1%] [0]秒``).  In that case slot 0 is
    borrowed for ``[1]``.
    """
    if not template:
        return ""
    vals = list(values)
    first = _PH_RE.search(template)
    if first is not None and int(first.group(2)) == 1:
        if _dir_value(vals, 1) is None and _dir_value(vals, 0) is not None:
            vals[1] = vals[0]
            vals[0] = -1

    out: List[str] = []
    pos = 0
    for m in _PH_RE.finditer(template):
        start, end = m.span()
        out.append(template[pos:start])
        pos = end
        sign, idx_s, suffix = m.group(1), m.group(2), m.group(3)
        if suffix and not re.fullmatch(r"[%％.0-9]*", suffix):
            out.append(m.group(0)[1:-1])
            continue
        val = _dir_value(vals, int(idx_s))
        if val is None:
            j = _skip_unit(template, pos)
            # drop a whole "(...)" fragment when its only placeholder is unused,
            # e.g. "中毒攻撃 - 秒間ダメージ [1]([0]秒)" -> "中毒攻撃 - 秒間ダメージ [1]"
            if j < len(template) and template[j] == ")" and out and out[-1].endswith("("):
                out[-1] = out[-1][:-1]
                j += 1
            pos = j
            continue
        if sign == "+":
            out.append((("+%d" if val > 0 else "%d") % val) + suffix)
        elif sign == "-":
            out.append(("-%d" % val if val >= 0 else "%d" % val) + suffix)
        else:
            out.append(("%d" % val) + suffix)
    out.append(template[pos:])
    return _cleanup("".join(out))


# ---------------------------------------------------------------------------
# GenerateData templates (RSCopy 2.4 cITEM_GENERATE_DATA_DECODER::getComment,
# FUN_140282c70): placeholder -> selector -> m_aValue[min,max] pair
# ---------------------------------------------------------------------------
_GEN_NUM_START_RE = re.compile(r"[0-9-]")
_GEN_NUM_RE = re.compile(r"-?\d+")


def _gen_trunc_div(a: int, b: int) -> int:
    """C-style integer division (truncates toward zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _gen_range_op(a: Tuple[int, int], b: Tuple[int, int], op: str) -> Tuple[int, int]:
    def apply(x: int, y: int) -> int:
        if op == "*":
            return x * y
        if op in ("+", "-"):
            # client quirk: both '+' and '-' add the second value
            return x + y
        if op == "/":
            if y == 0:
                return x          # client leaves the first value untouched
            return _gen_trunc_div(x, y)
        return x                  # unknown operator: no operation
    vals = [apply(x, y) for x in a for y in b]
    return (min(vals), max(vals))


def _gen_formula(code: int, order: int, lo: int, hi: int) -> Tuple[int, int]:
    """Per-effect-order value formulas in FUN_140282c70 (effects 0x150..0x15E)."""
    def f(v: int) -> int:
        if code == 0x150:
            if order == 0:
                return int(v * 0.5 + 1.0)
            if order == 1:
                return v + 20
        elif code == 0x151:
            if order == 0:
                return int(8.0 - v * 0.1)
            if order == 1:
                return v * 3
        elif code == 0x152:
            if order == 0:
                return v + 5
        elif code == 0x153:
            if order == 1:
                return v * 200 + 100
        elif code == 0x154:
            if order == 0:
                return v * 2 + 10
        elif code == 0x155:
            if order == 0:
                return int(v * 0.3 + 3.0)
        elif code == 0x156:
            if order == 0:
                return v * 10
            if order == 1:
                return v + 1
        elif code == 0x157:
            if order == 0:
                return v * 50 + 100
        elif code == 0x158:
            if order == 0:
                return v + 5
            if order == 1:
                return v * 2 + 10
        elif code in (0x15D, 0x15E):
            if order in (0, 1):
                return v * 100
        return v
    return (f(lo), f(hi))


def format_template_gen(
    template: Optional[str],
    selectors: Sequence[int],
    pairs: Sequence[Tuple[int, int]],
    code: int = 0,
) -> Optional[str]:
    """Emulate RSCopy 2.4's GenerateData comment formatter (FUN_140282c70).

    The 4 u16 values stored after a GenerateData effect code are *selectors*
    for the placeholders 0..3: the ``k``-th placeholder resolves
    ``selector = selectors[k]``; selector 0/1 picks the corresponding
    ``m_aValue`` (min, max) pair (+150..+157), rendered as a single value or
    ``min~max`` range.  A selector >= 2 or a placeholder index > 3 makes the
    client abort generation, so this returns ``None`` (the tooltip then simply
    omits that line).

    Placeholder parsing reproduces the client:

    * after ``[`` an optional ``+``, ``-`` and ``*`` flag are consumed
    * the index is parsed atoi-style (any characters - including ``]`` - are
      skipped until a digit or ``-``), so ``[F0]`` -> index 0, ``[F1.1%]`` ->
      index 1 with suffix ``.1%``, ``[carving_name]`` skips to the next digit
    * ``[(a*b)]`` / ``[+(a*b)]`` style expressions combine two selectors
    * the suffix up to ``]`` keeps only a percent sign (``%`` / ``％`` ->
      full-width ``％``, the client's lang != 0 path)
    * effect codes 0x150..0x15E apply per-placeholder-order value formulas
      (e.g. 0x15D/0x15E multiply the value by 100)
    """
    if not template:
        return ""
    vals = [(min(_signed16(a), _signed16(b)), max(_signed16(a), _signed16(b))) for a, b in pairs]
    sel_list = [int(s) for s in selectors]
    out: List[str] = []
    s = template
    n = len(s)
    pos = 0
    order = 0
    while pos < n:
        j = s.find("[", pos)
        if j < 0:
            out.append(s[pos:])
            break
        if j > pos:
            out.append(s[pos:j])
        k = j + 1
        plus = False
        minus = False
        if k < n and s[k] == "+":
            plus = True
            k += 1
        if k < n and s[k] == "-":
            minus = True
            k += 1
        if k < n and s[k] == "*":
            k += 1
        if k < n and s[k] == "(":
            k += 1
            m1 = _GEN_NUM_START_RE.search(s, k)
            if m1 is None:
                return None
            mm1 = _GEN_NUM_RE.match(s, m1.start())
            if mm1 is None or mm1.group(0).startswith("-"):
                return None
            ia = int(mm1.group(0))
            if ia > 3:
                return None
            k = mm1.end()
            sel_a = sel_list[ia] if ia < len(sel_list) else 0xFFFF
            if sel_a >= 2:
                return None
            a_range = vals[sel_a] if sel_a < len(vals) else (0, 0)
            op = s[k] if k < n else ""
            if k < n:
                k += 1
            m2 = _GEN_NUM_START_RE.search(s, k)
            if m2 is None:
                return None
            mm2 = _GEN_NUM_RE.match(s, m2.start())
            if mm2 is None or mm2.group(0).startswith("-"):
                return None
            ib = int(mm2.group(0))
            if ib > 3:
                return None
            k = mm2.end()
            sel_b = sel_list[ib] if ib < len(sel_list) else 0xFFFF
            if sel_b >= 2:
                return None
            b_range = vals[sel_b] if sel_b < len(vals) else (0, 0)
            value = _gen_range_op(a_range, b_range, op)
            close_p = s.find(")", k)
            if close_p < 0:
                k = n
            else:
                k = close_p + 1
        else:
            m1 = _GEN_NUM_START_RE.search(s, k)
            if m1 is None:
                return None
            mm1 = _GEN_NUM_RE.match(s, m1.start())
            if mm1 is None or mm1.group(0).startswith("-"):
                return None
            idx = int(mm1.group(0))
            if idx > 3:
                return None
            k = mm1.end()
            sel = sel_list[idx] if idx < len(sel_list) else 0xFFFF
            if sel >= 2:
                return None
            value = vals[sel] if sel < len(vals) else (0, 0)
        close = s.find("]", k)
        if close < 0:
            suffix = s[k:]
            k = n
        else:
            suffix = s[k:close]
            k = close + 1
        suffix_out = "％" if ("%" in suffix or "％" in suffix) else ""
        lo, hi = value
        if minus:
            lo, hi = -hi, -lo
        lo, hi = _gen_formula(code, order, lo, hi)
        if lo == hi:
            text = ("+%d" % lo) if (plus and lo > 0) else ("%d" % lo)
        elif plus and lo > 0:
            text = "+%d~%d" % (lo, hi)
        else:
            text = "%d~%d" % (lo, hi)
        out.append(text + suffix_out)
        order += 1
        pos = k
    return _cleanup("".join(out))


# ---------------------------------------------------------------------------
# Unique option templates (2.4 cUniqueData, RSCopy FUN_140285c70)
# ---------------------------------------------------------------------------
_UNI_DIGIT_OR_MINUS_RE = re.compile(r"[0-9-]")
_UNI_NUM_RUN_RE = re.compile(r"[0-9-]+")


def format_template_unique(template: Optional[str], values: Sequence[int], code: int) -> Optional[str]:
    """Emulate the RSCopy 2.4 unique-option comment parser (FUN_140285c70).

    Returns the formatted string, or ``None`` when the client aborts the
    comment (the tooltip then simply omits that unique-option line).

    Rules taken from the client code:

    * find ``[``, then consume an optional ``+`` followed by an optional ``-``
    * parse the value index with an atoi-like helper that **skips any
      characters (including ``]``) until the next digit or ``-``**.  This is
      why ``[drop_level0]`` reads value[0] and ``[inc_or_dec1]`` reads
      value[1]; ``[damage_type]`` has no digit before the end of the template
      and aborts the comment; ``[0.1%]`` reads index 0.
    * index must be 0..7 (negative / larger -> abort)
    * the text up to the next ``]`` is the suffix, but ``FUN_140282b10`` keeps
      only a percent sign (``%`` or ``％`` -> ``％``); other suffix text such as
      ``.1%``'s leading part? no: any ``%`` in the suffix yields ``％``, text
      without ``%`` is dropped
    * print the slot's int32 value (effect code 42 adds 50); a ``+`` marker is
      printed only when the value is >= 1; unused values are never omitted.
    """
    if not template:
        return ""
    out: List[str] = []
    s = template
    n = len(s)
    pos = 0
    while pos < n:
        j = s.find("[", pos)
        if j < 0:
            out.append(s[pos:])
            break
        out.append(s[pos:j])
        k = j + 1
        plus = False
        minus = False
        if k < n and s[k] == "+":
            plus = True
            k += 1
        if k < n and s[k] == "-":
            minus = True
            k += 1
        m = _UNI_DIGIT_OR_MINUS_RE.search(s, k)
        if m is None:
            return None
        run = _UNI_NUM_RUN_RE.match(s, m.start())
        mm = re.match(r"(-?)(\d+)", run.group(0)) if run else None
        if mm is None or mm.group(1) == "-":
            return None
        idx = int(mm.group(2))
        if idx > 7:
            return None
        k = run.end()
        close = s.find("]", k)
        if close < 0:
            suffix = s[k:]
            k = n
        else:
            suffix = s[k:close]
            k = close + 1
        suffix_out = "％" if ("%" in suffix or suffix == "％") else ""
        v = int(values[idx]) if idx < len(values) else 0
        if code == 42:
            v += 50
        if minus:
            v = -v
        if plus and v >= 1:
            out.append("+%d%s" % (v, suffix_out))
        else:
            out.append("%d%s" % (v, suffix_out))
        pos = k
    return _cleanup("".join(out))


# ---------------------------------------------------------------------------
# Prefix templates (RSCopy 2.4 cITEM_PREFIX_MANAGER::getComment, FUN_1402852b0)
# ---------------------------------------------------------------------------
_PREFIX_NUM_START_RE = re.compile(r"[0-9-]")
_PREFIX_NUM_RE = re.compile(r"-?\d+")


def format_template_prefix(
    template: Optional[str],
    pairs: Sequence[Tuple[int, int]],
    scalar: int,
    bases: Sequence[int],
    entry_bytes: Sequence[int],
    code: int = 0,
    range_mode: bool = True,
    stat_names: Optional[Sequence[str]] = None,
) -> Optional[str]:
    """Emulate the RSCopy 2.4 prefix comment formatter (FUN_1402852b0).

    ``pairs`` are the two (min, max) pairs from the prefix definition
    (raw +0x06/+0x08 and +0x0A/+0x0C), ``scalar`` is raw +0x0E.  ``bases`` are
    the per-definition base values (+0x80, +0x82) and ``entry_bytes`` are the
    two per-instance bytes (+2/+3 of the 4-byte prefix entry).  The option list
    in the client calls this via FUN_140286480 with ``range_mode=True`` and a
    synthetic entry whose bytes are the low bytes of raw +0x08 / +0x0C.

    Returns ``None`` when the client aborts comment generation (placeholder
    index outside 0..2 or no parsable index).

    Client quirks reproduced here:

    * placeholder index is parsed atoi-style: after an optional ``+`` and an
      optional ``-``, any characters (even ``]``) are skipped until a digit or
      ``-``; a negative index / an index > 2 aborts the comment
    * ``[0]`` / ``[1]`` use the two (min, max) pairs plus ``bases[idx]``;
      ``[2]`` uses the scalar (+0x0E)
    * type code 0x2A adds 50 to base[0]; 0x159 adds 200 to base[0]
    * type 0x433: placeholder ``[1]`` uses pair 1's minimum (+0x0A) as value
    * in range mode the range values are ``pair.min + base`` .. ``pair.max + base``
      (the per-instance bytes and a ``-`` flag are not applied to the range),
      but the ``+`` sign is emitted when the single-mode value is positive
    * type 0x433/0x434 in single mode: the first placeholder with a value
      0..6 is rendered as a stat name (``stat_names``)
    * the suffix up to ``]`` keeps only a percent sign (``%`` / ``％`` ->
      full-width ``％``, the client's lang != 0 path used by FUN_140286480)
    """
    if not template:
        return None
    vals = [(_signed16(lo), _signed16(hi)) for lo, hi in pairs]
    base = [_signed16(b) for b in bases]
    if code == 0x2A:
        if base:
            base[0] += 50
    elif code == 0x159:
        if base:
            base[0] += 200
    scalar = _signed16(scalar)
    out: List[str] = []
    s = template
    n = len(s)
    pos = 0
    ph_index = 0
    while pos < n:
        j = s.find("[", pos)
        if j < 0:
            out.append(s[pos:])
            break
        if j > pos:
            out.append(s[pos:j])
        k = j + 1
        plus = False
        minus = False
        if k < n and s[k] == "+":
            plus = True
            k += 1
        if k < n and s[k] == "-":
            minus = True
            k += 1
        m = _PREFIX_NUM_START_RE.search(s, k)
        if m is None:
            return None
        mm = _PREFIX_NUM_RE.match(s, m.start())
        if mm is None or mm.group(0).startswith("-"):
            return None
        idx = int(mm.group(0))
        if idx > 2:
            return None
        k = mm.end()
        close = s.find("]", k)
        if close < 0:
            suffix = s[k:]
            k = n
        else:
            suffix = s[k:close]
            k = close + 1
        suffix_out = "％" if ("%" in suffix or "％" in suffix) else ""
        if idx == 2:
            v = scalar
            u6 = -v if minus else v
            is_range = False
        else:
            b = base[idx] if idx < len(base) else 0
            lo, hi = vals[idx] if idx < len(vals) else (0, 0)
            if code == 0x433 and idx == 1:
                v = lo
            else:
                eb = entry_bytes[idx] if idx < len(entry_bytes) else 0
                v = int(eb) + b
            u6 = -v if minus else v
            is_range = range_mode
        if not is_range:
            if plus and u6 > 0:
                out.append("+%d%s" % (u6, suffix_out))
            elif (code in (0x433, 0x434) and ph_index == 0 and stat_names
                  and 0 <= u6 < len(stat_names)):
                out.append(stat_names[u6])
            else:
                out.append("%d%s" % (u6, suffix_out))
        else:
            b = base[idx] if idx < len(base) else 0
            lo, hi = vals[idx] if idx < len(vals) else (0, 0)
            lo_v = lo + b
            hi_v = hi + b
            if plus and u6 > 0:
                out.append("+%d~+%d%s" % (lo_v, hi_v, suffix_out))
            else:
                out.append("%d~%d%s" % (lo_v, hi_v, suffix_out))
        ph_index += 1
        pos = k
    return _cleanup("".join(out))


def format_range_pair(a: int, b: int) -> Optional[str]:
    """Return ``a`` or ``a~b`` for a min/max pair, None when unused."""
    ok_a = a not in (0, 0xFFFF)
    ok_b = b not in (0, 0xFFFF)
    if not ok_a and not ok_b:
        return None
    if ok_a and ok_b:
        if a == b:
            return str(a)
        return "%d~%d" % (min(a, b), max(a, b))
    return str(a if ok_a else b)

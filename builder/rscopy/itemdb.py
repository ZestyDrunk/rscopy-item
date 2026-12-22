# -*- coding: utf-8 -*-
"""Native ``rs item data`` binary parser (RSCopy 2.4 / KR 1212-byte records).

The rebuilt native binary layout (plaintext)::

    0x00   char[12]  "rs item data"
    0x40   u32       hdr_val (XOR key seed)
    0x48   u32       v48  (record base = v48 + 0x4C)
    0x4C   u32       record count (30004)
    0x50   u32       record size (1212)
    0x54   ...       header/tables up to v48 + 0x4C
    base   records:  [record (record_size bytes)][u32 data_len][data_len bytes] * count
    tail   prefix grid (stride/count + count*stride), then the table chain parsed
           by 2019build ``common/common/ItemDatTail.cpp``:
           nested array, container (0xABC123EF), [0x44] x2, [0xA8], [0xF8C],
           [0xD2], [0x538], trailer (0xDB0 bytes)
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

ITEM_RECORD_SIZE = 1212
TAIL_TRAILER_SIZE = 0xDB0
F8C_MARKERS = (0x462, 0x4B4, 0x506, 0x558, 0x5AA, 0x5FC, 0x64E, 0x6A0, 0x6F2, 0x744)


class ItemDbError(Exception):
    pass


def u16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<H", buf, off)[0]


def i16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<h", buf, off)[0]


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def i32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<i", buf, off)[0]


@dataclass
class ItemRecord:
    slot: int              # index in the 30,004 slot table
    serial: int            # signed int32 at +0 (-1 = unused slot)
    raw: bytes             # 1212-byte record
    data: bytes            # trailing data block ([len][data]) - description placeholder
    offset: int            # absolute offset in the native binary

    def u16(self, off: int) -> int:
        return u16(self.raw, off)

    def i32(self, off: int) -> int:
        return i32(self.raw, off)


@dataclass
class PrefixRecord:
    index: int             # 0..971 (also u16 at +0)
    raw: bytes             # 144 bytes
    name1_raw: bytes       # 20-byte name1 field (legacy position +0x10)
    name2_raw: bytes       # 20-byte name2 field (legacy position +0x24)

    def u16(self, off: int) -> int:
        return u16(self.raw, off)

    @property
    def serial(self) -> int:
        return u16(self.raw, 0)

    @property
    def code(self) -> int:
        return u16(self.raw, 2)

    @property
    def type_id(self) -> int:
        return u16(self.raw, 4)

    @property
    def u6(self) -> int:
        return u16(self.raw, 6)

    @property
    def u8(self) -> int:
        return u16(self.raw, 8)

    def placeholder_name1(self) -> bytes:
        # In the rebuilt native binary the pack 74 span sits at +0x12 (20 bytes).
        return self.raw[0x12:0x26].split(b"\x00")[0]

    def placeholder_name2(self) -> bytes:
        return self.raw[0x26:0x3A].split(b"\x00")[0]


@dataclass
class TailInfo:
    tail_pos: int
    prefix_stride: int
    prefix_count: int
    nested_pos: int
    nested_size: int
    container_pos: int
    container_size: int
    custom_pos: int          # [0x44] #1 (premium / custom items, LLT pack 69)
    custom_count: int
    template2_pos: int       # [0x44] #2 (LLT pack 65/65536?)
    template2_count: int
    a8_pos: int
    a8_count: int
    f8c_pos: int             # variable records (LLT pack 70/71)
    f8c_count: int
    d2_pos: int              # piece items (LLT pack 65537/179)
    d2_count: int
    set_pos: int             # item sets (0x538, LLT pack 72/73)
    set_count: int
    trailer_pos: int
    trailer_size: int


@dataclass
class ItemDb:
    native: bytes
    v48: int
    record_count: int
    record_size: int
    records: List[ItemRecord]
    tail: TailInfo
    tail_bytes: bytes
    prefixes: List[PrefixRecord]
    extra: Dict[str, object] = field(default_factory=dict)

    def real_items(self) -> List[ItemRecord]:
        """Records that hold real items (serial >= 0)."""
        return [r for r in self.records if r.serial >= 0]


def _walk_tail(native: bytes, tail_pos: int, prefix_stride: int, prefix_count: int, log=None) -> TailInfo:
    size = len(native)
    iSize = size - tail_pos
    buf = native  # absolute reads via helper

    def R32(pos: int) -> int:
        return struct.unpack_from("<I", native, tail_pos + pos)[0]

    def R16(pos: int) -> int:
        return struct.unpack_from("<H", native, tail_pos + pos)[0]

    iPos = 8 + prefix_count * prefix_stride
    # nested array
    nested_pos_rel = iPos
    if iPos + 0x10 > iSize:
        raise ItemDbError("tail: nested array header out of range")
    base2 = R32(iPos)
    groups = R32(iPos + 4)
    base_len = R32(iPos + 8)
    stride = R32(iPos + 0x0C)
    if base2 < 1 or groups < 1 or groups > 0x1000 or stride < 1 or stride > 0x10000 or base_len < 1 or base_len > 0x10000:
        raise ItemDbError("tail: nested array header invalid: %d %d %d %d" % (base2, groups, base_len, stride))
    iRel = base2 + 4
    for _ in range(groups):
        if iPos + iRel + 0x10 > iSize:
            raise ItemDbError("tail: nested group out of range")
        iRel += (R32(iPos + iRel + 4) + R32(iPos + iRel + 0x0C) + R32(iPos + iRel + 8)) * stride + base_len
        if iRel < 0 or iPos + iRel > iSize:
            raise ItemDbError("tail: nested group size overflow")
    nested_size = iRel
    iPos += iRel

    # container
    container_rel = iPos
    if iPos + 0x20 > iSize or R32(iPos) != 0xABC123EF or R32(iPos + 4) != 0:
        raise ItemDbError("tail: container signature missing at %d" % iPos)
    hdr_len = R32(iPos + 8)
    c_groups = R32(iPos + 0x10)
    c_stride = R32(iPos + 0x14)
    c_base = R32(iPos + 0x18)
    c_mult = R32(iPos + 0x1C)
    if hdr_len < 0x10 or hdr_len > 0x100000 or c_groups < 1 or c_groups > 0x1000 or c_stride < 1 or c_stride > 0x10000 or c_base < 2 or c_mult < 1:
        raise ItemDbError("tail: container header invalid")
    group0 = iPos + 0x10 + hdr_len
    cur = group0
    if group0 >= iSize:
        raise ItemDbError("tail: container groups beyond tail")
    for _ in range(c_groups):
        if cur + 0x1A > iSize:
            raise ItemDbError("tail: container group out of range")
        subs = R16(cur + 0x18)
        end = cur + c_stride
        for _j in range(subs):
            if end + 2 > iSize:
                raise ItemDbError("tail: container sub out of range")
            end += R16(end) * c_mult + c_base
            if end < cur or end > iSize:
                raise ItemDbError("tail: container sub overflow")
        cur = end
    if cur <= group0:
        raise ItemDbError("tail: container walk did not advance")
    container_size = cur - iPos
    iPos = cur

    # [0x44] #1 / #2
    def table_fixed(tag: int, rec_size: int) -> Tuple[int, int]:
        nonlocal iPos
        if iPos + 8 > iSize or R32(iPos) != tag:
            raise ItemDbError("tail: table tag 0x%X missing at %d (found 0x%X)" % (tag, iPos, R32(iPos) if iPos + 4 <= iSize else -1))
        cnt = R32(iPos + 4)
        if cnt < 1 or cnt > 10000 or iPos + 8 + cnt * rec_size > iSize:
            raise ItemDbError("tail: table 0x%X count invalid (%d)" % (tag, cnt))
        pos = iPos
        iPos += 8 + cnt * rec_size
        return pos, cnt

    custom_rel, custom_count = table_fixed(0x44, 0x44)
    template2_rel, template2_count = table_fixed(0x44, 0x44)
    a8_rel, a8_count = table_fixed(0xA8, 0xA8)

    # [0xF8C] variable records
    f8c_rel = iPos
    if iPos + 8 > iSize or R32(iPos) != 0xF8C:
        raise ItemDbError("tail: [0xF8C] tag missing at %d" % iPos)
    f8c_count = R32(iPos + 4)
    if f8c_count < 1 or f8c_count > 0x1000:
        raise ItemDbError("tail: [0xF8C] count invalid (%d)" % f8c_count)
    base = iPos + 8
    for k in range(f8c_count):
        if base + 0xF8C > iSize:
            raise ItemDbError("tail: [0xF8C] record %d out of range" % k)
        iLen = R16(base + 0xF8A)
        end = base + 0xF8C + iLen
        for m in range(10):
            if base + F8C_MARKERS[m] + 2 > iSize:
                raise ItemDbError("tail: [0xF8C] marker out of range")
            if R16(base + F8C_MARKERS[m]) != 0xFFFF:
                if m == 0:
                    if base + iLen + 0xF8E > iSize:
                        raise ItemDbError("tail: [0xF8C] marker0 out of range")
                    end = base + iLen + 0xF8E + R16(base + iLen + 0xF8C)
                else:
                    if end + 2 > iSize:
                        raise ItemDbError("tail: [0xF8C] marker chain out of range")
                    end += 2 + R16(end)
        if end < base or end > iSize:
            raise ItemDbError("tail: [0xF8C] record length invalid")
        base = end
    iPos = base

    d2_rel, d2_count = table_fixed(0xD2, 0xD2)
    set_rel, set_count = table_fixed(0x538, 0x538)
    trailer_pos = tail_pos + iPos
    trailer_size = size - trailer_pos
    if trailer_size != TAIL_TRAILER_SIZE:
        raise ItemDbError("tail: trailer size %d != 0xDB0 (walk ended at rel %d)" % (trailer_size, iPos))

    return TailInfo(
        tail_pos=tail_pos,
        prefix_stride=prefix_stride,
        prefix_count=prefix_count,
        nested_pos=tail_pos + nested_pos_rel,
        nested_size=nested_size,
        container_pos=tail_pos + container_rel,
        container_size=container_size,
        custom_pos=tail_pos + custom_rel,
        custom_count=custom_count,
        template2_pos=tail_pos + template2_rel,
        template2_count=template2_count,
        a8_pos=tail_pos + a8_rel,
        a8_count=a8_count,
        f8c_pos=tail_pos + f8c_rel,
        f8c_count=f8c_count,
        d2_pos=tail_pos + d2_rel,
        d2_count=d2_count,
        set_pos=tail_pos + set_rel,
        set_count=set_count,
        trailer_pos=trailer_pos,
        trailer_size=trailer_size,
    )


def parse_native(native: bytes) -> ItemDb:
    if len(native) < 0x60:
        raise ItemDbError("native binary too small")
    if native[:12] != b"rs item data" or native[12] != 0:
        raise ItemDbError("native binary does not start with 'rs item data'")
    v48 = u32(native, 0x48)
    count = u32(native, 0x4C)
    rec_size = u32(native, 0x50)
    if count < 1 or count > 0xFFFF:
        raise ItemDbError("record count invalid: %d" % count)
    if rec_size < 0x10 or rec_size > 0x1000:
        raise ItemDbError("record size invalid: %d" % rec_size)
    base = v48 + 0x4C
    if base + count * (rec_size + 4) > len(native):
        raise ItemDbError("records exceed native binary")
    records: List[ItemRecord] = []
    cur = base
    for slot in range(count):
        raw = native[cur:cur + rec_size]
        dlen = i32(native, cur + rec_size)
        if dlen < 0 or cur + rec_size + 4 + dlen > len(native):
            raise ItemDbError("record %d data length invalid (%d)" % (slot, dlen))
        data = native[cur + rec_size + 4:cur + rec_size + 4 + dlen]
        records.append(ItemRecord(slot=slot, serial=i32(raw, 0), raw=raw, data=data, offset=cur))
        cur += rec_size + 4 + dlen
    tail_pos = cur

    # tail prefix grid
    if tail_pos + 8 > len(native):
        raise ItemDbError("tail missing")
    prefix_stride = u32(native, tail_pos)
    prefix_count = u32(native, tail_pos + 4)
    if prefix_stride < 0x38 or prefix_stride > 0x1000 or prefix_count < 1 or prefix_count > 0x10000:
        raise ItemDbError("prefix grid header invalid (%d/%d)" % (prefix_stride, prefix_count))
    tail = _walk_tail(native, tail_pos, prefix_stride, prefix_count)
    prefix_bytes = native[tail_pos + 8:tail_pos + 8 + prefix_stride * prefix_count]
    prefixes: List[PrefixRecord] = []
    for i in range(prefix_count):
        raw = prefix_bytes[i * prefix_stride:(i + 1) * prefix_stride]
        prefixes.append(PrefixRecord(index=i, raw=raw, name1_raw=raw[0x10:0x24], name2_raw=raw[0x24:0x38]))
    return ItemDb(
        native=native,
        v48=v48,
        record_count=count,
        record_size=rec_size,
        records=records,
        tail=tail,
        tail_bytes=native[tail_pos:],
        prefixes=prefixes,
    )


def probe_tail(native: bytes) -> str:
    """Debug helper: print tail table summary."""
    db = parse_native(native)
    t = db.tail
    return (f"tail@{t.tail_pos} prefix={t.prefix_stride}x{t.prefix_count} nested={t.nested_size} container={t.container_size} "
            f"custom={t.custom_count} tmpl2={t.template2_count} a8={t.a8_count} f8c={t.f8c_count} d2={t.d2_count} set={t.set_count} trailer={t.trailer_size}")

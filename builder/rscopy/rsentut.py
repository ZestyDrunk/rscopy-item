# -*- coding: utf-8 -*-
"""RSCopy 2.4 ``item_utf8.dat`` (RSENTUT1) reader.

RSENTUT1 is a text-extracted wrapper around the legacy ``rs item data``
item database.  Layout (little endian)::

    0x00  char[8]  "RSENTUT1"
    0x08  u32      version (=1)
    0x0C  u32      kind (3 = Item, 2 = ?, 1 = Job)
    0x10  u32      870 (format/version tag)
    0x14  u32      total size of the rebuilt native binary
    0x18  u32      record slot count (30004 for items)
    0x1C  u32      text entry count
    0x20  u32      payload length
    0x24  u32      text table offset (0x40 + payload length)
    0x28  u32      legacy code page (949 = CP949)
    0x2C  u32      0
    0x30  u32      file size
    0x34  u32      65001 (UTF-8)
    0x38  u32      0
    0x3C  u32      CRC32 of the whole file with this field zeroed
    0x40  payload  native "rs item data" template (text spans removed)
    ...   text entries

Each text entry::

    u32 pack, u32 id, u32 sub, u32 offset, u32 size    (span position in the
                                                        rebuilt native binary)
    str s1, str s2, str s3, str s4                     (u32 length + bytes each)

The rebuilt native binary is the payload with a ``size``-byte placeholder
field (``R<pack>_<id>_<sub>`` padded with NUL) inserted at every entry's
``offset``.  The result is the legacy 1212-byte-record ``rs item data``
binary (plaintext; the client XORs it before handing it to the legacy
parser).
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

MAGIC = b"RSENTUT1"
KIND_JOB = 1
KIND_ENTITY = 2
KIND_ITEM = 3
CODEPAGE_UTF8 = 65001


class RsentutError(Exception):
    pass


@dataclass
class RsentutHeader:
    version: int
    kind: int
    format_tag: int
    native_size: int
    slot_count: int
    text_count: int
    payload_len: int
    text_offset: int
    codepage: int
    reserved_2c: int
    file_size: int
    utf8_codepage: int
    reserved_38: int
    checksum: int


@dataclass
class TextEntry:
    pack: int
    id: int
    sub: int
    offset: int
    size: int
    s1: bytes
    s2: bytes
    s3: bytes
    s4: bytes

    @property
    def key(self) -> Tuple[int, int, int]:
        return (self.pack, self.id, self.sub)

    def s1_text(self) -> str:
        return self.s1.decode("utf-8", errors="replace")

    def placeholder(self) -> bytes:
        return b"R%d_%d_%d" % (self.pack, self.id, self.sub)


@dataclass
class RsentutFile:
    header: RsentutHeader
    payload: bytes
    entries: List[TextEntry]
    raw: bytes = field(repr=False, default=b"")
    _text_map: Optional[Dict[Tuple[int, int, int], TextEntry]] = field(default=None, repr=False)

    def text_map(self) -> Dict[Tuple[int, int, int], TextEntry]:
        if self._text_map is None:
            self._text_map = {e.key: e for e in self.entries}
        return self._text_map

    def packs(self) -> Dict[int, List[TextEntry]]:
        out: Dict[int, List[TextEntry]] = {}
        for e in self.entries:
            out.setdefault(e.pack, []).append(e)
        return out


def _compute_checksum(raw: bytes) -> int:
    """CRC32 with the checksum field (0x3C..0x3F) treated as zero."""
    if len(raw) < 0x40:
        raise RsentutError("file too short for RSENTUT1 header")
    view = bytearray(raw[:0x40])
    view[0x3C:0x40] = b"\x00\x00\x00\x00"
    crc = zlib.crc32(bytes(view)) & 0xFFFFFFFF
    if len(raw) > 0x40:
        crc = zlib.crc32(raw[0x40:], crc) & 0xFFFFFFFF
    return crc


def parse_header(raw: bytes) -> RsentutHeader:
    if len(raw) < 0x40:
        raise RsentutError("file too short for RSENTUT1 header")
    if raw[:8] != MAGIC:
        raise RsentutError("not a RSENTUT1 file (magic=%r)" % raw[:8])
    vals = struct.unpack_from("<14I", raw, 8)
    hdr = RsentutHeader(*vals)
    if hdr.version != 1:
        raise RsentutError("unsupported RSENTUT1 version %d" % hdr.version)
    if hdr.format_tag != 0x366:
        raise RsentutError("unexpected format tag 0x%x" % hdr.format_tag)
    if hdr.reserved_2c != 0 or hdr.reserved_38 != 0:
        raise RsentutError("reserved header fields are not zero")
    if hdr.file_size != len(raw):
        raise RsentutError("file size mismatch: header=%d actual=%d" % (hdr.file_size, len(raw)))
    if hdr.utf8_codepage != CODEPAGE_UTF8:
        raise RsentutError("unexpected codepage field %d" % hdr.utf8_codepage)
    if hdr.text_offset != 0x40 + hdr.payload_len:
        raise RsentutError("text table offset does not follow the payload")
    if 0x40 + hdr.payload_len > len(raw):
        raise RsentutError("payload exceeds file size")
    calc = _compute_checksum(raw)
    if calc != hdr.checksum:
        raise RsentutError("checksum mismatch: header=0x%08x calc=0x%08x" % (hdr.checksum, calc))
    return hdr


def parse_bytes(raw: bytes) -> RsentutFile:
    hdr = parse_header(raw)
    payload = raw[0x40:0x40 + hdr.payload_len]
    pos = hdr.text_offset
    end = len(raw)
    entries: List[TextEntry] = []
    for i in range(hdr.text_count):
        if pos + 20 > end:
            raise RsentutError("truncated text entry header at #%d" % i)
        pack, tid, sub, off, size = struct.unpack_from("<5I", raw, pos)
        pos += 20
        strs: List[bytes] = []
        for _ in range(4):
            if pos + 4 > end:
                raise RsentutError("truncated text entry string length at #%d" % i)
            ln = struct.unpack_from("<I", raw, pos)[0]
            pos += 4
            if ln > end - pos:
                raise RsentutError("truncated text entry string at #%d" % i)
            strs.append(raw[pos:pos + ln])
            pos += ln
        entries.append(TextEntry(pack, tid, sub, off, size, strs[0], strs[1], strs[2], strs[3]))
    if pos != end:
        raise RsentutError("text table does not end at EOF (pos=%d size=%d)" % (pos, end))
    return RsentutFile(header=hdr, payload=payload, entries=entries, raw=raw)


def load(path: str) -> RsentutFile:
    with open(path, "rb") as f:
        raw = f.read()
    return parse_bytes(raw)


def build_native_placeholder(rs: RsentutFile) -> bytes:
    """Rebuild the plaintext native ``rs item data`` binary (placeholders kept)."""
    entries = sorted(rs.entries, key=lambda e: e.offset)
    out = bytearray()
    ppos = 0
    opos = 0
    payload = rs.payload
    for e in entries:
        if e.offset < opos:
            raise RsentutError("overlapping text spans at offset %d" % e.offset)
        delta = e.offset - opos
        if ppos + delta > len(payload):
            raise RsentutError("span offset beyond payload")
        out += payload[ppos:ppos + delta]
        ppos += delta
        opos += delta
        ph = e.placeholder()
        out += ph[:e.size].ljust(e.size, b"\x00")
        opos += e.size
    out += payload[ppos:]
    if len(out) != rs.header.native_size:
        raise RsentutError("native size mismatch: built=%d header=%d" % (len(out), rs.header.native_size))
    return bytes(out)


if __name__ == "__main__":
    import sys
    f = load(sys.argv[1])
    print(f.header)
    print("entries:", len(f.entries), "packs:", {k: len(v) for k, v in sorted(f.packs().items())})
    n = build_native_placeholder(f)
    print("native size:", len(n))

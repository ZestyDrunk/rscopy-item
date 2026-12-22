# -*- coding: utf-8 -*-
"""Reader for RSCopy / JP ``.llt`` localisation containers.

Format (from 2019build ``common/common/LltPackText.cpp`` / ``LltItemName.cpp``)::

    +0x00  u32  signature 0xABC123EF
    +0x08  u32  header size
    +0x0C  u32  seed  ->  key = (abs(seed) % 0x13D) * 0x11 >> 4
    +0x10  u32  group count
    +0x14  u32  element stride
    payload at 0x10 + header size:
        groups: u32 count; count * element (stride bytes):
            u32 pack id, u32 sub count, u32 flag
            flag == 0 : sub count * { u32 sub id, u64 hash, u32 length, length bytes }
            flag != 0 : sub count * { u32 size1, size1 bytes, u32 size2, size2 bytes }
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

LLT_SIGNATURE = 0xABC123EF
PERIOD = 0x146
KEY_T2SIZE = 0x134

# g_aItemDatKeyT1 (326 bytes; RSCopy exe D20 table)
KEY_T1 = bytes.fromhex(
    "de7e6f6f7ebeeeed7df3f97d6fbdf33faf5fbdde7df3ed7ddbbe6fddf6af7ef5f6bdf9f33fd7bdebf6ded7dd777df5db"
    "aff5ebdbbebb7ecfedb7b7b7bbd7b7fcbbbbde3fbe7edeedf5b7f3beeeddb7dbf6bebbf3ddee5fe7bde73fdeebbdee5f"
    "ddfccf7edd5f3fbbdb9fafbb7dee6fdbed6f3fd77ef3bef57bdef9dbdbf5bdf96f77b7f97b77bef6b73ff56fcfedf97b"
    "bb6f5ff9bbeebbbe7e5ff57deed7d77edeedf6befacfbef5f6ebcffc77de9fedcfb7beaff97bbeafde6ff56f7eddde5f"
    "e777bef6dd77af7bbb77eb7efaf5f3f57bb7faeb5fcffc9fdde7d7e7eefabeeebee7bdedbd7eafb7ed77f6d75febbdd7"
    "5febcff39f6f77fcf35f7db7bb6f7dd7fae77debbdbd7bbbcf7efa3f3fedddfcd7bdbdfcdbfa9ff95fbdafd777bbebe7"
    "de5fdb3ff55fd73fdedddef5de7deb7daff3cfe73fcff3bdfcf577be3f77e7facfb7bddbf3cf00000000000000000000"
)

# g_aItemDatKeyT2 (308 bytes; RSCopy exe E70 table)
KEY_T2 = bytes.fromhex(
    "dbafbdbbeedd7e7e7e7de7cfbee77bcf7efaf3f6dbb7fa77eb5f3f9fbbf9ebb7f36ffce7cf7bedd7eb3f7bdbe7f5b7e7"
    "db3ff3dbeddbf9fcebebd7f9bbfcaffabbbedeee775f7b6fdbcf5fcfeddeebe7bbf5f67dde7df5deeb7d6fdee7edf5eb"
    "d7f67d77eb776f776f7b5febf5ddf9ebebbe7d7bb77bfce7fc5f7dbdf9dee7bb3fbb9fddfa5fe7faee7ee7b7dbf67eeb"
    "aff9afafbdafebcfbe77f6f97eddafe7afbefae7f5dd9f5febf6e7f3fabbf5f3beed3fbed7ddedd777f9f9eb6fbdbdbd"
    "f57dddcfddeebd9fcf3f77beb7f3bb9fbbeeb7ebf6d7f33f5fbb3febeee76fbdbe7e7dd77dddfcf9bddbf6b77de7bbee"
    "fcafbd3fbdebd777f3af7efcbe5fbbebfcb7eecf7edefa7b9feb9fbedeeedede7ee7f3d7faebddf67dcffcd7db9f7ddb"
    "cffcfabe7eee6f3ff3af7beeb7dbf3ddbeebbdbd"
)


class LltError(Exception):
    pass


@dataclass
class LltEntry:
    pack: int
    id: int
    data: bytes
    hash: int = 0

    def text(self, encoding: str = "utf-8") -> str:
        """Decode the text (strips trailing NULs)."""
        b = self.data.rstrip(b"\x00")
        return b.decode(encoding, errors="replace")


@dataclass
class LltFile:
    groups: int
    stride: int
    seed: int
    key_shift: int
    packs: Dict[int, List[LltEntry]] = field(default_factory=dict)
    packs_with_flag: int = 0

    def get(self, pack: int) -> List[LltEntry]:
        return self.packs.get(pack, [])

    def text_map(self, pack: int, encoding: str = "utf-8") -> Dict[int, str]:
        out: Dict[int, str] = {}
        for e in self.packs.get(pack, []):
            if e.id not in out:
                out[e.id] = e.text(encoding)
        return out


def _key_shift(seed: int) -> int:
    s = seed if seed < 0x80000000 else seed - 0x100000000
    if s < 0:
        s = -s
    return ((s % 0x13D) * 0x11) >> 4


def decrypt(buf: bytearray, key_shift: int) -> None:
    """In-place decrypt buf[0x10:] (same XOR tables as the item DB)."""
    k = 0
    for i in range(0x10, len(buf)):
        buf[i] ^= (KEY_T1[(k + key_shift + 0x71) % PERIOD] + KEY_T2[(k + 0x5F) % KEY_T2SIZE]) & 0xFF
        k = 0 if k == 0x145 else k + 1


def parse_bytes(raw: bytes, encoding: str = "utf-8") -> LltFile:
    if len(raw) < 0x18:
        raise LltError("LLT file too short")
    sig, _unk, hdr_size, seed, groups, stride = struct.unpack_from("<6I", raw, 0)
    if sig != LLT_SIGNATURE:
        raise LltError("not an LLT container (signature=0x%08x)" % sig)
    if hdr_size > 0x10000 or stride < 0x0C or stride > 0x100 or groups > 0x100000:
        raise LltError("invalid LLT header")
    buf = bytearray(raw)
    shift = _key_shift(seed)
    if shift:
        decrypt(buf, shift)
    llt = LltFile(groups=groups, stride=stride, seed=seed, key_shift=shift)
    pos = 0x10 + hdr_size
    end = len(buf)
    for g in range(groups):
        if pos + 4 > end:
            raise LltError("truncated group header at group %d" % g)
        cnt = struct.unpack_from("<I", buf, pos)[0]
        pos += 4
        if cnt > 0x100000:
            raise LltError("group %d count too large" % g)
        for _ in range(cnt):
            if pos + stride > end:
                raise LltError("truncated pack element at group %d" % g)
            pack_id, sub_count, flag = struct.unpack_from("<3I", buf, pos)
            q = pos + stride
            if flag == 0:
                lst = llt.packs.setdefault(pack_id, [])
                for _j in range(sub_count):
                    if q + 16 > end:
                        raise LltError("truncated sub entry")
                    sub_id, h8, ln = struct.unpack_from("<IQI", buf, q)
                    q += 16
                    if ln > end - q:
                        raise LltError("truncated sub text")
                    lst.append(LltEntry(pack_id, sub_id, bytes(buf[q:q + ln]), h8))
                    q += ln
            else:
                llt.packs_with_flag += 1
                for _j in range(sub_count):
                    if q + 4 > end:
                        raise LltError("truncated alt sub entry")
                    s1 = struct.unpack_from("<I", buf, q)[0]
                    q += 4 + s1
                    if q + 4 > end:
                        raise LltError("truncated alt sub entry (2)")
                    s2 = struct.unpack_from("<I", buf, q)[0]
                    q += 4 + s2
            pos = q
    return llt


def load(path: str, encoding: str = "utf-8") -> LltFile:
    with open(path, "rb") as f:
        return parse_bytes(f.read(), encoding)


if __name__ == "__main__":
    import sys
    l = load(sys.argv[1])
    print("groups", l.groups, "stride", l.stride, "packs", len(l.packs), "flagged", l.packs_with_flag)
    for pid in sorted(l.packs):
        arr = l.packs[pid]
        print(pid, len(arr), arr[0].text()[:30] if arr else "")

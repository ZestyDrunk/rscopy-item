# -*- coding: utf-8 -*-
"""SMI image bank reader (RSCopy ``data/Misc/iconItem.smi``) and sprite sheet / tile builder.

Format (see RS_Viewer ``formats/smi.js`` / 2019build ``cSMI::load``)::

    0x00  60 bytes  header (CP949 text, e.g. "이미지 데이터")
    0x3C  i32       bpp (8 or 16; anything else is treated as 16)
    0x40  i32       image count
    0x44  i32       offsets[count + 1]
    data            images (offsets are in WORD units for 16bpp, BYTE units for 8bpp)
        16bpp: u16 w, u16 h, w*h pixels RGB555 (+ optional 32 byte source name)
        8bpp : u16 w, u16 h, w*h palette indices (+ 512 byte RGB565 palette at the end)

Pixel value 0 is treated as transparent (the client blits 16bpp images with a
colour key on black).
"""
from __future__ import annotations

import os
import struct
from dataclasses import dataclass
from typing import List, Optional, Tuple


class SmiError(Exception):
    pass


@dataclass
class SmiImage:
    index: int
    width: int
    height: int
    pixels: bytes          # RGBA bytes (width*height*4)
    source_name: str = ""


@dataclass
class SmiFile:
    bpp: int
    count: int
    offsets: List[int]
    data_base: int
    raw: bytes
    palette: Optional[List[Tuple[int, int, int]]] = None

    def image_rect(self, index: int) -> Tuple[int, int, int, int]:
        """Return (width, height, data_offset, block_end)."""
        unit = 2 if self.bpp == 16 else 1
        st = self.data_base + self.offsets[index] * unit
        en = self.data_base + self.offsets[index + 1] * unit
        if st + 4 > len(self.raw):
            raise SmiError("SMI image #%d header out of range" % index)
        w, h = struct.unpack_from("<HH", self.raw, st)
        return w, h, st + 4, en

    def image(self, index: int) -> SmiImage:
        w, h, px_off, block_end = self.image_rect(index)
        unit = 2 if self.bpp == 16 else 1
        need = w * h * unit
        if px_off + need > len(self.raw):
            raise SmiError("SMI image #%d pixel data out of range" % index)
        rgba = bytearray(w * h * 4)
        if self.bpp == 16:
            px = struct.unpack_from("<%dH" % (w * h), self.raw, px_off)
            for i, c in enumerate(px):
                o = i * 4
                if c == 0:
                    continue  # transparent
                r5 = (c >> 10) & 31
                g5 = (c >> 5) & 31
                b5 = c & 31
                rgba[o] = (r5 << 3) | (r5 >> 2)
                rgba[o + 1] = (g5 << 3) | (g5 >> 2)
                rgba[o + 2] = (b5 << 3) | (b5 >> 2)
                rgba[o + 3] = 255
        else:
            pal = self.palette or []
            idxs = self.raw[px_off:px_off + need]
            for i, pi in enumerate(idxs):
                if pi == 0:
                    continue
                o = i * 4
                r, g, b = pal[pi] if pi < len(pal) else (0, 0, 0)
                rgba[o] = r
                rgba[o + 1] = g
                rgba[o + 2] = b
                rgba[o + 3] = 255
        src = b""
        if px_off + need + 4 <= block_end:
            n = min(32, block_end - (px_off + need))
            src = self.raw[px_off + need:px_off + need + n].split(b"\x00")[0]
        try:
            src_name = src.decode("ascii", errors="replace")
        except Exception:
            src_name = ""
        return SmiImage(index=index, width=w, height=h, pixels=bytes(rgba), source_name=src_name)


def parse_bytes(raw: bytes) -> SmiFile:
    if len(raw) < 68:
        raise SmiError("SMI file too short")
    raw_bpp, count = struct.unpack_from("<ii", raw, 60)
    bpp = 8 if raw_bpp == 8 else 16
    if count < 1 or count > 200000:
        raise SmiError("SMI image count invalid (%d)" % count)
    table_end = 68 + (count + 1) * 4
    if table_end > len(raw):
        raise SmiError("SMI offset table out of range")
    offsets = list(struct.unpack_from("<%di" % (count + 1), raw, 68))
    if offsets[0] != 0:
        raise SmiError("SMI offset table invalid")
    unit = 2 if bpp == 16 else 1
    data_base = table_end
    data_size = offsets[-1] * unit
    if data_base + data_size > len(raw):
        raise SmiError("SMI image data out of range")
    palette = None
    if bpp == 8:
        pal_start = data_base + data_size
        if pal_start + 512 > len(raw):
            raise SmiError("SMI 8bpp palette out of range")
        palette = []
        for i in range(256):
            c = struct.unpack_from("<H", raw, pal_start + i * 2)[0]
            r5 = (c >> 10) & 31
            g5 = (c >> 5) & 31
            b5 = c & 31
            palette.append(((r5 << 3) | (r5 >> 2), (g5 << 3) | (g5 >> 2), (b5 << 3) | (b5 >> 2)))
    return SmiFile(bpp=bpp, count=count, offsets=offsets, data_base=data_base, raw=raw, palette=palette)


def load(path: str) -> SmiFile:
    with open(path, "rb") as f:
        return parse_bytes(f.read())


def build_sheet(smi: SmiFile, png_path: str, cols: int = 80, cell: Optional[int] = None) -> dict:
    """Pack all images into one PNG grid (row-major).  Requires Pillow.

    Returns a dict with the sheet metadata (cols, rows, size, count, url).
    All images are expected to share the same square size (34x34 for iconItem.smi).
    """
    from PIL import Image

    if smi.count < 1:
        raise SmiError("SMI has no images")
    w0, h0, _, _ = smi.image_rect(0)
    size = cell or max(w0, h0)
    rows = (smi.count + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * size, rows * size), (0, 0, 0, 0))
    for i in range(smi.count):
        im = smi.image(i)
        tile = Image.frombuffer("RGBA", (im.width, im.height), im.pixels, "raw", "RGBA", 0, 1)
        if im.width != size or im.height != size:
            canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            canvas.alpha_composite(tile, (0, 0))
            tile = canvas
        sheet.paste(tile, ((i % cols) * size, (i // cols) * size))
    sheet.save(png_path, "PNG", optimize=True)
    return {"cols": cols, "rows": rows, "size": size, "count": smi.count, "url": "assets/" + png_path.replace("\\", "/").split("/")[-1]}


def build_tiles(smi: SmiFile, out_dir: str, cols: int = 80, tile: int = 16, cell: Optional[int] = None) -> dict:
    """Pack all images into ``tile`` x ``tile`` icon PNGs (row-major grid).

    One 2720x2278 sheet costs ~135 ms to decode even when a page only shows
    a handful of icons.  Splitting the same pixels into small tile PNGs lets
    the browser decode only the tiles referenced by visible icons (the URL
    template is ``url`` with ``{x}``/``{y}`` tile coordinates).
    """
    from PIL import Image

    if smi.count < 1:
        raise SmiError("SMI has no images")
    w0, h0, _, _ = smi.image_rect(0)
    size = cell or max(w0, h0)
    rows = (smi.count + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * size, rows * size), (0, 0, 0, 0))
    for i in range(smi.count):
        im = smi.image(i)
        tile_im = Image.frombuffer("RGBA", (im.width, im.height), im.pixels, "raw", "RGBA", 0, 1)
        if im.width != size or im.height != size:
            canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            canvas.alpha_composite(tile_im, (0, 0))
            tile_im = canvas
        sheet.paste(tile_im, ((i % cols) * size, (i // cols) * size))
    os.makedirs(out_dir, exist_ok=True)
    tile_cols = (cols + tile - 1) // tile
    tile_rows = (rows + tile - 1) // tile
    tw_px, th_px = tile * size, tile * size
    for tc in range(tile_cols):
        for tr in range(tile_rows):
            x0, y0 = tc * tw_px, tr * th_px
            x1, y1 = min(x0 + tw_px, cols * size), min(y0 + th_px, rows * size)
            sheet.crop((x0, y0, x1, y1)).save(
                os.path.join(out_dir, "tile-%d-%d.png" % (tc, tr)), "PNG", optimize=True
            )
    return {
        "cols": cols, "rows": rows, "size": size, "count": smi.count,
        "tile": tile, "tileCols": tile_cols, "tileRows": tile_rows,
        "url": "assets/item-icons/tile-{x}-{y}.png",
    }

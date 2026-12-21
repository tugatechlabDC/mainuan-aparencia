"""Preview pictures made in pure Python (no Qt): cursor themes are Xcursor binaries that QML cannot
load, so a few of their cursors are decoded and written as one small PNG per theme (cached)."""
from __future__ import annotations

import hashlib
import os
import struct
import zlib
from pathlib import Path
from typing import Optional

XCURSOR_MAGIC = b"Xcur"
IMAGE_CHUNK = 0xFFFD0002
# (names tried in order) for the cursors shown in the preview, as System Settings does.
CURSOR_SAMPLES = (("left_ptr", "default", "arrow"), ("pointer", "hand2", "hand1", "hand"),
                  ("text", "xterm", "ibeam"), ("wait", "watch", "progress", "left_ptr_watch"),
                  ("crosshair", "cross"), ("all-scroll", "fleur", "size_all", "move"))
CELL = 48
WANTED_SIZE = 32
MAX_FILE_BYTES = 64 * 1024 * 1024


def write_png(path: Path, width: int, height: int, rgba: bytes) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + rgba[y * width * 4:(y + 1) * width * 4] for y in range(height))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(png)
    os.replace(tmp, path)


def read_xcursor(path: Path, wanted: int = WANTED_SIZE) -> Optional[tuple[int, int, int, int, bytes]]:
    """(width, height, xhot, yhot, RGBA bytes) of the image whose nominal size is closest to `wanted`."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        with open(path, "rb") as f:
            head = f.read(16)
            if len(head) < 16 or head[:4] != XCURSOR_MAGIC:
                return None
            _, _, _, ntoc = struct.unpack("<IIII", head[:16])
            if ntoc > 4096:
                return None
            entries = []
            for _ in range(ntoc):
                raw = f.read(12)
                if len(raw) < 12:
                    return None
                kind, subtype, position = struct.unpack("<III", raw)
                if kind == IMAGE_CHUNK:
                    entries.append((subtype, position))
            if not entries:
                return None
            size = min({e[0] for e in entries}, key=lambda s: (abs(s - wanted), s))
            position = next(p for s, p in entries if s == size)       # first frame of that size
            f.seek(position)
            hdr = f.read(36)
            if len(hdr) < 36:
                return None
            _, _, _, _, width, height, xhot, yhot, _delay = struct.unpack("<IIIIIIIII", hdr)
            if not (0 < width <= 512 and 0 < height <= 512):
                return None
            data = f.read(width * height * 4)
            if len(data) < width * height * 4:
                return None
    except (OSError, struct.error, StopIteration):
        return None
    out = bytearray(width * height * 4)                  # ARGB32 premultiplied, little endian -> RGBA straight
    for i in range(width * height):
        b, g, r, a = data[i * 4:i * 4 + 4]
        if 0 < a < 255:
            r, g, b = min(255, r * 255 // a), min(255, g * 255 // a), min(255, b * 255 // a)
        out[i * 4:i * 4 + 4] = bytes((r, g, b, a))
    return width, height, xhot, yhot, bytes(out)


def _find_cursor(chain: list[Path], names: tuple[str, ...]) -> Optional[Path]:
    for directory in chain:
        for name in names:
            candidate = directory / "cursors" / name
            if candidate.is_file():
                return candidate
    return None


def cursor_preview(chain: list[Path], cache_dir: Path, wanted: int = WANTED_SIZE) -> str:
    """Path of a PNG strip with some cursors of the theme ("" when none can be read). `chain` is the theme
    folder followed by the folders of the themes it inherits from."""
    key_src = "|".join(f"{d}:{int(d.stat().st_mtime) if d.exists() else 0}" for d in chain)
    target = cache_dir / (hashlib.sha1(key_src.encode()).hexdigest()[:16] + ".png")
    if target.is_file():
        return str(target)
    images = []
    for names in CURSOR_SAMPLES:
        path = _find_cursor(chain, names)
        image = read_xcursor(path, wanted) if path else None
        if image:
            images.append(image)
    if not images:
        return ""
    width, height = CELL * len(images), CELL
    canvas = bytearray(width * height * 4)
    for index, (w, h, xhot, yhot, rgba) in enumerate(images):
        scale = 1 if max(w, h) <= CELL - 4 else 0
        if not scale:                                      # larger than the cell: nearest-neighbour shrink
            factor = (CELL - 4) / max(w, h)
            nw, nh = max(1, int(w * factor)), max(1, int(h * factor))
        else:
            nw, nh = w, h
        ox, oy = index * CELL + (CELL - nw) // 2, (CELL - nh) // 2
        for y in range(nh):
            sy = y * h // nh
            row = (oy + y) * width + ox
            for x in range(nw):
                sx = x * w // nw
                src = (sy * w + sx) * 4
                if rgba[src + 3]:
                    canvas[(row + x) * 4:(row + x) * 4 + 4] = rgba[src:src + 4]
    write_png(target, width, height, bytes(canvas))
    return str(target)

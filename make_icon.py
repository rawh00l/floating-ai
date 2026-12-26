"""Generate Windows .ico and Chrome extension PNG icons without external dependencies."""

import math
import struct
import zlib
from pathlib import Path


def _sample_orb_pixel(x: int, y: int, size: int) -> tuple[int, int, int, int]:
    """Return (r, g, b, a) for the glowing indigo AI orb."""
    center = (size - 1) / 2.0
    outer_r = size * 0.44
    inner_r = size * 0.18
    dist = math.hypot(x - center, y - center)
    if dist > outer_r + 1.0:
        return 0, 0, 0, 0
    alpha = max(0.0, min(1.0, (outer_r + 0.5 - dist)))
    t = max(0.0, min(1.0, (dist - inner_r) / max(1.0, outer_r - inner_r)))
    r = int(224 * (1 - t) + 79 * t)
    g = int(238 * (1 - t) + 70 * t)
    b = int(255 * (1 - t) + 229 * t)
    return r, g, b, int(255 * alpha)


def _render_icon_dib(size: int) -> bytes:
    """Render an anti-aliased glowing indigo AI orb as a 32-bit RGBA ICO DIB."""
    header = struct.pack(
        "<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, size * size * 4, 0, 0, 0, 0
    )
    xor_rows = bytearray()
    for y in range(size - 1, -1, -1):
        for x in range(size):
            r, g, b, a = _sample_orb_pixel(x, y, size)
            xor_rows.extend((b, g, r, a))
    and_stride = ((size + 31) // 32) * 4
    return header + bytes(xor_rows) + (b"\x00" * (and_stride * size))


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def build_png(output_path: Path, size: int) -> None:
    """Write a 32-bit RGBA PNG icon."""
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            rows.extend(_sample_orb_pixel(x, y, size))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def build_ico(output_path: Path, sizes: tuple[int, ...] = (16, 32, 48, 64)) -> None:
    """Write a multi-resolution Windows .ico file."""
    images = [_render_icon_dib(s) for s in sizes]
    count = len(sizes)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    for size, data in zip(sizes, images):
        w = 0 if size >= 256 else size
        h = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    output_path.write_bytes(header + bytes(entries) + b"".join(images))


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    ico_out = root / "app.ico"
    build_ico(ico_out)
    print(f"Created {ico_out}")
    for sz in (16, 32, 48, 128):
        png_out = root / "chrome-extension" / "icons" / f"icon{sz}.png"
        build_png(png_out, sz)
        print(f"Created {png_out}")

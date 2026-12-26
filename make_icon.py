"""Generate a clean multi-size 32-bit RGBA Windows .ico file without external dependencies."""

import math
import struct
from pathlib import Path


def _render_icon_dib(size: int) -> bytes:
    """Render an anti-aliased glowing indigo AI orb as a 32-bit RGBA ICO DIB."""
    # BITMAPINFOHEADER (40 bytes): height is doubled for XOR + AND masks
    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        size,
        size * 2,
        1,
        32,
        0,
        size * size * 4,
        0,
        0,
        0,
        0,
    )

    center = (size - 1) / 2.0
    outer_r = size * 0.44
    inner_r = size * 0.18

    # ICO DIB rows are bottom-up
    xor_rows = bytearray()
    for y in range(size - 1, -1, -1):
        for x in range(size):
            dx = x - center
            dy = y - center
            dist = math.hypot(dx, dy)

            if dist > outer_r + 1.0:
                xor_rows.extend((0, 0, 0, 0))
                continue

            # Smooth anti-aliased outer edge
            alpha = max(0.0, min(1.0, (outer_r + 0.5 - dist)))
            # Gradient from bright cyan-white core to rich indigo outer ring
            t = max(0.0, min(1.0, (dist - inner_r) / max(1.0, outer_r - inner_r)))
            r = int(224 * (1 - t) + 79 * t)
            g = int(238 * (1 - t) + 70 * t)
            b = int(255 * (1 - t) + 229 * t)
            a = int(255 * alpha)
            xor_rows.extend((b, g, r, a))

    # 1-bit AND mask (row stride padded to 4 bytes)
    and_stride = ((size + 31) // 32) * 4
    and_mask = b"\x00" * (and_stride * size)
    return header + bytes(xor_rows) + and_mask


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
    out = Path(__file__).resolve().parent / "app.ico"
    build_ico(out)
    print(f"Created {out}")

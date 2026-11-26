"""Generate a generic, original sun icon for the integration."""

import math
import struct
import zlib
from pathlib import Path

SIZE = 256


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def main():
    rows = bytearray()
    for y in range(SIZE):
        rows.append(0)
        for x in range(SIZE):
            dx, dy = x - 127.5, y - 127.5
            radius = math.hypot(dx, dy)
            angle = math.atan2(dy, dx)
            ray = 76 <= radius <= 105 and abs(math.sin(4 * angle)) < 0.16
            rows.extend((244, 173, 36, 255) if radius <= 64 or ray else (0, 0, 0, 0))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(rows)))
        + chunk(b"IEND", b"")
    )
    target = Path("custom_components/qcells/brand/icon.png")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(png)


if __name__ == "__main__":
    main()

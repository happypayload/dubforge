"""Draws the DubForge icon (rounded gradient tile, speech bubble with a sound
wave) and writes ui/icon.png plus ui/icon.ico. Needs numpy only.

    python make_icon.py <ui folder>
"""
import os
import struct
import sys
import zlib

import numpy as np


def render(n):
    ss = 4
    N = n * ss
    y, x = np.mgrid[0:N, 0:N].astype(np.float32) / N
    img = np.zeros((N, N, 4), np.float32)

    def rrect(x0, y0, x1, y1, r):
        cx, cy = np.clip(x, x0 + r, x1 - r), np.clip(y, y0 + r, y1 - r)
        return ((x - cx) ** 2 + (y - cy) ** 2) <= r * r

    tile = rrect(0.04, 0.04, 0.96, 0.96, 0.22)
    t = np.clip((x + y) / 2, 0, 1)[..., None]
    a, b = np.array([1.0, 0.54, 0.24]), np.array([1.0, 0.24, 0.50])
    img[..., :3] = a * (1 - t) + b * t
    img[..., 3] = tile
    # speech bubble
    bubble = rrect(0.18, 0.2, 0.82, 0.68, 0.16)
    tail = (y > 0.62) & (y < 0.84) & (x > 0.28) & (x < 0.48) & ((x - 0.28) > (y - 0.62) * 0.9) & ((0.48 - x) > (y - 0.62) * 0.0)
    tail &= (x - 0.28) < (0.84 - y) * 1.0 + 0.0
    shape = (bubble | tail) & tile
    img[shape, :3] = [1, 1, 1]
    # sound bars inside the bubble
    for cx, h in [(0.33, 0.12), (0.42, 0.22), (0.51, 0.3), (0.60, 0.18), (0.69, 0.1)]:
        bar = rrect(cx - 0.032, 0.44 - h / 2, cx + 0.032, 0.44 + h / 2, 0.03)
        tt = np.clip((x + y) / 2, 0, 1)[..., None]
        col = a * (1 - tt) + b * tt
        img[bar] = np.concatenate([col[bar], np.ones((bar.sum(), 1), np.float32)], axis=1)
    img = img.reshape(n, ss, n, ss, 4).mean(axis=(1, 3))
    rgb = img[..., :3] / np.maximum(img[..., 3:], 1e-6)
    out = np.concatenate([rgb, img[..., 3:]], axis=2)
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


def png(rgba):
    h, w, _ = rgba.shape
    raw = b"".join(b"\0" + rgba[r].tobytes() for r in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)  # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main(ui):
    sizes = [16, 24, 32, 48, 64, 256]
    pngs = {s: png(render(s)) for s in sizes}
    with open(os.path.join(ui, "icon.png"), "wb") as f:
        f.write(png(render(128)))
    head = struct.pack("<HHH", 0, 1, len(sizes))
    off = 6 + 16 * len(sizes)
    dirs, data = b"", b""
    for s in sizes:
        d = pngs[s]
        dirs += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(d), off + len(data))
        data += d
    with open(os.path.join(ui, "icon.ico"), "wb") as f:
        f.write(head + dirs + data)


if __name__ == "__main__":
    main(sys.argv[1])

#!/usr/bin/env python3
"""make.py — the files beside this one: small KTX2 files of hada's, and the texels that have to come out of them.

    python3 make.py HADA          # HADA: the command hada, 0.6.0 or later

The images are computed here. hada makes a KTX2 file of each. What its blocks hold is then unpacked by ImageMagick (BC1, BC3, BC7)
and ffmpeg (BC4, BC5), which have nothing to do with hada or mabda. Needs both, and only Python's own modules.

expected.txt has for each file its name, VkFormat, width, height and number of levels, and for each level its size and its texels, a
row in a line, as red, green, blue and alpha in hex. They are the stored bytes: a file whose VkFormat says sRGB is to be turned into
light when it is sampled.
"""
import math, os, struct, subprocess, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
N = 16


def byte(x): return max(0, min(255, int(math.floor(x + 0.5))))


def png(texel, n):
    rows = b"".join(b"\0" + b"".join(bytes(texel(x, y)) for x in range(n)) for y in range(n))
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")


def color(x, y): return (40 + 12 * x, 220 - 10 * y, 90 if (x // 8 + y // 8) % 2 else 160, 255)


def leaf(x, y): return (60 + 4 * x, 170 - 3 * y, 50, 255 if (x - 7.5) ** 2 + (y - 7.5) ** 2 < 36 else 0)


def dome(x, y):
    """The directions of half a ball that stands out of the surface, y up, as glTF has them."""
    u, v = (x + 0.5) / 8 - 1, 1 - (y + 0.5) / 8
    r2 = u * u + v * v
    nx, ny, nz = (0.9 * u, 0.9 * v, math.sqrt(1 - 0.81 * r2)) if r2 < 1 else (0.0, 0.0, 1.0)
    return (byte(127.5 * nx + 127.5), byte(127.5 * ny + 127.5), byte(127.5 * nz + 127.5), 255)


def slope(x, y): return (204, 128, 230, 255)      # (0.6, 0, 0.8), everywhere


def orm(x, y): return (255 - 6 * y, 40 + 13 * x, 255 if y >= 8 else 0, 255)


def shade(x, y): return (byte(255 - 1.0 * x * y), 0, 0, 255)


FILES = [("color-bc7", color, N, "color", "bc7"), ("color-bc1", color, N, "color", "bc1"), ("leaf-bc7", leaf, N, "color", "bc7"),
         ("leaf-bc3", leaf, N, "color", "bc3"), ("dome-bc5", dome, N, "normal", "bc5"), ("dome-bc7", dome, N, "normal", "bc7"),
         ("slope-bc5", slope, 4, "normal", "bc5"), ("orm-bc7", orm, N, "orm", "bc7"), ("shade-bc4", shade, N, "mask", "bc4")]
DXGI = {131: 71, 132: 71, 137: 77, 138: 77, 139: 80, 141: 83, 145: 98, 146: 98}     # all without sRGB: the bytes as they are


def texels(f, k, tmp):
    vk, _, w, h = struct.unpack_from("<4I", f, 12)
    at, size, _ = struct.unpack_from("<3Q", f, 80 + 24 * k)
    w, h = max(w >> k, 1), max(h >> k, 1)
    dds = os.path.join(tmp, "level.dds")
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x81007, h, w, size, 0, 1) + struct.pack("<2I4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0)
    head += struct.pack("<5I", 0x1000, 0, 0, 0, 0) + struct.pack("<5I", DXGI[vk], 3, 0, 1, 0)
    open(dds, "wb").write(head + f[at:at + size])
    if vk in (139, 141):
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", dds, "-f", "rawvideo", "-pix_fmt", "rgba", "-"], check=True, stdin=subprocess.DEVNULL, capture_output=True).stdout
        # A card gives 0 for what the format doesn't hold, and 1 for alpha.
        keep = 1 if vk == 139 else 2
        out = bytes(b if i % 4 < keep else (255 if i % 4 == 3 else 0) for i, b in enumerate(out))
    else:
        out = subprocess.run(["magick", dds, "-depth", "8", "rgba:-"], check=True, capture_output=True).stdout
    assert len(out) == 4 * w * h, (vk, k, len(out))
    return w, h, out


def main():
    lines = []
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        for name, texel, n, kind, fmt in FILES:
            image = os.path.join(tmp, name + ".png")
            open(image, "wb").write(png(texel, n))
            to = os.path.join(HERE, name + ".ktx2")
            subprocess.run([sys.argv[1], "convert", image, to, "--kind", kind, "--format", fmt], check=True, stdout=subprocess.DEVNULL)
            f = open(to, "rb").read()
            vk, _, w, h = struct.unpack_from("<4I", f, 12)
            levels = struct.unpack_from("<I", f, 40)[0]
            lines.append(f"{name}.ktx2 {vk} {w} {h} {levels}")
            for k in range(levels):
                lw, lh, out = texels(f, k, tmp)
                lines.append(f"level {k} {lw} {lh}")
                lines += [" ".join(out[4 * (y * lw + x):4 * (y * lw + x) + 4].hex() for x in range(lw)) for y in range(lh)]
    open(os.path.join(HERE, "expected.txt"), "w").write("\n".join(lines) + "\n")


main()

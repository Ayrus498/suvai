#!/usr/bin/env python3
"""Regenerate every Suvai Agent logo file from one definition (needs Pillow, build-time only).

"Suvai" is Tamil for taste. The mark is a bowl with three curls of steam: a warm bowl in saffron, a cream rim, two cream curls and one chili-red curl in the middle.

Writes: src-tauri/icons/{source,icon,128x128,128x128@2x,64x64,32x32}.png, icon.ico, icon.icns, logo.svg, docs/screenshots/logo-512.png and the markup for
frontend/src/components/Logo.tsx (printed, with --markup). Run `python3 packaging/gen_cli_logo.py` afterwards to refresh the terminal logo.
"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "src-tauri" / "icons"

BG, SADDLE, RIM, CREAM, CHILI = "#1C1A19", "#F5A524", "#FFC857", "#FFE3B0", "#FF6B45"
W = 46                                                                      # steam stroke width (in the 1024 box)

# Steam curls: cubic Bezier segments, (start, c1, c2, end) each, in the 1024 box.
STEAM = [
    (CREAM, [((372, 470), (318, 420), (426, 376), (372, 318)), ((372, 318), (344, 286), (366, 252), (384, 226))]),
    (CHILI, [((512, 452), (452, 392), (572, 336), (512, 270)), ((512, 270), (482, 236), (504, 196), (524, 164))]),
    (CREAM, [((652, 470), (598, 420), (706, 376), (652, 318)), ((652, 318), (624, 286), (646, 252), (664, 226))]),
]
BOWL = "M 176 540 H 848 A 336 290 0 0 1 176 540 Z"                           # half an ellipse hanging from the rim
FOOT = (392, 806, 632, 862, 28)                                              # x0, y0, x1, y1, radius
RIMBAR = (148, 512, 876, 572, 30)


def bez(p0, p1, p2, p3, n=48):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def svg(background: bool = True) -> str:
    steam = "".join(
        f'<path d="M {s[0][0][0]} {s[0][0][1]} ' + " ".join(f"C {a[0]} {a[1]} {b[0]} {b[1]} {c[0]} {c[1]}" for _, a, b, c in s)
        + f'" fill="none" stroke="{col}" stroke-width="{W}" stroke-linecap="round" stroke-linejoin="round"/>' for col, s in STEAM)
    bg = f'<rect width="1024" height="1024" rx="224" fill="{BG}"/>' if background else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">{bg}{steam}'
            f'<rect x="{FOOT[0]}" y="{FOOT[1]}" width="{FOOT[2]-FOOT[0]}" height="{FOOT[3]-FOOT[1]}" rx="{FOOT[4]}" fill="{SADDLE}"/>'
            f'<path d="{BOWL}" fill="{SADDLE}"/>'
            f'<rect x="{RIMBAR[0]}" y="{RIMBAR[1]}" width="{RIMBAR[2]-RIMBAR[0]}" height="{RIMBAR[3]-RIMBAR[1]}" rx="{RIMBAR[4]}" fill="{RIM}"/></svg>')


def raster(size: int = 1024) -> Image.Image:
    k = 4                                                                    # supersample, then shrink: smooth edges
    S = 1024 * k
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, S - 1, S - 1), radius=224 * k, fill=BG)
    for col, segs in STEAM:
        for seg in segs:                                                     # a stroke = a round brush dabbed along the curve (no joint artifacts)
            for x, y in bez(*seg, n=400):
                d.ellipse(((x - W / 2) * k, (y - W / 2) * k, (x + W / 2) * k, (y + W / 2) * k), fill=col)
    d.rounded_rectangle([v * k for v in FOOT[:4]], radius=FOOT[4] * k, fill=SADDLE)
    cx, cy, rx, ry = 512, 540, 336, 290
    arc = [(cx + rx * math.cos(math.pi * i / 90), cy + ry * math.sin(math.pi * i / 90)) for i in range(0, 91)]     # right end, round the bottom, to the left end
    d.polygon([(x * k, y * k) for x, y in arc], fill=SADDLE)
    d.rounded_rectangle([v * k for v in RIMBAR[:4]], radius=RIMBAR[4] * k, fill=RIM)
    return im.resize((size, size), Image.LANCZOS)


def main():
    master = raster(1024)
    master.save(ICONS / "source.png")
    for name, px in (("icon.png", 512), ("128x128@2x.png", 256), ("128x128.png", 128), ("64x64.png", 64), ("32x32.png", 32)):
        master.resize((px, px), Image.LANCZOS).save(ICONS / name)
    master.save(ICONS / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    master.save(ICONS / "icon.icns")
    master.resize((512, 512), Image.LANCZOS).save(ROOT / "docs" / "screenshots" / "logo-512.png")
    (ICONS / "logo.svg").write_text(svg() + "\n")
    if "--markup" in sys.argv:
        print(svg())


if __name__ == "__main__":
    main()

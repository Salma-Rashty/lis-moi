#!/usr/bin/env python3
"""Draw the Lis-moi icon (speech bubble with "Lm") and build icon.icns with iconutil.

    uv run python scripts/make_icon.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "lis_moi" / "resources"
S = 1024

TEAL = (30, 77, 92)
TEAL_DARK = (20, 56, 68)
PAPER = (255, 255, 255)
INK = (31, 42, 55)
MARKER = (255, 226, 122)


def font(size: int) -> ImageFont.FreeTypeFont:
    for path, index in (
        ("/System/Library/Fonts/Supplemental/Charter.ttc", 1),  # Charter Italic
        ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", 0),
    ):
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    return ImageFont.load_default(size)


def draw() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # macOS icon grid: ~824 px rounded square centred on a 1024 canvas.
    m, r = 100, 185
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((m, m + 14, S - m, S - m + 14), r, fill=(0, 0, 0, 90))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(18)))

    bg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / S
        c = tuple(int(TEAL[i] * (1 - t) + TEAL_DARK[i] * t) for i in range(3))
        gd.line([(0, y), (S, y)], fill=c + (255,))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((m, m, S - m, S - m), r, fill=255)
    bg.paste(grad, (0, 0), mask)
    img.alpha_composite(bg)

    # Speech bubble with a tail at the bottom left.
    d = ImageDraw.Draw(img)
    bx0, by0, bx1, by1 = 215, 255, 809, 700
    d.rounded_rectangle((bx0, by0, bx1, by1), 120, fill=PAPER)
    d.polygon([(330, 680), (300, 820), (450, 690)], fill=PAPER)

    # Marker stroke under the letters, then "Lm".
    f = font(300)
    text = "Lm"
    tb = d.textbbox((0, 0), text, font=f)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    tx = (bx0 + bx1) / 2 - tw / 2 - tb[0]
    ty = (by0 + by1) / 2 - th / 2 - tb[1] - 6
    base = ty + tb[3]
    d.rounded_rectangle((tx + tb[0] - 22, base - 70, tx + tb[2] + 22, base + 8), 22, fill=MARKER)
    d.text((tx, ty), text, font=f, fill=INK)
    return img


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    master = draw()
    master.resize((512, 512), Image.LANCZOS).save(OUT / "icon.png")
    if not shutil.which("iconutil"):
        print("iconutil not found (macOS only); wrote icon.png only")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                px = size * scale
                name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
                master.resize((px, px), Image.LANCZOS).save(iconset / name)
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "icon.icns")], check=True)
    print(f"Wrote {OUT / 'icon.icns'} and icon.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())

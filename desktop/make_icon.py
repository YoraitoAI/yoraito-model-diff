"""Generate the Yoraito app icon (assets/icon.ico and assets/icon.png) from the Model Diff brand mark.

Ink navy rounded square, gold ring, paper check: the mark from branding/model-diff-lockup-*.svg. Strokes are a little
heavier than in the lockup so the ring and check stay readable at 16 px.
Usage:  python make_icon.py        (needs Pillow)
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "assets"
INK, GOLD, PAPER = (16, 25, 46, 255), (217, 164, 65, 255), (250, 248, 243, 255)
SS = 2048  # drawn at 2x, then reduced for smooth edges


def draw_icon() -> Image.Image:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, SS - 1, SS - 1), radius=SS * 0.22, fill=INK)
    scale = SS * 0.74 / 84            # the mark's 84-unit box fills 74% of the icon
    ox = oy = SS * 0.13 - 8 * scale   # the mark's box starts at (8, 8) in its own grid

    def P(x, y):
        return (ox + x * scale, oy + y * scale)

    cx, cy = P(50, 50)
    r = 38.5 * scale
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=GOLD, width=round(4.2 * scale))
    r2 = 31.8 * scale                 # the short arc from 12 o'clock to 3 o'clock
    d.arc((cx - r2, cy - r2, cx + r2, cy + r2), start=-90, end=0, fill=GOLD, width=round(4.2 * scale))
    pts = [P(33.5, 50.3), P(45.3, 62), P(70.4, 36.9)]
    w = round(7.6 * scale)
    d.line(pts, fill=PAPER, width=w, joint="curve")
    for x, y in (pts[0], pts[2]):     # round caps
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=PAPER)
    return img.resize((1024, 1024), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    big = draw_icon()
    big.resize((512, 512), Image.LANCZOS).save(OUT / "icon.png")
    big.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote", OUT / "icon.ico")

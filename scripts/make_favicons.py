"""Generate the per-world browser-tab icons in app/static/favicons/ (dev-only: needs Pillow + Windows'
Segoe UI Emoji font). Run: python scripts/make_favicons.py
Each icon = the world's emoji on a rounded tile in its colours. Single-codepoint emoji only (Pillow
without libraqm can't join ZWJ sequences like 🏴‍☠️, so the pirate icon uses ☠️)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parents[1] / "app" / "static" / "favicons"
FONT = "C:/Windows/Fonts/seguiemj.ttf"
WORLDS = {  # emoji, tile colour, border colour
    "pirate":    ("☠", (43, 29, 14), (214, 170, 80)),
    "scifi":     ("🚀", (0, 8, 4), (57, 255, 136)),
    "victorian": ("🎩", (90, 62, 38), (230, 205, 160)),
    "fantasy":   ("🐉", (20, 52, 34), (212, 175, 55)),
    "caveman":   ("🦴", (110, 88, 64), (50, 38, 26)),
    "romcom":    ("💘", (255, 214, 229), (224, 36, 94)),
}


def tile(emoji, bg, ring, size):
    s = size * 4  # draw large, then downscale for smooth edges
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=s // 5, fill=bg, outline=ring, width=max(4, s // 22))
    font = ImageFont.truetype(FONT, int(s * 0.62))
    d.text((s / 2, s / 2 + s * 0.02), emoji, font=font, embedded_color=True, anchor="mm")
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for key, (emoji, bg, ring) in WORLDS.items():
        tile(emoji, bg, ring, 64).save(OUT / f"{key}.png", optimize=True)
        tile(emoji, bg, ring, 180).save(OUT / f"{key}-180.png", optimize=True)  # apple-touch-icon
    print("wrote", sorted(p.name for p in OUT.iterdir()))

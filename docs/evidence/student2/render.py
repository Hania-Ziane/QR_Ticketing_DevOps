"""Turn the .txt outputs in this folder into terminal-like PNG screenshots.
Usage: python docs/evidence/student2/render.py   (needs Pillow)
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT_CANDIDATES = [
    "C:/Windows/Fonts/consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
]
SIZE = 15
PAD = 16
MAX_COLS = 140
BG, FG, CMD, TITLE_BG = (30, 30, 30), (220, 220, 220), (120, 200, 120), (60, 60, 60)


def load_font():
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, SIZE)
    return ImageFont.load_default()


def render(txt: Path, font) -> Path:
    lines = []
    for line in txt.read_text(encoding="utf-8", errors="replace").rstrip().splitlines():
        line = line.replace("\t", "    ")
        # wrap long lines instead of making a huge image
        while len(line) > MAX_COLS:
            lines.append(line[:MAX_COLS])
            line = "  " + line[MAX_COLS:]
        lines.append(line)

    char_w = font.getbbox("M")[2]
    line_h = SIZE + 5
    title_h = 28
    width = PAD * 2 + char_w * max(60, max((len(l) for l in lines), default=0))
    height = title_h + PAD * 2 + line_h * len(lines)

    img = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width, title_h], fill=TITLE_BG)
    draw.text((PAD, 6), f"hamla@laptop: ~/devops-final/QR_Ticketing_DevOps  ({txt.stem})", font=font, fill=FG)
    y = title_h + PAD
    for line in lines:
        draw.text((PAD, y), line, font=font, fill=CMD if line.startswith("$ ") else FG)
        y += line_h

    out = txt.with_suffix(".png")
    img.save(out, optimize=True)
    return out


if __name__ == "__main__":
    font = load_font()
    files = [Path(a) for a in sys.argv[1:]] or sorted(HERE.glob("[0-9][0-9]-*.txt"))
    for f in files:
        print("rendered", render(f, font).name)

"""Generate docs/keynes_talk.svg: the README's example as a conversation in speech bubbles.

GitHub READMEs can't be styled, but they do show SVG images. The sketch is embedded, because an SVG
shown as an image can't load other files. The bubbles have their own fill, so they read on light and dark pages.

Each of Keynes's lines is a whole sentence from the reading quoted in README.md; main() checks that.

Usage:
    .venv/bin/python docs/make_talk_svg.py
"""

import base64
import io
import textwrap
from html import escape
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent.parent
QUESTION = "What has the news said about GE Aerospace?"
REPLIES = [
    ("The beauty contest", "The crowd seems to be judging whether the company can handle its problems without drama."),
    ("Animal spirits", "Here GE Aerospace is building, with a new plant expected to open in the early 2030s, which is "
                       "a very long bet on defence budgets that Defense Daily rightly calls swingy."),
    ("Liquidity preference", "The crowd, it appears, has been happy to keep its money in the engine business rather "
                             "than in cash."),
]
SKETCH_CROP = (50, 0, 515, 512)  # the part of the sketch with lines in it

W, PAD, LINE, GAP = 800, 20, 25, 22
BUBBLE_X, BUBBLE_W, WRAP = 290, 500, 50
SKETCH_W = 250
INK, EDGE = "#1f2433", "#808495"


def bubble(x, y, w, h, tail, fill):
    """A rounded box and its tail as one path, so the outline doesn't cross the tail. tail: "left" or "right"."""
    r, t = 18, y + min(34, h - 30)
    right = f"V{t - 10} L{x + w + 24} {t + 14} L{x + w} {t + 12}" if tail == "right" else ""
    left = f"V{t + 12} L{x - 24} {t + 14} L{x} {t - 10}" if tail == "left" else ""
    return (f'<path d="M{x + r} {y} H{x + w - r} Q{x + w} {y} {x + w} {y + r} {right} V{y + h - r} '
            f'Q{x + w} {y + h} {x + w - r} {y + h} H{x + r} Q{x} {y + h} {x} {y + h - r} {left} V{y + r} '
            f'Q{x} {y} {x + r} {y} Z" fill="{fill}" stroke="{EDGE}" stroke-width="4" stroke-linejoin="round"/>')


def sketch_uri():
    buf = io.BytesIO()
    Image.open(ROOT / "assets" / "keynes_sketch.png").crop(SKETCH_CROP).save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def main():
    readme = " ".join((ROOT / "README.md").read_text().replace("\n> ", " ").split())
    for text in [QUESTION] + [text for _, text in REPLIES]:
        assert text in readme, f"not in the README word for word: {text}"

    body = [bubble(330, 6, 430, 58, "right", "#dbe7ff"),
            f'<text x="545" y="41" text-anchor="middle" font-weight="600">{escape(QUESTION)}</text>']
    y = top = 96
    for title, text in REPLIES:
        lines = textwrap.wrap(text, WRAP)
        h = PAD * 2 + LINE * (len(lines) + 1) - 6
        body.append(bubble(BUBBLE_X, y, BUBBLE_W, h, "left", "#ffffff"))
        for i, line in enumerate([title] + lines):
            weight = ' font-weight="700"' if i == 0 else ""
            body.append(f'<text x="{BUBBLE_X + PAD + 4}" y="{y + PAD + 15 + i * LINE}"{weight}>{escape(line)}</text>')
        y += h + GAP
    H = y - GAP + 6

    x0, y0, x1, y1 = SKETCH_CROP
    sketch_h = round(SKETCH_W * (y1 - y0) / (x1 - x0))
    body.append(f'<image x="4" y="{top + (H - top - sketch_h) // 2}" width="{SKETCH_W}" height="{sketch_h}" '
                f'href="{sketch_uri()}"/>')
    out = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-size="18" '
           f'fill="{INK}" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif">\n'
           + "\n".join(body) + "\n</svg>\n")
    (ROOT / "docs" / "keynes_talk.svg").write_text(out)


if __name__ == "__main__":
    main()

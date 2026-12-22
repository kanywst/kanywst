# /// script
# dependencies = ["fonttools==4.60.1", "uharfbuzz==0.51.6"]
# ///
"""Draw the newest said/YYYY-MM-DD.md and point README.md at it.

Also lists every line and how long it was up in said/README.md.

uv run said/draw.py

The first paragraph is set big in capitals, the second small, then the signature. Text becomes
outlines, because GitHub does not load web fonts inside an SVG.
"""

import base64
import html
import io
import itertools
import pathlib
import random
import sys
import urllib.request

import uharfbuzz as hb
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FONT = "https://raw.githubusercontent.com/google/fonts/main/ofl/jost/Jost-Italic%5Bwght%5D.ttf"
WEIGHT = 800
WIDTH, MAX_HEIGHT, SMALL = 1200, 760, 44
AVATAR, ICON = "https://github.com/kanywst.png?size=160", 88
# text, rainbow, stars, strength of the shine that runs across
THEMES = {
    "light": (
        "#1f2328",
        ["#ff1f8f", "#ff6a00", "#f0b400", "#12b76a", "#0a84ff", "#8b3dff"],
        ["#ffb800", "#ff4fa3", "#22b8ff"],
        0.5,
    ),
    "dark": (
        "#f0f6fc",
        ["#ff5cb0", "#ff9a4d", "#ffe14d", "#4df0a0", "#5cb8ff", "#b98cff"],
        ["#fff6c2", "#ffffff", "#ffb3e0"],
        0.9,
    ),
}
STYLE = (
    ".f{animation:f 5s linear infinite}.g{animation:g 3.2s ease-in-out infinite}"
    ".s{transform-box:fill-box;transform-origin:center;animation:s 2s ease-in-out infinite}"
    f"@keyframes f{{to{{transform:translateX(-{WIDTH}px)}}}}"
    f"@keyframes g{{0%{{transform:translateX(-500px)}}70%,to{{transform:translateX({WIDTH + 500}px)}}}}"
    "@keyframes s{0%,to{transform:scale(0)}50%{transform:scale(1) rotate(45deg)}}"
    "@media (prefers-reduced-motion:reduce){.f,.g,.s{animation:none}.g{display:none}}"
)

here = pathlib.Path(__file__).resolve().parent
cache = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else here / ".font.ttf"
if not cache.exists():
    font = TTFont(io.BytesIO(urllib.request.urlopen(FONT).read()))
    instantiateVariableFont(font, {"wght": WEIGHT}).save(cache)
tt = TTFont(cache)
glyphs, order, upem = tt.getGlyphSet(), tt.getGlyphOrder(), tt["head"].unitsPerEm
icon = here / "icon.png"
if not icon.exists():
    icon.write_bytes(urllib.request.urlopen(AVATAR).read())
hbfont = hb.Font(hb.Face(cache.read_bytes()))


def shape(text):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hbfont, buf)
    if any(i.codepoint == 0 for i in buf.glyph_infos):
        raise SystemExit(f"The font has no glyph for something in: {text}")
    return [(order[i.codepoint], p.x_advance, p.x_offset) for i, p in zip(buf.glyph_infos, buf.glyph_positions)]


def width(text):
    return sum(adv for _, adv, _ in shape(text)) / upem


def path(text, size, x, y):
    pen, k = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip(".")), size / upem
    for name, adv, dx in shape(text):
        glyphs[name].draw(TransformPen(pen, (k, 0, 0, -k, x + dx * k, y)))
        x += adv * k
    return pen.getCommands()


def extent(char):
    pen = BoundsPen(glyphs)
    glyphs[tt.getBestCmap()[ord(char)]].draw(pen)
    return pen.bounds[1] / upem, pen.bounds[3] / upem


def read(file):
    return [b.strip() for b in file.read_text().replace("'", "’").split("\n\n")]


entries = sorted(here.glob("????-??-??.md"), reverse=True)
entry = entries[0]
blocks = read(entry)
said = blocks[0]
big = said.upper()
small = blocks[1] if len(blocks) > 1 and not blocks[1].startswith(">") else ""

# Tight, but a "p" never runs into the "f" on the next line.
boxes = [extent(c) for c in big if not c.isspace()]
TOP = max(top for _, top in boxes) + 0.01
LEADING = TOP - min(bottom for bottom, _ in boxes) + 0.02


def wrap(text):
    """The line breaks that allow the biggest type."""
    words, best = text.split(), (0, [])
    for n in range(min(len(words), 6)):
        for cuts in itertools.combinations(range(1, len(words)), n):
            edges = [0, *cuts, len(words)]
            lines = [" ".join(words[a:b]) for a, b in zip(edges, edges[1:])]
            size = min((WIDTH - 20) / max(map(width, lines)), MAX_HEIGHT / (len(lines) * LEADING))
            best = max(best, (size, lines))
    return best


size, lines = wrap(big)
paths = [path(line, size, 0, size * (TOP + i * LEADING)) for i, line in enumerate(lines)]
base = size * (TOP + (len(lines) - 1) * LEADING) + size * 0.22 + (SMALL * 1.3 if small else 0)
if small:
    paths.append(path(small, SMALL, 4, base))
top = base + SMALL * 0.9
sign = top + ICON / 2 + SMALL * 0.35
paths.append(path("— kanywst", SMALL, ICON + 24, sign))
paths.append(path(entry.stem, SMALL, WIDTH - 4 - width(entry.stem) * SMALL, sign))
mime = "png" if icon.read_bytes().startswith(b"\x89PNG") else "jpeg"
face = (
    f'<clipPath id="c"><circle cx="{4 + ICON / 2}" cy="{top + ICON / 2:.1f}" r="{ICON * 0.48:.1f}"/></clipPath>'
    f'<image x="4" y="{top:.1f}" width="{ICON}" height="{ICON}" clip-path="url(#c)" '
    f'href="data:image/{mime};base64,{base64.b64encode(icon.read_bytes()).decode()}"/>'
)
alt = html.escape(f"{said} {small}".strip() + " — kanywst")

count = len(lines)
bottom = size * (TOP + (count - 1) * LEADING)
letters = "".join(f'<path d="{d}"/>' for d in paths[:count])
rest = "".join(f'<path d="{d}"/>' for d in paths[count:] if d)


def stars(colors):
    rnd = random.Random(23)
    out = []
    for i in range(34):
        r = rnd.choice([12, 16, 22, 30, 44])
        x = min(max(i * 0.618034 % 1 * WIDTH, r), WIDTH - r)
        y = max(rnd.random() * (bottom + 10), r)
        a, b = r * 0.08, r * 0.2
        d = (
            f"M0 {-r}C{a:.1f} {-b:.1f} {b:.1f} {-a:.1f} {r} 0C{b:.1f} {a:.1f} {a:.1f} {b:.1f} 0 {r}"
            f"C{-a:.1f} {b:.1f} {-b:.1f} {a:.1f} {-r} 0C{-b:.1f} {-a:.1f} {-a:.1f} {-b:.1f} 0 {-r}Z"
        )
        timing = f"animation-delay:-{rnd.random() * 4:.2f}s;animation-duration:{1.4 + rnd.random() * 1.6:.2f}s"
        out.append(
            f'<g transform="translate({x:.0f} {y:.0f})">'
            f'<path class="s" style="{timing}" fill="{rnd.choice(colors)}" d="{d}"/></g>'
        )
    return "".join(out)


for theme, (color, rainbow, sparks, shine) in THEMES.items():
    stops = "".join(
        f'<stop offset="{i / len(rainbow):.3f}" stop-color="{c}"/>' for i, c in enumerate([*rainbow, rainbow[0]])
    )
    (here / f"{theme}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {top + ICON + 8:.0f}" fill="{color}" role="img">'
        f"<title>{alt}</title><style>{STYLE}</style><defs>"
        f'<linearGradient id="r" gradientUnits="userSpaceOnUse" x2="{WIDTH}" spreadMethod="repeat">{stops}</linearGradient>'
        '<linearGradient id="w"><stop stop-color="#fff" stop-opacity="0"/>'
        f'<stop offset=".5" stop-color="#fff" stop-opacity="{shine}"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<clipPath id="t">{letters}</clipPath></defs><g clip-path="url(#t)">'
        f'<rect class="f" width="{WIDTH * 2}" height="{base:.0f}" fill="url(#r)"/>'
        f'<g class="g"><rect width="170" height="{base:.0f}" fill="url(#w)" transform="skewX(-20)"/></g></g>'
        f"{rest}{face}{stars(sparks)}</svg>\n"
    )

(here.parent / "README.md").write_text(f"""<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./said/dark.svg">
  <img alt="{alt}" src="./said/light.svg" width="100%">
</picture>

[said](./said/)
""")

rows, until = [], "now"
for file in entries:
    words = " ".join(b for b in read(file)[:2] if not b.startswith(">")).replace("|", "\\|")
    rows.append(f"| [{words}](./{file.name}) | {file.stem} – {until} |")
    until = file.stem
(here / "README.md").write_text("# said\n\n| Line | Up |\n| --- | --- |\n" + "\n".join(rows) + "\n")

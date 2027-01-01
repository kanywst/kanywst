# /// script
# dependencies = ["fonttools==4.60.1", "uharfbuzz==0.51.6"]
# ///
"""Draw the lines in said/lines and rebuild README.md and said/README.md.

uv run said/draw.py [other-font.ttf]

lines/YYYY-MM-DD.md  the only files written by hand: the line, then an optional second sentence
cards/               the big card for each line; older cards stay as they were drawn
list/                one row per line for said/README.md; only the current line shines
assets/              the icon, the list title and the profile link

Text becomes outlines, because GitHub does not load web fonts inside an SVG.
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
AVATAR = "https://github.com/kanywst.png?size=160"
WIDTH, SMALL, ICON = 1200, 44, 88
# Cards drawn by hand: never redrawn here. The profile links to this page and shows its picture of the day.
BY_HAND = {"2027-01-02": "https://kanywst.github.io/hi-there/"}
THEMES = {
    "light": {
        "ink": "#1f2328",
        "muted": "#59636e",
        "rule": "#d1d9e0",
        "rainbow": ["#ff1f8f", "#ff6a00", "#f0b400", "#12b76a", "#0a84ff", "#8b3dff"],
        "stars": ["#ffb800", "#ff4fa3", "#22b8ff"],
        "shine": 0.5,
    },
    "dark": {
        "ink": "#f0f6fc",
        "muted": "#9198a1",
        "rule": "#3d444d",
        "rainbow": ["#ff5cb0", "#ff9a4d", "#ffe14d", "#4df0a0", "#5cb8ff", "#b98cff"],
        "stars": ["#fff6c2", "#ffffff", "#ffb3e0"],
        "shine": 0.9,
    },
}
STYLE = (
    "<style>.f{animation:f 5s linear infinite}.g{animation:g 3.2s ease-in-out infinite}"
    ".s{transform-box:fill-box;transform-origin:center;animation:s 2s ease-in-out infinite}"
    f"@keyframes f{{to{{transform:translateX(-{WIDTH}px)}}}}"
    f"@keyframes g{{0%{{transform:translateX(-500px)}}70%,to{{transform:translateX({WIDTH + 500}px)}}}}"
    "@keyframes s{0%,to{transform:scale(0)}50%{transform:scale(1) rotate(45deg)}}"
    "@media (prefers-reduced-motion:reduce){.f,.g,.s{animation:none}.g{display:none}}</style>"
)

here = pathlib.Path(__file__).resolve().parent
for folder in ("lines", "cards", "list", "assets"):
    (here / folder).mkdir(exist_ok=True)

cache = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else here / ".font.ttf"
if not cache.exists():
    font = TTFont(io.BytesIO(urllib.request.urlopen(FONT).read()))
    instantiateVariableFont(font, {"wght": WEIGHT}).save(cache)
tt = TTFont(cache)
glyphs, order, upem = tt.getGlyphSet(), tt.getGlyphOrder(), tt["head"].unitsPerEm
hbfont = hb.Font(hb.Face(cache.read_bytes()))

icon = here / "assets" / "icon.png"
if not icon.exists():
    icon.write_bytes(urllib.request.urlopen(AVATAR).read())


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


def outline(text, size, x, y):
    pen, k = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip(".")), size / upem
    for name, adv, dx in shape(text):
        glyphs[name].draw(TransformPen(pen, (k, 0, 0, -k, x + dx * k, y)))
        x += adv * k
    return pen.getCommands()


def path(text, size, x, y, fill=""):
    return f'<path d="{outline(text, size, x, y)}"' + (f' fill="{fill}"' if fill else "") + "/>"


def extent(char):
    pen = BoundsPen(glyphs)
    glyphs[tt.getBestCmap()[ord(char)]].draw(pen)
    return pen.bounds[1] / upem, pen.bounds[3] / upem


def headline(text, y, max_height, max_size=1000):
    """The biggest type that fits, on the fewest lines. Returns its path, last baseline and size."""
    boxes = [extent(c) for c in text if not c.isspace()]
    rise = max(top for _, top in boxes) + 0.01
    leading = rise - min(bottom for bottom, _ in boxes) + 0.02
    words, best = text.split(), (0, 0, [])
    for n in range(min(len(words), 6)):
        for cuts in itertools.combinations(range(1, len(words)), n):
            edges = [0, *cuts, len(words)]
            lines = [" ".join(words[a:b]) for a, b in zip(edges, edges[1:])]
            size = min((WIDTH - 20) / max(map(width, lines)), max_height / (len(lines) * leading), max_size)
            best = max(best, (size, -len(lines), lines))
    size, _, lines = best
    baselines = [y + size * (rise + i * leading) for i in range(len(lines))]
    # One path, not one per line: Chrome merges several shapes in a clipPath and can fill in the hole of an O.
    d = "".join(outline(line, size, 5, b) for line, b in zip(lines, baselines))
    return f'<path d="{d}"/>', baselines[-1], size


def stars(colors, top, bottom, count, sizes):
    rnd, out = random.Random(23), []
    for i in range(count):
        r = rnd.choice(sizes)
        x = min(max(i * 0.618034 % 1 * WIDTH, r), WIDTH - r)
        y = max(top + rnd.random() * (bottom - top), r)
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


def shiny(letters, height, theme):
    colors = [*theme["rainbow"], theme["rainbow"][0]]
    stops = "".join(f'<stop offset="{i / (len(colors) - 1):.3f}" stop-color="{c}"/>' for i, c in enumerate(colors))
    return (
        f"{STYLE}<defs>"
        f'<linearGradient id="r" gradientUnits="userSpaceOnUse" x2="{WIDTH}" spreadMethod="repeat">{stops}</linearGradient>'
        '<linearGradient id="w"><stop stop-color="#fff" stop-opacity="0"/>'
        f'<stop offset=".5" stop-color="#fff" stop-opacity="{theme["shine"]}"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<clipPath id="t">{letters}</clipPath></defs><g clip-path="url(#t)">'
        f'<rect class="f" width="{WIDTH * 2}" height="{height:.0f}" fill="url(#r)"/>'
        f'<g class="g"><rect width="170" height="{height:.0f}" fill="url(#w)" transform="skewX(-20)"/></g></g>'
    )


def face(x, y, size):
    data = icon.read_bytes()
    mime = "png" if data.startswith(b"\x89PNG") else "jpeg"
    return (
        f'<clipPath id="c"><circle cx="{x + size / 2}" cy="{y + size / 2:.1f}" r="{size * 0.48:.1f}"/></clipPath>'
        f'<image x="{x}" y="{y:.1f}" width="{size}" height="{size}" clip-path="url(#c)" '
        f'href="data:image/{mime};base64,{base64.b64encode(data).decode()}"/>'
    )


def save(name, theme, w, h, title, body):
    (here / f"{name}-{theme}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" fill="{THEMES[theme]["ink"]}" role="img">'
        f"<title>{html.escape(title)}</title>{body}</svg>\n"
    )


def picture(name, alt, size, base="."):
    return (
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base}/{name}-dark.svg">'
        f'<img alt="{html.escape(alt)}" src="{base}/{name}-light.svg" {size}></picture>'
    )


def read(file):
    blocks = [b.strip() for b in file.read_text().replace("'", "’").split("\n\n") if b.strip()]
    return blocks[0], blocks[1] if len(blocks) > 1 else ""


def draw_card(date, line, second):
    letters, bottom, size = headline(line.upper(), 0, 760)
    base = bottom + size * 0.22 + (SMALL * 1.3 if second else 0)
    top = base + SMALL * 0.9
    sign = top + ICON / 2 + SMALL * 0.35
    rest = path(second, SMALL, 4, base) if second else ""
    rest += path("— kanywst", SMALL, ICON + 24, sign) + path(date, SMALL, WIDTH - 4 - width(date) * SMALL, sign)
    for name, theme in THEMES.items():
        body = shiny(letters, base, theme) + rest + face(4, top, ICON)
        body += stars(theme["stars"], 0, bottom + 10, 34, [12, 16, 22, 30, 44])
        save(f"cards/{date}", name, WIDTH, top + ICON + 8, f"{line} {second}".strip() + " — kanywst", body)


def draw_row(date, line, second, period, current):
    letters, bottom, size = headline(line.upper(), 104, 190, 96)
    end = bottom + (66 if second else 0)
    for name, theme in THEMES.items():
        body = f'<rect width="{WIDTH}" height="3" fill="{theme["rule"]}"/>' + path(period, 36, 2, 66, theme["muted"])
        body += shiny(letters, bottom + size, theme) if current else letters
        body += path(second, 40, 2, end, theme["muted"]) if second else ""
        body += stars(theme["stars"], 90, bottom + 10, 22, [9, 12, 16, 24]) if current else ""
        save(f"list/{date}", name, WIDTH, end + 44, " ".join(filter(None, (line, second, period))), body)


entries = sorted((here / "lines").glob("????-??-??.md"), reverse=True)
rows, until = [], "now"
for file in entries:
    date, (line, second) = file.stem, read(file)
    if date not in BY_HAND and (until == "now" or not (here / f"cards/{date}-light.svg").exists()):
        draw_card(date, line, second)
    period = f"{date} – {until}"
    draw_row(date, line, second, period, until == "now")
    rows.append(f"[{picture(f'list/{date}', ' '.join(filter(None, (line, second, period))), 'width="100%"')}](./lines/{date}.md)")
    until = date

title, big = "kanywst said", 96
for name, theme in THEMES.items():
    save("assets/title", name, WIDTH, 150, title, face(0, 8, 124) + path(title, big, 150, 104))
    end = 4 + width("said") * SMALL + 18
    arrow = (
        f'<path d="M{end:.0f} 30h38m-14-14 14 14-14 14" fill="none" stroke="{theme["ink"]}" stroke-width="6"/>'
    )
    save("assets/link", name, end + 48, 58, "said", path("said", SMALL, 4, 44) + arrow)

(here / "README.md").write_text("\n\n".join([picture("assets/title", title, 'width="100%"'), *rows]) + "\n")

date, (line, second) = entries[0].stem, read(entries[0])
name, base = ("today", BY_HAND[date].rstrip("/")) if date in BY_HAND else (f"cards/{date}", "./said")
card = picture(name, f"{line} {second}".strip() + " — kanywst", 'width="100%"', base)
(here.parent / "README.md").write_text(
    (f"[{card}]({BY_HAND[date]})" if date in BY_HAND else card)
    + "\n\n["
    + picture("assets/link", "said", 'height="32"', "./said")
    + "](./said/)\n"
)

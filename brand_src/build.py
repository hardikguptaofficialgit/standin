"""Build the StandIn brand assets.

The mark is drawn, not sourced: a soft silhouette (head and shoulders) with a lilac echo of
itself offset down and to the right, which is the name: a version of you standing behind you.

Everything is geometry in a 100 unit box, so the same shape renders at 16 px and at 1024 px.

    python3 brand_src/build.py            # writes web/public/brand + web/public/manifest.webmanifest
    python3 brand_src/build.py /tmp/out   # writes somewhere else, for a look
"""
import io
import json
import os
import shutil
import subprocess
import sys

from PIL import Image

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "web", "public", "brand")
OUT = os.path.abspath(OUT)
os.makedirs(OUT, exist_ok=True)

LILAC = "#B9A6F2"
LILAC_DEEP = "#7C63C9"
INK = "#1C1A24"
PAPER = "#F6F1FB"
CANVAS = "#F5F1EA"
NAME = "StandIn"
TAGLINE = "A version of you, on call."

HEAD = '<circle cx="42" cy="34" r="17"/>'
BODY = '<path d="M14 96 A4 4 0 0 0 18 100 H66 A4 4 0 0 0 70 96 V78 A28 28 0 0 0 14 78 Z"/>'


def bust(ink=INK, shadow=LILAC, dx=11, dy=8):
    """The silhouette with its echo. Both are one union shape: head plus shoulders."""
    return (
        f'<g transform="translate({dx} {dy})" fill="{shadow}">{HEAD}{BODY}</g>'
        f'<g fill="{ink}">{HEAD}{BODY}</g>'
    )


def svg(body, w, h, vb):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{vb}" '
        f'role="img" aria-label="{NAME}">{body}</svg>'
    )


def mark(ink=INK, shadow=LILAC):
    return svg(f'<g transform="translate(12.8 -43.5) scale(5.12)">{bust(ink, shadow)}</g>', 512, 512, "0 0 512 512")


def icon_body(ink=INK, shadow=LILAC, bg=PAPER, scale=4.0, radius=112):
    return (
        f'<rect width="512" height="512" rx="{radius}" fill="{bg}"/>'
        f'<g transform="translate(56 56) scale({scale})"><g transform="translate(2.5 -8.5)">{bust(ink, shadow)}</g></g>'
    )


def icon(ink=INK, shadow=LILAC, bg=PAPER, scale=4.0, radius=112):
    return svg(icon_body(ink, shadow, bg, scale, radius), 512, 512, "0 0 512 512")


def wordmark(fg=INK, ink=INK, shadow=LILAC):
    body = (
        f'<g transform="translate(10 6) scale(0.52)"><g transform="translate(2.5 -8.5)">{bust(ink, shadow)}</g></g>'
        f'<text x="60" y="45" font-family="Georgia, DejaVu Serif, serif" font-size="40" '
        f'fill="{fg}" letter-spacing="-0.8">{NAME}</text>'
    )
    return svg(body, 220, 64, "0 0 220 64")


def og():
    body = (
        f'<rect width="1200" height="630" fill="{CANVAS}"/>'
        f'<line x1="80" y1="96" x2="1120" y2="96" stroke="#DCD4C6"/>'
        f'<line x1="80" y1="534" x2="1120" y2="534" stroke="#DCD4C6"/>'
        f'<g transform="translate(740 150) scale(0.664)">{icon_body()}</g>'
        f'<text x="80" y="300" font-family="Georgia, DejaVu Serif, serif" font-size="160" fill="{INK}" letter-spacing="-4">{NAME}</text>'
        f'<text x="84" y="376" font-family="Helvetica, DejaVu Sans, sans-serif" font-size="36" fill="#55516A">{TAGLINE}</text>'
        f'<text x="84" y="580" font-family="Helvetica, DejaVu Sans, sans-serif" font-size="24" fill="#7A7690">'
        f'Voice and language by Sarvam  /  Hindi, Hinglish, Tamil, English</text>'
    )
    return svg(body, 1200, 630, "0 0 1200 630")


def write(name, text):
    with open(os.path.join(OUT, name), "w") as f:
        f.write(text)


def png(svg_text, path, size):
    """Render through librsvg (ImageMagick's SVG delegate), so the PNG is the SVG."""
    tmp = os.path.join("/tmp", "_brand_render.svg")
    with open(tmp, "w") as f:
        f.write(svg_text)
    subprocess.run(["magick", "-background", "none", tmp, "-resize", f"{size}x{size}", path], check=True)
    if not os.path.exists(path):
        raise SystemExit(f"render failed: {path}")


write("mark.svg", mark())
write("mark-mono.svg", mark(INK, INK))
write("mark-dark.svg", mark("#F5F1EA", LILAC))
write("icon.svg", icon())
write("wordmark-light.svg", wordmark(INK, INK, LILAC))
write("wordmark-dark.svg", wordmark("#F5F1EA", "#F5F1EA", LILAC))
write("og.svg", og())

png(mark(), os.path.join(OUT, "mark.png"), 1024)
png(mark(), os.path.join(OUT, "mark-512.png"), 512)
png(icon(), os.path.join(OUT, "icon-512.png"), 512)
png(icon(), os.path.join(OUT, "icon-192.png"), 192)
png(icon(), os.path.join(OUT, "apple-touch-icon.png"), 180)
png(icon(bg=PAPER, scale=3.2, radius=0), os.path.join(OUT, "icon-maskable-512.png"), 512)
png(og(), os.path.join(OUT, "og.png"), 1200)

ico_src = Image.open(io.BytesIO(open(os.path.join(OUT, "icon-512.png"), "rb").read())).convert("RGBA")
ico_src.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])

manifest_path = os.path.join(os.path.dirname(OUT), "manifest.webmanifest")
json.dump(
    {
        "name": NAME,
        "short_name": NAME,
        "description": TAGLINE,
        "start_url": "/",
        "display": "standalone",
        "background_color": CANVAS,
        "theme_color": CANVAS,
        "icons": [
            {"src": "/brand/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/brand/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "/brand/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": "/brand/icon.svg", "sizes": "any", "type": "image/svg+xml"},
        ],
    },
    open(manifest_path, "w"),
    indent=1,
)

# A contact sheet so the whole set can be looked at in one image.
from PIL import ImageDraw, ImageFont

SHEET_W, SHEET_H = 1400, 1180
sheet = Image.new("RGB", (SHEET_W, SHEET_H), CANVAS)
draw = ImageDraw.Draw(sheet)
try:
    label_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
except Exception:
    label_font = ImageFont.load_default()


def label(text, xy, fill="#6B677E"):
    draw.text(xy, text, font=label_font, fill=fill)


def place(path, xy, size, text=""):
    im = Image.open(path).convert("RGBA")
    im.thumbnail(size, Image.LANCZOS)
    sheet.paste(im, xy, im)
    if text:
        label(text, (xy[0], xy[1] + im.height + 8))
    return im


place(os.path.join(OUT, "mark-512.png"), (50, 60), (300, 300), "mark.svg  512")
place(os.path.join(OUT, "icon-512.png"), (420, 60), (300, 300), "icon.svg  app icon")
place(os.path.join(OUT, "apple-touch-icon.png"), (800, 60), (150, 150), "apple-touch 180")
for k, size in enumerate((48, 32, 16)):
    small = ico_src.resize((size, size), Image.LANCZOS)
    x = 1000 + k * 90
    sheet.paste(small, (x, 70 + (48 - size)), small)
    label(f"{size}px", (x, 140))

dark_box = Image.new("RGB", (360, 240), INK)
sheet.paste(dark_box, (50, 440))
png(mark("#F5F1EA", LILAC), "/tmp/_mark_dark_512.png", 200)
dm = Image.open("/tmp/_mark_dark_512.png").convert("RGBA")
sheet.paste(dm, (130, 460), dm)
label("mark-dark.svg on ink", (50, 690))

png(open(os.path.join(OUT, "wordmark-light.svg")).read(), "/tmp/_wm_light.png", 300)
wm = Image.open("/tmp/_wm_light.png").convert("RGBA")
sheet.paste(wm, (470, 470), wm)
label("wordmark-light.svg", (470, 690))

dark_box2 = Image.new("RGB", (420, 150), INK)
sheet.paste(dark_box2, (800, 440))
png(open(os.path.join(OUT, "wordmark-dark.svg")).read(), "/tmp/_wm_dark.png", 300)
wd = Image.open("/tmp/_wm_dark.png").convert("RGBA")
sheet.paste(wd, (860, 490), wd)
label("wordmark-dark.svg on ink", (800, 690))

place(os.path.join(OUT, "og.png"), (50, 740), (760, 400), "og.png  1200x630")
label("mark on paper", (860, 740))
place(os.path.join(OUT, "icon-192.png"), (860, 765), (96, 96))
place(os.path.join(OUT, "icon-maskable-512.png"), (1000, 765), (96, 96))
label("icon 192 / maskable 512", (860, 880))
sheet.save(os.path.join(OUT, "logo-sheet.png"))
print("wrote", OUT)

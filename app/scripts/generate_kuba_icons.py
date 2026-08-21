#!/usr/bin/env python3
from PIL import Image, ImageDraw, ImageFont
import os

OUTDIR = os.path.join(os.path.dirname(__file__), '..', 'app', 'static', 'icons')
OUTDIR = os.path.abspath(OUTDIR)
os.makedirs(OUTDIR, exist_ok=True)

BG = (139, 38, 53)  # #8B2635
FG = (255, 255, 255)
TEXT = "KUBA"

SIZES = [16, 32, 48, 72, 96, 128, 144, 152, 192, 256, 384, 512]

# Try common fonts
FONT_NAMES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
FONT_PATH = None
for p in FONT_NAMES:
    if os.path.exists(p):
        FONT_PATH = p
        break

if FONT_PATH is None:
    raise SystemExit("No TTF font found; please install DejaVuSans or provide a TTF path.")

for s in SIZES:
    img = Image.new('RGBA', (s, s), BG)
    draw = ImageDraw.Draw(img)

    # choose font size to fit width with margin
    # start big and decrease until fits
    margin = int(s * 0.12)
    max_w = s - margin*2
    max_h = s - margin*2

    fontsize = s
    font = ImageFont.truetype(FONT_PATH, fontsize)

    def measure(text, font, draw):
        if hasattr(draw, 'textbbox'):
            bbox = draw.textbbox((0,0), text, font=font)
            return bbox[2]-bbox[0], bbox[3]-bbox[1]
        if hasattr(draw, 'textsize'):
            return draw.textsize(text, font=font)
        # fallback
        mask = font.getmask(text)
        return mask.size

    w, h = measure(TEXT, font, draw)
    while (w > max_w or h > max_h) and fontsize > 6:
        fontsize -= 2
        font = ImageFont.truetype(FONT_PATH, fontsize)
        w, h = measure(TEXT, font, draw)

    # center the text (one line)
    x = (s - w) / 2
    y = (s - h) / 2
    draw.text((x, y), TEXT, font=font, fill=FG)

    outpath = os.path.join(OUTDIR, f"icon-{s}x{s}.png")
    # also create some common filenames
    if s == 16:
        outpath = os.path.join(OUTDIR, "favicon-16x16.png")
    if s == 32:
        outpath = os.path.join(OUTDIR, "favicon-32x32.png")
    if s == 72:
        outpath = os.path.join(OUTDIR, "icon-72x72.png")
    if s == 96:
        outpath = os.path.join(OUTDIR, "icon-96x96.png")
    if s == 128:
        outpath = os.path.join(OUTDIR, "icon-128x128.png")
    if s == 144:
        outpath = os.path.join(OUTDIR, "icon-144x144.png")
    if s == 152:
        outpath = os.path.join(OUTDIR, "icon-152x152.png")
    if s == 192:
        outpath = os.path.join(OUTDIR, "icon-192x192.png")
    if s == 384:
        outpath = os.path.join(OUTDIR, "icon-384x384.png")
    if s == 512:
        outpath = os.path.join(OUTDIR, "icon-512x512.png")

    img.save(outpath)

# apple-touch-icon (180x180 commonly)
apple_path = os.path.join(OUTDIR, 'apple-touch-icon.png')
img = Image.new('RGBA', (180, 180), BG)
draw = ImageDraw.Draw(img)
fontsize = 140
font = ImageFont.truetype(FONT_PATH, fontsize)
w, h = measure(TEXT, font, draw)
while (w > 180 - 30 or h > 180 - 30) and fontsize > 6:
    fontsize -= 2
    font = ImageFont.truetype(FONT_PATH, fontsize)
    w, h = measure(TEXT, font, draw)
x = (180 - w) / 2
y = (180 - h) / 2
draw.text((x, y), TEXT, font=font, fill=FG)
img.save(apple_path)

print('Icons generated in', OUTDIR)

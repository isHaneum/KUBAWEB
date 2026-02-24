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


def measure_text(draw, text, font):
    if hasattr(draw, 'textbbox'):
        bbox = draw.textbbox((0,0), text, font=font)
        return bbox[2]-bbox[0], bbox[3]-bbox[1]
    if hasattr(draw, 'textsize'):
        return draw.textsize(text, font=font)
    mask = font.getmask(text)
    return mask.size

for s in SIZES:
    img = Image.new('RGBA', (s, s), BG)
    draw = ImageDraw.Draw(img)

    # find maximum font size that fits height
    fontsize = int(s * 0.6)
    font = ImageFont.truetype(FONT_PATH, fontsize)
    w, h = measure_text(draw, TEXT, font)
    while h > s - int(s*0.18) and fontsize > 6:
        fontsize -= 2
        font = ImageFont.truetype(FONT_PATH, fontsize)
        w, h = measure_text(draw, TEXT, font)

    # now compute letter widths and add small tracking to fit width
    letters = list(TEXT)
    letter_sizes = [measure_text(draw, ch, font) for ch in letters]
    total_letters_width = sum(wc for wc, hc in letter_sizes)
    # start with small tracking
    tracking = 0
    max_tracking = max(0, int((s - 2*int(s*0.12) - total_letters_width) / (len(letters)-1))) if len(letters)>1 else 0
    # allow up to max_tracking, but shrink font if too big
    while total_letters_width + tracking*(len(letters)-1) > s - 2*int(s*0.12) and fontsize > 6:
        fontsize -= 1
        font = ImageFont.truetype(FONT_PATH, fontsize)
        letter_sizes = [measure_text(draw, ch, font) for ch in letters]
        total_letters_width = sum(wc for wc, hc in letter_sizes)
        max_tracking = max(0, int((s - 2*int(s*0.12) - total_letters_width) / (len(letters)-1)))

    # pick tracking to center text
    if len(letters) > 1:
        tracking = max(0, int((s - 2*int(s*0.12) - total_letters_width) / (len(letters)-1)))
    else:
        tracking = 0

    total_width = total_letters_width + tracking*(len(letters)-1)
    x = (s - total_width) / 2
    y = (s - h) / 2

    # draw letters individually to guarantee single line
    for i, ch in enumerate(letters):
        draw.text((x, y), ch, font=font, fill=FG)
        wch, hch = letter_sizes[i]
        x += wch + tracking

    outpath = os.path.join(OUTDIR, f"icon-{s}x{s}-v2.png")
    img.save(outpath)

# apple-touch-icon
s = 180
img = Image.new('RGBA', (s, s), BG)
draw = ImageDraw.Draw(img)
fontsize = 120
font = ImageFont.truetype(FONT_PATH, fontsize)
w, h = measure_text(draw, TEXT, font)
while h > s - 30 and fontsize > 6:
    fontsize -= 2
    font = ImageFont.truetype(FONT_PATH, fontsize)
    w, h = measure_text(draw, TEXT, font)
letters = list(TEXT)
letter_sizes = [measure_text(draw, ch, font) for ch in letters]
total_letters_width = sum(wc for wc, hc in letter_sizes)
tracking = max(0, int((s - 60 - total_letters_width) / (len(letters)-1))) if len(letters)>1 else 0
x = (s - (total_letters_width + tracking*(len(letters)-1))) / 2
y = (s - h) / 2
for i, ch in enumerate(letters):
    draw.text((x, y), ch, font=font, fill=FG)
    wch, hch = letter_sizes[i]
    x += wch + tracking
apple_path = os.path.join(OUTDIR, 'apple-touch-icon-v2.png')
img.save(apple_path)

print('v2 icons written to', OUTDIR)

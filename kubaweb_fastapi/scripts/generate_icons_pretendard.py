#!/usr/bin/env python3
"""
KUBA PWA 아이콘 생성기
- Pretendard Bold 폰트 사용
- 정확한 가운데 정렬 (수평 + 수직)
- 크림슨 배경 + 흰색 KUBA 텍스트
"""
from PIL import Image, ImageDraw, ImageFont
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.join(SCRIPT_DIR, '..')
OUTDIR = os.path.join(BASE_DIR, 'app', 'static', 'icons')
FONT_PATH = os.path.join(BASE_DIR, 'app', 'static', 'fonts', 'Pretendard-Bold.otf')

os.makedirs(OUTDIR, exist_ok=True)

BG = (139, 38, 53)       # #8B2635 크림슨
FG = (255, 255, 255)      # 흰색
TEXT = "KUBA"

SIZES = {
    'icon-16x16-v2.png': 16,
    'icon-32x32-v2.png': 32,
    'icon-48x48-v2.png': 48,
    'icon-72x72-v2.png': 72,
    'icon-96x96-v2.png': 96,
    'icon-128x128-v2.png': 128,
    'icon-144x144-v2.png': 144,
    'icon-152x152-v2.png': 152,
    'icon-192x192-v2.png': 192,
    'icon-256x256-v2.png': 256,
    'icon-384x384-v2.png': 384,
    'icon-512x512-v2.png': 512,
    'apple-touch-icon-v2.png': 180,
}


def measure(draw, text, font):
    """텍스트 바운딩 박스 측정 (Pillow 버전 호환)"""
    bbox = draw.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    # 좌상단 오프셋 (ascender 등으로 인한 y 오프셋 보정)
    x_off = bbox[0]
    y_off = bbox[1]
    return w, h, x_off, y_off


def make_icon(size, filename):
    img = Image.new('RGBA', (size, size), BG)
    draw = ImageDraw.Draw(img)

    # 폰트 사이즈: 이미지 너비의 ~88% 차지하도록 (좌우에 딱 맞게)
    target_w = size * 0.88
    fontsize = int(size * 0.7)

    # 이진 탐색으로 적절한 폰트 크기 찾기
    lo, hi = max(6, fontsize // 3), fontsize * 2
    best_size = lo
    for _ in range(30):
        mid = (lo + hi) // 2
        if mid < 6:
            break
        font = ImageFont.truetype(FONT_PATH, mid)
        w, h, _, _ = measure(draw, TEXT, font)
        if w <= target_w:
            best_size = mid
            lo = mid + 1
        else:
            hi = mid - 1

    font = ImageFont.truetype(FONT_PATH, best_size)
    w, h, x_off, y_off = measure(draw, TEXT, font)

    # 정가운데 배치 (바운딩 박스 오프셋 보정)
    x = (size - w) / 2 - x_off
    y = (size - h) / 2 - y_off

    draw.text((x, y), TEXT, font=font, fill=FG)

    outpath = os.path.join(OUTDIR, filename)
    img.save(outpath, 'PNG')
    print(f'  {filename:30s} {size}x{size}  font={best_size}px  text={w}x{h}')


print(f'Font: {FONT_PATH}')
print(f'Output: {OUTDIR}')
print()

for fname, sz in sorted(SIZES.items(), key=lambda x: x[1]):
    make_icon(sz, fname)

print(f'\nDone — {len(SIZES)} icons generated.')

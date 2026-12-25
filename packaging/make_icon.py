"""Draws launcher/assets/icon-*.png and icon.ico (the web app's icon.svg by hand, so that no SVG renderer is needed).

    python packaging/make_icon.py        needs Pillow; run it after changing the picture and commit the results"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / 'launcher' / 'assets'
SIZES = (16, 32, 48, 64, 96, 128, 256)


def draw(size):
    over = 8                                    # drawn larger, then scaled down for smooth edges
    k = size * over / 32
    im = Image.new('RGBA', (size * over,) * 2)
    d = ImageDraw.Draw(im)

    def line(points, colour, width):
        pts = [(x * k, y * k) for x, y in points]
        d.line(pts, colour, round(width * k), 'curve')
        for x, y in pts:
            r = width * k / 2
            d.ellipse((x - r, y - r, x + r, y + r), colour)
    d.rounded_rectangle((0, 0, size * over - 1, size * over - 1), 6 * k, '#142025')
    line([(5, 26), (27, 26)], '#5d7a80', 1.6)
    line([(5, 21), (11, 12), (16, 17), (21, 7), (27, 21)], '#d6b06a', 2.4 if size > 16 else 3)
    return im.resize((size, size), Image.LANCZOS)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    images = {n: draw(n) for n in SIZES}
    for n, im in images.items():
        im.save(OUT / f'icon-{n}.png', optimize=True)
    images[256].save(OUT / 'icon.ico', sizes=[(n, n) for n in SIZES], append_images=[images[n] for n in SIZES[:-1]])


if __name__ == '__main__':
    main()

"""Builds the globe's land mask from the PALEOMAP PaleoCoastlines.

Usage: python3 make_globe_mask.py <paleoCoastlines repo> <age in Ma> <out.png>
Needs pyshp, numpy, Pillow and scipy. Data: https://github.com/adamkocsis/2019-07-04_paleoCoastlines

Equirectangular, longitude -180..180 left to right, latitude 90..-90 top to bottom.
R = land, G = land or shallow shelf, B = land within COAST_DEGREES of water.
"""

import sys

import numpy as np
import shapefile
from PIL import Image, ImageDraw
from scipy import ndimage

WIDTH, HEIGHT, OVER = 2048, 1024, 2
COAST_DEGREES = 5.0


def rings(shape):
    ends = list(shape.parts[1:]) + [len(shape.points)]
    return [shape.points[a:b] for a, b in zip(shape.parts, ends)]


def raster(path):
    size = (WIDTH * OVER, HEIGHT * OVER)
    total = np.zeros((size[1], size[0]), bool)
    for shape in shapefile.Reader(path).shapes():
        # Rings of one record combine even-odd, so its holes stay holes.
        record = np.zeros_like(total)
        for ring in rings(shape):
            layer = Image.new("1", size, 0)
            ImageDraw.Draw(layer).polygon(
                [((x + 180) / 360 * size[0], (90 - y) / 180 * size[1]) for x, y in ring], fill=1
            )
            record ^= np.asarray(layer)
        total |= record
    image = Image.fromarray((total * 255).astype(np.uint8))
    return np.asarray(image.resize((WIDTH, HEIGHT), Image.BOX))


def main():
    repo, age, out = sys.argv[1:4]
    base = f"{repo}/data/PaleoMAP/2020-08-10_v7"
    land = raster(f"{base}/CS/{age}Ma_CS_v7.shp")
    shelf = np.maximum(land, raster(f"{base}/CM/{age}Ma_CM_v7.shp"))
    # Wrap east and west so the date line is not treated as an edge.
    wide = np.pad(land > 127, ((0, 0), (WIDTH // 4, WIDTH // 4)), mode="wrap")
    inland = ndimage.distance_transform_edt(wide)[:, WIDTH // 4 : -WIDTH // 4]
    coast = ((land > 127) & (inland * 360 / WIDTH <= COAST_DEGREES)) * 255
    Image.fromarray(np.dstack([land, shelf, coast.astype(np.uint8)])).save(out, optimize=True)


if __name__ == "__main__":
    main()

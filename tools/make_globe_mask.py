"""Builds the globe's coastline frames from the PALEOMAP PaleoCoastlines.

Usage: python3 make_globe_mask.py <paleoCoastlines repo> <out directory>
Needs pyshp, numpy, Pillow and scipy. Data: https://github.com/adamkocsis/2019-07-04_paleoCoastlines

One <age>.png for every age the source has from OLDEST to YOUNGEST (about every 5 million years,
with gaps); list them in GlobeConfig.FRAMES. Equirectangular, longitude -180..180 left to right, latitude 90..-90 top to bottom.
R = distance to the coast of the land, G = the same for land or shallow shelf: 0.5 is the
coast, higher is inside, REACH_DEGREES from it is 0 or 1. Blending two ages therefore moves
the coast between them. B = land within COAST_DEGREES of water.
"""

import pathlib
import re
import sys

import numpy as np
import shapefile
from PIL import Image, ImageDraw
from scipy import ndimage

WIDTH, HEIGHT, OVER = 1024, 512, 4
OLDEST, YOUNGEST = 220, 80
REACH_DEGREES = 12.0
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


def degrees_from(cells):
    """For every cell, how far the nearest false cell is; east and west wrap around."""
    wide = np.pad(cells, ((0, 0), (WIDTH // 4, WIDTH // 4)), mode="wrap")
    return ndimage.distance_transform_edt(wide)[:, WIDTH // 4 : -WIDTH // 4] * 360 / WIDTH


def signed(cover):
    inside = cover > 127
    distance = degrees_from(inside) - degrees_from(~inside)
    # Half a cell off each side, so the coast falls between the two cells.
    distance -= np.sign(distance) * 180 / WIDTH
    return np.clip(127.5 + distance / REACH_DEGREES * 127.5, 0, 255).astype(np.uint8)


def frame(base, age):
    land = raster(f"{base}/CS/{age}Ma_CS_v7.shp")
    shelf = np.maximum(land, raster(f"{base}/CM/{age}Ma_CM_v7.shp"))
    coast = ((land > 127) & (degrees_from(land > 127) <= COAST_DEGREES)) * 255
    return np.dstack([signed(land), signed(shelf), coast.astype(np.uint8)])


def main():
    repo, out = sys.argv[1:3]
    base = f"{repo}/data/PaleoMAP/2020-08-10_v7"
    names = [re.match(r"(\d+)Ma_", path.name) for path in pathlib.Path(base, "CS").glob("*.shp")]
    for age in sorted((int(name[1]) for name in names if name), reverse=True):
        if not YOUNGEST <= age <= OLDEST:
            continue
        Image.fromarray(frame(base, age)).save(f"{out}/{age}.png", optimize=True)
        print(age)


if __name__ == "__main__":
    main()

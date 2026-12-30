"""Compare the saved LOD0 side silhouette against the supplied reference.

Usage:
    python3 05_reference_overlay.py /path/to/reference.png

Output:
    ../work/overlay.png

The reference faces left and is mirrored for correspondence with the
model's +Y-forward side view. Projection is strictly orthographic, with
no depth-dependent magnification and no camera pitch.

No renderer is invoked. The outline is the union of the actual projected
LOD0 triangles, including the closed jaw, eyes, teeth and claws.
"""
import sys
import argparse
import time
from pathlib import Path

import bpy
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageChops

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BLEND = ROOT / "source" / "coelophysis.blend"
WORK = ROOT / "work"
OUTPUT = WORK / "overlay.png"

REFERENCE_SIZE = (2576, 904)
REFERENCE_SNOUT_X = 48.
REFERENCE_TAIL_X = 2500.
REFERENCE_GROUND_Y = 828.

MODEL_SNOUT_Y = 1.050
MODEL_TAIL_Y = -1.350
MODEL_LENGTH = 2.400

PIXELS_PER_METRE = (
    (REFERENCE_TAIL_X-REFERENCE_SNOUT_X)/MODEL_LENGTH
)

# ImageOps.mirror maps an original pixel centre x to W-1-x.
MIRRORED_SNOUT_X = REFERENCE_SIZE[0]-1-REFERENCE_SNOUT_X
MIRRORED_TAIL_X = REFERENCE_SIZE[0]-1-REFERENCE_TAIL_X

# The output remains at the original calibrated resolution. Supersampling
# is used only while rasterizing the silhouette and its outline.
SUPERSAMPLE = 3
OUTLINE_RGB = (0, 204, 226)
HALO_RGB = (2, 41, 65)


def parse_args():
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--")+1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path,
                        help="original left-facing reference image")
    return parser.parse_args(argv)


def load_reference(path):
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image)
        incoming = image.size
        rgba = image.convert("RGBA")
        backdrop = Image.new("RGBA", incoming, (255, 255, 255, 255))
        backdrop.alpha_composite(rgba)
        image = backdrop.convert("RGB")

    if image.size != REFERENCE_SIZE:
        old_ratio = image.width/image.height
        target_ratio = REFERENCE_SIZE[0]/REFERENCE_SIZE[1]
        discrepancy = abs(old_ratio/target_ratio-1.)
        if discrepancy > .012:
            raise ValueError(
                "Reference aspect ratio does not match the calibrated "
                "2576x904 canvas. Supply the uncropped original or an "
                "aspect-preserving resize. Received %dx%d." % incoming)
        print("Normalizing reference from %dx%d to %dx%d" %
              (*incoming, *REFERENCE_SIZE), flush=True)
        image = image.resize(REFERENCE_SIZE, Image.Resampling.LANCZOS)
    return ImageOps.mirror(image)


def world_mesh(obj):
    me = obj.data
    me.calc_loop_triangles()
    coords = np.empty(len(me.vertices)*3, np.float32)
    me.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3).astype(np.float64)

    matrix = np.asarray(obj.matrix_world, np.float64)
    coords = coords@matrix[:3, :3].T+matrix[:3, 3]

    f = np.empty(len(me.loop_triangles)*3, np.int32)
    me.loop_triangles.foreach_get("vertices", f)
    return coords, f.reshape(-1, 3)


def project(vertices):
    """Project from +X, with +Y to the right and +Z upwards."""
    px = MIRRORED_SNOUT_X+(vertices[:, 1]-MODEL_SNOUT_Y)*PIXELS_PER_METRE
    py = REFERENCE_GROUND_Y-vertices[:, 2]*PIXELS_PER_METRE
    return np.column_stack((px, py))


def rasterize_lod0():
    if not BLEND.is_file():
        raise FileNotFoundError("Missing game asset: "+str(BLEND))
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))

    collection = bpy.data.collections.get("LOD0")
    if collection is None:
        raise RuntimeError("No LOD0 collection in "+str(BLEND))
    collection.hide_viewport = False

    jaw = bpy.data.objects.get("LOD0_Mandible")
    if jaw is None:
        raise RuntimeError("LOD0_Mandible was not found.")
    jaw.rotation_mode = 'XYZ'
    jaw.rotation_euler.x = 0.
    bpy.context.view_layer.update()

    width, height = REFERENCE_SIZE
    ss = SUPERSAMPLE
    mask = Image.new("L", (width*ss, height*ss), 0)
    draw = ImageDraw.Draw(mask)

    triangle_count = 0
    object_count = 0
    min_xyz = np.full(3, np.inf)
    max_xyz = np.full(3, -np.inf)
    min_uv = np.full(2, np.inf)
    max_uv = np.full(2, -np.inf)

    for obj in collection.all_objects:
        if obj.type != 'MESH':
            continue
        v, f = world_mesh(obj)
        if not len(f):
            continue
        if not np.isfinite(v).all():
            raise RuntimeError("Non-finite coordinates on "+obj.name)
        uv = project(v)
        min_xyz = np.minimum(min_xyz, v.min(axis=0))
        max_xyz = np.maximum(max_xyz, v.max(axis=0))
        min_uv = np.minimum(min_uv, uv.min(axis=0))
        max_uv = np.maximum(max_uv, uv.max(axis=0))

        # Pixel centres on the supersampled canvas.
        pos = np.rint((uv+.5)*ss-.5).astype(np.int32)

        # All projected triangles contribute to the union. There is no
        # backface culling, material dependence or accidental internal line.
        projected = pos[f].reshape(-1, 6)
        for tri in projected.tolist():
            draw.polygon(tri, fill=255)

        triangle_count += len(f)
        object_count += 1

    if triangle_count == 0:
        raise RuntimeError("LOD0 contains no rasterizable triangles.")
    if mask.getbbox() is None:
        raise RuntimeError("Empty projected silhouette.")

    length = max_xyz[1]-min_xyz[1]
    print("LOD0: %d mesh objects, %d triangles" %
          (object_count, triangle_count))
    print("World bounds:", np.round(min_xyz, 6), "..", np.round(max_xyz, 6))
    print("Projected pixel bounds:", np.round(min_uv, 3), "..",
          np.round(max_uv, 3))
    print("Horizontal model length: %.6f m" % length)
    print("Pixel calibration: %.6f px/m; mirrored tail x=%.1f, "
          "snout x=%.1f, ground y=%.1f" %
          (PIXELS_PER_METRE, MIRRORED_TAIL_X, MIRRORED_SNOUT_X,
           REFERENCE_GROUND_Y))

    # Measurements are diagnostic only. Never rescale the mesh to conceal
    # a discrepancy between the saved model and the reference calibration.
    if abs(length-MODEL_LENGTH) > .0005:
        print("WARNING: model length differs from the 2.400 m calibration.")
    if abs(min_xyz[2]) > .0005:
        print("WARNING: model sole is not on the calibrated ground plane.")

    return mask


def edge_mask(mask, radius):
    """Morphological silhouette boundary, including spaces between limbs."""
    kernel = 2*radius+1
    outer = mask.filter(ImageFilter.MaxFilter(kernel))
    inner = mask.filter(ImageFilter.MinFilter(kernel))
    return ImageChops.subtract(outer, inner)


def composite_outline(reference, mask):
    # Dark hairline backing keeps the cyan readable over both the white
    # paper and the dark pigment of the supplied illustration.
    broad = edge_mask(mask, 5)
    narrow = edge_mask(mask, 3)

    broad = broad.resize(REFERENCE_SIZE, Image.Resampling.LANCZOS)
    narrow = narrow.resize(REFERENCE_SIZE, Image.Resampling.LANCZOS)
    broad = broad.point(lambda p: round(p*.83))
    narrow = narrow.point(lambda p: round(p*.98))

    halo = Image.new("RGB", REFERENCE_SIZE, HALO_RGB)
    line = Image.new("RGB", REFERENCE_SIZE, OUTLINE_RGB)
    out = Image.composite(halo, reference, broad)
    return Image.composite(line, out, narrow)


def main():
    args = parse_args()
    path = args.reference.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError("Missing reference: "+str(path))

    start = time.monotonic()
    reference = load_reference(path)
    silhouette = rasterize_lod0()
    overlay = composite_outline(reference, silhouette)

    WORK.mkdir(parents=True, exist_ok=True)
    overlay.save(OUTPUT, format="PNG", compress_level=3)

    print("Wrote", OUTPUT, flush=True)
    print("Overlay elapsed %.2fs" % (time.monotonic()-start), flush=True)


if __name__ == "__main__":
    main()

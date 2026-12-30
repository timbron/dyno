"""Fast Cycles CPU animation inspection with a 10 cm contact grid.

Examples:
    python3 12_anim_render.py --clip walk --view side --sheet
    python3 12_anim_render.py --clip run --view front --sheet
    python3 12_anim_render.py --clip death --view three_quarter --sheet
    python3 12_anim_render.py --clip bite --video --threads 4

Sheets: ../work/<clip>_<view>_sheet.png
Frames: ../work/frames/<clip>/0001.png, 0002.png, ...
"""
import sys
import math
import time
import argparse
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw

from coelo_rig import (
    RIGGED, WORK, FPS, CLIPS, LOOPS, DURATIONS,
    WALK_SPEED, RUN_SPEED, activate_action, set_time
)


def parse_args():
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--")+1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clip", required=True, choices=CLIPS)
    parser.add_argument("--view", choices=("side", "three_quarter", "front"),
                        default="side")
    parser.add_argument("--sheet", action="store_true")
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--samples", type=int, default=None)
    parser.add_argument("--lod", type=int, choices=(0, 1, 2), default=0)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--no-denoise", action="store_true")
    args = parser.parse_args(argv)
    if not args.sheet and not args.video:
        args.sheet = True
    if args.threads < 1:
        parser.error("--threads must be positive")
    if args.samples is not None and args.samples < 1:
        parser.error("--samples must be positive")
    if args.width is not None and args.width < 160:
        parser.error("--width must be at least 160")
    return args


def grid_material():
    mat = bpy.data.materials.new("Animation contact grid")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bs = nodes.get("Principled BSDF")
    bs.inputs["Roughness"].default_value = .96
    if "Specular IOR Level" in bs.inputs:
        bs.inputs["Specular IOR Level"].default_value = .08
    coord = nodes.new("ShaderNodeTexCoord")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coord.outputs["Object"], sep.inputs[0])

    def math_node(operation, a, b=None):
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        links.new(a, node.inputs[0])
        if b is not None:
            if isinstance(b, bpy.types.NodeSocket):
                links.new(b, node.inputs[1])
            else:
                node.inputs[1].default_value = b
        return node.outputs[0]

    def grid(period, thickness):
        lines = []
        for axis in ("X", "Y"):
            distance = math_node("PINGPONG", sep.outputs[axis], period*.5)
            lines.append(math_node("LESS_THAN", distance, thickness))
        return math_node("MAXIMUM", lines[0], lines[1])

    fine = grid(.10, .00175)
    strong = grid(.50, .0025)
    a = nodes.new("ShaderNodeMixRGB")
    a.inputs[1].default_value = (.27, .263, .233, 1.)
    a.inputs[2].default_value = (.137, .142, .129, 1.)
    links.new(fine, a.inputs[0])
    b = nodes.new("ShaderNodeMixRGB")
    links.new(a.outputs[0], b.inputs[1])
    b.inputs[2].default_value = (.074, .086, .082, 1.)
    links.new(strong, b.inputs[0])
    links.new(b.outputs[0], bs.inputs["Base Color"])
    return mat


def ground_plane(scene):
    mesh = bpy.data.meshes.new("Grid")
    mesh.from_pydata([
        (-80., -80., -.00055), (80., -80., -.00055),
        (80., 80., -.00055), (-80., 80., -.00055)],
        [], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new("10 cm grid", mesh)
    scene.collection.objects.link(obj)
    mesh.materials.append(grid_material())
    return obj


def point_at(obj, target):
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat(
        '-Z', 'Y').to_euler()


def lighting(scene):
    world = bpy.data.worlds.new("Animation preview sky")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (.53, .59, .68, 1.)
    bg.inputs["Strength"].default_value = .72
    scene.world = world
    light = bpy.data.lights.new("Soft sun", type='SUN')
    light.energy = 2.3
    light.angle = math.radians(10.)
    light.color = (1., .932, .835)
    obj = bpy.data.objects.new("Soft sun", light)
    scene.collection.objects.link(obj)
    obj.location = (3.5, 2.4, 5.1)
    point_at(obj, (0., 0., .30))


def camera(scene, view, clip):
    data = bpy.data.cameras.new("Animation camera")
    obj = bpy.data.objects.new("Animation camera", data)
    scene.collection.objects.link(obj)
    scene.camera = obj
    data.type = 'ORTHO'
    data.sensor_fit = 'HORIZONTAL'
    data.clip_start = .005
    data.clip_end = 200.
    target = Vector((.0, -.125, .344))
    death = clip == "death"

    if view == "side":
        offset = Vector((4.7, 0., .68))
        width = 2.77 if not death else 2.91
        if clip == "bite":
            width = 2.91
            target.y = -.065
    elif view == "front":
        offset = Vector((0., 4.5, .55))
        width = 1.62 if not death else 1.98
        target.y = .02
        if death:
            target.x = .13
    else:
        offset = Vector((3.1, 2.9, 1.44))
        width = 2.43 if not death else 2.68
        if death:
            target.x = .10

    data.ortho_scale = width
    obj.location = target+offset
    point_at(obj, target)
    return obj


def configure(scene, args):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = args.threads
    scene.cycles.samples = args.samples or (8 if args.sheet else 6)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = .077
    scene.cycles.adaptive_min_samples = min(4, scene.cycles.samples)
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 1
    scene.cycles.sample_clamp_indirect = 2.5
    scene.cycles.use_denoising = not args.no_denoise
    if not args.no_denoise:
        try:
            scene.cycles.denoiser = 'OPENIMAGEDENOISE'
        except (AttributeError, TypeError):
            pass

    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = 1.
    scene.render.pixel_aspect_y = 1.
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 10
    scene.render.film_transparent = False
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = False
    scene.render.use_file_extension = True
    scene.render.fps = FPS
    scene.render.fps_base = 1.
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except (ValueError, TypeError):
        pass
    scene.view_settings.exposure = .40


def render_frame(scene, floor, clip, elapsed, path):
    speed = WALK_SPEED if clip == "walk" else RUN_SPEED if clip == "run" else 0.
    # The moving ground gives an honest ground-speed reference for an
    # in-place locomotion clip. No scene-level root translation is applied.
    floor.location.y = -speed*elapsed/FPS
    set_time(scene, elapsed+1.)
    bpy.context.view_layer.update()
    scene.render.filepath = str(path)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as exc:
        if scene.cycles.use_denoising and (
                "denois" in str(exc).lower() or "openimage" in str(exc).lower()):
            scene.cycles.use_denoising = False
            bpy.ops.render.render(write_still=True)
        else:
            raise
    if not path.is_file():
        raise RuntimeError("Frame not written: "+str(path))


def contact_sheet(scene, floor, args, temporary):
    width = args.width or 480
    height = round(width*.625)
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    duration = DURATIONS[args.clip]
    elapsed = np.linspace(0., duration, 8, endpoint=args.clip not in LOOPS)
    border = 4
    caption = 20
    sheet = Image.new(
        "RGB",
        (4*width+5*border, 2*(height+caption)+3*border),
        (29, 32, 34))
    draw = ImageDraw.Draw(sheet)
    print("Sheet samples:", np.round(elapsed+1., 3), flush=True)
    for i, frame in enumerate(elapsed):
        path = temporary/("sample_%02d.png" % i)
        render_frame(scene, floor, args.clip, float(frame), path)
        with Image.open(path) as image:
            tile = image.convert("RGB")
        x = border+(i % 4)*(width+border)
        y = border+(i//4)*(height+caption+border)
        sheet.paste(tile, (x, y))
        label = "%s | %s | frame %05.2f | %.3f s" % (
            args.clip, args.view, frame+1., frame/FPS)
        draw.text((x+5, y+height+3), label, fill=(225, 227, 217))
    suffix = "_lod%d" % args.lod if args.lod else ""
    output = WORK/("%s_%s%s_sheet.png" % (args.clip, args.view, suffix))
    sheet.save(output, format="PNG", compress_level=3)
    print("Wrote", output, flush=True)


def frame_sequence(scene, floor, args):
    width = args.width or 640
    height = round(width*.625)
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    directory = WORK/"frames"/args.clip
    directory.mkdir(parents=True, exist_ok=True)
    duration = DURATIONS[args.clip]
    count = duration if args.clip in LOOPS else duration+1
    for stale in directory.glob("[0-9][0-9][0-9][0-9].png"):
        stale.unlink()
    for i in range(count):
        render_frame(scene, floor, args.clip, float(i),
                     directory/("%04d.png" % (i+1)))
        if i % 10 == 0 or i == count-1:
            print("  Video frame %d/%d" % (i+1, count), flush=True)
    print("Wrote", count, "frames to", directory)
    print('ffmpeg -framerate 30 -i "%s/%%04d.png" '
          '-c:v libx264 -pix_fmt yuv420p "%s.mp4"' %
          (directory, args.clip), flush=True)


def main():
    args = parse_args()
    t0 = time.monotonic()
    if not RIGGED.is_file():
        raise FileNotFoundError("Run 09_rig.py and 10_animate.py first.")
    bpy.ops.wm.open_mainfile(filepath=str(RIGGED))
    scene = bpy.context.scene
    rig = bpy.data.objects["Rig"]
    action = bpy.data.actions.get(args.clip)
    if action is None:
        raise RuntimeError("Missing animation: "+args.clip)
    activate_action(rig, action)
    rig.data.pose_position = 'POSE'
    rig.hide_render = True
    for level in range(3):
        coll = bpy.data.collections["LOD%d" % level]
        coll.hide_viewport = level != args.lod
        coll.hide_render = level != args.lod
        obj = bpy.data.objects["LOD%d" % level]
        obj.hide_render = level != args.lod
    configure(scene, args)
    lighting(scene)
    floor = ground_plane(scene)
    camera(scene, args.view, args.clip)
    WORK.mkdir(parents=True, exist_ok=True)

    print("Clip %s | view %s | LOD%d | %d CPU threads | %d spp" %
          (args.clip, args.view, args.lod, args.threads, scene.cycles.samples),
          flush=True)
    with tempfile.TemporaryDirectory(dir=WORK) as folder:
        if args.sheet:
            contact_sheet(scene, floor, args, Path(folder))
            print("Sheet elapsed %.1fs" % (time.monotonic()-t0), flush=True)
        if args.video:
            frame_sequence(scene, floor, args)
    print("12_anim_render: PASS — elapsed %.1fs" %
          (time.monotonic()-t0), flush=True)


if __name__ == "__main__":
    main()

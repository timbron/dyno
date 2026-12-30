"""Cycles CPU inspection and calibrated RTS presentation views.

Examples:
  python3 04_render.py side front top
  python3 04_render.py face mouth hands feet --clay
  python3 04_render.py close normal far
  python3 04_render.py face --lod 1 --samples 48
  python3 04_render.py side --threads 2

Each game camera is fitted to the projected convex hull of the actual
visible geometry. The source blend is never overwritten.
"""
import sys
import math
import argparse
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
from scipy.spatial import ConvexHull

from coelo_shape import BLEND, RENDERS

VIEWS = ("side", "front", "top", "face", "feet", "hands", "mouth",
         "close", "normal", "far")
GAME = {"close", "normal", "far"}

# A shallow inspection pitch keeps every foreground camera ray above the
# floor at the camera plane, without materially changing the side silhouette.
INSPECTION = {
    "side": (
        (0., -.150, .366), (3.8, 0., .125), 2.505, 1680, 590),
    "front": (
        (0., .055, .366), (0., 3.0, .105), .655, 900, 1080),
    "top": (
        (0., -.150, .355), (0., 0., 4.0), 2.525, 1600, 650),
    "face": (
        (0., .915, .665), (.60, .165, .083), .322, 1280, 800),
    "mouth": (
        (0., .919, .621), (.61, .266, .092), .358, 1280, 800),
    "feet": (
        (0., .023, .071), (.43, .57, .214), .347, 1280, 900),
    "hands": (
        (.007, .446, .307), (.47, .56, .170), .301, 1280, 900),
}

AZIMUTH = math.radians(32.)
PITCH = math.radians(50.)

# Relative to the preceding pass: +1 stop for RTS views, +0.5 stop for
# inspection. The same illumination is used at every RTS magnification.
GAME_EXPOSURE = .70
INSPECTION_EXPOSURE = .20


def parse_args():
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--")+1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("views", nargs="*", metavar="VIEW")
    parser.add_argument("--clay", action="store_true")
    parser.add_argument("--lod", type=int, choices=(0, 1, 2), default=None)
    parser.add_argument("--samples", type=int, default=36)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--no-denoise", action="store_true")
    parser.add_argument("--scale", type=float, default=1.)
    parser.add_argument("--suffix", default="")
    args = parser.parse_args(argv)
    args.views = args.views or list(VIEWS)
    wrong = [v for v in args.views if v not in VIEWS]
    if wrong:
        parser.error("unknown view(s): %s; choose from %s" %
                     (", ".join(wrong), ", ".join(VIEWS)))
    if args.samples < 1 or args.threads < 1 or args.scale <= 0.:
        parser.error("samples, scale and threads must be positive")
    return args


def material(name, color, roughness=.65, spec=.23):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1.)
    bs = mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*color, 1.)
    bs.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bs.inputs:
        bs.inputs["Specular IOR Level"].default_value = spec
    return mat


def terrain_material():
    mat = material("RTS | Pale dry earth", (.247, .222, .171), .94, .085)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bs = nodes.get("Principled BSDF")
    tc = nodes.new("ShaderNodeTexCoord")
    tc.location = (-1040, 100)

    coarse = nodes.new("ShaderNodeTexNoise")
    coarse.location = (-810, 190)
    coarse.noise_dimensions = '3D'
    coarse.inputs["Scale"].default_value = 1.15
    coarse.inputs["Detail"].default_value = 2.8
    coarse.inputs["Roughness"].default_value = .59
    links.new(tc.outputs["Object"], coarse.inputs["Vector"])

    fine = nodes.new("ShaderNodeTexNoise")
    fine.location = (-810, -130)
    fine.noise_dimensions = '3D'
    fine.inputs["Scale"].default_value = 22.
    fine.inputs["Detail"].default_value = 1.8
    fine.inputs["Roughness"].default_value = .59
    links.new(tc.outputs["Object"], fine.inputs["Vector"])

    mix_noise = nodes.new("ShaderNodeMixRGB")
    mix_noise.location = (-560, 80)
    mix_noise.blend_type = 'MIX'
    mix_noise.inputs[0].default_value = .25
    links.new(coarse.outputs["Fac"], mix_noise.inputs[1])
    links.new(fine.outputs["Fac"], mix_noise.inputs[2])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-340, 140)
    cr = ramp.color_ramp
    cr.interpolation = 'EASE'
    cr.elements[0].position = .18
    cr.elements[0].color = (.185, .172, .128, 1.)
    cr.elements[1].position = .82
    cr.elements[1].color = (.314, .278, .213, 1.)
    middle = cr.elements.new(.49)
    middle.color = (.247, .222, .166, 1.)
    links.new(mix_noise.outputs["Color"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    return mat


def point_at(obj, target):
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat(
        '-Z', 'Y').to_euler()


def area_light(scene, name, loc, target, watts, size, color):
    lamp = bpy.data.lights.new(name, type='AREA')
    lamp.energy = watts
    lamp.shape = 'DISK'
    lamp.size = size
    lamp.color = color
    obj = bpy.data.objects.new(name, lamp)
    scene.collection.objects.link(obj)
    obj.location = loc
    point_at(obj, target)
    return obj


def create_ground(scene):
    mesh = bpy.data.meshes.new("RTS ground")
    mesh.from_pydata(
        [(-100., -100., -.00035), (100., -100., -.00035),
         (100., 100., -.00035), (-100., 100., -.00035)],
        [], [(0, 1, 2, 3)])
    mesh.update()
    ground = bpy.data.objects.new("RTS Ground", mesh)
    scene.collection.objects.link(ground)
    mesh.materials.append(terrain_material())
    return ground


def create_cyclorama(scene):
    """Continuous infinite-style sweep with foreground and rear returns.

    The floor is flat through the entire subject and contact-shadow area.
    A distant foreground roll-under catches even nearly horizontal rays;
    the rear quadrant rises smoothly into an oversized vertical backdrop.
    """
    rear_radius = 1.95
    rear_start = 1.75
    front_start = -4.50
    front_radius = 2.5
    z0 = -.00035
    sections = []

    # A downward return well in front of the camera. Its presence also
    # keeps the sweep usable for perfectly horizontal inspection cameras.
    sections.append((front_start-front_radius, -15.))
    for a in np.linspace(math.pi/2., 0., 33):
        sections.append((
            front_start-front_radius*math.sin(a),
            z0-front_radius*(1.-math.cos(a))))

    sections.append((rear_start, z0))
    for a in np.linspace(0., math.pi/2., 57)[1:]:
        sections.append((
            rear_start+rear_radius*math.sin(a),
            z0+rear_radius*(1.-math.cos(a))))
    sections.append((rear_start+rear_radius, 30.))

    verts = []
    for distance, z in sections:
        verts.extend([(-distance, -40., z), (-distance, 40., z)])
    faces = []
    for i in range(len(sections)-1):
        a = 2*i
        faces.append((a, a+1, a+3, a+2))

    mesh = bpy.data.meshes.new("Infinite studio sweep")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    obj = bpy.data.objects.new("Inspection Cyclorama", mesh)
    scene.collection.objects.link(obj)

    mat = material("Studio | seamless neutral", (.237, .227, .207), .94, .09)
    bs = mat.node_tree.nodes.get("Principled BSDF")
    if "Emission Color" in bs.inputs:
        bs.inputs["Emission Color"].default_value = (.205, .197, .181, 1.)
        bs.inputs["Emission Strength"].default_value = .18
    mesh.materials.append(mat)
    return obj


def studio(scene):
    world = bpy.data.worlds.new("Astra | Skylight")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (.47, .54, .635, 1.)
    bg.inputs["Strength"].default_value = .55
    scene.world = world

    ground = create_ground(scene)
    sweep = create_cyclorama(scene)

    sun = bpy.data.lights.new("Uniform soft sun", type='SUN')
    sun.energy = 1.98
    sun.angle = math.radians(12.)
    sun.color = (1., .919, .812)
    sun_obj = bpy.data.objects.new("Uniform soft sun", sun)
    scene.collection.objects.link(sun_obj)
    sun_obj.location = (4., 2.7, 6.)
    point_at(sun_obj, (0., 0., .25))

    key = area_light(scene, "Studio broad key", (2.1, 1.2, 3.1),
                     (0., .12, .36), 72., 2.7, (1., .908, .789))
    rim = area_light(scene, "Studio cool rim", (-1.8, -.42, 2.5),
                     (0., 0., .39), 54., 2.3, (.76, .85, 1.))
    fill = area_light(scene, "Studio fill", (.85, 2.35, .97),
                      (0., .47, .39), 24., 1.9, (.87, .92, 1.))
    return ground, sweep, (key, rim, fill)


def configure(scene, args):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = args.threads
    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = .038
    scene.cycles.adaptive_min_samples = min(6, args.samples)
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 1
    scene.cycles.transparent_max_bounces = 2
    scene.cycles.sample_clamp_indirect = 3.5
    scene.cycles.use_denoising = not args.no_denoise
    if not args.no_denoise:
        try:
            scene.cycles.denoiser = 'OPENIMAGEDENOISE'
        except (TypeError, AttributeError):
            pass
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 18
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.render.use_persistent_data = True
    scene.render.pixel_aspect_x = 1.
    scene.render.pixel_aspect_y = 1.
    scene.render.use_border = False
    scene.render.use_motion_blur = False
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except (TypeError, ValueError):
        try:
            scene.view_settings.view_transform = 'AgX'
        except (TypeError, ValueError):
            pass
    scene.view_settings.exposure = INSPECTION_EXPOSURE
    scene.view_settings.gamma = 1.


def clay_override():
    clay = material("Inspection | limestone", (.405, .383, .344), .65, .24)
    horn = material("Inspection | horn", (.232, .213, .187), .48, .28)
    eye = material("Inspection | dark glass", (.048, .039, .031), .25, .43)
    tooth = material("Inspection | tooth", (.525, .491, .416), .40, .30)
    mapping = {"skin": clay, "jaw": clay, "eye": eye,
               "claw": horn, "tooth": tooth}
    for i in range(3):
        coll = bpy.data.collections["LOD%d" % i]
        for obj in coll.objects:
            if obj.type == 'MESH':
                family = obj.get("surface_family", "skin")
                obj.data.materials.clear()
                obj.data.materials.append(mapping[family])


def new_camera(scene):
    data = bpy.data.cameras.new("Presentation")
    camera = bpy.data.objects.new("Presentation", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.clip_start = .002
    data.clip_end = 300.
    data.dof.use_dof = False
    return camera


def set_resolution(scene, w, h, args):
    scene.render.resolution_x = max(32, round(w*args.scale))
    scene.render.resolution_y = max(32, round(h*args.scale))


def inspect_camera(scene, camera, sweep, view, args):
    target, offset, width, w, h = INSPECTION[view]
    set_resolution(scene, w, h, args)
    camera.data.type = 'ORTHO'
    camera.data.sensor_fit = 'HORIZONTAL'
    camera.data.ortho_scale = width
    camera.data.shift_x = 0.
    camera.data.shift_y = 0.
    camera.location = Vector(target)+Vector(offset)
    if view == "top":
        camera.rotation_euler = (0., 0., math.pi/2.)
        sweep.rotation_euler.z = 0.
    else:
        point_at(camera, target)
        sweep.rotation_euler.z = math.atan2(offset[1], offset[0])


def ground_axes():
    right = np.array([math.sin(AZIMUTH), math.cos(AZIMUTH)])
    forward = np.array([-math.cos(AZIMUTH), math.sin(AZIMUTH)])
    return right, forward


def group_layout(view):
    right, forward = ground_axes()
    if view == "close":
        return [(0., 0., -8.)]
    if view == "normal":
        design = [
            (-2.55, .63, -6.),
            (-.19, 1.19, 6.),
            (2.24, .62, 14.),
            (-1.40, -.93, -12.),
            (1.12, -.97, 3.),
        ]
    else:
        rng = np.random.default_rng(8126)
        design = []
        for row in range(4):
            for col in range(5):
                u = (col-2)*2.67+(row % 2-.5)*.76
                d = (1.5-row)*1.65
                u += rng.uniform(-.17, .17)
                d += rng.uniform(-.16, .16)
                heading = rng.uniform(-16., 15.)+4.*math.sin(row)
                design.append((u, d, heading))

    points = []
    for u, d, heading in design:
        pos = right*u+forward*d
        points.append((float(pos[0]), float(pos[1]), float(heading)))
    return points


def duplicate_group(scene, source, layout):
    group = bpy.data.collections.new("RTS preview population")
    scene.collection.children.link(group)
    for i, (x, y, degrees) in enumerate(layout):
        root = bpy.data.objects.new("Animal_%02d" % i, None)
        group.objects.link(root)
        root.location = (x, y, 0.)
        root.rotation_euler.z = math.radians(degrees)
        clones = {}
        for obj in source.objects:
            if obj.type != 'MESH':
                continue
            new = obj.copy()
            new.data = obj.data
            new.name = "RTS_%02d_%s" % (i, obj.name)
            new.hide_render = False
            new.hide_viewport = False
            group.objects.link(new)
            clones[obj] = new
        for old, new in clones.items():
            if old.parent in clones:
                new.parent = clones[old.parent]
                new.matrix_parent_inverse = old.matrix_parent_inverse.copy()
                new.matrix_basis = old.matrix_basis.copy()
            else:
                new.parent = root
                new.matrix_parent_inverse.identity()
                new.matrix_basis = old.matrix_basis.copy()
    return group


def delete_group(coll):
    if coll is None:
        return
    for obj in list(coll.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(coll)


def world_vertices(collection):
    arrays = []
    for obj in collection.objects:
        if obj.type != 'MESH' or obj.hide_render:
            continue
        coords = np.empty(len(obj.data.vertices)*3, np.float32)
        obj.data.vertices.foreach_get("co", coords)
        coords = coords.reshape(-1, 3).astype(float)
        matrix = np.asarray(obj.matrix_world, float)
        arrays.append(coords@matrix[:3, :3].T+matrix[:3, 3])
    if not arrays:
        raise RuntimeError("No visible vertices for camera calibration")
    return np.vstack(arrays)


def projection_hull(collection):
    vertices = world_vertices(collection)
    hull = ConvexHull(vertices)
    points = vertices[hull.vertices]
    return [Vector(p) for p in points.tolist()]


def projected_bounds(scene, camera, hull):
    coords = [world_to_camera_view(scene, camera, p) for p in hull]
    xy = np.asarray([(p.x, p.y) for p in coords], float)
    depth = min(float(p.z) for p in coords)
    if depth <= camera.data.clip_start:
        return None
    return xy.min(axis=0), xy.max(axis=0)


def game_camera(scene, camera, group, view, args):
    set_resolution(scene, 1280, 720, args)
    data = camera.data
    data.type = 'PERSP'
    data.sensor_fit = 'HORIZONTAL'
    data.sensor_width = 36.
    data.lens = 18./math.tan(math.radians(40.)/2.)
    data.shift_x = 0.
    data.shift_y = 0.

    offset = Vector((math.cos(AZIMUTH)*math.cos(PITCH),
                     -math.sin(AZIMUTH)*math.cos(PITCH),
                     math.sin(PITCH)))
    target = Vector((0., -.08, .31))
    hull = projection_hull(group)
    axis = 1 if view == "close" else 0
    goal = {"close": .345, "normal": .700, "far": .850}[view]

    def at_distance(distance):
        camera.location = target+distance*offset
        point_at(camera, target)
        bpy.context.view_layer.update()
        return projected_bounds(scene, camera, hull)

    lo, hi = .45, 80.
    bounds = at_distance(hi)
    while bounds is None or (bounds[1]-bounds[0])[axis] > goal:
        hi *= 1.5
        if hi > 200.:
            raise RuntimeError("Could not establish camera distance bracket.")
        bounds = at_distance(hi)

    for _ in range(22):
        mid = (lo+hi)*.5
        bounds = at_distance(mid)
        if bounds is None or (bounds[1]-bounds[0])[axis] > goal:
            lo = mid
        else:
            hi = mid

    distance = (lo+hi)*.5
    bounds = at_distance(distance)
    if bounds is None:
        raise RuntimeError("Calibrated geometry crossed camera plane.")
    w, h = scene.render.resolution_x, scene.render.resolution_y
    for _ in range(3):
        centre = (bounds[0]+bounds[1])*.5
        data.shift_x += float(centre[0]-.5)
        data.shift_y += float((centre[1]-.5)*h/w)
        bpy.context.view_layer.update()
        bounds = projected_bounds(scene, camera, hull)
        if bounds is None:
            raise RuntimeError("Projection failed after image centering.")
        if np.max(np.abs((bounds[0]+bounds[1])*.5-.5)) < 2e-6:
            break

    extent = bounds[1]-bounds[0]
    print("Camera %s: distance %.5f m, pitch 50°, horizontal FOV 40°" %
          (view, distance), flush=True)
    print("  Projected bounds: %s .. %s | width %.2f%% | height %.2f%%" %
          (np.round(bounds[0], 5), np.round(bounds[1], 5),
           extent[0]*100., extent[1]*100.), flush=True)

    if abs(extent[axis]-goal) > .001:
        raise RuntimeError("Requested screen coverage was not reached.")
    if np.any(bounds[0] < -.001) or np.any(bounds[1] > 1.001):
        raise RuntimeError("Calibrated group does not fit the image.")
    if view == "close" and not (.33 <= extent[1] <= .36):
        raise RuntimeError("Close framing outside 33-36 percent height.")


def select_lod(level, game, opened):
    for i in range(3):
        coll = bpy.data.collections["LOD%d" % i]
        coll.hide_viewport = False
        coll.hide_render = game or i != level
        jaw = bpy.data.objects.get("LOD%d_Mandible" % i)
        if jaw is not None:
            jaw.rotation_mode = 'XYZ'
            jaw.rotation_euler.x = math.radians(-30.) if opened else 0.
    bpy.context.view_layer.update()
    return bpy.data.collections["LOD%d" % level]


def output_path(view, args):
    stem = view
    if args.lod is not None:
        stem += "_lod%d" % args.lod
    if args.clay:
        stem += "_clay"
    if args.suffix:
        safe = "".join(c for c in args.suffix if c.isalnum() or c in "-_")
        stem += "_"+safe
    return RENDERS/(stem+".png")


def main():
    args = parse_args()
    if not BLEND.exists():
        raise FileNotFoundError("Build the game meshes with 02_lods.py first.")
    RENDERS.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))
    scene = bpy.context.scene
    configure(scene, args)
    if args.clay:
        clay_override()
    ground, sweep, lamps = studio(scene)
    camera = new_camera(scene)
    start = time.monotonic()

    for view in args.views:
        tick = time.monotonic()
        game = view in GAME
        level = args.lod if args.lod is not None else (
            2 if view == "far" else 1 if view == "normal" else 0)
        source = select_lod(level, game, view == "mouth")
        group = None
        ground.hide_render = not game
        sweep.hide_render = game
        for lamp in lamps:
            lamp.hide_render = game

        scene.view_settings.exposure = (
            GAME_EXPOSURE if game else INSPECTION_EXPOSURE)
        scene.cycles.diffuse_bounces = 1 if game else 2
        scene.cycles.adaptive_threshold = .041 if game else .036

        try:
            if game:
                group = duplicate_group(scene, source, group_layout(view))
                bpy.context.view_layer.update()
                game_camera(scene, camera, group, view, args)
            else:
                inspect_camera(scene, camera, sweep, view, args)

            bpy.context.view_layer.update()
            path = output_path(view, args)
            scene.render.filepath = str(path)
            print("\nRendering %s, LOD%d, %dx%d, %d samples, %d threads -> %s" %
                  (view, level, scene.render.resolution_x,
                   scene.render.resolution_y, args.samples,
                   args.threads, path), flush=True)
            try:
                bpy.ops.render.render(write_still=True)
            except RuntimeError as exc:
                if scene.cycles.use_denoising and (
                        "denois" in str(exc).lower() or
                        "openimage" in str(exc).lower()):
                    print("Denoiser unavailable; retrying without denoising.",
                          flush=True)
                    scene.cycles.use_denoising = False
                    bpy.ops.render.render(write_still=True)
                else:
                    raise
        finally:
            delete_group(group)

        print("Finished %s in %.1fs" %
              (view, time.monotonic()-tick), flush=True)

    print("\nRendered %d view(s) in %.1fs" %
          (len(args.views), time.monotonic()-start), flush=True)


if __name__ == "__main__":
    main()

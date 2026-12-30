"""Independent evaluated-mesh audit of all six animation clips.

Run: python3 11_check_anim.py

Samples complete Blender poses at integer and half frames. Does not import
the animation/IK solver. The optional JSON report includes the combined
animated Godot-space AABB and all measured extrema.
"""
import sys
import os
import json
import time
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from coelo_rig import (
    RIGGED, WORK, SK, SIDES, FPS, CLIPS, LOOPS, DURATIONS,
    WALK_SPEED, RUN_SPEED, MTP, read_weights, mesh_positions,
    mesh_faces, part_inventory, activate_action,
    enable_lods, set_time, godot_points, action_metadata
)


def normals(v, f):
    a, b, c = (v[f[:, j]] for j in range(3))
    n = np.cross(b-a, c-a)
    size = np.linalg.norm(n, axis=1)
    return n/np.maximum(size[:, None], 1e-16), size


def surface_edges(f):
    e = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    e.sort(axis=1)
    return np.unique(e, axis=0)


def pose_rotations(rig, rest_inverse):
    matrices = np.array([
        np.asarray(rig.pose.bones[n].matrix, float) for n in SK.names])
    world = matrices@rest_inverse
    return world[:, :3, :3]


def vertex_mask(parts, names, length):
    result = np.zeros(length, bool)
    for item in parts:
        if item["name"] in names:
            a = item["vertex_start"]
            result[a:a+item["vertices"]] = True
    return result


def shell_tree(v, triangles):
    if not len(triangles):
        return None
    ids, inverse = np.unique(triangles.ravel(), return_inverse=True)
    p = v[ids]
    f = inverse.reshape(-1, 3)
    tree = BVHTree.FromPolygons(p.tolist(), f.tolist(),
                                all_triangles=True, epsilon=0.)
    return tree, p, f


def penetration(a, b):
    if a is None or b is None:
        return 0, 0.
    at, av, af = a
    bt, bv, bf = b
    hits = at.overlap(bt)
    if not hits:
        return 0, 0.
    ia = np.unique(af[np.asarray([q[0] for q in hits], int)])
    ib = np.unique(bf[np.asarray([q[1] for q in hits], int)])
    worst = 0.
    for points, ids, target in ((av, ia, bt), (bv, ib, at)):
        for index in ids:
            p = Vector(points[index])
            hit = target.find_nearest(p)
            if hit is None or hit[0] is None:
                continue
            loc, normal, _, distance = hit
            if (p-loc).dot(normal) < 0.:
                worst = max(worst, float(distance))
    return len(hits), worst


def support_hull(points):
    if len(points) < 3:
        return None
    from scipy.spatial import ConvexHull
    try:
        return ConvexHull(points[:, :2])
    except Exception:
        return None


def mesh_mass_centre(v, f):
    a, b, c = (v[f[:, j]] for j in range(3))
    volumes = np.einsum("ij,ij->i", a, np.cross(b, c))
    total = volumes.sum()
    if abs(total) < 1e-10:
        return v.mean(axis=0)
    return np.einsum("i,ij->j", volumes, a+b+c)/(4.*total)


class Audit:
    def __init__(self):
        self.scene = bpy.context.scene
        self.rig = bpy.data.objects["Rig"]
        self.objects = enable_lods(bpy)
        self.deps = bpy.context.evaluated_depsgraph_get()
        self.rest = [mesh_positions(o) for o in self.objects]
        self.weights = [read_weights(o) for o in self.objects]
        self.faces = [mesh_faces(o) for o in self.objects]
        self.parts = [part_inventory(o) for o in self.objects]
        self.r0 = self.rest[0]
        self.f0 = self.faces[0]
        self.w0 = self.weights[0]
        self.owner = np.argmax(self.w0, axis=1)
        self.lower = np.full(3, np.inf)
        self.upper = np.full(3, -np.inf)
        self.failures = []
        self.report = {}
        self.rest_inv = np.array([
            np.asarray(self.rig.data.bones[n].matrix_local.inverted(), float)
            for n in SK.names])
        self.edges = surface_edges(self.f0)
        self.edge_length = np.linalg.norm(
            self.r0[self.edges[:, 0]]-self.r0[self.edges[:, 1]], axis=1)
        self.n0, self.area0 = normals(self.r0, self.f0)
        self.face_weight = self.w0[self.f0].mean(axis=1)
        self.face_top = np.argpartition(
            self.face_weight, -4, axis=1)[:, -4:]
        self.face_top_weight = np.take_along_axis(
            self.face_weight, self.face_top, axis=1)
        self.face_top_weight /= np.maximum(
            self.face_top_weight.sum(axis=1)[:, None], 1e-12)
        self.skin = vertex_mask(self.parts[0], {"Body"}, len(self.r0))
        self.skin_faces = self.f0[self.skin[self.f0].all(axis=1)]
        self.pad_ids = {}
        self.collision_sets = {}
        self.setup_regions()

    def fail(self, text):
        self.failures.append(text)
        print("  FAIL:", text, flush=True)

    def setup_regions(self):
        x, y, z = self.r0.T
        absx = np.abs(x)
        self.thigh_masks = {}
        for side, sign in SIDES:
            ids = np.flatnonzero(
                self.skin & (x*sign > .018) & (y >= .070)
                & (y < .100) & (z < .0026))
            toe_bones = [SK["toe_%s_02_%s" % (toe, side)]
                         for toe in ("inner", "middle", "outer")]
            ids = ids[self.w0[ids][:, toe_bones].sum(axis=1) > .995]
            if len(ids) < 3:
                candidates = np.flatnonzero(
                    self.skin & (x*sign > .018) & (y >= .069)
                    & (y < .100) & (z < .007))
                candidates = candidates[
                    self.w0[candidates][:, toe_bones].sum(axis=1) > .97]
                ids = candidates[np.argsort(z[candidates])[:12]]
            if len(ids) < 2:
                raise RuntimeError("Insufficient distal toe-pad samples "+side)
            self.pad_ids[side] = ids

            leg_bones = [i for i, n in enumerate(SK.names)
                         if n.endswith("_"+side)
                         and n.startswith(("thigh", "shin", "metatarsus",
                                          "toe_", "hallux"))]
            leg_weight = self.w0[:, leg_bones].sum(axis=1)
            self.thigh_masks[side] = (
                self.skin & (x*sign > .012) & (leg_weight > .79)
                & (y < .200) & (z < .357))
            arm_bones = [i for i, n in enumerate(SK.names)
                         if n.endswith("_"+side)
                         and n.startswith(("upper_arm", "forearm",
                                          "hand", "finger_"))]
            arm_weight = self.w0[:, arm_bones].sum(axis=1)
            arm_mask = self.skin & (arm_weight > .82) & (z < .415)
            self.collision_sets["leg_"+side] = self.skin_faces[
                self.thigh_masks[side][self.skin_faces].all(axis=1)]
            self.collision_sets["arm_"+side] = self.skin_faces[
                arm_mask[self.skin_faces].all(axis=1)]

        axial_bones = [i for i, name in enumerate(SK.names)
                       if name == "hips" or name.startswith("spine_")]
        axial_weight = self.w0[:, axial_bones].sum(axis=1)
        belly = (self.skin & (axial_weight > .92) & (z < .432)
                 & (y > -.150) & (y < .40))
        self.collision_sets["belly"] = self.skin_faces[
            belly[self.skin_faces].all(axis=1)]
        self.back = (self.skin & (absx < .040)
                     & (y > -.08) & (y < .30) & (z > .480))

    def check_weights(self):
        print("\nBIND AND WEIGHT AUDIT")
        for level, (obj, v, w, f) in enumerate(zip(
                self.objects, self.rest, self.weights, self.faces)):
            counts = np.count_nonzero(w > 1e-8, axis=1)
            residual = np.max(np.abs(w.sum(axis=1)-1.))
            distance, match = cKDTree(v).query(v*[-1., 1., 1.])
            symmetry = np.max(np.abs(w-w[match][:, SK.left_right]))
            print("  LOD%d: %d triangles, influences %d..%d, sum error %.3g, "
                  "mirrored weights %.3g" %
                  (level, len(f), counts.min(), counts.max(), residual,
                   symmetry))
            if counts.min() == 0 or counts.max() > 4 or residual > 2e-6:
                self.fail("LOD%d weights" % level)
            if symmetry > 2e-5 or distance.max() > 2e-6:
                self.fail("LOD%d bilateral pairing" % level)
            if len(obj.modifiers) != 1 or obj.modifiers[0].type != 'ARMATURE':
                self.fail("LOD%d armature modifier" % level)
            if len(obj.data.materials) != 1 or len(obj.data.uv_layers) < 1:
                self.fail("LOD%d atlas binding" % level)
            limit = (15000, 6000, 2000)[level]
            if not .97*limit <= len(f) <= limit:
                self.fail("LOD%d triangle budget" % level)

            for item in self.parts[level]:
                name = item["name"]
                if name in ("Body", "Wattle_Throat",
                            "Wattle_Long", "Wattle_Short"):
                    continue
                a = item["vertex_start"]
                block = w[a:a+item["vertices"]]
                if np.any(np.max(block, axis=1) < .99999):
                    self.fail("non-rigid accessory "+name)

            for side, sign in SIDES:
                opposite = "_L" if side == "R" else "_R"
                forbidden = [i for i, name in enumerate(SK.names)
                             if name.endswith(opposite)]
                mask = v[:, 0]*sign > .0001
                if np.any(w[mask][:, forbidden] > 1e-7):
                    self.fail("opposite-side influence LOD%d %s" %
                              (level, side))

        if len(self.rig.data.bones) != SK.count:
            self.fail("bone count")
        if any(not bone.use_deform for bone in self.rig.data.bones):
            self.fail("non-deform helper present")
        if len(self.rig.constraints) or any(
                len(pb.constraints) for pb in self.rig.pose.bones):
            self.fail("unbaked constraints")
        for side in ("R", "L"):
            print("  %s: %d independently sampled plantar vertices" %
                  (side, len(self.pad_ids[side])))

    def evaluated(self, frame):
        set_time(self.scene, frame)
        self.deps.update()
        return [mesh_positions(o, self.deps) for o in self.objects]

    def bone_metrics(self):
        length_error = 0.
        translation_error = 0.
        scale_error = 0.
        for i, name in enumerate(SK.names):
            pb = self.rig.pose.bones[name]
            length_error = max(length_error, abs(
                (pb.tail-pb.head).length-SK.length[i]))
            scale_error = max(scale_error, max(abs(float(q)-1.) for q in pb.scale))
            if name != "hips":
                translation_error = max(translation_error, pb.location.length)
        root = self.rig.pose.bones["root"]
        root_error = np.max(np.abs(
            np.asarray(root.matrix)-np.asarray(root.bone.matrix_local)))
        return length_error, translation_error, scale_error, root_error

    def distortion(self, v, rotations):
        a, b = self.edges.T
        ratio = np.linalg.norm(v[a]-v[b], axis=1)/np.maximum(
            self.edge_length, 1e-12)
        index = int(np.argmax(ratio))
        minimum = int(np.argmin(ratio))
        n, area = normals(v, self.f0)

        # Compare to the rest normal transported by the locally dominant
        # skinning rotations. This is invariant to whole-body rotation and
        # does not misclassify a side-lying animal as an inverted mesh.
        reference = np.zeros_like(self.n0)
        for j in range(4):
            matrices = rotations[self.face_top[:, j]]
            reference += np.einsum(
                "nij,nj->ni", matrices, self.n0)*self.face_top_weight[:, j, None]
        reference /= np.maximum(
            np.linalg.norm(reference, axis=1)[:, None], 1e-14)
        dot = np.einsum("ij,ij->i", n, reference)
        flipped = np.flatnonzero(dot < 0.)
        collapsed = int(np.count_nonzero(area < 1e-13))
        flip_area = float(self.area0[flipped].sum()/self.area0.sum())
        return {
            "max": float(ratio[index]), "edge": self.edges[index].tolist(),
            "min": float(ratio[minimum]),
            "compressed_edge": self.edges[minimum].tolist(),
            "flips": len(flipped), "flip_area": flip_area,
            "flip_examples": flipped[:8].tolist(),
            "collapsed": collapsed,
        }

    def collisions(self, v):
        # The tested patches are topologically disjoint, deliberately
        # excluding the designed hip and shoulder skin-blend zones.
        trees = {name: shell_tree(v, faces)
                 for name, faces in self.collision_sets.items()}
        pairs = {
            "leg-leg": [("leg_R", "leg_L")],
            "leg-belly": [("leg_R", "belly"), ("leg_L", "belly")],
            "arm-thigh": [
                ("arm_R", "leg_R"), ("arm_R", "leg_L"),
                ("arm_L", "leg_R"), ("arm_L", "leg_L")]
        }
        result = {}
        for label, tests in pairs.items():
            count, depth = 0, 0.
            for a, b in tests:
                hits, d = penetration(trees[a], trees[b])
                count += hits
                depth = max(depth, d)
            result[label] = (count, depth)
        return result

    def death_support(self, v):
        x, y, z = self.r0.T
        contact = v[:, 2] <= .006
        low = v[:, 2] <= .015
        skin = self.skin
        groups = {
            "pelvis": skin & (y >= -.145) & (y < .100) & (z > .350),
            "thorax": skin & (y >= .100) & (y < .365) & (z > .356),
            "breast": skin & (y >= .365) & (y < .445) & (z > .400),
            "neck": skin & (y >= .445) & (y < .800),
            "head": skin & (y >= .800),
            "tail_base": skin & (y < -.145) & (y >= -.46),
            "tail_mid": skin & (y < -.46) & (y >= -.94),
            "tail_tip": skin & (y < -.94),
            "right_leg": self.thigh_masks["R"],
            "left_leg": self.thigh_masks["L"],
            "right_foot": skin & (x > 0.) & (z < .060),
            "left_foot": skin & (x < 0.) & (z < .060),
            "arms": skin & (abs(x) > .060) & (z < .360) & (y > .260),
        }
        report = {}
        print("\n  FINAL DEATH SUPPORT (actual LOD0 skin)")
        for name, mask in groups.items():
            zz = v[mask, 2]
            if not len(zz):
                continue
            minimum = float(zz.min())
            info = {
                "minimum_mm": minimum*1000.,
                "contacts_6mm": int(np.count_nonzero(mask & contact)),
                "contacts_15mm": int(np.count_nonzero(mask & low)),
            }
            report[name] = info
            print("    %-12s %7.2f mm | %4d within 6mm | %4d within 15mm" %
                  (name, minimum*1000., info["contacts_6mm"],
                   info["contacts_15mm"]))
            if name in ("thorax", "breast", "neck", "head",
                        "tail_base", "tail_mid", "tail_tip") and minimum > .015:
                self.fail("death: unsupported "+name)

        # Longitudinal distribution, not just one convenient low vertex.
        for label, begin, end, count in (
                ("trunk", -.105, .445, 5),
                ("neck", .445, .80, 4),
                ("tail", -1.345, -.145, 7)):
            minimums = []
            for a, b in zip(np.linspace(begin, end, count+1)[:-1],
                            np.linspace(begin, end, count+1)[1:]):
                mask = skin & (y >= a) & (y < b)
                if label == "trunk":
                    mask &= z > .345
                if np.any(mask):
                    minimums.append(float(v[mask, 2].min()*1000.))
            report[label+"_spread_mm"] = minimums
            print("    %-12s segment minima mm:" % label,
                  np.round(minimums, 2))
            if label == "trunk" and minimums:
                if np.max(minimums) > 15.:
                    self.fail("death: trunk section hovering >15 mm")
            if label in ("tail", "neck") and minimums:
                if np.mean(np.array(minimums) < 15.) < .65:
                    self.fail("death: inadequate "+label+" contact spread")

        # A closed-volume centroid is a geometric mass estimate, not a
        # claim about measured tissue densities.
        centre = mesh_mass_centre(v, self.skin_faces)
        support = v[low]
        hull = support_hull(support)
        inside = False
        margin = 0.
        if hull is not None:
            q = hull.equations[:, :2]@centre[:2]+hull.equations[:, 2]
            margin = float(-np.max(q))
            inside = margin >= -.003
        report["volume_centroid"] = centre.tolist()
        report["centroid_inside_support"] = bool(inside)
        report["centroid_support_margin_m"] = margin
        print("    Volume centroid:", np.round(centre, 5))
        print("    Centroid inside support:", inside,
              "| signed margin %.2f mm" % (1000.*margin))
        if not inside:
            self.fail("death: centre of mass outside support")
        pelvis = self.rig.pose.bones["hips"]
        lateral = np.asarray(pelvis.matrix.to_3x3(), float)@(
            np.asarray(pelvis.bone.matrix_local.to_3x3(), float).T@
            np.array([1., 0., 0.]))
        if abs(lateral[2]) < .84:
            self.fail("death: body has not rolled onto its side")
        return report

    def check_clip(self, clip):
        action = bpy.data.actions.get(clip)
        if action is None:
            self.fail("missing action "+clip)
            return
        activate_action(self.rig, action)
        meta = action_metadata(action)
        duration = DURATIONS[clip]
        times = np.arange(0., duration+.1, .5)
        min_z = np.full(3, np.inf)
        min_frame = np.zeros(3)
        bone_error = np.zeros(4)
        max_knee = -np.inf
        knee_at = 0.
        max_stretch = 1.
        stretch_location = None
        minimum_ratio = 1.
        max_flips = 0
        max_flip_area = 0.
        flip_location = None
        max_collisions = {
            "leg-leg": [0, 0., 0.],
            "leg-belly": [0, 0., 0.],
            "arm-thigh": [0, 0., 0.],
        }
        pad_samples = {side: [] for side, _ in SIDES}
        airborne = []
        example_positions = {}
        collapsed = 0
        max_stride_errors = {}
        print("\nChecking", clip, "at", len(times), "evaluated samples...",
              flush=True)

        for j, t in enumerate(times):
            poses = self.evaluated(t+1.)
            v = poses[0]
            for level, vertices in enumerate(poses):
                if not np.isfinite(vertices).all():
                    self.fail(clip+": non-finite deformed coordinates")
                    return
                level_min = float(vertices[:, 2].min())
                if level_min < min_z[level]:
                    min_z[level] = level_min
                    min_frame[level] = t+1.
                g = godot_points(vertices)
                self.lower = np.minimum(self.lower, g.min(axis=0))
                self.upper = np.maximum(self.upper, g.max(axis=0))

            if j < 4 or j >= len(times)-4 or j == len(times)-13:
                example_positions[round(float(t), 3)] = v.copy()

            bone_error = np.maximum(bone_error, self.bone_metrics())
            back_height = float(v[self.back, 2].max())
            for side, _ in SIDES:
                knee = self.rig.pose.bones["shin_"+side].head.z
                difference = knee+.025-back_height
                if difference > max_knee:
                    max_knee, knee_at = difference, t+1.
                pad_samples[side].append(v[self.pad_ids[side]].copy())

            if clip == "run":
                airborne.append(bool(min(p[:, 2].min() for p in poses) > .003))

            rotations = pose_rotations(self.rig, self.rest_inv)
            distortion = self.distortion(v, rotations)
            if distortion["max"] > max_stretch:
                max_stretch = distortion["max"]
                a, b = distortion["edge"]
                stretch_location = {
                    "frame": float(t+1.), "edge": [a, b],
                    "rest_midpoint": ((self.r0[a]+self.r0[b])*.5).tolist(),
                    "dominant_bones": [
                        SK.names[self.owner[a]], SK.names[self.owner[b]]],
                }
            minimum_ratio = min(minimum_ratio, distortion["min"])
            max_flips = max(max_flips, distortion["flips"])
            if distortion["flip_area"] > max_flip_area:
                max_flip_area = distortion["flip_area"]
                flip_location = {
                    "frame": float(t+1.),
                    "faces": distortion["flip_examples"],
                    "rest_area_fraction": max_flip_area,
                }
            collapsed = max(collapsed, distortion["collapsed"])

            hits = self.collisions(v)
            for name, (number, depth) in hits.items():
                result = max_collisions[name]
                result[0] = max(result[0], number)
                if depth > result[1]:
                    result[1] = depth
                    result[2] = float(t+1.)

        for level in range(3):
            if min_z[level] < -.003001:
                self.fail("%s LOD%d ground penetration %.3f mm at %.1f" %
                          (clip, level, min_z[level]*1000., min_frame[level]))
        if bone_error[0] > 5e-6:
            self.fail(clip+": non-constant bone length")
        if np.max(bone_error[1:]) > 4e-6:
            self.fail(clip+": forbidden translation, scale or root motion")
        if max_knee > .0001:
            self.fail(clip+": knee above dorsal line")
        if collapsed:
            self.fail(clip+": zero-area animated faces")

        # In addition to exact contacts, report the geometric deformation
        # extrema. Small isolated normal reversals are distinguished from
        # large-area skin inversion and topological collapse.
        if max_stretch > 3.2:
            self.fail(clip+": edge stretch above 3.2x")
        if max_flip_area > .004:
            self.fail(clip+": inverted surface area above 0.4 percent")

        for name, (number, depth, at) in max_collisions.items():
            threshold = .003 if name == "leg-leg" else .005
            if depth > threshold:
                self.fail("%s: %s penetration %.2f mm at %.1f" %
                          (clip, name, depth*1000., at))

        max_slip = 0.
        if clip in ("walk", "run"):
            speed = WALK_SPEED if clip == "walk" else RUN_SPEED
            if abs(float(meta.get("ground_speed", -1.))-speed) > 1e-9:
                self.fail(clip+": inconsistent stored ground speed")
            period = duration
            stance = float(meta["stance"])
            offset = float(meta["offset"])
            for side, _ in SIDES:
                samples = np.asarray(pad_samples[side])
                phase_offset = offset+(0. if side == "R" else period*.5)
                phase = np.remainder(times+phase_offset, period)
                choose = np.flatnonzero(
                    (phase <= stance+1e-7) & (times < duration-.0001))
                order = choose[np.argsort(phase[choose])]
                corrected = samples[order].copy()
                corrected[:, :, 1] += (
                    phase[order]*speed/FPS)[:, None]
                # Test the actual plantar vertices against their position
                # at touchdown, not merely the metatarsal joint.
                delta = corrected-corrected[0]
                drift = np.linalg.norm(delta, axis=2)
                slip = float(drift.max())
                max_slip = max(max_slip, slip)
                max_stride_errors[side] = slip
                print("  %s foot: %d stance samples; "
                      "max 3D plantar drift %.3f mm" %
                      (side, len(order), 1000.*slip))
            if max_slip > .003001:
                self.fail(clip+": planted-foot drift >3 mm")
            if clip == "run" and not any(airborne):
                self.fail("run: no aerial phase")

        elif clip in ("idle", "bite", "hit"):
            for side, _ in SIDES:
                samples = np.asarray(pad_samples[side])
                slip = float(np.max(np.linalg.norm(samples-samples[0], axis=2)))
                max_slip = max(max_slip, slip)
                max_stride_errors[side] = slip
            if max_slip > .003001:
                self.fail(clip+": stationary feet moved >3 mm")

        closure = 0.
        velocity_max = 0.
        velocity_rms = 0.
        if clip in LOOPS:
            first = example_positions[0.]
            last = example_positions[float(duration)]
            closure = float(np.max(np.linalg.norm(first-last, axis=1)))
            # One-sided second-order estimates remove most of the apparent
            # mismatch introduced by ordinary stride acceleration.
            va = (-3.*first+4.*example_positions[.5]-example_positions[1.])*FPS
            vb = (3.*last-4.*example_positions[duration-.5]
                  +example_positions[duration-1.])*FPS
            difference = np.linalg.norm(va-vb, axis=1)
            velocity_max = float(difference.max())
            velocity_rms = float(np.sqrt(np.mean(difference**2)))
            reference = float(np.sqrt(np.mean(
                np.sum(.5*(va*va+vb*vb), axis=1))))
            if closure > 5e-6:
                self.fail(clip+": loop position mismatch")
            if velocity_rms > max(.055, .33*reference):
                self.fail(clip+": loop velocity mismatch")
            print("  Loop closure %.6f mm, velocity residual "
                  "RMS %.4f / max %.4f m/s" %
                  (closure*1000., velocity_rms, velocity_max))

        if clip in ("bite", "hit"):
            delta = float(np.max(np.linalg.norm(
                example_positions[float(duration)]-example_positions[0.],
                axis=1)))
            if delta > 5e-6:
                self.fail(clip+": recovery differs from idle")

        print("  Minimum Z [LOD0,1,2] mm:", np.round(min_z*1000., 3),
              "| frames", min_frame)
        print("  Bone length/other-translation/scale/root errors:",
              ["%.3g" % v for v in bone_error])
        print("  Highest knee relative to back %.2f mm at %.1f" %
              (max_knee*1000., knee_at))
        print("  Max stretch %.3fx | compression %.3fx | location %s" %
              (max_stretch, minimum_ratio, stretch_location))
        print("  Peak reversed-face count %d; max rest-area fraction %.6f; %s" %
              (max_flips, max_flip_area, flip_location))
        for label, (number, depth, at) in max_collisions.items():
            print("  %-12s %4d intersecting pairs, "
                  "estimated depth %.3f mm at %.1f" %
                  (label, number, depth*1000., at))
        if clip == "run":
            print("  Aerial samples:", sum(airborne), "/", len(airborne))

        result = {
            "min_z_m": min_z.tolist(),
            "min_z_frame": min_frame.tolist(),
            "max_slip_m": max_slip,
            "stance_slip_m": max_stride_errors,
            "closure_m": closure,
            "velocity_rms_m_s": velocity_rms,
            "velocity_max_m_s": velocity_max,
            "max_knee_above_back_m": max_knee,
            "bone_errors": bone_error.tolist(),
            "max_stretch": max_stretch,
            "minimum_edge_ratio": minimum_ratio,
            "stretch_location": stretch_location,
            "flipped_faces": max_flips,
            "max_flip_area_fraction": max_flip_area,
            "flip_location": flip_location,
            "interpenetration": max_collisions,
            "aerial_samples": sum(airborne),
        }
        if clip == "death":
            last = example_positions[float(duration)]
            hold = example_positions[float(duration-6)]
            hold_error = float(np.max(np.linalg.norm(last-hold, axis=1)))
            result["held_pose_error_m"] = hold_error
            if hold_error > 5e-6:
                self.fail("death: final hold is moving")
            result["support"] = self.death_support(last)
        self.report[clip] = result
        return example_positions[0.]

    def run(self):
        self.check_weights()
        idle_start = None
        for clip in CLIPS:
            first = self.check_clip(clip)
            if clip == "idle":
                idle_start = first
            elif clip in ("bite", "hit", "death") and first is not None:
                match = float(np.max(np.linalg.norm(first-idle_start, axis=1)))
                print("  Common idle start error: %.7f mm" % (1000.*match))
                if match > 5e-6:
                    self.fail(clip+": different first pose")
        print("\n"+"="*91)
        print("CLIP       MIN Z mm (0 / 1 / 2)       SLIP mm   EDGE MAX   FLIPS    VEL RMS")
        print("-"*91)
        for clip, q in self.report.items():
            z = np.array(q["min_z_m"])*1000.
            print("%-9s %7.3f %7.3f %7.3f       %7.3f    %6.3f     %4d     %.4f" %
                  (clip, *z, q["max_slip_m"]*1000., q["max_stretch"],
                   q["flipped_faces"], q["velocity_rms_m_s"]))
        print("="*91)
        print("Godot axes: (Blender X, Blender Z, -Blender Y)")
        print("Animated union AABB position:", np.round(self.lower, 6))
        print("Animated union AABB maximum: ", np.round(self.upper, 6))
        print("Animated union AABB size:    ", np.round(self.upper-self.lower, 6))
        print("WALK_SPEED %.3f m/s | RUN_SPEED %.3f m/s" %
              (WALK_SPEED, RUN_SPEED))

        WORK.mkdir(parents=True, exist_ok=True)
        path = WORK / "animation_audit.json"
        payload = {
            "clips": self.report,
            "godot_aabb": {
                "position": self.lower.tolist(),
                "maximum": self.upper.tolist(),
                "size": (self.upper-self.lower).tolist(),
            },
            "failures": self.failures,
        }
        path.write_text(json.dumps(
            payload, indent=2, default=lambda v: v.item()
            if isinstance(v, np.generic) else str(v)))
        print("Wrote", path)
        return not self.failures


def main():
    t0 = time.monotonic()
    if not RIGGED.is_file():
        raise FileNotFoundError("Run 09_rig.py and 10_animate.py first.")
    bpy.ops.wm.open_mainfile(filepath=str(RIGGED))
    audit = Audit()
    passed = audit.run()
    print("\nOVERALL:", "PASS" if passed else "FAIL",
          "| elapsed %.1fs" % (time.monotonic()-t0), flush=True)
    for issue in audit.failures:
        print(" -", issue)
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Shared rest skeleton, anatomical weights and skeletal math for stage 3.

The skeleton is expressed entirely in armature-space metres. Positive X
is the existing asset's right side. All paired bones have explicit _R/_L
suffixes. There are no IK helpers or non-deforming control chains.
"""
from pathlib import Path
import json
import math
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from coelo_shape import (
    ROOT, HIP, KNEE, ANKLE, MTP, TOES, SHOULDER, ELBOW, WRIST,
    FINGERS, CLAWS, JAW_PIVOT, BODY, profile
)

SOURCE = ROOT / "source" / "coelophysis_skinned.blend"
RIGGED = ROOT / "source" / "coelophysis_rigged.blend"
GLB = ROOT / "coelophysis.glb"
WORK = ROOT / "work"

FPS = 30
WALK_SPEED = .98
RUN_SPEED = 4.05
CLIPS = ("idle", "walk", "run", "bite", "hit", "death")
LOOPS = ("idle", "walk", "run")

# Number of intervals. Frame 1 is the first sample. Looping actions also
# have a duplicate closing sample after the last complete interval.
DURATIONS = {
    "idle": 120,
    "walk": 20,
    "run": 12,
    "bite": 24,
    "hit": 16,
    "death": 54,
}

GAITS = {
    "walk": {
        "period": 20,
        "stance": 12.,
        "roll_start": 9.,
        "offset": 3.,
        "speed": WALK_SPEED,
        "front": .175,
        "track": .053,
    },
    "run": {
        "period": 12,
        "stance": 4.,
        "roll_start": 2.25,
        "offset": 1.,
        "speed": RUN_SPEED,
        "front": .242,
        "track": .052,
    },
}

SIDES = (("R", 1.), ("L", -1.))
TOE_NAMES = ("inner", "middle", "outer")
TOE_BREAK_Y = .064
TOE_BREAK_Z = .0090


def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def unit(v):
    v = np.asarray(v, float)
    return v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-14)


def mirror(p, sign):
    p = np.asarray(p, float).copy()
    p[0] *= sign
    return p


def centre(y):
    return np.array([0., y, float(profile(y)[0])], float)


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1., 0., 0.], [0., c, -s], [0., s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0., s], [0., 1., 0.], [-s, 0., c]])


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])


def euler(pitch=0., roll=0., yaw=0.):
    return rz(yaw)@ry(roll)@rx(pitch)


def frame(direction, lateral=(1., 0., 0.)):
    """Right-handed frame: second column along the bone, first lateral."""
    d = unit(direction)
    a = np.asarray(lateral, float)
    a = a-d*np.dot(a, d)
    if np.linalg.norm(a) < 1e-9:
        a = np.eye(3)[np.argmin(np.abs(d))]
        a = a-d*np.dot(a, d)
    a = unit(a)
    return np.column_stack((a, d, unit(np.cross(a, d))))


def aim(rest, target, lateral=(1., 0., 0.)):
    return frame(target, lateral)@frame(rest).T


def rodrigues(axis, angle):
    return Rotation.from_rotvec(unit(axis)*angle).as_matrix()


def rotation_blend(a, b, amount):
    if amount <= 0.:
        return np.array(a, copy=True)
    if amount >= 1.:
        return np.array(b, copy=True)
    delta = np.swapaxes(a, -1, -2)@b
    rv = Rotation.from_matrix(delta).as_rotvec()
    return a@Rotation.from_rotvec(rv*amount).as_matrix()


def arc_stations(y0, y1, count):
    ys = np.linspace(y0, y1, 2049)
    z = profile(ys)[:, 0]
    length = np.r_[0., np.cumsum(np.hypot(np.diff(ys), np.diff(z)))]
    return np.interp(np.linspace(0., length[-1], count+1), length, ys)


def toe_break(index, sign):
    d = np.asarray(TOES[index])
    x = float(np.interp(TOE_BREAK_Y, d[:, 1], d[:, 0]))
    return np.array([sign*x, TOE_BREAK_Y, TOE_BREAK_Z])


class Skeleton:
    def __init__(self):
        self.names = []
        self.index = {}
        self.parent = []
        self.h = []
        self.t = []
        self.add("root", (0., 0., 0.), (0., .105, 0.), None)
        self.add("hips", (0., 0., HIP[2]), (0., .087, .432), "root")

        spine_points = [
            np.array([0., 0., HIP[2]]),
            centre(.149), centre(.296), centre(.445)]
        self.spine_y = np.array([p[1] for p in spine_points])
        previous = "hips"
        for i in range(3):
            name = "spine_%02d" % (i+1)
            self.add(name, spine_points[i], spine_points[i+1], previous)
            previous = name

        self.neck_y = arc_stations(.445, .800, 6)
        for i in range(6):
            name = "neck_%02d" % (i+1)
            self.add(name, centre(self.neck_y[i]),
                     centre(self.neck_y[i+1]), previous)
            previous = name

        self.add("head", centre(.800), (0., 1.045, .657), previous)
        self.add("jaw", JAW_PIVOT, (0., 1.039, .642), "head")

        self.tail_y = np.array(
            [0., -.133, -.267, -.402, -.537, -.672,
             -.807, -.942, -1.077, -1.212, -1.350])
        previous = "hips"
        for i in range(10):
            name = "tail_%02d" % (i+1)
            self.add(name, centre(self.tail_y[i]),
                     centre(self.tail_y[i+1]), previous)
            previous = name

        for side, sign in SIDES:
            def p(v):
                return mirror(v, sign)

            self.add("shoulder_"+side, p((.026, .351, .456)),
                     p(SHOULDER), "spine_03")
            self.add("upper_arm_"+side, p(SHOULDER),
                     p(ELBOW), "shoulder_"+side)
            self.add("forearm_"+side, p(ELBOW),
                     p(WRIST), "upper_arm_"+side)

            knuckles = np.mean(
                [np.asarray(digit[1][:3]) for digit in FINGERS], axis=0)
            self.add("hand_"+side, p(WRIST), p(knuckles),
                     "forearm_"+side)

            for i, digit in enumerate(FINGERS):
                first = "finger_%02d_01_%s" % (i+1, side)
                second = "finger_%02d_02_%s" % (i+1, side)
                self.add(first, p(digit[0][:3]), p(digit[2][:3]),
                         "hand_"+side)
                self.add(second, p(digit[2][:3]), p(CLAWS[i+4][3]), first)

            self.add("thigh_"+side, p(HIP), p(KNEE), "hips")
            self.add("shin_"+side, p(KNEE), p(ANKLE), "thigh_"+side)
            self.add("metatarsus_"+side, p(ANKLE), p(MTP), "shin_"+side)
            for i, toe in enumerate(TOE_NAMES):
                first = "toe_%s_01_%s" % (toe, side)
                second = "toe_%s_02_%s" % (toe, side)
                joint = toe_break(i, sign)
                self.add(first, p(MTP), joint, "metatarsus_"+side)
                self.add(second, joint, p(CLAWS[i][3]), first)
            self.add("hallux_"+side, p(TOES[3][0][:3]), p(CLAWS[3][3]),
                     "metatarsus_"+side)

        self.h = np.asarray(self.h, float)
        self.t = np.asarray(self.t, float)
        self.parent = np.asarray(self.parent, np.int32)
        self.vec = self.t-self.h
        self.length = np.linalg.norm(self.vec, axis=1)
        self.count = len(self.names)
        self.left_right = np.arange(self.count)
        for side, other in (("_R", "_L"), ("_L", "_R")):
            for i, name in enumerate(self.names):
                if name.endswith(side):
                    self.left_right[i] = self.index[name[:-2]+other]

    def add(self, name, head, tail, parent):
        if name in self.index:
            raise ValueError("Duplicate bone "+name)
        self.index[name] = len(self.names)
        self.names.append(name)
        self.parent.append(-1 if parent is None else self.index[parent])
        self.h.append(np.asarray(head, float))
        self.t.append(np.asarray(tail, float))

    def __getitem__(self, name):
        return self.index[name]

    def fk(self, rotations, hips):
        """Global joint positions from global rest-to-pose rotations."""
        joints = np.empty_like(self.h)
        joints[0] = self.h[0]
        joints[1] = hips
        for i in range(2, self.count):
            parent = self.parent[i]
            joints[i] = (joints[parent]+rotations[parent]@
                         (self.h[i]-self.h[parent]))
        return joints

    def bone_matrices(self, rotations, hips):
        joints = self.fk(rotations, hips)
        matrices = np.tile(np.eye(4), (self.count, 1, 1))
        matrices[:, :3, :3] = rotations
        matrices[:, :3, 3] = joints-np.einsum("bij,bj->bi", rotations, self.h)
        return matrices


SK = Skeleton()


def part_inventory(obj):
    return json.loads(obj["parts_json"])


def segment_distances(p, stations):
    """Minimum distances and arc coordinates of points along a ray."""
    stations = np.asarray(stations, float)
    arc = np.r_[0., np.cumsum(
        np.linalg.norm(np.diff(stations, axis=0), axis=1))]
    best = np.full(len(p), np.inf)
    along = np.zeros(len(p))
    for i, (a, b) in enumerate(zip(stations[:-1], stations[1:])):
        d = b-a
        t = np.clip((p-a)@d/max(float(d@d), 1e-16), 0., 1.)
        delta = p-(a+t[:, None]*d)
        d2 = np.einsum("ij,ij->i", delta, delta)
        take = d2 < best
        best[take] = d2[take]
        along[take] = arc[i]+t[take]*(arc[i+1]-arc[i])
    return np.sqrt(best), along, arc


def partition(w, ids, mask, assignments):
    """Replace a fraction of an existing partition of unity."""
    if len(ids) == 0:
        return
    amount = np.clip(np.broadcast_to(mask, (len(ids),)), 0., 1.)
    w[ids] *= (1.-amount[:, None])
    for bone, value in assignments:
        w[ids, SK[bone]] += amount*np.asarray(value)


def axial_weights(p):
    n = len(p)
    w = np.zeros((n, SK.count), float)
    y = p[:, 1]
    w[:, SK["hips"]] = 1.
    ids = np.arange(n)

    def transition(previous, following, value):
        amount = w[:, SK[previous]]*value
        w[:, SK[previous]] -= amount
        w[:, SK[following]] += amount

    previous = "hips"
    for i in range(10):
        following = "tail_%02d" % (i+1)
        centre_y = SK.tail_y[i]
        width = .073 if i == 0 else .067
        transition(previous, following,
                   1.-smooth(centre_y-width, centre_y+width, y))
        previous = following

    transition("hips", "spine_01", smooth(-.012, .091, y))
    previous = "spine_01"
    for i in range(1, 3):
        following = "spine_%02d" % (i+1)
        joint = SK.spine_y[i]
        transition(previous, following, smooth(joint-.087, joint+.087, y))
        previous = following

    for i in range(6):
        name = "neck_%02d" % (i+1)
        joint = SK.neck_y[i]
        width = .048 if i == 0 else min(
            .045, .70*(SK.neck_y[i+1]-SK.neck_y[i]))
        transition(previous, name, smooth(joint-width, joint+width, y))
        previous = name
    transition("neck_06", "head", smooth(.753, .814, y))

    # No axial deformation of the facial capsule or upper mouth.
    anterior = y > .819
    w[anterior] = 0.
    w[anterior, SK["head"]] = 1.
    return w


GROIN_SIGMA = np.array([.012, .022, .022])
GROIN_GATE = (.262, .300)


def leg_field(p):
    """Raw thigh share. It has hard edges; groin_weights softens them."""
    x, y, z = p.T
    side = smooth(.009, .053, x)
    lateral_height = z-.77*np.clip(x-.065, -.042, .042)
    proximal = (1.-smooth(.286, .443, lateral_height))
    proximal *= smooth(-.102, -.013, y)*(1.-smooth(.146, .208, y))*side
    detached = ((1.-smooth(.312, .345, z))
                *smooth(.010, .035, x)
                *smooth(-.119, -.063, y)
                *(1.-smooth(.165, .225, y)))
    leg = np.maximum(proximal, detached)
    leg[(z < .297) & (y < .211) & (x > .018)] = 1.
    leg[(z < .110) & (y < .210)] = 1.
    return leg


def groin_weights(p):
    """Thigh share averaged over a small ball where the leg joins the trunk.

    The average is a function of position only, so every LOD gets the same
    field. The free leg below the groin keeps its exact, unblurred value.
    """
    leg = leg_field(p)
    amount = smooth(*GROIN_GATE, p[:, 2])
    near = np.flatnonzero((amount > 0.) & (p[:, 1] > -.20) & (p[:, 1] < .30))
    nodes, node_weights = np.polynomial.hermite_e.hermegauss(5)
    total = np.zeros(len(near))
    for i, a in enumerate(nodes):
        for j, b in enumerate(nodes):
            for k, c in enumerate(nodes):
                shifted = p[near]+GROIN_SIGMA*np.array([a, b, c])
                shifted[:, 0] = np.abs(shifted[:, 0])
                total += (node_weights[i]*node_weights[j]*node_weights[k]
                          *leg_field(shifted))
    total /= node_weights.sum()**3
    total *= smooth(0., .020, p[near, 0])  # the midline stays on the trunk
    leg[near] += amount[near]*(total-leg[near])
    return leg


def half_body_weights(p):
    """Anatomical partitions in the positive-X half of rest space."""
    p = np.asarray(p, float)
    x, y, z = p.T
    w = axial_weights(p)
    ids = np.arange(len(p))

    leg = groin_weights(p)

    # Knee and hock coordinates are measured along the joint bisectors.
    knee_flow = unit(unit(np.subtract(KNEE, HIP))+
                     unit(np.subtract(ANKLE, KNEE)))
    knee_dist = (p-np.asarray(KNEE))@knee_flow
    shin = smooth(-.034, .035, knee_dist)
    shin = np.maximum(shin, 1.-smooth(.226, .262, z))
    hock_flow = unit(unit(np.subtract(ANKLE, KNEE))+
                     unit(np.subtract(MTP, ANKLE)))
    hock_dist = (p-np.asarray(ANKLE))@hock_flow
    meta = smooth(-.0205, .022, hock_dist)
    meta = np.maximum(meta, 1.-smooth(.092, .119, z))
    meta *= 1.-smooth(.157, .186, z)
    shin = np.maximum(shin, meta)

    partition(w, ids, leg, [
        ("thigh_R", 1.-shin),
        ("shin_R", shin*(1.-meta)),
        ("metatarsus_R", shin*meta),
    ])

    # Digital rays are assigned only inside the foot compartment.
    # Independent ray ownership prevents nearest-bone bleed across toes.
    foot = np.flatnonzero((z < .091) & (y < .170))
    if len(foot):
        pp = p[foot]
        xx, yy, zz = pp.T
        ray_d = []
        for d in TOES[:3]:
            distance, _, _ = segment_distances(pp, np.asarray(d)[:, :3])
            ray_d.append(distance)
        owner = np.argmin(np.column_stack(ray_d), axis=1)

        toe_weight = np.maximum(
            smooth(-.012, .018, yy),
            1.-smooth(.0115, .0320, zz))
        toe_weight *= 1.-smooth(.029, .045, zz)
        toe_weight[(zz < .0095) & (yy > -.010)] = 1.
        toe_weight[(yy > .019) & (zz < .027)] = 1.

        for i, name in enumerate(TOE_NAMES):
            loc = np.flatnonzero(owner == i)
            ii = foot[loc]
            if not len(ii):
                continue
            # All terminal plantar-pad vertices are rigid distal phalanges.
            distal = smooth(.047, .067, yy[loc])
            distal = np.maximum(
                distal,
                smooth(.050, .062, yy[loc])*
                (1.-smooth(.010, .016, zz[loc])))
            distal[yy[loc] >= .067] = 1.
            partition(w, ii, toe_weight[loc], [
                ("toe_%s_01_R" % name, 1.-distal),
                ("toe_%s_02_R" % name, distal),
            ])

        hallux = (smooth(.002, .011, .071-xx)
                  *(1.-smooth(-.008, .004, yy))
                  *smooth(.025, .037, zz)
                  *(1.-smooth(.060, .082, zz)))
        partition(w, foot, hallux, [("hallux_R", 1.)])

    # Forelimb compartment: lateral and longitudinal gates are separate
    # from the breast. Below the free elbow the partition is rigidly arm.
    arm_side = smooth(.043, .081, x)
    shoulder_plane = z-.58*np.clip(x-.060, -.021, .045)
    arm = ((1.-smooth(.354, .455, shoulder_plane))*arm_side
           *smooth(.229, .286, y)*(1.-smooth(.412, .469, y)))
    arm[(z < .366) & (y > .252) & (y < .430) & (x > .055)] = 1.

    humerus_dir = unit(np.subtract(ELBOW, SHOULDER))
    along_upper = (p-np.asarray(SHOULDER))@humerus_dir
    upper = smooth(-.019, .046, along_upper)
    elbow_dir = unit(unit(np.subtract(ELBOW, SHOULDER))+
                     unit(np.subtract(WRIST, ELBOW)))
    along_elbow = (p-np.asarray(ELBOW))@elbow_dir
    fore = smooth(-.021, .021, along_elbow)
    wrist_dir = unit(np.subtract(WRIST, ELBOW))
    along_wrist = (p-np.asarray(WRIST))@wrist_dir
    hand = smooth(-.014, .016, along_wrist)
    hand = np.maximum(hand, 1.-smooth(.241, .258, z))
    hand *= 1.-smooth(.278, .311, z)
    fore = np.maximum(fore, hand)
    upper = np.maximum(upper, fore)

    partition(w, ids, arm, [
        ("shoulder_R", 1.-upper),
        ("upper_arm_R", upper*(1.-fore)),
        ("forearm_R", fore*(1.-hand)),
        ("hand_R", hand),
    ])

    fingers = np.flatnonzero(
        (y > .282) & (y < .427) & (z < .267) & (x > .053))
    if len(fingers):
        pp = p[fingers]
        distances, alongs, arcs = [], [], []
        for digit in FINGERS:
            stations = np.asarray(digit)[:, :3]
            d, a, arc = segment_distances(pp, stations)
            distances.append(d)
            alongs.append(a)
            arcs.append(arc)
        ownership = np.argmin(np.column_stack(distances), axis=1)
        for i in range(3):
            local = np.flatnonzero(ownership == i)
            if not len(local):
                continue
            ii = fingers[local]
            distance = alongs[i][local]
            arc = arcs[i]
            # The palm fades before the rays separate. There is never a
            # weighted interpolation between two different digital rays.
            finger = smooth(.002, arc[1]+.005, distance)
            distal = smooth(arc[2]-.007, arc[2]+.007, distance)
            partition(w, ii, finger, [
                ("finger_%02d_01_R" % (i+1), 1.-distal),
                ("finger_%02d_02_R" % (i+1), distal),
            ])

    return w


def normalize_weights(w):
    w = np.maximum(np.asarray(w, float), 0.)
    w[w < 1e-7] = 0.
    keep = np.argpartition(w, -4, axis=1)[:, -4:]
    sparse = np.zeros_like(w)
    rows = np.arange(len(w))[:, None]
    sparse[rows, keep] = w[rows, keep]
    sums = sparse.sum(axis=1)
    if np.any(sums < 1e-10):
        raise RuntimeError("Unweighted vertices in anatomical partition.")
    sparse /= sums[:, None]
    return sparse


def body_weights(p):
    """Evaluate only the positive half and copy the exact reflected weights."""
    p = np.asarray(p, float)
    positive = np.flatnonzero(p[:, 0] >= -1e-8)
    negative = np.flatnonzero(p[:, 0] < -1e-8)
    pp = p[positive].copy()
    pp[:, 0] = np.abs(pp[:, 0])
    w = np.zeros((len(p), SK.count), float)
    w[positive] = normalize_weights(half_body_weights(pp))
    if len(negative):
        distance, match = cKDTree(pp).query(p[negative]*[-1., 1., 1.])
        if np.max(distance) > 2e-6:
            raise RuntimeError("Unpaired primary surface vertices.")
        w[negative] = w[positive[match]][:, SK.left_right]
    return w


def part_weights(name, p):
    p = np.asarray(p, float)
    if name == "Body":
        return body_weights(p)

    w = np.zeros((len(p), SK.count), float)

    if name == "Mandible" or name.startswith("Dentary_"):
        bone = "jaw"
    elif name.startswith(("Maxillary_", "Eye.")):
        bone = "head"
    elif name.startswith("Pes_Claw_"):
        side = name[-1]
        i = int(name.split("_")[-1].split(".")[0])
        bone = ("hallux_"+side if i == 3 else
                "toe_%s_02_%s" % (TOE_NAMES[i], side))
    elif name.startswith("Manus_Claw_"):
        side = name[-1]
        i = int(name.split("_")[-1].split(".")[0])
        bone = "finger_%02d_02_%s" % (i+1, side)
    elif name.startswith("Wattle_"):
        # Sample the attachment, not the hanging tip. Each strand stays
        # coherent and cannot be captured by an adjacent neck segment.
        if name == "Wattle_Long":
            y = .723
        elif name == "Wattle_Short":
            y = .698
        else:
            y = .780
        anchor = centre(y)[None, :]
        anchor_weights = normalize_weights(axial_weights(anchor))[0]
        w[:] = anchor_weights
        return w
    else:
        raise ValueError("Unknown anatomical component: "+name)
    w[:, SK[bone]] = 1.
    return w


def read_weights(obj):
    result = np.zeros((len(obj.data.vertices), SK.count), float)
    mapping = {group.index: SK[group.name] for group in obj.vertex_groups
               if group.name in SK.index}
    for vertex in obj.data.vertices:
        for item in vertex.groups:
            if item.group in mapping:
                result[vertex.index, mapping[item.group]] = item.weight
    return result


def mesh_positions(obj, depsgraph=None):
    if depsgraph is not None:
        obj = obj.evaluated_get(depsgraph)
    me = obj.data
    a = np.empty(len(me.vertices)*3, np.float32)
    me.vertices.foreach_get("co", a)
    p = a.reshape(-1, 3).astype(np.float64)
    m = np.asarray(obj.matrix_world, float)
    return p@m[:3, :3].T+m[:3, 3]


def mesh_faces(obj):
    me = obj.data
    me.calc_loop_triangles()
    a = np.empty(len(me.loop_triangles)*3, np.int32)
    me.loop_triangles.foreach_get("vertices", a)
    return a.reshape(-1, 3)


def activate_action(rig, action):
    animation = rig.animation_data_create()
    animation.action = action
    if len(action.slots):
        try:
            animation.action_slot = action.slots[0]
        except (AttributeError, TypeError):
            pass


def set_time(scene, frame):
    base = int(math.floor(frame))
    scene.frame_set(base, subframe=float(frame-base))


def enable_lods(bpy):
    objects = []
    for level in range(3):
        coll = bpy.data.collections.get("LOD%d" % level)
        if coll is not None:
            coll.hide_viewport = False
        obj = bpy.data.objects["LOD%d" % level]
        obj.hide_viewport = False
        obj.hide_set(False)
        objects.append(obj)
    bpy.context.view_layer.update()
    return objects


def action_metadata(action):
    return json.loads(action.get("astra_motion", "{}"))


def godot_points(v):
    return np.column_stack((v[:, 0], v[:, 2], -v[:, 1]))

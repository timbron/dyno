"""Analytic biped animation, FK conversion and slotted Blender actions.

Run: python3 10_animate.py

All pose calculations are in armature rest space. Only hips may translate.
Contact-sensitive actions receive additional subframe samples to constrain
linear interpolation between the 30 fps frame samples.
"""
import sys
import os
import math
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"

import bpy
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares

from coelo_rig import (
    RIGGED, SK, SIDES, TOE_NAMES, TOE_BREAK_Y, TOE_BREAK_Z,
    FPS, WALK_SPEED, RUN_SPEED, CLIPS, LOOPS, DURATIONS, GAITS,
    HIP, KNEE, ANKLE, MTP, CLAWS, JAW_PIVOT,
    smooth, unit, mirror, rx, ry, rz, euler, aim, rodrigues,
    rotation_blend, mesh_positions, read_weights, enable_lods,
    activate_action
)

PI = math.pi
TAU = 2.*PI
RAD = PI/180.
M = np.asarray(MTP, float)
A = np.asarray(ANKLE, float)
REST_HIPS = np.array([0., 0., HIP[2]], float)
META_LENGTH = float(np.linalg.norm(A-M))
REST_META_ANGLE = math.atan2(A[1]-M[1], A[2]-M[2])
MID_TIP = np.asarray(CLAWS[1][3], float)
MID_JOINT = np.array([M[0], TOE_BREAK_Y, TOE_BREAK_Z], float)


def ss(a, b, x):
    return float(smooth(a, b, x))


def pulse(x, begin, peak, end):
    return ss(begin, peak, x)*(1.-ss(peak, end, x))


def key_curve(t, points):
    if t <= points[0][0]:
        return float(points[0][1])
    for (a, va), (b, vb) in zip(points[:-1], points[1:]):
        if t <= b:
            return va+(vb-va)*ss(a, b, t)
    return float(points[-1][1])


def empty_pose():
    return np.tile(np.eye(3), (SK.count, 1, 1)), REST_HIPS.copy()


def set_rot(r, name, value):
    r[SK[name]] = value


def solve_knee(hip, ankle, sign):
    """Exact two-link IK after choosing the moving hock position."""
    femur = SK.length[SK["thigh_R"]]
    tibia = SK.length[SK["shin_R"]]
    delta = ankle-hip
    distance = float(np.linalg.norm(delta))
    if distance >= femur+tibia-1e-6 or distance <= abs(femur-tibia)+1e-6:
        raise RuntimeError(
            "Unreachable leg target: %.5f m (legal %.5f..%.5f)" %
            (distance, abs(femur-tibia), femur+tibia))
    axis = delta/distance
    along = (femur*femur-tibia*tibia+distance*distance)/(2.*distance)
    radius = math.sqrt(max(0., femur*femur-along*along))
    circle = hip+along*axis

    # Forward-facing hinge with a controlled, small lateral abduction
    # when a high knee passes the ribcage during the recovery stroke.
    lateral = unit(np.array([1., 0., 0.])-axis*axis[0])
    forward = unit(np.cross(lateral, axis))
    if forward[1] < 0.:
        forward = -forward
    preliminary = circle+radius*forward
    spread = .077+.024*ss(.301, .366, preliminary[2])
    requested = sign*spread
    sine = (requested-circle[0])/max(radius*lateral[0], 1e-10)
    sine = float(np.clip(sine, -.69, .69))
    return circle+radius*(math.sqrt(1.-sine*sine)*forward+sine*lateral)


def place_leg(r, hips, side, sign, mtp, meta_angle,
              proximal_toe=0., distal_toe=0., hallux_curl=0.):
    hip = hips+r[SK["hips"]]@(mirror(HIP, sign)-REST_HIPS)
    ankle = np.asarray(mtp)+META_LENGTH*np.array(
        [0., math.sin(meta_angle), math.cos(meta_angle)])
    knee = solve_knee(hip, ankle, sign)

    for stem, source, target in (
        ("thigh", hip, knee),
        ("shin", knee, ankle),
        ("metatarsus", ankle, mtp),
    ):
        name = stem+"_"+side
        r[SK[name]] = aim(SK.vec[SK[name]], np.asarray(target)-source)

    for toe in TOE_NAMES:
        r[SK["toe_%s_01_%s" % (toe, side)]] = rx(-proximal_toe)
        r[SK["toe_%s_02_%s" % (toe, side)]] = rx(-distal_toe)
    meta = r[SK["metatarsus_"+side]]
    r[SK["hallux_"+side]] = meta@rx(hallux_curl)


def planted(r, hips, meta_adjust=0.):
    for side, sign in SIDES:
        place_leg(r, hips, side, sign, mirror(MTP, sign),
                  REST_META_ANGLE+meta_adjust)


def arm_pose(r, side, sign, swing=0., tuck=0., spread=0.,
             curl=0., wrist=0.):
    chest = r[SK["spine_03"]]
    shoulder = chest@euler(-.20*swing, -sign*.18*spread,
                           sign*.06*swing)
    upper = chest@euler(swing-.20*tuck, -sign*spread, sign*.12*tuck)
    fore = chest@euler(.52*swing+tuck,
                       -sign*.52*spread, sign*.16*tuck)
    hand = fore@euler(wrist, 0., -.08*sign*curl)

    r[SK["shoulder_"+side]] = shoulder
    r[SK["upper_arm_"+side]] = upper
    r[SK["forearm_"+side]] = fore
    r[SK["hand_"+side]] = hand
    for i in range(3):
        first = SK["finger_%02d_01_%s" % (i+1, side)]
        second = SK["finger_%02d_02_%s" % (i+1, side)]
        r[first] = hand@euler(-.20*curl, .09*sign*curl, 0.)
        r[second] = hand@euler(-.64*curl, .21*sign*curl, 0.)


def neck_target(r, hips, pitches, yaws, rolls, target_z=None):
    """Small Newton solve for an absolute head-joint elevation."""
    joints = SK.fk(r, hips)
    base_z = joints[SK["neck_01"], 2]
    names = [SK["neck_%02d" % (i+1)] for i in range(6)]
    common = 0.
    if target_z is not None:
        for _ in range(4):
            z = base_z
            derivative = 0.
            for i, idx in enumerate(names):
                angle = pitches[i]+common
                m = euler(angle, rolls[i], yaws[i])
                v = SK.vec[idx]
                z += (m@v)[2]
                derivative += math.cos(rolls[i])*(
                    math.cos(angle)*v[1]-math.sin(angle)*v[2])
            if abs(derivative) < .02:
                break
            common += (target_z-z)/derivative
            common = float(np.clip(common, -.55, .55))
    for i, idx in enumerate(names):
        r[idx] = euler(pitches[i]+common, rolls[i], yaws[i])


def gait_foot(gait, elapsed, side, sign):
    g = GAITS[gait]
    period = float(g["period"])
    stance = g["stance"]
    speed = g["speed"]
    phase = (elapsed+g["offset"]+(0. if side == "R" else period*.5)) % period
    running = gait == "run"
    swing = max(0., (phase-stance)/(period-stance))

    # Cubic Hermite with equal endpoint velocity -speed. During stance
    # this term is identically zero, not a fitted approximation.
    recovery = swing*swing*(3.-2.*swing)
    line = (g["front"]-speed*phase/FPS
            +speed*period/FPS*recovery)

    if phase <= stance:
        roll = (.56 if running else .415)*ss(g["roll_start"], stance, phase)
        curl = 0.
        clearance = 0.
        angle = ((-.655 if running else -.51)
                 +((.675 if running else .47)
                   -(-.655 if running else -.51))*ss(0., stance, phase))
        lateral = g["track"]
    else:
        if running:
            roll = key_curve(swing, [
                (0., .56), (.22, .875), (.40, .69),
                (.66, .14), (.84, 0.), (1., 0.)])
            curl = key_curve(swing, [
                (0., 0.), (.24, .78), (.44, .68),
                (.69, .10), (.82, 0.), (1., 0.)])
            angle = key_curve(swing, [
                (0., .675), (.095, .71), (.32, .025),
                (.63, -.955), (.82, -.935), (1., -.655)])
            clearance = .066*math.sin(PI*swing)**2
        else:
            roll = key_curve(swing, [
                (0., .415), (.24, .60), (.44, .39),
                (.71, .06), (.86, 0.), (1., 0.)])
            curl = key_curve(swing, [
                (0., 0.), (.27, .48), (.46, .35),
                (.69, .05), (.84, 0.), (1., 0.)])
            angle = key_curve(swing, [
                (0., .47), (.18, .36), (.47, -.36),
                (.76, -.735), (1., -.51)])
            clearance = .034*math.sin(PI*swing)**2
        lateral = g["track"]+(.012 if running else .008)*math.sin(
            PI*swing)**2

    # The distal phalanx remains flat in support. The metatarsal head
    # rises by rotating the proximal ray about its planted distal pad.
    # All three rays use the same transverse flexion line.
    d1 = MID_JOINT-M
    d2 = MID_TIP-MID_JOINT
    toe_vector = rx(-roll)@d1+rx(-curl)@d2
    desired_tip = np.array([sign*lateral,
                            line+(MID_TIP[1]-M[1]), clearance])
    mtp = desired_tip-toe_vector
    mtp[0] = sign*lateral
    return mtp, angle, roll, curl, phase


def locomotion(gait, elapsed):
    running = gait == "run"
    g = GAITS[gait]
    period = g["period"]
    a = TAU*(elapsed+g["offset"])/period
    b = 2.*TAU*(elapsed+g["offset"]-.5*g["stance"])/period
    r, hips = empty_pose()

    hips[0] = (.009 if running else .0135)*math.cos(a-.30)
    hips[1] = (.006 if running else .0034)*math.sin(b+.42)
    hips[2] = ((.405 if running else .418)
               -(.018 if running else .0090)*math.cos(b))
    pitch = (-.037 if running else -.009)+.016*math.sin(b-.27)
    roll = (.040 if running else .048)*math.sin(a+.36)
    yaw = (.055 if running else .066)*math.sin(a-.27)
    r[SK["hips"]] = euler(pitch, roll, yaw)

    for i in range(3):
        u = (i+1)/3.
        r[SK["spine_%02d" % (i+1)]] = euler(
            (-.061 if running else -.011)+.013*math.sin(b-.42*u),
            roll*(1.-.86*u),
            yaw*(1.-1.75*u))

    for i in range(10):
        u = (i+1)/10.
        delay = .16+1.22*u
        tail_pitch = ((.015 if running else .007)
                      +(.021 if running else .011)*math.sin(b-delay))
        tail_yaw = (.054 if running else .065)*math.sin(a-delay)
        tail_yaw *= 1.-.24*u
        r[SK["tail_%02d" % (i+1)]] = euler(
            tail_pitch, roll*(1.-u)*.66, tail_yaw)

    target = ((.595 if running else .660)
              +(.0060 if running else .0042)*math.sin(b+.40))
    neck_target(
        r, hips,
        [(-.11 if running else -.018)
         +.024*math.sin(b-.20*i) for i in range(6)],
        [-yaw*(.63-.095*i)+.009*math.sin(a-.23*i) for i in range(6)],
        [-roll*.15*(1.-i/6.) for i in range(6)],
        target)
    r[SK["head"]] = euler(
        (-.052 if running else -.015)+.012*math.sin(b-.21),
        -.012*math.sin(a+.55), -.017*math.sin(a-.30))
    r[SK["jaw"]] = r[SK["head"]]@rx(
        -.035-.009*math.cos(b) if running else -.006)

    for side, sign in SIDES:
        mtp, angle, toe, curl, phase = gait_foot(gait, elapsed, side, sign)
        place_leg(r, hips, side, sign, mtp, angle, toe, curl, .055*curl)
        swing = (-sign*(.15 if running else .095)*math.cos(a-.44))
        arm_pose(r, side, sign, swing,
                 .165 if running else .055,
                 .075 if running else .035,
                 .20 if running else .095,
                 -.045+.025*math.sin(a*sign))
    return r, hips


def idle(elapsed):
    u = elapsed/DURATIONS["idle"]
    a = TAU*u
    breath = math.sin(2.*a)
    shift = math.sin(a)
    turn = .137*math.sin(a)-.050*math.sin(2.*a)+.038*math.sin(3.*a)
    look = .038*math.sin(3.*a)+.022*math.sin(a)
    r, hips = empty_pose()
    hips += [.012*shift, .0035*math.sin(2.*a),
             .0041*breath-.0030*(1.-math.cos(a))]
    r[SK["hips"]] = euler(.008*breath, .024*shift, -.019*shift)

    for i in range(3):
        r[SK["spine_%02d" % (i+1)]] = euler(
            (.010+.006*i)*breath, .016*shift, -.013*shift)
    for i in range(10):
        u = (i+1)/10.
        lag = .88*u
        r[SK["tail_%02d" % (i+1)]] = euler(
            .013*(math.sin(2.*a-lag)+math.sin(lag)),
            .013*shift*(1.-u),
            (.052+.025*u)*(math.sin(a-lag)+math.sin(lag)))

    neck_target(
        r, hips,
        [.008*breath+.30*look*(i+1)/6. for i in range(6)],
        [turn*(.13+.69*(i+1)/6.) for i in range(6)],
        [.012*shift for _ in range(6)],
        SK.h[SK["head"], 2]+.006*breath+.008*math.sin(a))
    r[SK["head"]] = euler(look, -.045*math.sin(2.*a), turn)
    r[SK["jaw"]] = r[SK["head"]]@rx(-.008*(1.-math.cos(2.*a)))
    for side, sign in SIDES:
        arm_pose(r, side, sign,
                 .020*breath+.016*sign*shift,
                 .016*breath, .012*(1.-math.cos(a)),
                 .050*(1.-math.cos(a)), -.014*breath)
    planted(r, hips)
    return r, hips


def bite(elapsed):
    t = elapsed
    r, hips = empty_pose()
    crouch = key_curve(t, [
        (0., 0.), (6., 1.), (10., .78),
        (13., .88), (18., .42), (24., 0.)])
    coil = pulse(t, 0., 6., 10.8)
    drive = pulse(t, 5.7, 11.4, 22.)
    recovery = pulse(t, 12., 15., 22.)
    gape = key_curve(t, [
        (0., 0.), (3., .055), (7.8, .98),
        (9.5, 1.), (10.6, .76), (12., 0.),
        (13.6, .045), (17., 0.), (24., 0.)])
    hips += [.004*coil, -.036*coil+.049*drive,
             -.057*crouch+.012*drive]
    r[SK["hips"]] = euler(-.059*crouch, .012*coil, -.020*coil)

    for i in range(3):
        r[SK["spine_%02d" % (i+1)]] = euler(
            -.044*crouch-.103*drive+.023*recovery,
            .015*coil, -.022*coil+.013*drive)
    for i in range(10):
        u = (i+1)/10.
        r[SK["tail_%02d" % (i+1)]] = euler(
            -.058*crouch-.043*drive+.024*recovery*u,
            .007*coil, (.025*coil-.028*drive)*(.4+.6*u))

    coil_angles = (.29, .51, .59, .21, -.30, -.48)
    for i in range(6):
        idx = SK["neck_%02d" % (i+1)]
        vec = SK.vec[idx]
        rest_pitch = math.atan2(vec[2], vec[1])
        extension = -.055-rest_pitch
        angle = (coil*coil_angles[i]+drive*extension
                 +.075*recovery*math.sin(.73*i))
        r[idx] = euler(angle, .012*coil, .027*coil-.017*drive)

    r[SK["head"]] = euler(
        -.135*coil-.159*drive+.060*recovery, .020*coil, .026*coil)
    r[SK["jaw"]] = r[SK["head"]]@rx(-50.*RAD*gape)

    for side, sign in SIDES:
        arm_pose(r, side, sign, -.11*coil+.145*drive,
                 .14*crouch, .135*drive, .29*drive, -.085*drive)
    planted(r, hips, -.12*crouch)
    return r, hips


def hit(elapsed):
    t = elapsed
    r, hips = empty_pose()
    strike = pulse(t, 0., 3.2, 10.)
    recoil = pulse(t, 3.1, 6.2, 15.4)
    settle = pulse(t, 7., 10.5, 16.)
    hips += [-.021*strike+.007*recoil,
             -.032*strike-.011*recoil,
             -.039*strike-.014*recoil]
    r[SK["hips"]] = euler(-.04*strike, -.092*strike, .062*strike)

    for i in range(3):
        r[SK["spine_%02d" % (i+1)]] = euler(
            .060*strike-.045*recoil,
            -.110*strike+.034*settle,
            (.07+.03*i)*strike-.028*recoil)
    for i in range(10):
        u = (i+1)/10.
        r[SK["tail_%02d" % (i+1)]] = euler(
            -.018*strike+.026*recoil,
            -.04*strike*(1.-u),
            (.045*strike-.095*recoil+.032*settle)*(.5+.5*u))
    for i in range(6):
        r[SK["neck_%02d" % (i+1)]] = euler(
            (.085+.018*i)*strike-.12*recoil,
            -.14*strike+.055*recoil,
            (.095+.021*i)*strike-.063*recoil)
    r[SK["head"]] = euler(
        .206*strike-.185*recoil+.049*settle,
        -.235*strike+.080*recoil,
        .304*strike-.10*recoil)
    r[SK["jaw"]] = r[SK["head"]]@rx(-.165*strike-.085*recoil)
    for side, sign in SIDES:
        arm_pose(r, side, sign, sign*.17*strike,
                 .12*strike, .18*strike, .145*recoil, -.11*recoil)
    planted(r, hips, -.084*strike)
    return r, hips


class GroundModel:
    """Exact linear-blend skin coefficients for the three game meshes.

    For any set of world rotations, each deformed vertex height is the
    hips height plus a linear combination of the last rows of the bone
    rotations. This provides fast, mesh-aware floor fitting without
    approximating the tail, throat, feet or wattles by collision spheres.
    """

    def __init__(self, objects):
        self.points = np.vstack([mesh_positions(o) for o in objects])
        w = np.vstack([read_weights(o) for o in objects])
        w /= np.maximum(w.sum(axis=1)[:, None], 1e-12)
        self.owner = np.argmax(w, axis=1)
        n = len(w)
        coeff = np.zeros((n, SK.count, 3), np.float64)
        for i in range(1, SK.count):
            coeff[:, i] = w[:, i, None]*(self.points-SK.h[i])
        cumulative = w.copy()
        for i in range(SK.count-1, 1, -1):
            parent = SK.parent[i]
            coeff[:, parent] += cumulative[:, i, None]*(SK.h[i]-SK.h[parent])
            cumulative[:, parent] += cumulative[:, i]
        self.coeff = coeff
        self.flat = coeff.reshape(n, -1)
        self.size = n
        rest = self.heights(np.tile(np.eye(3), (SK.count, 1, 1)),
                            REST_HIPS)
        if np.max(np.abs(rest-self.points[:, 2])) > 3e-6:
            raise RuntimeError("Ground model bind-space consistency failure.")

    def heights(self, r, hips):
        return hips[2]+self.flat@r[:, 2, :].reshape(-1)

    def floor_pose(self, r, hips, touching=False):
        heights = self.heights(r, hips)
        minimum = float(heights.min())
        if touching:
            hips[2] += .00055-minimum
        elif minimum < -.00015:
            hips[2] += .00010-minimum
        return r, hips


class Death:
    """Crouch, progressive rollover, inertial collapse and floor settling."""

    def __init__(self, ground):
        self.ground = ground
        self.end, self.end_hips = self.final_pose()
        self.release, self.release_hips = self.stagger(17.)
        self.release_roll = .255
        self.local_start = ry(-self.release_roll)@self.release
        self.local_end = ry(-PI*.5)@self.end
        self.local_start[0] = np.eye(3)
        self.local_end[0] = np.eye(3)

    def stagger(self, elapsed):
        t = elapsed
        r, hips = empty_pose()
        shock = pulse(t, 0., 4.1, 11.5)
        sink = ss(4., 17., t)
        lean = ss(3., 17., t)
        correction = pulse(t, 5., 9., 15.5)
        hips += [.054*lean-.018*shock,
                 -.025*shock+.024*sink,
                 -.038*shock-.122*sink+.011*correction]

        r[SK["hips"]] = euler(-.055*sink, .255*lean, -.072*shock)
        for i in range(3):
            r[SK["spine_%02d" % (i+1)]] = euler(
                -.07*sink+.040*shock, .255*lean+.035*shock,
                -.088*shock+.030*correction)
        for i in range(6):
            r[SK["neck_%02d" % (i+1)]] = euler(
                .10*shock-.14*sink-.022*i*sink,
                .255*lean+.025*shock, -.12*shock+.034*sink)
        r[SK["head"]] = euler(
            .17*shock-.28*sink, .255*lean-.10*shock, -.19*shock)
        r[SK["jaw"]] = r[SK["head"]]@rx(-.21*shock-.135*sink)
        for i in range(10):
            u = (i+1)/10.
            r[SK["tail_%02d" % (i+1)]] = euler(
                -.047*sink-.025*shock, .255*lean*(1.-.3*u),
                .065*shock-.095*sink*u)

        for side, sign in SIDES:
            step = pulse(t, 3.5, 8., 13.) if side == "R" else 0.
            settle = ss(4., 12.5, t) if side == "R" else 0.
            foot = mirror(MTP, sign)
            foot += [sign*.020*settle, .053*settle, .033*step]
            place_leg(r, hips, side, sign, foot,
                      REST_META_ANGLE-.43*sink-.12*step,
                      .16*step, .12*step)
            arm_pose(r, side, sign,
                     .12*sign*shock+.10*sink,
                     -.085*sink, .19*shock+.13*sink, .14*sink)
        return r, hips

    def final_pose(self):
        r, hips = empty_pose()
        hips[:] = [.286, .082, .113]
        r[SK["hips"]] = ry(PI*.5)
        controls = []
        rotations = []
        groups = []

        def flat(name, bearing, rise, members=()):
            i = SK[name]
            theta = bearing*RAD
            elevation = math.asin(float(np.clip(
                rise/SK.length[i], -.93, .93)))
            direction = np.array([
                math.sin(theta)*math.cos(elevation),
                math.cos(theta)*math.cos(elevation),
                math.sin(elevation)])
            r[i] = aim(SK.vec[i], direction, (0., 0., -1.))
            controls.append(name)
            rotations.append(np.array([math.cos(theta), -math.sin(theta), 0.]))
            groups.append([i]+[SK[m] for m in members])
            return r[i]

        # Spine, lower neck, head and tapered tail lie on their sides.
        # Their centre heights follow their actual lateral radii.
        flat("spine_01", 3., -.036)
        flat("spine_02", 2., -.001)
        flat("spine_03", -2., -.025)
        for i, (angle, dz) in enumerate(zip(
                (12., 31., 43., 35., 17., -3.),
                (-.013, -.006, -.003, -.001, .002, .012))):
            flat("neck_%02d" % (i+1), angle, dz)

        head = flat("head", -13., -.023, ("jaw",))
        r[SK["jaw"]] = head@rx(-.25)

        tail_heights = [.113, .066, .042, .031, .025, .020,
                        .017, .014, .011, .008, .004]
        for i, angle in enumerate(
                (181., 185., 190., 195., 199., 201., 200., 196., 190., 184.)):
            flat("tail_%02d" % (i+1), angle,
                 tail_heights[i+1]-tail_heights[i])

        for side, sign in SIDES:
            if side == "R":
                flat("thigh_R", -49., -.019)
                flat("shin_R", -132., -.009)
                meta = flat("metatarsus_R", -54., .017, ("hallux_R",))
                foot_roll = .355
                foot_yaw = .34
            else:
                flat("thigh_L", -84., -.075)
                flat("shin_L", -156., -.0725)
                meta = flat("metatarsus_L", -56., .013, ("hallux_L",))
                foot_roll = .315
                foot_yaw = .53
            r[SK["hallux_"+side]] = meta@rx(.035)

            toe_ids = []
            for toe in TOE_NAMES:
                for phalanx in (1, 2):
                    idx = SK["toe_%s_%02d_%s" % (toe, phalanx, side)]
                    r[idx] = rz(foot_yaw)@ry(foot_roll)@rx(-.035)
                    toe_ids.append(idx)
            controls.append("foot_"+side)
            rotations.append(np.array([
                math.cos(foot_yaw), math.sin(foot_yaw), 0.]))
            groups.append(toe_ids)

            if side == "R":
                flat("shoulder_R", -48., -.014)
                flat("upper_arm_R", -119., -.009)
                flat("forearm_R", -37., .002)
                hand_bearing = -33.
                hand_drop = -.002
            else:
                flat("shoulder_L", -44., .012)
                flat("upper_arm_L", -49., -.064)
                flat("forearm_L", -37., -.025)
                hand_bearing = -24.
                hand_drop = -.009

            fingers = [
                "finger_%02d_%02d_%s" % (i, j, side)
                for i in range(1, 4) for j in range(1, 3)]
            hand = flat("hand_"+side, hand_bearing, hand_drop, fingers)
            for i in range(1, 4):
                for j in (1, 2):
                    idx = SK["finger_%02d_%02d_%s" % (i, j, side)]
                    r[idx] = hand@rx(-.045*j-.023*i)

        # Fit the world elevation of each natural articulation directly
        # against the actual LBS vertex envelopes of all three LODs.
        nctrl = len(groups)
        u = np.zeros((self.ground.size, nctrl))
        v = np.zeros_like(u)
        coefficient = self.ground.coeff
        names_to_group = {}
        for j, (axis, members) in enumerate(zip(rotations, groups)):
            for bone in members:
                names_to_group[bone] = j
                u[:, j] += coefficient[:, bone]@r[bone, 2]
                derivative = axis[0]*r[bone, 1]-axis[1]*r[bone, 0]
                v[:, j] += coefficient[:, bone]@derivative

        base = self.ground.heights(r, hips)-hips[2]-u.sum(axis=1)
        group_index = np.array([
            names_to_group.get(int(i), nctrl) for i in self.ground.owner])
        regions = []
        for j in range(nctrl+1):
            keep = np.flatnonzero(group_index == j)
            if len(keep):
                label = controls[j] if j < nctrl else "hips"
                weight = 1.
                if label.startswith("shoulder"):
                    weight = .16
                if label in ("thigh_L", "upper_arm_L", "hips"):
                    weight = .15
                if label.startswith("tail"):
                    weight = .85
                regions.append((keep, weight, label))

        def local(x):
            a = x[1:]
            cosine = np.cos(a)
            sine = np.sin(a)
            heights = base+x[0]+u@cosine+v@sine
            active = np.array([ids[np.argmin(heights[ids])]
                               for ids, _, _ in regions])
            values = heights[active]
            weights = np.array([w for _, w, _ in regions])
            weights = np.where(values < .00065, 14., weights)
            return values, weights, active, cosine, sine

        def residual(x):
            values, weights, _, _, _ = local(x)
            return np.r_[weights*(values-.0008),
                         .0040*x[1:], .23*(x[0]-.111)]

        def jacobian(x):
            values, weights, active, cosine, sine = local(x)
            j = np.zeros((len(values)+nctrl+1, nctrl+1))
            j[:len(values), 0] = weights
            j[:len(values), 1:] = (
                -u[active]*sine+v[active]*cosine)*weights[:, None]
            j[len(values):len(values)+nctrl, 1:] = np.eye(nctrl)*.004
            j[-1, 0] = .23
            return j

        limits = np.array([
            .33 if name.startswith(("spine", "neck", "tail", "head"))
            else .49 for name in controls])
        solution = least_squares(
            residual, np.r_[hips[2], np.zeros(nctrl)],
            jac=jacobian, bounds=(np.r_[.092, -limits],
                                  np.r_[.143, limits]),
            max_nfev=100, ftol=1e-10, xtol=1e-10, gtol=1e-10)
        hips[2] = solution.x[0]
        for angle, axis, members in zip(solution.x[1:], rotations, groups):
            change = rodrigues(axis, angle)
            for bone in members:
                r[bone] = change@r[bone]

        r, hips = self.ground.floor_pose(r, hips, True)
        z = self.ground.heights(r, hips)
        print("Death support fit: %d evaluations, hips Z %.4f m" %
              (solution.nfev, hips[2]), flush=True)
        for ids, _, name in regions:
            if name.startswith(("spine", "neck", "tail", "head", "foot")):
                print("  %-16s %.2f mm" % (name, 1000.*z[ids].min()))
        return r, hips

    def sample(self, elapsed):
        if elapsed <= 17.:
            r, hips = self.stagger(elapsed)
            return self.ground.floor_pose(r, hips)
        if elapsed >= 48.:
            return self.end.copy(), self.end_hips.copy()

        t = elapsed
        roll_fraction = ss(17., 34., t)
        bend_fraction = ss(17., 35., t)
        roll_angle = (self.release_roll+(PI*.5-self.release_roll)*roll_fraction
                      +.078*pulse(t, 30., 35., 42.)
                      -.023*pulse(t, 36., 41., 47.))
        local = rotation_blend(self.local_start, self.local_end, bend_fraction)
        r = ry(roll_angle)@local
        r[0] = np.eye(3)

        # Trailing extremities settle at slightly different times.
        for i in range(10):
            idx = SK["tail_%02d" % (i+1)]
            u = (i+1)/10.
            amount = ss(17.+2.*u, 35.+9.*u, t)
            relative = rotation_blend(
                self.local_start[idx], self.local_end[idx], amount)
            r[idx] = ry(roll_angle)@relative
            lift = .090*u*pulse(t, 22.+2.*u, 31.+3.*u, 43.+4.*u)
            r[idx] = rx(-lift)@r[idx]

        for i in range(6):
            idx = SK["neck_%02d" % (i+1)]
            u = (i+1)/6.
            amount = ss(17., 34.+4.*u, t)
            relative = rotation_blend(
                self.local_start[idx], self.local_end[idx], amount)
            r[idx] = ry(roll_angle)@relative
            r[idx] = rx(.068*u*pulse(t, 24., 33., 41.))@r[idx]

        head = SK["head"]
        relative = rotation_blend(
            self.local_start[head], self.local_end[head], ss(17., 39., t))
        r[head] = ry(roll_angle)@relative
        r[head] = rx(.115*pulse(t, 23., 33., 41.))@r[head]
        r[SK["jaw"]] = r[head]@rx(
            -.135-.115*ss(17., 37., t)-.092*pulse(t, 23., 31., 42.))

        hips = self.release_hips+(self.end_hips-self.release_hips)*ss(
            17., 36., t)
        hips[0] += .011*pulse(t, 31., 36., 44.)
        r, hips = self.ground.floor_pose(r, hips, True)
        return r, hips


def pose_to_channels(r, hips, rest_axes):
    """Convert global rest-to-pose rotations to Blender local channels."""
    local = np.empty_like(r)
    local[0] = np.eye(3)
    for i in range(1, SK.count):
        parent = SK.parent[i]
        relative = r[parent].T@r[i]
        local[i] = rest_axes[i].T@relative@rest_axes[i]
    quat_xyzw = Rotation.from_matrix(local).as_quat()
    quaternions = quat_xyzw[:, [3, 0, 1, 2]]
    translation = rest_axes[1].T@(hips-REST_HIPS)
    return quaternions, translation


def action_channels(action, rig):
    """Create one explicit Blender 5 action slot and its channel bag."""
    try:
        slot = action.slots.new(id_type='OBJECT', name=rig.name)
    except TypeError:
        slot = action.slots.new('OBJECT', rig.name)
    layer = action.layers.new("Baked Motion")
    strip = layer.strips.new(type='KEYFRAME')
    bag = strip.channelbag(slot, ensure=True)
    return bag


def write_curve(bag, path, index, times, values):
    curve = bag.fcurves.new(data_path=path, index=index)
    curve.keyframe_points.add(len(times))
    co = np.column_stack((times, values)).astype(np.float32)
    curve.keyframe_points.foreach_set("co", co.ravel())
    for k in curve.keyframe_points:
        k.interpolation = 'LINEAR'
    curve.update()
    return curve


def bake_clip(rig, clip, ground, death_solver, rest_axes):
    duration = DURATIONS[clip]
    # Midpoint guards keep analytic digitigrade contacts stable under
    # Blender's linear quaternion channel interpolation.
    subdivisions = 2 if clip in ("walk", "run", "death") else 1
    elapsed = np.arange(duration*subdivisions+1, dtype=float)/subdivisions
    times = 1.+elapsed
    quats = np.empty((len(times), SK.count, 4), float)
    positions = np.empty((len(times), 3), float)
    corrections = []
    for j, t in enumerate(elapsed):
        if clip == "idle":
            r, hips = idle(t)
        elif clip in GAITS:
            r, hips = locomotion(clip, t)
        elif clip == "bite":
            r, hips = bite(t)
        elif clip == "hit":
            r, hips = hit(t)
        elif clip == "death":
            r, hips = death_solver.sample(t)
        else:
            raise ValueError(clip)

        if clip in ("idle", "bite", "hit", "death") and t == 0.:
            r, hips = idle(0.)
        if clip in ("bite", "hit") and t == duration:
            r, hips = idle(0.)

        before = hips[2]
        if clip != "death":
            r, hips = ground.floor_pose(r, hips)
        corrections.append(abs(hips[2]-before))
        quats[j], positions[j] = pose_to_channels(r, hips, rest_axes)
        if j:
            flip = np.einsum("ij,ij->i", quats[j], quats[j-1]) < 0.
            quats[j, flip] *= -1.

    if clip in LOOPS:
        if np.any(np.einsum("ij,ij->i", quats[-2], quats[0]) < 0.):
            raise RuntimeError(clip+": quaternion winding mismatch at seam")
        quats[-1] = quats[0]
        positions[-1] = positions[0]

    if not np.isfinite(quats).all() or not np.isfinite(positions).all():
        raise RuntimeError(clip+": invalid baked pose")

    action = bpy.data.actions.new(clip)
    action.use_fake_user = True
    action.use_frame_range = True
    action.frame_start = 1.
    action.frame_end = 1.+duration
    try:
        action.use_cyclic = clip in LOOPS
    except AttributeError:
        pass
    bag = action_channels(action, rig)

    # Root remains the unanimated identity parent.
    for i, name in enumerate(SK.names):
        if name == "root":
            continue
        path = 'pose.bones["%s"].rotation_quaternion' % name
        for axis in range(4):
            write_curve(bag, path, axis, times, quats[:, i, axis])
    for axis in range(3):
        write_curve(bag, 'pose.bones["hips"].location',
                    axis, times, positions[:, axis])

    metadata = {
        "name": clip, "fps": FPS, "duration_frames": duration,
        "duration_seconds": duration/FPS, "loop": clip in LOOPS,
        "subdivisions": subdivisions,
        "root_motion": False,
        "ground_speed": GAITS[clip]["speed"] if clip in GAITS else 0.,
    }
    if clip in GAITS:
        metadata.update(GAITS[clip])
    if clip == "bite":
        metadata.update({"gape_degrees": 50., "contact_frame": 13.})
    if clip == "death":
        metadata.update({"settled_frame": 49., "held_until_frame": 55.})

    action["astra_motion"] = json.dumps(metadata, separators=(",", ":"))
    action["ground_speed"] = metadata["ground_speed"]
    action["loop"] = clip in LOOPS
    action["fps"] = FPS
    action["duration_seconds"] = duration/FPS

    print("  %-7s frames 1..%-3d | %5.3fs | %3d keys/channel | "
          "max floor correction %.3f mm" %
          (clip, 1+duration, duration/FPS, len(times),
           1000.*max(corrections)), flush=True)
    return action


def main():
    start = time.monotonic()
    if not RIGGED.is_file():
        raise FileNotFoundError("Run 09_rig.py first.")
    bpy.ops.wm.open_mainfile(filepath=str(RIGGED))
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.render.fps_base = 1.
    rig = bpy.data.objects["Rig"]
    objects = enable_lods(bpy)
    rig.animation_data_clear()

    for action in list(bpy.data.actions):
        if action.name in CLIPS:
            bpy.data.actions.remove(action, do_unlink=True)

    for bone in rig.pose.bones:
        bone.rotation_mode = 'QUATERNION'
        bone.rotation_quaternion = (1., 0., 0., 0.)
        bone.location = (0., 0., 0.)
        bone.scale = (1., 1., 1.)
    scene.frame_set(1)
    bpy.context.view_layer.update()

    axes = np.array([
        np.asarray(rig.data.bones[n].matrix_local.to_3x3(), float)
        for n in SK.names])
    # Remove the tiny numerical noise of Blender's float rest matrices.
    axes = Rotation.from_matrix(axes).as_matrix()

    ground = GroundModel(objects)
    death_solver = Death(ground)
    print("\nBaking 30 fps deform actions:", flush=True)
    actions = {}
    for clip in CLIPS:
        actions[clip] = bake_clip(rig, clip, ground, death_solver, axes)

    activate_action(rig, actions["idle"])
    scene.frame_start = 1
    scene.frame_end = 1+DURATIONS["idle"]
    scene.frame_set(1)
    for level in range(3):
        coll = bpy.data.collections["LOD%d" % level]
        coll.hide_viewport = level != 0
        coll.hide_render = level != 0

    rig["WALK_SPEED"] = WALK_SPEED
    rig["RUN_SPEED"] = RUN_SPEED
    rig["walk_speed"] = WALK_SPEED
    rig["run_speed"] = RUN_SPEED
    rig["clips"] = json.dumps(list(CLIPS))
    rig["idle_frame"] = 1
    scene["WALK_SPEED"] = WALK_SPEED
    scene["RUN_SPEED"] = RUN_SPEED
    scene["stage"] = "03_ANIMATED"
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(RIGGED), compress=True)
    print("\nWALK_SPEED = %.3f m/s" % WALK_SPEED)
    print("RUN_SPEED  = %.3f m/s" % RUN_SPEED)
    print("10_animate: PASS — six slotted actions in %.1fs" %
          (time.monotonic()-start))
    print("Wrote", RIGGED, flush=True)


if __name__ == "__main__":
    main()

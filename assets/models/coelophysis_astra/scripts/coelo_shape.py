"""Coelophysis astra -- stage 1, third sculpt pass.

All dimensions are metres. Positive Y is anterior, positive Z dorsal.
The primary axial outline is the BODY table below. The posterior pelvic
landmark at y=-.15 defines the beginning of the free, 1.20 m tail.
"""
from pathlib import Path
import math
import numpy as np
from scipy.interpolate import PchipInterpolator, CubicSpline
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
RENDERS = ROOT / "renders"
BLEND = ROOT / "source" / "coelophysis.blend"
HIGH = WORK / "coelophysis_high.npz"

HIP = (.065, 0., .430)
JAW_PIVOT = (0., .830, .648)
EYE = (.0234, .878, .6875)
EYE_R = .0134
HEAD_START = .800
SNOUT = 1.050
TAIL = -1.350
FREE_TAIL_BASE = -.150

# PRIMARY EDITABLE OUTLINE: y, centre z, dorsal z, ventral z, half-width.
# In the cheek region the ventral column is the oblique lower boundary
# of the upper cheek. Its lateral surface shares the jaw's underlying
# cross-sectional envelope before the oral opening is carved.
BODY = np.array([
    [-1.3500, .4300, .4307, .4293, .0007],
    [-1.3330, .4304, .4333, .4275, .0025],
    [-1.2800, .4310, .4361, .4258, .0044],
    [-1.1800, .4330, .4406, .4252, .0068],
    [-1.0500, .4360, .4465, .4250, .0090],
    [-.9000,  .4400, .4540, .4250, .0120],
    [-.7500,  .4440, .4620, .4240, .0150],
    [-.6000,  .4475, .4700, .4215, .0190],
    [-.4600,  .4500, .4780, .4160, .0250],
    [-.3500,  .4510, .4860, .4090, .0320],
    [-.2600,  .4510, .4930, .4000, .0400],
    [-.1850,  .4500, .4990, .3870, .0470],
    [-.1500,  .4490, .5030, .3800, .0510],
    [-.1170,  .4480, .5070, .3730, .0550],
    [-.0520,  .4440, .5150, .3570, .0630],
    [ .0000,  .4380, .5170, .3480, .0660],
    [ .0520,  .4310, .5130, .3450, .0650],
    [ .1050,  .4230, .5050, .3410, .0600],
    [ .1520,  .4160, .4980, .3350, .0620],
    [ .2050,  .4100, .4940, .3250, .0690],
    [ .2650,  .4080, .4930, .3190, .0750],
    [ .3200,  .4100, .4940, .3220, .0740],
    [ .3720,  .4150, .4960, .3340, .0680],
    [ .4050,  .4190, .4970, .3420, .0615],
    [ .4320,  .4230, .4990, .3480, .0555],
    [ .4560,  .4300, .5040, .3570, .0500],
    [ .4780,  .4400, .5140, .3690, .0450],
    [ .4970,  .4540, .5310, .3810, .0400],
    [ .5150,  .4740, .5550, .3970, .0357],
    [ .5320,  .5020, .5850, .4175, .0320],
    [ .5500,  .5360, .6170, .4480, .0292],
    [ .5680,  .5730, .6450, .4890, .0268],
    [ .5880,  .6090, .6690, .5360, .0250],
    [ .6120,  .6420, .6900, .5870, .0239],
    [ .6400,  .6700, .7080, .6255, .0230],
    [ .6660,  .6885, .7210, .6510, .0223],
    [ .6900,  .6990, .7290, .6665, .0218],
    [ .7080,  .7020, .7315, .6720, .0216],
    [ .7250,  .7000, .7295, .6695, .0216],
    [ .7440,  .6935, .7225, .6605, .0217],
    [ .7620,  .6840, .7135, .6485, .0222],
    [ .7780,  .6755, .7068, .6350, .0234],
    [ .7910,  .6700, .7040, .6245, .0254],
    [ .8030,  .6670, .7055, .6170, .0286],
    [ .8130,  .6665, .7090, .6138, .0322],
    [ .8230,  .6670, .7130, .6131, .0356],
    [ .8330,  .6680, .7150, .6150, .0375],
    [ .8430,  .6690, .7155, .6200, .0380],
    [ .8530,  .6705, .7148, .6270, .0372],
    [ .8620,  .6720, .7138, .6350, .0360],
    [ .8700,  .6735, .7129, .6429, .0353],
    [ .8760,  .6740, .7121, .6471, .0348],
    [ .8810,  .6740, .7115, .6480, .0345],
    [ .8950,  .6730, .7090, .6480, .0330],
    [ .9100,  .6715, .7053, .6478, .0314],
    [ .9300,  .6695, .7000, .6473, .0288],
    [ .9500,  .6675, .6947, .6468, .0263],
    [ .9700,  .6655, .6895, .6462, .0239],
    [ .9880,  .6635, .6849, .6455, .0217],
    [1.0000,  .6625, .6820, .6452, .0203],
    [1.0090,  .6617, .6797, .6470, .0194],
    [1.0170,  .6609, .6775, .6456, .0186],
    [1.0240,  .6600, .6754, .6446, .0175],
    [1.0300,  .6590, .6735, .6441, .0164],
    [1.0350,  .6580, .6714, .6439, .0149],
    [1.0390,  .6570, .6690, .6440, .0131],
    [1.0420,  .6560, .6669, .6443, .0114],
    [1.0445,  .6550, .6645, .6449, .0094],
    [1.0465,  .6540, .6621, .6458, .0076],
    [1.0480,  .6533, .6598, .6471, .0057],
    [1.0492,  .6529, .6570, .6488, .0038],
    [1.0500,  .6527, .6532, .6522, .0006],
], dtype=np.float64)

PROFILE = PchipInterpolator(BODY[:, 0], BODY[:, 1:], extrapolate=False)


def profile(y):
    y = np.asarray(y, dtype=np.float64)
    return PROFILE(np.clip(y, np.float64(TAIL), np.float64(SNOUT)))


def smoothstep(a, b, x):
    t = np.clip((x-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def gaussian(x):
    return np.exp(-x*x)


def smin(a, b, k):
    if np.isscalar(k) and k <= 0.:
        return np.minimum(a, b)
    k = np.maximum(k, 1e-10)
    h = np.maximum(k-np.abs(a-b), 0.)
    return np.minimum(a, b)-h*h*(.25/k)


def smax(a, b, k):
    return -smin(-a, -b, k)


def oral_line(y):
    y = np.asarray(y, np.float64)
    return profile(np.clip(y, .880, 1.043))[..., 2]


KNEE = (.077, .126, .282)
ANKLE = (.077, -.035, .140)
MTP = (.077, .001, .021)
SHOULDER = (.056, .411, .424)
ELBOW = (.101, .368, .335)
WRIST = (.103, .446, .316)

TOES = [
    [(.068, .005, .0190, .0100),
     (.060, .026, .0140, .0095),
     (.052, .045, .0110, .0084),
     (.045, .065, .0090, .0076),
     (.041, .079, .0080, .0064)],
    [(.077, .007, .0185, .0110),
     (.077, .032, .0125, .0100),
     (.077, .055, .0100, .0092),
     (.077, .076, .0090, .0081),
     (.077, .094, .0075, .0063)],
    [(.086, .004, .0190, .0100),
     (.095, .024, .0140, .0094),
     (.104, .044, .0115, .0084),
     (.111, .064, .0095, .0075),
     (.115, .078, .0080, .0063)],
    # Run the attachment well up inside the metatarsus. The medial ray
    # only becomes externally distinct below the taper of its tendon.
    [(.0760, -.0212, .0880, .0025),
     (.0743, -.0195, .0790, .0034),
     (.0717, -.0175, .0695, .0045),
     (.0686, -.0160, .0610, .0050),
     (.0651, -.0147, .0530, .0049),
     (.0622, -.0130, .0450, .0044),
     (.0605, -.0115, .0380, .0039)],
]

FINGERS = [
    [(.1010, .462, .3140, .0070),
     (.0980, .477, .3190, .0063),
     (.0940, .491, .3220, .0055),
     (.0900, .505, .3200, .0049),
     (.0870, .514, .3140, .0041)],
    [(.1030, .462, .3080, .0074),
     (.1030, .482, .3060, .0066),
     (.1030, .501, .3030, .0058),
     (.1010, .519, .2960, .0050),
     (.0980, .531, .2870, .0043)],
    [(.1050, .459, .3030, .0071),
     (.1068, .473, .2955, .0064),
     (.1090, .484, .2890, .0058),
     (.1110, .494, .2825, .0052),
     (.1120, .504, .2735, .0046),
     (.1100, .511, .2635, .0039)],
]

CLAWS = [
    ((.0425, .0745, .0088), (.039, .083, .0085),
     (.036, .088, .0045), (.034, .092, .0000), .0054),
    ((.077, .0895, .0081), (.077, .100, .0080),
     (.077, .107, .0047), (.077, .112, .0000), .0055),
    ((.1135, .0735, .0088), (.117, .082, .0080),
     (.120, .088, .0042), (.122, .091, .0000), .0053),
    ((.0610, -.0125, .0410), (.0595, -.0100, .0360),
     (.0580, -.0070, .0305), (.0578, -.0055, .0260), .0034),
    ((.0885, .5105, .3160), (.085, .517, .3120),
     (.083, .520, .3050), (.083, .518, .2985), .0039),
    ((.0995, .5270, .2905), (.096, .534, .2840),
     (.094, .537, .2760), (.094, .535, .2695), .0042),
    ((.1105, .5075, .2670), (.108, .513, .2610),
     (.106, .515, .2545), (.106, .513, .2500), .0036),
]


# Shared posterior dentary and cheek envelope.
# y, mandibular floor, anterior width fraction, posterior gum crest.
_JAW_STATIONS = np.array([
    [.8040, .6270, .040, .6450],
    [.8100, .6180, .360, .6540],
    [.8180, .6139, .655, .6605],
    [.8260, .6128, .835, .6630],
    [.8360, .6123, .935, .6620],
    [.8470, .6128, .970, .6590],
    [.8580, .6137, .966, .6560],
    [.8690, .6149, .950, .6536],
    [.8810, .6166, .935, .6528],
    [.9000, .6188, .930, .6528],
    [.9300, .6223, .927, .6521],
    [.9600, .6260, .924, .6513],
    [.9870, .6288, .920, .6504],
    [1.0080, .6301, .917, .6514],
    [1.0230, .6310, .909, .6495],
    [1.0300, .6323, .883, .6490],
    [1.0350, .6341, .838, .6489],
    [1.0385, .6366, .772, .6488],
    [1.0410, .6395, .635, .6489],
    [1.0430, .6427, .395, .6483],
    [1.0440, .6459, .035, .6476],
], dtype=np.float64)

JAW_REAR = float(_JAW_STATIONS[0, 0])
JAW_FRONT = float(_JAW_STATIONS[-1, 0])
_JAW_CURVE = PchipInterpolator(_JAW_STATIONS[:, 0], _JAW_STATIONS[:, 1:])
CHEEK_EXPONENT = 2.42


def jaw_dimensions(y, level=0):
    y = np.asarray(y, float)
    floor, mult, rear_lip = np.moveaxis(
        _JAW_CURVE(np.clip(y, JAW_REAR, JAW_FRONT)), -1, 0)
    ref = oral_line(y)
    extra = {-1: 0., 0: 0., 1: .0004, 2: .00135}[level]
    crest = ref+.00485+extra
    t = smoothstep(.855, .881, y)
    crest = rear_lip*(1.-t)+crest*t
    crest = crest*(1.-smoothstep(1.037, 1.044, y)) + (
        rear_lip+extra*.45)*smoothstep(1.037, 1.044, y)
    width = profile(y)[..., 3]*mult
    return floor, crest, width


def cheek_bulge(y, z):
    return (.00195*gaussian((y-.837)/.0185)
            *gaussian((z-.652)/.0235))


def cheek_cut(y):
    y = np.asarray(y, float)
    return profile(y)[..., 2]-.0085*(1.-smoothstep(.817, .851, y))


def cheek_envelope(y, z, floor):
    """Lateral projection of the common posterior soft-tissue surface."""
    centre, _, _, width = np.moveaxis(profile(y), -1, 0)
    height = np.maximum(centre-floor, .001)
    t = np.clip((centre-z)/height, 0., 1.)
    radial = np.maximum(0., 1.-t**CHEEK_EXPONENT)**(1./CHEEK_EXPONENT)
    return (width+cheek_bulge(y, z))*radial


def _axis(lo, hi, spans, scale):
    out = [float(lo)]
    for end, step in spans:
        end = min(float(end), hi)
        if end <= out[-1]:
            continue
        n = int(math.ceil((end-out[-1])/(step*scale)))
        out.extend(np.linspace(out[-1], end, n+1)[1:].tolist())
    if out[-1] < hi:
        n = int(math.ceil((hi-out[-1])/(spans[-1][1]*scale)))
        out.extend(np.linspace(out[-1], hi, n+1)[1:].tolist())
    return np.asarray(out, np.float32)


def axes(scale=1.0):
    return (
        _axis(0., .151, [
            (.047, .00079), (.130, .00098), (.151, .00135)], scale),
        _axis(-1.359, 1.058, [
            (-.300, .00195), (-.065, .00142), (.136, .00085),
            (.344, .00132), (.555, .00076), (.775, .00116),
            (1.058, .00062)], scale),
        _axis(-.013, .751, [
            (.075, .00073), (.230, .00119), (.345, .00079),
            (.588, .00123), (.751, .00062)], scale),
    )


class Field:
    """Cropped implicit half-model with fair, variable-radius sweeps."""

    def __init__(self, scale=1.0):
        self.x, self.y, self.z = axes(scale)
        self.a = np.full((len(self.x), len(self.y), len(self.z)),
                         .080, np.float32)

    def crop(self, lo, hi):
        sl = []
        for axis, l, h in zip((self.x, self.y, self.z), lo, hi):
            i = max(0, int(np.searchsorted(axis, l))-1)
            j = min(len(axis), int(np.searchsorted(axis, h))+2)
            sl.append(slice(i, j))
        sl = tuple(sl)
        return (sl, self.x[sl[0]][:, None, None],
                self.y[sl[1]][None, :, None],
                self.z[sl[2]][None, None, :])

    def primitive(self, lo, hi, fun, k):
        sl, x, y, z = self.crop(lo, hi)
        old = self.a[sl]
        old[:] = smin(old, fun(x, y, z), k)

    def ellipsoid(self, c, radii, k=.003, tilt=0.):
        cx, cy, cz = c
        rx, ry, rz = radii
        cs, sn = math.cos(tilt), math.sin(tilt)
        ey = math.sqrt((cs*ry)**2+(sn*rz)**2)
        ez = math.sqrt((sn*ry)**2+(cs*rz)**2)
        ext = np.array([rx, ey, ez])*(1.+(k+.003)/min(radii))

        def fun(x, y, z):
            u = cs*(y-cy)+sn*(z-cz)
            v = -sn*(y-cy)+cs*(z-cz)
            q = ((x-cx)/rx)**2+(u/ry)**2+(v/rz)**2
            return (np.sqrt(q)-1.)*min(radii)

        self.primitive(np.array(c)-ext, np.array(c)+ext, fun, k)

    def segment(self, a, b, k=.003, squash=(1., 1., 1.), padding=.005):
        c0 = np.asarray(a[:3], np.float64)
        c1 = np.asarray(b[:3], np.float64)
        r0, r1 = float(a[3]), float(b[3])
        sc = np.asarray(squash, np.float64)
        vec = (c1-c0)/sc
        length = float(np.linalg.norm(vec))
        if length < 1e-9:
            self.ellipsoid(c0, sc*max(r0, r1), k)
            return
        unit = vec/length
        slope = np.clip((r1-r0)/length, -.95, .95)
        tangent = slope/math.sqrt(1.-slope*slope)
        ext = sc*(max(r0, r1)+(k+padding)/min(sc))
        lo = np.minimum(c0, c1)-ext
        hi = np.maximum(c0, c1)+ext

        def fun(x, y, z):
            dx = (x-c0[0])/sc[0]
            dy = (y-c0[1])/sc[1]
            dz = (z-c0[2])/sc[2]
            along = dx*unit[0]+dy*unit[1]+dz*unit[2]
            perp2 = np.maximum(dx*dx+dy*dy+dz*dz-along*along, 0.)
            t = np.clip(along+tangent*np.sqrt(perp2), 0., length)
            return (np.sqrt(perp2+(along-t)**2)
                    -(r0+(r1-r0)*t/length))*min(sc)

        self.primitive(lo, hi, fun, k)

    def sweep(self, points, k=.004, squash=(1., 1., 1.),
              spacing=.006, fair=.0011):
        """Fair one anatomical envelope before its union with neighbours."""
        p = np.asarray(points, float)
        arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p[:, :3], axis=0),
                                                axis=1))]
        if np.any(np.diff(arc) <= 1e-8):
            raise ValueError("Coincident sweep control points")
        n = max(3, int(math.ceil(arc[-1]/spacing))+1)
        t = np.linspace(0., arc[-1], n)
        xyz = CubicSpline(arc, p[:, :3], axis=0, bc_type="natural")(t)
        radius = PchipInterpolator(arc, p[:, 3])(t)
        samples = np.column_stack((xyz, radius))
        sc = np.asarray(squash)
        pad = k+4.*fair+.0035
        lo = (xyz-radius[:, None]*sc).min(axis=0)-pad/min(sc)
        hi = (xyz+radius[:, None]*sc).max(axis=0)+pad/min(sc)
        sl, _, _, _ = self.crop(lo, hi)
        sub = object.__new__(Field)
        sub.x, sub.y, sub.z = (self.x[sl[0]], self.y[sl[1]], self.z[sl[2]])
        sub.a = np.full((len(sub.x), len(sub.y), len(sub.z)),
                        pad, dtype=np.float32)
        for a, b in zip(samples[:-1], samples[1:]):
            sub.segment(a, b, 0., squash, padding=pad)
        if fair > 0:
            sig = tuple(fair/max(float(np.median(np.diff(axis))), 1e-6)
                        for axis in (sub.x, sub.y, sub.z))
            gaussian_filter(sub.a, sigma=sig, output=sub.a,
                            mode="nearest", truncate=3.)
        old = self.a[sl]
        old[:] = smin(old, sub.a, k)

    def axial_sculpt(self):
        for j in range(0, len(self.y), 23):
            js = slice(j, min(j+23, len(self.y)))
            yy = self.y[js]
            c, top, bot, w = profile(yy).T
            ix = min(len(self.x), int(np.searchsorted(self.x, w.max()+.024))+1)
            iz = max(0, int(np.searchsorted(self.z, bot.min()-.022))-1)
            kz = min(len(self.z), int(np.searchsorted(self.z, top.max()+.020))+1)
            x = self.x[:ix, None, None]
            y = yy[None, :, None]
            z = self.z[None, None, iz:kz]
            c, top, bot, w = [
                np.asarray(a, np.float32)[None, :, None]
                for a in (c, top, bot, w)
            ]
            dz = z-c
            skull = smoothstep(.778, .845, y)
            rib = smoothstep(.075, .205, y)*(1.-smoothstep(.345, .443, y))
            tail = 1.-smoothstep(-.30, .020, y)
            neck = smoothstep(.427, .521, y)*(1.-smoothstep(.738, .804, y))

            # The cheek is a continuation of the same rounded section as
            # the lower jaw. Its actual termination is an oblique cut,
            # independently controlled by the ventral stations above.
            cheek = smoothstep(.804, .825, y)*(1.-smoothstep(.860, .882, y))
            hf = bot
            if yy[-1] >= .794 and yy[0] <= .895:
                jf = np.asarray(jaw_dimensions(yy)[0], np.float32)[None, :, None]
                hf = bot+(np.minimum(bot, jf)-bot)*cheek

            h = np.where(dz >= 0., top-c, c-hf)
            q = dz/np.maximum(h, .0003)
            width = w*(1.+.030*rib*gaussian((q+.15)/.55)
                       -.065*tail*np.maximum(-q, 0.)
                       -.035*neck*np.maximum(q, 0.))
            width = np.maximum(width, .00035)

            if yy[-1] > .755:
                temporal = cheek_bulge(y, z)
                # Broad nuchal insertion rather than a vertical helmet rim.
                occiput = (
                    .00085*gaussian((y-.806)/.020)
                    *gaussian((z-.677)/.023))
                fy = (y-.934)/.032
                fz = (z-(.6715-.195*(y-.930)))/.0109
                fossa = .00425*np.exp(-1.06*(fy*fy+fz*fz))
                lacrimal = (
                    .00155*gaussian((y-.904)/.0075)
                    *gaussian((z-.675)/.016))
                jugal = (
                    .00165*gaussian((y-.925)/.035)
                    *gaussian((z-(.6575-.095*(y-.925)))/.0044))
                ey = (y-EYE[1])/.0130
                ez = z-EYE[2]+.0011*ey
                ezn = np.where(ez > 0., ez/.00845, ez/.0107)
                er = np.sqrt(ey*ey+ezn*ezn+.28*np.abs(ey*ezn))
                lid = .00265*gaussian((er-1.03)/.245)
                brow = (
                    .00465*gaussian((y-.875)/.0215)
                    *gaussian((z-(.6990-.075*(y-.875)))/.0056))
                orbital_floor = (
                    .0018*gaussian((y-.878)/.0170)
                    *gaussian((z-.676)/.0047))
                nares = (
                    .0031*gaussian((y-1.0195)/.0061)
                    *gaussian((z-.6674)/.0027))
                width = np.maximum(
                    width+temporal+occiput-fossa+lacrimal+jugal+
                    lid+brow+orbital_floor-nares, .00035)

            n = 2.+.10*rib+.10*tail+.13*neck
            roof = 2.73+.24*gaussian((y-.843)/.055)
            lower = 5.15+(CHEEK_EXPONENT-5.15)*cheek
            # The posterior skull and neck blend into the lower cheek
            # without going through a box-shaped intermediate section.
            rear_lower = smoothstep(.834, .873, y)
            lower = (1.-rear_lower)*CHEEK_EXPONENT+rear_lower*lower
            n = n*(1.-skull)+skull*np.where(dz >= 0., roof, lower)
            # Premaxillary cap transitions to a true rounded section.
            nose_round = smoothstep(1.024, 1.0495, y)
            n = n+(2.04-n)*nose_round
            u = np.abs(x/width)
            v = np.abs(q)
            d = ((np.minimum(u, 40.)**n+np.minimum(v, 40.)**n)**(1./n)-1.)
            d *= np.minimum(width, h)

            back = smoothstep(-.52, -.11, y)*(1.-smoothstep(.416, .52, y))
            ridge = .0018*back*gaussian(x/.010)*smoothstep(.47, .92, q)
            ribs = (.00065*rib*gaussian((q+.03)/.58)
                    *np.cos((y+.024*q)*2.*np.pi/.034)
                    *smoothstep(.45, .90, u))
            side_cord = (.0011*neck*gaussian((q-.18)/.25)
                         *smoothstep(.60, .94, u))
            scap = (.00175*gaussian((y-.365-.075*(.43-z))/.066)
                    *gaussian((z-(.439-.33*(y-.365)))/.012)
                    *smoothstep(.64, .93, u))
            d = d-ridge-ribs-side_cord-scap

            if yy[-1] > .798 and yy[0] < .895:
                cut = np.asarray(cheek_cut(yy), np.float32)[None, :, None]
                rear_gate = smoothstep(.810, .827, y)
                front_gate = 1.-smoothstep(.865, .887, y)
                cut = cut-.016*(1.-rear_gate*front_gate)
                softness = .00045+.0037*rear_gate*front_gate
                d = smax(d, cut-z, softness)

            if yy[-1] > .837:
                gate = (smoothstep(.862, .884, y)
                        *(1.-smoothstep(1.029, 1.041, y)))
                arch = .0056*gate*np.maximum(
                    0., 1.-(x/(.735*w+.00008))**2)
                floor = bot+arch-z
                # Do not carve the posterior cheek twice. The oral vault
                # starts immediately anterior to the sloping commissure.
                oral_gate = np.minimum(y-.866, 1.0475-y)
                d = smax(d, np.minimum(floor, oral_gate), .00038)

            d = np.maximum(d, np.maximum(TAIL-y, y-SNOUT))
            self.a[:ix, js, iz:kz] = d.astype(np.float32)

    def anatomy(self):
        self.axial_sculpt()

        self.ellipsoid((.041, -.029, .459),
                       (.029, .109, .041), .015, .052)
        self.sweep([
            (.021, -.249, .427, .0135),
            (.032, -.168, .423, .0210),
            (.044, -.090, .420, .0290),
            (.052, -.022, .419, .0340)
        ], .012, (.73, 1., .94), .012, .0021)

        # The proximal thigh has a wide anteroposterior fan. Its thickest
        # section is below the acetabulum, not a round ball on the joint.
        # The posterior mass carries well down the femur before tapering
        # sharply into the mechanically much smaller knee.
        self.sweep([
            (.0555, -.0180, .4390, .0465),
            (.0605, -.0020, .4210, .0555),
            (.0645,  .0140, .4040, .0600),
            (.0680,  .0310, .3830, .0610),
            (.0710,  .0500, .3600, .0560),
            (.0735,  .0710, .3390, .0485),
            (.0755,  .0910, .3210, .0390),
            (.0765,  .1100, .3030, .0295),
            (.0770,  .1220, .2870, .0238),
            (.0770,  .1210, .2765, .0225),
            (.0770,  .1090, .2650, .0238),
            (.0767,  .0910, .2510, .0275),
            (.0762,  .0680, .2340, .0290),
            (.0762,  .0430, .2135, .0252),
            (.0766,  .0190, .1920, .0198),
            (.0770, -.0030, .1720, .0153),
            (.0770, -.0230, .1535, .0125),
            (.0770, -.0330, .1420, .0119),
            (.0770, -.0335, .1340, .0117),
            (.0770, -.0300, .1200, .0111),
            (.0770, -.0230, .0960, .0106),
            (.0770, -.0150, .0680, .0109),
            (.0770, -.0070, .0420, .0122),
            (.0770, -.0010, .0250, .0147)
        ], .0155, (.795, 1., 1.), .0044, .00225)

        # Flattened vastus lateralis and the posterior femoral plane.
        self.ellipsoid((.077, .042, .385),
                       (.0295, .076, .0435), .012, -.785)
        self.ellipsoid((.063, .006, .378),
                       (.0300, .071, .0410), .011, -.68)

        self.ellipsoid((.077, .002, .020),
                       (.0180, .0185, .0140), .0040, -.30)
        for i, digit in enumerate(TOES):
            if i < 3:
                self.sweep(digit, .00255, (1., 1., .97), .0030, .00056)
                for p in digit[1:4]:
                    self.ellipsoid(
                        (p[0], p[1], max(.0073, p[2]-.0023)),
                        (p[3]*1.03, p[3]*1.20, p[3]*.88), .0014, -.10)
                p = digit[-1]
                self.ellipsoid((p[0], p[1]-.0018, .00625),
                               (.0066, .0083, .00655), .00125)
            else:
                self.sweep(digit, .0033, (1., .95, 1.), .0023, .00072)

        self.ellipsoid((.0455, .406, .430),
                       (.0235, .055, .039), .014, -.24)
        self.ellipsoid((.040, .435, .445),
                       (.0210, .040, .032), .012, .25)

        self.sweep([
            (.0540, .4140, .4260, .0205),
            (.0680, .4050, .4100, .0200),
            (.0830, .3910, .3850, .0177),
            (.0950, .3760, .3570, .0140),
            (.1000, .3690, .3420, .0123),
            (.1020, .3695, .3355, .0121),
            (.1030, .3770, .3305, .0128),
            (.1040, .3920, .3265, .0133),
            (.1045, .4090, .3225, .0120),
            (.1040, .4290, .3180, .0099),
            (.1030, .4450, .3155, .0088),
            (.1030, .4560, .3120, .0095)
        ], .0085, (.86, 1., 1.), .0033, .00155)

        self.sweep([
            (.1030, .4420, .3160, .0083),
            (.1030, .4540, .3125, .0103),
            (.1030, .4650, .3090, .0118),
            (.1030, .4740, .3055, .0124),
            (.1030, .4800, .3030, .0107)
        ], .0038, (.69, 1., 1.29), .0026, .00087)
        for digit in FINGERS:
            self.sweep(digit, .0031, (1., 1., 1.), .0022, .00048)

        cx, cy, cz = EYE
        sl, x, y, z = self.crop((.017, cy-.023, cz-.021),
                                (.056, cy+.023, cz+.022))
        ey = (y-cy)/.01155
        ez = z-cz+.0010*ey
        ez = np.where(ez > 0., ez/.00685, ez/.00910)
        oval = np.sqrt(ey*ey+ez*ez+.38*np.abs(ey*ez))
        wall = (oval-1.)*.0084
        cavity = smax(wall, .0261-x, .00155)
        self.a[sl] = smax(self.a[sl], -cavity, .00072)

        js = slice(int(np.searchsorted(self.y, -.065)),
                   int(np.searchsorted(self.y, .135)))
        ks = slice(0, int(np.searchsorted(self.z, .014)))
        old = self.a[:, js, ks]
        old[:] = smax(old, -self.z[None, None, ks], .00062)
        return self


def orient_closed(v, f):
    v = np.asarray(v, dtype=np.float64)
    f = np.asarray(f, dtype=np.int32)
    a, b, c = (v[f[:, i]] for i in range(3))
    volume6 = np.einsum("ij,ij->", a, np.cross(b, c))
    if volume6 < 0.:
        f = f[:, [0, 2, 1]]
    return v, f


def mirror_closed(v, f):
    v = np.asarray(v, np.float64).copy()
    f = np.asarray(f, np.int32)
    v[np.abs(v[:, 0]) < 1e-8, 0] = 0.
    ids = np.flatnonzero(v[:, 0] > 0.)
    mp = np.arange(len(v), dtype=np.int32)
    mp[ids] = np.arange(len(v), len(v)+len(ids), dtype=np.int32)
    return orient_closed(np.vstack((v, v[ids]*[-1., 1., 1.])),
                         np.vstack((f, mp[f[:, [0, 2, 1]]])))


def bilateral(v, f):
    v, f = orient_closed(v, f)
    return (v, f), (v*[-1., 1., 1.], f[:, [0, 2, 1]])


def _loft(rings, first, last):
    rings = np.asarray(rings, np.float64)
    nr, n, _ = rings.shape
    v = np.vstack((np.asarray(first)[None, :], rings.reshape(-1, 3),
                   np.asarray(last)[None, :]))
    f = []
    end = len(v)-1
    for j in range(n):
        q = (j+1) % n
        f.append((0, 1+q, 1+j))
        for i in range(nr-1):
            a = 1+i*n+j
            b = 1+i*n+q
            c = b+n
            d = a+n
            if (i+j) & 1:
                f.extend(((a, b, d), (b, c, d)))
            else:
                f.extend(((a, b, c), (a, c, d)))
        f.append((end, 1+(nr-1)*n+j, 1+(nr-1)*n+q))
    return orient_closed(v, np.array(f, np.int32))


def _unit(v):
    v = np.asarray(v, float)
    return v/max(np.linalg.norm(v), 1e-12)


def _accessory_margin(v, f, mirror_self=False):
    """Ease only very sharp accessory ridges while preserving both poles.

    The reducer already guards the body. Parametric closed solids are
    independent of that reducer, so audit their edges here as well.
    """
    v = np.asarray(v, float).copy()
    f = np.asarray(f, np.int32)
    edges = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    faces = np.tile(np.arange(len(f)), 3)
    edges.sort(axis=1)
    keys = edges[:, 0].astype(np.int64)*len(v)+edges[:, 1]
    order = np.argsort(keys)
    if len(order) % 2 or not np.array_equal(
            keys[order[0::2]], keys[order[1::2]]):
        raise RuntimeError("Accessory has a non-closed edge.")
    unique = edges[order[0::2]]
    fa, fb = faces[order[0::2]], faces[order[1::2]]

    def evaluate(p):
        a, b, c = (p[f[:, i]] for i in range(3))
        nn = np.cross(b-a, c-a)
        lengths = np.linalg.norm(nn, axis=1)
        nn /= np.maximum(lengths[:, None], 1e-20)
        dots = np.einsum("ij,ij->i", nn[fa], nn[fb])
        return dots, nn, lengths

    threshold = math.cos(math.radians(144.5))
    dots, normals, areas = evaluate(v)
    if dots.min(initial=1.) >= threshold:
        return v, f

    if mirror_self:
        from scipy.spatial import cKDTree
        reflected = v*[-1., 1., 1.]
        distance, partners = cKDTree(v).query(reflected)
        if distance.max() > 1e-8:
            raise RuntimeError("Unmatched sagittal pair in accessory.")
    else:
        partners = None

    adjacent = [set() for _ in v]
    for i, j in unique:
        adjacent[i].add(j)
        adjacent[j].add(i)

    for _ in range(6):
        bad = np.flatnonzero(dots < threshold)
        if not len(bad):
            break
        old_worst = float(dots.min())
        best_worst = old_worst
        best = None
        candidates = np.unique(unique[bad])
        for i in candidates:
            if i == 0 or i == len(v)-1:
                continue
            neigh = list(adjacent[i])
            if not neigh:
                continue
            direction = v[neigh].mean(axis=0)-v[i]
            for amount in (.055, .11, .20, .32):
                trial = v.copy()
                trial[i] += amount*direction
                if partners is not None:
                    j = int(partners[i])
                    if j == i:
                        trial[i, 0] = 0.
                    else:
                        trial[j] = trial[i]*[-1., 1., 1.]
                td, tn, ta = evaluate(trial)
                if np.min(ta) < 2e-13:
                    continue
                if np.min(np.einsum("ij,ij->i", normals, tn)) < .15:
                    continue
                worst = float(td.min())
                if worst > best_worst+1e-8:
                    best_worst = worst
                    best = trial
        if best is None:
            break
        v = best
        dots, normals, areas = evaluate(v)
    return v, f


def bezier_solid(spec, sides, rings, aspect=1.):
    a, b, c, d = [np.asarray(p, float) for p in spec[:4]]
    r = float(spec[4])
    result = []
    for t in np.linspace(.105, .81 if rings > 1 else .25, rings):
        u = 1.-t
        p = u**3*a+3.*u*u*t*b+3.*u*t*t*c+t**3*d
        axis = _unit(3.*u*u*(b-a)+6.*u*t*(c-b)+3.*t*t*(d-c))
        ex = _unit(np.array([1., 0., 0.])-axis*axis[0])
        ey = _unit(np.cross(axis, ex))
        rr = r*(1.-t)**.72
        angle = np.arange(sides)*(2.*np.pi/sides)
        ring = (p[None, :]+rr*np.cos(angle)[:, None]*ex[None, :]
                +rr*aspect*np.sin(angle)[:, None]*ey[None, :])
        result.append(ring)
    return _loft(result, a, d)


def mandible(level):
    nr = {-1: 119, 0: 31, 1: 20, 2: 12}[level]
    if level == -1:
        params = np.linspace(0., 10., 33)
    elif level == 0:
        params = np.arange(11, dtype=float)
    elif level == 1:
        params = np.array([0., 1.5, 3., 4., 5.4, 7., 8.5, 10.])
    else:
        params = np.array([0., 4., 6., 8., 10.])

    u = np.linspace(0., 1., nr+2)[1:-1]
    # Mild polar clustering preserves the rounded, receding symphysis.
    ys = JAW_REAR+(JAW_FRONT-JAW_REAR)*(
        .40*u+.60*(.5-.5*np.cos(np.pi*u)))
    rings = []
    for y in ys:
        floor, crest, width = jaw_dimensions(y, level)
        floor, crest, width = float(floor), float(crest), float(width)
        ref = float(oral_line(y))
        depth = crest-floor
        tongue = ref-.00205+.00125*gaussian((y-.922)/.052)
        gutter = ref-.0074
        gum = ref-.0032
        posterior = smoothstep(.843, .880, y)
        anterior = 1.-smoothstep(1.025, 1.0425, y)
        open_fraction = posterior*anterior
        inner0 = crest-.095*depth
        inner1 = crest-.135*depth
        inner2 = crest-.180*depth
        inner3 = crest-.095*depth
        tongue0 = inner0+(tongue-inner0)*open_fraction
        tongue1 = inner1+(tongue-.0017-inner1)*open_fraction
        trough = inner2+(gutter-inner2)*open_fraction
        gumz = inner3+(gum-inner3)*open_fraction

        xh = np.array([0., .275, .505, .695, .882,
                       .967, 1., .967, .796, .445, 0.])*width
        zh = np.array([
            tongue0, tongue1, trough, gumz, crest,
            crest-.087*depth, crest-.255*depth,
            floor+.445*depth, floor+.162*depth,
            floor+.033*depth, floor
        ], dtype=float)

        # The outer rear ramus conforms to the actual adductor envelope.
        # Above the intended sloping seam the cheek covers it; below the
        # seam it becomes the exposed continuation of that same surface.
        # The offsets are submillimetric around the transition itself.
        weight = (smoothstep(.808, .834, y)
                  *(1.-smoothstep(.860, .886, y)))
        if weight > 0.:
            cut = float(cheek_cut(y))
            rear = cheek_envelope(y, zh[5:10], floor)
            signed = np.clip((cut+.0036-zh[5:10])*2.9, -.040, .020)
            rear *= 1.+signed
            xh[5:10] += weight*(rear-xh[5:10])
            # The oral crest stays slightly inset under the upper lip.
            xh[4] = min(xh[4], xh[5]*.955)
            xh[3] = min(xh[3], xh[4]*.86)
            xh[2] = min(xh[2], xh[3]*.83)
            xh[1] = min(xh[1], xh[2]*.65)

        # Rounded chin, narrower at the anterior pole in both projections.
        nose = smoothstep(1.024, 1.044, y)
        xh[7] *= 1.-.050*nose
        xh[8] *= 1.-.080*nose
        xh[9] *= 1.-.075*nose

        xh = PchipInterpolator(np.arange(11), xh)(params)
        zh = PchipInterpolator(np.arange(11), zh)(params)
        xh[0] = xh[-1] = 0.
        fullx = np.r_[xh, -xh[-2:0:-1]]
        fullz = np.r_[zh, zh[-2:0:-1]]
        rings.append(np.column_stack((fullx, np.full(len(fullx), y), fullz)))

    v, f = _loft(rings, (0., JAW_REAR, .6380),
                 (0., JAW_FRONT, .6470))
    v[np.abs(v[:, 0]) < 1e-12, 0] = 0.
    if level >= 0:
        v, f = _accessory_margin(v, f, mirror_self=True)
    return v, f


def eyeball(level):
    sides, nr = {-1: (48, 28), 0: (16, 9), 1: (12, 6), 2: (8, 4)}[level]
    axis = _unit([1., .060, .005])
    ex = _unit(np.cross([0., 0., 1.], axis))
    ey = _unit(np.cross(axis, ex))
    centre = np.asarray(EYE, float)
    rings = []
    for t in np.linspace(0., np.pi, nr+2)[1:-1]:
        phi = np.arange(sides)*2.*np.pi/sides
        radial = np.cos(phi)[:, None]*ex+np.sin(phi)[:, None]*ey
        rings.append(centre-EYE_R*math.cos(t)*axis
                     +EYE_R*math.sin(t)*radial)
    return _loft(rings, centre-EYE_R*axis, centre+EYE_R*axis)


def tooth_specs(level):
    counts = {-1: (22, 19), 0: (22, 19), 1: (14, 11), 2: (4, 0)}
    upper, lower = counts[level]
    for is_lower, count in ((False, upper), (True, lower)):
        if not count:
            continue
        first = .888 if is_lower else .878
        last = 1.024 if is_lower else 1.030
        if level == 2:
            first, last = .905, 1.015
        ys = np.linspace(first, last, count)
        for i, y in enumerate(ys):
            ref = float(oral_line(y))
            width = float(profile(y)[3])
            size = .91+.075*math.cos(i*1.86)+.065*gaussian((y-1.014)/.025)
            size *= .89+.11*smoothstep(.876, .904, y)
            size *= 1.-.10*smoothstep(1.010, 1.032, y)
            if is_lower:
                x = width*.640
                root = ref-.0081
                base = ref-.0049
                tip = ref+.0045*size
                rx = .00130*size
                ry = .00295*size
            else:
                x = width*.681
                root = ref+.0050
                base = ref+.00155
                tip = ref-.0074*size
                rx = .00148*size
                ry = .00306*size
            yield is_lower, i, (x, y, root, base, tip, rx, ry)


def blade_tooth(spec, level):
    x, y, root, base, tip, rx, ry = spec
    sides = {-1: 12, 0: 4, 1: 4, 2: 3}[level]
    fractions = {
        -1: [0., .14, .30, .46, .61, .75, .87],
        0: [0., .56],
        1: [0.],
        2: [0.]
    }[level]
    if level == 2:
        ry *= .87
    phi = np.arange(sides)*2.*np.pi/sides
    rings = []
    for t in fractions:
        z = base+(tip-base)*t
        taper = (1.-t)**.76
        hook = .00185*t*t
        rings.append(np.column_stack((
            x-.00020*t+rx*taper*np.cos(phi),
            y-hook+ry*taper*np.sin(phi),
            np.full(sides, z))))
    return _loft(rings, (x, y, root),
                 (x-.00032, y-.00185, tip))


def accessories(level):
    """Yield name, material family, jaw attachment, vertices, triangles."""
    v, f = mandible(level)
    yield "Mandible", "jaw", True, v, f

    v, f = eyeball(level)
    for side, (vv, ff) in zip(("R", "L"), bilateral(v, f)):
        yield "Eye."+side, "eye", False, vv, ff

    sides, nr = {-1: (20, 12), 0: (7, 3), 1: (5, 3), 2: (3, 1)}[level]
    for i, spec in enumerate(CLAWS):
        v, f = bezier_solid(spec, sides, nr, .84)
        if level >= 0:
            v, f = _accessory_margin(v, f)
        if i < 3:
            v[:-1, 2] = np.maximum(v[:-1, 2], .00015)
            v[-1, 2] = 0.
        for side, (vv, ff) in zip(("R", "L"), bilateral(v, f)):
            name = "Pes" if i < 4 else "Manus"
            name += "_Claw_%02d.%s" % (i if i < 4 else i-4, side)
            yield name, "claw", False, vv, ff

    for lower, i, spec in tooth_specs(level):
        v, f = blade_tooth(spec, level)
        if level >= 0:
            v, f = _accessory_margin(v, f)
        for side, (vv, ff) in zip(("R", "L"), bilateral(v, f)):
            name = "Dentary" if lower else "Maxillary"
            name += "_%02d.%s" % (i, side)
            yield name, "tooth", lower, vv, ff


def displacement(p):
    """High-only cellular relief. No displacement reaches the game cages."""
    p = np.asarray(p, np.float64)
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    fine = np.maximum(smoothstep(.765, .855, y),
                      1.-smoothstep(.075, .175, z))
    fine = np.maximum(fine, smoothstep(.425, .490, y)
                      *(1.-smoothstep(.33, .385, z)))
    cell = .0042-.0017*fine
    u = (y+.39*x+.13*z)/cell
    v = (z-.22*y+.64*x)/cell*.91
    u += .16*np.sin(2.1*v)+.09*np.sin(127.*y+49.*z)
    v += .10*np.sin(1.7*u)
    row = np.floor(v+.5)
    u += .5*np.remainder(row, 2.)
    du, dv = u-np.floor(u+.5), v-row
    r = np.sqrt((du/.51)**2+(dv/.54)**2)
    centre = np.exp(-2.*r*r)
    crease = np.exp(-((r-.91)/.145)**2)
    d = (.00016-.000075*fine)*(centre-.40*crease-.17)
    d *= smoothstep(0., .004, z)
    d *= 1.-.85*smoothstep(.838, .88, y)*(1.-smoothstep(.651, .659, z))
    return d


def region_labels(v):
    v = np.asarray(v)
    x, y, z = np.abs(v[:, 0]), v[:, 1], v[:, 2]
    r = np.full(len(v), "trunk", dtype="<U12")
    r[y < -.105] = "tail"
    r[(y > .440) & (z > .385)] = "neck"
    r[y > HEAD_START] = "head"
    r[(z < .365) & (y < .27) & (x > .028)] = "hindlimbs"
    r[(z < .070) & (y < .20)] = "feet"
    r[(x > .067) & (y > .285) & (y < .56) & (z < .426)] = "arms"
    r[(y > .441) & (y < .56) & (z < .349)] = "hands"
    return r


def paint_coordinates(v):
    """Continuous anatomical fields, not prepainted stripe boundaries."""
    v = np.asarray(v, np.float64)
    x, y, z = np.abs(v[:, 0]), v[:, 1], v[:, 2]
    centre, top, bottom, halfwidth = profile(y).T
    vertical = np.where(
        z >= centre, (z-centre)/np.maximum(top-centre, .00045),
        (z-centre)/np.maximum(centre-bottom, .00045))
    vertical = np.clip(vertical, -2., 1.50)
    ratio = x/np.maximum(halfwidth, .00055)
    return {
        "AstraHeight": vertical.astype(np.float32),
        "AstraWidth": np.clip(ratio, 0., 4.).astype(np.float32),
        "AstraLip": (z-oral_line(y)).astype(np.float32),
    }


def _preview_head(x, y, z):
    floor = (.612+.101*np.maximum(y-.838, 0.)
             +.032*(1.-smoothstep(.755, .827, y))
             +.004*smoothstep(1.022, 1.044, y))
    dist = z-floor+.32*x
    pale = 1.-smoothstep(.005, .021, dist)
    variation = .5+.16*np.sin(33.*y+32.*z+14.*x)
    olive = (np.array([.105, .087, .040])+
             variation[:, None]*np.array([.063, .052, .026]))
    return olive+(np.array([.439, .362, .219])-olive)*pale[:, None]


def preview_colors(v, normals=None, family="skin"):
    """Viewport fallback and low-frequency underlying pigmentation."""
    v = np.asarray(v, np.float64)
    x, y, z = np.abs(v[:, 0]), v[:, 1], v[:, 2]
    count = len(v)

    def blend(a, b, t):
        a, b = np.asarray(a, float), np.asarray(b, float)
        return a+(b-a)*np.asarray(t, float)[..., None]

    if family == "tooth":
        return np.tile([.61, .510, .327], (count, 1))
    if family == "claw":
        return blend([.033, .023, .015], [.115, .077, .041],
                     np.clip(.5+.45*np.cos(210.*y+55.*z), 0., 1.))
    if family == "eye":
        r = np.sqrt(((y-EYE[1]-.0004)/.0046)**2+
                    ((z-EYE[2]+.00035)/.00535)**2)
        return blend([.0025, .0015, .0010], [.40, .126, .010],
                     smoothstep(.94, 1.05, r))

    fields = paint_coordinates(v)
    h = fields["AstraHeight"]
    side = fields["AstraWidth"]
    lip = fields["AstraLip"]
    if family == "jaw":
        c = _preview_head(x, y, z)
        inside = ((1.-smoothstep(.62, .75, side))
                  *smoothstep(-.012, -.008, lip)
                  *(1.-smoothstep(1.025, 1.039, y)))
        return blend(c, [.182, .035, .031], inside)

    variation = (.47+.20*np.sin(33.*y+32.*z+14.*x)
                 +.12*np.sin(71.*y-23.*z+41.*x)
                 +.08*np.cos(117.*z+52.*x))
    olive = blend([.103, .084, .038], [.182, .154, .074], variation)
    outer_thigh = (smoothstep(.026, .064, x)
                   *smoothstep(-.112, -.055, y)
                   *(1.-smoothstep(.145, .205, y))
                   *(1.-smoothstep(.381, .444, z))
                   *smoothstep(.245, .292, z))
    outer_arm = (smoothstep(.042, .073, x)*smoothstep(.28, .355, y)
                 *(1.-smoothstep(.396, .443, z))
                 *(1.-smoothstep(.56, .61, y)))
    limb = np.maximum(outer_thigh, outer_arm)
    belly = ((1.-smoothstep(-.68, -.255, h))
             *(1.-smoothstep(.764, .821, y))*(1.-limb))
    c = blend(olive, [.451, .374, .231], belly)

    leg = (1.-smoothstep(.256, .334, z))*(1.-smoothstep(.225, .290, y))
    shin = blend([.039, .027, .014], [.125, .091, .040],
                 smoothstep(.03, .292, z))
    c = blend(c, shin, leg)
    c = blend(c, olive, outer_arm*.95)
    c = blend(c, _preview_head(x, y, z), smoothstep(.751, .804, y))
    return np.clip(c, .001, 1.)

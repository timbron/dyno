"""Stage-one procedural preview materials.

All sharp pigmentation is evaluated at shading points. The cranium and
mandible share the identical rest-space skin function, including the
countershade transition. No texture files or world-locked coordinates.
"""
import math
import bpy

from coelo_shape import EYE, JAW_PIVOT


class Graph:
    def __init__(self, name, fallback, roughness, specular=.26):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.mat.diffuse_color = (*fallback, 1.)
        self.tree = self.mat.node_tree
        self.nodes = self.tree.nodes
        self.links = self.tree.links
        self.nodes.clear()
        self.serial = 0
        self.out = self.node("ShaderNodeOutputMaterial", "Output")
        self.bs = self.node("ShaderNodeBsdfPrincipled", "Surface")
        self.bs.inputs["Roughness"].default_value = roughness
        if "IOR" in self.bs.inputs:
            self.bs.inputs["IOR"].default_value = 1.44
        if "Specular IOR Level" in self.bs.inputs:
            self.bs.inputs["Specular IOR Level"].default_value = specular
        self.links.new(self.bs.outputs["BSDF"], self.out.inputs["Surface"])
        self._coords = None

    def node(self, kind, label=""):
        n = self.nodes.new(kind)
        if label:
            n.label = label
        index = self.serial
        self.serial += 1
        n.location = (-3150+(index % 12)*240, 1250-(index//12)*220)
        return n

    def put(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.links.new(value, socket)
        else:
            socket.default_value = value

    def op(self, name, a, b=None, label=""):
        n = self.node("ShaderNodeMath", label)
        n.operation = name
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        return n.outputs[0]

    def add(self, a, b):
        return self.op('ADD', a, b)

    def sub(self, a, b):
        return self.op('SUBTRACT', a, b)

    def mul(self, a, b):
        return self.op('MULTIPLY', a, b)

    def abs(self, a):
        return self.op('ABSOLUTE', a)

    def maximum(self, a, b):
        return self.op('MAXIMUM', a, b)

    def sin(self, a):
        return self.op('SINE', a)

    def cos(self, a):
        return self.op('COSINE', a)

    def square(self, a):
        return self.mul(a, a)

    def product(self, *values):
        val = values[0]
        for other in values[1:]:
            val = self.mul(val, other)
        return val

    def smooth(self, x, lo, hi, label=""):
        n = self.node("ShaderNodeMapRange", label)
        n.data_type = 'FLOAT'
        n.interpolation_type = 'SMOOTHSTEP'
        n.clamp = True
        self.put(n.inputs["Value"], x)
        n.inputs["From Min"].default_value = lo
        n.inputs["From Max"].default_value = hi
        n.inputs["To Min"].default_value = 0.
        n.inputs["To Max"].default_value = 1.
        return n.outputs["Result"]

    def inv(self, x):
        return self.sub(1., x)

    def mix(self, a, b, t, label=""):
        n = self.node("ShaderNodeMixRGB", label)
        n.blend_type = 'MIX'
        self.put(n.inputs[0], t)
        if isinstance(a, (tuple, list)) and len(a) == 3:
            a = (*a, 1.)
        if isinstance(b, (tuple, list)) and len(b) == 3:
            b = (*b, 1.)
        self.put(n.inputs[1], a)
        self.put(n.inputs[2], b)
        return n.outputs[0]

    def attr(self, name):
        n = self.node("ShaderNodeAttribute", name)
        n.attribute_name = name
        return n.outputs["Fac"]

    def base(self):
        n = self.node("ShaderNodeVertexColor", "Base pigmentation")
        n.layer_name = "AstraPreview"
        return n.outputs["Color"]

    def coords(self):
        if self._coords is None:
            tc = self.node("ShaderNodeTexCoord", "Rest object coordinates")
            xyz = self.node("ShaderNodeSeparateXYZ")
            self.links.new(tc.outputs["Object"], xyz.inputs[0])
            self._coords = tuple(xyz.outputs[i] for i in range(3))
        return self._coords

    def noise(self, x, y, z, scale, detail=1.5, roughness=.55, label=""):
        combine = self.node("ShaderNodeCombineXYZ")
        self.put(combine.inputs["X"], x)
        self.put(combine.inputs["Y"], y)
        self.put(combine.inputs["Z"], z)
        n = self.node("ShaderNodeTexNoise", label)
        n.noise_dimensions = '3D'
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = roughness
        self.links.new(combine.outputs[0], n.inputs["Vector"])
        return n.outputs["Fac"]

    def finish(self, color):
        self.put(self.bs.inputs["Base Color"], color)
        self.bs.location = (180, 100)
        self.out.location = (520, 100)
        return self.mat


def olive_pigment(g, x, y, z):
    """The common olive-brown ground pigment, linear RGB."""
    phase_a = g.add(g.add(g.mul(y, 33.), g.mul(z, 32.)), g.mul(x, 14.))
    phase_b = g.add(g.sub(g.mul(y, 71.), g.mul(z, 23.)), g.mul(x, 41.))
    variation = g.add(.48, g.add(g.mul(g.sin(phase_a), .19),
                                 g.mul(g.sin(phase_b), .115)))
    return g.mix((.103, .084, .038), (.182, .154, .074),
                 variation, "Olive ground pigment")


def head_exterior(g, x, y, z, olive=None):
    """Shared skin function in anatomical REST coordinates.

    Neither normals nor mesh-specific width attributes enter this formula.
    The two articulated volumes therefore sample precisely the same pigment
    at a given closed-pose surface position.
    """
    if olive is None:
        olive = olive_pigment(g, x, y, z)

    slope = g.mul(g.maximum(g.sub(y, .838), 0.), .101)
    nape = g.mul(g.inv(g.smooth(y, .755, .827)), .032)
    chin = g.mul(g.smooth(y, 1.022, 1.044), .004)
    floor = g.add(.612, g.add(slope, g.add(nape, chin)))
    ventral_distance = g.add(g.sub(z, floor), g.mul(x, .32))
    countershade = g.inv(g.smooth(ventral_distance, .005, .021,
                                 "Continuous throat countershade"))

    # Keep the anterior chin pale only on its underside.
    chin_limit = g.inv(g.product(g.smooth(y, 1.031, 1.046),
                                 g.smooth(z, .641, .650)))
    countershade = g.mul(countershade, chin_limit)
    c = g.mix(olive, (.439, .362, .219), countershade,
              "Shared cheek and dentary skin")

    # Restrained stripe through the orbit, gently declining along the rostrum.
    stripe_z = g.sub(.688, g.mul(g.sub(y, .878), .171))
    stripe = g.inv(g.smooth(g.abs(g.sub(z, stripe_z)), .0032, .0106))
    stripe_window = g.product(g.smooth(y, .810, .859),
                              g.inv(g.smooth(y, 1.013, 1.044)),
                              g.smooth(x, .008, .023))
    c = g.mix(c, (.046, .030, .013),
              g.product(stripe, stripe_window, .74), "Orbital stripe")

    highlight_z = g.sub(stripe_z, .0143)
    highlight = g.inv(g.smooth(g.abs(g.sub(z, highlight_z)), .0012, .0056))
    cheek_window = g.product(g.smooth(y, .846, .882),
                             g.inv(g.smooth(y, .967, 1.010)),
                             g.smooth(x, .011, .022))
    c = g.mix(c, (.258, .203, .099),
              g.product(highlight, cheek_window, .42), "Jugal highlight")
    return c


def skin_material():
    g = Graph("Astra | Skin procedural",
              (.142, .115, .052), .61, .24)
    x, y, z = g.coords()
    x = g.abs(x)
    h = g.attr("AstraHeight")
    side = g.attr("AstraWidth")
    lip = g.attr("AstraLip")
    c = g.base()
    olive = olive_pigment(g, x, y, z)

    # Symmetric, low-dimensional boundary variation. The noise affects only
    # the geometry of pigment edges, not the solid dark centers of the bars.
    variation = g.noise(x, y, z, 29., 1.65, .56, "Organic saddle contour")
    irregularity = g.sub(variation, .5)

    period = 1.20/13.
    phase = g.mul(g.add(y, 1.350), 2.*math.pi/period)
    wave = g.mul(g.sin(g.mul(y, 18.3)), .34)
    ripple = g.mul(g.sin(g.add(g.mul(y, 39.), .85)), .17)
    flank_bend = g.mul(g.sin(g.mul(x, 26.)), .61)
    sweep = g.mul(g.sub(1., h),
                  g.add(.43, g.mul(g.sin(g.mul(y, 24.)), .24)))
    phase = g.add(g.add(phase, wave), g.add(ripple, flank_bend))
    phase = g.add(phase, g.add(sweep, g.mul(irregularity, 1.42)))

    edge = g.cos(phase)
    width_bias = g.mul(g.sin(g.add(g.mul(y, 30.), .5)), .13)
    edge = g.add(edge, width_bias)
    edge = g.add(edge, g.mul(irregularity, .26))

    # Broad at the dorsal midline, gently narrowing over the lateral wall.
    # A rounded, tapering termination replaces the old rectangular cutoff.
    descent = g.add(h, g.mul(g.sin(g.add(g.mul(y, 32.), .4)), .10))
    descent = g.add(descent, g.mul(g.sin(g.mul(x, 97.)), .044))
    descent = g.add(descent, g.mul(irregularity, .37))
    taper = g.inv(g.smooth(descent, -.165, .385))
    edge = g.sub(edge, g.mul(g.square(taper), .92))
    edge = g.add(edge, .035)
    transverse = g.smooth(edge, -.160, .161, "Softened irregular saddle edge")
    depth = g.smooth(descent, -.175, .022, "Tapered saddle ends")
    trunk_end = g.inv(g.smooth(y, .425, .472))
    band = g.product(transverse, depth, trunk_end)
    c = g.mix(c, (.0150, .0107, .0057), band, "Deep umber saddles")

    nape_window = g.product(g.smooth(y, .443, .489),
                            g.inv(g.smooth(y, .707, .775)))
    nape = g.product(nape_window, g.smooth(h, .30, .70),
                     g.smooth(g.cos(phase), .12, .47), .62)
    c = g.mix(c, (.039, .027, .012), nape, "Nape bars")

    # The lateral surfaces of the limbs need their own anatomical masks.
    # Their low position must not be interpreted as the underside of the
    # axial ribcage simply because they share a longitudinal station.
    thigh = g.product(
        g.smooth(x, .026, .064),
        g.smooth(y, -.112, -.055),
        g.inv(g.smooth(y, .145, .205)),
        g.inv(g.smooth(z, .381, .444)),
        g.smooth(z, .245, .292))
    arm = g.product(
        g.smooth(x, .042, .073),
        g.smooth(y, .280, .355),
        g.inv(g.smooth(y, .560, .610)),
        g.inv(g.smooth(z, .396, .443)))
    outside_limb = g.maximum(thigh, arm)

    belly = g.product(
        g.inv(g.smooth(h, -.68, -.34)),
        g.inv(g.smooth(y, .764, .821)),
        g.smooth(z, .306, .363),
        g.inv(outside_limb))
    c = g.mix(c, (.443, .373, .226), g.mul(belly, .75), "Cream belly")

    # A continuous olive upper leg with two or three broken, faintly
    # diagonal markings crossing the femoral group.
    thigh_phase = g.mul(g.add(g.sub(y, g.mul(z, .72)), .23), 74.)
    thigh_phase = g.add(thigh_phase, g.mul(irregularity, 1.9))
    thigh_phase = g.add(thigh_phase, g.mul(g.sin(g.mul(x, 45.)), .54))
    faint = g.smooth(g.cos(thigh_phase), .09, .77)
    thigh_olive = g.mix(olive, (.055, .037, .015),
                        g.mul(faint, .355), "Faint femoral bands")
    c = g.mix(c, thigh_olive, thigh, "Outer thigh")
    c = g.mix(c, olive, arm, "Olive forelimb")

    # Distal darkening stays on the lower leg rather than climbing up
    # into the thigh or forming a hard band across the knee.
    leg = g.product(g.inv(g.smooth(z, .229, .323)),
                    g.inv(g.smooth(y, .225, .293)))
    shin_color = g.mix((.035, .022, .011), (.106, .074, .032),
                       g.smooth(z, .035, .275))
    c = g.mix(c, shin_color, leg, "Dark distal legs")

    # Both head and jaw use this exact same coordinate-space formula.
    exterior = head_exterior(g, x, y, z, olive)
    c = g.mix(c, exterior, g.smooth(y, .751, .804),
              "Shared cranial integument")

    ey = g.mul(g.sub(y, EYE[1]), 1./.0125)
    ez = g.mul(g.add(g.sub(z, EYE[2]), g.mul(ey, .001)), 1./.0096)
    orbital = g.add(g.square(ey), g.square(ez))
    surround = g.product(g.inv(g.smooth(orbital, 1.15, 2.05)),
                         g.smooth(side, .51, .79))
    c = g.mix(c, (.031, .018, .0075), g.mul(surround, .87),
              "Lid pigmentation")

    ny = g.mul(g.sub(y, 1.0195), 1./.0058)
    nz = g.mul(g.sub(z, .6674), 1./.00245)
    naris = g.product(g.inv(g.smooth(g.add(g.square(ny), g.square(nz)),
                                      .36, 1.15)),
                      g.smooth(side, .42, .75))
    c = g.mix(c, (.010, .006, .003), naris, "Naris")

    # The palate is medial to the lip and remains recessed under the skull.
    mouth_window = g.product(g.smooth(y, .849, .878),
                             g.inv(g.smooth(y, 1.027, 1.042)))
    inner = g.product(mouth_window,
                      g.inv(g.smooth(side, .625, .755)),
                      g.inv(g.smooth(lip, .0066, .0093)),
                      g.smooth(lip, -.0035, -.0008))
    throat = g.inv(g.smooth(y, .855, .905))
    tissue = g.mix((.129, .022, .017), (.030, .0055, .0045), throat)
    c = g.mix(c, tissue, inner, "Recessed palate")

    rear = g.product(g.smooth(y, .842, .852),
                     g.inv(g.smooth(y, .866, .883)),
                     g.inv(g.smooth(side, .41, .66)),
                     g.inv(g.smooth(lip, -.001, .0015)),
                     g.smooth(lip, -.024, -.015))
    c = g.mix(c, (.032, .006, .004), rear, "Pharyngeal shadow")

    margin = g.product(g.smooth(y, .857, .879),
                       g.inv(g.smooth(y, 1.039, 1.046)),
                       g.smooth(side, .655, .824),
                       g.inv(g.smooth(g.abs(g.sub(lip, .0017)), .0007, .0023)))
    c = g.mix(c, (.022, .013, .006), margin, "Upper lip line")
    return g.finish(c)


def jaw_material():
    # Match roughness, specular and skin shading across the closed seam.
    g = Graph("Astra | Mandible and oral floor",
              (.142, .115, .052), .61, .24)
    local_x, local_y, local_z = g.coords()

    # Undo only the rest-space origin offset. The jaw rotation is already
    # removed by Object coordinates, so the pattern travels with the jaw.
    x = g.abs(g.add(local_x, JAW_PIVOT[0]))
    y = g.add(local_y, JAW_PIVOT[1])
    z = g.add(local_z, JAW_PIVOT[2])
    side = g.attr("AstraWidth")
    lip = g.attr("AstraLip")
    c = head_exterior(g, x, y, z)

    # Interior pigment is bounded in both width and depth. The thinner
    # receding chin has a correspondingly shallower lining window.
    anterior = g.smooth(y, .974, 1.034)
    lining_depth = g.add(lip, g.sub(.0135, g.mul(anterior, .0034)))
    interior = g.product(
        g.smooth(y, .829, .850),
        g.inv(g.smooth(y, 1.025, 1.0395)),
        g.inv(g.smooth(side, .648, .752)),
        g.smooth(lining_depth, 0., .0045))
    tongue_center = g.inv(g.smooth(side, .235, .520))
    tongue = g.mix((.126, .023, .019), (.269, .056, .044),
                   tongue_center, "Tongue")
    throat = g.inv(g.smooth(y, .854, .902))
    tongue = g.mix(tongue, (.028, .0048, .0040), throat, "Dark throat")
    c = g.mix(c, tongue, interior, "Mouth lining only")

    margin = g.product(
        g.smooth(y, .856, .879),
        g.inv(g.smooth(y, 1.037, 1.044)),
        g.smooth(side, .697, .825),
        g.smooth(lip, -.0017, .0010))
    c = g.mix(c, (.030, .017, .0075), margin, "Lower lip line")
    return g.finish(c)


def eye_material():
    g = Graph("Astra | Deep amber iris",
              (.327, .085, .006), .235, .46)
    x, y, z = g.coords()
    u = g.sub(y, EYE[1]+.00055)
    v = g.sub(z, EYE[2]-.00025)
    iris_u = g.mul(u, 1./.0106)
    iris_v = g.mul(v, 1./.0102)
    radius2 = g.add(g.square(iris_u), g.square(iris_v))
    iris = g.mix((.445, .133, .0075), (.207, .044, .0035),
                 g.smooth(radius2, .22, .98), "Amber radial gradient")

    angle = g.op('ARCTAN2', v, u)
    striae = g.add(g.mul(g.sin(g.mul(angle, 38.)), .14),
                   g.mul(g.sin(g.add(g.mul(angle, 61.),
                                     g.mul(radius2, 17.))), .10))
    iris = g.mix(iris, (.57, .195, .013),
                 g.add(.23, striae), "Iris striae")
    limbus = g.smooth(radius2, .83, 1.22)
    c = g.mix(iris, (.045, .013, .003), limbus, "Limbal ring")

    pu = g.mul(u, 1./.00462)
    pv = g.mul(v, 1./.00536)
    pupil2 = g.add(g.square(pu), g.square(pv))
    pupil = g.inv(g.smooth(pupil2, .945, 1.05, "Pupil edge"))
    c = g.mix(c, (.0018, .00105, .00065), pupil, "Dark pupil")
    if "Coat Weight" in g.bs.inputs:
        g.bs.inputs["Coat Weight"].default_value = .24
        g.bs.inputs["Coat Roughness"].default_value = .135
    return g.finish(c)


def make_material(family):
    if family == "skin":
        return skin_material()
    if family == "jaw":
        return jaw_material()
    if family == "eye":
        return eye_material()
    if family == "tooth":
        g = Graph("Astra | Ivory enamel",
                  (.61, .51, .327), .38, .32)
        return g.finish(g.base())
    if family == "claw":
        g = Graph("Astra | Dark horn",
                  (.076, .050, .024), .44, .31)
        return g.finish(g.base())
    raise ValueError("Unknown material family: "+family)

"""Camera, stand-ins and reference water. Only the sun and the visible sky light the set."""

from math import cos, pi, radians, sin

import bpy
import layout as plan
import numpy as np
import scene
from handover import (
    ELEV,
    EXPOSURE,
    EYE,
    FOV,
    LOOK,
    PITCH,
    SKY_POWER,
    SUN,
    SUN_COLOUR,
    SUN_POWER,
)
from kit import srgb
from mathutils import Matrix, Vector
from place import camera

AZ = 0


def direction(az, elev):
    a, h = radians(az), radians(elev)
    return Vector((sin(a) * cos(h), cos(a) * cos(h), sin(h)))


def lighting(s):
    light = scene.LIGHT["gold"]
    sun = direction(SUN, ELEV)
    bpy.ops.object.light_add(type="SUN")
    lamp = bpy.context.object
    lamp.rotation_euler = sun.to_track_quat("Z", "Y").to_euler()
    lamp.data.energy = SUN_POWER
    lamp.data.color = SUN_COLOUR
    lamp.data.angle = radians(0.48)
    w = s.world = scene.sky(light)
    n, l = w.node_tree.nodes, w.node_tree.links
    bg = n["Background"]
    ramp = next(node for node in n if node.type == "VALTORGB")
    ramp.color_ramp.elements[1].position = 0.192
    tex = next(node for node in n if node.type == "TEX_COORD")
    # A small disc and its aureole on the same cloud gradient at every bounce.
    dot = n.new("ShaderNodeVectorMath")
    dot.operation = "DISTANCE"
    dot.inputs[1].default_value = sun
    l.new(tex.outputs["Generated"], dot.inputs[0])
    col = bg.inputs[0].links[0].from_socket
    for radius, strength in ((0.45, 0.39), (0.21, 1.02), (0.081, 3.27), (0.007, 20)):
        fall = n.new("ShaderNodeMapRange")
        fall.interpolation_type = "SMOOTHERSTEP"
        fall.inputs[1].default_value = radius
        fall.inputs[2].default_value = 0 if radius > 0.01 else 0.006
        l.new(dot.outputs["Value"], fall.inputs[0])
        add = n.new("ShaderNodeMixRGB")
        add.blend_type = "ADD"
        add.inputs[2].default_value = (strength, 0.49 * strength, 0.063 * strength, 1)
        l.new(fall.outputs[0], add.inputs[0])
        l.new(col, add.inputs[1])
        col = add.outputs[0]
    l.new(col, bg.inputs[0])
    bg.inputs[1].default_value = SKY_POWER
    l.new(bg.outputs[0], next(node for node in n if node.type == "OUTPUT_WORLD").inputs[0])


def creek():
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 25, plan.WATER - 1.6), scale=(110, 130, 1.6))
    o = bpy.context.object
    o.name = "cycles_creek"
    if bpy.data.objects.get("canoe_long"):
        import boats

        boats.bail(o)
    mat = scene.flat("creek", (0.62, 0.477, 0.248), 0.068)
    o.data.materials.append(mat)
    n, l = mat.node_tree.nodes, mat.node_tree.links
    shader = n["Principled BSDF"]
    shader.inputs["IOR"].default_value = 1.333
    shader.inputs["Specular IOR Level"].default_value = 0.51
    shader.inputs["Transmission Weight"].default_value = 0.871
    absorb = n.new("ShaderNodeVolumeAbsorption")
    absorb.inputs[0].default_value = (0.56, 0.447, 0.152, 1)
    absorb.inputs[1].default_value = 11
    l.new(absorb.outputs[0], n["Material Output"].inputs["Volume"])
    p = n.new("ShaderNodeNewGeometry").outputs["Position"]
    # Two rings die away within a handspan of the pile.
    distance = n.new("ShaderNodeVectorMath")
    distance.operation = "DISTANCE"
    distance.inputs[1].default_value = (*plan.SECOND, plan.WATER)
    l.new(p, distance.inputs[0])

    def math_node(op, source, const):
        m = n.new("ShaderNodeMath")
        m.operation = op
        l.new(source, m.inputs[0])
        m.inputs[1].default_value = const
        return m.outputs[0]

    radius = distance.outputs["Value"]
    decay = math_node("EXPONENT", math_node("MULTIPLY", radius, -13), 0)
    rings = math_node("SINE", math_node("MULTIPLY", radius, 304), 0)
    ripple = n.new("ShaderNodeMath")
    ripple.operation = "MULTIPLY"
    l.new(rings, ripple.inputs[0])
    l.new(decay, ripple.inputs[1])
    normal = n.new("ShaderNodeBump")
    l.new(ripple.outputs[0], normal.inputs["Height"])
    normal.inputs["Distance"].default_value = 0.0049
    l.new(normal.outputs[0], shader.inputs["Normal"])
    # Short wind waves on the exposed side of the second berth. The steep
    # faces catch the low sun even when looking down towards the shoal.
    crosswind = n.new("ShaderNodeVectorMath")
    crosswind.operation = "MULTIPLY"
    crosswind.inputs[1].default_value = (3.1, 15.7, 1)
    l.new(p, crosswind.inputs[0])
    fetch = n.new("ShaderNodeVectorMath")
    fetch.operation = "DISTANCE"
    fetch.inputs[1].default_value = (0.25, 26.71, plan.WATER)
    l.new(p, fetch.inputs[0])
    envelope = n.new("ShaderNodeMapRange")
    envelope.interpolation_type = "SMOOTHERSTEP"
    envelope.inputs[1].default_value = 0.7
    envelope.inputs[2].default_value = 2.56
    envelope.inputs[3].default_value = 1
    envelope.inputs[4].default_value = 0
    l.new(fetch.outputs["Value"], envelope.inputs[0])
    crest = n.new("ShaderNodeMath")
    crest.operation = "MULTIPLY"
    wave = n.new("ShaderNodeTexNoise")
    wave.inputs["Scale"].default_value = 1
    wave.inputs["Detail"].default_value = 1.2
    l.new(crosswind.outputs[0], wave.inputs["Vector"])
    l.new(math_node("SUBTRACT", wave.outputs[0], 0.5), crest.inputs[0])
    l.new(envelope.outputs[0], crest.inputs[1])
    chop = n.new("ShaderNodeBump")
    chop.inputs["Distance"].default_value = 0.023
    l.new(crest.outputs[0], chop.inputs["Height"])
    l.new(normal.outputs[0], chop.inputs["Normal"])
    l.new(chop.outputs[0], shader.inputs["Normal"])
    for scale, distance in [((1.6, 3.4, 1), 0.037), ((21, 46, 1), 0.0016)]:
        stretch = n.new("ShaderNodeVectorMath")
        stretch.operation = "MULTIPLY"
        stretch.inputs[1].default_value = scale
        l.new(p, stretch.inputs[0])
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 1
        noise.inputs["Detail"].default_value = 2
        l.new(stretch.outputs[0], noise.inputs[0])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = distance
        l.new(noise.outputs[0], bump.inputs["Height"])
        if shader.inputs["Normal"].links:
            l.new(shader.inputs["Normal"].links[0].from_socket, bump.inputs["Normal"])
        l.new(bump.outputs[0], shader.inputs["Normal"])


def seated_dad(path):
    # All scene roots must travel together. The cloth, paddle, knife and
    # shavings live outside the skeleton in the separate character export.
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path.resolve()))
    bpy.context.view_layer.update()
    transform = bpy.data.objects["dad_carve"].matrix_world.copy()
    for obj in set(bpy.data.objects) - before:
        if obj.parent is None:
            obj.matrix_world = transform @ obj.matrix_world


def walking_boy(path):
    """Pose the optional figure after place export, facing along the path."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path.resolve()))
    objects = set(bpy.data.objects) - before
    (rig,) = (o for o in objects if o.type == "ARMATURE")
    motion = rig.animation_data
    walk = motion.nla_tracks["Walk"].strips[0].action
    motion.action = walk
    motion.action_slot = walk.slots[0]
    # The left ankle passes the planted right ankle at 72% of the stride.
    start, end = walk.frame_range
    step = start + (end - start) * 0.72
    bpy.context.scene.frame_set(int(step), subframe=step % 1)
    foot = rig.matrix_world @ rig.pose.bones["foot_r"].head
    # The clip travels along -Y. Remove that translation before turning
    # the child away from the lens. Set the sole on the trodden path.
    body = next(obj for obj in objects if obj.name.partition(".")[0] == "Body")
    posed = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    sole = min((posed.matrix_world @ v.co).z for v in posed.data.vertices)
    x, y = plan.BOY
    z = float(plan.ground(x, y)) - sole
    place = Matrix.Translation((x, y + foot.y, z)) @ Matrix.Rotation(pi, 4, "Z")
    rig.matrix_world = place @ rig.matrix_world


def figures(dad=None, walking=None):
    mat = scene.flat("grey figures", (0.118, 0.118, 0.118), 0.65)

    def oval(a, b, r, w=None):
        axis = Vector(b) - Vector(a)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, location=(Vector(a) + Vector(b)) / 2)
        o = bpy.context.object
        o.scale = (r, w or r, axis.length / 2)
        o.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
        o.data.materials.append(mat)
        o.data.polygons.foreach_set("use_smooth", np.ones(len(o.data.polygons), bool))

    # The paddle spans the seated proxy's hands.
    from place.geometry import Batch

    oar = Batch()
    p = np.array([-2.39, 4.99, 0.41])
    u = np.array([1.17, 0.35, 0.34])
    oar.tube([p, p + u * 0.78, p + u], [0.019, 0.022, 0.018], 0.21, 10)
    t = np.linspace(0.73, 1.12, 19)
    v = np.array([-0.26, 0, 0.96])
    w = 0.121 * np.sin(np.linspace(0, np.pi, 19)) ** 0.66
    oar.grid([p + u * s + np.outer([-r, 0, r], v) for s, r in zip(t, w)], 0.21)
    if dad:
        seated_dad(dad)
    else:
        oar.make("cycles_paddle", mat)
    if walking:
        walking_boy(walking)
    for boy, (x, y) in enumerate([plan.DAD, plan.BOY]):
        if (dad and not boy) or (walking and boy):
            continue
        z = float(plan.ground(x, y))

        def at(u, v, h, x=x, y=y, z=z):
            return Vector((x, y, z)) + direction(AZ + 90, 0) * u + direction(AZ, 0) * v + Vector((0, 0, h))

        hip = 0.58 if boy else 0.45
        shoulder = hip + (0.37 if boy else 0.51)
        f = 1 if boy else -1
        width = 0.14 if boy else 0.21
        oval(at(0, 0, hip - 0.1), at(0, 0.08 * f, shoulder + 0.066), width, 0.76 * width)
        oval(at(0, 0.10 * f, shoulder - 0.02), at(0, 0.13 * f, shoulder + 0.16), 0.066)
        oval(at(0, 0.12 * f, shoulder + 0.09), at(0, 0.15 * f, 1.25 if boy else 1.27), 0.092 if boy else 0.111)
        for side in [-1, 1]:
            u = width * 0.52 * side
            knee = at(u * 1.18, side * 0.11 if boy else -0.37, 0.29 if boy else 0.44)
            foot = at(u * 1.4, side * 0.13 if boy else -0.47, 0.019)
            oval(at(u, 0, hip + 0.055), knee, 0.068 if boy else 0.099)
            oval(knee + Vector((0, 0, 0.027)), foot, 0.05 if boy else 0.066)
            oval(foot, foot + direction(AZ, 0) * 0.16 * f, 0.04)
            elbow = at(side * width * 1.27, -side * 0.067 if boy else -0.2, shoulder - 0.22)
            oval(at(side * width, 0.03 * f, shoulder + 0.008), elbow, 0.044 if boy else 0.071)
            oval(
                elbow + Vector((0, 0, 0.025)),
                at(side * width * 1.32 if boy else u, -side * 0.15 if boy else -0.435, hip - 0.1 if boy else 0.645),
                0.038 if boy else 0.058,
            )


def setup(gpu):
    s = camera.settings(gpu, EXPOSURE, LOOK)
    air = scene.haze_group("AFBED0", 2810)
    nodes = air.nodes
    # In-scatter tends to the colour of the low sun only along its bearing.
    emission = next(n for n in nodes if n.type == "EMISSION")
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = -direction(SUN, ELEV)
    air.links.new(nodes.new("ShaderNodeNewGeometry").outputs["Incoming"], dot.inputs[0])
    cone = nodes.new("ShaderNodeMapRange")
    cone.inputs[1].default_value = 0.947
    cone.inputs[2].default_value = 1
    air.links.new(dot.outputs["Value"], cone.inputs[0])
    from place import materials

    air.links.new(materials.mix(air, (*srgb("B6C3D6"), 1), (*srgb("FFDFAD"), 1), cone.outputs[0]), emission.inputs[0])
    mix = next(n for n in nodes if n.type == "MIX_SHADER")
    # Leave half the original extinction through the first sixty metres.
    view = next(n for n in nodes if n.type == "CAMERA")
    km = nodes.new("ShaderNodeMapRange")
    km.inputs[1].default_value = 60
    km.inputs[2].default_value = 125
    km.inputs[3].default_value = 0.5
    km.inputs[4].default_value = 1.0
    air.links.new(view.outputs["View Distance"], km.inputs[0])
    density = nodes.new("ShaderNodeMath")
    density.operation = "MULTIPLY"
    air.links.new(km.outputs[0], density.inputs[1])
    air.links.new(mix.inputs[0].links[0].from_socket, density.inputs[0])
    factor = nodes.new("ShaderNodeMath")
    factor.operation = "MULTIPLY"
    air.links.new(density.outputs[0], factor.inputs[0])
    path = nodes.new("ShaderNodeLightPath")
    view = nodes.new("ShaderNodeMath")
    view.operation = "MAXIMUM"
    air.links.new(path.outputs["Is Camera Ray"], view.inputs[0])
    air.links.new(path.outputs["Is Glossy Ray"], view.inputs[1])
    air.links.new(view.outputs[0], factor.inputs[1])
    air.links.new(factor.outputs[0], mix.inputs[0])
    for m in bpy.data.materials:
        if m.users and m.use_nodes:
            scene.through_haze(m, air)
    lighting(s)
    creek()
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    return s


def honest_wide(s, path, width, samples):
    """Match the wide camera, bypassing only the indirect diffuse colour lift."""
    tree = bpy.data.materials["laterite and mud"].node_tree
    factor = tree.nodes["Clay bounce"].inputs[0]
    (link,) = factor.links
    source = link.from_socket
    original = factor.default_value
    tree.links.remove(link)
    try:
        factor.default_value = 0
        shoot(s, path, width, samples)
    finally:
        factor.default_value = original
        tree.links.new(source, factor)


def shoot(s, path, width, samples, eye=EYE, look=None, fov=FOV):
    camera.shoot(
        s, path, width, samples, eye, direction(AZ, -PITCH) if look is None else Vector(look) - Vector(eye), fov
    )

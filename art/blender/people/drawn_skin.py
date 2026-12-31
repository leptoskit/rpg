"""Paint a head with its own drawing, seen through the cameras it was fitted to.

`skin_from_target` matches features with a face detector, and takes only what
differs from the skin around it. Here the head already lies on lines traced
from the drawing, so each point of the skin looks up the pixel it is drawn at.
A brow, a fold or a curl at the hairline then lands where it was drawn, even
where the mesh has no such form.

The light is taken out first. A plain head is rendered in the drawing's light,
`head_light.drawn`, and the drawing is divided by it. What shines is the colour
of the light and not of skin, which is how the two are told apart.
"""

import bpy
import numpy as np
from sculpt import smooth

LUMA = np.array([0.2126, 0.7152, 0.0722])
VIEWS = ("front", "side")
# The plain head is this grey, so that light between its folds is like skin's.
GREY = 0.18


def linear(path):
    """A picture file as linear light, top row first."""
    image = bpy.data.images.load(str(path), check_existing=False)
    w, h = image.size
    data = np.empty((h, w, 4), np.float32)
    image.pixels.foreach_get(data.ravel())
    stored = image.is_float
    bpy.data.images.remove(image)
    data = data[::-1].astype(float)
    if not stored:
        c = data[:, :, :3]
        data[:, :, :3] = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return data


def lit(o, eye, R, cameras, profile, folder):
    """Render the head as plain grey in the drawing's light and cameras."""
    import face
    import head_light
    import model
    from mathutils import Matrix

    scene = bpy.data.scenes.new("Plain head")
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 3
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_mode = "RGBA"
    world = bpy.data.worlds.new("Drawn")
    world.use_nodes = True
    # Blender's own way round for a panorama, in its own axes.
    w, h = 256, 128
    turn = (0.5 - (np.arange(w) + 0.5) / w)[None] * 2 * np.pi
    rise = ((np.arange(h) + 0.5) / h - 0.5)[:, None] * np.pi
    x, y = np.cos(rise) * np.cos(turn), np.cos(rise) * np.sin(turn)
    z = np.sin(rise) * np.ones_like(turn)
    light = head_light.drawn(np.stack((x, z, -y), axis=-1))
    sky = bpy.data.images.new("Drawn light", w, h, float_buffer=True, is_data=True)
    pixels = np.dstack((light, np.ones((h, w)))).astype("f")
    sky.pixels.foreach_set(pixels.ravel())
    node = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
    node.image = sky
    background = world.node_tree.nodes["Background"]
    world.node_tree.links.new(node.outputs[0], background.inputs[0])
    scene.world = world
    plain = bpy.data.materials.new("Plain")
    plain.use_nodes = True
    tree = plain.node_tree
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (GREY, GREY, GREY, 1)
    tree.links.new(diffuse.outputs[0], tree.nodes["Material Output"].inputs[0])
    head = bpy.data.objects.new("Plain head", o.data.copy())
    head.data.materials.clear()
    head.data.materials.append(plain)
    smoother = head.modifiers.new("Surface", "SUBSURF")
    smoother.render_levels = 1
    scene.collection.objects.link(head)
    lens = bpy.data.cameras.new("Drawn")
    camera = bpy.data.objects.new("Drawn", lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    lens.sensor_fit = "HORIZONTAL"
    out = {}
    for view in VIEWS:
        c = cameras[list(profile.VIEWS).index(view)]
        x, y, w, h = profile.VIEWS[view]
        axes = model.swap(face.rotation(*c[:3]) @ R.T).T
        camera.rotation_euler = Matrix(axes).to_euler()
        camera.location = eye + axes[:, 2] * face.DISTANCE / 1000
        lens.lens = face.DISTANCE * 36 * c[3] / w
        lens.shift_x = (x + w / 2 - c[4]) / w
        lens.shift_y = (c[5] - y - h / 2) / w
        scene.render.resolution_x, scene.render.resolution_y = w, h
        scene.render.filepath = str(folder / f"cycles_plain_{view}.exr")
        bpy.ops.render.render(write_still=True, scene=scene.name)
        out[view] = linear(scene.render.filepath)
    bpy.data.objects.remove(head, do_unlink=True)
    bpy.data.scenes.remove(scene)
    return out


def fill(colour, keep, reach):
    """Cover what is not kept with the colours round it."""
    from skin_from_target import blur

    out, known = colour * keep[:, :, None], keep.copy()
    for r in reach:
        near = blur(known, r)
        spread = blur(out, r) / np.maximum(near, 1e-4)[:, :, None]
        take = (1 - known) * smooth(0.02, 0.10, near)
        out = out + spread * take[:, :, None]
        known = known + take
    return out + colour.mean((0, 1)) * (1 - known)[:, :, None]


def polygon(points, w, h):
    """The pixels inside a closed line."""
    x, y = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
    inside = np.zeros((h, w), bool)
    for (ax, ay), (bx, by) in zip(points, np.roll(points, -1, axis=0)):
        cross = (ay > y) != (by > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            inside ^= cross & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return inside


def unlight(ref, plain, across, hair, skin, blue_share=0.115):
    """The colour of the surface, from the drawing and the plain head.

    `across` is where the skin is plain enough to measure the light on. `hair`
    is where hair lies over it, which keeps every strand. `skin` is the colour
    the skin has on average. `blue_share` is how much blue the surface has for
    its red before anything shines on it, and may differ over the picture.
    """
    from skin_from_target import blur

    light = plain[:, :, :3] / GREY / np.pi
    cover = smooth(0.6, 1.0, plain[:, :, 3])
    # A pixel of skin is its own colour plus some of the light, reflected as
    # it came. Skin is always this much redder than it is blue.
    red, blue = ref[:, :, 0], ref[:, :, 2]
    white = np.array([1.0, 0.92, 0.86])
    shine = np.clip((blue - blue_share * red) / (white[2] - blue_share), 0, None)
    matt = ref - 0.92 * (1 - hair)[:, :, None] * shine[:, :, None] * white
    matt = np.maximum(matt, 0.25 * ref)
    # The plain head has darker corners than the drawing, under the nose and
    # beside it. Divided by those, what little shine is left there goes grey.
    light = blur(light, 1)
    bright = cover * across * (1 - hair)
    usual = (light @ LUMA * bright).sum() / bright.sum()
    colour = matt / np.maximum(light, 0.45 * usual)
    # The drawing's skin is brushed in short curls. Smooth those out and leave
    # the folds, which are darker and longer.
    near = blur(colour, 1)
    change = abs((colour - near) @ LUMA) / np.maximum(near @ LUMA, 1e-3)
    grain = 0.6 * smooth(0.16, 0.04, change) * (1 - hair)
    colour += grain[:, :, None] * (near - colour)
    # What is still much paler than the skin round it is a glint.
    local = blur(colour * (1 - hair)[:, :, None], 5) @ LUMA
    local /= np.maximum(blur(1 - hair, 5), 0.05)
    glint = np.maximum(colour @ LUMA / np.maximum(local, 1e-4) / 1.18, 1)
    colour /= (glint ** (1 - hair))[:, :, None]
    # The light was matched by eye. Take out most of what is left of it.
    bare = cover * across * (1 - hair)
    mean = (colour * bare[:, :, None]).sum((0, 1)) / bare.sum()
    broad = blur(colour * bare[:, :, None], 26)
    broad /= np.maximum(blur(bare, 26), 0.02)[:, :, None]
    drift = np.clip(mean @ LUMA / np.maximum(broad @ LUMA, 1e-4), 0.5, 2.0)
    even = drift ** (0.45 * smooth(0.05, 0.4, blur(bare, 26)))

    # Bring her skin to its own colour in a way that leaves grey hair grey:
    # paler or stronger colour, then lighter or darker, and nothing else.
    def blue(share):
        tone = share * mean + (1 - share) * (mean @ LUMA)
        return tone[2] / tone[0]

    low, high = 0.3, 1.5
    for _ in range(30):
        middle = 0.5 * (low + high)
        low, high = (
            (middle, high) if blue(middle) > skin[2] / skin[0] else (low, middle)
        )
    print("Drawn colour", np.round(mean, 3), "kept", round(low, 2), flush=True)
    colour = low * colour + (1 - low) * (colour @ LUMA)[:, :, None]
    return colour * even[:, :, None] * (skin @ LUMA) / (mean @ LUMA)


def paint(o, L, R, cameras, profile, config, H, folder):
    """Bind the drawing to the head as one picture and one attribute per view.

    Returns (attribute name, image) pairs. The first two parts of an attribute
    are where to look and the third is how much of it to use.
    """
    import bases
    import face
    import soft
    from mathutils.bvhtree import BVHTree

    eye = L[36:48].mean(0)
    folder.mkdir(parents=True, exist_ok=True)
    target = linear(folder.parents[1] / "targets" / profile.TURNAROUND)[:, :, :3]
    plain = lit(o, eye, R, cameras, profile, folder)
    me = o.data
    p = np.array([v.co for v in me.vertices])
    n = np.array([v.normal for v in me.vertices])
    tree = BVHTree.FromPolygons(p.tolist(), [f.vertices[:] for f in me.polygons])

    def mm(points):
        return ((points - eye)[:, [0, 2, 1]] * [1, 1, -1]) @ R * 1000

    traced = soft.lines(config, bases.topology(), mm(H), face.L)
    out, left = [], np.ones(len(p))
    for view in VIEWS:
        i = list(profile.VIEWS).index(view)
        x, y, w, h = profile.VIEWS[view]
        camera = cameras[i]
        # Her right side is out of sight in the profile, and mirrors her left.
        flip = np.where((view == "side") & (p[:, 0] < eye[0]), -1, 1)[:, None]
        side = np.concatenate((flip, np.ones((len(p), 2))), axis=1)
        q, m = (p - eye) * side + eye, n * side
        at = face.project(mm(q), camera)
        # What is left between the head and the lines it was fitted to.
        pairs = [
            (a[keep], (to - a)[keep])
            for _, k, a, to, keep in soft.measure(mm(H), traced, cameras, face)
            if k == i
        ]
        if pairs:
            here, shift = (np.vstack(part) for part in zip(*pairs))
            for part in np.array_split(np.arange(len(at)), 32):
                gap = ((at[part][:, None] - here) ** 2).sum(2)
                weight = np.exp(-gap / 9.0**2)
                at[part] += weight @ shift / (weight.sum(1, keepdims=True) + 0.4)
        # How squarely each point faces this camera, if nothing hides it.
        axes = face.rotation(*camera[:3])
        lens = eye + (R @ (axes[2] * face.DISTANCE))[[0, 2, 1]] * [1, -1, 1] / 1000
        look = lens - q
        look /= np.linalg.norm(look, axis=1)[:, None]
        square = (look * m).sum(1)
        near = (square > 0.05) & (abs(p[:, 0]) < 0.12) & (p[:, 2] > L[8, 2] - 0.08)
        for k in np.flatnonzero(near):
            if tree.ray_cast(q[k] + look[k] * 0.0004, look[k], 1.4)[0] is not None:
                square[k] = 0
        use = np.where(near, square, 0)
        use = smooth(*((0.34, 0.68) if view == "front" else (0.10, 0.40)), use)
        weight = left * use * profile.drawn_where(q, L, me)
        left = left - weight
        picture = profile.drawn_picture(
            view, target[y : y + h, x : x + w], plain[view], camera, (x, y), config
        )
        image = bpy.data.images.new(
            f"drawn_{view}", w, h, alpha=False, float_buffer=True, is_data=True
        )
        rgba = np.dstack((picture, np.ones((h, w))))[::-1]
        image.pixels.foreach_set(rgba.astype("f").ravel())
        uv = (at - [x, y]) / [w, h]
        look_up = np.column_stack((uv[:, 0], 1 - uv[:, 1], weight))
        name = f"drawn_{view}"
        me.attributes.new(name, "FLOAT_VECTOR", "POINT").data.foreach_set(
            "vector", look_up.astype("f").ravel()
        )
        print("Drawn", view, int((weight > 0.1).sum()), "points", flush=True)
        out.append((name, image))
    return out


def apply(g, pictures, colour):
    """Lay the drawing over a colour, in a material being built with `materials.N`."""
    total = None
    for name, image in pictures:
        at = g.at(name, 1)
        weight = g.n("SeparateXYZ", 2, Vector=at)
        texture = g.n("TexImage", 0, {"image": image, "extension": "EXTEND"}, Vector=at)
        share = g.n("VectorMath", 0, {"operation": "SCALE"}, _0=texture, Scale=weight)
        total = (
            (share, weight)
            if total is None
            else (
                g.n("VectorMath", 0, {"operation": "ADD"}, _0=total[0], _1=share),
                g.add(total[1], weight),
            )
        )
    painted, weight = total
    rest = g.n(
        "VectorMath",
        0,
        {"operation": "SCALE"},
        _0=colour,
        Scale=g.ma("SUBTRACT", 1.0, weight),
    )
    return g.n("VectorMath", 0, {"operation": "ADD"}, _0=painted, _1=rest), weight

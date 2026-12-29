"""Refine the registered portrait without refitting the neck and skeleton."""

import numpy as np
from sculpt import smooth

# The front drawing puts 121.6 px between pupils, the first fit 114.6 px.
# At 301 px wide the lens projects 1.89 px/mm before the final head scale.
OUTWARD = 0.00186


def sockets(points, eye):
    """Translate each aperture intact. Ease the shift across the nose and temples."""
    x, y, z = ((points - eye) * 1000).T
    u = abs(x)
    orbit = smooth(1, 13, u) * smooth(62, 48, u)
    orbit *= smooth(34, 13, y) * smooth(-26, -9, z) * smooth(48, 30, z)
    points[:, 0] += OUTWARD * np.sign(x) * orbit
    # The brow tails follow the arch of the rim. Keep the first hairs over
    # the tear duct and the apex above the outer third of the iris.
    arch = np.exp(-(((u - 39) / 13) ** 2))
    points[:, 2] += 0.0021 * arch * orbit * smooth(9, 20, z)
    # The upper fold sits just above the visible strip of the lid. Roll
    # the skin above it forward to break up the broad orbital shadow.
    across = u - 30.5
    fold = z - (9.65 - 0.018 * across**2)
    margin = np.exp(-((across / 15.0) ** 4)) * orbit
    upper = 1.18 * np.exp(-((fold / 1.15) ** 2))
    upper -= 1.24 * np.exp(-(((fold - 2.05) / 2.0) ** 2))
    lower = z + 10.1 - 0.012 * across**2
    bag = 0.55 * np.exp(-((lower / 1.18) ** 2))
    bag -= 0.75 * np.exp(-(((lower - 2.45) / 1.9) ** 2))
    points[:, 1] += margin * (upper + 0.45 * bag) / 1000


def cheek_and_mouth(points, eye):
    """Carry the soft nose fold past the smile and round the lower lip into the chin."""
    x, y, z = ((points - eye) * 1000).T
    u, down = abs(x), -z
    front = smooth(25, 5, y) * smooth(57, 47, u)

    def spot(across, high, width, height):
        return np.exp(-(((u - across) / width) ** 2) - ((down - high) / height) ** 2)

    # Keep the outside of each wing in place. Narrow just the aperture.
    nostril = spot(16, 34, 7, 4.3) * smooth(-33, -19, y)
    corner = spot(25, 60, 9, 10)
    points[:, 0] -= np.sign(x) * front * (1.6 * nostril + 1.8 * corner) / 1000
    # A malar crest over a gentle hollow, short of the silhouette.
    depth = 3.0 * spot(40, 23, 13, 10) - 1.45 * spot(42, 43, 10, 10)
    # Fill the old groove where it met the mouth. Its replacement follows
    # the outside of the cheek pad and disappears just below the corner.
    groove = 23 + 12.8 * smooth(31, 55, down)
    band = smooth(32, 42, down) * smooth(71, 56, down)
    depth += 1.45 * spot(27, 51, 6, 12) + 1.25 * corner
    depth += band * (
        1.2 * spot(groove + 6, 49, 7, 20) - 1.24 * spot(groove, 49, 4.1, 23)
    )
    depth += 0.91 * spot(31.5, 57, 5, 8)
    # Both lip loops still meet at the seam. Recess the upper roll, then
    # fill the step under the lower one, which was casting a second lip.
    centre = smooth(23, 9, u) * smooth(-11, -21, y)
    depth -= centre * 1.16 * spot(5, 52.5, 19, 5.8)
    depth += centre * (2.7 * spot(6, 78, 19, 7.4) - 0.53 * spot(8, 68, 16, 3.8))
    points[:, 1] -= front * depth / 1000


def expression_planes(points, eye):
    """Soft cheek pad, nasolabial fold and compressed skin under the lids."""
    x, y, z = ((points - eye) * 1000).T
    u = abs(x)
    down = -z
    front = smooth(31, 10, y) * smooth(59, 48, u)
    # The bulge above the smile meets a shallow crease beside each wing.
    line = 21.6 + 12.9 * smooth(30, 53, down) + 0.8 * smooth(52, 65, down)
    pad = 1.88 * np.exp(-(((u - 36) / 13.4) ** 2) - ((down - 32) / 13) ** 2)
    pad += 1.32 * np.exp(-(((u - line - 5.4) / 7.8) ** 2) - ((down - 47) / 14) ** 2)
    pad -= (
        1.17
        * np.exp(-(((u - line) / 2.55) ** 2))
        * smooth(30, 40, down)
        * smooth(69, 57, down)
    )
    pad *= smooth(13, 22, u)
    across = u - 32
    field = np.exp(-((across / 15.5) ** 4))
    # The visible upper lid is a shallow roll under the arch of its fold.
    arc = z - 8.6 + 0.015 * across**2
    lid = 0.90 * np.exp(-(((arc + 2.0) / 2.25) ** 2)) - 0.65 * np.exp(
        -((arc / 1.22) ** 2)
    )
    lid *= smooth(3, 6, z)
    lower = down - 10.4 + 0.014 * across**2
    ridge = 0.49 * np.exp(-(((lower + 2.0) / 2.8) ** 2)) - 0.54 * np.exp(
        -((lower / 1.46) ** 2)
    )
    ridge += 0.43 * np.exp(-(((lower - 2.7) / 2.5) ** 2))
    points[:, 1] -= front * (pad + field * (lid + ridge * smooth(16, 29, u))) / 1000


def fit(head, H, L, groom=None):
    """Move the skin, fibre roots and optical surfaces in the same frame."""
    eye = L[36:48].mean(0)
    sockets(H[:11248], eye)
    sockets(L, eye)
    cheek_and_mouth(H[:11248], eye)
    cheek_and_mouth(L, eye)
    expression_planes(H[:11248], eye)
    for start, sign in ((21451, 1), (23021, -1)):
        H[start : start + 770, 0] += sign * OUTWARD

    def positions(data, prop):
        points = np.empty((len(data), 3), dtype="f")
        data.foreach_get(prop, points.ravel())
        return points

    points = positions(head.data.vertices, "co")
    sockets(points, eye)
    cheek_and_mouth(points, eye)
    expression_planes(points, eye)
    head.data.vertices.foreach_set("co", points.ravel())
    head.data.update()
    if groom is not None:
        mesh = groom.data
        # Translate each lash as a unit. Deforming its tip separately
        # can twist a narrow ribbon inside out at the edge of the lid.
        data = mesh.attributes["HairRoot"].data
        roots = positions(data, "vector")
        fitted = roots.copy()
        sockets(fitted, eye)
        expression_planes(fitted, eye)
        hair = positions(mesh.vertices, "co")
        hair += fitted - roots
        mesh.vertices.foreach_set("co", hair.ravel())
        data.foreach_set("vector", fitted.ravel())
        mesh.update()
        mesh.normals_split_custom_set_from_vertices(
            [d.vector[:] for d in mesh.attributes["FibreNormal"].data]
        )

"""Distance along the saw chain and radius from its guide, in metres.

The head still has one rigid joint. A second UV set moves only the cutters.
This is the same closed path as the preview in body.gdshader.
"""
import numpy as np

LENGTH = .571
RADIUS = .070
BEND = np.pi * RADIUS
LAP = 2 * (LENGTH + BEND)
FORWARD = np.array([0., -.877, .481])
FORWARD /= np.linalg.norm(FORWARD)
SIDE = np.cross(FORWARD, [1., 0., 0.])


def rail(distance, radius):
    """Centre of the cutter and the two directions of its frame."""
    s = np.mod(distance, LAP)
    if s < LENGTH:
        x, y, angle = s, radius, 0.
    elif s < LENGTH + BEND:
        angle = (s - LENGTH) / RADIUS
        x, y = LENGTH + radius * np.sin(angle), radius * np.cos(angle)
    elif s < 2 * LENGTH + BEND:
        x, y, angle = 2 * LENGTH + BEND - s, -radius, np.pi
    else:
        angle = np.pi + (s - 2 * LENGTH - BEND) / RADIUS
        x, y = radius * np.sin(angle), radius * np.cos(angle)
    tangent = np.cos(angle) * FORWARD - np.sin(angle) * SIDE
    normal = np.cos(angle) * SIDE + np.sin(angle) * FORWARD
    return FORWARD * x + SIDE * y, tangent, normal


def project(p):
    x, y = p @ FORWARD, p @ SIDE
    a = min(LENGTH, max(0., x))
    offset = x - a
    if offset > 0:
        s = LENGTH + RADIUS * np.arctan2(offset, y)
    elif offset < 0:
        s = LAP + RADIUS * np.arctan2(offset, y)
    else:
        s = x if y >= 0. else 2 * LENGTH + BEND - x
    return s, np.hypot(y, offset)


def coordinates(st, levels):
    from ..bake import part_of
    which = st.order.index('steel_cutter')
    for level in levels:
        mesh = level.data
        parts = part_of(mesh)
        marked = np.flatnonzero(parts == which)
        if not len(marked):
            continue
        coords = np.zeros((len(mesh.loops), 2), np.float32)
        for f in marked:
            for i in mesh.polygons[int(f)].loop_indices:
                p = np.array(mesh.vertices[mesh.loops[i].vertex_index].co) - st.guide
                s, r = project(p)
                # Positive first component marks the cutter. glTF inverts V.
                coords[i] = (1. + s, 1. - r)
        tex = mesh.uv_layers.new(name='cutters', do_init=False)
        tex.data.foreach_set('uv', coords.ravel())
        mesh.uv_layers.active_index = 0
        mesh.uv_layers[0].active_render = True


def preview(mesh):
    """Advance the cutters in a Blender render exactly as in the crowd shader.

    The raw glTF stores distance and radius in the second UV layer. Blender
    reverses V when reading it back. The two actors of a reel share one mesh.
    """
    marked = {}
    coords = mesh.uv_layers[1].data
    for i, loop in enumerate(mesh.loops):
        u, v = coords[i].uv
        if u < .5:
            continue
        s, r = u - 1., 1. - v
        assert 0. < r < .15 and -.001 < s < LAP + .001
        origin = np.array(mesh.vertices[loop.vertex_index].co) - rail(s, r)[0]
        marked[loop.vertex_index] = s, r, origin
    # A thin band on each side of the guide. Catch an axis change on import.
    assert marked and np.max(np.ptp([row[2][1:] for row in marked.values()], axis=0)) < .001

    def turn(seconds):
        advance = LAP * ((seconds * 1.25) % 1.)
        for index, (s, r, origin) in marked.items():
            mesh.vertices[index].co = origin + rail(s + advance, r)[0]
        mesh.update()

    return turn

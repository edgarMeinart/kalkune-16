"""Jaw hinges on two of the local opponents, without an extra joint.

The first UV channel remains the common atlas. Offset from the hinge in
the sagittal plane goes into the second. The authored bite and both ends
of its blend supply the clock in game. The neck still carries the impact.
"""
import numpy as np


def coordinates(st, levels):
    from ..bake import part_of
    for level in levels:
        mesh = level.data
        coords = np.zeros((len(mesh.loops), 2), np.float32)
        for f, part in enumerate(part_of(mesh)):
            name = st.order[part]
            if not name.endswith('_jaw'):
                continue
            for i in mesh.polygons[f].loop_indices:
                p = np.array(mesh.vertices[mesh.loops[i].vertex_index].co)
                _, y, z = p - st.hinge
                # Saliva stretches between the upper tooth and lower jaw.
                # Hold the high end still. glTF inverts the V coordinate.
                w = np.clip((.017 - z) / .025, 0., 1.) if name == 'mucus_jaw' else 1.
                coords[i] = (1. + z * w, 1. + y * w)
        if not coords[:, 0].any():
            continue
        uv = mesh.uv_layers.new(name='hinge', do_init=False)
        uv.data.foreach_set('uv', coords.ravel())
        mesh.uv_layers.active_index = 0
        mesh.uv_layers[0].active_render = True


def angle(seconds, frog):
    """Time is relative to contact, identical to jaw_at in body.gdshader."""
    def ramp(a, b):
        u = min(1., max(0., (seconds - a) / (b - a)))
        return u * u * (3. - 2. * u)

    return (.218 if frog else .273) * (ramp(-.409, -.127) - 1.63 * ramp(-.105, 0.) +
                                      .86 * ramp(.062, .223) - .23 * ramp(.223, .473))


def preview(mesh, frog):
    """Rotate a linked pair of mesh instances on the Blender review stage."""
    coords = mesh.uv_layers[1].data
    marked = {}
    for i, loop in enumerate(mesh.loops):
        u, v = coords[i].uv
        if u < .5:
            continue
        yz = np.array([v - 1., u - 1.])
        assert np.linalg.norm(yz) < .35
        marked[loop.vertex_index] = np.array(mesh.vertices[loop.vertex_index].co)[1:] - yz, yz
    assert marked

    def turn(seconds):
        a = angle(seconds, frog)
        c, s = np.cos(a), np.sin(a)
        rot = np.array([[c, -s], [s, c]])
        for i, (origin, yz) in marked.items():
            mesh.vertices[i].co[1:] = origin + rot @ yz
        mesh.update()

    return turn

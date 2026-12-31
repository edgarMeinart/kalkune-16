"""Small pieces of the silhouette, joined by finish and skinned before the common bake.

All lengths are in metres in the rest pose. The wearer faces -Y, Z is up.
An articulated appendage can have a different blend of joints at each rib.
"""
import numpy as np

from ..quat import unit

X, Y, Z = np.eye(3)


class Details:
    def __init__(self, st):
        self.st = st
        self.s = st.S / 1.77
        self.parts = {}
        self.rng = np.random.default_rng(st.look['seed'])

    def mesh(self, name, verts, faces, bone):
        verts = np.array(verts, float)
        v, f, groups = self.parts.setdefault(name, ([], [], []))
        start = len(v)
        v.extend(verts)
        f.extend(tuple(start + j for j in face) for face in faces)
        if isinstance(bone, (str, dict)):
            groups.extend([bone] * len(verts))
        else:
            assert len(verts) == len(bone)
            groups.extend(bone)

    def finish(self):
        for name, (v, f, groups) in self.parts.items():
            w = np.zeros((len(v), len(self.st.bones)))
            for row, blend in enumerate(groups):
                if isinstance(blend, str):
                    blend = {blend: 1.}
                for bone, amount in blend.items():
                    w[row, self.st.bones.index(bone)] = amount
            assert np.allclose(w.sum(axis=1), 1)
            self.st.add(name, 'detail', v, f, w)
            self.st.files[name] = (None, None)

    def loft(self, name, sections, bone, cap=True):
        """Ordered cross-sections, including the first and last. No duplicate rim vertices."""
        rings = np.array(sections)
        n, sides, _ = rings.shape
        faces = []
        for i in range(n - 1):
            for j in range(sides):
                a, b = sides * i + j, sides * i + (j + 1) % sides
                faces.append((a, b, b + sides, a + sides))
        if cap:
            faces.extend((tuple(reversed(range(sides))), tuple(range((n - 1) * sides, n * sides))))
        if isinstance(bone, list):
            assert len(bone) == n
            bone = [group for group in bone for _ in range(sides)]
        self.mesh(name, rings.reshape(-1, 3), faces, bone)

    def rod(self, name, path, radii, bone, sides=7, flat=1., grooves=0.):
        """Tapered horn, vine or rib with a frame transported round the bends."""
        path = np.array(path)
        tangent = unit(np.gradient(path, axis=0))
        u = unit(np.cross(tangent[0], X if abs(tangent[0, 0]) < .79 else Z))
        angle = np.arange(sides) * (2 * np.pi / sides)
        rings = []
        for i, (p, t, r) in enumerate(zip(path, tangent, np.broadcast_to(radii, len(path)))):
            u = unit(u - t * (u @ t))
            v = np.cross(t, u)
            ring = np.outer(np.cos(angle), u) + np.outer(np.sin(angle), v * flat)
            rings.append(p + ring * r * (1 + grooves * np.cos(3 * angle + i * .38))[:, None])
        self.loft(name, rings, bone)

    def pod(self, name, centre, radii, bone, segments=11, rings=6, tilt=0.):
        """Small ovoids. Tilt is about the length of the head, in radians."""
        t = np.linspace(-np.pi * .481, np.pi * .481, rings)
        angle = 2 * np.pi * np.arange(segments) / segments
        p = np.stack((np.outer(np.cos(t), np.cos(angle)), np.outer(np.cos(t), np.sin(angle)),
                      np.outer(np.sin(t), np.ones(segments))), 2) * radii
        if tilt:
            x, z = p[:, :, 0].copy(), p[:, :, 2].copy()
            p[:, :, 0] = x * np.cos(tilt) + z * np.sin(tilt)
            p[:, :, 2] = z * np.cos(tilt) - x * np.sin(tilt)
        self.loft(name, centre + p, bone)

    def plate(self, name, centre, half, bone, bevel=.22, rake=0.):
        """A chamfer on both faces keeps the edge bright under the torch."""
        a = 1 - bevel
        outline = np.array([(-1, -a), (-a, -1), (a, -1), (1, -a),
                            (1, a), (a, 1), (-a, 1), (-1, a)])
        rings = []
        for x, scale in ((-1, .9), (-.8, 1), (.8, 1), (1, .9)):
            p = np.c_[np.full(8, x), outline * scale] * half
            p[:, 2] -= p[:, 1] * rake
            rings.append(centre + p)
        self.loft(name, rings, bone)

    def web(self, name, paths, bones):
        """A thin skin following the joint weights of the supporting rays."""
        count = len(paths[0])
        faces = []
        for i in range(len(paths) - 1):
            for j in range(count - 1):
                a = count * i + j
                faces.append((a, a + 1, a + 1 + count, a + count))
        self.mesh(name, np.concatenate(paths), faces, bones)


def shrink_head(st, size, inset=0.):
    """Leave a collar of skin for the neck cut. All face parts move together."""
    root = st.H['head']
    for name in st.co:
        if not st.show[name]:
            continue
        p = st.co[name]
        amount = np.clip(st.weight(name, 'head'), 0, 1)
        p[:] += (amount * (size - 1))[:, None] * (p - root) - (amount * inset)[:, None] * Z
        st.push(name)

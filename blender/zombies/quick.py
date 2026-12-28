"""Pictures of clips without Blender: a small rasteriser in numpy for the middle level of a look, from any side.
A row is one clip at some frames."""
import numpy as np
from PIL import Image, ImageDraw


class Camera:
    def __init__(self, eye, aim, lens=1.9, size=(230, 270)):
        self.eye, (self.w, self.h), self.lens = np.array(eye, float), size, lens
        f = np.array(aim, float) - self.eye
        f /= np.linalg.norm(f)
        r = np.cross(f, (0, 0, 1))
        r /= np.linalg.norm(r)
        self.m = np.stack([r, np.cross(r, f), f])

    def see(self, p):
        q = (p - self.eye) @ self.m.T
        k = self.lens * self.h / 2 / np.maximum(q[..., 2], .05)
        return np.stack([self.w / 2 + q[..., 0] * k, self.h / 2 - q[..., 1] * k, q[..., 2]], -1)


SUN = np.array([.45, -.55, .75]) / np.linalg.norm([.45, -.55, .75])


def draw(cam, things):
    """`things` = [(points, faces, colour, 1 = solid)]. A thing that is not solid (the leaf) is a grid of its pixels."""
    depth = np.full((cam.h, cam.w), np.inf)
    out = np.empty((cam.h, cam.w, 3))
    out[:] = np.linspace(.86, .70, cam.h)[:, None, None]
    for P, F, col, solid in things:
        S = cam.see(P)
        N = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        view = np.where(((P[F[:, 0]] - cam.eye) * N).sum(1) > 0, -1, 1)[:, None]
        light = .38 + .62 * np.clip((N * view) @ SUN, 0, 1) + .12 * np.clip((N * view)[:, 2], 0, 1)
        A = S[F]
        lo, hi = np.floor(A[..., :2].min(1)).astype(int), np.ceil(A[..., :2].max(1)).astype(int) + 1
        for t in np.nonzero((A[..., 2].min(1) > .1) & (hi[:, 0] > 0) & (hi[:, 1] > 0) & (lo[:, 0] < cam.w) & (lo[:, 1] < cam.h))[0]:
            x0, y0, x1, y1 = max(lo[t, 0], 0), max(lo[t, 1], 0), min(hi[t, 0], cam.w), min(hi[t, 1], cam.h)
            if x1 <= x0 or y1 <= y0:
                continue
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = A[t]
            d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
            if abs(d) < 1e-9:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
            u = ((X - ax) * (cy - ay) - (cx - ax) * (Y - ay)) / d
            v = ((bx - ax) * (Y - ay) - (X - ax) * (by - ay)) / d
            z = az + u * (bz - az) + v * (cz - az)
            on = (u >= 0) & (v >= 0) & (u + v <= 1) & (z < depth[y0:y1, x0:x1])
            if not solid:
                on &= (np.floor(X) + np.floor(Y)) % 3 == 0
            else:
                depth[y0:y1, x0:x1][on] = z[on]
            out[y0:y1, x0:x1][on] = np.array(col) * light[t]
    return (np.clip(out, 0, 1) ** (1 / 1.6) * 255).astype(np.uint8)


def box(lo, hi):
    P = np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
    F = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    return P, F


def sheet(rows, path, labels):
    """`rows` = [[picture, ...]]"""
    img = Image.fromarray(np.concatenate([np.concatenate(r, 1) for r in rows], 0))
    d = ImageDraw.Draw(img)
    y = 0
    for r, l in zip(rows, labels):
        d.text((4, y + 3), l, fill=(160, 20, 20))
        y += r[0].shape[0]
    img.save(path)

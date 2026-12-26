"""Quaternions (w, x, y, z) in numpy, any leading shape."""
import numpy as np


def mul(a, b):
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    aw, ax, ay, az = np.moveaxis(a, -1, 0)
    bw, bx, by, bz = np.moveaxis(b, -1, 0)
    return np.stack([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw], -1)


def conj(q):
    return np.asarray(q, float) * (1, -1, -1, -1)


def rot(q, v):
    q, v = np.asarray(q, float), np.asarray(v, float)
    u, w = q[..., 1:], q[..., :1]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def axis(ax, deg):
    """The turn of `deg` degrees (a number or an array) about `ax`."""
    h = np.radians(np.asarray(deg, float)) / 2
    ax = unit(ax)
    return np.concatenate([np.cos(h)[..., None], np.sin(h)[..., None] * ax], -1)


def between(a, b):
    """The shortest turn from the direction a to the direction b."""
    a, b = np.broadcast_arrays(unit(a), unit(b))
    w = 1 + (a * b).sum(-1, keepdims=True)
    q = np.concatenate([w, np.cross(a, b)], -1)
    flip = w[..., 0] < 1e-6
    if flip.any():
        q[flip] = (0, 1, 0, 0)
    return unit(q)


def from_mat(m):
    """Rotation matrices (..., 3, 3), the columns are the axes."""
    m = np.asarray(m, float)
    t = np.stack([1 + m[..., 0, 0] + m[..., 1, 1] + m[..., 2, 2], 1 + m[..., 0, 0] - m[..., 1, 1] - m[..., 2, 2],
                  1 - m[..., 0, 0] + m[..., 1, 1] - m[..., 2, 2], 1 - m[..., 0, 0] - m[..., 1, 1] + m[..., 2, 2]], -1)
    a, b, c = m[..., 2, 1] - m[..., 1, 2], m[..., 0, 2] - m[..., 2, 0], m[..., 1, 0] - m[..., 0, 1]
    d, e, f = m[..., 0, 1] + m[..., 1, 0], m[..., 0, 2] + m[..., 2, 0], m[..., 1, 2] + m[..., 2, 1]
    q = np.stack([np.stack([t[..., 0], a, b, c], -1), np.stack([a, t[..., 1], d, e], -1),
                  np.stack([b, d, t[..., 2], f], -1), np.stack([c, e, f, t[..., 3]], -1)], -2)
    best = t.argmax(-1)
    return unit(np.take_along_axis(q, best[..., None, None].repeat(4, -1), -2)[..., 0, :])


def frame(a, b):
    """The rotation whose x axis is a and whose y axis is b, made square to a."""
    a = unit(a)
    b = unit(b - a * (a * b).sum(-1, keepdims=True))
    return from_mat(np.stack([a, b, np.cross(a, b)], -1))


def slerp(a, b, k):
    """From a to b, k = 0 .. 1 (a number or an array of the leading shape)."""
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    k = np.asarray(k, float)[..., None] if np.ndim(k) else k
    d = (a * b).sum(-1, keepdims=True)
    b = np.where(d < 0, -b, b)
    d = np.clip(np.abs(d), 0, 1)
    th = np.arccos(d)
    s = np.sin(th)
    near = s < 1e-5
    s = np.where(near, 1, s)
    return unit(np.where(near, a * (1 - k) + b * k, a * np.sin((1 - k) * th) / s + b * np.sin(k * th) / s))


def steady(q):
    """Signs so that neighbours on the axis 0 lie on the same half of the sphere."""
    q = np.array(q, float)
    d = (q[1:] * q[:-1]).sum(-1)
    s = np.concatenate([np.ones((1,) + d.shape[1:]), np.cumprod(np.where(d < 0, -1.0, 1.0), 0)])
    return q * s[..., None]

"""Noise at points in space (n, 3), in numpy. All fields repeat for the same seed."""
import numpy as np


def _hash(i, j, k, seed):
    h = (i.astype(np.uint32) * np.uint32(374761393) + j.astype(np.uint32) * np.uint32(668265263)
         + k.astype(np.uint32) * np.uint32(2147483647) + np.uint32(seed * 1274126177 & 0xffffffff))
    h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
    h ^= h >> np.uint32(16)
    return h


def value(p, freq=1.0, seed=0):
    """Smooth noise -1 .. 1."""
    x = np.asarray(p, np.float32) * np.asarray(freq, np.float32) + np.float32(seed * 17.13 % 97)
    i = np.floor(x).astype(np.int32)
    f = x - i
    f = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros(len(x), np.float32)
    for a in (0, 1):
        wa = f[:, 0] if a else 1 - f[:, 0]
        for b in (0, 1):
            wb = wa * (f[:, 1] if b else 1 - f[:, 1])
            for c in (0, 1):
                h = _hash(i[:, 0] + a, i[:, 1] + b, i[:, 2] + c, seed)
                out += wb * (f[:, 2] if c else 1 - f[:, 2]) * (h.astype(np.float32) / np.float32(2 ** 31) - 1)
    return out


def fbm(p, freq=1.0, seed=0, octaves=4, gain=0.5):
    """Sum of octaves, about -1 .. 1."""
    out, amp, total = 0.0, 1.0, 0.0
    f = np.asarray(freq, np.float32)
    for o in range(octaves):
        out = out + amp * value(p, f * 2.03 ** o, seed + 31 * o)
        total += amp
        amp *= gain
    return out / total * 1.6


def ridge(p, freq=1.0, seed=0, octaves=2):
    """Thin branching lines: 1 on the line, falls to 0."""
    out = 0.0
    for o in range(octaves):
        n = value(p, np.asarray(freq, np.float32) * 1.9 ** o, seed + 7 * o)
        out = np.maximum(out, (1 - np.minimum(np.abs(n) * 5, 1)) * 0.75 ** o)
    return out


def cells(p, freq=1.0, seed=0):
    """(distance to the nearest point, distance to the second one, random number of the cell) of a point set, 1 / freq apart."""
    x = np.asarray(p, np.float32) * np.asarray(freq, np.float32) + np.float32(seed * 11.7 % 89)
    i = np.floor(x).astype(np.int32)
    f = x - i
    d1, d2, r1 = np.full(len(x), 9.0, np.float32), np.full(len(x), 9.0, np.float32), np.zeros(len(x), np.float32)
    top = np.float32(1 / 2 ** 32)
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            for c in (-1, 0, 1):
                h = _hash(i[:, 0] + a, i[:, 1] + b, i[:, 2] + c, seed)
                q = [a + h.astype(np.float32) * top, b + (h * np.uint32(48271)).astype(np.float32) * top,
                     c + (h * np.uint32(69621)).astype(np.float32) * top]
                d = np.sqrt((q[0] - f[:, 0]) ** 2 + (q[1] - f[:, 1]) ** 2 + (q[2] - f[:, 2]) ** 2)
                near = d < d1
                d2 = np.where(near, d1, np.minimum(d2, d))
                r1 = np.where(near, h.astype(np.float32) * top, r1)
                d1 = np.where(near, d, d1)
    return d1, d2, r1


def step(a, b, x):
    """Smooth step of x from a (0) to b (1)."""
    d = np.asarray(b - a, np.float32)
    t = np.clip((np.asarray(x, np.float32) - a) / np.where(np.abs(d) < 1e-9, 1e-9, d), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, k):
    """From a to b; a and b may be colours (3) or rows of colours (n, 3) with one k for each row."""
    k = np.asarray(k)
    if k.ndim == 1 and len(k) != 3 and any(np.ndim(x) and np.shape(x)[-1] == 3 for x in (a, b)):
        k = k[:, None]
    return a * (1 - k) + b * k

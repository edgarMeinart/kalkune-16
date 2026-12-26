#!/usr/bin/env python3
"""Draws the atlas of the pits that a blast leaves in a wall or a slab that stands (web/src/pits.js).

usage: uv run --with numpy --with pillow tools/make_pits.py      (writes web/public/fx/pits.webp and pits_n.webp)

2 x 2 tiles of 512 px: concrete and plaster, brick; wood, sheet metal. Each tile has a height field: the colour, the
transparency and the normals (OpenGL, +y up) come from it. No photo: only noise with a fixed seed.
"""
from pathlib import Path

import numpy as np
from PIL import Image

N = 512
OUT = Path(__file__).resolve().parent.parent / 'web/public/fx'
rng = np.random.default_rng(16)
y, x = np.mgrid[0:N, 0:N] / (N / 2) - 1 + 1 / N
y = -y                                                                       # up
R, PHI = np.hypot(x, y), np.arctan2(y, x)


def noise(cells, octaves=4):
    """Smooth noise 0..1 with `cells` cells across the tile."""
    out, amp, total = np.zeros((N, N)), 1.0, 0.0
    for o in range(octaves):
        n = cells * 2 ** o + 1
        g = rng.random((n, n)).astype(np.float32)
        out += amp * np.asarray(Image.fromarray(g).resize((N, N), Image.BICUBIC))
        total += amp
        amp *= 0.55
    return out / total


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ring(n, amount):
    """A ragged radius: 1 + noise round the circle."""
    k = rng.random(n)
    f = (PHI / (2 * np.pi) % 1) * n
    i = f.astype(int) % n
    t = f - np.floor(f)
    t = t * t * (3 - 2 * t)
    return 1 + amount * ((k[i] * (1 - t) + k[(i + 1) % n] * t) - 0.5)


def cracks(n, width, reach):
    """Radial cracks: 0..1."""
    out = np.zeros((N, N))
    for _ in range(n):
        a, bend, end = rng.uniform(-np.pi, np.pi), rng.uniform(-0.15, 0.15), rng.uniform(0.6, 1) * reach
        zig = np.interp(R, np.linspace(0, 1.5, 34), np.cumsum(rng.uniform(-0.06, 0.06, 34)))      # goes to and fro in short straight pieces
        d = np.angle(np.exp(1j * (PHI - a - bend * R - zig))) * R
        out = np.maximum(out, smooth(width, 0, np.abs(d)) * smooth(end, end * 0.6, R) * (R > 0.1))
    return out


def normals(h, strength):
    gy, gx = np.gradient(h)
    n = np.dstack([-gx * strength, gy * strength, np.ones_like(h)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def tile(col, alpha, h, strength):
    alpha = alpha * smooth(1.0, 0.93, np.maximum(np.abs(x), np.abs(y)))
    return np.dstack([np.clip(col, 0, 1), np.clip(alpha, 0, 1)]), normals(h, strength)


def soot(col, amount):
    return col * (1 - amount)[..., None]


def pit(grain, depth=1.0):
    """The bowl: edge radius 0.55, spalled steps, grain. Returns (height, inside 0..1, edge radius)."""
    edge = 0.52 * ring(17, 0.36) * ring(41, 0.16)
    u = R / edge
    bowl = np.where(u < 1, -(1 - u ** 1.7), 0)
    steps = np.floor((bowl + 0.18 * noise(9)) * 5) / 5
    return depth * (0.55 * bowl + 0.45 * steps) + grain * smooth(1.05, 0.9, u), smooth(1.03, 0.97, u), u


def concrete():
    g = noise(40, 3)
    h, inside, u = pit(0.16 * g + 0.1 * noise(14))
    c = cracks(9, 0.007, 0.95)
    stones = smooth(0.58, 0.66, noise(58, 1))
    col = np.array([0.60, 0.585, 0.55]) * (0.72 + 0.5 * g[..., None]) * (1 - 0.28 * stones[..., None] * np.array([0.9, 0.95, 1.05]))
    dust = np.array([0.70, 0.68, 0.64]) * (0.8 + 0.3 * noise(20)[..., None])
    col = col * inside[..., None] + dust * (1 - inside[..., None])
    halo = smooth(1.0, 0.45, R) * (0.35 + 0.5 * noise(8))
    col = soot(col, 0.62 * smooth(0.5, 0, R) + 0.45 * halo * (1 - inside))
    col = soot(col, 0.7 * c * (1 - 0.6 * inside))
    col = soot(col, 0.45 * smooth(0.55, 0.95, u) * inside)                   # the shade under the broken edge
    return tile(col, np.maximum.reduce([inside, 0.6 * halo, 0.85 * c]), h - 0.12 * c, 34)


def brick():
    ry, rx = 9, 4.2                                                          # courses across the tile
    row = np.floor((y + 1) * ry / 2 * 1.0)
    fx = ((x + 1) * rx / 2 + 0.5 * (row % 2)) % 1
    fy = ((y + 1) * ry / 2) % 1
    joint = np.maximum(smooth(0.06, 0.02, np.minimum(fx, 1 - fx)), smooth(0.13, 0.05, np.minimum(fy, 1 - fy)))
    idx = (row * 7 + np.floor((x + 1) * rx / 2 + 0.5 * (row % 2))).astype(int) % 97
    each = rng.random(97)[idx]
    edge = 0.56 * ring(13, 0.3)
    u = R / edge - 0.22 * (each - 0.5)                                       # whole bricks break out
    inside = smooth(1.02, 0.98, u)
    g = noise(30, 3)
    h = np.where(u < 1, -(0.35 + 0.65 * (1 - u) + 0.35 * each), 0) + 0.12 * g * inside - 0.25 * joint * inside
    col = np.array([0.45, 0.245, 0.185]) * (0.7 + 0.35 * each[..., None] + 0.3 * g[..., None])
    col = col * (1 - joint[..., None]) + np.array([0.55, 0.51, 0.45]) * joint[..., None]
    dust = np.array([0.62, 0.42, 0.34])
    col = col * inside[..., None] + dust * (1 - inside[..., None])
    halo = smooth(1.0, 0.45, R) * (0.3 + 0.5 * noise(8))
    c = cracks(5, 0.006, 0.9)
    col = soot(col, 0.6 * smooth(0.5, 0, R) + 0.5 * halo * (1 - inside))
    col = soot(col, 0.4 * smooth(0.6, 1.0, u) * inside)
    return tile(soot(col, 0.7 * c), np.maximum.reduce([inside, 0.55 * halo, 0.8 * c]), h, 34)


def wood():
    fib = np.asarray(Image.fromarray(rng.random((8, 128)).astype(np.float32)).resize((N, N), Image.BICUBIC))      # upright fibres
    fine = np.asarray(Image.fromarray(rng.random((14, 300)).astype(np.float32)).resize((N, N), Image.BICUBIC))
    edge = 0.36 * ring(15, 0.3) + 0.36 * np.abs(np.sin(PHI)) * (0.35 + 0.9 * fib)      # splinters along the grain
    u = R / edge
    inside = smooth(1.02, 0.96, u)
    h = np.where(u < 1, -(0.4 + 0.6 * (1 - u)), 0) + 0.45 * (fib - 0.5) * inside + 0.2 * fine * inside
    col = np.array([0.5, 0.385, 0.265]) * (0.6 + 0.5 * fib[..., None] + 0.3 * fine[..., None])
    halo = smooth(0.95, 0.35, R) * (0.35 + 0.5 * noise(7))
    col = soot(col, 0.8 * smooth(0.55, 0.05, R) + 0.85 * halo * (1 - inside))
    return tile(col, np.maximum(inside, 0.7 * halo), h, 30)


def metal():
    dent = -np.exp(-(R / 0.33) ** 2)
    fold = 0.12 * np.sin(PHI * 7 + 3 * noise(4)) * np.exp(-((R - 0.42) / 0.16) ** 2)
    hole = smooth(0.17, 0.13, R * ring(11, 0.6))
    g = noise(60, 2)
    col = np.array([0.34, 0.335, 0.33]) * (0.75 + 0.5 * g[..., None])
    halo = smooth(0.95, 0.2, R) * (0.55 + 0.6 * noise(8))
    col = soot(col, np.clip(0.75 * halo + hole, 0, 1))
    bright = 0.6 * cracks(16, 0.004, 0.6) * (1 - hole)
    col = col + 0.4 * bright[..., None]
    return tile(col, np.maximum.reduce([0.85 * halo, hole, bright, 0.75 * smooth(0.5, 0.3, R)]), dent + fold - 0.8 * hole, 46)


tiles = [concrete(), brick(), wood(), metal()]
col = np.vstack([np.hstack([tiles[0][0], tiles[1][0]]), np.hstack([tiles[2][0], tiles[3][0]])])
nrm = np.vstack([np.hstack([tiles[0][1], tiles[1][1]]), np.hstack([tiles[2][1], tiles[3][1]])])
Image.fromarray((col * 255).round().astype(np.uint8)).save(OUT / 'pits.webp', quality=88, method=6, exact=True)
Image.fromarray(((nrm * 0.5 + 0.5) * 255).round().astype(np.uint8)).save(OUT / 'pits_n.webp', quality=92, method=6)
for f in ('pits.webp', 'pits_n.webp'):
    print(f, (OUT / f).stat().st_size)

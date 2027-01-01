"""What stands at the measured roads (`things` of data/detail/roads/<i>_<j>.json): lamp posts, power poles with their wires,
road signs, signals, railings and guard rails, bollards, cabinets. Each kind is one instanced part (`inst_<name>` of
detail_parts.glb); the front of a part looks along +z, its foot is at y = 0. The signs come from signs.png
(tools/make_signs.py).

`extras.brk` gives the client the collider and the class of each part that can fall (web/src, AGENTS.md section 2s): the
client makes the collider and the number of the thing from its place.
"""
import glob
import json
import math
import os
import re

import numpy as np

import detail_street as ds
from detail_street import CONCRETE, METAL, ST, WIRE, WOOD, h01, lin

SIGN, LAMP = ST + 'sign', ST + 'lamp'
HEIGHT = {'concrete': 9.0, 'steel': 8.5, 'wood': 8.0}
ZINC, GREY, DARK, WHITE, CAST = (0.46, 0.47, 0.48), (0.30, 0.31, 0.32), (0.07, 0.07, 0.075), (0.72, 0.72, 0.70), (0.05, 0.055, 0.05)
STONE = (0.56, 0.55, 0.52)
RAIL_L, BEAM_L = 2.0, 4.0                 # the length of a panel of the railing of a street, of a guard rail
DATA = json.load(open(os.path.join(ds.ROOT, 'blender', 'tex', 'detail', 'signs.json'), encoding='utf-8'))


# ----------------------------------------------------------------------------- the parts

def _curve(g, pts, r0, r1, mat, tint, n=6):
    """A tube through the points (in one plane) with a radius that goes from r0 to r1; its pieces share their rings."""
    P = np.asarray(pts, np.float64)
    D = np.gradient(P, axis=0)
    D /= np.linalg.norm(D, axis=1)[:, None]
    side = np.array((1.0, 0.0, 0.0))
    rings = []
    for k, (p, d) in enumerate(zip(P, D)):
        r = r0 + (r1 - r0) * k / (len(P) - 1)
        v = np.cross(side, d)
        rings.append([p + r * (math.cos(2 * math.pi * q / n) * side + math.sin(2 * math.pi * q / n) * v) for q in range(n)])
    for a, b in zip(rings, rings[1:]):
        for q in range(n):
            g.quad([a[(q + 1) % n], a[q], b[q], b[(q + 1) % n]], mat, tint)
    g.quad(rings[-1], mat, tint)


def _head(g, kind, y, z, k):
    """The head of a lamp at the end of an arm that points to k (+1 or -1 along z); the glass looks down."""
    if kind == 'led':
        g.box(-0.13, y - 0.02, min(z, z + k * 0.62), 0.13, y + 0.055, max(z, z + k * 0.62), METAL, GREY, skip='y')
        g.quad(_down(-0.13, 0.13, *sorted((z, z + k * 0.62)), y - 0.02, 0.0), METAL, GREY)
        g.quad(_down(-0.10, 0.10, *sorted((z + k * 0.16, z + k * 0.58)), y - 0.032, 0.0), LAMP, (1, 1, 1))
        return
    # a sodium lamp of the 1980s: a cast body, a bowl of plastic under it
    n = 8
    a, b = z, z + k * 0.70
    prof = [(0.00, 0.07, 0.05), (0.14, 0.12, 0.10), (0.45, 0.17, 0.12), (0.70, 0.10, 0.05)]                      # along, half width, height
    top = [[(-w, y, z + k * s), (-0.6 * w, y + h, z + k * s), (0.6 * w, y + h, z + k * s), (w, y, z + k * s)] for s, w, h in prof]
    for r, s in zip(top, top[1:]):
        for q in range(3):
            f = [r[q], r[q + 1], s[q + 1], s[q]]
            g.quad(f if k > 0 else f[::-1], METAL, ZINC)
    for r, back in ((top[0], True), (top[-1], False)):
        g.quad(r if back == (k > 0) else r[::-1], METAL, ZINC)
    low = [[(-w * 0.9, y, z + k * s), (-0.45 * w, y - d, z + k * s), (0.45 * w, y - d, z + k * s), (0.9 * w, y, z + k * s)] for s, w, d in ((0.20, 0.12, 0.02), (0.32, 0.16, 0.10), (0.52, 0.16, 0.10), (0.66, 0.10, 0.02))]
    for r, s in zip(low, low[1:]):
        for q in range(3):
            f = [r[q + 1], r[q], s[q], s[q + 1]]
            g.quad(f if k > 0 else f[::-1], LAMP, (1, 1, 1))
    del n, a, b


def _down(x0, x1, z0, z1, y, _):
    return [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]


def lamp(post, arms, head):
    H = HEIGHT[post]

    def build(g):
        if post == 'concrete':                                  # a spun concrete post, thicker at its foot
            g.tube(0, 0, -0.5, H - 0.4, 0.135, 0.085, CONCRETE, STONE, n=10)
            g.tube(0, 0, H - 0.75, H - 0.38, 0.10, 0.10, METAL, GREY, n=10)
            r, start, mat, tint = 0.028, H - 0.38, METAL, GREY
        elif post == 'steel':
            g.tube(0, 0, -0.5, 1.1, 0.085, 0.085, METAL, ZINC, n=10)
            g.tube(0, 0, 1.1, H - 0.5, 0.062, 0.045, METAL, ZINC, n=10)
            g.box(-0.05, 0.45, 0.070, 0.05, 0.85, 0.094, METAL, GREY, skip='z')                                  # the door of the wires
            r, start, mat, tint = 0.030, H - 0.5, METAL, ZINC
        else:                                                    # a wooden pole tied to a concrete foot
            g.box(-0.09, -0.5, -0.30, 0.09, 1.9, -0.14, CONCRETE, STONE, skip='y')
            g.tube(0, 0, 0.25, H + 0.3, 0.12, 0.085, WOOD, (0.34, 0.30, 0.25), n=8)
            for y in (0.7, 1.6):
                g.box(-0.13, y, -0.315, 0.13, y + 0.04, 0.128, METAL, DARK)
            for y, x in ((H + 0.05, 0.16), (H - 0.25, 0.16)):
                g.box(-0.02, y - 0.02, -x, 0.02, y + 0.02, x, METAL, DARK)
                for q in (-x + 0.02, x - 0.02):
                    g.tube(0, q, y + 0.02, y + 0.13, 0.035, 0.022, METAL, WHITE, n=6)
            r, start, mat, tint = 0.024, H - 1.0, METAL, DARK
        for k in ((1,) if arms == 1 else (1, -1)):
            if post == 'wood':
                pts = [(0, start - 0.25, 0.08 * k), (0, start + 0.10, 0.45 * k), (0, start + 0.40, 0.95 * k), (0, start + 0.52, 1.40 * k)]
            else:
                rise, reach = 0.55 if arms == 1 else 0.40, 1.5
                pts = [(0, start - 0.05, 0.0), (0, start + 0.5 * rise, 0.06 * k), (0, start + 0.85 * rise, 0.30 * k), (0, start + 0.98 * rise, 0.75 * k), (0, start + 1.05 * rise, reach * k)]
            _curve(g, pts, r, r * 0.9, mat, tint)
            if head != 'none':
                _head(g, head, pts[-1][1], pts[-1][2] - 0.04 * k, k)
    return build


def pole(kind):
    def build(g):
        H = 9.0
        if kind == 'concrete':
            g.box(-0.10, -0.5, -0.13, 0.10, H, 0.13, CONCRETE, STONE, skip='y')
        else:
            g.tube(0, 0, -0.5, H, 0.13, 0.09, WOOD, (0.34, 0.30, 0.25), n=8)
        # the cross bars lie along x, the wires run along z
        for y, x in ((H - 0.25, 0.70), (H - 0.85, 0.45)):
            z = 0.134 if kind == 'concrete' else 0.092
            g.box(-x, y - 0.035, z, x, y + 0.035, z + 0.06, METAL, GREY)
            for q in (-x + 0.06, x - 0.06):
                g.tube(q, z + 0.03, y + 0.035, y + 0.11, 0.018, 0.018, METAL, DARK, n=6, cap=False)
                g.tube(q, z + 0.03, y + 0.10, y + 0.20, 0.042, 0.028, METAL, WHITE, n=8)
    return build


POLE_WIRES = [(-0.64, 8.95), (0.64, 8.95), (-0.39, 8.35), (0.39, 8.35)]          # (x, y) of the insulators
LAMP_WIRES = {'concrete': [(0.0, 8.45), (0.0, 8.15)], 'steel': [], 'wood': [(0.0, 8.18, 0.14), (0.0, 7.88, -0.14)]}      # (x, y, z): its bars lie across the road, one wire on each


def _outline(shape):
    """The corners of a plate in its picture, 0..1, v up, counter-clockwise."""
    if shape == 'disc':
        return [(0.5 + 0.5 * math.cos(2 * math.pi * q / 20), 0.5 + 0.5 * math.sin(2 * math.pi * q / 20)) for q in range(20)]
    if shape in ('tri', 'tri_down'):
        k = 1 if shape == 'tri' else -1
        T = [(0.5, 0.955), (0.015, 0.115), (0.985, 0.115)] if k > 0 else [(0.5, 0.045), (0.985, 0.885), (0.015, 0.885)]
        out = []
        for q in range(3):                                       # round corners
            p, a, b = np.array(T[q]), np.array(T[q - 1]), np.array(T[(q + 1) % 3])
            u, v = (a - p) / np.linalg.norm(a - p), (b - p) / np.linalg.norm(b - p)
            c = p + (u + v) / np.linalg.norm(u + v) * 0.12
            for t in (0.10, 0.0, None):
                e = p + u * 0.104 if t == 0.10 else p + (c - p) / np.linalg.norm(c - p) * 0.06 if t == 0.0 else p + v * 0.104
                out.append(tuple(e))
        return out
    if shape == 'octagon':
        return [(0.5 + 0.522 * math.cos(math.radians(22.5 + 45 * q)), 0.5 + 0.522 * math.sin(math.radians(22.5 + 45 * q))) for q in range(8)]
    if shape == 'diamond':
        return [(0.5, 0.995), (0.005, 0.5), (0.5, 0.005), (0.995, 0.5)]
    return [(0, 0), (1, 0), (1, 1), (0, 1)]


def _plate(g, code, y, z=0.045):
    """A plate with its middle at the height y; returns its height."""
    S = DATA['signs'][code]
    u0, v0, u1, v1 = S['cell']
    w = S['size']
    h = {'wide': 0.6, 'long': 0.5}.get(S['shape'], w)
    P = _outline(S['shape'])
    front = [((p - 0.5) * w, y + (q - 0.5) * h, z + 0.012) for p, q in P]
    # u from the left hand of a person who looks at the face: +x is at his right (he looks along -z)
    g.quad(front, SIGN, (1, 1, 1), uv=[(u0 + (u1 - u0) * p, v0 + (v1 - v0) * q) for p, q in P])
    back = [(x, yy, z - 0.004) for x, yy, _ in front]
    g.quad(back[::-1], METAL, ZINC)
    for a, b, c, d in zip(front, front[1:] + front[:1], back, back[1:] + back[:1]):
        g.quad([b, a, c, d], METAL, ZINC)
    for q in (-0.22, 0.22):                                      # the clamps
        g.box(-0.045, y + q * h - 0.015, -0.034, 0.045, y + q * h + 0.015, z - 0.006, METAL, GREY, skip='Z')
    return h


def text_width(text, h, font):
    G = DATA['glyphs'][font]
    return sum(G.get(c, G['-'])[4] for c in text) * h * 0.86


def _name_plate(g, text, y, h=0.20, font='street', z=0.045):
    """A name plate: the letters are cells of one plane, a margin of the ground round them."""
    G = DATA['glyphs'][font]
    glyphs = [(c if c in G else '-') for c in text]
    ink = h * 0.86
    widths = [G[c][4] * ink for c in glyphs]
    W, m = sum(widths), h * 0.30
    space = G[' ']
    s = [(space[0] + space[2]) / 2] * 4, [(space[1] + space[3]) / 2] * 4
    blank = list(zip(*s))
    x, lo, hi = -W / 2, y - ink / 2, y + ink / 2
    zf = z + 0.010
    for c, w in zip(glyphs, widths):
        u0, v0, u1, v1, _ = G[c]
        g.quad([(x, lo, zf), (x + w, lo, zf), (x + w, hi, zf), (x, hi, zf)], SIGN, (1, 1, 1), uv=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        x += w
    X, y0, y1 = W / 2 + m, y - h / 2 - 0.02, y + h / 2 + 0.02
    for a, b, c, d in ((-X, X, y0, lo), (-X, X, hi, y1), (-X, -W / 2, lo, hi), (W / 2, X, lo, hi)):
        g.quad([(a, c, zf), (b, c, zf), (b, d, zf), (a, d, zf)], SIGN, (1, 1, 1), uv=blank)
    g.box(-X, y0, z - 0.004, X, y1, zf, METAL, ZINC, skip='Z')
    return y1 - y0, 2 * X


def _board(g, text, low=1.7, h=0.25, z=0.045):
    """A direction board on two posts: white on blue, one line for each town with its distance; without a text a blue board."""
    G = DATA['glyphs']['street']
    rows = [(a.strip(), b) for a, b in re.findall(r'([^\d]+?)\s*(\d+|$)', text) if a.strip()] or [('', '')] * 3
    ink = h * 0.80
    run = lambda t: [(G.get(c, G['-']), G.get(c, G['-'])[4] * ink) for c in t]
    W = max(1.7, max(sum(w for _, w in run(a + '   ' + b)) for a, b in rows) + 0.36)
    y1, zf = low + h * len(rows) + 0.16, z + 0.010
    s = [(G[' '][0] + G[' '][2]) / 2, (G[' '][1] + G[' '][3]) / 2]
    g.box(-W / 2, low, z - 0.004, W / 2, y1, zf, METAL, ZINC, skip='Z')
    rim = 0.028
    g.quad([(-W / 2, low, zf), (W / 2, low, zf), (W / 2, y1, zf), (-W / 2, y1, zf)], METAL, (1.9, 1.9, 1.9))
    zf += 0.006                                                  # 6 mm from plane to plane: nothing flickers
    g.quad([(-W / 2 + rim, low + rim, zf), (W / 2 - rim, low + rim, zf), (W / 2 - rim, y1 - rim, zf), (-W / 2 + rim, y1 - rim, zf)], SIGN, (1, 1, 1), uv=[s] * 4)
    for q, (a, b) in enumerate(rows):
        lo = y1 - 0.08 - h * (q + 1) + (h - ink) / 2
        for t, x in ((a, -W / 2 + 0.15), (b, W / 2 - 0.15 - sum(w for _, w in run(b)))):
            for (u0, v0, u1, v1, _), w in run(t):
                g.quad([(x, lo, zf + 0.006), (x + w, lo, zf + 0.006), (x + w, lo + ink, zf + 0.006), (x, lo + ink, zf + 0.006)], SIGN, (1, 1, 1), uv=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
                x += w
    for x in (-W * 0.34, W * 0.34):
        g.tube(x, 0, -0.4, y1 - 0.06, 0.035, 0.035, METAL, ZINC, n=8)


def _cross(g, y=2.75, z=0.05):
    """The red and white cross of a level crossing with one track, with its two lamps (dark: no train comes)."""
    for k, sg in enumerate((1, -1)):
        u = np.array([math.cos(math.radians(27)), sg * math.sin(math.radians(27))])
        v = np.array([-u[1], u[0]])
        for half, wide, tint, dz in ((0.60, 0.075, (1.35, 0.16, 0.14), 0.0), (0.565, 0.042, (1.9, 1.9, 1.9), 0.006)):
            P = [u * a * half + v * b * wide for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            zz = z + 0.022 * k + dz
            g.quad([(p[0], y + p[1], zz) for p in P], METAL, tint)
            if not dz:
                g.quad([(p[0], y + p[1], zz - 0.006) for p in P[::-1]], METAL, ZINC)
    g.box(-0.34, y - 0.47, 0.02, 0.34, y - 0.43, 0.052, METAL, GREY)
    for x in (-0.24, 0.24):
        g.box(x - 0.15, y - 0.60, 0.06, x + 0.15, y - 0.30, 0.075, METAL, (0.10, 0.10, 0.11))
        g.box(x - 0.09, y - 0.54, 0.075, x + 0.09, y - 0.36, 0.15, METAL, (0.16, 0.07, 0.07), skip='z')
    g.tube(0, 0, -0.4, y + 0.12, 0.045, 0.040, METAL, ZINC, n=8)


def sign(codes, post='steel'):
    """A post with its plates, the first one on top."""
    def build(g):
        if codes[0].startswith('b:'):
            return _board(g, codes[0][2:])
        if codes[0] == 'x:134':
            return _cross(g)
        # the lower edge of the lowest plate is 2.1 m up; the arrow plates of an island stand low
        low = 0.75 if codes[-1].startswith('906') and len(codes) == 1 else 2.05
        hs = []
        for c in codes:
            if c.startswith(('n:', 't:')):
                hs.append(0.24 if c[0] == 'n' else 0.52)
            else:
                S = DATA['signs'][c]
                hs.append({'wide': 0.6, 'long': 0.5}.get(S['shape'], S['size']))
        y = low
        for c, h in reversed(list(zip(codes, hs))):
            if c[1:2] == ':':
                _name_plate(g, c[2:], y + h / 2, h - 0.04, 'street' if c[0] == 'n' else 'town')
            else:
                _plate(g, c, y + h / 2)
            y += h + 0.05
        wide = any(c.startswith('t:') or DATA['signs'].get(c, {}).get('shape') == 'long' for c in codes)
        for x in ((-0.45, 0.45) if wide else (0.0,)):
            g.tube(x, 0, -0.4, y - 0.10, 0.030, 0.030, METAL, ZINC, n=8)
    return build


def light(heads):
    """The signal of a crossing: a mast with the head for the cars (+z), and one for the people (+x)."""
    def build(g):
        g.tube(0, 0, -0.4, 3.35, 0.055, 0.055, METAL, GREY, n=10)
        g.tube(0, 0, 0.0, 0.10, 0.12, 0.12, CONCRETE, STONE, n=10)
        for name, turn in (('car', 0), ('walk', 1)):
            if name not in heads:
                continue
            lamps = ((2.98, (0.55, 0.02, 0.02)), (2.72, (0.30, 0.18, 0.01)), (2.46, (0.01, 0.16, 0.08))) if name == 'car' else ((2.35, (0.45, 0.02, 0.02)), (2.12, (0.01, 0.14, 0.07)))
            r = 0.10 if name == 'car' else 0.085
            put = (lambda x, y, z: (x, y, z)) if not turn else (lambda x, y, z: (z, y, -x))
            y0, y1 = lamps[-1][0] - r - 0.04, lamps[0][0] + r + 0.04
            w, z0, z1 = r + 0.045, 0.09, 0.27
            faces = {'z': [(w, y0, z0), (-w, y0, z0), (-w, y1, z0), (w, y1, z0)], 'Z': [(-w, y0, z1), (w, y0, z1), (w, y1, z1), (-w, y1, z1)], 'x': [(-w, y0, z0), (-w, y0, z1), (-w, y1, z1), (-w, y1, z0)],
                     'X': [(w, y0, z1), (w, y0, z0), (w, y1, z0), (w, y1, z1)], 'Y': [(-w, y1, z1), (w, y1, z1), (w, y1, z0), (-w, y1, z0)], 'y': [(-w, y0, z0), (w, y0, z0), (w, y0, z1), (-w, y0, z1)]}
            for f in faces.values():
                g.quad([put(*p) for p in f], METAL, CAST)
            for y, c in lamps:
                ring = [(r * math.cos(2 * math.pi * q / 12), y + r * math.sin(2 * math.pi * q / 12)) for q in range(12)]
                g.quad([put(a, b, z1 + 0.006) for a, b in ring], METAL, c)
                for (ax, ay), (bx, by) in list(zip(ring, ring[1:]))[:6]:                              # the hood
                    for f in ([(ax, ay, z1), (ax, ay, z1 + 0.16), (bx, by, z1 + 0.16), (bx, by, z1)], [(bx * 0.95, y + (by - y) * 0.95, z1 + 0.012), (bx * 0.95, y + (by - y) * 0.95, z1 + 0.16), (ax * 0.95, y + (ay - y) * 0.95, z1 + 0.16), (ax * 0.95, y + (ay - y) * 0.95, z1 + 0.012)]):
                        g.quad([put(*p) for p in f], METAL, CAST)
            for y in (y0 + 0.08, y1 - 0.08):
                a, b = put(-0.015, y - 0.015, 0.045), put(0.015, y + 0.015, z0 + 0.004)
                g.box(min(a[0], b[0]), y - 0.015, min(a[2], b[2]), max(a[0], b[0]), y + 0.015, max(a[2], b[2]), METAL, GREY)
    return build


def railing(g):
    """The low railing of a street: a white frame of square tube with an inner frame, 2 m from post to post."""
    for x in (0.0,):
        g.box(x - 0.03, -0.35, -0.03, x + 0.03, 0.92, 0.03, METAL, WHITE, skip='y')
    a, b, t = 0.10, RAIL_L - 0.10, 0.02
    for y in (0.36, 0.80):
        g.box(a, y - t, -t, b, y + t, t, METAL, WHITE)
    for x in (a + t, b - t):
        g.box(x - t, 0.36 + t, -t, x + t, 0.80 - t, t, METAL, WHITE, skip='yY')
    for x0, x1 in ((0.03, a), (b, RAIL_L - 0.03)):
        for y in (0.45, 0.71):
            g.box(x0, y - 0.012, -0.012, x1, y + 0.012, 0.012, METAL, WHITE, skip='xX')


def beam(g):
    """A guard rail: a W beam before posts, 4 m; the face looks along +z."""
    for x in (0.0, BEAM_L / 2):
        g.box(x - 0.05, -0.6, -0.16, x + 0.05, 0.70, -0.06, METAL, GREY, skip='y')
        g.box(x - 0.04, 0.44, -0.06, x + 0.04, 0.66, 0.0, METAL, GREY, skip='zZ')
    prof = [(0.75, -0.005), (0.70, 0.055), (0.65, 0.055), (0.595, 0.0), (0.555, 0.0), (0.50, 0.055), (0.45, 0.055), (0.40, -0.005)]
    for (ya, za), (yb, zb) in zip(prof, prof[1:]):
        g.quad([(0, yb, zb + 0.008), (BEAM_L, yb, zb + 0.008), (BEAM_L, ya, za + 0.008), (0, ya, za + 0.008)], METAL, ZINC)
        g.quad([(0, ya, za), (BEAM_L, ya, za), (BEAM_L, yb, zb), (0, yb, zb)], METAL, ZINC)


def bollard(g):
    g.tube(0, 0, -0.3, 0.78, 0.055, 0.055, METAL, DARK, n=10)
    g.tube(0, 0, 0.55, 0.65, 0.059, 0.059, METAL, WHITE, n=10)


def cabinet(g):
    g.box(-0.42, -0.2, -0.20, 0.42, 0.14, 0.20, CONCRETE, STONE, skip='y')
    g.box(-0.40, 0.14, -0.18, 0.40, 1.20, 0.18, METAL, (0.42, 0.43, 0.42), skip='yY')
    g.box(-0.43, 1.20, -0.21, 0.43, 1.25, 0.21, METAL, (0.36, 0.37, 0.36))
    for x0, x1 in ((-0.385, -0.008), (0.008, 0.385)):
        g.box(x0, 0.18, 0.18, x1, 1.16, 0.192, METAL, (0.45, 0.46, 0.45), skip='z')
    g.box(-0.035, 0.62, 0.192, -0.018, 0.74, 0.205, METAL, DARK, skip='z')


def hydrant_plate(g):
    g.tube(0, 0, -0.3, 1.25, 0.022, 0.022, METAL, ZINC, n=6)
    g.box(-0.10, 1.0, 0.024, 0.10, 1.25, 0.032, METAL, (0.45, 0.03, 0.02))


def advert(g):
    for x in (-1.35, 1.35):
        g.box(x - 0.05, -0.5, -0.05, x + 0.05, 2.9, 0.05, METAL, GREY, skip='y')
    g.box(-1.5, 1.0, 0.055, 1.5, 2.9, 0.095, METAL, (0.35, 0.36, 0.36))
    for x0, x1, y0, y1, c in ((-1.42, 1.42, 1.08, 2.82, WHITE), ):
        g.quad([(x0, y0, 0.103), (x1, y0, 0.103), (x1, y1, 0.103), (x0, y1, 0.103)], METAL, c)


def shelter(g):
    """A bus shelter of steel and corrugated sheet, 3.6 x 1.5 m, open to the street (+z), with a bench."""
    for x in (-1.75, 1.75):
        for z in (-0.70, 0.60):
            g.box(x - 0.03, -0.3, z - 0.03, x + 0.03, 2.35, z + 0.03, METAL, (0.12, 0.22, 0.30), skip='yY')
    g.box(-1.95, 2.35, -0.90, 1.95, 2.41, 0.95, METAL, (0.30, 0.31, 0.32))
    for x0, x1, z0, z1 in ((-1.71, 1.71, -0.712, -0.688), ):
        g.box(x0, 0.18, z0, x1, 2.10, z1, METAL, (0.28, 0.38, 0.44))
    for x in (-1.75, 1.75):
        g.box(x - 0.012, 0.18, -0.66, x + 0.012, 2.10, 0.30, METAL, (0.28, 0.38, 0.44))
    for z in (-0.52, -0.38, -0.24):
        g.box(-1.3, 0.44, z - 0.05, 1.3, 0.475, z + 0.05, WOOD, (0.42, 0.33, 0.24))
    for x in (-1.0, 1.0):
        g.box(x - 0.03, -0.1, -0.50, x + 0.03, 0.44, -0.26, METAL, DARK, skip='yY')


def bedding(g):
    """Low flowers of a town bed, 0.7 m: heads of petals over dark leaves; the colour of the instance is that of the petals."""
    for q in range(22):
        a, r = q * 2.39996, 0.37 * math.sqrt((q + 0.5) / 22)
        x, z, h, w = r * math.cos(a), r * math.sin(a), 0.15 + 0.08 * h01('bed', q), 0.075 + 0.03 * h01('bed', q, 'w')
        ring = [(x + w * math.cos(k * math.pi / 2.5 + a), h - 0.02 * (k % 2), z - w * math.sin(k * math.pi / 2.5 + a)) for k in range(5)]
        for k in range(5):
            g.quad([ring[k], ring[(k + 1) % 5], (x, h + 0.045, z)], ST + 'hay', [0.9 + 0.1 * h01(q, k)] * 3)
        for k in range(3):                                       # the leaves under it
            b = a + k * 2.094
            g.quad([(x + 0.13 * math.cos(b), 0.05, z - 0.13 * math.sin(b)), (x + 0.05 * math.cos(b + 0.7), h - 0.03, z - 0.05 * math.sin(b + 0.7)), (x + 0.05 * math.cos(b - 0.7), h - 0.03, z - 0.05 * math.sin(b - 0.7))][::-1], ST + 'hay', (0.10, 0.12, 0.06))


def slug(codes):
    out = '_'.join(codes)
    return re.sub(r'[^0-9A-Za-z_-]+', lambda m: 'x' + '-'.join(f'{ord(c):x}' for c in m.group()), out)


def codes_of(t):
    """The plates of a sign: [code, ...]; a street name is n:<text>, the name of a town t:<text>."""
    out = []
    for c, text in ((t.get('code'), t.get('text')), (t.get('second'), t.get('second_text') or (t.get('text') if t.get('second') == '803' and t.get('code') != '311' else None))):
        if c is None:
            continue
        c = str(c).strip()
        if c in ('name', 'street', 'plate') and text:
            out.append('n:' + text)
        elif c in ('519', '520', '521', '522', '555', '556') and text:
            out.append('t:' + text)
        elif c == '803' and text:                                    # a small white plate
            out.append('t:' + text)
        elif c in ('701', '706'):                                            # a direction board stands alone
            return ['b:' + (text or '')]
        elif c == '134':
            return ['x:134']
        elif c == '323':
            v = int(re.sub(r'\D', '', str(text or '')) or 50)
            out.append(f'323-{min((20, 30, 40, 50, 70, 90), key=lambda q: abs(q - v))}')
        elif c in ('406', '412') or c in DATA['signs']:
            out.append(c)
        elif c.startswith(('710', '906', '907')):                  # the arrow plates
            out.append('906l' if str(t.get('dir') or t.get('text') or '').lower().startswith('l') else '906r')
    return out


def _all_signs():
    """The sign posts that the files of the roads need: {name: plates}."""
    import detail_pave
    out = {f'sign_{slug([c])}': [c] for c in DATA['signs']}
    if os.path.isdir(detail_pave.DIR):
        for f in sorted(os.listdir(detail_pave.DIR)):
            if re.fullmatch(r'\d+_\d+\.json', f):
                for t in json.load(open(os.path.join(detail_pave.DIR, f), encoding='utf-8')).get('things') or []:
                    if t['kind'] == 'sign' and codes_of(t):
                        out[f'sign_{slug(codes_of(t))}'] = codes_of(t)
    return out


def parts():
    """{name: build(g)}."""
    out = {f'lamp_{p}_{n}_{h}': lamp(p, n, h) for p in HEIGHT for n in (1, 2) for h in ('sodium', 'led', 'none') if not (h == 'none' and n == 2)}
    out.update({'pole_wood': pole('wood'), 'pole_concrete': pole('concrete'), 'tl_car': light(('car',)), 'tl_walk': light(('walk',)), 'tl_both': light(('car', 'walk')),
                'railing': railing, 'beam': beam, 'bollard': bollard, 'street_cabinet': cabinet, 'hydrant_plate': hydrant_plate, 'advert': advert, 'shelter': shelter, 'bedding': bedding})
    out.update({n: sign(c) for n, c in _all_signs().items()})
    return out


def build_parts(add):
    for name, build in parts().items():
        g = ds.Shape()
        build(g)
        g.emit(f'inst_{name}', add)


# class and collider of what can fall, by the first part of the name
BREAK = [('lamp_concrete', 'lamp_concrete', (-0.13, 0, -0.13, 0.13, 8.6, 0.13)), ('lamp_steel', 'lamp_steel', (-0.08, 0, -0.08, 0.08, 8.0, 0.08)), ('lamp_wood', 'lamp_wood', (-0.12, 0, -0.12, 0.12, 8.2, 0.12)),
         ('pole_wood', 'lamp_wood', (-0.12, 0, -0.12, 0.12, 9.0, 0.12)), ('pole_concrete', 'lamp_concrete', (-0.10, 0, -0.13, 0.10, 9.0, 0.13)),
         ('sign_', 'sign', (-0.05, 0, -0.05, 0.05, 2.9, 0.05)), ('tl_', 'signal', (-0.09, 0, -0.09, 0.09, 3.2, 0.12)), ('railing', 'rail', (0, 0, -0.04, RAIL_L, 0.92, 0.04)),
         ('bollard', 'bollard', (-0.07, 0, -0.07, 0.07, 0.8, 0.07)), ('street_cabinet', 'cabinet', (-0.42, 0, -0.20, 0.42, 1.25, 0.20)), ('hydrant_plate', 'sign', (-0.04, 0, -0.04, 0.04, 1.25, 0.04))]
# what stays where it is
SOLID = {'beam': [(0, 0, -0.16, BEAM_L, 0.76, 0.06)], 'advert': [(-1.5, 0, -0.05, 1.5, 2.9, 0.10)], 'shelter': [(-1.78, 0, -0.74, 1.78, 2.1, -0.66), (-1.79, 0, -0.7, -1.71, 2.1, 0.3), (1.71, 0, -0.7, 1.79, 2.1, 0.3), (-1.3, 0, -0.55, 1.3, 0.47, -0.2)]}


# ----------------------------------------------------------------------------- the lines of wires

def post_of(t):
    """(kind of the post, scale of its height, [(across, height)] of its insulators) of a lamp or a pole of the files."""
    if t['kind'] == 'pole':
        return 'concrete' if t.get('post') == 'concrete' else 'wood', 1.0, POLE_WIRES
    post = t.get('post') if t.get('post') in HEIGHT else 'concrete'
    h = float(np.clip(t.get('h') or HEIGHT[post], 4.0, 12.0)) / HEIGHT[post]
    return post, h, [(a[0], a[1] * h, *a[2:]) for a in LAMP_WIRES[post]]


def cell_of(x, z):
    """The tile that a thing belongs to; the site takes its own."""
    from detail_pave import SITE
    t = ds.Town.get()['tiles']
    a, b, c, d = json.load(open(os.path.join(ds.ROOT, 'web', 'public', 'town_meta.json'), encoding='utf-8'))['site'] if not hasattr(cell_of, 'site') else cell_of.site
    cell_of.site = (a, b, c, d)
    return SITE if a <= x < c and b <= z < d else (int((x - t['x0']) // t['size']), int((z - t['z0']) // t['size']))


_NET = {}
GARAGE_POLES = [(-32.6, -148.2), (-29.8, -187.0), (-22.6, -168.6)]       # POLES of build_garages.py: they stand already


def wire_net():
    """All posts of all files that stand ({id: thing}) and the lines between them, one graph for the whole territory, so that
    the tiles on both sides of a border agree: {(id, id)}. The files name the wires that a photo shows; else a wire goes on to
    the next post, at most two for each post and nearly straight."""
    if _NET:
        return _NET['posts'], _NET['lines']
    from detail_pave import DIR
    posts = {}
    for p in sorted(glob.glob(os.path.join(DIR, '*.json'))):
        for t in json.load(open(p, encoding='utf-8')).get('things') or []:
            if t['kind'] in ('lamp', 'pole') and not any(math.hypot(t['x'] - x, t['z'] - z) < 4.0 for x, z in [*GARAGE_POLES, *((q['x'], q['z']) for q in posts.values())]):
                posts[t['id']] = t
    can = {k: t for k, t in posts.items() if post_of(t)[2]}
    lines, ends = set(), {k: [] for k in can}

    def add(a, b):
        A, B = can[a], can[b]
        L = math.hypot(B['x'] - A['x'], B['z'] - A['z'])
        for p, q, s in ((a, b, 1), (b, a, -1)):
            ends[p].append((s * (B['x'] - A['x']) / L, s * (B['z'] - A['z']) / L))
        lines.add((min(a, b), max(a, b)))
    # the files can name the next post and the one behind it: the longer wire would lie in the shorter ones
    named = {(min(k, o), max(k, o)) for k, t in can.items() for o in t.get('wires') or [] if o in can and o != k}
    far = lambda q: math.hypot(can[q[0]]['x'] - can[q[1]]['x'], can[q[0]]['z'] - can[q[1]]['z'])
    for a, b in sorted(named, key=lambda q: (far(q), q)):
        x, z = (can[b]['x'] - can[a]['x']) / far((a, b)), (can[b]['z'] - can[a]['z']) / far((a, b))
        if not any(x * p + z * q > 0.9 for p, q in ends[a]) and not any(-x * p - z * q > 0.9 for p, q in ends[b]):
            add(a, b)
    ids = sorted(can)
    P = np.array([[can[k]['x'], can[k]['z']] for k in ids]).reshape(-1, 2)
    D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1]) if len(P) else np.zeros((0, 0))
    a, b = np.nonzero((D > 10) & (D < 69))
    for d, i, j in sorted((float(D[i, j]), int(i), int(j)) for i, j in zip(a, b) if i < j):
        u, v = ids[i], ids[j]
        if (min(u, v), max(u, v)) in lines or len(ends[u]) > 1 or len(ends[v]) > 1:
            continue
        x, z = (P[j] - P[i]) / d
        if any(x * p + z * q > -0.6 for p, q in ends[u]) or any(-x * p - z * q > -0.6 for p, q in ends[v]):
            continue
        add(u, v)
    # the arm of a pole stands across its line: where the file has it along the line, one wire of the pole would run in the other
    for k, dirs in ends.items():
        if can[k]['kind'] != 'pole' or not dirs:
            continue
        twice = sum(complex(z, x) ** 2 for x, z in dirs)              # both directions of a line are the same one
        if abs(twice) < 1e-6:
            continue
        along, was = math.degrees(np.angle(twice)) / 2, can[k].get('yaw') or 0.0
        along += 180.0 * round((was - along) / 180.0)
        if abs(was - along) > 30.0:
            posts[k] = dict(can[k], yaw=along)
    _NET.update(posts=posts, lines=lines)
    return posts, lines


def base_height(cell, x, z):
    """The height of the ground in another tile (without its new surface: a wire does not show the 0.1 m)."""
    from detail_pave import SITE
    q = 'heights', cell
    if q not in _NET:
        path = os.path.join(ds.STREET, 'tiles', 'g_site.json' if cell == SITE else f'g_{cell[0]}_{cell[1]}.json')
        _NET[q] = ds.read_ground(json.load(open(path, encoding='utf-8'))) if os.path.exists(path) else None
    G = _NET[q]
    if G is None:
        return None
    t, w = G.locate(np.array([x]), np.array([z]))
    return float((w[0] * G.V[G.T[t[0]], 1]).sum()) if t[0] >= 0 else None


# ----------------------------------------------------------------------------- where they stand

def place(R, F, keep, inst, deco, col, extras):
    """Puts the things of the file on the final ground F: rows of `inst`, the wires into `deco`."""
    from detail_pave import SITE
    P = R.pave
    x0, z0, x1, z1 = R.rect
    at, spans, missing = {}, [], []
    posts, lines = wire_net()
    known = parts()

    def put(name, x, z, yaw, y=None, scale=(1.0, 1.0, 1.0), rise=0.0, r=0.2):
        if name not in known:
            missing.append(name)
            return None
        if not (x0 <= x < x1 and z0 <= z < z1):
            return None
        y = float(F.height([x], [z])[0]) if y is None else y
        if y != y:
            missing.append(f'{name}: no ground at {x:.1f}, {z:.1f}')
            return None
        row = [round(x, 3), round(y, 3), round(z, 3), round(yaw, 4), 1.0]
        if scale != (1.0, 1.0, 1.0) or rise:
            row += [round(v, 4) for v in scale] + [round(rise, 4)]
        inst.setdefault(name, []).append(row)
        keep.points.append((x, z, r))
        return row
    for t in P.things:
        kind, yaw = t['kind'], math.radians(t.get('yaw') or 0.0)
        x, z = t.get('x'), t.get('z')
        if x is not None and R.tile != SITE and cell_of(x, z) == SITE:
            continue                                                 # on the ground of the site: site_roads.glb has it
        if kind in ('lamp', 'pole', 'sign', 'signal') and P.near(np.array([[x, z]]), 0.0, low=True)[0]:
            x, z = _beside(P, x, z)
            if x is None:
                continue
        if kind in ('lamp', 'pole') and t['id'] not in posts:
            continue                                                 # one post, seen twice
        if kind == 'lamp':
            post, h, wires = post_of(t)
            head = {'led': 'led', 'none': 'none'}.get(t.get('head'), 'sodium')
            arms = 1 if head == 'none' else 2 if (t.get('arms') or 1) > 1 else 1
            row = put(f'lamp_{post}_{arms}_{head}', x, z, yaw, scale=(1.0, h, 1.0), r=0.35)
            if row:
                at[t['id']] = (row, wires)
        elif kind == 'pole':
            row = put(f"pole_{'concrete' if t.get('post') == 'concrete' else 'wood'}", x, z, math.radians(posts[t['id']].get('yaw') or 0.0), r=0.35)
            if row:
                at[t['id']] = (row, POLE_WIRES)
        elif kind == 'sign':
            c = codes_of(t)
            if not c:
                missing.append(f"sign {t.get('code')}")
                continue
            put(f'sign_{slug(c)}', x, z, yaw)
        elif kind == 'signal':
            heads = str(t.get('heads') or 'car')
            put('tl_both' if 'walk' in heads and 'car' in heads or heads.isdigit() and int(heads) > 1 else 'tl_walk' if 'walk' in heads or 'ped' in heads else 'tl_car', x, z, yaw)
        elif kind in ('guardrail', 'railing'):
            _run(P, keep, F, t, 'beam' if kind == 'guardrail' else 'railing', put)
        elif kind == 'bus_shelter':
            if all(math.hypot(x - q[0], z - q[2]) > 7.0 for q in inst.get('shelter', ())):          # one shelter, seen from several photos
                put('shelter', x, z, yaw, r=1.8)
        elif kind in ('bin', 'bench'):
            if keep.house(np.array([[x, z]]), 0.45).any():           # in a wall or on the steps of a door
                continue
            inst.setdefault(kind, []).append([round(x, 3), round(float(F.height([x], [z])[0]), 3), round(z, 3), round(yaw, 4), 1.0])
            keep.points.append((x, z, 0.4))
        elif kind in ('bollard', 'cabinet', 'hydrant', 'advert'):
            put({'cabinet': 'street_cabinet', 'hydrant': 'hydrant_plate'}.get(kind, kind), x, z, yaw, r=0.4)
    # a bed of flowers: a rosette in white, pink and red
    for a in P.areas:
        if a.surface != 'flowerbed' or not a.own:
            continue
        c = (a.lo + a.hi) / 2
        big = float(max(a.hi - a.lo)) / 2
        for p in P._net(a.lo, a.hi, 0.56, a.inside):
            if ds.seg_dist(p[None], *a.segs())[0] < 0.25:
                continue
            d = p - c
            r, t = math.hypot(*d) / big, math.atan2(d[1], d[0])
            leaf = 0.62 + 0.24 * math.cos(6 * t)
            ink = (0.62, 0.05, 0.04) if r > leaf + 0.10 else (0.74, 0.72, 0.68) if r > leaf - 0.10 else (0.66, 0.16, 0.26) if r > 0.22 else (0.74, 0.72, 0.68)
            y = float(F.height(p[:1], p[1:])[0])
            if y == y:
                inst.setdefault('bedding', []).append([round(float(p[0]), 3), round(y - 0.01, 3), round(float(p[1]), 3), round(6.283 * h01(*p.round(2)), 3), round(0.85 + 0.3 * h01(*p.round(2), 's'), 3), 1.0, 1.0, 1.0, 0.0,
                                                       *(round(float(v / 0.95), 3) for v in np.array(ink) / (0.31, 0.25, 0.15))])
    # the wires: from the insulators of one pole to those of the next
    for u, v in sorted(lines):
        if u not in at and v not in at:
            continue
        rows = []
        for k in (u, v):
            if k in at:
                rows.append(at[k])
                continue
            # the other end stands in the next tile: the wire belongs to the tile of its first end
            t = posts[k]
            y = base_height(cell_of(t['x'], t['z']), t['x'], t['z']) if k == v else None
            if y is not None:
                rows.append(([t['x'], y, t['z'], math.radians(t.get('yaw') or 0.0)], post_of(t)[2]))
        if len(rows) == 2:
            (a, wa), (b, wb) = rows
            _wires(deco, a, wa, b, wb)
            spans.append([a[0], a[2], b[0], b[2]])
    extras['spans'] = spans
    brk = {}
    for name in inst:
        for pre, c, box in BREAK:
            if name.startswith(pre) and name in known:
                brk[name] = dict(c=c, box=list(box))
                break
    extras['brk'] = brk
    for name, boxes in SOLID.items():
        for row in inst.get(name, []):
            sx = row[5] if len(row) > 5 else 1.0
            for b in boxes:
                col.box(b[0] * sx, b[1], b[2], b[3] * sx, b[4], b[5], METAL, at=row[:4], skip='y')
    if missing:
        print(f'things: no part for {sorted(set(missing))[:12]} (build_detail.py --parts after a change of the files)')
    return missing


def _run(pave, keep, F, t, part, put):
    """The panels along a line: whole ones, a little longer or shorter so that they end where the line ends. None on a carriageway or in a house."""
    L = RAIL_L if part == 'railing' else BEAM_L
    P = np.asarray(t['pts'], np.float64)
    for a, b in zip(P, P[1:]):
        ln = math.hypot(*(b - a))
        if ln < 0.6:
            continue
        n = max(1, int(round(ln / L)))
        yaw = math.atan2(-(b[1] - a[1]), b[0] - a[0])
        for q in range(n):
            p, e = a + (b - a) * q / n, a + (b - a) * (q + 1) / n
            y = F.height([p[0], e[0]], [p[1], e[1]])
            if np.isnan(y).any() or pave.near(np.linspace(p, e, 5), 0.0, low=True).any() or keep.house(np.linspace(p, e, 5), 0.1).any():
                continue
            s = ln / n / L
            put(part, float(p[0]), float(p[1]), yaw, y=float(y[0]), scale=(s, 1.0, 1.0), rise=float(y[1] - y[0]) / (ln / n) if abs(y[1] - y[0]) > 0.01 else 0.0, r=0.1)


def _beside(P, x, z):
    """The place beside the carriageway, 0.5 m from its border, of a post that the measurement put on it; (None, None): none near."""
    from detail_pave import closest
    p = np.array([[x, z]])
    low = np.array([a.low for a in P.areas])
    d, k, t = closest(p, P.A[low[P.of]], P.B[low[P.of]], 1.5)
    if k[0] >= 0:
        a, b = P.A[low[P.of]][k[0]], P.B[low[P.of]][k[0]]
        c, n = a + (b - a) * t[0], np.array([-(b - a)[1], (b - a)[0]]) / max(np.hypot(*(b - a)), 1e-9)
        for q in (c + 0.5 * n, c - 0.5 * n):
            if not P.near(q[None], 0.3, low=True)[0]:
                return round(float(q[0]), 3), round(float(q[1]), 3)
    return None, None


def _wires(deco, a, wa, b, wb):
    def points(row, w):
        c, n = math.cos(row[3]), math.sin(row[3])
        return [np.array((row[0] + c * x + n * z, row[1] + y, row[2] - n * x + c * z)) for x, y, z in ((*q, 0.0)[:3] for q in w)]
    A, B = points(a, wa), points(b, wb)
    n = min(len(A), len(B))
    if not n:
        return
    if len(A) >= 2 and len(B) >= 2 and np.linalg.norm(A[0] - B[0]) + np.linalg.norm(A[1] - B[1]) > np.linalg.norm(A[0] - B[1]) + np.linalg.norm(A[1] - B[0]):
        B = [B[k ^ 1] if (k ^ 1) < len(B) else B[k] for k in range(len(B))]                    # not crossed
    r = 0.006
    ring = [(0.0, r), (0.866 * r, -r / 2), (-0.866 * r, -r / 2)]
    for p, q in zip(A[:n], B[:n]):
        L = float(np.hypot(q[0] - p[0], q[2] - p[2]))
        if not 4 < L < 70:
            continue
        ux, uz = (q[0] - p[0]) / L, (q[2] - p[2]) / L
        pts = [p + (q - p) * t - np.array((0, 0.02 * L * 4 * t * (1 - t), 0)) for t in np.linspace(0, 1, 9)]
        f = lambda c, x, h: (c[0] - uz * x, c[1] + h, c[2] + ux * x)
        for u, v in zip(pts, pts[1:]):
            for (c0, h0), (c1, h1) in zip(ring, ring[1:] + ring[:1]):
                deco.quad([f(u, c1, h1), f(u, c0, h0), f(v, c0, h0), f(v, c1, h1)], WIRE, (0.05, 0.05, 0.05))

"""Check the detailed houses (blender/build_detail.py) for the faults that a player sees. All lists must be empty.

    blender -b --factory-startup -P tools/check_detail.py -- --tiles i,j[;i,j...] [--houses id,...] [--only houses|street]

The houses are built in memory with the options of build_detail.py; nothing is exported. Exit code 1 with a fault.
    coplanar      two faces in one plane (3 mm, any direction, any material: the walls are drawn from both sides) that
                  share more than 1 cm2: they flicker. Decals are left out (they are checked against each other).
    touching      the same for the faces of two houses that touch, also over the border of the tile (2 mm)
    degenerate    faces without an area
    normals       faces of the outer walls and roofs that look into the house
    gaps          rays from inside of a closed shell that get out between the faces
    uv            texels denser or sparser than 0.5..2 of the size of the material, or stretched more than 1.5 times
    outside       houses that meet each other, a road, a street part; things in the air or in the ground (5 cm)
    street        the checks of detail_street.py; its meshes against the houses; the edge of each new surface against the edge
                  of the road and its curbs in the base tile
    doors         leaves that meet the furniture or a wall on their way
    rooms         no lamp or no switch, furniture before a window, errors of the plan (reach, daylight, heads)
"""
import math
import os
import sys
from collections import Counter, defaultdict

import bpy
import numpy as np
from types import SimpleNamespace

from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'blender'))
import build_detail as bd  # noqa: E402

TOL = 0.003
AREA = 1e-4
FIT = {'dt_in_carpet', 'dt_in_carpet_wall', 'dt_in_props', 'dt_ex_props', 'dt_glass', 'dt_st_shrub', 'dt_decal'}      # their uvs are not in metres


def clip(poly, a, b):
    """The part of a convex polygon on the left of the line a -> b."""
    out = []
    f = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    for p, q in zip(poly, poly[1:] + poly[:1]):
        s, t = f(p), f(q)
        if s >= 0:
            out.append(p)
        if (s > 0 > t) or (s < 0 < t):
            w = s / (s - t)
            out.append((p[0] + (q[0] - p[0]) * w, p[1] + (q[1] - p[1]) * w))
    return out


def area2(p):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


def convex(p):
    s = [(b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) for a, b, c in zip(p, p[1:] + p[:1], p[2:] + p[:2])]
    return min(s) >= -1e-9 or max(s) <= 1e-9


def coplanar(geos, where):
    """Overlaps of any two faces in one plane, for planes of any direction."""
    groups = defaultdict(list)
    for label, g in geos:
        for fi, f in enumerate(g.F):
            pts = [g.V[i] for i in f]
            n = np.array(bd.k16.newell(pts))
            i = int(np.argmax(np.abs(n) > 0.3))
            if n[i] < 0:
                n = -n
            d = float(np.mean([np.dot(n, p) for p in pts]))
            key = tuple(np.round(n, 2))
            groups[key].append((d, n, pts, f'{label}:{g.M[fi]}', fi))
    out = {}
    for fs in groups.values():
        fs.sort(key=lambda f: f[0])
        n = fs[0][1]
        ax = Vector(n).orthogonal().normalized()
        ay = Vector(n).cross(ax)
        P2 = [[(Vector(p).dot(ax), Vector(p).dot(ay)) for p in f[2]] for f in fs]
        P2 = [p if area2(p) > 0 else p[::-1] for p in P2]
        bb = [(min(p[0] for p in q), max(p[0] for p in q), min(p[1] for p in q), max(p[1] for p in q)) for q in P2]
        for i, f in enumerate(fs):
            for j in range(i + 1, len(fs)):
                if fs[j][0] - f[0] >= TOL + 0.02:       # a tilt within the group moves the offset: measured below
                    break
                if bb[i][0] >= bb[j][1] or bb[j][0] >= bb[i][1] or bb[i][2] >= bb[j][3] or bb[j][2] >= bb[i][3]:
                    continue
                if np.dot(f[1], fs[j][1]) < 0.99999:
                    continue
                c = P2[i]
                for a, b in zip(P2[j], P2[j][1:] + P2[j][:1]):
                    c = clip(c, a, b)
                    if not c:
                        break
                s = area2(c) if len(c) > 2 else 0
                if s > AREA:
                    # the distance of the two planes in the middle of the shared part
                    q = Vector(n) * f[0] + ax * (sum(p[0] for p in c) / len(c)) + ay * (sum(p[1] for p in c) / len(c))
                    if abs(np.dot(f[1], np.subtract(q, f[2][0])) - np.dot(fs[j][1], np.subtract(q, fs[j][2][0]))) >= TOL:
                        continue
                    k = tuple(sorted((f[3], fs[j][3])))
                    r = out.setdefault(k, [0, 0.0, None])
                    r[0] += 1
                    r[1] += s
                    r[2] = r[2] or ([round(float(v), 2) for v in f[1]], round(f[0], 3), [round(sum(p[q] for p in f[2]) / len(f[2]), 2) for q in range(3)])
    return [f'{where}: {a} | {b}: {n} pairs, {s:.4f} m2, e.g. normal {e[0]} at {e[1]}, near {e[2]}' for (a, b), (n, s, e) in out.items()]


def touching(h, near=0.002):
    """The faces of a house against those of each house that touches it (also in the tiles around): 2 mm, any material, any
    facing, planes up to 3 degrees apart (then only the strip where they are that near)."""
    out = {}
    if not h.next:
        return []
    def faces(o):
        rows = []
        for label, g in [(n, g) for n, g in o.geo.items() if n != 'col'] + [(f'chunk {c} {n}', g[n]) for c, g in o.chunks.items() for n in ('solid', 'deco')]:
            for f, m in zip(g.F, g.M):
                p = np.array([o.world(g.V[i]) for i in f])
                rows.append((p, np.array(bd.k16.newell(p.tolist())), f'{label}:{m}'))
        return rows
    A = faces(h)
    for o in h.next:
        if o.bid > h.bid and o in h.peers:              # the pair is seen once
            continue
        B = faces(o)
        N, LO, HI = np.array([b[1] for b in B]), np.array([b[0].min(0) for b in B]) - near, np.array([b[0].max(0) for b in B]) + near
        lo, hi = LO.min(0), HI.max(0)
        for p, n, name in A:
            if (p.max(0) < lo).any() or (p.min(0) > hi).any():
                continue
            for i in np.nonzero((np.abs(N @ n) > 0.99863) & (LO <= p.max(0)).all(1) & (HI >= p.min(0)).all(1))[0].tolist():
                q, m, other = B[i]
                x = Vector(n).orthogonal().normalized()
                y = Vector(n).cross(x)
                flat = lambda r: [(float(np.dot(v - p[0], x)), float(np.dot(v - p[0], y))) for v in r]
                a, b = flat(p), flat(q)
                a, b = [r if area2(r) > 0 else r[::-1] for r in (a, b)]
                for e0, e1 in zip(b, b[1:] + b[:1]):
                    a = clip(a, e0, e1)
                    if not a:
                        break
                if len(a) < 3:
                    continue
                # the distance of the other plane over the plane of `p` is linear: gap = k + gx * x + gy * y
                mn = float(m @ n)
                k, gx, gy = float(m @ (q[0] - p[0])) / mn, -float(m @ np.array(x)) / mn, -float(m @ np.array(y)) / mn
                for s in (1, -1):
                    d = [s * (k + gx * v[0] + gy * v[1]) - near for v in a]
                    r = []
                    for t in range(len(a)):
                        v, w, dv, dw = a[t - 1], a[t], d[t - 1], d[t]
                        if (dv < 0 < dw) or (dw < 0 < dv):
                            r.append((v[0] + (w[0] - v[0]) * dv / (dv - dw), v[1] + (w[1] - v[1]) * dv / (dv - dw)))
                        if dw <= 0:
                            r.append(w)
                    a = r
                if len(a) > 2 and abs(area2(a)) > AREA:
                    c = p[0] + np.array(x) * np.mean([v[0] for v in a]) + np.array(y) * np.mean([v[1] for v in a])
                    r = out.setdefault((o.bid, name, other), [0, 0.0, None])
                    r[0], r[1], r[2] = r[0] + 1, r[1] + abs(area2(a)), r[2] or [round(float(v), 2) for v in c]
    return [f'house {h.bid} {a} | house {i} {b}: {n} pairs, {s:.4f} m2, near {e}' for (i, a, b), (n, s, e) in out.items()]


def degenerate(geos, where):
    out = []
    for label, g in geos:
        n = 0
        for f in g.F:
            p = [Vector(g.V[i]) for i in f]
            a = sum(((q - p[0]).cross(r - p[0]).length for q, r in zip(p[1:], p[2:])), 0.0) / 2
            if a < 1e-7:
                n += 1
        if n:
            out.append(f'{where}: {label}: {n} faces')
    return out


def uv_density(geos, where):
    out = defaultdict(int)
    for label, g in geos:
        k = 0
        for f, m in zip(g.F, g.M):
            uv = g.UV[k:k + len(f)]
            k += len(f)
            mat = bd.tex.COLOURS[m][0]
            tile = bd.tex.MATS[mat[3:]][0]
            if mat in FIT or not isinstance(tile, tuple):
                continue
            p = [Vector(g.V[i]) for i in f]
            # the longest pair of edges at a corner gives the map uv -> metres
            best = None
            for i in range(len(p)):
                a, b = p[i - 1] - p[i], p[(i + 1) % len(p)] - p[i]
                s = a.cross(b).length
                if best is None or s > best[0]:
                    best = (s, i, a, b)
            s, i, a, b = best
            if s < 1e-5:
                continue
            e = (np.subtract(uv[i - 1], uv[i]) * tile, np.subtract(uv[(i + 1) % len(p)], uv[i]) * tile)
            x = a.normalized()
            y = (b - x * b.dot(x)).normalized()
            M = np.array([[a.dot(x), b.dot(x)], [a.dot(y), b.dot(y)]])
            sv = np.linalg.svd(np.array(e).T @ np.linalg.inv(M), compute_uv=False)
            if sv[1] < 0.5 or sv[0] > 2.0 or sv[0] / max(sv[1], 1e-9) > 1.5:
                out[(label, mat, round(float(sv[0]), 1), round(float(sv[1]), 1))] += 1
    return [f'{where}: {a} {m}: {n} faces, scale {s0} x {s1}' for (a, m, s0, s1), n in out.items()]


def bvh(gs, tris=None):
    V, F = [], []
    for g in gs:
        b = len(V)
        V += [Vector(p) for p in g.V]
        F += [[b + i for i in f] for f in g.F]
    return BVHTree.FromPolygons(V, F) if F else None


def sphere(n):
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        r, a = math.sqrt(1 - z * z), i * 2.399963
        yield Vector((r * math.cos(a), r * math.sin(a), z))


def leaves_of(o, h):
    """The door leaves of the house `o` as wide quads in the frame of `h`."""
    out = bd.DGeo()
    for d in o.doors:
        w, ht = d['w'], d['h']
        c, s = math.cos(d['yaw']), math.sin(d['yaw'])
        x0, y0, z0 = d['at']
        pts = [(x0 + a * w * c, y0 + b * ht, z0 - a * w * s) for a, b in ((-0.2, -0.05), (1.2, -0.05), (1.2, 1.05), (-0.2, 1.05))]
        out.poly([local(h, p) for p in pts], 'dt_ex_trim')
    for q in getattr(o, 'holes', None) or ():               # the open side of a loggia
        if q.get('type') == 'loggia':
            sd = bd.Side(q['side'], o.rect)
            out.poly([local(h, o.world(sd.P(a, 0.1, y))) for a, y in ((q['a0'] - 0.02, q['y0'] - 0.02), (q['a1'] + 0.02, q['y0'] - 0.02), (q['a1'] + 0.02, q['y1'] + 0.02), (q['a0'] - 0.02, q['y1'] + 0.02))], 'dt_ex_trim')
    return out


def local(h, p):
    x, y, z = p[0] - h.O[0], p[1] - h.y0, p[2] - h.O[1]
    return (x * h.U[0] + z * h.U[1], x * h.Vd[0] + z * h.Vd[1], y)


def gaps(h):
    """Rays from the middle of each room: they must meet the chunk or a pane or a door, and never the back of the outer
    shell first. The outer shell alone (with panes and leaves) must hold all rays from the middle of each storey."""
    out = []
    if h.spec.get('hidden') or h.spec.get('open'):          # a part of another house, a roof on posts: no walls
        return out
    leaves = leaves_of(h, h)
    # what a touching house took from the shell, its own walls must close
    beside, row = [], list(h.next)
    for o in row:                       # and the next house of the row closes what it took from that one
        row += [q for q in o.next if q is not h and q not in row]
    for o in row:
        beside.append(leaves_of(o, h))
        for g in (o.geo['solid'], o.geo['deco'], o.geo['glass'], *(c['solid'] for c in o.chunks.values())):
            m = bd.DGeo()
            m.V, m.F = [local(h, o.world(v)) for v in g.V], g.F
            beside.append(m)
    shell = bvh([h.geo['solid'], h.geo['deco'], h.geo['glass'], leaves, *beside])
    floor = bd.DGeo()
    far = 80 if h.next else 1           # under a closed neighbour there is no floor: the ground
    floor.poly([(u, v, bd.PLINTH_TOP - 0.02) for u, v in ((-far, -far), (h.L + far, -far), (h.L + far, h.W + far), (-far, h.W + far))], 'dt_ex_trim')
    base = bvh([floor])
    # from the middle of each storey; in each extension, wing or bay also from beside its corners
    eyes = [(f'shell open from storey {s}', Vector((h.L * u, h.W / 2, s * h.sh + 1.3)), 1500, base) for s in range(h.storeys) for u in (0.3, 0.7)]
    for i, ((u0, v0, u1, v1), roof) in enumerate(h.bodies[1:]):
        a, b = min(0.3, (u1 - u0) / 3), min(0.3, (v1 - v0) / 3)
        under = bd.DGeo()               # its ground, to the foot of its walls
        under.poly([(p, q, 0.0) for p, q in ((u0 - 0.1, v0 - 0.1), (u1 + 0.1, v0 - 0.1), (u1 + 0.1, v1 + 0.1), (u0 - 0.1, v1 + 0.1))], 'dt_ex_trim')
        under = bvh([under])
        for u, v in (((u0 + u1) / 2, (v0 + v1) / 2), (u0 + a, v0 + b), (u1 - a, v0 + b), (u1 - a, v1 - b), (u0 + a, v1 - b)):
            z = next((z for z in (1.2, 0.9, 0.6) if all(n[0] * u + n[1] * v + n[2] * (z + 0.3) < c for n, c in roof)), None)
            if z is not None:
                eyes.append((f'extension {i} open', Vector((u, v, z)), 700, under))
    for what, o, rays, low in eyes:
        for v in sphere(rays):
            out_ = lambda w: shell.ray_cast(o, w, 200)[0] is None and base.ray_cast(o, w, 200)[0] is None and low.ray_cast(o, w, 200)[0] is None
            # a ray through the common edge of two faces can miss both: a gap also lets its neighbours out
            # (2 to 10 mm: where two houses touch, planes up to 4 mm apart are one)
            eps = 1.5e-3 if h.next else 2e-4
            if out_(v) and all(out_(v + v.orthogonal() * a * eps + v.cross(v.orthogonal()) * b * eps) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                e = o + v * (h.L + h.W)
                out.append(f'house {h.bid}: {what} toward {[round(q, 2) for q in v]}, seen from {[round(q, 1) for q in o]}')
                break
    if not h.plan:
        return out
    inner = [g for c in h.chunks.values() for g in (c['solid'], c['deco'])]
    room = bvh(inner + beside)
    opening = bvh([h.geo['glass'], h.geo['deco'], leaves])
    solid = h.geo['solid']
    reveal = bd.DGeo()
    for f, m, a in zip(solid.F, solid.M, solid.A):
        if h.arched:            # the reveals of the two ends; the sheet and the base must not hide a gap of the hall
            ax, X = (0, h.L) if h.axis_u else (1, h.W)
            if not (all(solid.V[i][ax] < h.t + 0.01 for i in f) or all(solid.V[i][ax] > X - h.t - 0.01 for i in f)):
                continue
        if not any(all(abs(solid.V[i][q] - line) < 0.004 for i in f) for q, line in ((0, 0.0), (0, h.L), (1, 0.0), (1, h.W))):      # not the outer face of a wall
            reveal.poly([solid.V[i] for i in f], m)
    rev = bvh([reveal])
    for i, q in enumerate(h.rooms):
        if q['c'] < 0:
            continue
        u, v, y = q['lamp']
        bad = 0
        for z in (y - 0.4, y - 1.5):
            o = Vector((u, v, z))
            for d in sphere(1200):
                hit = [t.ray_cast(o, d, 100)[3] for t in (room, opening, rev) if t]
                if all(t is None for t in hit):
                    # a ray through the common edge of two faces can miss both: a gap also lets its neighbours out
                    bad += all(t is None for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) for t in
                               [t.ray_cast(o, d + d.orthogonal() * a * 2e-4 + d.cross(d.orthogonal()) * b * 2e-4, 100)[3] for t in (room, opening, rev) if t])
        if bad:
            out.append(f'house {h.bid}: room {i} {q["name"]}: {bad} rays of 2400 leave it')
    return out


def normals(h):
    """The outer walls look outward: from 0.4 m before each wall face the face is seen from its front."""
    n = 0
    g = h.geo['solid']
    for f in g.F:
        p = [g.V[i] for i in f]
        nn = bd.k16.newell(p)
        c = [sum(q[a] for q in p) / len(p) for a in range(3)]
        for ax, line, want in ((0, 0.0, -1), (0, h.L, 1), (1, 0.0, -1), (1, h.W, 1)):
            if not 0.0 < c[1 - ax] < (h.W if ax == 0 else h.L):         # beside the corner: the back of a step, no wall
                continue
            if abs(nn[ax]) > 0.99 and all(abs(q[ax] - line) < 1e-4 for q in p) and nn[ax] * want < 0:
                n += 1
    return ([f'house {h.bid}: {n} faces of the outer walls look inside'] if n else []) + (vault(h) if h.arched else [])


def vault(h):
    """The arch: the outer sheet looks out, the inner sheet into the hall, and there are 5 to 15 cm between them everywhere."""
    out = []
    ax, mid = (1, h.W / 2) if h.axis_u else (0, h.L / 2)
    skins = []
    for g, sign in ((h.geo['solid'], 1), *((c['solid'], -1) for c in h.chunks.values())):
        s, n = bd.DGeo(), 0
        for f, m in zip(g.F, g.M):
            if f[0] not in g.N:
                continue                # only the sheets are smooth
            p = [g.V[i] for i in f]
            c = [sum(q[a] for q in p) / len(p) for a in range(3)]
            nn = bd.k16.newell(p)
            n += (nn[ax] * (c[ax] - mid) + nn[2] * (c[2] - bd.arch.BASE_H)) * sign <= 0
            s.poly(p, m)
        skins.append(bvh([s]))
        if n:
            out.append(f'house {h.bid}: {n} faces of the {"outer" if sign > 0 else "inner"} sheet look the wrong way')
    if len(skins) == 2:
        X = h.X
        bad = 0
        for i in range(1, 40):
            for j in range(1, 60):
                x, t = h.t + (X - 2 * h.t) * i / 40, math.pi * j / 60
                o = Vector(h._q(x, h.S / 2, bd.arch.BASE_H + 0.01))
                d = Vector(h._q(0, math.cos(t), math.sin(t)))
                a, b = skins[1].ray_cast(o, d, 100), skins[0].ray_cast(o, d, 100)
                bad += a[0] is None or b[0] is None or not 0.04 < b[3] - a[3] < 0.2
        if bad:
            out.append(f'house {h.bid}: the two sheets of the vault are open or too near at {bad} of 2301 places')
    return out


def doors(h):
    """The sweep of each inner leaf against the hulls of the furniture and the walls of its chunk."""
    out = []
    for i, d in enumerate(h.doors):
        if d['ext']:
            continue
        g = h.chunks.get(d['c'])
        if not g:
            continue
        cols = bvh([g['col']])
        walls = bvh([g['solid']])
        for step in range(1, 13):
            a = d['open'] * step / 12
            th = d['yaw'] + a
            c, s = math.cos(th), math.sin(th)
            x, y, z = d['at']
            for r in (0.12, 0.5, 0.97):
                for up in (0.12, 0.6, 1.2, 1.85):
                    px, pz = x + c * d['w'] * r, z - s * d['w'] * r
                    dx, dz = px - h.O[0], pz - h.O[1]
                    p = Vector((dx * h.U[0] + dz * h.U[1], dx * h.Vd[0] + dz * h.Vd[1], y + up - h.y0))
                    for t, what in ((cols, 'furniture'), (walls, 'a wall')):
                        if t is None:
                            continue
                        near = t.find_nearest(p, d['t'] / 2 - 0.001)
                        if near[0] is not None and not (what == 'a wall' and (r < 0.2 or step < 3)):
                            out.append(f'house {h.bid}: door {i} ({d["style"]}, rooms {d["rooms"]}) meets {what} at {round(math.degrees(a))} deg, u {p.x:.2f}, v {p.y:.2f}, height {up}')
                            break
                    else:
                        continue
                    break
                else:
                    continue
                break
            else:
                continue
            break
    return out


def rooms(h):
    out = [f'house {h.bid}: {n}' for n in h.notes if 'dropped' not in n and 'annex' not in n]
    if not h.plan:
        return out
    F = bd.k16.FURN
    # a door or a window that the wall of its room does not know: the room is shut there, no ray leaves it
    for f in h.plan.floors:
        for what, r, side, a in [('door', d.room_a, d.side, sum(d.span) / 2) for d in f.doors if d.kind == 'outer'] + [('window', w.room, w.side, (w.a0 + w.a1) / 2) for w in f.windows]:
            q = h.rooms[h.rid[(f.level, r)]]
            if not any(s[0] < a < s[1] for s in q['sides'][side][1]):
                out.append(f'house {h.bid}: room {q["name"]} has a wall behind its {what} on {side} at {a:.1f}')
    for i, q in enumerate(h.rooms):
        if q['c'] < 0:
            continue
        if not q.get('lamp'):
            out.append(f'house {h.bid}: room {i} {q["name"]} has no lamp')
        if q.get('sw') and any(p.get('sw') and math.dist(p['sw'][0], q['sw'][0]) < 0.12 and p['sw'][1] == q['sw'][1] for p in h.rooms[:i]):
            out.append(f'house {h.bid}: the switch of room {i} {q["name"]} lies on another one')
        if not q.get('sw'):
            out.append(f'house {h.bid}: room {i} {q["name"]} has no switch')
        R = q['furn']
        for e in q.get('pieces') or []:
            for r, z0, z1 in e.get('ext', []):
                for w in R.windows:
                    s = F._strip(w['axis'], w['sign'], w['line'], w['lo'] + 0.02, w['hi'] - 0.02, 0.5)
                    if F._overlap(s, r) and z1 > w['sill'] + 0.35 and w['sill'] > 0.3:
                        out.append(f'house {h.bid}: room {i} {q["name"]}: {e["piece"]} before a window')
    return out


def outside(i, j, ground, houses):
    """Houses against houses, roads and street parts; props on the ground."""
    out = []
    from geo import inside
    rings = [(h.bid, r) for h in houses for r in h.outline()]
    drop, glass = {h.bid for h in houses}, bd.greenhouses() | bd.GONE
    for b in bd.TOWN['buildings']:
        if b['id'] not in drop and b['id'] not in glass and b.get('rect') and bd.tile_of(b) in {(i + a, j + c) for a in (-1, 0, 1) for c in (-1, 0, 1)}:
            rings.append((b['id'], b['pts']))
    pts = lambda r: [(a[0] + (b[0] - a[0]) * t / 8, a[1] + (b[1] - a[1]) * t / 8) for a, b in zip(r, r[1:] + r[:1]) for t in range(8)]
    for a in range(len(rings)):
        for b in range(a + 1, len(rings)):
            if rings[a][0] == rings[b][0] or not (rings[a][0] in drop or rings[b][0] in drop):
                continue
            ra, rb = rings[a][1], rings[b][1]
            ca, cb = [sum(p[q] for p in ra) / len(ra) for q in (0, 1)], [sum(p[q] for p in rb) / len(rb) for q in (0, 1)]
            if math.dist(ca, cb) > 90:
                continue
            # the walls may move 0.35 m against the cadastre; outlines that meet in the cadastre stay as they are there
            deep = [p for p in pts(ra) if inside(rb, *p) and min_dist(rb, p) > 0.35] + [p for p in pts(rb) if inside(ra, *p) and min_dist(ra, p) > 0.35]
            oa, ob = [bd.TOWN['buildings'][rings[q][0]]['pts'] for q in (a, b)]
            if deep and not any(inside(ob, *p) for p in pts(oa)) and not any(inside(oa, *p) for p in pts(ob)):
                out.append(f'house {rings[a][0]} meets house {rings[b][0]} at {[round(v, 1) for v in deep[0]]}')
    for m in ground.data['meshes']:
        if 'asphalt' not in m['material']:
            continue
        P = np.array(m['pos']).reshape(-1, 3)[np.array(m['idx']).reshape(-1, 3)].mean(1)
        for h in houses:
            for r in h.outline():
                x0, z0, x1, z1 = min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r)
                q = P[(P[:, 0] > x0) & (P[:, 0] < x1) & (P[:, 2] > z0) & (P[:, 2] < z1)]
                own = h.b['pts']            # asphalt under the outline of the cadastre is a yard: the floor hides it
                n = sum(inside(r, p[0], p[2]) and not inside(own, p[0], p[2]) and min_dist(own, (p[0], p[2])) > 0.35 for p in q)
                if n:
                    out.append(f'house {h.bid} stands on the asphalt ({n} triangles)')
    for h in houses:
        for name, rows in h.inst.items():
            for x, y, z, *_ in rows:
                g = h.g(x, z)
                if g is not None and abs(g - y) > 0.05:
                    out.append(f'house {h.bid}: {name} is {y - g:+.2f} m from the ground')
        low = h.low + h.y0              # before another house took its part
        if low > h.gmin - 0.3:
            out.append(f'house {h.bid}: its plinth ends {low - h.gmin:+.2f} m from the ground')
        for v in h.rooms:
            if v.get('y') == 0:
                q = v['room']
                for u in np.linspace(q.u0, q.u1, 5):
                    for w in np.linspace(q.v0, q.v1, 5):
                        if h.ground_at(u, w) > -0.05:
                            out.append(f'house {h.bid}: the ground comes through the floor of {v["name"]} at {u:.1f}, {w:.1f}')
    return sorted(set(out))


def edges(R, F):
    """The edge of the new road surface against the edge of the base road: where the base has a sidewalk, ballast or the grass
    behind a curb, the new ground must have the same; where it has a hard road, no strip of another ground. (That the new
    ground does not bury the curbs of the base: `check` of detail_street.py.)"""
    import detail_street as ds
    G, step = R.G, 0.1
    kind = {ds.ASPHALT: 1, ds.DIRT: 1, 'k16_lake_gravel': 1, ds.GRASS: 2, 'crest': 1, 'rim': 1, 'pit': 1}
    code = lambda mats: np.array([kind.get(m, 1 if m.startswith(ds.RD) else 3) for m in mats])
    new, base, out = code(F.mat), code(G.mat), []
    loose = {ds.RD + q for q in ('gravel', 'dirt', 'mud')}
    for reg in sorted(set(R.comp[R.cut & (R.tag == -1)].tolist())):
        ts = np.nonzero(R.cut & (R.comp == reg))[0]
        # points in the middle of a grid of 10 cm: a wrong strip wider than 5 cm shows
        rows = []
        for t in ts:
            q = G.V[G.T[t]][:, [0, 2]]
            lo, hi = np.floor(q.min(0) / step).astype(int), np.ceil(q.max(0) / step).astype(int)
            X, Z = np.meshgrid(np.arange(lo[0], hi[0]) + 0.5, np.arange(lo[1], hi[1]) + 0.5)
            P = np.stack([X.ravel(), Z.ravel()], 1) * step
            e = [(q[(k + 1) % 3, 0] - q[k, 0]) * (P[:, 1] - q[k, 1]) - (q[(k + 1) % 3, 1] - q[k, 1]) * (P[:, 0] - q[k, 0]) for k in range(3)]
            P = P[(np.min(e, 0) > 0) | (np.max(e, 0) < 0)]
            rows.append(np.column_stack([P, np.full(len(P), t)]))
        P = np.concatenate(rows)
        t, P = P[:, 2].astype(int), P[:, :2]
        f, _ = F.locate(P[:, 0], P[:, 1])
        ok = f >= 0
        P, t, f = P[ok], t[ok], f[ok]
        a, b = base[t], new[f]
        bad = np.where(a == 3, F.mat[f] != G.mat[t], a != b)
        near = np.nonzero(bad & (a != 3) & (b != 3))[0]                  # the grass and a road of loose ground: a soft border on purpose
        for k in near.tolist():
            p = P[k]
            around = F.near(p[0] - 1.0, p[1] - 1.0, p[0] + 1.0, p[1] + 1.0)
            bad[k] = not loose & set(F.mat[around].tolist())
        k = np.nonzero(bad)[0]
        for dx, dz in ((0.05, 0), (-0.05, 0), (0, 0.05), (0, -0.05)):      # the first 5 cm at a border: the slivers of the new mesh
            q, _ = G.locate(P[k, 0] + dx, P[k, 1] + dz)
            m = (q >= 0) & (base[np.maximum(q, 0)] == a[k])
            bad[k[~m]] = False
            k = k[m]
        # the base has needles that lie over each other: a few points here and there are no strip, 0.05 m2 within 5 m are
        cell = [(c, n) for c, n in Counter(map(tuple, np.floor(P[bad] / 5).astype(int).tolist())).most_common() if n * step * step > 0.05]
        if cell:
            pair = Counter(f'{x} on {y}' for x, y in zip(F.mat[f[bad]], G.mat[t[bad]])).most_common(1)[0][0]
            out.append(f'the edge of a road is not the edge of the base: {sum(n for _, n in cell) * step * step:.2f} m2 in {len(cell)} places ({pair}), most near {[(5 * c[0] + 2, 5 * c[1] + 2) for c, _ in cell[:3]]}')
    return out


def curbs(R, meshes, base):
    """No curb is missing where nobody crosses (the parts of the base and the new ones together leave no such gap), no two
    parts lie in each other, all faces of the new ones look out."""
    import detail_street as ds
    out, parts = [], [np.array(c).reshape(2, 3) for c in base]
    n = len(parts)
    for name, _, v, f, *_ in meshes:
        if not name.startswith('solid__curb_'):
            continue
        V = np.array(v)
        tops, turned = 0, 0
        for q in f:
            a, b, c, d = V[list(q)]
            u = np.cross(b - a, c - a)
            tops += u[1] > 0.7 * np.linalg.norm(u)
            turned += u[1] < -0.3 * np.linalg.norm(u)
            if u[1] > 0.7 * np.linalg.norm(u):
                parts.append(np.array([(a + d) / 2, (b + c) / 2]))
        if turned or not tops:
            out.append(f'{name}: {turned} faces look down, {tops} look up')
    rows = ds.curb_gaps(R, parts)
    out += [f'road {w.id}: no curb for {b - a:.1f} m at {[round(float(v), 1) for v in w.at((a + b) / 2, side * w.half)[:2]]}, nobody crosses there' for w, side, a, b, *_ in rows]
    P = np.array(parts).reshape(-1, 2, 3)
    for k in range(n, len(P)):
        a, b = P[k][:, [0, 2]]
        ln = np.linalg.norm(b - a)
        s = ((P[:, :, [0, 2]] - a) @ (b - a)) / ln
        off = np.abs((P[:, :, [0, 2]] - a) @ np.array([-(b - a)[1], (b - a)[0]]) / ln)
        deep = np.minimum(s.max(1), ln) - np.maximum(s.min(1), 0)
        bad = np.nonzero((deep > 0.005) & (off.max(1) < 0.14))[0]
        if len(bad[bad != k]):
            out.append(f'a new curb lies {deep[bad[bad != k]].max():.3f} m in another one at {a.round(1).tolist()}')
    return out


def locked(i, j, ground, houses, meshes, ex, yards):
    """The outside doors of the houses one can enter that nobody reaches on foot from the road (`no_way` of detail_yard.py)."""
    import detail_yard
    from geo import inside
    doors = []
    for h in houses:
        for d in h.doors if h.enter else ():
            if not d['ext']:
                continue
            c, s = math.cos(d['yaw']), math.sin(d['yaw'])
            x, z = d['at'][0] + c * d['w'] / 2, d['at'][2] - s * d['w'] / 2
            out = [sg for sg in (1, -1) if not any(inside(r, x + sg * s * 0.4, z + sg * c * 0.4) for r in h.closed())]
            if out:
                doors.append((h.bid, x, d['at'][1], z, out[0] * s, out[0] * c, h.g))
    steps = []
    for h in houses:
        g = h.geo['solid']
        for q in h.porch if h.enter else ():
            for f in g.F:
                V = [g.V[k] for k in f]
                if all(q[0] - 0.05 < p[0] < q[1] + 0.05 and q[2] - 0.05 < p[1] < q[3] + 0.05 and -3 < p[2] < 0.3 for p in V) and bd.k16.newell(V)[2] > 0.7 * float(np.linalg.norm(bd.k16.newell(V))):          # also the slope before a gate
                    steps.append(([h.world(p) for p in V], h.g))
    # the side of a flight that touches the next one is no edge
    rails = []
    for h in houses:
        for a, b in h.rails if h.enter else ():
            m = [(a[k] + b[k]) / 2 for k in (0, 1)]
            if sum(q[0] - 0.12 < m[0] < q[1] + 0.12 and q[2] - 0.12 < m[1] < q[3] + 0.12 for q in h.porch) < 2:
                rails.append((h.world((*a, 0))[::2], h.world((*b, 0))[::2]))
    own = {h.bid for h in houses} | bd.greenhouses() | bd.GONE
    rings = [r for h in houses for r in h.closed()] + [b['pts'] for b in bd.TOWN['buildings'] if b['id'] not in own and b.get('rect') and max(abs(i - bd.tile_of(b)[0]), abs(j - bd.tile_of(b)[1])) < 2]
    gone = ex.get('clear') or []
    base = [(t[1], t[3]) for t in ground.data.get('trees') or [] if not any(c[0] < t[1] < c[2] and c[1] < t[3] < c[3] for c in gone)]
    return detail_yard.no_way(yards, doors, rings, meshes, base + [(t[1], t[3]) for t in ex.get('trees') or []], steps,
                              rails, [r for h in houses if h.enter for r in h.flight_rings()])


def ways(i, j, ground, houses):
    """Only the ways to the doors: the street without its surfaces."""
    meshes, rep = [], dict(only='ways')
    ex = bd.street_of(i, j, ground, houses, lambda name, mat, v, f, uv, c, keep=1, normals=None: meshes.append((name, mat, v, f, uv, c, normals)), rep)
    return [f'house {b}: no way from the road to the door at [{x}, {z}]' for b, x, z in locked(i, j, ground, houses, meshes, ex, rep['yards'])] if ex else []


def street(i, j, ground, houses):
    """The checks of detail_street.py on the street that the build makes, and its meshes against the houses."""
    import detail_street
    meshes, rep = [], {}
    ex = bd.street_of(i, j, ground, houses, lambda name, mat, v, f, uv, c, keep=1, normals=None: meshes.append((name, mat, v, f, uv, c, normals)), rep)
    if not meshes:
        return []
    whole = rep.get('whole', [])                # the street before detail_typical.spared() took the basements out of it
    whole += [m for m in meshes if '_dig_' not in m[0] and m[0] not in {w[0] for w in whole}]
    out = [f'tile {i} {j}: {e}' for e in detail_street.check((i, j), ground.data, bd.keep_clear(i, j, houses), whole, ex, rep) + edges(rep['R'], rep['F']) + (curbs(rep['R'], meshes, ground.data.get('curbs') or []) if not rep['R'].pave else [])]
    # a NaN in the extras: the browser does not read the file, the whole tile stays without its detail
    for what, rows in [('trees', ex.get('trees') or []), ('clear', ex.get('clear') or []), *(ex.get('inst') or {}).items()]:
        n = sum(any(isinstance(v, float) and not math.isfinite(v) for v in r) for r in rows)
        if n:
            out.append(f'tile {i} {j}: {n} rows of {what} without a height (NaN): no ground there')
    for name, _, v, *_ in meshes:
        if not np.isfinite(np.asarray(v, np.float64)).all():
            out.append(f'tile {i} {j}: NaN in the mesh {name}')
    out += [f'house {b}: no way from the road to the door at [{x}, {z}]' for b, x, z in locked(i, j, ground, houses, meshes, ex, rep['yards'])]
    x0, z0, _, _ = ground.rect
    near = [r for h in houses for r in h.outline()]
    box = [(min(p[0] for p in r) - 2, min(p[1] for p in r) - 2, max(p[0] for p in r) + 2, max(p[1] for p in r) + 2) for r in near]
    G = []
    for name, mat, v, f, *_ in meshes:
        if name.startswith('col__') or mat == 'k16_dt_decal':       # not drawn; decals lie on the ground (polygon offset)
            continue
        g = SimpleNamespace(V=[(p[0] - x0, -(p[2] - z0), p[1]) for p in v], F=[], M=[])
        for q in f:
            c = v[q[0]]
            if any(b[0] < c[0] < b[2] and b[1] < c[2] < b[3] for b in box) or not name.startswith(('solid__rd_', 'deco__dec')) or name.endswith('_soil'):
                g.F.append(q)
                g.M.append(mat)
        G.append((name, g))
    for h in houses:
        for n in ('solid', 'deco'):
            s = h.geo[n]
            G.append((f'house {h.bid}', SimpleNamespace(V=[(p[0] - x0, -(p[2] - z0), p[1]) for p in map(h.world, s.V)], F=s.F, M=s.M)))
    return out + [e for e in coplanar(G, f'tile {i} {j}') if not e.split(': ', 1)[1].startswith('house') or '| house' not in e]


def min_dist(ring, p):
    return min(bd.seg_dist(p[0], p[1], *a, *b)[0] for a, b in zip(ring, ring[1:] + ring[:1]))


def main():
    argv, only = sys.argv[sys.argv.index('--') + 1:], None
    if '--only' in argv:                # houses | street: one half of the checks; ways: only the ways from the road to the doors
        k = argv.index('--only')
        only = argv[k + 1]
        del argv[k:k + 2]
        if only not in ('houses', 'street', 'ways'):
            sys.exit('--only houses, --only street or --only ways')
    opt = bd.parse_args(argv)
    faults = defaultdict(list)
    for i, j in opt.tiles:
        ground, houses = bd.build_houses(i, j, opt.houses)
        if only == 'ways':
            rows = ways(i, j, ground, houses)
            n = [sum(q['ext'] for q in h.doors) for h in houses if h.enter]
            print(f'ways {i},{j}: {len(n)} houses, {sum(n)} doors, {len(rows)} without a way', flush=True)
            faults['street'] += rows
            continue
        for h in houses if only != 'street' else ():
            w = f'house {h.bid}'
            ext = [(n, g) for n, g in h.geo.items() if n != 'col']
            sets = [(w, ext)] + [(f'{w} chunk {c}', [(n, g[n]) for n in ('solid', 'deco')]) for c, g in h.chunks.items()]
            for where, geos in sets:
                faults['coplanar'] += coplanar(geos, where)
                faults['degenerate'] += degenerate(geos, where)
                faults['uv'] += uv_density(geos, where)
            # the chunk against the outer shell (seen together) and against the chunks beside it
            allg = [(f'outside {n}', g) for n, g in ext] + [(f'chunk {c} {n}', g[n]) for c, g in h.chunks.items() for n in ('solid', 'deco')]
            faults['coplanar'] += [x for x in coplanar(allg, f'{w} all') if x.count('chunk') + x.count('outside') == 2 and len({p.split()[0] + p.split()[1] for p in x.split(': ', 1)[1].split(' | ')}) == 2]
            faults['doors'] += doors(h)
            for q in getattr(h, 'wings', None) or [h]:             # detail_kita.py: a house of several rectangles
                faults['normals'] += normals(q)
                faults['gaps'] += gaps(q)
                faults['rooms'] += rooms(q)
            h.peers = houses
            faults['touching'] += touching(h)
        if only != 'street':
            faults['outside'] += outside(i, j, ground, houses)
        if only != 'houses':
            faults['street'] += street(i, j, ground, houses)
    n = 0
    for name in ('coplanar', 'touching', 'degenerate', 'normals', 'gaps', 'uv', 'outside', 'street', 'doors', 'rooms'):
        rows = faults[name]
        n += len(rows)
        print(f'{name}: {rows if not rows else ""}{len(rows) or ""}')
        for r in rows[:60]:
            print('   ', r)
    print(f'check_detail: {n} faults')
    sys.stdout.flush()
    os._exit(1 if n else 0)          # Blender itself always leaves with 0


if __name__ == '__main__':
    main()

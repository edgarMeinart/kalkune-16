"""Pictures of the pull out of a car (Kalkune #186) without Blender: python3 blender/pull_sheet.py <out.png> [m|f] [side|top|front]"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.modules.setdefault('bpy', types.ModuleType('bpy'))
import numpy as np     # noqa: E402

from build_clips import Files     # noqa: E402
from zombies import pulls, quat as Q     # noqa: E402
from zombies.motion import Z     # noqa: E402
from zombies.quick import Camera, box, draw, sheet     # noqa: E402

BONES = [('pelvis', 'spine_03', .15), ('spine_03', 'neck_01', .15), ('neck_01', 'head', .06), ('head', None, .11)] + [
    x for s in 'lr' for x in ((f'upperarm_{s}', f'lowerarm_{s}', .05), (f'lowerarm_{s}', f'hand_{s}', .042), (f'hand_{s}', f'middle_01_{s}', .04), (f'thigh_{s}', f'calf_{s}', .08),
                              (f'calf_{s}', f'foot_{s}', .055), (f'foot_{s}', f'ball_{s}', .045))]


def tube(a, b, r):
    d = b - a
    l = np.linalg.norm(d) + 1e-9
    d = d / l
    u = Q.unit(np.cross(d, (0.3, .5, .8)))
    v = np.cross(d, u)
    P = np.array([p + r * (np.cos(t) * u + np.sin(t) * v) for p in (a, b) for t in np.arange(6) * np.pi / 3])
    F = [(i, (i + 1) % 6, i + 6) for i in range(6)] + [((i + 1) % 6, (i + 1) % 6 + 6, i + 6) for i in range(6)] + [(0, i, i + 1) for i in range(1, 5)] + [(6, i + 7, i + 6) for i in range(1, 5)]
    return P, np.array(F)


def figure(a, f, col):
    H = a.c.heads()[f]
    q = Q.axis(Z, a.a[f])
    H = Q.rot(np.broadcast_to(q, (len(H), 4)), H) + (a.x[f], a.y[f], 0)
    out = []
    for x, y, r in BONES:
        p = H[a.r.idx[x]]
        e = H[a.r.idx[y]] if y else p + Q.rot(q[None], Q.rot(a.c.G[f, a.r.idx[x]][None], np.array([[0, -.03, .16]])))[0]
        out.append((*tube(p, e, r), (.45, .75, 1.0) if x.endswith('_l') and col[0] < .7 else (1, .8, .3) if x.endswith('_l') else col, 1))
    return out


def main(path, who='m', view='side', rig='avg'):
    d = Files(os.path.join(os.path.dirname(pulls.GAME), 'zombies'), rig)
    z = pulls.zombie(d.r, d.clip('Idle1'))
    v = pulls.victim(who, z)
    eye = dict(side=(1.6, 4.0, 1.5), front=(3.6, -2.6, 1.7), top=(.3, .1, 5.0))[view]
    cam = Camera(eye, (-.05, .3, .4), 3.6 if view != 'top' else 3.0, (250, 230))
    x = .8 - pulls.OUT
    car = [(*box((x - .06, -.9, .25), (x, -.35, 1.35)), (.5, .5, .55), 0), (*box((x - .06, .35, .25), (x, .9, 1.35)), (.5, .5, .55), 0), (*box((x - .3, -.9, .1), (x, .9, .27)), (.5, .5, .55), 0)]
    rows, labels = [], []
    for zc, vc, n in (('CarPress', None, 7), ('CarOpen', None, 7), ('CarDrag', 'SeatDragged', 9), ('GroundPin', 'GroundGuard', 7), ('KnockedBack', 'KickFree', 9), (None, 'GroundRise', 7)):
        T = pulls.T[zc or vc]
        pics = []
        for t in np.linspace(0, T, n):
            things = list(car) + [(np.array([(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)], float), np.array([(0, 1, 2), (0, 2, 3)]), (.45, .5, .4), 1)]
            f = int(round(t * 30))
            if zc:
                things += figure(z[zc], f, (.75, .35, .3))
            if vc:
                things += figure(v[vc], f, (.3, .45, .7))
            pics.append(draw(cam, things))
        while len(pics) < 9:
            pics.append(np.full_like(pics[0], 255))
        rows.append(pics)
        labels.append(f'{zc or ""} {vc or ""} {T} s')
        if zc in ('CarDrag', 'GroundPin') :
            i = np.linspace(0, v[vc].c.n - 1, z[zc].c.n).round().astype(int)
            for s in 'lr':
                goal = (v[vc].out(f'upperarm_{s}') * .7 + v[vc].out(f'lowerarm_{s}') * .3) if zc == 'CarDrag' else v[vc].out(f'upperarm_{s}')
                e = np.linalg.norm(z[zc].out(f'hand_{s}') - goal[i], axis=1)
                print(zc, s, 'hand to the arm of the victim, m:', np.round(e[::5], 2))
    sheet(rows, path, labels)


if __name__ == '__main__':
    main(*sys.argv[1:])

"""The marks of age on a face, a neck and hands: the same fields bend the fine mesh and paint the relief (numpy only)."""
import numpy as np

from zombies import noise as N


def lines(L):
    """Folds of the face in metres from the middle between the eyes, |x| and z: (points, half width, depth, how dark)."""
    n, m = L['nose'], L['lips']         # the heights of the nose tip and of the lips under the eyes
    mid = (n + m) / 2
    out = [
        ([(.0125, n + .009), (.0190, n - .002), (.0245, mid), (.0290, m + .002), (.0295, m - .009)], .0022, .0024, .50),
        ([(.0245, m - .001), (.0268, m - .012), (.0262, m - .024), (.0225, m - .034)], .0018, .0016, .42),
        ([(.0150, -.011), (.0215, -.0205), (.0310, -.0235), (.0405, -.0195), (.0470, -.0110)], .0015, .0012, .45),
        ([(.0140, -.017), (.0215, -.0275), (.0320, -.0310), (.0425, -.0270)], .0013, .0008, .28),
        ([(.0465, .0020), (.0540, .0090), (.0610, .0135)], .0010, .0010, .34),
        ([(.0470, -.0005), (.0560, .0010), (.0640, .0030)], .0010, .0011, .36),
        ([(.0465, -.0035), (.0550, -.0070), (.0620, -.0090)], .0010, .0010, .34),
        ([(.0450, -.0065), (.0520, -.0130), (.0570, -.0190)], .0010, .0008, .28),
        ([(.0065, .0100), (.0072, .0180), (.0055, .0300)], .0013, .0013, .22),
        ([(.0020, .0130), (.0024, .0220)], .0010, .0006, .12),
        ([(.0410, -.0300), (.0475, m * .85), (.0455, m - .010), (.0395, m - .022)], .0014, .0009, .24),
        ([(.0500, -.0330), (.0565, m * .9), (.0530, m - .012)], .0013, .0007, .20),
        ([(.0000, m - .0165), (.0090, m - .0170), (.0165, m - .0215)], .0020, .0012, .26),
    ]
    for i, z in enumerate((.0395, .0475, .0560, .0645, .0725)):
        w = (.036, .043, .044, .040, .030)[i]
        out.append(([(0, z - .0020), (w * .35, z + .0012), (w * .7, z + .0018), (w, z - .0025)], .0012, (.0009, .0012, .0012, .0010, .0007)[i], .30))
    out += [([(0, .0030), (.0060, .0035), (.0095, .0060)], .0010, .0007, .26), ([(0, -.0025), (.0060, -.0020), (.0090, .0005)], .0009, .0005, .2)]
    return out


def dist(x, z, pts):
    """Distance to a chain of segments, and the place along it 0 .. 1."""
    best, at = np.full(len(x), 9.0, np.float32), np.zeros(len(x), np.float32)
    n = len(pts) - 1
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        dx, dz = b[0] - a[0], b[1] - a[1]
        t = np.clip(((x - a[0]) * dx + (z - a[1]) * dz) / (dx * dx + dz * dz), 0, 1)
        d = np.hypot(x - a[0] - t * dx, z - a[1] - t * dz)
        k = d < best
        best, at = np.where(k, d, best), np.where(k, (i + t) / n, at)
    return best, at


BLOBS = lambda L: (     # |x|, z, radius x, radius z, height (soft fat that hangs, hollows)
    (.0300, L['nose'] + .002, .0120, .0100, .0026), (.0370, L['lips'] - .020, .0120, .0120, .0042), (.0310, -.0165, .0110, .0050, .0022),
    (.0590, .0240, .0140, .0170, -.0040), (.0500, L['lips'] + .012, .0120, .0150, -.0042), (.0310, .0065, .0060, .0040, .0), (.0400, .0085, .0070, .0040, .0020),
    (.0, L['lips'] + .013, .0110, .0060, -.0012))


def frame(p, L):
    q = p - np.array(L['mid'], np.float32)
    # the two sides of a face differ
    x = np.abs(q[:, 0] + .0009 * np.sin(q[:, 2] * 90 + L['seed']))
    side = np.sign(q[:, 0]) * .0011 * np.sin(q[:, 2] * 140 + 2 * L['seed'])
    front = N.step(.075, .045, q[:, 1]) * (q[:, 2] > -.16) * (q[:, 2] < .11)
    return x, q[:, 2] + side, front, q


def shape(p, L, amount=1.0):
    """Metres along the normal for the fine mesh: hollows, bags, jowls, the deep folds."""
    x, z, f, q = frame(p, L)
    h = np.zeros(len(p))
    for bx, bz, rx, rz, a in BLOBS(L):
        h += a * np.exp(-((x - bx) / rx) ** 2 - ((z - bz) / rz) ** 2)
    for pts, w, d, _ in lines(L):
        if d >= .0011:
            r, t = dist(x, z, pts)
            h -= d * .8 * np.exp(-(r / (w * 1.35)) ** 2) * N.step(0, .15, t) * N.step(1.02, .8, t)
    return h * f * amount


def relief(p, L, amount=1.0):
    """(height in metres, darkness 0 .. 1) of the fine wrinkles for the paint."""
    x, z, f, q = frame(p, L)
    wob = .0011 * N.fbm(p, 60, L['seed'] + 3, 2)
    h, dark = np.zeros(len(p), np.float32), np.zeros(len(p), np.float32)
    for i, (pts, w, d, k) in enumerate(lines(L)):
        r, t = dist(x + wob, z + wob * 1.4, pts)
        e = N.step(-.05, .2, t) * N.step(1.05, .75, t) * (.75 + .5 * N.value(p, 45, L['seed'] + 20 + i))
        h -= d * .55 * np.exp(-(r / (w * .55)) ** 2) * e
        # a dark line and a wide soft shadow: the game shows 2 mm of skin in a texel
        dark = np.maximum(dark, k * np.maximum(1.1 * np.exp(-(r / (w * .62)) ** 2), (.75 if d >= .0011 else .4) * np.exp(-(r / (w * 1.5)) ** 2)) * e)
    m = L['lips']
    # upright lines round the mouth
    ring = np.exp(-(((x) / .026) ** 4)) * (np.exp(-((z - m - .0125) / .0065) ** 2) + .7 * np.exp(-((z - m + .0120) / .0055) ** 2))
    v = np.sin((x * (1 + 6 * (z - m)) + wob * .6) * 2 * np.pi / .0042 + L['seed'])
    v = np.clip(v - .25, 0, 1) * (.6 + .6 * N.value(p, 130, L['seed'] + 9))
    h -= .00055 * v * ring
    dark = np.maximum(dark, .34 * np.clip(v, 0, 1) * ring)
    # a net of fine lines on the cheeks and round the eyes
    g = np.stack([x * 1.0 - z * .55, q[:, 1] * .8, z * .5 + x * .3], 1)
    net = N.ridge(g, (150, 80, 40), L['seed'] + 11, 2) ** 1.5
    net2 = N.ridge(np.stack([x + z * .8, q[:, 1], z - x * .5], 1), (120, 70, 50), L['seed'] + 12, 2) ** 1.5
    area = np.clip(np.exp(-((x - .048) / .018) ** 2) * np.exp(-((z + .025) / .040) ** 2) + .5 * np.exp(-((z - .055) / .03) ** 2) + .5 * np.exp(-((z - m + .02) / .02) ** 2), 0, 1)
    h -= .00028 * np.maximum(net, net2) * area
    dark = np.maximum(dark, .20 * np.maximum(net, net2) * area)
    return h * f * amount, dark * f * min(amount, 1.2)


def neck(p, w, seed):
    """Creases round the neck and two cords under the chin. `w` = 0 .. 1 where the neck is."""
    q = p + .006 * np.stack([N.value(p, 22, seed + s) for s in (1, 2, 3)], 1)
    ph = q[:, 2] / .0145 + 1.2 * q[:, 1] / .05
    c = np.exp(-((ph - np.round(ph)) / .10) ** 2) * (.5 + .5 * N.fbm(p, 25, seed + 4, 2))
    v = N.ridge(p, (120, 40, 14), seed + 5, 2) ** 1.4
    return -(.0009 * np.clip(c, 0, 1) + .0005 * v) * w, np.clip(.34 * np.clip(c, 0, 1) + .2 * v, 0, 1) * w


def hand(p, w, joints, seed):
    """Veins and cords on the back of a hand, folds over the knuckles. `joints` = their places."""
    k = np.zeros(len(p), np.float32)
    for j in joints:
        d = np.linalg.norm(p - np.array(j, np.float32), axis=1)
        k = np.maximum(k, np.exp(-(d / .009) ** 2))
    fold = N.ridge(p, 190, seed + 6, 2) ** 1.5
    vein = N.ridge(p + .004 * np.stack([N.value(p, 60, seed + s) for s in (1, 2, 3)], 1), 34, seed + 7, 1) ** 1.6
    thin = N.ridge(p, 260, seed + 8, 2)
    h = (-.0006 * fold * k + .0011 * vein * (1 - k) - .00018 * thin) * w
    return h, vein * (1 - k) * w, np.clip(.45 * fold * k + .14 * thin, 0, 1) * w

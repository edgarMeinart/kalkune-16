"""The roof of a house in the laser scan: which way its ridge runs, where it lies across the house, how high the eaves are.

    from scan_roof import Scan;  Scan().roof(origin, along, into, length, depth) -> dict or None

The raster `over` of road_rasters.py (0.5 m, decimetres of the highest echo above the ground) lies outside git: without it
there is no answer. A tent (two slopes that meet at the ridge) is fitted to the heights across the house in both directions;
the better one says the direction of the ridge. Trees over the roof and a neighbour at the wall disturb single rows only: the
fit takes the median along the ridge and the sum of the absolute errors.
"""
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OVER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), '.street', 'roads', 'over.bin')
X0, Z0, COLS, ROWS, SIDE, CELL = -4352, -2304, 29, 22, 256, 0.5


def strong(r):
    """A high roof with two slopes one way and next to none the other: no view from the street speaks against it."""
    return bool(r) and r['error'] < 0.25 and r['rise'] > 2 and r['other'] < 0.3 * r['rise']


def clear(r):
    """True when the scan leaves no doubt about two slopes and the direction of their ridge."""
    return strong(r) or bool(r) and r['error'] < 0.15 and r['rise'] > 1 and r['other'] < 0.5 * r['rise']


def facts(r):
    """One line for a prompt."""
    if not r:
        return 'The roof by the scan: unclear.'
    a, b = ('street', 'back') if r['ridge'] == 'along' else ('left', 'right')
    lead = '' if clear(r) else 'Not certain: trees or annexes may disturb it. '
    return f"The roof by the scan: {lead}the ridge runs {r['ridge']}, {r['top']:.1f} m above the ground, at {r['peak']:.2f} of the way from the {a} wall (0) to the {b} wall (1); the eaves are at {r['eaves'][0]:.1f} m ({a}) and {r['eaves'][1]:.1f} m ({b})."


class Scan:
    def __init__(self):
        n = int(SIDE / CELL)
        self.map = np.memmap(OVER, np.uint8, 'r', shape=(ROWS * n, COLS * n)) if os.path.exists(OVER) else None

    def heights(self, o, along, into, length, depth, n=25):
        """The heights over the rectangle: rows from the street to the back, columns from the left to the right end of the facade."""
        a, b = np.meshgrid(np.linspace(0.35, length - 0.35, n), np.linspace(0.35, depth - 0.35, n))
        x, z = o[0] + along[0] * a + into[0] * b, o[1] + along[1] * a + into[1] * b
        i, j = ((z - Z0) / CELL).astype(int), ((x - X0) / CELL).astype(int)
        if self.map is None or i.min() < 0 or j.min() < 0 or i.max() >= self.map.shape[0] or j.max() >= self.map.shape[1]:
            return None
        return self.map[i, j] / 10.0

    @staticmethod
    def tent(p):
        """(error, place of the ridge 0..1, height there, eave at 0, eave at 1) of the best two slopes through the profile p."""
        s, best = np.linspace(0, 1, len(p)), None
        for k in np.linspace(0.2, 0.8, 25):
            left, right = np.clip((k - s) / k, 0, 1), np.clip((s - k) / (1 - k), 0, 1)
            M = np.stack([1 - left - right, left, right], 1)
            w = np.ones(len(p))
            for _ in range(6):                              # least absolute errors
                q = np.linalg.lstsq(M * w[:, None], p * w, rcond=None)[0]
                w = 1 / np.sqrt(np.maximum(np.abs(M @ q - p), 0.08))
            e = float(np.abs(M @ q - p).mean())
            if best is None or e < best[0] - 0.004:
                best = (e, float(k), *map(float, q))
        return best

    def of(self, n, front, length, depth):
        """The roof of the house whose street facade has this normal and this middle (route.street_side)."""
        right = (n[1], -n[0])
        return self.roof((front[0] - right[0] * length / 2, front[1] - right[1] * length / 2), right, (-n[0], -n[1]), length, depth)

    def roof(self, o, along, into, length, depth):
        """{ridge: along|across, peak, top, eaves: (low end, high end), error, other} or None. peak: 0 = at the street or the
        left wall, 1 = at the back or the right wall."""
        h = self.heights(o, along, into, length, depth)
        if h is None or np.median(h) < 1.8:
            return None
        rows = {'along': np.median(h, 1), 'across': np.median(h, 0)}           # across a ridge that runs along the street: from the street to the back
        fit = {k: self.tent(p) for k, p in rows.items()}
        rise = {k: f[2] - max(f[3], f[4]) for k, f in fit.items()}
        k = max(rise, key=lambda q: rise[q] - fit[q][0])
        e, peak, top, a, b = fit[k]
        return dict(ridge=k, peak=round(peak, 2), top=round(top, 1), eaves=(round(a, 1), round(b, 1)), error=round(e, 2), rise=round(rise[k], 1), other=round(rise['across' if k == 'along' else 'along'], 1))

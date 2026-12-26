"""Where a thing beside a road can stand. The photo says that it is there, but its place comes from a ray: it can end in a house."""
import glob, json, math, os

import shapely
from shapely import STRtree

HERE = os.path.dirname(os.path.abspath(__file__))
DETAIL = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'data', 'detail')
FREE, REACH = 0.4, 2.5                          # m: from houses, fences and the carriageway; so far from its first place a thing may go
GUESS, SHORT = 0.30, 4.0                        # so much of its distance can the guess of the reader be wrong, and always so many metres
SLANT = 45, 60                                  # degrees between a sign and the camera: where the place is good, where only the line of sight is
CORNER, FAR = 1.0, 14.0                         # m: on a corner a sign can belong to each arm that is nearly as near


def fences():
    """The borders of the plots where a fence stands, or can stand: only a yard that says `none` clears its border."""
    with open(os.path.join(DETAIL, 'plots.json'), encoding='utf-8') as f:
        lines = json.load(f)['borders']
    said = {}
    for p in glob.glob(os.path.join(DETAIL, 'yards', '*.json')):
        with open(p, encoding='utf-8') as f:
            for q in json.load(f)['fences']:
                said.setdefault(q['id'], set()).add(q['type'])
    return [b['line'] for b in lines if said.get(b['id']) != {'none'}]


def for_traffic(code):
    """True for a sign that the drivers of one direction read (the same test as in detail_pave.py)."""
    return str(code)[:1] in '1235' and str(code)[:3] not in ('535', '536')


class Place:
    def __init__(self, houses, walls, roads, ways):
        """houses, roads: rings or polygons; walls, ways: lines (the fences and the axes of the carriageways)."""
        solid = [h if hasattr(h, 'geom_type') else shapely.Polygon(h) for h in houses if hasattr(h, 'geom_type') or len(h) > 2]
        self.houses = STRtree(solid)
        self.solid = STRtree(solid + [shapely.LineString(w) for w in walls if len(w) > 1])
        self.roads = STRtree([r if hasattr(r, 'geom_type') else shapely.Polygon(r) for r in roads])
        self.ways = STRtree([shapely.LineString(w) for w in ways if len(w) > 1])

    def free(self, x, z, road=True):
        p = shapely.Point(x, z)
        return not len(self.solid.query(p, 'dwithin', distance=FREE)) and not (road and len(self.roads.query(p, 'dwithin', distance=FREE - 0.01)))

    def faces(self, x, z):
        """The directions in which a sign here looks at the drivers who have it at their right hand, one for each arm that is near."""
        p, rows = shapely.Point(x, z), []
        for k in self.ways.query(p, 'dwithin', distance=FAR):
            g = self.ways.geometries[k]
            s = g.project(p)
            a, b = g.interpolate(max(0, s - 0.5)), g.interpolate(min(g.length, s + 0.5))
            n = math.hypot(b.x - a.x, b.y - a.y)
            if n > 1e-6:
                ux, uz = (b.x - a.x) / n, (b.y - a.y) / n
                right = (z - a.y) * ux - (x - a.x) * uz     # x right, z down: right of (ux, uz) is (-uz, ux)
                go = 1 if right > 0 else -1
                rows.append((g.distance(p), math.degrees(math.atan2(-go * ux, -go * uz)) % 360))
        near = min((d for d, _ in rows), default=0)
        return [yaw for d, yaw in rows if d < near + CORNER]

    def legal(self, kind, x, z, yaw, code, road, slant=SLANT[0]):
        """(x, z, yaw) when the thing can stand exactly here, else None."""
        if not self.free(x, z, road):
            return None
        if not (kind == 'sign' and for_traffic(code) and road):
            return x, z, yaw
        off = lambda f: abs((f - yaw + 180) % 360 - 180)
        best = min(self.faces(x, z), key=off, default=None)
        if best is None or off(best) >= slant:
            return None
        return x, z, yaw if off(best) < 20 else round(best, 1) % 360

    def __call__(self, kind, x, z, yaw, code=None, road=True):
        """(x, z, yaw) of the nearest free place within REACH, or None. road=False: it stands on an island."""
        for r in range(int(REACH / 0.25) + 1):
            for k in range(24 if r else 1):
                a = math.radians(k * 15)
                if spot := self.legal(kind, x + r * 0.25 * math.sin(a), z + r * 0.25 * math.cos(a), yaw, code, road):
                    return spot
        return None

    def along(self, eye, kind, x, z, yaw, code=None):
        """The best place about the line of sight of the photo: the reader sees the direction well and guesses the distance. Nearer to
        the first place and to the line is better. A give way or a stop sign is known by its shape from behind too."""
        d = math.dist(eye, (x, z))
        if d < 1:
            return None
        ux, uz = (x - eye[0]) / d, (z - eye[1]) / d
        far, side, best = int(max(d * GUESS, SHORT) / 0.25), int(REACH / 0.25), None
        for turned in (0, 180) if str(code) in ('206', '207') else (0,):
            face = (yaw + turned) % 360
            for cost, t, w in sorted((abs(t) / 4 + abs(w) / 2, t / 4, w / 4) for t in range(-far, far + 1) for w in range(-side, side + 1)):
                if best and cost >= best[0]:
                    break
                px, pz = x + ux * t - uz * w, z + uz * t + ux * w
                spot = self.legal(kind, px, pz, face, code, True, SLANT[1])
                if spot and not len(self.houses.query(shapely.LineString([eye, spot[:2]]), 'intersects')):
                    cost += abs((spot[2] - face + 180) % 360 - 180) / 15
                    if best is None or cost < best[0]:
                        best = cost, spot
        return best and best[1]

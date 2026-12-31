#!/usr/bin/env python3
"""The picture of the road signs (LVS 77, the numbers of the Latvian traffic rules), drawn by this program.

    uv run --with pillow tools/make_signs.py

It writes blender/tex/detail/signs.png (2048 x 2048, sRGB) and signs.json: {signs: {code: {cell: [u0, v0, u1, v1], shape, size}},
glyphs: {street|town: {letter: [u0, v0, u1, v1, width / height]}}}, v from the bottom. blender/detail_things.py makes the plates.
A code without a picture here has no plate: `KINDS` of tools/street/schema.py lists what the survey may use.
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'blender', 'tex', 'detail')
FONT = next(p for p in ('/usr/share/fonts/TTF/DejaVuSansCondensed-Bold.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf') if os.path.exists(p))
N, S, K = 2048, 256, 4                    # the picture, a cell, the size of a drawing against its cell
RED, BLUE, WHITE, BLACK, YELLOW, GREEN = (186, 24, 32), (0, 82, 156), (238, 238, 234), (18, 18, 20), (245, 184, 0), (0, 122, 72)
C = S * K


class Pen:
    """Draws in the unit square, x to the right, y down."""

    def __init__(self, ground):
        self.im = Image.new('RGB', (C, C), ground)
        self.d = ImageDraw.Draw(self.im)

    def p(self, pts):
        return [(x * C, y * C) for x, y in pts]

    def poly(self, pts, c):
        self.d.polygon(self.p(pts), fill=c)

    def disc(self, x, y, r, c):
        self.d.ellipse(((x - r) * C, (y - r) * C, (x + r) * C, (y + r) * C), fill=c)

    def line(self, pts, w, c, round_=True):
        self.d.line(self.p(pts), fill=c, width=int(w * C), joint='curve')
        if round_:
            for x, y in (pts[0], pts[-1]):
                self.disc(x, y, w / 2, c)

    def rect(self, x0, y0, x1, y1, c, r=0.0):
        self.d.rounded_rectangle((x0 * C, y0 * C, x1 * C, y1 * C), radius=r * C, fill=c)

    def text(self, s, x, y, h, c):
        f = ImageFont.truetype(FONT, int(h * C))
        self.d.text((x * C, y * C), s, font=f, fill=c, anchor='mm')

    def arrow(self, pts, w, c, head=2.6):
        """A line with a head at its end."""
        (ax, ay), (bx, by) = pts[-2:]
        ln = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / ln, (by - ay) / ln
        h = head * w * 0.8
        self.line(pts[:-1] + [(bx - ux * h * 0.9, by - uy * h * 0.9)], w, c, False)
        self.poly([(bx, by), (bx - ux * h - uy * h * 0.75, by - uy * h + ux * h * 0.75), (bx - ux * h + uy * h * 0.75, by - uy * h - ux * h * 0.75)], c)

    def walker(self, x, y, h, c, flip=1):
        """A person who walks, h high, the feet at y."""
        q = lambda a, b: (x + flip * a * h, y - b * h)
        self.disc(*q(0.03, 0.90), 0.085 * h, c)
        self.line([q(0.0, 0.76), q(-0.03, 0.45)], 0.15 * h, c)
        self.line([q(-0.03, 0.46), q(0.10, 0.24), q(0.09, 0.03)], 0.085 * h, c)
        self.line([q(-0.03, 0.46), q(-0.10, 0.22), q(-0.23, 0.04)], 0.085 * h, c)
        self.line([q(0.02, 0.73), q(0.15, 0.58), q(0.24, 0.50)], 0.06 * h, c)
        self.line([q(-0.02, 0.73), q(-0.15, 0.60), q(-0.18, 0.44)], 0.06 * h, c)

    def bike(self, x, y, r, c):
        for q in (-1.25, 1.25):
            self.disc(x + q * r, y, r, c)
            self.disc(x + q * r, y, r * 0.78, None)

    def car(self, x, y, w, c, hole):
        self.rect(x - w / 2, y - 0.20 * w, x + w / 2, y, c, 0.03)
        self.poly([(x - 0.30 * w, y - 0.18 * w), (x - 0.18 * w, y - 0.40 * w), (x + 0.16 * w, y - 0.40 * w), (x + 0.30 * w, y - 0.18 * w)], c)
        for q in (-0.28, 0.28):
            self.disc(x + q * w, y, 0.095 * w, hole)
            self.disc(x + q * w, y, 0.07 * w, c)


TRI = [(0.5, 0.045), (0.985, 0.885), (0.015, 0.885)]


def warning(draw):
    p = Pen(RED)
    s = lambda k: [(0.5 + (x - 0.5) * k, 0.605 + (y - 0.605) * k) for x, y in TRI]
    p.poly(s(0.74), WHITE)
    draw(p)
    return p


def ban(draw, ring=0.40):
    p = Pen(RED)
    p.disc(0.5, 0.5, ring, WHITE)
    draw(p)
    return p


def order(draw):
    p = Pen(BLUE)
    p.d.ellipse((0.018 * C, 0.018 * C, 0.982 * C, 0.982 * C), outline=WHITE, width=int(0.018 * C))
    draw(p)
    return p


def panel(draw, ground=BLUE):
    p = Pen(ground)
    p.d.rectangle((0.02 * C, 0.02 * C, 0.98 * C, 0.98 * C), outline=WHITE if ground != WHITE else BLACK, width=int(0.018 * C))
    draw(p)
    return p


def turning(p, r=0.24, c=WHITE, w=0.075, cy=0.5):
    """Three arrows in a circle, against the clock."""
    for q in range(3):
        a0 = math.radians(120 * q + 10)
        pts = [(0.5 + r * math.cos(a0 - math.radians(t)), cy + r * math.sin(a0 - math.radians(t))) for t in range(0, 80, 6)]
        p.arrow(pts, w, c, 2.0)


def crossing(p, tri=(0.5, 0.17, 0.42)):
    x, y, r = tri
    p.poly([(0.5, 0.13), (0.90, 0.85), (0.10, 0.85)], WHITE)
    for q in range(5):
        a = 0.22 + q * 0.12
        p.poly([(a, 0.80), (a + 0.065, 0.80), (0.5 + (a + 0.065 - 0.5) * 0.72, 0.68), (0.5 + (a - 0.5) * 0.72, 0.68)], BLACK)


def bend(p, k):
    m = lambda x: 0.5 + k * (x - 0.5)
    p.arrow([(m(0.42), 0.80), (m(0.42), 0.62), (m(0.46), 0.54), (m(0.62), 0.40)], 0.07, BLACK)


def rail(p, gate):
    if gate:
        p.rect(0.32, 0.56, 0.68, 0.61, BLACK)
        p.rect(0.32, 0.70, 0.68, 0.75, BLACK)
        for q in range(5):
            p.rect(0.33 + 0.075 * q, 0.52, 0.365 + 0.075 * q, 0.80, BLACK)
        return
    p.rect(0.33, 0.60, 0.60, 0.70, BLACK, 0.01)
    p.rect(0.52, 0.50, 0.64, 0.70, BLACK, 0.01)
    p.rect(0.37, 0.53, 0.42, 0.62, BLACK)
    for x in (0.38, 0.47, 0.58):
        p.disc(x, 0.73, 0.04, BLACK)


def chevrons(k, n=1):
    p = Pen(WHITE)
    for q in range(n):
        x = 0.5 if n == 1 else (q + 0.5) / n
        w = 0.42 / n
        p.poly([(x - k * w, 0), (x - k * w + 0.5 / n * k, 0), (x + k * w, 0.5), (x - k * w + 0.5 / n * k, 1), (x - k * w, 1), (x + k * (w - 0.5 / n), 0.5)], RED)
    return p


def ways_of(p, arms, c=WHITE):
    for a in arms:
        if a == 's':
            p.arrow([(0.5, 0.82), (0.5, 0.16)], 0.10, c)
        else:
            k = 1 if a == 'r' else -1
            p.arrow([(0.5 - 0.10 * k, 0.82), (0.5 - 0.10 * k, 0.45), (0.5 + 0.34 * k, 0.45)] if len(arms) == 1 else [(0.5, 0.82), (0.5, 0.52), (0.5 + 0.34 * k, 0.52)], 0.10, c)


def around(p, k):
    p.arrow([(0.5 - 0.20 * k, 0.24), (0.5 + 0.22 * k, 0.76)], 0.11, WHITE)


def pictures():
    P = {}
    P['102'] = 'tri', warning(lambda p: turning(p, 0.115, BLACK, 0.045, 0.66))
    P['103'], P['104'] = ('tri', warning(lambda p: bend(p, 1))), ('tri', warning(lambda p: bend(p, -1)))
    P['107'] = 'tri', warning(lambda p: [p.line([(m(0.33), 0.80), (m(0.33), 0.66), (m(0.42), 0.56), (m(0.42), 0.40)], 0.055, BLACK) for m in (lambda x: x, lambda x: 1 - x)])
    P['115'] = 'tri', warning(lambda p: (p.car(0.5, 0.56, 0.20, BLACK, WHITE), [p.line([(x, 0.62), (x + 0.06, 0.68), (x - 0.04, 0.74), (x + 0.03, 0.80)], 0.032, BLACK) for x in (0.43, 0.57)]))
    P['113'] = 'tri', warning(lambda p: p.poly([(0.27, 0.76), (0.40, 0.72), (0.46, 0.60), (0.54, 0.60), (0.60, 0.72), (0.73, 0.76)], BLACK))
    P['120'] = 'tri', warning(lambda p: (p.walker(0.5, 0.76, 0.40, BLACK), [p.rect(0.28 + 0.1 * q, 0.765, 0.335 + 0.1 * q, 0.80, BLACK) for q in range(5)]))
    P['121'] = 'tri', warning(lambda p: (p.walker(0.43, 0.78, 0.36, BLACK), p.walker(0.60, 0.78, 0.29, BLACK)))
    P['123'] = 'tri', warning(lambda p: (p.rect(0.42, 0.38, 0.58, 0.79, BLACK, 0.03), [p.disc(0.5, y, 0.052, c) for y, c in ((0.46, RED), (0.585, YELLOW), (0.71, GREEN))]))
    P['132'], P['133'] = ('tri', warning(lambda p: rail(p, True))), ('tri', warning(lambda p: rail(p, False)))
    d = Pen(WHITE)
    d.poly([(0.5, 0.0), (1.0, 0.5), (0.5, 1.0), (0.0, 0.5)], WHITE)
    k = lambda r: [(0.5, 0.5 - r), (0.5 + r, 0.5), (0.5, 0.5 + r), (0.5 - r, 0.5)]
    d.poly(k(0.47), BLACK), d.poly(k(0.455), WHITE), d.poly(k(0.33), YELLOW)
    P['201'] = 'diamond', d
    e = Pen(WHITE)
    e.poly(k(0.47), BLACK), e.poly(k(0.455), WHITE), e.poly(k(0.33), YELLOW)
    for q in range(-2, 3):
        e.line([(0.28 + 0.035 * q, 0.72 + 0.035 * q), (0.72 + 0.035 * q, 0.28 + 0.035 * q)], 0.014, BLACK, False)
    P['202'] = 'diamond', e
    P['203'] = 'tri', warning(lambda p: (p.poly([(0.46, 0.80), (0.46, 0.50), (0.42, 0.50), (0.5, 0.36), (0.58, 0.50), (0.54, 0.50), (0.54, 0.80)], BLACK), p.rect(0.33, 0.61, 0.67, 0.655, BLACK)))
    for code, k1 in (('204', 1), ('205', -1)):
        P[code] = 'tri', warning(lambda p, k1=k1: (p.poly([(0.46, 0.80), (0.46, 0.50), (0.42, 0.50), (0.5, 0.36), (0.58, 0.50), (0.54, 0.50), (0.54, 0.80)], BLACK), p.rect(*sorted((0.5, 0.5 + 0.17 * k1))[:1], 0.61, sorted((0.5, 0.5 + 0.17 * k1))[1], 0.655, BLACK)))
    g = Pen(RED)
    g.poly([(0.5 + (x - 0.5) * 0.70, 0.395 + (1 - y - 0.395) * 0.70) for x, y in TRI], WHITE)
    P['206'] = 'tri_down', g
    s = Pen(RED)
    o = [(0.5 + 0.522 * math.cos(math.radians(22.5 + 45 * q)), 0.5 + 0.522 * math.sin(math.radians(22.5 + 45 * q))) for q in range(8)]
    s.poly(o, WHITE), s.poly([(0.5 + (x - 0.5) * 0.94, 0.5 + (y - 0.5) * 0.94) for x, y in o], RED)
    s.text('STOP', 0.5, 0.5, 0.33, WHITE)
    P['207'] = 'octagon', s
    q = Pen(RED)
    q.rect(0.14, 0.40, 0.86, 0.60, WHITE)
    P['301'] = 'disc', q
    P['302'] = 'disc', ban(lambda p: None)
    P['306'] = 'disc', ban(lambda p: (p.rect(0.22, 0.36, 0.55, 0.60, BLACK), p.poly([(0.57, 0.44), (0.68, 0.44), (0.76, 0.53), (0.76, 0.60), (0.57, 0.60)], BLACK), [p.disc(x, 0.62, 0.05, BLACK) for x in (0.32, 0.66)]))
    # 56 cells: 312 (weight limit) gave its place, no photo has it
    P['311'] = 'disc', ban(lambda p: (p.text('4.0', 0.5, 0.5, 0.26, BLACK), p.poly([(0.42, 0.20), (0.58, 0.20), (0.5, 0.31)], BLACK), p.poly([(0.42, 0.80), (0.58, 0.80), (0.5, 0.69)], BLACK)))
    P['513'] = 'wide', panel(lambda p: (p.arrow([(0.24, 0.86), (0.24, 0.55), (0.08, 0.38)], 0.07, WHITE), p.arrow([(0.50, 0.86), (0.50, 0.14)], 0.07, WHITE), p.arrow([(0.76, 0.86), (0.76, 0.55), (0.92, 0.38)], 0.07, WHITE), p.rect(0.365, 0.20, 0.385, 0.86, WHITE), p.rect(0.615, 0.20, 0.635, 0.86, WHITE)))
    slash = lambda p: p.line([(0.21, 0.21), (0.79, 0.79)], 0.075, RED, False)
    P['315'] = 'disc', ban(lambda p: (p.arrow([(0.40, 0.78), (0.40, 0.46), (0.74, 0.46)], 0.09, BLACK), slash(p)))
    P['316'] = 'disc', ban(lambda p: (p.arrow([(0.60, 0.78), (0.60, 0.46), (0.26, 0.46)], 0.09, BLACK), p.line([(0.79, 0.21), (0.21, 0.79)], 0.075, RED, False)))
    P['319'] = 'disc', ban(lambda p: (p.car(0.34, 0.60, 0.27, RED, WHITE), p.car(0.66, 0.60, 0.27, BLACK, WHITE)))
    for v in (20, 30, 40, 50, 70, 90):
        P[f'323-{v}'] = 'disc', ban(lambda p, v=v: p.text(str(v), 0.5, 0.505, 0.46, BLACK), 0.385)
    n = Pen(RED)
    n.disc(0.5, 0.5, 0.40, BLUE)
    n.line([(0.2, 0.2), (0.8, 0.8)], 0.085, RED, False), n.line([(0.8, 0.2), (0.2, 0.8)], 0.085, RED, False)
    P['326'] = 'disc', n
    n = Pen(RED)
    n.disc(0.5, 0.5, 0.40, BLUE)
    n.line([(0.2, 0.2), (0.8, 0.8)], 0.085, RED, False)
    P['327'] = 'disc', n
    for code, arms in (('401', 's'), ('402', 'r'), ('403', 'l'), ('404', 'sr'), ('405', 'sl'), ('406', 'rl')):
        P[code] = 'disc', order(lambda p, arms=arms: ways_of(p, arms))
    P['407'] = 'disc', order(lambda p: p.arrow([(0.14, 0.5), (0.86, 0.5)], 0.11, WHITE))
    P['408'] = 'disc', order(lambda p: p.arrow([(0.86, 0.5), (0.14, 0.5)], 0.11, WHITE))
    P['409'] = 'disc', order(turning)
    P['410'], P['411'] = ('disc', order(lambda p: around(p, 1))), ('disc', order(lambda p: around(p, -1)))
    P['412'] = 'disc', order(lambda p: (p.arrow([(0.47, 0.22), (0.47, 0.42), (0.24, 0.74)], 0.085, WHITE), p.arrow([(0.53, 0.22), (0.53, 0.42), (0.76, 0.74)], 0.085, WHITE)))
    P['415'] = 'disc', order(lambda p: p.walker(0.5, 0.84, 0.68, WHITE))
    P['501'] = 'square', panel(lambda p: p.arrow([(0.5, 0.88), (0.5, 0.12)], 0.17, WHITE, 2.1))
    P['533'] = 'wide', panel(lambda p: (p.poly([(0.55, 0.45), (0.72, 0.22), (0.90, 0.45)], WHITE), p.rect(0.59, 0.45, 0.86, 0.80, WHITE), p.walker(0.36, 0.84, 0.62, WHITE), p.walker(0.17, 0.84, 0.40, WHITE)))
    for code, f in (('535', 1), ('536', -1)):
        P[code] = 'square', panel(lambda p, f=f: (crossing(p), p.walker(0.5, 0.79, 0.50, BLACK, f)))
    P['537'] = 'square', panel(lambda p: p.text('P', 0.5, 0.5, 0.82, WHITE))
    P['541'] = 'square', panel(lambda p: (p.rect(0.16, 0.14, 0.84, 0.86, WHITE), p.rect(0.25, 0.34, 0.75, 0.68, BLACK, 0.04), p.rect(0.29, 0.40, 0.48, 0.52, WHITE), p.rect(0.52, 0.40, 0.71, 0.52, WHITE), p.disc(0.36, 0.69, 0.055, BLACK), p.disc(0.64, 0.69, 0.055, BLACK)))
    P['603'] = 'square', panel(lambda p: (p.rect(0.16, 0.14, 0.84, 0.86, WHITE), p.rect(0.32, 0.26, 0.56, 0.76, BLACK, 0.02), p.rect(0.36, 0.32, 0.52, 0.44, WHITE), p.line([(0.57, 0.40), (0.67, 0.44), (0.67, 0.66), (0.61, 0.66)], 0.035, BLACK)))
    P['906r'], P['906l'] = ('square', chevrons(1)), ('square', chevrons(-1))                       # the arrow plates of a bend and of an island
    return P


SIZE = {'tri': 0.90, 'tri_down': 0.90, 'disc': 0.70, 'square': 0.70, 'diamond': 0.98, 'octagon': 0.75, 'wide': 0.90, 'long': 1.50}
LETTERS = 'AĀBCČDEĒFGĢHIĪJKĶLĻMNŅOPRSŠTUŪVZŽaābcčdeēfgģhiījkķlļmnņoprsštuūvzžQWXYqwxy0123456789.-,/ '


def main():
    P = pictures()
    im = Image.new('RGB', (N, N), (128, 128, 128))
    J = dict(signs={}, glyphs={})
    codes = sorted(P)
    assert len(codes) <= 6 * 8 + 0 or len(codes) <= 56, len(codes)
    rows = math.ceil(len(codes) / 8)
    uv = lambda x0, y0, x1, y1: [round(v, 5) for v in (x0 / N, 1 - y1 / N, x1 / N, 1 - y0 / N)]
    for q, code in enumerate(codes):
        shape, pen = P[code]
        x, y = q % 8 * S, q // 8 * S
        im.paste(pen.im.resize((S, S), Image.LANCZOS), (x, y))
        J['signs'][code] = dict(cell=uv(x + 1, y + 1, x + S - 1, y + S - 1), shape=shape, size=SIZE[shape])
    # the letters: 64 x 84 px each, their ground goes to the edge of the cell
    y0, h = rows * S, 64
    f = ImageFont.truetype(FONT, 46)
    x, y = 0, y0
    for name, ink, ground in (('street', WHITE, BLUE), ('town', BLACK, WHITE)):
        J['glyphs'][name] = {}
        for c in LETTERS:
            w = max(10, int(round(f.getlength(c))) + 4)
            if x + w + 2 > N:
                x, y = 0, y + h
            cell = Image.new('RGB', ((w + 2) * K, h * K), ground)
            ImageDraw.Draw(cell).text((((w + 2) / 2) * K, 49 * K), c, font=ImageFont.truetype(FONT, 46 * K), fill=ink, anchor='ms')
            im.paste(cell.resize((w + 2, h), Image.LANCZOS), (x, y))
            J['glyphs'][name][c] = uv(x + 1, y + 2, x + w + 1, y + h - 2) + [round(w / (h - 4), 4)]
            x += w + 2
        x, y = 0, y + h
    assert y <= N, y
    im.save(os.path.join(OUT, 'signs.png'), optimize=True)
    json.dump(J, open(os.path.join(OUT, 'signs.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'{len(codes)} signs, {sum(map(len, J["glyphs"].values()))} letters, down to row {y}')


if __name__ == '__main__':
    main()

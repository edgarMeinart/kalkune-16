"""Secondary forms on the subdivided body and garments. Distances are in metres for a 1.77 m adult."""
import numpy as np

from . import noise as N, quat as Q


def bell(x, width):
    return np.exp(-(x / width) ** 2)


def anatomy(st):
    p, nr = st.co['body'], st.nr['body']
    size = st.S / 1.77
    eye = st.co['eyes']
    centre = (eye.min(0) + eye.max(0)) * .5
    x, y, z = ((p - centre) / size).T
    u = abs(x)
    face = N.step(.038, .008, y) * st.weight('body', 'head')
    orbit = bell(u - .032, .022) * bell(z, .019)
    cheek = bell(u - .051, .022) * bell(z + .048 + .28 * x, .029)
    arch = bell(u - .046, .022) * bell(z + .022 - .22 * (u - .04), .011)
    fold = u - .019 + .46 * (z + .046)
    brow = bell(z - .016 - .23 * (u - .02), .008) * bell(u - .031, .025)
    relief = face * (.005 * brow + .005 * arch - .011 * cheek - .003 * orbit
                     - .003 * bell(fold, .003) * bell(z + .065, .022))
    p[:, 1] += .003 * size * orbit * face
    eye[:, 1] += .005 * size
    st.push('eyes')
    neck = st.H['neck_01']
    v = (p[:, 2] - neck[2]) / size
    front = N.step(.013, -.036, (p[:, 1] - neck[1]) / size)
    cord = u - .024 - v * .31
    relief += front * bell(v - .028, .077) * (.005 * bell(cord, .007) - .003 * bell(cord + .014, .009)
                                                + .004 * bell(x, .011) * bell(v - .012, .023))
    relief += front * bell(u - .09, .071) * .006 * bell(v + .081 - .20 * u, .011)
    for s in 'lr':
        palm = st.H['hand_' + s]
        for finger in ('index', 'middle', 'ring', 'pinky'):
            joint = st.H[f'{finger}_01_{s}']
            start = palm + .34 * (joint - st.H['middle_01_' + s])
            line = Q.unit(joint - start)
            along = (p - start) @ line
            gap = np.linalg.norm(p - start - along[:, None] * line, axis=1)
            relief += .003 * bell(gap, .016 * size) * bell(along - .067 * size, .049 * size)
            relief += .002 * bell(np.linalg.norm(p - joint, axis=1), .013 * size)
    st.co['body'] = p + nr * (relief * size)[:, None]
    st.push('body')


def drape(st, part):
    """Bias folds across bent joints, tension lines from the bib, bunching at the boot."""
    size = st.S / 1.77
    p, n = st.co[part] / size, st.nr[part]
    x, y, z = p.T
    u = abs(x)
    side = np.sign(x)
    crease = N.fbm(p, 8, st.look['seed'], 3)
    knee = st.H['calf_l'][2] / size
    leg = N.step(1, .83, z)
    across = u - np.interp(z, [.08, knee, .95], [.198, .155, .11])
    angle = np.arctan2(across, -y - .023)
    phase = z + .012 * crease + .008 * side
    def pinch(t, w):
        return bell(t, w) - .64 * bell(t - w * 1.32, .62 * w)
    rolls = np.zeros(len(x))
    for h, slope, width, depth in ((.224, .52, .020, .013), (.268, -.32, .013, .008),
                                   (.32, .72, .014, .006), (knee - .045, -.45, .012, .011),
                                   (knee - .002, .34, .018, .013), (knee + .055, -.26, .014, .008),
                                   (.79, .64, .022, .009), (.86, .49, .014, .007)):
        rolls += depth * pinch(phase - h + slope * across + .014 * np.sin(angle * 2 + h * 20), width)
    pleat = np.sin(6 * angle + 8 * z + 1.6 * crease)
    loose = .013 + .008 * bell(z - .29, .16) + rolls + .005 * pleat
    waist = phase - 1.025 + .19 * u + .07 * x
    shirt = .007 + .004 * crease + .010 * pinch(waist, .023) + .008 * pinch(waist - .075, .017)
    shirt += .008 * pinch(phase - 1.19 + .52 * u, .024) * bell(u - .12, .09)
    shirt += .007 * pinch(u - .13 + .24 * (phase - 1.3), .018) * bell(z - 1.32, .14)
    sleeve = st.weight(part, 'upperarm', 'lowerarm')
    shirt += sleeve * (.008 + .008 * pinch(phase - 1.375 + .47 * (u - .21), .016)
                       + .006 * np.sin(y * 90 + 28 * u + crease))
    amount = np.maximum(.003, leg * loose + (1 - leg) * shirt)
    amount *= 1 - .85 * N.step(.065, .005, u) * leg
    st.co[part] += n * (size * amount)[:, None]
    st.push(part)


def footwear(st, part):
    z = st.co[part][:, 2]
    st.co[part] += st.nr[part] * (.009 * N.step(.01, .042, z))[:, None]
    st.push(part)


def snarl(st, mouth, seed):
    """Retract the lips and expose the incisors through an uneven opening."""
    s = st.S / 1.77
    p = st.co['body']
    x, y, z = ((p - mouth) / s).T
    d = np.hypot((x + .002) / .028, (z - .002 - .11 * x) / .022)
    edge = d + .17 * N.fbm(p, 95, seed, 3)
    front = N.step(.022, .006, y)
    st.m['body'][:, 1] = np.maximum(st.m['body'][:, 1], front * N.step(1.38, .82, edge) * .8)
    st.co['body'][:, 1] -= .002 * bell(d - 1.1, .15) * front
    st.push('body')
    st.cut('body', ~((edge < 1) & (y < .012)))
    st.push('body')
    st.co['teeth'][:, 1] -= .005 * s
    st.co['teeth'][:, 2] -= .004 * (st.co['teeth'][:, 2] > mouth[2])
    st.push('teeth')
    st.marks.append((mouth - (0, .003, .005), (0, -1, 0), .033, .7))


def crop(st, length, seed, ceiling):
    """Receding temples, hair swept across the crown and down over one ear."""
    eye = st.co['eyes'].mean(0)
    s = st.S / 1.77

    def grows(p, nr):
        x, y, z = ((p - eye) / s).T
        edge = .083 - .76 * y + .024 * bell(abs(x) - .056, .019) - .25 * x
        return (z > np.maximum(-.058, edge) + .008 * N.fbm(p, 24, seed, 3)) & (nr[:, 2] > -.66)

    st.locks(182, grows, length, .022, seed, 3, start=(.75, .24, .26), stick=.009)
    z = st.co['locks'][:, 2]
    z += (ceiling - z.max()) * N.step(ceiling - .057, z.max(), z)
    st.push('locks')


def hems(ob, st, thickness):
    """Turn exposed cuffs inwards. Each lining samples the adjacent canvas."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    uv = bm.loops.layers.uv.active
    part = bm.faces.layers.int['part']
    lining = {}
    for e in list(bm.edges):
        if not e.is_boundary:
            continue
        a = e.link_loops[0]
        if st.kind[st.order[a.face[part]]] != 'cloth':
            continue
        x, y, z = (e.verts[0].co + e.verts[1].co) * (.5 * 1.77 / st.S)
        if not (z < .235 or (z > 1.2 and abs(x) > .235)):
            continue
        b = a.link_loop_next
        for v in (a.vert, b.vert):
            if v not in lining:
                lining[v] = bm.verts.new(v.co - v.normal * thickness, v)
        f = bm.faces.new([b.vert, a.vert, lining[a.vert], lining[b.vert]])
        f[part] = a.face[part]
        centre = a.link_loop_prev[uv].uv
        for l, old, inset in zip(f.loops, (b, a, a, b), (0, 0, .34, .34)):
            l[uv].uv = old[uv].uv.lerp(centre, inset)
    bm.to_mesh(ob.data)
    bm.free()


def soles(ob, st):
    """Keep the contact patch of a work boot after reduction. The front flexes at the ball joint."""
    from .human import get_co, get_weights, set_co, set_weights
    from .stage import islands
    import bmesh
    p = get_co(ob)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    crumbs = [bm.verts[v] for group in islands(ob.data) if len(group) < 16 and p[group, 2].max() < st.H['foot_l'][2]
              for v in group]
    bmesh.ops.delete(bm, geom=crumbs, context='VERTS')
    for edge in list(bm.edges):
        if not edge.is_valid:
            continue
        while edge.is_valid and (len(edge.link_faces) > 2 or (len(edge.link_faces) == 2 and not edge.is_contiguous)):
            bm.faces.remove(min(edge.link_faces, key=lambda f: f.calc_area()))
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    p = get_co(ob)
    weights = get_weights(ob, st.bones)
    for side, sign in (('l', 1), ('r', -1)):
        foot, ball = 'foot_' + side, 'ball_' + side
        ankle = st.H[foot][2]
        arch = st.H[ball][1]
        on = (p[:, 0] * sign > 0) & (p[:, 2] < ankle * 1.14)
        y, z = p[on, 1], p[on, 2]
        toe = N.step(arch + .17 * ankle, arch - .17 * ankle, y)
        blend = N.step(1.14, .67, z / ankle)
        weights[on] *= (1 - blend[:, None])
        weights[on, st.bones.index(foot)] += blend * (1 - toe)
        weights[on, st.bones.index(ball)] += blend * toe
        sole = N.step(.40, .15, z / ankle) * N.step(arch - .95 * ankle, arch - .45 * ankle, y)
        p[on, 2] -= sole * np.minimum(z - .001, ankle * .20)
    set_co(ob, p)
    set_weights(ob, weights, st.bones)

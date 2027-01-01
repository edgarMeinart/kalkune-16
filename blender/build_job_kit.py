"""Build the things of the professions of the new game: data/glb/job_kit.glb, then tools/pack_glb.sh job_kit.glb.

Run headless (it does not touch the house scene or the Blender preferences):
    blender -b --factory-startup --python-exit-code 1 -P blender/build_job_kit.py [-- options]

    --shots <directory>      pictures: a near view and a side view of each root, and sheet.png with all near views (ImageMagick)
    --only <root,root>       only the atlases of these roots, and no GLB
    --blend <file.blend>     saves the scene (for the QA scripts)
    --fast                   bakes with few samples into a temporary directory, and no GLB

The helpers are those of build_field_kit.py (and through it of build_turrets.py, build_attachments.py, build_props.py).

Conventions: the code models in millimetres in the axes of Blender (+Y forward, +Z up); the GLB has metres and the axes of the game (-Z
forward). Each root is one mesh with one material (a 512 px atlas of colour, normal, occlusion-roughness-metal). All solids of a mesh are
closed and stand in each other, so nothing floats and no two faces lie in one plane.
    job_detonator    a Soviet railway signal petard with its two lead straps on the ground          material job_small
    job_fuse         a ceramic plug fuse, its middle at the origin, the thread to the back          material job_small
    job_tin          an opened tin can full of steel nuts                                           material job_small
    job_snare        a wire snare: a peg, a loop of 330 mm on two twigs, the origin under the loop  material job_snare
    job_snare_shut   the same, drawn tight to a ring of 110 mm at 90 mm over the origin             material job_snare
    job_bait         a jute sack on its side, a bone, two ribs and meat in its mouth                material job_bait
    job_lamp         a battery searchlight on a tripod; it looks forward and 5 degrees down         material job_lamp
                     its child job_lamp_glass (material job_lamp_glow) and the empty job_lamp_at (extra role = lamp: the middle of the
                     glass, turned as the beam)
    job_bag          a leather doctor's bag, closed                                                 material job_bag
    job_bag_open     the same, open, with bandages and two bottles                                  material job_bag_open
"""
import argparse, math, os, subprocess, sys, tempfile, time
from math import atan2, cos, hypot, radians, sin, sqrt, tau
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_F = os.path.join(ROOT, 'blender', 'build_field_kit.py')
_T = os.path.join(ROOT, 'blender', 'build_turrets.py')
F = {'__file__': _F, '__name__': 'k16field'}
if not os.path.exists(_T):               # this branch is older than build_turrets.py: its text comes from the worktree beside this one
    _there = os.path.join(os.path.dirname(ROOT), 'kalkune-16-turrets', 'blender', 'build_turrets.py')
    F['open'] = lambda path, *a, **k: open(_there if os.path.abspath(path) == _T else path, *a, **k)
exec(compile(open(_F).read(), _F, 'exec'), F)          # its helpers only
A, P, T = F['A'], F['P'], F['T']
box, ext, lathe, solid, finish, link, turn = (A[k] for k in ('box', 'ext', 'lathe', 'solid', 'finish', 'link', 'turn'))
spin, tris, SIDE = F['lathe_of'], F['tris'], F['SIDE']
bar, flat, curve, frame = T['bar'], T['flat'], T['curve'], T['frame']
A['drop_hidden'] = lambda ob: 0          # each solid stays closed; `unwrap` gives the faces that nobody sees a small place

LIMITS = {'job_detonator': 700, 'job_snare': 900, 'job_snare_shut': 600, 'job_bait': 1500, 'job_lamp': 2500, 'job_fuse': 500, 'job_bag': 2500, 'job_bag_open': 2500,
          'job_tin': 700}
HELD = {'job_fuse'}                      # the origin is not on the ground
O = (0, 0, 0)
TILT = -5.0                              # degrees: the searchlight looks down
HEAD = Vector((0, 0, 965))               # the axis of its bracket

# ----------------------------------------------------------------------------- materials (bake sources)

STEEL, ZINC, TINC = (0.42, 0.41, 0.38), (0.33, 0.34, 0.35), (0.46, 0.46, 0.45)
RUST, ORANGE = (0.150, 0.052, 0.020), (0.300, 0.125, 0.040)
# name: colour, roughness, metallic, wear at the edges, colour there, metallic there, grain (mm), dirt 0..1
F['MATS'].update({
    'zinc': (ZINC, 0.48, 0.85, 0.35, (0.55, 0.55, 0.53), 1.0, 0.03, 0.55),
    'lacquer': ((0.300, 0.040, 0.028), 0.50, 0.0, 0.95, ZINC, 0.85, 0.03, 0.55),
    'lead': ((0.170, 0.180, 0.200), 0.55, 0.80, 0.45, (0.42, 0.43, 0.46), 1.0, 0.04, 0.55),
    'peg': ((0.330, 0.215, 0.105), 0.82, 0.0, 0.40, (0.56, 0.43, 0.25), 0.0, 0.25, 0.75),
    'bark': ((0.085, 0.060, 0.042), 0.85, 0.0, 0.40, (0.30, 0.21, 0.12), 0.0, 0.35, 0.60),
    'strand': ((0.300, 0.300, 0.290), 0.40, 0.85, 0.30, (0.55, 0.55, 0.53), 1.0, 0.0, 0.35),
    'jute': ((0.340, 0.235, 0.115), 0.88, 0.0, 0.30, (0.46, 0.35, 0.19), 0.0, 0.30, 0.75),
    'sackin': ((0.030, 0.020, 0.013), 0.92, 0.0, 0.0, (0.1, 0.07, 0.04), 0.0, 0.20, 0.30),
    'cord': ((0.420, 0.310, 0.160), 0.85, 0.0, 0.35, (0.55, 0.42, 0.24), 0.0, 0.30, 0.60),
    'bone': ((0.660, 0.560, 0.400), 0.42, 0.0, 0.30, (0.78, 0.72, 0.58), 0.0, 0.10, 0.35),
    'beef': ((0.200, 0.012, 0.010), 0.33, 0.0, 0.10, (0.30, 0.04, 0.03), 0.0, 0.15, 0.10),
    'fat': ((0.740, 0.600, 0.420), 0.35, 0.0, 0.10, (0.80, 0.70, 0.52), 0.0, 0.10, 0.15),
    'olive': ((0.095, 0.110, 0.048), 0.50, 0.0, 0.85, STEEL, 1.0, 0.04, 0.60),
    'blackp': ((0.022, 0.024, 0.022), 0.45, 0.0, 0.90, STEEL, 1.0, 0.03, 0.55),
    'bare': ((0.360, 0.355, 0.340), 0.40, 0.90, 0.30, (0.55, 0.55, 0.53), 1.0, 0.03, 0.50),
    'greyp': ((0.210, 0.230, 0.230), 0.55, 0.0, 0.80, STEEL, 1.0, 0.04, 0.60),
    'rubber': ((0.014, 0.014, 0.015), 0.70, 0.0, 0.25, (0.06, 0.058, 0.055), 0.0, 0.05, 0.70),
    'china': ((0.700, 0.680, 0.620), 0.14, 0.0, 0.12, (0.55, 0.50, 0.42), 0.0, 0.0, 0.30),
    'chip': ((0.600, 0.550, 0.460), 0.85, 0.0, 0.0, (0.6, 0.55, 0.46), 0.0, 0.25, 0.35),
    'latun': ((0.560, 0.380, 0.120), 0.36, 1.0, 0.40, (0.78, 0.58, 0.24), 1.0, 0.02, 0.45),
    'hide': ((0.125, 0.048, 0.018), 0.50, 0.0, 0.85, (0.40, 0.22, 0.10), 0.0, 0.12, 0.50),
    'welt': ((0.055, 0.022, 0.010), 0.48, 0.0, 0.75, (0.30, 0.16, 0.07), 0.0, 0.10, 0.50),
    'lining': ((0.060, 0.050, 0.042), 0.90, 0.0, 0.20, (0.12, 0.10, 0.08), 0.0, 0.20, 0.30),
    'gauze': ((0.780, 0.740, 0.640), 0.90, 0.0, 0.15, (0.85, 0.82, 0.74), 0.0, 0.20, 0.15),
    'amber': ((0.100, 0.032, 0.006), 0.07, 0.0, 0.05, (0.2, 0.08, 0.02), 0.0, 0.0, 0.20),
    'cork': ((0.360, 0.240, 0.120), 0.90, 0.0, 0.30, (0.5, 0.36, 0.2), 0.0, 0.30, 0.30),
    'plabel': ((0.620, 0.560, 0.420), 0.80, 0.0, 0.50, (0.75, 0.70, 0.58), 0.0, 0.03, 0.30),
    'tinplate': (TINC, 0.34, 0.90, 0.30, (0.62, 0.62, 0.60), 1.0, 0.02, 0.50),
    'rust': ((0.170, 0.062, 0.022), 0.85, 0.10, 0.30, ORANGE, 0.2, 0.30, 0.50),
    'label': ((0.580, 0.480, 0.300), 0.82, 0.0, 0.50, (0.70, 0.62, 0.45), 0.0, 0.03, 0.35),
    'nut': ((0.170, 0.165, 0.155), 0.42, 0.90, 0.50, (0.5, 0.5, 0.48), 1.0, 0.03, 0.45),
    'nutbed': ((0.050, 0.045, 0.040), 0.60, 0.60, 0.20, (0.3, 0.3, 0.28), 1.0, 0.50, 0.60),
})
A['MATS'].update(F['MATS'])
MUD = {'peg': 0.9, 'bark': 0.7, 'jute': 0.5, 'rubber': 0.6, 'greyp': 0.45, 'hide': 0.3, 'zinc': 0.4, 'lead': 0.55, 'rust': 0.3, 'bone': 0.4, 'cord': 0.4, 'tinplate': 0.3}      # the soil of the ground on what stands there


class Look:
    """More nodes on a material of `make_material`: masks in the axes of the object (m), coats of colour, roughness and metal, relief."""

    def __init__(self, m):
        self.N, self.L = m.node_tree.nodes, m.node_tree.links
        self.bsdf = next(n for n in self.N if n.type == 'BSDF_PRINCIPLED')
        self.tc = next(n for n in self.N if n.type == 'TEX_COORD').outputs['Object']
        self.x, self.y, self.z = self.split(self.tc)
        self.up = self.split(next(n for n in self.N if n.type == 'NEW_GEOMETRY').outputs['True Normal'])[2]

    def split(self, v):
        n = self.N.new('ShaderNodeSeparateXYZ')
        self.L.new(v, n.inputs[0])
        return n.outputs[:]

    def put(self, v, s):
        if isinstance(v, tuple):
            s.default_value = (*v, 1) if len(s.default_value) == 4 else v
        elif isinstance(v, (int, float)):
            s.default_value = v
        else:
            self.L.new(v, s)

    def op(self, kind, *vs):
        n = self.N.new('ShaderNodeMath')
        n.operation = kind
        for s, v in zip(n.inputs, vs):
            self.put(v, s)
        return n.outputs[0]

    def mul(self, *vs):
        out = vs[0]
        for v in vs[1:]:
            out = self.op('MULTIPLY', out, v)
        return out

    def add(self, *vs):
        out = vs[0]
        for v in vs[1:]:
            out = self.op('ADD', out, v)
        return out

    def ramp(self, v, a, b):
        n = self.N.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        self.L.new(v, n.inputs['Value'])
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = a, b
        return n.outputs[0]

    def at(self, stretch):
        n = self.N.new('ShaderNodeVectorMath')
        n.operation = 'MULTIPLY'
        self.L.new(self.tc, n.inputs[0])
        n.inputs[1].default_value = stretch
        return n.outputs['Vector']

    def noise(self, scale, detail=4, stretch=None):
        n = self.N.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value, n.inputs['Detail'].default_value = scale, detail
        self.L.new(self.at(stretch) if stretch else self.tc, n.inputs['Vector'])
        return next(o for o in n.outputs if o.type == 'VALUE')

    def cells(self, scale, feature='F1'):
        n = self.N.new('ShaderNodeTexVoronoi')
        n.feature = feature
        n.inputs['Scale'].default_value = scale
        self.L.new(self.tc, n.inputs['Vector'])
        return n.outputs['Distance']

    def coat(self, mask, colour=None, rough=None, metal=None):
        for name, v in (('Base Color', colour), ('Roughness', rough), ('Metallic', metal)):
            if v is None:
                continue
            s = self.bsdf.inputs[name]
            n = self.N.new('ShaderNodeMixRGB')
            for i, q in zip(n.inputs, (mask, s.links[0].from_socket, (v, v, v) if isinstance(v, (int, float)) else v)):
                self.put(q, i)
            self.L.new(n.outputs[0], s)

    def relief(self, height, mm):
        s = self.bsdf.inputs['Normal']
        n = self.N.new('ShaderNodeBump')
        n.inputs['Distance'].default_value = mm * 0.001
        self.L.new(height, n.inputs['Height'])
        self.L.new(s.links[0].from_socket, n.inputs['Normal'])
        self.L.new(n.outputs[0], s)

    def rusty(self, much, scale=55):
        """Patches of rust with an orange bloom in them."""
        patch = self.ramp(self.add(self.noise(scale, 6), self.mul(self.noise(scale * 7, 3), 0.25)), 0.80 - 0.2 * much, 0.92 - 0.2 * much)
        self.coat(patch, RUST, 0.86, 0.0)
        self.coat(self.mul(patch, self.ramp(self.noise(scale * 9, 2), 0.45, 0.70)), ORANGE)
        self.relief(patch, 0.12)


def look_zinc(k):
    k.coat(k.mul(k.ramp(k.noise(70, 5), 0.52, 0.68), 0.45), (0.55, 0.56, 0.55), 0.70, 0.30)         # the white bloom of old zinc
    k.rusty(0.45, 120)


def look_lacquer(k):
    k.coat(k.mul(k.ramp(k.noise(45, 5), 0.42, 0.62), 0.65), (0.42, 0.150, 0.110), 0.64)            # the sun took the red
    chips = k.ramp(k.add(k.noise(230, 6), k.mul(k.noise(40, 3), 0.25)), 0.74, 0.77)
    k.coat(chips, ZINC, 0.46, 0.85)
    k.coat(k.mul(chips, k.ramp(k.noise(500, 2), 0.5, 0.7)), RUST, 0.85, 0.0)


def look_lead(k):
    k.coat(k.mul(k.ramp(k.noise(60, 5), 0.45, 0.65), 0.7), (0.36, 0.37, 0.38), 0.75, 0.25)          # white oxide
    k.relief(k.noise(160, 3), 0.25)                                                            # soft metal, bent by hand


def look_peg(k):
    grain = k.noise(1.0, 3, (650, 650, 28))
    k.coat(k.mul(k.ramp(grain, 0.42, 0.66), 0.7), (0.095, 0.058, 0.028))
    k.coat(k.mul(k.ramp(k.noise(25, 4), 0.42, 0.65), 0.55), (0.200, 0.180, 0.150), 0.92)           # weathered grey
    k.coat(k.mul(k.ramp(k.noise(18, 3, (1, 1, 0.3)), 0.56, 0.62), 0.8), (0.060, 0.042, 0.030), 0.9)      # what is left of the bark
    k.relief(grain, 0.9)


def look_bark(k):
    ridges = k.noise(1.0, 4, (420, 420, 60))
    k.coat(k.ramp(k.noise(150, 4), 0.62, 0.70), (0.26, 0.29, 0.21))                                # lichen
    k.relief(ridges, 0.4)


def look_strand(k):
    k.rusty(0.55, 90)


def look_jute(k):
    weave = k.mul(k.op('SINE', k.mul(k.op('ARCTAN2', k.add(k.z, -0.105), k.x), 102.0)), k.op('SINE', k.mul(k.y, 785.0)))
    k.relief(weave, 0.6)
    k.coat(k.mul(k.ramp(weave, -0.9, 0.9), 0.14), (0.100, 0.055, 0.022))
    k.relief(k.noise(38, 3, (1, 0.35, 1)), 2.2)                                                    # the cloth lies in folds
    k.coat(k.mul(k.ramp(k.noise(16, 5), 0.42, 0.66), 0.5), (0.120, 0.078, 0.038))                  # grease and old dirt
    blood = k.add(k.noise(9, 5), k.mul(k.noise(70, 3), 0.18), k.mul(k.y, 0.62), k.mul(k.z, -0.75))      # it soaks through at the mouth and below
    wet = k.ramp(blood, 0.61, 0.70)
    k.coat(k.mul(k.ramp(blood, 0.55, 0.61), 0.7), (0.105, 0.040, 0.018))                           # a dry rim round the wet
    k.coat(wet, (0.050, 0.008, 0.005), 0.36)


def look_cord(k):
    k.relief(k.noise(420, 2), 0.35)


def look_bone(k):
    k.coat(k.mul(k.ramp(k.noise(30, 4), 0.48, 0.66), 0.7), (0.360, 0.095, 0.055), 0.34)            # a film of blood
    k.coat(k.mul(k.ramp(k.noise(110, 3), 0.60, 0.70), 0.6), (0.500, 0.390, 0.290))
    k.relief(k.noise(220, 3), 0.18)


def look_beef(k):
    fibre = k.noise(1.0, 4, (40, 170, 170))
    k.coat(k.ramp(fibre, 0.60, 0.67), (0.700, 0.500, 0.420), 0.42)                                 # fat between the fibres
    k.coat(k.mul(k.ramp(k.noise(35, 3), 0.55, 0.70), 0.5), (0.110, 0.008, 0.008))
    k.relief(fibre, 0.6)


def look_fat(k):
    k.coat(k.mul(k.ramp(k.noise(90, 3), 0.50, 0.70), 0.5), (0.560, 0.200, 0.150))


def dust(k, much):
    k.coat(k.mul(k.ramp(k.up, 0.35, 1.0), k.ramp(k.noise(22, 4), 0.30, 0.70), much), (0.300, 0.255, 0.185), 0.90, 0.0)


def look_olive(k):
    k.rusty(0.5, 38)
    dust(k, 0.5)


def look_blackp(k):
    k.rusty(0.4, 60)
    dust(k, 0.4)


def look_bare(k):
    k.rusty(0.45, 70)


def look_greyp(k):
    k.rusty(0.45, 30)
    k.coat(k.mul(k.ramp(k.z, 0.135, 0.172), k.ramp(k.noise(45, 4), 0.45, 0.60), 0.7), (0.620, 0.660, 0.580), 0.86, 0.0)      # the salt of the acid on its lid
    dust(k, 0.45)


def look_rubber(k):
    k.coat(k.mul(k.ramp(k.noise(40, 4), 0.40, 0.70), 0.45), (0.200, 0.180, 0.150), 0.90)


def look_china(k):
    k.coat(k.mul(k.ramp(k.add(k.noise(40, 5), k.mul(k.y, -9.0)), 0.62, 0.90), 0.85), (0.030, 0.025, 0.020), 0.60)      # soot from the socket
    k.coat(k.mul(k.ramp(k.noise(90, 4), 0.55, 0.70), 0.4), (0.560, 0.470, 0.300))                  # the glaze went yellow
    crack = k.op('SUBTRACT', 1.0, k.ramp(k.cells(230, 'DISTANCE_TO_EDGE'), 0.0, 0.05))
    k.coat(k.mul(crack, k.ramp(k.noise(30, 3), 0.45, 0.62), 0.5), (0.250, 0.200, 0.130))


def look_chip(k):
    k.relief(k.noise(600, 3), 0.35)


def look_latun(k):
    k.coat(k.mul(k.ramp(k.noise(90, 5), 0.50, 0.68), 0.75), (0.150, 0.095, 0.035), 0.56, 0.75)      # tarnish
    k.coat(k.mul(k.ramp(k.noise(260, 3), 0.68, 0.74), 0.6), (0.160, 0.330, 0.250), 0.86, 0.0)       # green in small points


def look_hide(k):
    k.relief(k.noise(45, 4), 1.3)                                                                  # soft leather: it sags and creases
    k.relief(k.noise(1.0, 3, (60, 60, 240)), 0.7)
    k.coat(k.mul(k.ramp(k.noise(14, 5), 0.42, 0.68), 0.6), (0.040, 0.013, 0.005))                  # dark from hands and years
    edge = k.op('SUBTRACT', 1.0, k.ramp(k.cells(170, 'DISTANCE_TO_EDGE'), 0.0, 0.045))
    crack = k.mul(edge, k.ramp(k.noise(30, 4), 0.52, 0.66))
    k.coat(k.mul(crack, 0.32), (0.260, 0.140, 0.065), 0.66)                                        # the crust breaks: pale lines
    k.relief(k.op('SUBTRACT', 1.0, crack), 0.25)
    k.coat(k.mul(k.ramp(k.noise(330, 2), 0.60, 0.72), 0.3), (0.300, 0.170, 0.080))                 # scuffs


def look_welt(k):
    k.relief(k.noise(300, 2), 0.2)


def look_lining(k):
    k.relief(k.noise(800, 2), 0.25)
    k.coat(k.mul(k.ramp(k.noise(30, 4), 0.45, 0.65), 0.5), (0.110, 0.085, 0.060))


def look_gauze(k):
    k.relief(k.noise(700, 2), 0.35)
    k.coat(k.mul(k.ramp(k.noise(1.0, 2, (160, 900, 900)), 0.50, 0.58), 0.28), (0.420, 0.380, 0.300))      # the layers of a roll
    k.coat(k.mul(k.ramp(k.noise(50, 4), 0.55, 0.70), 0.35), (0.550, 0.450, 0.300))


def look_amber(k):
    k.coat(k.mul(k.ramp(k.up, 0.5, 1.0), 0.3), (0.250, 0.200, 0.140), 0.6)


def look_cork(k):
    k.relief(k.noise(350, 3), 0.4)
    k.coat(k.ramp(k.noise(200, 3), 0.60, 0.70), (0.160, 0.090, 0.040))


def look_plabel(k):
    k.coat(k.mul(k.ramp(k.noise(90, 4), 0.50, 0.68), 0.5), (0.450, 0.360, 0.220))


def look_tinplate(k):
    ends = k.op('MAXIMUM', k.ramp(k.z, 0.088, 0.100), k.op('SUBTRACT', 1.0, k.ramp(k.z, 0.0, 0.012)))
    k.coat(k.mul(ends, k.ramp(k.noise(120, 4), 0.35, 0.60)), RUST, 0.86, 0.0)
    k.rusty(0.7, 50)


def look_rust(k):
    k.coat(k.ramp(k.noise(200, 4), 0.50, 0.70), ORANGE)
    k.relief(k.noise(500, 3), 0.3)


def look_label(k):
    h = k.add(k.z, k.mul(k.noise(300, 2), 0.002))

    def band(a, b):
        return k.mul(k.op('GREATER_THAN', h, a), k.op('LESS_THAN', h, b))
    k.coat(k.mul(band(0.060, 0.081), 0.75), (0.420, 0.120, 0.085))                                 # a broad red band, two thin green ones: no letters
    for a, b in ((0.0205, 0.0245), (0.0525, 0.0555)):
        k.coat(k.mul(band(a, b), 0.7), (0.130, 0.260, 0.230))
    k.coat(k.mul(k.ramp(k.noise(60, 5), 0.45, 0.68), 0.55), (0.400, 0.300, 0.170))                 # water
    torn = k.op('MAXIMUM', k.ramp(k.add(k.noise(26, 5), k.mul(k.noise(150, 3), 0.12)), 0.615, 0.635), k.op('SUBTRACT', 1.0, band(0.0085, 0.0905)))
    k.coat(torn, TINC, 0.36, 0.90)
    k.coat(k.mul(torn, k.ramp(k.noise(90, 4), 0.42, 0.62)), RUST, 0.86, 0.0)


def look_nut(k):
    k.rusty(0.55, 130)


def look_nutbed(k):
    heap = k.cells(75)
    k.relief(k.op('SUBTRACT', 1.0, heap), 2.0)
    k.coat(k.ramp(heap, 0.25, 0.5), (0.008, 0.008, 0.008), 0.8, 0.0)


LOOKS = {n[5:]: f for n, f in list(globals().items()) if n.startswith('look_')}
_plain = F['make_material']


def make_material(name, edge):
    m = _plain(name, edge)
    k = Look(m)
    if name in LOOKS:
        LOOKS[name](k)
    if name in MUD:
        low = k.ramp(k.add(0.5, k.mul(k.z, -25.0), k.mul(k.add(k.noise(60, 4), -0.5), 0.6)), 0.2, 0.7)
        k.coat(k.mul(low, MUD[name]), F['SOIL'], 0.92, 0.0)
    return m


A['make_material'] = make_material

# ----------------------------------------------------------------------------- forms (mm)


def skin(rings, mats, loop=False, **kw):
    """A closed solid from rings of equal length; mats = one material, or one for each band between two rings."""
    bands = len(rings) - (0 if loop else 1)
    mats = [mats] * bands if isinstance(mats, str) else list(mats)
    names = list(dict.fromkeys(mats))
    slot = {m: i and i + 1 for i, m in enumerate(names)}                   # `solid` makes the slots 0 and 1 of the first
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(vs[0])
    for i in range(bands):
        a, b = vs[i], vs[(i + 1) % len(vs)]
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k])).material_index = slot[mats[i]]
    if not loop:
        bm.faces.new(vs[0]).material_index = slot[mats[0]]
        bm.faces.new(vs[-1][::-1]).material_index = slot[mats[-1]]
    ob = solid(bm, names[0], **kw)
    for m in names[1:]:
        ob.data.materials.append(A['mat'](m))
    return ob


STRIP = [0]


def tube(points, m, r=1.0, sides=4, loop=False, section=None, side=None, ulen=None):
    """A section along the points, carried without a twist. Its UV are a straight strip (layer `pre`, mm; at most `ulen` long): a bent
    wire would take a large empty box of the atlas. r = one radius or one for each point; `section` = its own points, `side` = where
    their first axis looks at the start."""
    pts = [Vector(p) for p in points]
    n = len(pts)
    rad = list(r) if isinstance(r, (list, tuple)) else [r] * n
    sec = section or [(cos(tau * k / sides), sin(tau * k / sides)) for k in range(sides)]
    s = len(sec)
    ways = [((pts[(i + 1) % n] if loop else pts[min(i + 1, n - 1)]) - (pts[i - 1] if loop else pts[max(i - 1, 0)])).normalized() for i in range(n)]
    sd = Vector(side).normalized() if side else None
    frames = []
    for w in ways:
        sd = w.orthogonal().normalized() if sd is None else (sd - w * sd.dot(w)).normalized()
        frames.append((sd.copy(), w.cross(sd)))
    fix = 0.0
    if loop:                                 # once round, the section must meet itself
        w = ways[0]
        back = (sd - w * sd.dot(w)).normalized()
        fix = atan2(back.cross(frames[0][0]).dot(w), back.dot(frames[0][0]))
    bm = bmesh.new()
    uv, tag = bm.loops.layers.uv.new('pre'), bm.faces.layers.int.new('strip')
    STRIP[0] += 1
    rings = []
    for i, p in enumerate(pts):
        a, b = frames[i]
        q = fix * i / n
        a, b = a * cos(q) + b * sin(q), b * cos(q) - a * sin(q)
        rings.append([bm.verts.new(p + (a * x + b * y) * rad[i]) for x, y in sec])
    seg = [(pts[(i + 1) % n] - pts[i]).length for i in range(n if loop else n - 1)]
    k = min(1.0, ulen / sum(seg)) if ulen else 1.0
    us, vs = [0.0], [0.0]
    for d in seg:
        us.append(us[-1] + d * k)
    mean = sum(rad) / n
    for j in range(s):
        vs.append(vs[-1] + (Vector(sec[(j + 1) % s]) - Vector(sec[j])).length * mean)
    for i in range(len(seg)):
        a, b = rings[i], rings[(i + 1) % n]
        for j in range(s):
            f = bm.faces.new((a[j], a[(j + 1) % s], b[(j + 1) % s], b[j]))
            f[tag] = STRIP[0]
            for l, q in zip(f.loops, ((us[i], vs[j]), (us[i], vs[j + 1]), (us[i + 1], vs[j + 1]), (us[i + 1], vs[j]))):
                l[uv].uv = q
    if not loop:
        for ring, u in ((rings[0], us[0]), (rings[-1], us[-1])):
            f = bm.faces.new(ring)
            f[tag] = STRIP[0]
            for j, l in enumerate(f.loops):
                l[uv].uv = (u, vs[j])
    return solid(bm, m)


def moved(obs, xf):
    for ob in obs:
        ob.data.transform(xf)


# ----------------------------------------------------------------------------- 1: the petard

def detonator():
    """A flat tin of 60 x 18 mm: the bottom with its rim, the rolled seam under the lid, the lid with one pressed ring."""
    spin([(1.2, 0, 'zinc'), (1.2, 25, 'zinc'), (0, 26.5, 'zinc'), (0, 28.6, 'zinc'), (1.0, 29.2, 'zinc'), (13.4, 29.2, 'zinc'), (14.0, 30, 'zinc'), (15.8, 30, 'zinc'),
          (16.5, 29.1, 'lacquer'), (16.9, 26.6, 'lacquer'), (18, 25, 'lacquer'), (18, 13.5, 'lacquer'), (17.3, 12, 'lacquer'), (17.3, 0, 'lacquer')], 'Z', O, 22)
    strap = [(-6, -0.8), (6, -0.8), (6, 0.8), (-6, 0.8)]
    # soft lead, 12 mm wide: out of the wall of the tin, down to the ground, with the kinks of the hand that bent it
    tube([(24, 0, 3.0), (30, 0, 3.0), (36, 0.4, 1.6), (43, 1, 0.8), (70, 4, 0.8), (98, 5, 1.9), (124, 2, 0.8), (138, 0, 2.6)], 'lead', section=strap, side=(0, 1, 0))
    tube([(-24, 0, 3.0), (-30, 0, 3.0), (-36, -0.6, 1.6), (-43, -1.5, 0.8), (-61, -5, 1.5), (-90, -8, 0.8), (-120, -6, 0.8), (-137, -3, 3.4)], 'lead', section=strap, side=(0, 1, 0))


# ----------------------------------------------------------------------------- 6: the fuse

def fuse():
    """62 mm, the thread to -Y: the contact, its porcelain foot, the brass shell E27 with four turns, the shoulder, the fluted ring of 50 mm
    for the fingers, the cap with the window of the wire."""
    body = spin([(-31, 0, 'latun'), (-31, 4, 'latun'), (-29.5, 5.2, 'china'), (-25.5, 11, 'latun'), (-24.3, 12.2, 'latun'), (-22.5, 13.4, 'latun'), (-20.7, 12.2, 'latun'),
                 (-18.9, 13.4, 'latun'), (-17.1, 12.2, 'latun'), (-15.3, 13.4, 'latun'), (-13.5, 12.2, 'latun'), (-11.7, 13.4, 'latun'), (-9.9, 12.2, 'latun'),
                 (-5, 12.5, 'china'), (1, 25, 'china'), (18, 25, 'china'), (21, 18.5, 'china'), (29, 18, 'china'), (31, 15, 'china'), (31, 9, 'latun'), (31, 6.5, 'dark'),
                 (31, 0, 'dark')], 'Y', O, 12)
    me = body.data
    me.materials.append(A['mat']('chip'))
    hit = {}
    for v in me.vertices:
        x, y, z = v.co
        r, i = hypot(x, z), int(atan2(z, x) % tau / tau * 12)
        if 0 < y < 19 and r > 24 and i % 2:                                # six flutes
            v.co = (x * 0.93, y, z * 0.93)
        if 17 < y < 19 and r > 24 and i in (2, 3):                         # a piece broke off the edge of the ring
            k, back = ((0.90, 3.4), (0.95, 2.0))[i - 2]
            v.co = (v.co.x * k, y - back, v.co.z * k)
            hit[v.index] = 1
    for p in me.polygons:
        if p.center.y > 16.5 and any(i in hit for i in p.vertices):
            p.material_index = len(me.materials) - 1
    me.update()


# ----------------------------------------------------------------------------- 9: the tin

def tin():
    """100 x 75 mm: the two seams, the paper, the lid that hangs at the back, the nuts."""
    spin([(1.2, 0, 'tinplate'), (1.2, 35, 'rust'), (0, 36, 'rust'), (0, 37.5, 'rust'), (3, 37.5, 'rust'), (3, 36.8, 'label'), (96.5, 36.8, 'rust'), (97, 37.5, 'rust'),
          (100, 37.5, 'rust'), (100, 35, 'tinplate'), (89, 34.8, 'nutbed'), (89, 0, 'nutbed')], 'Z', O, 16)
    lid = spin([(0, 0, 'tinplate'), (0, 34.5, 'rust'), (0.6, 34.5, 'tinplate'), (0.6, 0, 'tinplate')], 'Z', (0, -2, 99.3), 12)
    for v in lid.data.vertices:                                            # the knife of the opener left a ragged edge
        a = atan2(v.co.y + 2, v.co.x)
        if hypot(v.co.x, v.co.y + 2) > 1:
            k = 1 + 0.035 * sin(a * 5 + 1) * (v.co.y > -30)
            v.co = (v.co.x * k, (v.co.y + 2) * k - 2, v.co.z + 1.2 * sin(a * 3) * (v.co.y > -30))
    lid.data.transform(turn('X', 64, (0, -35.3, 99.6)))                     # it still hangs in the seam at the back
    for i, (x, y, z, tx, ty) in enumerate([(2, -4, 88.5, 6, -5), (21, 6, 87.5, -14, 10), (-19, 9, 88, 12, 18), (-8, -21, 87.5, -20, -8), (14, -19, 88.5, 16, -14), (0, 19, 89, 10, 4)]):
        c = (x, y, z + 4)
        lathe([(0, 4.3), (0, 9.8), (8, 9.8), (8, 4.3)], 'nut', 'Z', (x, y, z), 6, closed=True, xf=turn('X', tx, c) @ turn('Y', ty, c) @ turn('Z', 23 * i, c))


# ----------------------------------------------------------------------------- 2, 3: the snare

PEG = Vector((0, -300, 0))               # where the peg goes into the ground


def peg_section(w, k=1.0):
    """A square of 35 mm that an axe made: four unequal flats at its corners, which change along the peg."""
    h = 17.5 * k
    c = [k * (q + 3.2 * sin(0.045 * w + i * 1.7)) for i, q in enumerate((6.5, 11, 5, 9))]
    return [(h, -h + c[0]), (h, h - c[1]), (h - c[1], h), (-h + c[2], h), (-h, h - c[2]), (-h, -h + c[3]), (-h + c[3], -h), (h - c[0], -h)]


def peg(lean):
    """220 mm, 120 of them over the ground; it leans away from the pull. Returns its axes and the wire wound round it."""
    m = Matrix.Translation(PEG) @ Matrix.Rotation(radians(lean), 4, 'X') @ Matrix.Rotation(radians(18), 4, 'Z')
    top = 120 / cos(radians(lean))
    skin([[m @ Vector((x, y, w)) for x, y in peg_section(w, k)] for w, k in ((-96, 0.07), (-52, 0.60), (-8, 1.0), (55, 0.97), (top - 14, 1.0), (top - 5, 1.07), (top, 0.84))], 'peg')
    wound = []
    for i in range(21):                      # two and a half turns, on the flats of the wood
        w = 62 + 16 * i / 20
        x, y = peg_section(w)[(2 + i) % 8]
        k = 1 + 1.4 / hypot(x, y)
        wound.append(m @ Vector((x * k, y * k, w)))
    out = (wound[-1] - m @ Vector((0, 0, 78))).normalized()
    wound += [wound[-1] + out * 9 + Vector((3, 0, 3)), wound[-1] + out * 21 + Vector((9, 2, 1))]      # the end stands off
    return m, wound


def knot(at, way):
    """The slip knot: the end of the wire is a small eye round the wire of the loop, twisted shut. Returns where the wire goes on."""
    way = Vector(way).normalized()
    c = at + way * 3.2
    tube([c + (way * cos(tau * i / 8) + Vector((0, 0, 1)) * sin(tau * i / 8)) * 4.3 for i in range(8)], 'strand', 1.3, 3, loop=True, ulen=20)
    tube([at + way * 6.8, at + way * 19], 'strand', [2.3, 1.9], 4)
    return at + way * 18


def twig(foot, fork, out, flat_=None):
    """A forked twig: the wire lies in the fork. `out` = from the loop outward."""
    out = Vector(out).normalized()
    up = Vector(flat_ or (0, 0, 1))
    tube([foot, foot.lerp(fork, 0.55) + out * 2.5, fork], 'bark', [3.3, 3.1, 2.9], 5)
    for s in (-1, 1):
        tube([fork - up * 3, fork + out * (7.5 * s) + up * 22], 'bark', [2.5, 1.7], 4)


def snare():
    m, wound = peg(14)

    def ring(a):                             # a hand bent this wire: the loop is not a true circle
        r = 165 + 4 * sin(3 * a + 1) + 2.5 * sin(7 * a)
        return Vector((r * cos(a), r * sin(a), 60 + 2.5 * sin(3 * a - math.pi / 2)))
    tube([ring(tau * i / 48) for i in range(48)], 'strand', 1.25, 4, loop=True, ulen=130)
    go = knot(ring(tau * 0.75), (0, -1, 0))
    tail = curve([go, Vector((3, -198, 58)), Vector((-4, -232, 62)), Vector((2, -266, 66)), wound[0]], 8)
    tube(tail + wound[1:], 'strand', 1.3, 3, ulen=130)
    for deg in (40, 140):
        at = ring(radians(deg))
        out = Vector((cos(radians(deg)), sin(radians(deg)), 0))
        fork = at - Vector((0, 0, 5.5))
        twig(Vector((at.x + 6 * out.y, at.y - 6 * out.x, -28)), fork, out)


def snare_shut():
    m, wound = peg(8)                        # the pull drew the peg up a little
    tube([Vector((55 * cos(tau * i / 24), 55 * sin(tau * i / 24), 90)) for i in range(24)], 'strand', 1.25, 4, loop=True, ulen=110)
    go = knot(Vector((0, -55, 90)), (0, -1, 0))
    tube([go, go.lerp(wound[0], 0.5), *wound], 'strand', 1.3, 3, ulen=130)
    # one twig lies where it fell
    foot, fork = Vector((152, 84, 3.3)), Vector((96, 118, 3.0))
    twig(foot, fork, (fork - foot).cross(Vector((0, 0, 1))), flat_=(fork - foot).normalized())


# ----------------------------------------------------------------------------- 4: the bait

def sack_ring(y, rx, h, ripple=0.0, lump=1.0, z0=0.0, n=24, low=True):
    """A section of the sack (x, z): round above, flat where it lies; `ripple` = the folds that the cord draws, `lump` = what is in it."""
    zc = h * 0.42
    out = []
    for i in range(n):
        t = tau * (i + 0.5) / n
        c, s = cos(t), sin(t)
        x = rx * math.copysign(abs(c) ** (2 / 2.6), c)
        z = zc + (h - zc) * s ** (2 / 2.3) if s >= 0 else zc * (1 - (-s) ** (2 / 4.5))
        k = 1 + ripple * sin(6 * t + y * 0.02) + lump * (0.028 * sin(0.045 * y + 2.1 * t) + 0.02 * sin(0.09 * y - 3.3 * t + 1))
        x, z = x * k, zc + (z - zc) * k
        out.append(Vector((x, y, z0 + (0.0 if low and z < 5 else z))))
    return out


def bait():
    """420 x 300 x 260 mm, the mouth to the front. The cord round its neck is loose: the mouth fell open."""
    rows = [(-210, 132, 34, 0, 0.5), (-200, 140, 110, 0, 1), (-178, 147, 180, 0, 1), (-140, 150, 232, 0, 1), (-85, 150, 260, 0, 1), (-30, 149, 256, 0, 1), (20, 145, 240, 0, 1),
            (65, 136, 216, 0, 1), (100, 118, 184, 0.02, 1), (128, 96, 146, 0.05, 0.7), (148, 84, 128, 0.08, 0.5), (176, 92, 126, 0.06, 0.5), (205, 100, 124, 0.035, 0.3)]
    rings = [sack_ring(*r) for r in rows] + [sack_ring(206, 93, 112, 0.035, 0.3, 6, low=False), sack_ring(165, 74, 96, 0, 0, 10, low=False)]
    skin(rings, ['jute'] * 13 + ['sackin'])
    neck = sack_ring(148, 84, 128, 0, 0.5)
    mid = Vector((0, 148, 128 * 0.42))
    tube([Vector((q.x * 1.02, 148, max(3.4, mid.z + (q.z - mid.z) * 1.02))) for q in neck[::2]], 'cord', 3.5, 5, loop=True, ulen=150)
    at = Vector((62, 148, 114))
    tube([at + Vector((-9, 0, 2)), at, at + Vector((9, 1, -3))], 'cord', [2.5, 7, 2.5], 5)                                  # the knot
    tube([at, Vector((88, 156, 92)), Vector((104, 166, 50)), Vector((112, 172, 13)), Vector((135, 190, 3.6)), Vector((172, 196, 3.6))], 'cord', 3.3, 4, ulen=90)
    tube([at, Vector((82, 142, 96)), Vector((100, 140, 66)), Vector((108, 141, 38))], 'cord', [3.3, 3.3, 3.3, 2.6], 4, ulen=60)
    # a shank of beef: the shaft in the sack, the knuckle with its two heads on the ground
    a, b = Vector((-30, 150, 48)), Vector((-52, 305, 29))
    xf = frame(a, b)
    skin([[xf @ Vector((r * (1 + k * cos(2 * tau * i / 10)) * cos(tau * i / 10), r * (1 - 0.6 * k) * sin(tau * i / 10), w)) for i in range(10)]
          for w, r, k in ((0, 19, 0), (70, 17.5, 0), (105, 19, 0), (128, 27, 0.1), (146, 38, 0.24), (160, 36, 0.24), (170, 25, 0.1), (175, 11, 0))], 'bone')
    rib = [(13 * cos(tau * i / 6), 5.5 * sin(tau * i / 6)) for i in range(6)]
    tube(curve([(28, 150, 62), (40, 195, 78), (62, 238, 80), (88, 272, 64), (104, 292, 38)], 7), 'bone', [1, 1, 1, 1, 0.95, 0.9, 0.8, 0.6], section=rib, side=(1, 0, 0), ulen=110)
    tube(curve([(58, 152, 36), (84, 200, 40), (118, 240, 30), (150, 262, 9)], 7), 'bone', [1, 1, 1, 1, 0.95, 0.9, 0.8, 0.6], section=rib, side=(1, 0, 0), ulen=110)
    # the meat lies half out of the mouth
    meat = []
    for j, f in enumerate((0.35, 0.75, 0.95, 1.0, 0.9, 0.7, 0.32)):
        x = -30 + 124 * j / 6
        ring = []
        for i in range(8):
            t = tau * (i + 0.5) / 8
            k = f * (1 + 0.12 * sin(3.1 * j + 2 * i))
            z = 32 * f + 39 * k * sin(t)
            ring.append(Vector((x + 4 * sin(i * 1.3 + j), 230 + 52 * k * cos(t) + 5 * sin(j * 1.9), 0.0 if z < 3 else z)))
        meat.append(ring)
    skin(meat, ['fat', 'beef', 'beef', 'beef', 'beef', 'fat'])


# ----------------------------------------------------------------------------- 5: the searchlight

def lamp():
    """The tripod is 850 mm high; the drum of 180 x 150 mm hangs in a bracket over it. Returns the axes of the drum."""
    for deg in (30, 150, 270):               # two legs to the front, one to the back
        u = Vector((cos(radians(deg)), sin(radians(deg)), 0))
        hinge, foot = u * 30 + Vector((0, 0, 662)), u * 340 + Vector((0, 0, 3.9))
        n = (foot - hinge).length
        leg = spin([(-10, 0, 'blackp'), (-10, 11, 'blackp'), (n * 0.56, 11, 'blackp'), (n * 0.56, 14.5, 'blackp'), (n * 0.56 + 30, 14.5, 'blackp'), (n * 0.56 + 30, 8.2, 'bare'),
                    (n - 26, 8.2, 'rubber'), (n - 26, 11.5, 'rubber'), (n, 10, 'rubber'), (n, 0, 'rubber')], 'Z', O, 8)
        leg.data.transform(frame(hinge, foot))
        box((18, 44), (-9, 9), (648, 678), 'blackp', 0, xf=Matrix.Rotation(radians(deg), 4, 'Z'))          # its lug at the hub
        bar(u * 15 + Vector((0, 0, 381)), hinge.lerp(foot, 0.42), flat(14, 3), 'bare')                   # the stay that holds it open
    for z0, z1, r, m, n in ((330, 846, 13, 'bare', 10), (368, 394, 20, 'blackp', 10), (640, 686, 33, 'blackp', 12), (826, 852, 21, 'blackp', 10)):
        spin([(z0, 0, m), (z0, r, m), (z1, r, m), (z1, 0, m)], 'Z', O, n)                                # the column, its slide, the hub, the socket
    spin([(28, 0, 'bare'), (28, 5, 'bare'), (46, 5, 'blackp'), (46, 11, 'blackp'), (60, 11, 'blackp'), (60, 0, 'blackp')], 'Y', (0, 0, 663), 6)      # the screw that holds the column
    top = HEAD.z
    ext([(-104, 850), (104, 850), (104, top + 20), (100, top + 20), (100, 854), (-100, 854), (-100, top + 20), (-104, top + 20)], 'Y', -16, 16, 'olive', 0)      # the bracket
    # the head, in its own axes: the origin on the axis of the bracket
    own = len(A['OUT'])
    spin([(-85, 0, 'olive'), (-85, 68, 'olive'), (-77, 84, 'olive'), (-64, 90, 'olive'), (50, 90, 'olive'), (50, 94.5, 'olive'), (63, 94.5, 'olive'), (65.5, 92, 'olive'),
          (65.5, 86.5, 'olive'), (58, 85.5, 'bare'), (58, 0, 'bare')], 'Y', O, 28)
    for z0 in (-38, -22, -6, 10, 26):        # the slots at its back: pressed out, open below
        bm = bmesh.new()
        v = [bm.verts.new((x, y, z)) for x in (-30, 30) for y, z in ((-84.5, z0 + 10), (-90, z0 + 1.5), (-84.5, z0))]
        for q, k in (((0, 1, 4, 3), 0), ((1, 2, 5, 4), 2), ((2, 0, 3, 5), 0), ((0, 2, 1), 0), ((3, 4, 5), 0)):
            bm.faces.new([v[i] for i in q]).material_index = k
        solid(bm, 'olive').data.materials.append(A['mat']('dark'))
    tube([(0, -52, 84), (0, -52, 108), (0, -44, 122), (0, -30, 127), (0, 22, 127), (0, 36, 122), (0, 42, 108), (0, 42, 84)], 'bare', section=[(-9, -2), (9, -2), (9, 2), (-9, 2)],
         side=(1, 0, 0))                     # the handle
    spin([(-84, 0, 'bare'), (-84, 9, 'bare'), (-100, 9, 'rubber'), (-100, 6, 'rubber'), (-108, 6, 'rubber'), (-108, 0, 'rubber')], 'Z', (0, -48, 0), 6)       # where the cable goes in
    spin([(-84, 0, 'bare'), (-84, 7, 'bare'), (-90, 7, 'bare'), (-90, 0, 'bare')], 'Y', (34, 0, -50), 6)          # the switch
    tube([(34, -88, -50), (34, -101, -44)], 'bare', [2.2, 1.8], 4)
    wing = [(-5, -6), (5, -6), (8, -1), (19, 9), (20, 15), (15, 16), (5, 7), (-5, 7), (-15, 16), (-20, 15), (-19, 9), (-8, -1)]
    for s in (-1, 1):
        spin([(s * 86, 0, 'bare'), (s * 86, 12, 'bare'), (s * 109, 12, 'bare'), (s * 109, 0, 'bare')], 'X', O, 8)
        ext(wing, 'X', s * 108, s * 114, 'bare', 0)
    xf = Matrix.Translation(HEAD) @ Matrix.Rotation(radians(TILT), 4, 'X')
    moved(A['OUT'][own:], xf)
    # the accumulator: the case, its lid, the two poles, three plugs, the strap, two catches
    box((-110, 90), (-20, 100), (0, 150), 'greyp', 2.5)
    box((-112, 92), (-22, 102), (146, 170), 'greyp', 2.0)
    for x in (-70, 50):
        spin([(168, 0, 'lead'), (168, 8, 'lead'), (181, 7, 'lead'), (181, 0, 'lead')], 'Z', (x, 40, 0), 8)
    for x in (-36, -10, 16):
        spin([(168, 0, 'rubber'), (168, 13, 'rubber'), (176, 12, 'rubber'), (176, 0, 'rubber')], 'Z', (x, 40, 0), 8)
    tube([(-110.5, 40, 118), (-113, 40, 165), (-100, 40, 190), (-60, 40, 198), (40, 40, 198), (80, 40, 190), (93, 40, 165), (90.5, 40, 118)], 'rubber',
         section=[(-8, -1.5), (8, -1.5), (8, 1.5), (-8, 1.5)], side=(0, 1, 0))
    for x in (-60, 40):
        box((x - 10, x + 10), (99, 104.5), (132, 161), 'bare', 0)
    # the cable: down beside the column, a bight on the ground, up the side of the case to the pole
    start = xf @ Vector((0, -48, -106))
    tube(curve([start, start + Vector((0, -5, -42)), (22, -50, 700), (30, -42, 520), (44, -66, 300), (78, -112, 90), (120, -128, 6), (165, -92, 4.3), (178, -30, 4.3), (150, 30, 4.3),
                (108, 50, 14), (99.5, 44, 100), (96, 42, 160), (84, 40, 183), (50, 40, 178)], 30), 'rubber', 4.5, 5, ulen=170)
    return xf


def lamp_glass(xf):
    """The glass with its upright ribs: a mesh of its own, so the game can light it."""
    r, n = 85.8, 16
    bm = bmesh.new()
    cols = []
    for k in range(n + 1):
        x = 0.985 * r * (2 * k / n - 1)
        h = sqrt(r * r - x * x)
        y = 63.8 if k % 2 else 61.6
        cols.append([bm.verts.new(q) for q in ((x, y, -h), (x, y, h), (x, 59.8, -h), (x, 59.8, h))])
    for a, b in zip(cols, cols[1:]):
        for q in ((a[0], b[0], b[1], a[1]), (a[2], a[3], b[3], b[2]), (a[1], b[1], b[3], a[3]), (a[0], a[2], b[2], b[0])):
            bm.faces.new(q)
    bm.faces.new((cols[0][0], cols[0][1], cols[0][3], cols[0][2]))
    bm.faces.new((cols[n][0], cols[n][2], cols[n][3], cols[n][1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.transform(bm, matrix=Matrix.Scale(0.001, 4) @ xf, verts=bm.verts)
    me = bpy.data.meshes.new('job_lamp_glass')
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=radians(40))
    m = bpy.data.materials.new('job_lamp_glow')
    m.use_nodes = True
    b = next(q for q in m.node_tree.nodes if q.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (0.86, 0.84, 0.74, 1)
    b.inputs['Roughness'].default_value = 0.15
    b.inputs['Emission Color'].default_value = (1, 1, 1, 1)
    b.inputs['Emission Strength'].default_value = 1.0
    me.materials.append(m)
    return link(bpy.data.objects.new('job_lamp_glass', me))


# ----------------------------------------------------------------------------- 7, 8: the doctor's bag

def bag_ring(z, hx, hy, rc, pinch=0.0, bulge=0.0):
    """A level of the bag, 22 points, from the middle of the end at +x round over +y: round corners, long sides that bulge, ends that
    fold in by `pinch`. The points 2, 20 (and 9, 13) are the seams of the end panels."""
    def arc(sx, sy, a0):
        return [Vector((sx * (hx - rc) + rc * cos(radians(a0 + 30 * i)), sy * (hy - rc) + rc * sin(radians(a0 + 30 * i)), z)) for i in range(4)]

    def side(sy):
        return [Vector((sy * -x * (hx - rc), sy * (hy + bulge * (1 - x * x)), z)) for x in (-1 / 3, 1 / 3)]
    return [Vector((hx - pinch + bulge * 0.4, 0, z))] + arc(1, 1, 0) + side(1) + arc(-1, 1, 90) + [Vector((-hx + pinch - bulge * 0.4, 0, z))] + arc(-1, -1, 180) + side(-1) + arc(1, -1, 270)


def bag_body(rows, mats):
    rings = [bag_ring(*r) for r in rows]
    mats = [mats] * (len(rows) - 1) if isinstance(mats, str) else mats
    skin(rings, mats)
    seam = [i for i, m in enumerate(mats) if m == 'hide'][-1] + 1        # the last ring of leather
    for a, b, c, d, e in ((2, 1, 0, 21, 20), (13, 12, 11, 10, 9)):       # the welt round an end panel: down, under it, up
        path = [rings[i][a] for i in range(seam, 0, -1)] + [rings[1][b], rings[1][c], rings[1][d]] + [rings[i][e] for i in range(1, seam + 1)]
        tube([q + Vector((q.x, q.y, 0)).normalized() * 0.8 for q in path], 'welt', 2.3, 4, ulen=150)
    for x in (-135, 135):                    # it stands on four brass feet
        for y in (-58, 58):
            spin([(0, 0, 'latun'), (0, 4.5, 'latun'), (2.2, 7, 'latun'), (7, 7, 'latun'), (7, 0, 'latun')], 'Z', (x, y, 0), 6)
    return rings


def bag_frame(y0, z=198.0):
    """The two jaws of the brass frame, their inner faces at +-y0; the plates of the hinge at the ends; the lock; the slide catches."""
    for s in (-1, 1):
        ext([(s * y0, z), (s * (y0 + 11.4), z), (s * (y0 + 11.9), z + 14), (s * (y0 + 8.9), z + 19), (s * y0, z + 19)], 'X', -167, 167, 'latun', 0.8)
        for x in (-52, 52):                  # the loops of a handle, at the outer edge
            box((x - 5, x + 5), tuple(sorted((s * (y0 + 7.5), s * (y0 + 15.5)))), (z + 9, z + 17), 'latun', 0)
    for x in (-100, 100):
        box((x - 12, x + 12), (y0 + 1, y0 + 10), (z + 18, z + 22.5), 'latun', 0.5)
        box((x - 3, x + 3), (y0 + 4.5, y0 + 9.5), (z + 22, z + 25.5), 'latun', 0)
    box((-20, 20), (y0 + 11, y0 + 14), (z + 3, z + 19), 'latun', 0.8)                                                      # the plate of the lock
    spin([(y0 + 13, 0, 'latun'), (y0 + 13, 4.5, 'latun'), (y0 + 18.4, 4.5, 'latun'), (y0 + 19.2, 3.4, 'latun'), (y0 + 19.2, 0, 'latun')], 'Y', (0, 0, z + 11), 6)


def bag_handle(y, lean, s, z=210.0):
    """A handle of rolled leather in the loops of one jaw; `lean` = degrees from upright, outward."""
    up = Vector((0, s * sin(radians(lean)), cos(radians(lean))))
    tube([Vector((u, y, z)) + up * v for u, v in ((-52, 0), (-51, 12), (-46, 25), (-36, 36), (-20, 43), (0, 45), (20, 43), (36, 36), (46, 25), (51, 12), (52, 0))], 'welt',
         [4.5, 5, 5.8, 6.6, 7.5, 8, 7.5, 6.6, 5.8, 5, 4.5], 8, ulen=110)


def bag():
    """340 x 180 x 220 mm, closed: the leather runs up into the frame, the end panels fold in."""
    bag_body([(5, 158, 76, 14, 0, 0), (9, 167, 83, 16, 0, 1), (24, 170, 86, 17, 0, 2), (95, 170, 86, 17, 3, 4), (140, 169.5, 84, 15, 10, 3), (172, 168, 58, 11, 20, 1),
              (190, 167, 23, 9, 12, 0), (200, 166, 10.5, 4, 2, 0)], 'hide')
    bag_frame(0.6)
    for x in (-166, 166):                    # the plate that holds the two jaws, with its rivet
        box(tuple(sorted((x, x * 1.024))), (-10, 10), (199, 215), 'latun', 0.6)
        spin([(x, 0, 'latun'), (x * 1.018, 4, 'latun'), (x * 1.037, 3.4, 'latun'), (x * 1.041, 0, 'latun')], 'X', (0, 0, 207), 6)
    ext([(-9, 216.5), (-9, 219.2), (16.6, 219.2), (16.6, 204), (14.2, 204), (14.2, 216.5)], 'X', -8, 8, 'latun', 0)      # the hasp, over the top into the lock
    for s in (-1, 1):
        bag_handle(s * 14.1, 24, s)


def bag_open():
    """The jaws stand 104 mm apart, the leather still leans in to them; inside the lining, six rolls of bandage and two bottles of brown glass."""
    bag_body([(5, 158, 76, 14, 0, 0), (9, 167, 83, 16, 0, 1), (24, 170, 86, 17, 0, 2), (95, 170, 86, 17, 0, 5), (150, 169, 84, 15, 0, 3), (188, 167.5, 70, 12, 0, 1),
              (201, 166.5, 59, 9, 0, 0), (201, 160, 52, 7, 0, 0), (122, 160, 74, 12, 0, 0)], ['hide'] * 6 + ['lining'] * 2)
    bag_frame(52.0)
    for x in (-1, 1):                        # the arms of the frame at the ends, stretched
        box(tuple(sorted((x * 160, x * 168.5))), (-54, 54), (199, 213), 'latun', 0.8)
    ext([(-56, 216.5), (-56, 219.2), (-65.6, 219.2), (-65.6, 196), (-63.2, 196), (-63.2, 216.5)], 'X', -8, 8, 'latun', 0)      # the hasp hangs down the back
    for s in (-1, 1):
        bag_handle(s * 65.5, 152, s)
    for x, y, lean in ((-100, 22, 0), (-52, -28, 9)):
        at = (x, y, 118)
        bottle = spin([(0, 0, 'amber'), (0, 20, 'amber'), (3, 22.5, 'amber'), (16, 22.5, 'plabel'), (52, 22.5, 'amber'), (66, 22.5, 'amber'), (80, 10, 'amber'), (92, 9.5, 'amber'),
                       (93, 11.5, 'amber'), (98, 11.5, 'cork'), (98, 8.5, 'cork'), (106, 8, 'cork'), (106, 0, 'cork')], 'Z', at, 10)
        bottle.data.transform(turn('Y', lean, at))
    for x, y, z, rz, rx in ((30, 26, 137, 90, 0), (52, -24, 137, 70, 0), (42, 2, 159, 84, 0), (112, 22, 145, 0, 90), (108, -26, 137, 10, 0), (-8, -8, 145, 0, 90)):
        roll = spin([(-25, 0, 'gauze'), (-25, 15, 'gauze'), (-23.5, 17, 'gauze'), (23.5, 17, 'gauze'), (25, 15, 'gauze'), (25, 0, 'gauze')], 'Y', O, 10)
        roll.data.transform(Matrix.Translation((x, y, z)) @ Matrix.Rotation(radians(rz), 4, 'Z') @ Matrix.Rotation(radians(rx), 4, 'X'))


# ----------------------------------------------------------------------------- the atlas

def seen(ob):
    """For each face: does a ray leave it? The others lie in another solid."""
    me = ob.data
    tree = BVHTree.FromPolygons([v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    g = math.pi * (3 - sqrt(5))
    dirs = [Vector((sqrt(1 - z * z) * cos(g * i), sqrt(1 - z * z) * sin(g * i), z)) for i, z in ((i, 1 - 2 * (i + 0.5) / 40) for i in range(40))]
    out = np.zeros(len(me.polygons), bool)
    for p in me.polygons:
        n, c = p.normal, p.center
        pts = [c] + [me.vertices[i].co.lerp(c, 0.15) for i in p.vertices]
        up = sorted((d for d in dirs if d.dot(n) > 0.05), key=lambda d: -d.dot(n))
        out[p.index] = any(tree.ray_cast(q + n * 2e-5, d)[0] is None for d in up for q in pts)
    return out


def unwrap(parts, share):
    """One atlas for `parts`: share(material, normal) = how large a chart is; the strips of `tube` stay straight; a chart that nobody
    sees gets a fifth of its size."""
    todo = []
    for ob in parts:
        me = ob.data
        pre = np.zeros(len(me.loops) * 2, np.float32)
        if 'pre' in me.uv_layers:
            me.uv_layers['pre'].data.foreach_get('uv', pre)
        pre = pre.reshape(-1, 2).astype(float)
        strip = np.zeros(len(me.polygons), np.int32)
        if 'strip' in me.attributes:
            me.attributes['strip'].data.foreach_get('value', strip)
            me.attributes.remove(me.attributes['strip'])
        while len(me.uv_layers):
            me.uv_layers.remove(me.uv_layers[0])
        me.uv_layers.new(name='UVMap')
        show = seen(ob)
        owner = np.empty(len(me.loops), np.int32)
        for p in me.polygons:
            owner[p.loop_start:p.loop_start + p.loop_total] = p.index
        name = lambda p: me.materials[p.material_index].name.removesuffix('_edge')
        for k in np.unique(strip[strip > 0]):
            loops = np.flatnonzero(strip[owner] == k)
            q = pre[loops] - pre[loops].min(0)
            todo.append((ob, loops, q, np.maximum(np.ptp(q, 0), 0.5), share(name(me.polygons[int(owner[loops[0]])]), None)))
        for loops, pts in A['charts'](ob):
            polys = np.unique(owner[loops])
            if strip[polys[0]]:
                continue
            p = max((me.polygons[int(i)] for i in polys), key=lambda q: q.area)
            todo.append((ob, loops, *A['flat_box'](pts), share(name(p), p.normal) * (1.0 if show[polys].any() else 0.2)))
    gap = 2

    def boxes(scale):
        return [(math.ceil(d[0] * scale * w) + gap, math.ceil(d[1] * scale * w) + gap) for _, _, _, d, w in todo]
    lo, hi, at = 0.02, 8.0, None
    while hi - lo > 0.005 or at is None:
        k = (lo + hi) / 2
        got = A['skyline'](boxes(k), SIDE - gap)
        lo, hi, at = (k, hi, got) if got else (lo, k, at)
    uv = {ob.name: np.zeros((len(ob.data.loops), 2), np.float32) for ob in parts}
    for (ob, loops, q, _, w), (x, y) in zip(todo, at):
        uv[ob.name][loops] = (q * lo * w + (x + gap, y + gap)) / SIDE
    for ob in parts:
        ob.data.uv_layers[0].data.foreach_set('uv', uv[ob.name].ravel())
    print(f'UV atlas {parts[0].name}: {len(todo)} charts, {lo:.2f} px/mm', flush=True)


SHARE = {'strand': 0.6, 'cord': 0.7, 'rubber': 0.6, 'welt': 0.7, 'bark': 0.8, 'sackin': 0.4, 'dark': 0.4, 'nutbed': 0.8, 'nut': 0.8, 'blackp': 0.75, 'bare': 0.75, 'lining': 0.6,
         'gauze': 0.7, 'amber': 0.7, 'cork': 0.6, 'lead': 0.8, 'olive': 1.15, 'hide': 1.1, 'jute': 1.1, 'lacquer': 1.2, 'label': 1.15, 'china': 1.1}


def share(m, n):
    return SHARE.get(m, 1.0) * (0.6 if n is not None and n.z < -0.9 else 1.0)          # not much for what looks at the ground


# ----------------------------------------------------------------------------- checks and pictures

def turned(ob):
    """The points where one of 20000 rays from outside meets the back of a face first."""
    me = ob.data
    tree = BVHTree.FromPolygons([v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    c = sum((Vector(b) for b in ob.bound_box), Vector()) / 8
    r = ob.dimensions.length / 2
    rng = np.random.default_rng(16)
    bad = []
    for d in rng.normal(size=(20000, 3)):
        d = Vector(d).normalized()
        side = Vector(rng.normal(size=3)).cross(d).normalized() * r * 0.8 * sqrt(rng.random())
        hit, n, _, _ = tree.ray_cast(c + d * r * 2 + side, -d)
        if hit is not None and n.dot(d) < -1e-3:
            bad.append(hit)
    return bad


def pieces(me):
    """The solids of a mesh: lists of its faces."""
    group = list(range(len(me.vertices)))

    def root(v):
        while group[v] != v:
            group[v] = group[group[v]]
            v = group[v]
        return v
    for e in me.edges:
        group[root(e.vertices[0])] = root(e.vertices[1])
    out = {}
    for p in me.polygons:
        out.setdefault(root(p.vertices[0]), []).append(p.index)
    return list(out.values())


def sound(ob, ground):
    """Open edges; solids that touch no other solid (or the ground); faces that lie in the face of another solid and look the same way."""
    me = ob.data
    count = np.zeros(len(me.edges), np.int32)
    keys = {e.key: e.index for e in me.edges}
    for p in me.polygons:
        for k in p.edge_keys:
            count[keys[k]] += 1
    parts = pieces(me)
    co = [v.co for v in me.vertices]
    trees = [BVHTree.FromPolygons(co, [tuple(me.polygons[i].vertices) for i in part]) for part in parts]
    lo = [Vector(min(co[v][k] for i in part for v in me.polygons[i].vertices) for k in range(3)) for part in parts]
    hi = [Vector(max(co[v][k] for i in part for v in me.polygons[i].vertices) for k in range(3)) for part in parts]
    n = len(parts)
    group = list(range(n + 1))               # the last one is the ground

    def root(v):
        while group[v] != v:
            v = group[v]
        return v
    for i in range(n):
        if ground and lo[i].z < 0.0008:
            group[root(i)] = root(n)
        for j in range(i):
            if all(lo[i][k] <= hi[j][k] and lo[j][k] <= hi[i][k] for k in range(3)) and root(i) != root(j) and trees[i].overlap(trees[j]):
                group[root(i)] = root(j)
    loose = len({root(i) for i in range(n)} | ({root(n)} if ground else set())) - 1
    same = 0
    for i, part in enumerate(parts):
        for f in part:
            p = me.polygons[f]
            c = p.center
            for j in range(n):
                if j != i and all(lo[j][k] - 1e-4 <= c[k] <= hi[j][k] + 1e-4 for k in range(3)):
                    at, nor, _, _ = trees[j].find_nearest(c, 5e-5)
                    same += at is not None and nor.dot(p.normal) > 0.99
    return int((count != 2).sum()), loose, same, n


# root: the middle (m), the size of the near view (m), from where, from where the side view, its size
VIEWS = {
    'job_detonator': ((0, 0, 0.006), 0.21, (-0.45, 1, 0.75), (0, -1, 0.18), 0.30),
    'job_snare': ((0, -0.07, 0.03), 0.50, (-0.75, 1, 0.8), (1, 0, 0.12), 0.56),
    'job_snare_shut': ((0, -0.13, 0.05), 0.36, (-0.75, 1, 0.8), (1, 0, 0.12), 0.48),
    'job_bait': ((0, 0.04, 0.11), 0.46, (-0.6, 1, 0.5), (1, 0, 0.08), 0.60),
    'job_lamp': ((0, 0, 0.54), 1.10, (-0.6, 1, 0.3), (1, 0, 0.0), 1.50),
    'job_fuse': ((0, 0, 0), 0.066, (-0.8, -1, 0.5), (1, 0, 0.0), 0.085),
    'job_bag': ((0, 0, 0.125), 0.34, (-0.6, 1, 0.5), (1, 0, 0.06), 0.38),
    'job_bag_open': ((0, 0, 0.115), 0.34, (-0.5, 1, 0.9), (1, 0, 0.06), 0.38),
    'job_tin': ((0, 0, 0.075), 0.17, (-0.55, 1, 0.8), (1, 0, 0.05), 0.25),
}


def shots(folder, by):
    os.makedirs(folder, exist_ok=True)
    sc, cam = bpy.context.scene, F['camera']()
    sc.render.resolution_x, sc.render.resolution_y = 720, 560
    bg = next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (0.60, 0.66, 0.74, 1), 0.75
    lights = []
    for way, power, angle in (((0.5, 0.45, 0.8), 3.0, 0.05), ((-0.6, -0.5, 0.6), 1.5, 0.3)):
        sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
        sun.data.energy, sun.data.angle = power, angle
        sun.rotation_euler = (-Vector(way)).to_track_quat('-Z', 'Y').to_euler()
        lights.append(sun)
    me = bpy.data.meshes.new('ground')
    me.from_pydata([(-5, -5, -2e-4), (5, -5, -2e-4), (5, 5, -2e-4), (-5, 5, -2e-4)], [], [(0, 1, 2, 3)])
    ground = link(bpy.data.objects.new('ground', me))
    ground.data.materials.append(bpy.data.materials.new('ground'))
    near = []
    for name, ob in by.items():
        for other in by.values():
            for o in (other, *other.children):
                o.hide_render = other is not ob
        ground.hide_render = name in HELD
        mid, size, way, side, wide = VIEWS[name]
        for kind, args in (('near', (mid, way, None, size * 2.1)), ('side', (mid, side, wide, 3.0))):
            F['look'](cam, *args)
            sc.render.filepath = os.path.join(folder, f'{name}_{kind}.png')
            bpy.ops.render.render(write_still=True)
        near.append(os.path.join(folder, f'{name}_near.png'))
    for ob in lights + [ground, cam]:
        bpy.data.objects.remove(ob, do_unlink=True)
    try:
        subprocess.run(['montage', '-label', '%t', *near, '-tile', '3x', '-geometry', '480x373+4+4', '-background', '#202428', '-fill', 'white', os.path.join(folder, 'sheet.png')],
                       check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        print('no contact sheet:', e)


ATLASES = (('job_small', (('job_detonator', detonator), ('job_fuse', fuse), ('job_tin', tin))), ('job_snare', (('job_snare', snare), ('job_snare_shut', snare_shut))),
           ('job_bait', (('job_bait', bait),)), ('job_lamp', (('job_lamp', lamp),)), ('job_bag', (('job_bag', bag),)), ('job_bag_open', (('job_bag_open', bag_open),)))


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--shots')
    a.add_argument('--only', default='')
    a.add_argument('--blend')
    a.add_argument('--fast', action='store_true')
    o = a.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    only = set(filter(None, o.only.split(',')))
    t0 = time.time()
    P['clear_scene']()
    P['FAST'] = o.fast
    if o.fast or only:
        P['TEX'] = tempfile.mkdtemp(prefix='jobkit', dir=o.shots if o.shots and os.path.isdir(o.shots) else None)
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new('World')
    sc.world.use_nodes = True
    by, paths, more, head = {}, {}, [], None
    for atlas, roots in ATLASES:
        if only and not only & {name for name, _ in roots}:
            continue
        own = []
        for i, (name, make) in enumerate(roots):
            got = make()
            head = got if name == 'job_lamp' else head
            ob = finish(name, 'part')
            del ob['role']
            ob.location.x = i                        # beside each other: they must not darken each other in the bake
            own.append(ob)
            for left in [x for x in sc.objects if x not in own and x.name not in by]:
                bpy.data.objects.remove(left, do_unlink=True)
        unwrap(own, share)
        bpy.context.view_layer.update()
        paths[atlas] = P['bake'](own, atlas, (2 * SIDE,) * 3)
        m = P['export_material'](atlas, paths[atlas])
        for ob in own:
            ob.location.x = 0
            ob.data.materials.clear()
            ob.data.materials.append(m)
            ob.data.polygons.foreach_set('material_index', [0] * len(ob.data.polygons))
            by[ob.name] = ob
    if head is not None:
        glass = lamp_glass(head)
        at = link(bpy.data.objects.new('job_lamp_at', None))
        at.location, at.rotation_euler, at['role'] = (head @ Vector((0, 62.7, 0))) / 1000, (radians(TILT), 0, 0), 'lamp'
        at.empty_display_size = 0.05
        glass.parent = at.parent = by['job_lamp']
        more += [glass, at]
    bpy.context.view_layer.update()

    bad = []
    print('\nmesh            triangles    limit   size x, y, z (mm)         lowest (mm)   turned   open edges   loose solids   faces in one plane   solids')
    for name, ob in by.items():
        d, back = ob.dimensions * 1000, turned(ob)
        wrong = len(back)
        if back:
            print('   the back of a face at (mm):', *(tuple(round(c * 1000) for c in q) for q in back[:4]))
        count = tris(ob) + sum(tris(c) for c in ob.children if c.type == 'MESH')
        gaps, loose, same, n = sound(ob, name not in HELD)
        print(f'{name:14s} {count:10d} {LIMITS[name]:8d}   {d.x:6.1f} {d.y:6.1f} {d.z:6.1f} {min(v.co.z for v in ob.data.vertices) * 1000:15.1f} {wrong:8d} {gaps:12d} {loose:14d} '
              f'{same:20d} {n:8d}')
        for fault, text in ((count > LIMITS[name], 'too many triangles'), (wrong > (10 if name == 'job_bait' else 5), f'{wrong} rays meet the back of a face'), (gaps, f'{gaps} open edges'),
                            (loose, f'{loose} solids float'), (same, f'{same} faces lie in the face of another solid')):
            if fault:
                bad.append(f'{name}: {text}')
        for x in (ob, *(c for c in ob.children if c.type == 'MESH')):
            if max(abs(v) for v in (*x.location, *x.rotation_euler)) > 0 or tuple(x.scale) != (1, 1, 1):
                bad.append(f'{x.name}: its transform is not applied')
    for atlas, maps in paths.items():
        for path in maps.values():
            img = bpy.data.images.load(path, check_existing=True)
            print(f'{os.path.basename(path):24s} {img.size[0]} x {img.size[1]}')
            if tuple(img.size) != (SIDE, SIDE):
                bad.append(f'{path}: not {SIDE} px')
    if o.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(o.blend))
    if o.shots:
        shots(o.shots, by)
    for ob in (*by.values(), *more):
        ob.hide_render = False
    if not o.fast and not only:
        path = os.path.join(P['RAW'], 'job_kit.glb')
        os.makedirs(P['RAW'], exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_extras=True, export_yup=True, export_apply=False, export_animations=False, export_tangents=False,
                                  export_image_format='AUTO')
        print(f'{path}: {os.path.getsize(path) / 1e6:.2f} MB')
    print(f'done in {time.time() - t0:.0f} s', flush=True)
    for b in bad:
        print('BAD', b)
    if bad:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

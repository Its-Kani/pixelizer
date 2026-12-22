# SPDX-License-Identifier: CC0-1.0
"""Builds demo/chest.blend: a low-poly treasure chest with a hand-painted-looking 2048 px texture.

    blender -b --factory-startup --python demo/make_chest.py

Everything is drawn by code, so the demo is free of anyone else's art (CC0).
"""

import math
import os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
N, PPM = 2048, 800                      # texture size, texture pixels per metre
W, D, B, R = 1.4, 0.9, 0.62, 0.36       # chest width, depth, body height, lid height
SEG = 8                                 # lid segments
INK = np.array([24, 17, 16.0])
WOOD, STEEL, GOLD, RED = (np.array(c, float) for c in ((142, 88, 47), (104, 112, 132), (214, 165, 62), (196, 38, 46)))


# ---------------------------------------------------------------- painting helpers
def noise(x, y, seed):
    """Smooth value noise in 0..1."""
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)

    def h(a, b):
        n = (a * 374761393 + b * 668265263 + seed * 1274126177) & 0xffffffff
        n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
        return ((n ^ (n >> 16)) & 0xffff) / 65535.0
    return ((h(xi, yi) * (1 - fx) + h(xi + 1, yi) * fx) * (1 - fy) + (h(xi, yi + 1) * (1 - fx) + h(xi + 1, yi + 1) * fx) * fy)


def cover(d, soft=1.5):
    """Antialiased inside of a signed distance in pixels."""
    return np.clip(0.5 - d / soft, 0, 1)[..., None]


def over(img, color, a):
    return img * (1 - a) + np.asarray(color, float) * a


def wood(w, h, planks, seed):
    """Horizontal boards, w x h pixels, row 0 at the bottom."""
    y, x = np.mgrid[:h, :w].astype(float)
    ph = h / planks
    wob = 5 * (noise(x / 160, y * 0 + 3, seed) - 0.5)
    k = np.clip(np.floor((y + wob) / ph), 0, planks - 1).astype(int)
    v = (y + wob) - k * ph                                    # position inside the board
    rng = np.random.default_rng(seed)
    tone = rng.uniform(0.84, 1.10, planks)[k]
    warm = rng.uniform(-5, 7, planks)[k]
    img = WOOD * tone[..., None] + warm[..., None] * np.array([1, 0.4, -0.3])
    grain = noise(x / 210, y / 5.0 + k * 31, seed + 1) * 0.6 + noise(x / 90, y / 2.6 + k * 17, seed + 2) * 0.4
    img = img * (0.86 + 0.28 * grain[..., None])
    img = img * (1 + 0.16 * np.exp(-((v - ph + 11) / 7) ** 2) - 0.26 * np.exp(-(v / 15) ** 2))[..., None]   # bevel light and shade
    for i in range(planks):                                   # long brush strokes and a few knots
        for _ in range(4):
            x0, ln, yy, am = rng.uniform(0, w), rng.uniform(140, 420), (i + rng.uniform(0.2, 0.8)) * ph, rng.uniform(3, 9)
            t = (x - x0) / ln
            d = np.abs(y - yy - am * np.sin(t * 5 + i)) - 2.4 * np.sqrt(np.clip(4 * t * (1 - t), 0, 1))
            img = over(img, INK * 1.6, cover(np.where((t > 0) & (t < 1), d, 9)) * 0.55)
        if rng.random() < 0.6:
            cx, cy = rng.uniform(60, w - 60), (i + 0.5) * ph
            r = np.hypot((x - cx) / 1.9, y - cy)
            img = over(img, WOOD * 0.55, cover(r - 11) * 0.8)
            img = over(img, INK, cover(np.abs(r - 13) - 1.8) * 0.8)
    img = over(img, INK, cover(np.minimum(v, ph - v) - 3.4))  # gaps between boards
    return img


def rivet(img, x, y, cx, cy, r, metal):
    d = np.hypot(x - cx, y - cy)
    lit = 0.95 + 0.45 * np.clip(((x - cx) * -0.5 + (y - cy) * 0.8) / r, -1, 1)
    img = over(img, metal[None, None] * lit[..., None], cover(d - r))
    img = over(img, [255, 250, 235], cover(np.hypot(x - cx + r * 0.32, y - cy - r * 0.36) - r * 0.22) * 0.8)
    return over(img, INK, cover(np.abs(d - r) - 2.6))


def band(img, c0, c1, vertical, metal, rivets, seed):
    """Metal strap from c0 to c1 across the whole panel."""
    h, w = img.shape[:2]
    y, x = np.mgrid[:h, :w].astype(float)
    a, b = (x, y) if vertical else (y, x)
    t = (a - c0) / (c1 - c0)
    d = np.maximum(c0 - a, a - c1)
    lit = 1.12 - 0.42 * np.clip(t, 0, 1) if vertical else 0.74 + 0.42 * np.clip(t, 0, 1)
    face = metal[None, None] * (lit * (0.90 + 0.2 * noise(x / 30, y / 30, seed)))[..., None]
    img = img * (1 - 0.35 * np.exp(-(np.clip(d, 0, None) / 13) ** 2))[..., None]
    img = over(img, face, cover(d))
    img = over(img, metal * 1.45, cover(np.abs(a - (c0 + 10 if vertical else c1 - 10)) - 2.2) * 0.8)
    rng = np.random.default_rng(seed)
    for _ in range(7):                                        # scratches
        p, q, ln = rng.uniform(c0 + 14, c1 - 14), rng.uniform(0, h if vertical else w), rng.uniform(14, 46)
        s = np.clip((b - q) / ln, 0, 1)
        img = over(img, metal * 0.55, cover(np.hypot(a - p - 8 * s, b - q - s * ln) - 1.7) * 0.8 * (d < -6)[..., None])
    img = over(img, INK, cover(np.abs(d) - 3.6))
    mid, r = (c0 + c1) / 2, (c1 - c0) * 0.17
    for q in rivets:
        img = rivet(img, x, y, mid if vertical else q, q if vertical else mid, r, metal * 1.15)
    return img


def frame(img, width=5.0):
    h, w = img.shape[:2]
    y, x = np.mgrid[:h, :w].astype(float)
    return over(img, INK, cover(np.minimum.reduce([x, y, w - x, h - y]) - width))


def light(img, bottom, top):
    h = img.shape[0]
    return img * np.linspace(bottom, top, h)[:, None, None]


# ---------------------------------------------------------------- panels
def straps(img, seed, rows):
    w = img.shape[1]
    for i, c in enumerate((0.20, 0.80)):
        img = band(img, w * c - 48, w * c + 48, True, STEEL, rows, seed + i)
    return img


def front(seed, h):
    w = int(W * PPM)
    img = straps(wood(w, h, 4, seed), seed + 5, (h * 0.18, h * 0.50, h * 0.82))
    img = band(img, h - 58, h + 6, False, STEEL, (w * 0.05, w * 0.36, w * 0.64, w * 0.95), seed + 9)
    img = band(img, -6, 46, False, STEEL, (w * 0.05, w * 0.35, w * 0.65, w * 0.95), seed + 11)
    return frame(light(img, 0.72, 1.04))


def side(seed, h):
    w = int(D * PPM)
    img = wood(w, h, 4, seed)
    img = band(img, h - 58, h + 6, False, STEEL, (w * 0.08, w * 0.5, w * 0.92), seed + 2)
    img = band(img, -6, 46, False, STEEL, (w * 0.08, w * 0.5, w * 0.92), seed + 3)
    y, x = np.mgrid[:h, :w].astype(float)                     # iron ring handle
    r = np.hypot((x - w / 2) / 1.25, y - h * 0.50)
    img = img * (1 - 0.30 * np.exp(-(np.clip(np.abs(r - 60) - 12, 0, None) / 12) ** 2))[..., None]
    img = over(img, STEEL * 1.05, cover(np.abs(r - 60) - 12) * (y < h * 0.56)[..., None])
    img = over(img, INK, cover(np.abs(np.abs(r - 60) - 12) - 2.8) * (y < h * 0.56)[..., None])
    for sx in (-1, 1):
        img = rivet(img, x, y, w / 2 + sx * 75, h * 0.56, 20, STEEL * 1.2)
    return frame(light(img, 0.66, 0.94))


def lid():
    w, h = int(W * PPM), arc_px
    img = straps(wood(w, h, 9, 40), 45, [h * q for q in (0.06, 0.22, 0.38, 0.5, 0.62, 0.78, 0.94)])
    img = band(img, -8, 40, False, STEEL, (w * 0.05, w * 0.35, w * 0.65, w * 0.95), 50)
    img = band(img, h - 40, h + 8, False, STEEL, (w * 0.05, w * 0.35, w * 0.65, w * 0.95), 51)
    t = np.linspace(0, math.pi, h)
    sun = np.clip(np.cos(t) * -0.30 * -1 + np.sin(t) * 0.95, 0, 1)          # brighter on top, a bit toward the front
    return frame(img * (0.62 + 0.50 * sun)[:, None, None])


def cap(seed):
    """Half-disc side of the lid."""
    w, h = int(D * PPM), int(R * PPM)
    img = wood(w, h, 3, seed)
    y, x = np.mgrid[:h, :w].astype(float)
    r = np.hypot((x - w / 2) / (w / 2), y / h)
    dist = (r - 0.89) * h
    img = over(img, STEEL * 0.95, cover(-dist))
    img = over(img, INK, cover(np.abs(dist) - 3.4))
    for a in np.linspace(0.12, 0.88, 7) * math.pi:
        img = rivet(img, x, y, w / 2 - math.cos(a) * w / 2 * 0.945, math.sin(a) * h * 0.945, 11, STEEL * 1.15)
    img = over(img, INK, cover((1.0 - r) * h - 5))
    return frame(light(img, 0.70, 1.0))


def lock():
    """Golden plate with a keyhole and a red gem."""
    w, h = 220, 300
    y, x = np.mgrid[:h, :w].astype(float)
    img = GOLD[None, None] * (0.80 + 0.34 * (y / h) + 0.14 * (noise(x / 26, y / 26, 7) - 0.5))[..., None]
    img = over(img, GOLD * 1.35, cover(np.abs(np.minimum.reduce([x, y, w - x, h - y]) - 17) - 3) * 0.9)
    img = over(img, INK, cover(np.abs(np.minimum.reduce([x, y, w - x, h - y]) - 25) - 2.2) * 0.8)
    d = np.minimum(np.hypot(x - w / 2, y - 112) - 21, np.maximum(np.abs(x - w / 2) - 10 - (112 - y) * 0.12, np.abs(y - 82) - 34))
    img = over(img, INK, cover(d))
    g = np.hypot(x - w / 2, y - 214)
    shine = 0.62 + 0.75 * np.clip(((y - 214) * 0.8 - (x - w / 2) * 0.5) / 42 * 0.5 + 0.5, 0, 1)
    img = over(img, RED[None, None] * shine[..., None], cover(g - 40))
    img = over(img, [255, 214, 206], cover(np.hypot((x - w / 2 + 13), (y - 229) * 1.3) - 9))
    img = over(img, INK, cover(np.abs(g - 40) - 4.5))
    return frame(img, 6)


# ---------------------------------------------------------------- atlas
angles = np.linspace(0, math.pi, SEG + 1)
ring = np.stack([-np.cos(angles) * D / 2, np.sin(angles) * R], 1)           # y, z of the lid profile, front to back
steps = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
arc_px = int(round(steps[-1] * PPM))
atlas = np.tile(WOOD * 0.6, (N, N, 1)).astype(float)
rects, body = {}, int(B * PPM)


def place(name, img, x, y):
    h, w = img.shape[:2]
    pad = np.pad(img, ((6, 6), (6, 6), (0, 0)), mode='edge')
    y0, x0 = max(y - 6, 0), max(x - 6, 0)
    y1, x1 = min(y + h + 6, N), min(x + w + 6, N)
    atlas[y0:y1, x0:x1] = pad[y0 - y + 6:y1 - y + 6, x0 - x + 6:x1 - x + 6]
    rects[name] = (x, y, w, h)


place('front', front(3, body), 10, 10)
place('back', front(21, body), 10, 520)
place('lid', lid(), 10, 1030)
place('left', side(60, body), 1160, 10)
place('right', side(71, body), 1160, 520)
place('capl', cap(80), 1160, 1030)
place('capr', cap(91), 1160, 1336)
place('lock', lock(), 1160, 1650)
place('bottom', light(wood(560, 300, 3, 99), 0.5, 0.5), 1400, 1650)


# ---------------------------------------------------------------- mesh
verts, faces, uvs = [], [], []


def quad(points, rect, u0=0.0, v0=0.0, u1=1.0, v1=1.0):
    x, y, w, h = rects[rect]
    base = len(verts)
    verts.extend(points)
    faces.append(tuple(range(base, base + 4)))
    uvs.extend(((x + w * u) / N, (y + h * v) / N) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))


X, Y = W / 2, D / 2
quad([(-X, -Y, 0), (X, -Y, 0), (X, -Y, B), (-X, -Y, B)], 'front')
quad([(X, Y, 0), (-X, Y, 0), (-X, Y, B), (X, Y, B)], 'back')
quad([(-X, Y, 0), (-X, -Y, 0), (-X, -Y, B), (-X, Y, B)], 'left')
quad([(X, -Y, 0), (X, Y, 0), (X, Y, B), (X, -Y, B)], 'right')
quad([(-X, Y, 0), (X, Y, 0), (X, -Y, 0), (-X, -Y, 0)], 'bottom')
O = 0.03                                                       # the lid sticks out a little
for i in range(SEG):
    (ya, za), (yb, zb) = ring[i] * (1 + O), ring[i + 1] * (1 + O)
    quad([(-X - O, ya, B + za), (X + O, ya, B + za), (X + O, yb, B + zb), (-X - O, yb, B + zb)], 'lid',
         0, steps[i] / steps[-1], 1, steps[i + 1] / steps[-1])
for name, sx in (('capl', -1), ('capr', 1)):
    x, y, w, h = rects[name]
    pts = ring if sx < 0 else ring[::-1]
    order = pts[::-1]
    base = len(verts)
    verts.extend((sx * (X + O), py * (1 + O), B + pz * (1 + O)) for py, pz in order)
    faces.append(tuple(range(base, base + len(order))))
    uvs.extend(((x + w * (0.5 - sx * -1 * py / D)) / N, (y + h * pz / R) / N) for py, pz in order)
quad([(X + O, -Y * (1 + O), B), (-X - O, -Y * (1 + O), B), (-X - O, Y * (1 + O), B), (X + O, Y * (1 + O), B)], 'bottom')
lx, lz0, lz1, ly0, ly1 = 0.115, B - 0.21, B + 0.10, -Y - 0.075, -Y
quad([(-lx, ly0, lz0), (lx, ly0, lz0), (lx, ly0, lz1), (-lx, ly0, lz1)], 'lock')
quad([(lx, ly0, lz0), (lx, ly1, lz0), (lx, ly1, lz1), (lx, ly0, lz1)], 'lock', 0.02, 0, 0.09, 1)
quad([(-lx, ly1, lz0), (-lx, ly0, lz0), (-lx, ly0, lz1), (-lx, ly1, lz1)], 'lock', 0.02, 0, 0.09, 1)
quad([(-lx, ly0, lz1), (lx, ly0, lz1), (lx, ly1, lz1), (-lx, ly1, lz1)], 'lock', 0, 0.92, 1, 0.99)
quad([(-lx, ly1, lz0), (lx, ly1, lz0), (lx, ly0, lz0), (-lx, ly0, lz0)], 'lock', 0, 0.01, 1, 0.08)

bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new("Chest")
me.from_pydata(verts, [], faces)
layer = me.uv_layers.new(name="UVMap")
layer.uv.foreach_set('vector', np.array(uvs, np.float32).ravel())
me.validate()
obj = bpy.data.objects.new("Chest", me)
bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
obj.select_set(True)

img = bpy.data.images.new("chest_color", N, N, alpha=False)
rgba = np.concatenate([np.clip(atlas / 255, 0, 1), np.ones((N, N, 1))], 2).astype(np.float32)
img.pixels.foreach_set(rgba.ravel())
img.update()
img.pack()

mat = bpy.data.materials.new("Chest")
mat.use_nodes = True
tree = mat.node_tree
tree.nodes.clear()
tex, em, out = (tree.nodes.new(t) for t in ('ShaderNodeTexImage', 'ShaderNodeEmission', 'ShaderNodeOutputMaterial'))
tex.image = img
tex.location, em.location, out.location = (-300, 0), (0, 0), (200, 0)
tree.links.new(tex.outputs['Color'], em.inputs['Color'])
tree.links.new(em.outputs['Emission'], out.inputs['Surface'])
tree.nodes.active = tex
me.materials.append(mat)
bpy.context.scene.view_settings.view_transform = 'Standard'
for screen in bpy.data.screens:                                # file browsers remember the home folder of whoever saves
    for area in screen.areas:
        for space in area.spaces:
            if space.type == 'FILE_BROWSER' and space.params:
                space.params.directory = b"-" * 700           # wipes the whole buffer, not only its start
                space.params.directory = b"//"
path = os.path.join(HERE, "chest.blend")
bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, copy=True)       # copy: no local path inside the file
print("DEMO", path, os.path.getsize(path) // 1024, "KB", len(me.polygons), "faces")

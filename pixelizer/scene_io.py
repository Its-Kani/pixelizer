# SPDX-License-Identifier: GPL-3.0-or-later
"""Everything that talks to Blender data: reading images and meshes, swapping images in materials, writing results."""

import itertools
import math
import os
import re
import zlib

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import core
from .i18n import say

SRC = "pixelizer_source"        # on baked images: the original image they were made from
PREVIEW = "pixelizer_preview"   # on the preview image: its original
PREV_IMAGE = "pixelizer_prev"   # on nodes while the preview is shown: what was there before
PREV_INTERP = "pixelizer_interp"
MATCH = "pixelizer_match"     # on palettes made from a result: the colours before any manual edits
MAX_SOURCE = 2048               # larger originals are averaged down first, it is plenty for pixel art


# ---------------------------------------------------------------- images and nodes
def original_of(img):
    """The original behind a baked image (or the image itself)."""
    if img is None:
        return None
    for key in (SRC, PREVIEW):
        if isinstance(img.get(key), bpy.types.Image):
            return img[key]
    return img


def is_ours(img):
    return SRC in img or PREVIEW in img


def preview_of(src):
    return next((i for i in bpy.data.images if i.get(PREVIEW) == src), None)


def family(src):
    """The original, everything baked from it and its preview."""
    return {i.name for i in bpy.data.images if src in (i, i.get(SRC), i.get(PREVIEW))}


def image_nodes():
    """(material, node) for every Image Texture node, also inside node groups."""
    for mat in bpy.data.materials:
        if mat.node_tree is None:
            continue
        stack, seen = [mat.node_tree], set()
        while stack:
            tree = stack.pop()
            if tree.as_pointer() in seen:
                continue
            seen.add(tree.as_pointer())
            for node in tree.nodes:
                if node.bl_idname == 'ShaderNodeTexImage':
                    yield mat, node
                elif node.type == 'GROUP' and node.node_tree:
                    stack.append(node.node_tree)


def nodes_using(names):
    return [(m, n) for m, n in image_nodes() if n.image and n.image.name in names]


def _swap_in_place(window, area, space, img):
    """Shows another picture in a visible image editor without the view jumping when the sizes differ."""
    old, region = space.image, next((r for r in area.regions if r.type == 'WINDOW'), None)
    a, b = tuple(old.size), tuple(img.size)
    if region is None or a == b or not (all(a) and all(b)):
        space.image = img
        return
    u, v = region.view2d.region_to_view(region.width / 2, region.height / 2)
    zoom = space.zoom_percentage
    space.image = img
    try:
        with bpy.context.temp_override(window=window, area=area, region=region, space_data=space):
            bpy.ops.image.view_all()                          # known state: centred, then back to the same spot
            bpy.ops.image.view_pan(offset=((u - 0.5) * b[0], (v - 0.5) * b[1]))
        space.zoom_percentage = zoom * a[0] / b[0]
    except RuntimeError:
        pass


_followers = {}                # areas that were switched to the preview -> its size


def swap_editors(names, img, hidden=False):
    """Image editors that show one of `names` switch to `img`. `hidden` also covers editors in other workspaces."""
    for wm in bpy.data.window_managers:
        for win in wm.windows:
            for area in win.screen.areas:
                space = area.spaces.active
                if space.type == 'IMAGE_EDITOR' and space.image and space.image.name in names and space.image != img:
                    _swap_in_place(win, area, space, img)
                    if PREVIEW in img:
                        _followers[area.as_pointer()] = img.size[0]
    if hidden:
        for screen in bpy.data.screens:
            for area in screen.areas:
                for space in area.spaces:
                    if space.type == 'IMAGE_EDITOR' and space.image and space.image.name in names:
                        space.image = img


def heal_editors():
    """Undo can delete the preview image while an editor still shows it: give that editor the original back."""
    for wm in bpy.data.window_managers:
        for win in wm.windows:
            for area in win.screen.areas:
                if area.as_pointer() in _followers and area.type == 'IMAGE_EDITOR' and area.spaces.active.image is None:
                    s = win.scene.pixelizer
                    img = preview_of(s.source) if s.source and s.preview else s.source
                    if img and img.size[0]:
                        area.spaces.active.image = img
                        area.spaces.active.zoom_percentage *= _followers[area.as_pointer()] / img.size[0]


def redraw():
    for wm in bpy.data.window_managers:
        for win in wm.windows:
            for area in win.screen.areas:
                if area.type in {'VIEW_3D', 'IMAGE_EDITOR', 'NODE_EDITOR'}:
                    area.tag_redraw()


def image_from_object(obj):
    """Best guess for 'the texture of this model': the active image node, else the first colour image."""
    if obj is None or obj.type != 'MESH':
        return None
    mats = [obj.active_material] + [s.material for s in obj.material_slots]
    for mat in mats:
        if mat is None or mat.node_tree is None:
            continue
        active = mat.node_tree.nodes.active
        if active and active.bl_idname == 'ShaderNodeTexImage' and active.image:
            return original_of(active.image)
        found = [n.image for m, n in image_nodes() if m == mat and n.image]
        colour = [i for i in found if i.colorspace_settings.name != 'Non-Color']
        if colour or found:
            return original_of((colour or found)[0])
    return None


def find_model(context):
    """Texture of the active object, else of the selected ones, else of the only textured model in the scene."""
    img = image_from_object(context.object)
    if img:
        return img
    for objs in (context.selected_objects, context.scene.objects):
        found = {i.name: i for i in map(image_from_object, objs) if i}
        if len(found) == 1:
            return next(iter(found.values()))
    return None


def read_image(img):
    """(rgb sRGB, alpha or None) as float32, reduced to MAX_SOURCE if needed."""
    W, H = img.size
    ch = img.channels
    if W * H == 0 or ch == 0:
        raise ValueError(say("The image has no pixels"))
    px = np.empty(W * H * ch, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, ch)
    if max(W, H) > MAX_SOURCE:
        f = MAX_SOURCE / max(W, H)
        h2, w2 = max(1, round(H * f)), max(1, round(W * f))
        n = core.cell_sum(np.ones((H, W), np.float32), h2, w2)
        px = core.cell_sum(px, h2, w2) / n[..., None]
    rgb = px[..., :3] if ch >= 3 else np.repeat(px[..., :1], 3, 2)
    if img.is_float:
        rgb = core.linear_to_srgb(rgb).astype(np.float32)
    alpha = px[..., 3] if ch == 4 else None
    if alpha is not None and float(alpha.min()) > 0.996:
        alpha = None
    return rgb, alpha


def write_image(img, rgb, alpha):
    H, W = rgb.shape[:2]
    a = np.ones((H, W, 1), np.float32) if alpha is None else alpha[..., None].astype(np.float32)
    img.pixels.foreach_set(np.concatenate([rgb, a], 2).astype(np.float32).ravel())
    img.update()


# ---------------------------------------------------------------- meshes
def _uv_layer(node, me):
    """UV map used by an image node; None when the coordinates are not plain UVs."""
    links = node.inputs['Vector'].links
    if links:
        frm = links[0].from_node
        if frm.bl_idname == 'ShaderNodeUVMap' and frm.uv_map:
            return me.uv_layers.get(frm.uv_map)
        if frm.bl_idname not in {'ShaderNodeUVMap', 'ShaderNodeTexCoord'} or \
                (frm.bl_idname == 'ShaderNodeTexCoord' and links[0].from_socket.identifier != 'UV'):
            return None
    return next((u for u in me.uv_layers if u.active_render), me.uv_layers.active)


def read_meshes(scene, names):
    """Triangles of all scene objects whose material uses one of the images: uv, positions, normals (world space).
    None means the texture is not mapped by plain UVs, so the whole picture counts."""
    by_mat = {}
    for mat, node in nodes_using(names):
        by_mat.setdefault(mat.name, node)
    uvs, cos, nos = [], [], []
    for obj in scene.objects:
        if obj.type != 'MESH':
            continue
        slots = {i: by_mat[s.material.name] for i, s in enumerate(obj.material_slots) if s.material and s.material.name in by_mat}
        if not slots:
            continue
        me, tmp = obj.data, None
        if me.is_editmode:                                    # mesh data is locked in Edit Mode: read a copy
            bm = bmesh.from_edit_mesh(me).copy()
            tmp = bpy.data.meshes.new("pixelizer_tmp")
            bm.to_mesh(tmp)
            bm.free()
            me = tmp
        try:
            me.calc_loop_triangles()
            n = len(me.loop_triangles)
            if n == 0:
                continue
            tl, tv, tm = np.empty(n * 3, np.int32), np.empty(n * 3, np.int32), np.empty(n, np.int32)
            me.loop_triangles.foreach_get('loops', tl)
            me.loop_triangles.foreach_get('vertices', tv)
            me.loop_triangles.foreach_get('material_index', tm)
            tm = np.clip(tm, 0, max(len(obj.material_slots) - 1, 0))
            co = np.empty(len(me.vertices) * 3, np.float32)
            me.vertices.foreach_get('co', co)
            no = np.empty(len(me.loops) * 3, np.float32)
            me.corner_normals.foreach_get('vector', no)
            mw = np.array(obj.matrix_world, np.float64)
            co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
            no = no.reshape(-1, 3) @ np.linalg.pinv(mw[:3, :3])
            no /= np.maximum(np.linalg.norm(no, axis=1, keepdims=True), 1e-9)
            for slot, node in slots.items():
                layer = _uv_layer(node, me)
                if layer is None:
                    return None
                uv = np.empty(len(me.loops) * 2, np.float32)
                layer.uv.foreach_get('vector', uv)
                k = np.nonzero(tm == slot)[0]
                loops = tl.reshape(-1, 3)[k]
                uvs.append(uv.reshape(-1, 2)[loops])
                cos.append(co[tv.reshape(-1, 3)[k]])
                nos.append(no[loops])
        finally:
            if tmp is not None:
                bpy.data.meshes.remove(tmp)
    if not uvs:
        return None
    return tuple(np.concatenate(a).astype(np.float32) for a in (uvs, cos, nos))


def fingerprint(mesh):
    if mesh is None:
        return 0
    key = 1
    for a in mesh:
        key = zlib.crc32(np.ascontiguousarray(a).tobytes(), key)
    return key


# ---------------------------------------------------------------- shading
def _sphere(n):
    i = np.arange(n) + 0.5
    phi, z = i * math.pi * (3 - math.sqrt(5)), 1 - 2 * i / n
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(phi), r * np.sin(phi), z], 1)


def normal_map(mesh, W, H):
    """Average world normal of every target pixel."""
    uv, _co, no = mesh
    big, m = core.attributes(uv, no, W * 2, H * 2)
    s = core.cell_sum(big * m[..., None], H, W)
    return s / np.maximum(np.linalg.norm(s, axis=2, keepdims=True), 1e-6)


def occlusion_map(mesh, W, H, limit=128, rays=72):
    """Soft shadows in creases (0 = closed, 1 = open): rays from a coarse grid of texels, smoothed up to W x H."""
    uv, co, no = mesh
    f = min(1.0, limit / max(W, H))
    w, h = max(1, round(W * f)), max(1, round(H * f))
    data, m = core.attributes(uv, np.concatenate([co, no], 2), w * 2, h * 2)
    pick = np.stack([m[y::2, x::2] for y in (0, 1) for x in (0, 1)], 2)
    sub = np.stack([data[y::2, x::2] for y in (0, 1) for x in (0, 1)], 2)
    have = pick.any(2)
    ys, xs = np.nonzero(have)
    first = pick[ys, xs].argmax(1)
    P, N = sub[ys, xs, first, :3].astype(np.float64), sub[ys, xs, first, 3:].astype(np.float64)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    size = float(np.linalg.norm(co.reshape(-1, 3).max(0) - co.reshape(-1, 3).min(0)))
    reach, eps = size * 0.12, size * 0.0015
    tris = np.arange(len(co) * 3).reshape(-1, 3)
    bvh = BVHTree.FromPolygons(co.reshape(-1, 3).tolist(), tris.tolist(), all_triangles=True)
    dirs = _sphere(rays)
    vecs = [Vector(d) for d in dirs]
    cosines = N @ dirs.T
    out = np.ones(len(P))
    cast = bvh.ray_cast
    for i in range(len(P)):
        start = Vector(P[i] + N[i] * eps)
        hit = tot = 0.0
        for j in np.nonzero(cosines[i] > 0.08)[0]:
            c = cosines[i, j]
            tot += c
            d = cast(start, vecs[j], reach)[3]
            if d is not None:
                hit += c * (1.0 - d / reach)
        out[i] = 1.0 - hit / max(tot, 1e-6)
    ao = np.ones((h, w), np.float32)
    ao[ys, xs] = out
    v = have.astype(np.float32)
    iy, ix = np.arange(H) * h // H, np.arange(W) * w // W
    ao, v = (ao * v)[iy][:, ix], v[iy][:, ix]
    for _ in range(2):
        ao, v = core.box3(ao), core.box3(v)
    return np.where(v > 1e-3, ao / np.maximum(v, 1e-3), 1.0)


# ---------------------------------------------------------------- the job itself, with caches
_cache = {}
_serial = itertools.count()


def clear_cache():
    _cache.clear()


def _cached(name, key, make):
    hit = _cache.get(name)
    if hit is None or hit[0] != key:
        _cache[name] = None                                   # free the old arrays first
        _cache[name] = hit = (key, make())
    return hit[1]


def target_size(src, s):
    n = int(s.size_custom if s.size == 'CUSTOM' else s.size)
    W, H = src.size
    k = n / max(W, H)
    return max(1, round(W * k)), max(1, round(H * k))


def palette_is_linear():
    return bpy.types.PaletteColor.bl_rna.properties['color'].subtype == 'COLOR'


def read_palette(pal):
    c = np.array([tuple(p.color)[:3] for p in pal.colors], np.float64).reshape(-1, 3)
    return core.linear_to_srgb(c) if palette_is_linear() else c


def compute(scene, s, fresh=False):
    """Runs the pipeline for the current settings. Returns (rgb, alpha or None, palette)."""
    src = s.source
    if src is None:
        raise ValueError(say("Choose a texture first"))
    if fresh:
        _cache.pop('image', None)
    names = family(src)
    mesh = read_meshes(scene, names)
    mark = fingerprint(mesh)

    def load():
        rgb, alpha = read_image(src)
        return core.srgb_to_oklab(rgb), alpha, next(_serial)
    lab, alpha, stamp = _cached('image', (src.name, tuple(src.size)), load)
    H0, W0 = lab.shape[:2]

    def cover():
        cov = np.ones((H0, W0), bool) if mesh is None else core.coverage(mesh[0], W0, H0)
        if not cov.any():
            cov[:] = True
        return cov
    cov = _cached('cover', (mark, W0, H0), cover)
    W, H = target_size(src, s)

    def reduce():
        solid = cov if alpha is None else cov & (alpha > 0.1)
        return core.reduce_cells(lab, solid if solid.any() else cov, W, H)
    cells = _cached('cells', (stamp, mark, W, H), reduce)
    cut = None
    if alpha is not None:                                     # hard edge, like on old consoles
        if W <= W0 and H <= H0:
            mean = core.cell_sum(alpha, H, W) / core.cell_sum(np.ones_like(alpha), H, W)
        else:
            mean = alpha[np.arange(H) * H0 // H][:, np.arange(W) * W0 // W]
        cut = (mean >= 0.5).astype(np.float32)

    shade = None
    if s.use_shading and mesh is not None and (s.shade_ao > 0 or s.shade_light > 0):
        shade = np.ones((H, W), np.float32)
        if s.shade_ao > 0:
            ao = _cached('ao', (mark, W, H), lambda: occlusion_map(mesh, W, H))
            shade *= 1.0 - 0.9 * s.shade_ao * (1.0 - ao)      # creases only get darker
        if s.shade_light > 0:
            nm = _cached('normals', (mark, W, H), lambda: normal_map(mesh, W, H))
            d = np.array(s.light_dir)
            shade *= 1.0 + 0.40 * s.shade_light * (nm @ (d / max(np.linalg.norm(d), 1e-6)) - 0.15)

    pal = match = None
    if s.palette_mode == 'OWN':
        if s.palette is None or len(s.palette.colors) == 0:
            raise ValueError(say("The custom palette has no colors"))
        pal = read_palette(s.palette)
        if MATCH in s.palette:
            match = np.array(s.palette[MATCH], np.float64).reshape(-1, 3)
    rgb, used, _valid = core.pixelize(
        cells, colors=s.colors, lines=s.lines, clean=s.thin_lines, rare=s.rare, dither=int(s.dither), amount=s.dither_amount,
        orphans=s.orphans, brightness=s.brightness, contrast=s.contrast, saturation=s.saturation, shade=shade, palette=pal,
        match=match, psx=s.psx_color, padding=max(4, max(W, H) // 32))
    return rgb, cut, used


# ---------------------------------------------------------------- preview on the model
def show_preview(s, rgb, alpha):
    src = s.source
    H, W = rgb.shape[:2]
    img = preview_of(src)
    if img is not None and img.is_dirty:                      # somebody painted on the preview: never lose that
        keep = img.copy()
        keep.name = f"{base_name(src)}_edited"
        del keep[PREVIEW]
        keep.use_fake_user = True
        keep.pack()
    if img is not None and (tuple(img.size) != (W, H) or img.channels != 4):
        old, img = img, None
        del old[PREVIEW]
    else:
        old = None
    if img is None:
        img = bpy.data.images.new("Pixelizer Preview", W, H, alpha=True)
        img[PREVIEW] = src
        if old is not None:
            swap_editors({old.name}, img)
            old.user_remap(img)
            bpy.data.images.remove(old)
    write_image(img, rgb, alpha)
    img.pack()                                                # survives saving the .blend with the preview switched on
    for _mat, node in nodes_using(family(src) - {img.name}):
        if node.id_data.library is None:
            node[PREV_IMAGE] = node.image.name
            node[PREV_INTERP] = node.interpolation
            node.image = img
            node.interpolation = 'Closest'
    swap_editors(family(src) - {img.name}, img)
    redraw()
    return img


def hide_preview(src):
    """Puts back whatever the materials had before the preview."""
    img = preview_of(src)
    if img is None:
        return
    back = None
    for _mat, node in nodes_using({img.name}):
        prev = bpy.data.images.get(node.get(PREV_IMAGE, "")) or src
        node.image = prev
        node.interpolation = node.get(PREV_INTERP, 'Linear')
        for k in (PREV_IMAGE, PREV_INTERP):
            if k in node:
                del node[k]
        back = back or prev
    swap_editors({img.name}, back or src, hidden=True)
    if img.is_dirty:
        img.name = f"{base_name(src)}_edited"
        del img[PREVIEW]
        img.use_fake_user = True
        img.pack()
    else:
        bpy.data.images.remove(img)
    redraw()


def restore_original(src):
    hide_preview(src)
    n = 0
    for _mat, node in nodes_using(family(src) - {src.name}):
        if node.id_data.library is None:
            node.interpolation = node.image.get(PREV_INTERP, 'Linear')
            node.image = src
            n += 1
    swap_editors(family(src), src, hidden=True)
    redraw()
    return n


# ---------------------------------------------------------------- finished texture
def base_name(img):
    name = os.path.splitext(img.name)[0] if re.search(r"\.(png|jpe?g|tga|bmp|tiff?|webp|exr|psd)$", img.name, re.I) else img.name
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "texture"


def output_folder(s):
    """Chosen folder, else the original's folder, else 'textures' next to the .blend."""
    if s.folder:
        return bpy.path.abspath(s.folder)
    if s.source and s.source.filepath:
        d = os.path.dirname(bpy.path.abspath(s.source.filepath, library=s.source.library))
        if d and os.path.isdir(d):
            return d
    if bpy.data.filepath:
        return os.path.join(os.path.dirname(bpy.data.filepath), "textures")
    return ""


def bake(scene, s):
    """Final texture: new image + PNG on disk, plugged into the materials with Closest filtering."""
    src = s.source
    folder = output_folder(s)
    if not folder:
        raise ValueError(say("Save the .blend or choose a folder in the File section"))
    rgb, alpha, used = compute(scene, s, fresh=True)
    H, W = rgb.shape[:2]
    k = int(s.upscale)
    name = f"{base_name(src)}_px{max(W, H)}_{len(used)}c" + (f"_x{k}" if k > 1 else "")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".png")
    if not s.overwrite:
        i = 2
        while os.path.exists(path):
            path = os.path.join(folder, f"{name}_{i}.png")
            i += 1
    if k > 1:
        rgb = np.repeat(np.repeat(rgb, k, 0), k, 1)
        alpha = None if alpha is None else np.repeat(np.repeat(alpha, k, 0), k, 1)
    title = os.path.splitext(os.path.basename(path))[0]
    old = bpy.data.images.get(title)
    img = bpy.data.images.new(title, W * k, H * k, alpha=alpha is not None)
    write_image(img, rgb, alpha)
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    img.pack()
    img[SRC] = src
    if old is not None and old != src and old.get(SRC) == src:  # same name on purpose (overwrite is on)
        old.user_remap(img)
        bpy.data.images.remove(old)
        img.name = title
    hide_preview(src)
    interp = 'Linear'
    for _mat, node in nodes_using(family(src) - {img.name}):
        if node.id_data.library is None:
            interp = node.interpolation if node.image == src else node.image.get(PREV_INTERP, interp)
            node.image = img
            node.interpolation = 'Closest'
    img[PREV_INTERP] = interp
    src.use_fake_user = True                                  # the original stays in the file
    swap_editors(family(src), img)
    redraw()
    return img, path

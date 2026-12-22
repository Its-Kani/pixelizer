# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings of the add-on and the live preview that follows them."""

import time
import traceback

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty,
                       StringProperty)

from . import scene_io
from .i18n import say

_quiet = False      # True while the add-on itself changes settings
_due = {}           # scene name -> True: its preview has to be recalculated


# ---------------------------------------------------------------- live preview
class quiet:
    """Changes settings without starting a recalculation."""

    def __enter__(self):
        global _quiet
        self.old, _quiet = _quiet, True

    def __exit__(self, *_):
        global _quiet
        _quiet = self.old


def refresh(scene, fresh=False):
    """Recalculates the preview now. Returns True when it worked."""
    s = scene.pixelizer
    start = time.perf_counter()
    try:
        rgb, alpha, used = scene_io.compute(scene, s, fresh)
        scene_io.show_preview(s, rgb, alpha)
    except ValueError as ex:
        s.info, s.failed = str(ex), True
        return False
    except Exception as ex:
        traceback.print_exc()
        s.info, s.failed = say("Error: {text}", text=ex), True
        return False
    s.shown = s.source
    s.info = say("{w}×{h} px, {n} colors, {t:.2f} s", w=rgb.shape[1], h=rgb.shape[0], n=len(used),
                 t=time.perf_counter() - start)
    s.failed = False
    return True


def _tick():
    todo = list(_due)
    _due.clear()
    for name in todo:
        scene = bpy.data.scenes.get(name)
        if scene and scene.pixelizer.preview:
            refresh(scene)
    return None


def request(scene, delay=0.04):
    """Recalculates soon; many slider steps in a row become one run."""
    _due[scene.name] = True
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=delay)


def stop():
    _due.clear()
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


def _changed(self, _context):
    if not _quiet and self.preview and self.live:
        request(self.id_data)


def _source_changed(self, _context):
    if _quiet or not self.preview:
        return
    old = self.shown
    if old and old != self.source:
        scene_io.hide_preview(old)
    if not refresh(self.id_data, fresh=True):
        with quiet():
            self.preview = False


def _preview_toggled(self, context):
    if _quiet:
        return
    if self.preview:
        if context.window:
            context.window.cursor_set('WAIT')
        ok = refresh(self.id_data, fresh=True)
        if context.window:
            context.window.cursor_set('DEFAULT')
        if not ok:
            with quiet():
                self.preview = False
    else:
        src = self.shown or self.source
        if src:
            scene_io.hide_preview(src)


def _is_source(_self, img):
    return img.type not in {'RENDER_RESULT', 'COMPOSITING'} and not scene_io.is_ours(img)


# ---------------------------------------------------------------- settings of a scene
class PixelizerSettings(bpy.types.PropertyGroup):
    source: PointerProperty(
        name="Texture", type=bpy.types.Image, poll=_is_source, update=_source_changed,
        description="Original texture in full quality. It is never changed")
    preview: BoolProperty(
        name="Show on Model", default=False, update=_preview_toggled, options={'SKIP_SAVE'},
        description="Shows the pixel version right on the model. Switch it off to compare with the original")
    live: BoolProperty(
        name="Update Live", default=True, update=_changed,
        description="Recalculates on every slider move. Switch it off if the image is huge and Blender gets slow")
    size: EnumProperty(
        name="Size", default='256', update=_changed,
        description="Pixels on the long side of the texture. A smaller number means bigger pixels",
        items=[('64', "64", "Very big pixels"), ('128', "128", "Early PS1"), ('256', "256", "Classic PS1"),
               ('512', "512", "PS2 look"), ('CUSTOM', "Custom", "Any number")])
    size_custom: IntProperty(name="Pixels", default=192, min=8, max=2048, update=_changed,
                             description="Long side of the texture in pixels")
    colors: IntProperty(
        name="Colors", default=32, min=2, max=256, soft_min=4, soft_max=128, update=_changed,
        description="Colors in the palette. Old consoles often used 16, 32 to 64 looks richer, 256 is close to the original")
    dither: EnumProperty(
        name="Dithering", default='0', update=_changed,
        description="Dot pattern that imitates smooth gradients when there are few colors",
        items=[('0', "None", "Clean flat areas"), ('2', "2×2", "Coarse checkerboard"),
               ('4', "4×4", "Classic console pattern"), ('8', "8×8", "Fine and soft pattern")])
    dither_amount: FloatProperty(name="Strength", default=0.6, min=0.0, max=1.0, subtype='FACTOR', update=_changed,
                                 description="How far the pattern reaches between two colors")
    lines: FloatProperty(
        name="Outlines", default=0.5, min=0.0, max=1.0, subtype='FACTOR', update=_changed,
        description="Keeps thin dark lines of the painting. 0 lets them blur, 1 makes thick outlines")
    thin_lines: BoolProperty(name="Thin Lines", default=False, update=_changed,
                             description="Makes diagonal lines exactly one pixel wide. Small rings may turn into dashes")
    rare: FloatProperty(
        name="Rare Colors", default=0.5, min=0.0, max=1.0, subtype='FACTOR', update=_changed,
        description="Protects colors that cover little space, such as blood, eyes or badges. Raise it if they disappear")
    orphans: BoolProperty(name="Remove Dots", default=False, update=_changed,
                          description="Removes stray single pixels. Works while dithering is off")
    brightness: FloatProperty(name="Brightness", default=0.0, min=-1.0, max=1.0, subtype='FACTOR', update=_changed,
                              description="Lighter or darker")
    contrast: FloatProperty(name="Contrast", default=1.0, min=0.0, max=3.0, soft_min=0.5, soft_max=2.0, update=_changed,
                            description="Difference between light and dark")
    saturation: FloatProperty(name="Saturation", default=1.0, min=0.0, max=3.0, soft_max=2.0, update=_changed,
                              description="How vivid the colors are. 0 is black and white")
    psx_color: BoolProperty(name="15-bit Colors", default=False, update=_changed,
                            description="Rounds colors to 5 bits per channel, like consoles of the 90s")
    palette_mode: EnumProperty(
        name="Palette", default='AUTO', update=_changed, description="Where the colors come from",
        items=[('AUTO', "Automatic", "Picked from the texture"), ('OWN', "Own", "Only colors of the chosen palette")])
    palette: PointerProperty(name="Custom Palette", type=bpy.types.Palette, update=_changed,
                             description="A Blender palette. Its colors can be edited by hand")
    use_shading: BoolProperty(name="Add Shading", default=False, update=_changed,
                              description="Paints shading into the texture itself. Useful for materials without lighting")
    shade_ao: FloatProperty(name="Creases", default=0.5, min=0.0, max=1.0, subtype='FACTOR', update=_changed,
                            description="Darkens folds and joints. The first calculation can take a couple of seconds")
    shade_light: FloatProperty(name="Light", default=0.3, min=0.0, max=1.0, subtype='FACTOR', update=_changed,
                               description="Lighter on the side that faces the light, darker on the other")
    light_dir: FloatVectorProperty(name="Light Direction", default=(0.35, 0.2, 0.92), size=3, subtype='DIRECTION',
                                   update=_changed, description="Drag the ball to turn the light")
    folder: StringProperty(name="Folder", subtype='DIR_PATH', default="",
                           description="Where to save the PNG. Empty: next to the original texture")
    upscale: EnumProperty(
        name="Enlarge", default='1',
        description="Saves every pixel as a bigger square. Helps when a game engine blurs textures",
        items=[('1', "None", "True small size"), ('2', "×2", ""), ('4', "×4", ""), ('8', "×8", "")])
    overwrite: BoolProperty(name="Overwrite File", default=False,
                            description="When off, a new numbered file is created instead")
    # inner state
    shown: PointerProperty(type=bpy.types.Image, options={'HIDDEN', 'SKIP_SAVE'})
    info: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    failed: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    last_path: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


QUICK = {
    'ROUGH': ("Rough", "128 px, 16 colors, dithering", dict(size='128', colors=16, dither='4', dither_amount=0.6)),
    'PS1': ("PS1", "256 px, 16 colors, dithering", dict(size='256', colors=16, dither='4', dither_amount=0.6)),
    'MID': ("Medium", "256 px, 32 colors, no dithering", dict(size='256', colors=32, dither='0')),
    'PS2': ("PS2", "512 px, 256 colors", dict(size='512', colors=256, dither='0')),
}
SAVED = ("size", "size_custom", "colors", "dither", "dither_amount", "lines", "thin_lines", "rare", "orphans", "brightness",
         "contrast", "saturation", "psx_color", "use_shading", "shade_ao", "shade_light", "light_dir", "upscale")

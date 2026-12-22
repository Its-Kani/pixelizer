# SPDX-License-Identifier: GPL-3.0-or-later
"""Pixelizer: turns the texture of a model into clean pixel art, with a live preview on the model.

core.py       the algorithm, plain numpy
scene_io.py   reading and writing Blender images, meshes and materials
settings.py   settings and the live preview
ui.py         operators and the sidebar panel
i18n.py       languages
"""

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, PointerProperty

from . import i18n, scene_io, settings, ui

_owner = object()


# ---------------------------------------------------------------- language
def _language_changed(_self, _context):
    if not bpy.app.timers.is_registered(_switch_language):    # not from inside the button that is being pressed
        bpy.app.timers.register(_switch_language, first_interval=0.01)


def _switch_language():
    _unregister_ui()
    _register_ui()
    for scene in bpy.data.scenes:                             # old messages are in the old language
        scene.pixelizer.info = ""
        if scene.pixelizer.preview:
            settings.request(scene)
    scene_io.redraw()


class PixelizerPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    language: EnumProperty(
        name="Language", description="Language of this add-on", default='AUTO', update=_language_changed,
        items=[('AUTO', "Same as Blender", ""), ('EN', "English", ""), ('RU', "Русский", "")])

    def draw(self, _context):
        self.layout.prop(self, "language", text=i18n.T("Language"), text_ctxt=i18n.CTX)


# ---------------------------------------------------------------- events
@persistent
def _on_load(*_):
    scene_io.clear_cache()
    settings.stop()
    for scene in bpy.data.scenes:                             # the file may have been saved with the preview switched on
        s = scene.pixelizer
        img = s.source and scene_io.preview_of(s.source)
        with settings.quiet():
            s.preview = bool(img)
        s.shown = s.source if img else None


@persistent
def _on_undo(*_):
    scene_io.heal_editors()
    for scene in bpy.data.scenes:
        if scene.pixelizer.preview:
            settings.request(scene)


def _palette_edited():
    for scene in bpy.data.scenes:
        s = scene.pixelizer
        if s.preview and s.live and s.palette_mode == 'OWN':
            settings.request(scene)


_handlers = (("load_post", _on_load), ("undo_post", _on_undo), ("redo_post", _on_undo))


# ---------------------------------------------------------------- registration
def _register_ui():
    entry = bpy.context.preferences.addons.get(__package__)
    i18n.use(entry.preferences.language if entry and entry.preferences else 'AUTO')
    for cls in (settings.PixelizerSettings, *ui.classes):
        bpy.utils.register_class(i18n.localize(cls))
    bpy.types.Scene.pixelizer = PointerProperty(type=settings.PixelizerSettings)


def _unregister_ui():
    settings.stop()
    del bpy.types.Scene.pixelizer
    for cls in reversed((settings.PixelizerSettings, *ui.classes)):
        bpy.utils.unregister_class(cls)
    i18n.release()


def register():
    bpy.utils.register_class(PixelizerPreferences)
    _register_ui()
    for name, func in _handlers:
        getattr(bpy.app.handlers, name).append(func)
    bpy.msgbus.subscribe_rna(key=(bpy.types.PaletteColor, "color"), owner=_owner, args=(), notify=_palette_edited,
                             options={'PERSISTENT'})


def unregister():
    bpy.msgbus.clear_by_owner(_owner)
    for name, func in _handlers:
        handlers = getattr(bpy.app.handlers, name)
        if func in handlers:
            handlers.remove(func)
    if bpy.app.timers.is_registered(_switch_language):
        bpy.app.timers.unregister(_switch_language)
    _unregister_ui()
    bpy.utils.unregister_class(PixelizerPreferences)
    scene_io.clear_cache()

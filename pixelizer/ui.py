# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators and the sidebar panel."""

import os

import bpy
from bl_operators.presets import AddPresetBase
from bl_ui.utils import PresetPanel
from bpy.props import EnumProperty

from . import core, scene_io
from .i18n import CTX, T, say
from .settings import QUICK, SAVED, quiet, refresh


# ---------------------------------------------------------------- operators
class PIXELIZER_OT_pick(bpy.types.Operator):
    bl_idname = "pixelizer.pick"
    bl_label = "Use Model's Texture"
    bl_description = "Finds the texture of the selected model and shows it in pixels"
    bl_translation_context = CTX
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        s = context.scene.pixelizer
        img = scene_io.find_model(context)
        if img is None:
            self.report({'WARNING'}, say("Select a model with an image in its material"))
            return {'CANCELLED'}
        s.source = img
        if not s.preview:
            s.preview = True
        return {'FINISHED'} if s.preview else {'CANCELLED'}


class PIXELIZER_OT_refresh(bpy.types.Operator):
    bl_idname = "pixelizer.refresh"
    bl_label = "Refresh"
    bl_description = "Reads the original texture and the UVs again. Press it after painting or unwrapping"
    bl_translation_context = CTX

    @classmethod
    def poll(cls, context):
        return context.scene.pixelizer.preview

    def execute(self, context):
        return {'FINISHED'} if refresh(context.scene, fresh=True) else {'CANCELLED'}


class PIXELIZER_OT_quick(bpy.types.Operator):
    bl_idname = "pixelizer.quick"
    bl_label = "Quick Setup"
    bl_translation_context = CTX
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=[(k, v[0], v[1]) for k, v in QUICK.items()], options={'HIDDEN'})

    @classmethod
    def description(cls, _context, props):
        return say(QUICK[props.kind][1])

    def execute(self, context):
        s = context.scene.pixelizer
        with quiet():
            for name, value in QUICK[self.kind][2].items():
                setattr(s, name, value)
        if s.preview:
            refresh(context.scene)
        return {'FINISHED'}


class PIXELIZER_OT_palette(bpy.types.Operator):
    bl_idname = "pixelizer.palette"
    bl_label = "Palette from Result"
    bl_description = ("Creates a palette from the current colors. "
                      "Change a color in it, and every pixel of that color changes on the model")
    bl_translation_context = CTX
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.scene.pixelizer.source is not None

    def execute(self, context):
        s = context.scene.pixelizer
        try:
            _rgb, _alpha, used = scene_io.compute(context.scene, s)
        except ValueError as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        colors = core.srgb_to_linear(used) if scene_io.palette_is_linear() else used
        pal = bpy.data.palettes.new(f"{scene_io.base_name(s.source)} {len(used)}")
        for c in colors:
            pal.colors.new().color = [float(v) for v in c]
        pal[scene_io.MATCH] = [float(v) for v in used.ravel()]
        with quiet():
            s.palette = pal
            s.palette_mode = 'OWN'
        if s.preview:
            refresh(context.scene)
        return {'FINISHED'}


class PIXELIZER_OT_bake(bpy.types.Operator):
    bl_idname = "pixelizer.bake"
    bl_label = "Bake to PNG"
    bl_description = "Saves the finished pixel texture and puts it on the model. The original stays in the file"
    bl_translation_context = CTX
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.scene.pixelizer.source is not None

    def execute(self, context):
        s = context.scene.pixelizer
        try:
            _img, path = scene_io.bake(context.scene, s)
        except (ValueError, OSError, RuntimeError) as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        with quiet():
            s.preview = False
        s.shown, s.failed, s.last_path = None, False, path
        s.info = say("Done: {name}", name=os.path.basename(path))
        self.report({'INFO'}, say("Texture saved: {path}", path=path))
        return {'FINISHED'}


class PIXELIZER_OT_restore(bpy.types.Operator):
    bl_idname = "pixelizer.restore"
    bl_label = "Restore Original"
    bl_description = "Puts the original texture back on the model. Saved PNG files are kept"
    bl_translation_context = CTX
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.scene.pixelizer.source is not None

    def execute(self, context):
        s = context.scene.pixelizer
        with quiet():
            s.preview = False
        scene_io.restore_original(s.source)
        s.shown, s.info, s.failed = None, say("The original is on the model"), False
        return {'FINISHED'}


class PIXELIZER_OT_preset_add(AddPresetBase, bpy.types.Operator):
    bl_idname = "pixelizer.preset_add"
    bl_label = "Save Settings as Preset"
    bl_description = "Remembers all settings under your own name"
    bl_translation_context = CTX
    preset_menu = "PIXELIZER_PT_presets"
    preset_defines = ["px = bpy.context.scene.pixelizer"]
    preset_values = [f"px.{n}" for n in SAVED]
    preset_subdir = "pixelizer"


class PIXELIZER_PT_presets(PresetPanel, bpy.types.Panel):
    bl_label = "My Presets"
    bl_translation_context = CTX
    preset_subdir = "pixelizer"
    preset_operator = "script.execute_preset"
    preset_add_operator = "pixelizer.preset_add"


# ---------------------------------------------------------------- panel
def section(layout, key, title):
    head, body = layout.panel(f"pixelizer_{key}", default_closed=True)
    head.label(text=T(title), text_ctxt=CTX)
    if body:
        body.use_property_split = True
        body.use_property_decorate = False
    return body


def no_texture_view(context):
    if context.area.type != 'VIEW_3D':
        return False
    sh = context.space_data.shading
    return sh.type == 'WIREFRAME' or (sh.type == 'SOLID' and sh.color_type != 'TEXTURE')


def draw_panel(layout, context):
    s = context.scene.pixelizer
    col = layout.column(align=True)
    col.template_ID(s, "source", open="image.open")
    col.operator("pixelizer.pick", icon='EYEDROPPER')

    row = layout.row(align=True)
    row.scale_y = 1.3
    row.active = s.source is not None
    row.prop(s, "preview", toggle=True, icon='HIDE_OFF' if s.preview else 'HIDE_ON')
    row.operator("pixelizer.refresh", text="", icon='FILE_REFRESH')
    if s.info:
        layout.label(text=s.info, icon='ERROR' if s.failed else 'INFO', translate=False)
    if s.preview and no_texture_view(context):
        layout.label(text=T("Press Z, choose Material Preview"), text_ctxt=CTX, icon='ERROR')
    if s.preview and context.mode == 'PAINT_TEXTURE':
        layout.label(text=T("Bake first, then paint"), text_ctxt=CTX, icon='ERROR')

    row = layout.row(align=True)
    for kind, (title, _tip, _values) in QUICK.items():
        row.operator("pixelizer.quick", text=T(title), text_ctxt=CTX).kind = kind

    col = layout.column()
    col.row(align=True).prop(s, "size", expand=True)
    if s.size == 'CUSTOM':
        col.prop(s, "size_custom")
    row = col.row()
    row.active = s.palette_mode == 'AUTO'
    row.prop(s, "colors", slider=True)
    col.prop(s, "lines")

    col = layout.column(align=True)
    col.label(text=T("Dithering"), text_ctxt=CTX)
    col.row(align=True).prop(s, "dither", expand=True)
    if s.dither != '0':
        col.prop(s, "dither_amount")

    col = layout.column(align=True)
    row = col.row()
    row.scale_y = 1.6
    row.operator("pixelizer.bake", icon='RENDER_STILL')
    col.operator("pixelizer.restore", icon='LOOP_BACK')

    body = section(layout, "shade", "Shading")
    if body:
        body.prop(s, "use_shading")
        sub = body.column()
        sub.active = s.use_shading
        sub.prop(s, "shade_ao")
        sub.prop(s, "shade_light")
        row = sub.row()
        row.label(text=T("Light Direction"), text_ctxt=CTX)
        row.prop(s, "light_dir", text="")

    body = section(layout, "colour", "Color")
    if body:
        body.prop(s, "brightness")
        body.prop(s, "contrast", slider=True)
        body.prop(s, "saturation", slider=True)
        body.prop(s, "rare")
        body.prop(s, "psx_color")

    body = section(layout, "palette", "Palette")
    if body:
        body.use_property_split = False
        body.row(align=True).prop(s, "palette_mode", expand=True)
        body.operator("pixelizer.palette", text=T("From Result"), text_ctxt=CTX, icon='COLOR')
        if s.palette_mode == 'OWN':
            body.template_ID(s, "palette", new="palette.new")
            if s.palette:
                if 'color' in bpy.types.UILayout.bl_rna.functions['template_palette'].parameters:   # Blender 4
                    body.template_palette(s, "palette", color=True)
                else:
                    body.template_palette(s, "palette")
                body.label(text=T("Ctrl-click a color to change it"), text_ctxt=CTX, icon='INFO')

    body = section(layout, "detail", "Details")
    if body:
        body.prop(s, "thin_lines")
        sub = body.column()
        sub.active = s.dither == '0'
        sub.prop(s, "orphans")
        body.prop(s, "live")
        body.prop(context.preferences.addons[__package__].preferences, "language", text=T("Language"), text_ctxt=CTX)

    body = section(layout, "file", "File")
    if body:
        body.prop(s, "folder")
        body.prop(s, "upscale")
        body.prop(s, "overwrite")
        if s.last_path:
            op = body.operator("wm.path_open", text=T("Open Folder"), text_ctxt=CTX, icon='FILE_FOLDER')
            op.filepath = os.path.dirname(s.last_path)


class PanelBase:
    bl_label = "Pixelizer"
    bl_translation_context = CTX
    bl_region_type = 'UI'
    bl_category = "Pixelizer"

    def draw_header_preset(self, _context):
        PIXELIZER_PT_presets.draw_panel_header(self.layout)

    def draw(self, context):
        draw_panel(self.layout, context)


class PIXELIZER_PT_image(PanelBase, bpy.types.Panel):
    bl_space_type = 'IMAGE_EDITOR'


class PIXELIZER_PT_view3d(PanelBase, bpy.types.Panel):
    bl_space_type = 'VIEW_3D'


classes = (PIXELIZER_OT_pick, PIXELIZER_OT_refresh, PIXELIZER_OT_quick, PIXELIZER_OT_palette, PIXELIZER_OT_bake,
           PIXELIZER_OT_restore, PIXELIZER_OT_preset_add, PIXELIZER_PT_presets, PIXELIZER_PT_image, PIXELIZER_PT_view3d)

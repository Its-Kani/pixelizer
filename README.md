# Pixelizer

English | [Русский](README.ru.md)

![Pixelizer: a treasure chest, original on the left, 32 colors on the right](docs/cover.png)

A Blender add-on that turns the texture of your model into clean pixel art. Move the sliders, see the result right on the model, then save it as a PNG.

## What it does

- Makes the texture small and picks a limited palette, like games from the PS1 and PS2 days.
- Knows your UVs, so the background never leaks into the seams.
- Keeps thin dark outlines instead of blurring them away.
- Protects rare colors: a small red gem stays red even with 16 colors.
- Can add dithering, shading in the creases, 15-bit colors and your own palette.
- Never changes the original texture. One button brings it back.

![Quick setups compared: Original, Rough, PS1, Medium, PS2](docs/quick_setups.png)

## Install

1. Download `pixelizer-1.0.0.zip` from [Releases](../../releases).
2. Drag the file into the Blender window and confirm.

You need Blender 5.3 or newer. The green "Code" button gives you the source code, not the add-on.

## How to use

1. Select your model and press **N** in the 3D View or the Image Editor. Open the **Pixelizer** tab.
2. Press **Use Model's Texture**. The pixels appear on the model.
3. Choose a quick setup (**Rough**, **PS1**, **Medium**, **PS2**) or move the sliders.
4. Press **Bake to PNG**. The file is saved next to the original texture and goes onto the model.

![The Pixelizer panel in Blender](docs/panel_en.png)

No model at hand? Open [`demo/chest.blend`](demo/chest.blend).

## Settings

| Setting | What it changes |
| --- | --- |
| **Size** | Pixels on the long side. A smaller number means bigger pixels. |
| **Colors** | Colors in the palette, from 2 to 256. |
| **Outlines** | How strongly thin dark lines are kept. |
| **Dithering** | Dot pattern for smooth gradients when there are few colors. |
| **Shading** | Paints shadows into the texture. Useful for materials without lighting. |
| **Color** | Brightness, contrast, saturation and protection of rare colors. |
| **Palette** | Make a palette from the result, then Ctrl-click a color to change it everywhere. |
| **Presets** | The sliders icon in the panel header saves your own settings. |

## Good to know

- The model needs a UV map and an Image Texture node in its material.
- To see the preview, use Material Preview: press **Z** and choose it.
- The preview is temporary. Bake first, then paint.
- Textures larger than 2048 px are reduced to 2048 px before the work starts.
- The panel follows the language of Blender. To force English or Russian, open **Details → Language**.

Found a bug or have an idea? Open an [issue](../../issues).

## License

[GPL-3.0-or-later](LICENSE): use it, change it and share it for free. If you share a changed version, keep the same license. Textures you make with the add-on are yours. The demo chest is [CC0](https://creativecommons.org/publicdomain/zero/1.0/).

Tested in Blender 5.3.1 on Windows. "PS1" and "PS2" only describe the look; this project is not connected with Sony.

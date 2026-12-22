# SPDX-License-Identifier: GPL-3.0-or-later
"""Languages. The code is written in English; other languages are looked up here.

"Same as Blender" uses Blender's own translation system. A language forced in the add-on preferences is written
straight into the classes before they are registered, so it works whatever language Blender itself uses.
"""

import inspect

import bpy

CTX = "Pixelizer"       # own translation context: Blender's catalog never mixes other words into this add-on
mode = 'AUTO'           # 'AUTO', 'EN' or 'RU'

# Labels, buttons and messages
RU = {
    "Pixelizer": "Пикселизатор",
    # texture and preview
    "Texture": "Текстура",
    "Use Model's Texture": "Взять с модели",
    "Show on Model": "Показать на модели",
    "Refresh": "Обновить",
    "Press Z, choose Material Preview": "Нажми Z → Material Preview",
    "Bake first, then paint": "Сначала запеки, потом рисуй",
    "Update Live": "Обновлять сразу",
    # main settings
    "Quick Setup": "Готовый набор",
    "Rough": "Грубо",
    "PS1": "PS1",
    "Medium": "Средне",
    "PS2": "PS2",
    "Size": "Размер",
    "Custom": "Своё",
    "Pixels": "Пикселей",
    "Colors": "Цвета",
    "Outlines": "Контуры",
    "Dithering": "Дизеринг",
    "None": "Нет",
    "Strength": "Сила",
    # sections
    "Shading": "Тени",
    "Add Shading": "Впечатать тени",
    "Creases": "В щелях",
    "Light": "От света",
    "Light Direction": "Откуда светит",
    "Color": "Цвет",
    "Brightness": "Яркость",
    "Contrast": "Контраст",
    "Saturation": "Насыщенность",
    "Rare Colors": "Редкие цвета",
    "15-bit Colors": "Цвета 15 бит",
    "Palette": "Палитра",
    "Automatic": "Сама",
    "Own": "Своя",
    "Custom Palette": "Своя палитра",
    "Palette from Result": "Палитра из результата",
    "From Result": "Сделать из результата",
    "Ctrl-click a color to change it": "Ctrl+клик по цвету: изменить",
    "Details": "Детали",
    "Thin Lines": "Тонкие линии",
    "Remove Dots": "Убрать точки",
    "Language": "Язык",
    "Same as Blender": "Как в Blender",
    "File": "Файл",
    "Folder": "Папка",
    "Enlarge": "Увеличить",
    "Overwrite File": "Перезаписывать файл",
    "Open Folder": "Открыть папку",
    # finishing
    "Bake to PNG": "Запечь в PNG",
    "Restore Original": "Вернуть оригинал",
    "My Presets": "Мои наборы",
    "Save Settings as Preset": "Сохранить свой набор",
    # messages
    "{w}×{h} px, {n} colors, {t:.2f} s": "{w}×{h} px, цветов: {n}, {t:.2f} с",
    "Done: {name}": "Готово: {name}",
    "Texture saved: {path}": "Текстура сохранена: {path}",
    "The original is on the model": "На модели оригинал",
    "Error: {text}": "Ошибка: {text}",
    "Choose a texture first": "Сначала выбери текстуру",
    "The image has no pixels": "В картинке нет пикселей",
    "The custom palette has no colors": "В своей палитре нет цветов",
    "Save the .blend or choose a folder in the File section": "Сохрани .blend или выбери папку в разделе «Файл»",
    "Select a model with an image in its material": "Выбери модель, у которой в материале есть картинка",
}

# Tooltips
RU_TIPS = {
    "Original texture in full quality. It is never changed": "Исходная текстура в хорошем качестве. Сама она не меняется",
    "Finds the texture of the selected model and shows it in pixels":
        "Находит текстуру выбранной модели и сразу показывает её в пикселях",
    "Shows the pixel version right on the model. Switch it off to compare with the original":
        "Показывает пиксельную версию прямо на модели. Выключи, чтобы сравнить с оригиналом",
    "Reads the original texture and the UVs again. Press it after painting or unwrapping":
        "Перечитывает исходную текстуру и развёртку. Нажми, если что-то в них поменялось",
    "Recalculates on every slider move. Switch it off if the image is huge and Blender gets slow":
        "Пересчитывать при каждом движении ползунка. Выключи, если картинка очень большая и всё тормозит",
    "Pixels on the long side of the texture. A smaller number means bigger pixels":
        "Сколько пикселей в длинной стороне текстуры. Меньше число, крупнее пиксели",
    "Very big pixels": "Очень крупные пиксели",
    "Early PS1": "Ранняя PS1",
    "Classic PS1": "Классическая PS1",
    "PS2 look": "Как на PS2",
    "Any number": "Любое число",
    "Long side of the texture in pixels": "Длинная сторона текстуры в пикселях",
    "Colors in the palette. Old consoles often used 16, 32 to 64 looks richer, 256 is close to the original":
        "Сколько цветов в палитре. На старых приставках часто 16, богаче: 32–64, почти как в оригинале: 256",
    "Dot pattern that imitates smooth gradients when there are few colors":
        "Узор из точек, который изображает плавный переход, когда цветов мало",
    "Clean flat areas": "Чистые заливки",
    "Coarse checkerboard": "Крупная шахматка",
    "Classic console pattern": "Классический узор приставок",
    "Fine and soft pattern": "Мелкий и мягкий узор",
    "How far the pattern reaches between two colors": "Насколько широко узор заходит между двумя цветами",
    "Keeps thin dark lines of the painting. 0 lets them blur, 1 makes thick outlines":
        "Сохраняет тонкие тёмные линии рисунка. 0: линии размываются, 1: толстая обводка",
    "Makes diagonal lines exactly one pixel wide. Small rings may turn into dashes":
        "Делает диагональные линии толщиной ровно в один пиксель. Кольца могут стать пунктиром",
    "Protects colors that cover little space, such as blood, eyes or badges. Raise it if they disappear":
        "Бережёт цвета, которых мало: кровь, глаза, нашивки. Подними, если они пропали",
    "Removes stray single pixels. Works while dithering is off":
        "Убирает случайные одиночные пиксели. Работает, когда дизеринг выключен",
    "Lighter or darker": "Светлее или темнее",
    "Difference between light and dark": "Разница между светлым и тёмным",
    "How vivid the colors are. 0 is black and white": "Сочность цветов. 0: чёрно-белая",
    "Rounds colors to 5 bits per channel, like consoles of the 90s": "Округляет цвета до 5 бит на канал, как приставки 90-х",
    "Where the colors come from": "Откуда брать цвета",
    "Picked from the texture": "Подбирается по текстуре",
    "Only colors of the chosen palette": "Только цвета из выбранной палитры",
    "A Blender palette. Its colors can be edited by hand": "Палитра Blender. Её цвета можно менять вручную",
    "Creates a palette from the current colors. Change a color in it, and every pixel of that color changes on the model":
        "Создаёт палитру из текущих цветов. Поменяй в ней цвет, и на модели перекрасятся все пиксели этого цвета",
    "Paints shading into the texture itself. Useful for materials without lighting":
        "Добавляет тени прямо в текстуру. Нужно, если материал без освещения",
    "Darkens folds and joints. The first calculation can take a couple of seconds":
        "Затемняет складки и стыки. Первый расчёт может занять пару секунд",
    "Lighter on the side that faces the light, darker on the other": "Светлее со стороны света, темнее с обратной",
    "Drag the ball to turn the light": "Потяни шарик, чтобы повернуть свет",
    "Where to save the PNG. Empty: next to the original texture": "Куда сохранять PNG. Пусто: рядом с исходной текстурой",
    "Saves every pixel as a bigger square. Helps when a game engine blurs textures":
        "Сохраняет каждый пиксель квадратом побольше. Помогает там, где движок размывает текстуры",
    "True small size": "Настоящий маленький размер",
    "When off, a new numbered file is created instead": "Выключено: рядом появится новый файл с номером",
    "Saves the finished pixel texture and puts it on the model. The original stays in the file":
        "Сохраняет готовую пиксельную текстуру и ставит её на модель. Оригинал остаётся в файле",
    "Puts the original texture back on the model. Saved PNG files are kept":
        "Ставит на модель исходную текстуру. Сохранённые PNG не удаляются",
    "Remembers all settings under your own name": "Запоминает все настройки под своим именем",
    "128 px, 16 colors, dithering": "128 px, 16 цветов, дизеринг",
    "256 px, 16 colors, dithering": "256 px, 16 цветов, дизеринг",
    "256 px, 32 colors, no dithering": "256 px, 32 цвета, без дизеринга",
    "512 px, 256 colors": "512 px, 256 цветов",
    "Language of this add-on": "Язык этого аддона",
}

TAB = {"Pixelizer": "Пиксели"}      # a shorter word for the narrow sidebar tab


def use(language):
    """Chooses the language. Call it before registering classes."""
    global mode
    mode = language
    if mode == 'AUTO':
        words = {(CTX, k): v for k, v in {**RU, **RU_TIPS}.items()}
        words.update({("*", k): v for k, v in {**RU_TIPS, **TAB}.items()})
        bpy.app.translations.register(__package__, {"ru_RU": words})


def release():
    if mode == 'AUTO':
        bpy.app.translations.unregister(__package__)


def T(text):
    """Fixed text for labels and buttons (pass it together with text_ctxt=CTX)."""
    if mode == 'RU':
        return RU.get(text) or RU_TIPS.get(text, text)
    return text


def say(text, **values):
    """Finished text for messages and reports."""
    text = bpy.app.translations.pgettext_iface(text, CTX) if mode == 'AUTO' else T(text)
    return text.format(**values) if values else text


_english = {}


def localize(cls):
    """Writes the texts of a class in the current language, always starting from the English originals."""
    keep = _english.setdefault(cls, {})
    for attr in ('bl_label', 'bl_description', 'bl_category'):
        text = keep.setdefault(attr, getattr(cls, attr, None))
        if isinstance(text, str) and text:
            if attr == 'bl_category':
                setattr(cls, attr, TAB.get(text, text) if mode == 'RU' else text)
            else:
                setattr(cls, attr, T(text))
    props = inspect.get_annotations(cls)
    for name, prop in props.items():
        first = keep.setdefault("prop " + name, prop)
        if not hasattr(first, 'keywords'):
            continue
        kw = dict(first.keywords)
        for k in ('name', 'description'):
            if kw.get(k):
                kw[k] = T(kw[k])
        if isinstance(kw.get('items'), (list, tuple)):
            kw['items'] = [(i[0], T(i[1]), T(i[2]), *i[3:]) for i in kw['items']]
        props[name] = first.function(**kw, translation_context=CTX)
    if props:
        cls.__annotations__ = props
    return cls

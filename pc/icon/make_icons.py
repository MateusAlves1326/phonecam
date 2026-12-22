"""Gera os icones do PhoneCam (app Android e programa do PC) a partir de um unico desenho.

Uso (na pasta do projeto):  python pc/icon/make_icons.py
Precisa do Pillow e do numpy.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(ROOT, "android", "app", "src", "main", "res")

BLUE_1 = (96, 156, 255)   # canto de cima do fundo
BLUE_2 = (38, 88, 214)    # canto de baixo do fundo
NIGHT = (15, 17, 21)      # cor do app (corpo do celular)
S = 1024                  # tamanho do desenho; tudo e feito em 1024 e depois reduzido


def gradient(size):
    """Fundo azul na diagonal."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    t = ((x + y) / (2 * (size - 1)))[..., None]
    img = np.array(BLUE_1, np.float32) * (1 - t) + np.array(BLUE_2, np.float32) * t
    return Image.fromarray(img.astype(np.uint8), "RGB").convert("RGBA")


def lens_gradient(box, c1, c2):
    """Circulo com degrade vertical."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    arr = np.array(c1, np.float32) * (1 - t) + np.array(c2, np.float32) * t
    arr = np.repeat(arr, w, axis=1)
    img = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, w - 1, h - 1), fill=255)
    img.putalpha(mask)
    return img


def phone_layer():
    """Celular com lente, em fundo transparente. Cabe numa area central de ~66% (zona segura do Android)."""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # sombra suave
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((S / 2 - 175, S / 2 - 285 + 22, S / 2 + 175, S / 2 + 285 + 22),
                                             radius=84, fill=(0, 0, 40, 110))
    layer.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(22)))

    d = ImageDraw.Draw(layer)
    cx, cy = S / 2, S / 2
    # corpo: borda branca e miolo escuro
    d.rounded_rectangle((cx - 170, cy - 280, cx + 170, cy + 280), radius=80, fill=(255, 255, 255, 255))
    d.rounded_rectangle((cx - 140, cy - 250, cx + 140, cy + 250), radius=54, fill=NIGHT + (255,))
    # alto-falante
    d.rounded_rectangle((cx - 42, cy - 222, cx + 42, cy - 206), radius=8, fill=(70, 76, 90, 255))

    # lente: aro branco, aro escuro, iris azul, brilho
    ly = cy + 6
    d.ellipse((cx - 118, ly - 118, cx + 118, ly + 118), fill=(255, 255, 255, 255))
    d.ellipse((cx - 98, ly - 98, cx + 98, ly + 98), fill=(26, 29, 36, 255))
    iris = lens_gradient((int(cx - 74), int(ly - 74), int(cx + 74), int(ly + 74)), (150, 196, 255), (48, 104, 232))
    layer.alpha_composite(iris, (int(cx - 74), int(ly - 74)))
    d = ImageDraw.Draw(layer)
    d.ellipse((cx - 30, ly - 30, cx + 30, ly + 30), fill=(14, 22, 48, 255))
    d.ellipse((cx - 52, ly - 58, cx - 22, ly - 28), fill=(255, 255, 255, 235))
    d.ellipse((cx + 18, ly + 22, cx + 34, ly + 38), fill=(255, 255, 255, 150))
    return layer


def squircle_mask(size, radius_ratio=0.22):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * radius_ratio), fill=255)
    return m


def circle_mask(size):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).ellipse((0, 0, size - 1, size - 1), fill=255)
    return m


def full_icon(shape):
    """Icone completo (fundo + celular), com cantos arredondados ou redondo."""
    img = gradient(S)
    # fora do icone adaptativo nao ha zona segura: o celular pode ocupar mais espaco
    big = phone_layer().resize((int(S * 1.32), int(S * 1.32)), Image.LANCZOS)
    off = (big.width - S) // 2
    img.alpha_composite(big.crop((off, off, off + S, off + S)))
    img.putalpha(squircle_mask(S) if shape == "square" else circle_mask(S))
    return img


def save(img, path, size):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.resize((size, size), Image.LANCZOS).save(path, optimize=True)


def main():
    square, round_ = full_icon("square"), full_icon("round")

    # ---- Android: icones antigos (PNG) e adaptativo (fundo + frente)
    densities = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
    foreground = phone_layer()
    for name, k in densities.items():
        folder = os.path.join(RES, f"mipmap-{name}")
        save(square, os.path.join(folder, "ic_launcher.png"), round(48 * k))
        save(round_, os.path.join(folder, "ic_launcher_round.png"), round(48 * k))
        save(foreground, os.path.join(folder, "ic_launcher_foreground.png"), round(108 * k))

    adaptive = os.path.join(RES, "mipmap-anydpi-v26")
    os.makedirs(adaptive, exist_ok=True)
    xml = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
           '    <background android:drawable="@drawable/ic_launcher_background" />\n'
           '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
           '    <monochrome android:drawable="@mipmap/ic_launcher_foreground" />\n'
           '</adaptive-icon>\n')
    for f in ("ic_launcher.xml", "ic_launcher_round.xml"):
        with open(os.path.join(adaptive, f), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(xml)

    bg = ('<?xml version="1.0" encoding="utf-8"?>\n'
          '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
          '    xmlns:aapt="http://schemas.android.com/aapt"\n'
          '    android:width="108dp" android:height="108dp"\n'
          '    android:viewportWidth="108" android:viewportHeight="108">\n'
          '    <path android:pathData="M0,0h108v108h-108z">\n'
          '        <aapt:attr name="android:fillColor">\n'
          '            <gradient android:startX="0" android:startY="0" android:endX="108" android:endY="108"\n'
          '                android:startColor="#609CFF" android:endColor="#2658D6" android:type="linear" />\n'
          '        </aapt:attr>\n'
          '    </path>\n'
          '</vector>\n')
    with open(os.path.join(RES, "drawable", "ic_launcher_background.xml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(bg)

    # ---- PC: .ico do programa e PNG da janela / README
    sizes = [16, 24, 32, 48, 64, 128, 256]
    square.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, "phonecam.ico"),
                                                  sizes=[(s, s) for s in sizes])
    save(square, os.path.join(HERE, "phonecam.png"), 256)
    save(square, os.path.join(ROOT, "docs", "icon.png"), 256)
    print("icones gerados")


if __name__ == "__main__":
    main()

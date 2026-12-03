"""Draw the app icon (requires Pillow): python scripts/crear_icono.py

Produces src/organizador/data/icon.png (256 px, window icon) and icon.ico
(16-256 px, used by the .exe).
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 1024  # drawn large, then scaled down for smooth edges
OUT = Path(__file__).resolve().parents[1] / "src" / "organizador" / "data"


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def draw() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    # Rounded square with a vertical blue gradient
    gradient = Image.new("RGBA", (SIZE, SIZE))
    top, bottom = (56, 139, 253), (31, 78, 196)
    gd = ImageDraw.Draw(gradient)
    for y in range(SIZE):
        gd.line([(0, y), (SIZE, y)], fill=lerp(top, bottom, y / SIZE) + (255,))
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle([40, 40, SIZE - 40, SIZE - 40], radius=220, fill=255)
    img.paste(gradient, (0, 0), mask)

    d = ImageDraw.Draw(img)
    # Folder: tab + body
    white = (255, 255, 255, 255)
    d.rounded_rectangle([200, 270, 470, 390], radius=40, fill=(225, 235, 255, 255))
    d.rounded_rectangle([200, 330, 824, 760], radius=60, fill=white)

    # Sorted lines inside the folder (green, amber, purple), shortest last
    colors = [(46, 160, 67), (210, 153, 34), (137, 87, 229)]
    widths = [440, 340, 240]
    for i, (color, width) in enumerate(zip(colors, widths)):
        y = 430 + i * 105
        d.rounded_rectangle([290, y, 290 + width, y + 58], radius=29, fill=color + (255,))
    return img


def main() -> None:
    big = draw()
    OUT.mkdir(parents=True, exist_ok=True)
    big.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
    big.resize((256, 256), Image.LANCZOS).save(
        OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )
    print(f"Iconos guardados en {OUT}")


if __name__ == "__main__":
    main()

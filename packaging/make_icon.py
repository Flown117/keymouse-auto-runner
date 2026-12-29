"""Generate the application icon for KeyMouseRunner."""

from pathlib import Path

from PIL import Image, ImageDraw


SIZE = 1024


def build_icon() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    # Rounded blue background with a vertical gradient.
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (32, 32, SIZE - 32, SIZE - 32), radius=190, fill=255
    )
    gradient = Image.new("RGBA", (SIZE, SIZE))
    top = (59, 130, 246)
    bottom = (29, 78, 216)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        color = tuple(round(a + (b - a) * t) for a, b in zip(top, bottom))
        ImageDraw.Draw(gradient).line((0, y, SIZE, y), fill=color + (255,))
    image.paste(gradient, (0, 0), mask)

    draw = ImageDraw.Draw(image)

    # Keyboard keycaps: three rows of six keys plus a wide space bar.
    key_w, key_h, gap = 96, 68, 24
    rows, cols = 3, 6
    total_w = cols * key_w + (cols - 1) * gap
    start_x = (SIZE - total_w) // 2
    start_y = 210

    for row in range(rows):
        for col in range(cols):
            x = start_x + col * (key_w + gap)
            y = start_y + row * (key_h + gap)
            draw.rounded_rectangle(
                (x, y + 10, x + key_w, y + key_h + 10),
                radius=16,
                fill=(15, 23, 42, 45),
            )
            fill = (251, 191, 36, 255) if (row, col) == (0, 0) else (255, 255, 255, 245)
            draw.rounded_rectangle(
                (x, y, x + key_w, y + key_h), radius=16, fill=fill
            )

    space_y = start_y + rows * (key_h + gap)
    draw.rounded_rectangle(
        (start_x, space_y + 10, start_x + total_w, space_y + key_h + 10),
        radius=16,
        fill=(15, 23, 42, 45),
    )
    draw.rounded_rectangle(
        (start_x, space_y, start_x + total_w, space_y + key_h),
        radius=16,
        fill=(255, 255, 255, 245),
    )

    # A small mouse pointer in the lower-right corner.
    pointer = [
        (760, 610),
        (760, 790),
        (810, 742),
        (850, 838),
        (902, 816),
        (861, 720),
        (930, 720),
    ]
    outline = (29, 78, 216, 255)
    draw.polygon(pointer, fill=(255, 255, 255, 255), outline=outline)
    draw.line(pointer + [pointer[0]], fill=outline, width=22, joint="curve")
    return image


def main() -> None:
    out = Path(__file__).with_name("app.ico")
    icon = build_icon()
    icon.save(
        out,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

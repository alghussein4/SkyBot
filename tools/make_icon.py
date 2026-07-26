"""Build skybot.ico from the SkyTech logo.

    SkyBotVenv\\Scripts\\python.exe tools\\make_icon.py

The logo is a wide wordmark in navy and light blue on a transparent
background, so it is placed on a white rounded tile: that fills the square
icon canvas and keeps the navy readable against dark taskbars and title bars.

Requires Pillow (`pip install pillow`) — a build-time dependency only, which is
why it is not in requirements.txt. The generated skybot.ico is committed.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "static" / "skytech-logo.webp"
TARGET = ROOT / "skybot.ico"

SIZES = [256, 128, 64, 48, 32, 24, 16]
MARGIN = 0.06          # tile inset, as a fraction of the canvas
PADDING = 0.10         # gap between the tile edge and the wordmark


def render(size: int, logo: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # White rounded tile, drawn oversized then downsampled for smooth corners.
    ss = 4
    tile = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    inset = int(size * MARGIN * ss)
    ImageDraw.Draw(tile).rounded_rectangle(
        [inset, inset, size * ss - inset - 1, size * ss - inset - 1],
        radius=int(size * ss * 0.20), fill=(255, 255, 255, 255))
    canvas.alpha_composite(tile.resize((size, size), Image.LANCZOS))

    # Wordmark, scaled to the tile width and centred.
    usable = size * (1 - 2 * MARGIN) * (1 - 2 * PADDING)
    w = max(1, int(usable))
    h = max(1, int(w * logo.height / logo.width))
    if h > usable:                      # never overflow the tile vertically
        h = max(1, int(usable))
        w = max(1, int(h * logo.width / logo.height))
    canvas.alpha_composite(logo.resize((w, h), Image.LANCZOS),
                          ((size - w) // 2, (size - h) // 2))
    return canvas


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"logo not found: {SOURCE}")
    logo = Image.open(SOURCE).convert("RGBA")
    frames = [render(s, logo) for s in SIZES]
    frames[0].save(TARGET, format="ICO",
                   sizes=[(s, s) for s in SIZES], append_images=frames[1:])
    print(f"wrote {TARGET}  ({TARGET.stat().st_size / 1024:.1f} KB, "
          f"sizes: {', '.join(str(s) for s in SIZES)})")


if __name__ == "__main__":
    main()

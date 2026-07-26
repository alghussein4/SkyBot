"""One-off: generate skybot.ico — a friendly robot-cloud on a blue gradient."""
from PIL import Image, ImageDraw

def draw(size: int) -> Image.Image:
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Rounded-square gradient background (blue -> violet)
    r = max(2, s // 5)
    for y in range(s):
        t = y / max(1, s - 1)
        color = (int(79 + (123 - 79) * t), int(142 + (92 - 142) * t), int(247 + (240 - 247) * t), 255)
        d.line([(0, y), (s, y)], fill=color)
    # Round the corners via mask
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=r, fill=255)
    img.putalpha(mask)
    # Robot head: white rounded rect
    m = s * 0.22
    head = [m, s * 0.30, s - m, s * 0.78]
    d.rounded_rectangle(head, radius=max(1, s // 10), fill=(255, 255, 255, 235))
    # Antenna
    d.line([(s * 0.5, s * 0.30), (s * 0.5, s * 0.18)], fill=(255, 255, 255, 235), width=max(1, s // 24))
    d.ellipse([s * 0.5 - s * 0.045, s * 0.135, s * 0.5 + s * 0.045, s * 0.225], fill=(53, 194, 143, 255))
    # Eyes
    ew = s * 0.075
    for cx in (s * 0.38, s * 0.62):
        d.ellipse([cx - ew, s * 0.46 - ew, cx + ew, s * 0.46 + ew], fill=(13, 18, 32, 255))
    # Smile
    d.arc([s * 0.36, s * 0.50, s * 0.64, s * 0.68], start=20, end=160,
          fill=(13, 18, 32, 255), width=max(1, s // 28))
    return img

base = draw(256)
base.save(r"X:\SkyBot\skybot.ico",
          sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon written")

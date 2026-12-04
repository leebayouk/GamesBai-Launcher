"""Generate a crisp multi-resolution icon.ico matching GamesBai Launcher's neon gamepad branding."""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


def render_brand_icon(size: int = 1024) -> Image.Image:
    """Render high-res supersampled launcher icon (dark squircle, purple->teal neon border, gamepad)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(size * 0.055)
    radius = int(size * 0.24)
    box = [pad, pad, size - pad, size - pad]

    # 1) Soft outer neon glow
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.rounded_rectangle(
        [pad - int(size * 0.01), pad - int(size * 0.01), size - pad + int(size * 0.01), size - pad + int(size * 0.01)],
        radius=radius,
        outline=(168, 85, 247, 150),
        width=int(size * 0.045),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=size * 0.032))
    img = Image.alpha_composite(img, glow)

    # 2) Diagonal purple-to-teal gradient border mask
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gpix = grad.load()
    c1 = (168, 85, 247)   # Purple #a855f7
    c2 = (20, 184, 166)   # Teal   #14b8a6
    denom = max(1, (size - 1) * 2)
    for y in range(size):
        for x in range(size):
            t = (x + y) / denom
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            gpix[x, y] = (r, g, b, 255)

    outer_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(outer_mask).rounded_rectangle(box, radius=radius, fill=255)

    border_w = max(4, int(size * 0.048))
    inner_box = [pad + border_w, pad + border_w, size - pad - border_w, size - pad - border_w]
    inner_radius = max(8, radius - border_w)

    # Composite outer gradient squircle
    border_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    border_layer.paste(grad, (0, 0), outer_mask)
    img = Image.alpha_composite(img, border_layer)

    # 3) Inner deep dark-indigo background with subtle top-left radial glow
    inner_bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ib_pix = inner_bg.load()
    cx, cy = size * 0.32, size * 0.25
    max_d = size * 0.85
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - cx, y - cy) / max_d
            f = max(0.0, 1.0 - d)
            r = int(18 + 32 * f)
            g = int(16 + 18 * f)
            b = int(38 + 46 * f)
            ib_pix[x, y] = (r, g, b, 255)

    inner_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(inner_mask).rounded_rectangle(inner_box, radius=inner_radius, fill=255)
    inner_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner_layer.paste(inner_bg, (0, 0), inner_mask)
    img = Image.alpha_composite(img, inner_layer)

    # 4) Crisp white pill gamepad silhouette in the center
    draw = ImageDraw.Draw(img)
    gw = int(size * 0.62)
    gh = int(size * 0.39)
    gx0 = (size - gw) // 2
    gy0 = (size - gh) // 2
    gx1 = gx0 + gw
    gy1 = gy0 + gh
    draw.rounded_rectangle([gx0, gy0, gx1, gy1], radius=gh // 2, fill=(255, 255, 255, 255))

    # D-pad (left side, dark indigo)
    d_cx = gx0 + int(gw * 0.29)
    d_cy = gy0 + gh // 2
    arm = int(gh * 0.28)
    thick = max(4, int(gh * 0.145))
    dcol = (22, 20, 42, 255)
    draw.rounded_rectangle([d_cx - thick // 2, d_cy - arm, d_cx + thick // 2, d_cy + arm], radius=thick // 2, fill=dcol)
    draw.rounded_rectangle([d_cx - arm, d_cy - thick // 2, d_cx + arm, d_cy + thick // 2], radius=thick // 2, fill=dcol)

    # Action buttons (right side: purple top-left, teal bottom-right, soft blue top-right, coral bottom-left)
    btn_r = max(3, int(gh * 0.105))
    bx_base = gx0 + int(gw * 0.68)
    by_base = gy0 + gh // 2
    off = int(gh * 0.14)
    buttons = [
        (bx_base - off // 2, by_base - off, (168, 85, 247, 255)),   # Purple
        (bx_base + off,      by_base + off // 2, (20, 184, 166, 255)),  # Teal
        (bx_base + off,      by_base - off, (96, 165, 250, 255)),   # Blue
        (bx_base - off // 2, by_base + off // 2, (251, 113, 133, 255)), # Coral
    ]
    for bx, by, col in buttons:
        draw.ellipse([bx - btn_r, by - btn_r, bx + btn_r, by + btn_r], fill=col)

    return img


def generate_ico(output_path: str = "icon.ico"):
    master = render_brand_icon(512)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(output_path, format="ICO", sizes=sizes)
    return Path(output_path)


if __name__ == "__main__":
    out = generate_ico("icon.ico")
    print(f"Generated {out} ({out.stat().st_size} bytes)")

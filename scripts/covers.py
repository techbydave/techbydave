"""Branded cover images for TechByDave posts (used by build.py, needs Pillow).

Every post photo gets the same look as Dave's Bose cover: deep navy, the photo in a rounded card
with a blue glow under it.

  wide   1600x800 WebP, no text: post page hero and homepage cards (the headline sits next to it there)
  thumb   640x320 WebP, the same picture smaller for the cards
  share  1200x630 JPEG with the verdict, headline (prices in blue) and TechByDave: link previews

Product shots on a plain background sit inside the card on that same colour; busy scenes fill it.
"""
import os
import re

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_XB = os.path.join(HERE, "cover_fonts", "PlusJakartaSans-ExtraBold.ttf")
FONT_B = os.path.join(HERE, "cover_fonts", "PlusJakartaSans-Bold.ttf")

NAVY = (5, 9, 19)
NAVY_LIFT = (18, 48, 103)
SKY = (92, 200, 255)
GLOW = (40, 170, 255)
WHITE = (244, 246, 249)
MUTED = (168, 176, 189)
AMBER = (255, 191, 61)
VERDICTS = {"BUY": ("Worth it", (47, 191, 113)), "WAIT": ("Wait", (198, 204, 214)), "SKIP": ("Skip", (239, 90, 90))}
PRICE_RE = re.compile(r"((?:CA|US|C)?\$\s?\d[\d,]*(?:\.\d+)?)")
SS = 3  # supersampling for smooth rounded corners


def _font(path, size):
    return ImageFont.truetype(path, size)


def _background(w, h, lift_at=(0.5, -0.05), spread=1.0):
    """Navy with a soft blue light from above."""
    g = Image.radial_gradient("L").resize((int(w * 1.3 * spread), int(h * 1.6 * spread)), Image.BILINEAR)
    # radial_gradient is 0 in the middle and 181 at the circle's edge: turn that into a smooth 255 -> 0
    # falloff that reaches 0 inside the square, so no hard edges show where it's pasted.
    g = g.point(lambda v: int(255 * (lambda t: t * t * (3 - 2 * t))(max(0.0, 1 - v / 181))))
    mask = Image.new("L", (w, h), 0)
    mask.paste(g, (int(w * lift_at[0] - g.width / 2), int(h * lift_at[1] - g.height / 2)))
    mask = mask.point(lambda v: int(v * 0.85))
    return Image.composite(Image.new("RGB", (w, h), NAVY_LIFT), Image.new("RGB", (w, h), NAVY), mask)


def _glow(canvas, box, strength=0.55):
    """A blurred blue ellipse, drawn at quarter size so the blur stays cheap."""
    w, h = canvas.size
    q = 4
    layer = Image.new("L", (w // q, h // q), 0)
    x0, y0, x1, y1 = (v // q for v in box)
    ImageDraw.Draw(layer).ellipse((x0, y0, x1, y1), fill=int(255 * strength))
    layer = layer.filter(ImageFilter.GaussianBlur(max(6, (x1 - x0) // 6))).resize((w, h), Image.BILINEAR)
    canvas.paste(Image.new("RGB", (w, h), GLOW), (0, 0), layer)


def _round_mask(size, radius):
    w, h = size
    big = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), radius=radius * SS, fill=255)
    return big.resize((w, h), Image.LANCZOS)


def _plain_border(im):
    """(is_plain, colour): whether the photo sits on a flat background, and that background's colour."""
    small = im.convert("RGB").resize((96, max(1, round(96 * im.height / im.width))), Image.BILINEAR)
    w, h = small.size
    b = max(2, w // 24)
    strips = [small.crop((0, 0, w, b)), small.crop((0, h - b, w, h)), small.crop((0, 0, b, h)), small.crop((w - b, 0, w, h))]
    px = []
    for s in strips:
        px.extend(s.getdata())
    n = len(px)
    mean = tuple(sum(p[i] for p in px) / n for i in range(3))
    var = sum(sum((p[i] - mean[i]) ** 2 for i in range(3)) for p in px) / (3 * n)
    return var ** 0.5 < 14, tuple(int(v) for v in mean)


def _load(path):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    return im.convert("RGB")


def _photo_card(photo, size, radius):
    """The photo fitted into a rounded card: contained on its own background, or filling the card."""
    w, h = size
    plain, colour = _plain_border(photo)
    if plain:
        card = Image.new("RGB", size, colour)
        pad = 0.10
        # Cut away the empty background around the product so it fills the card.
        diff = ImageChops.difference(photo, Image.new("RGB", photo.size, colour)).convert("L").point(lambda v: 255 if v > 24 else 0)
        box = diff.getbbox()
        fit = photo.crop(box) if box else photo.copy()
        fit.thumbnail((int(w * (1 - 2 * pad)), int(h * (1 - 2 * pad))), Image.LANCZOS)
        card.paste(fit, ((w - fit.width) // 2, (h - fit.height) // 2))
    else:
        card = ImageOps.fit(photo, size, Image.LANCZOS, centering=(0.5, 0.5))
    return card, _round_mask(size, radius)


def _wrap(draw, words, font, width):
    lines, line = [], ""
    for wd in words:
        test = (line + " " + wd).strip()
        if draw.textlength(test, font=font) <= width or not line:
            line = test
        else:
            lines.append(line)
            line = wd
    if line:
        lines.append(line)
    return lines


def _draw_headline(draw, text, box, max_size=66, min_size=38, max_lines=4, align="left"):
    """Wraps and shrinks the headline to fit; prices are drawn in sky blue."""
    x0, y0, x1, y1 = box
    width = x1 - x0
    words = text.split()
    for size in range(max_size, min_size - 1, -2):
        font = _font(FONT_XB, size)
        lines = _wrap(draw, words, font, width)
        lh = round(size * 1.08)
        if len(lines) <= max_lines and lh * len(lines) <= (y1 - y0):
            break
    else:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,;:") + "…"
    total = lh * len(lines)
    y = y0 + ((y1 - y0) - total) // 2
    for ln in lines:
        lw = draw.textlength(ln, font=font)
        x = x0 if align == "left" else x0 + (width - lw) / 2
        for part in PRICE_RE.split(ln):
            if not part:
                continue
            draw.text((x, y), part, font=font, fill=SKY if PRICE_RE.fullmatch(part) else WHITE)
            x += draw.textlength(part, font=font)
        y += lh
    return y


def _pill(draw, xy, text, font, outline=True, fill=None, color=SKY, pad=(18, 11)):
    x, y = xy
    tw = draw.textlength(text, font=font)
    asc, desc = font.getmetrics()
    h = asc + desc + pad[1] * 2 - 4
    box = (x, y, x + tw + pad[0] * 2, y + h)
    edge = tuple(int(c * 0.6 + n * 0.4) for c, n in zip(color, NAVY))  # the text colour, dimmed
    draw.rounded_rectangle(box, radius=h // 2, outline=edge if outline else None, width=2, fill=fill)
    draw.text((x + pad[0], y + pad[1] - 2), text, font=font, fill=color)
    return box


def make_wide(photo, out_wide, out_thumb):
    W, H = 1600, 800
    canvas = _background(W, H)
    cw, ch = 1000, 600
    cx, cy = (W - cw) // 2, 64
    _glow(canvas, (cx + 120, cy + ch - 70, cx + cw - 120, cy + ch + 110), 0.6)
    card, mask = _photo_card(photo, (cw, ch), 36)
    canvas.paste(card, (cx, cy), mask)
    canvas.save(out_wide, "WEBP", quality=82, method=4)
    canvas.resize((640, 320), Image.LANCZOS).save(out_thumb, "WEBP", quality=80, method=4)


def make_share(title, verdict, photo, out_path):
    W, H = 1200, 630
    canvas = _background(W, H, lift_at=(0.28 if photo else 0.5, -0.1))
    draw = ImageDraw.Draw(canvas)
    tag_font = _font(FONT_XB, 19)
    pill_font = _font(FONT_XB, 21)
    word = VERDICTS.get((verdict or "").strip().upper())
    pill_text = f"MY VERDICT: {word[0].upper()}" if word else "HONEST REVIEW"
    pill_color = word[1] if word else SKY

    if photo is not None:
        cw, ch, cx, cy = 520, 420, 56, 74
        _glow(canvas, (cx + 60, cy + ch - 50, cx + cw - 60, cy + ch + 90), 0.6)
        card, mask = _photo_card(photo, (cw, ch), 30)
        canvas.paste(card, (cx, cy), mask)
        draw = ImageDraw.Draw(canvas)
        # "WORTH IT OR A WASTE?" tag on the photo, like the Bose cover
        t1, t2, t3 = "WORTH IT ", "OR", " A WASTE?"
        tw = sum(draw.textlength(t, font=tag_font) for t in (t1, t2, t3))
        tx, ty = cx + 20, cy + 20
        draw.rounded_rectangle((tx, ty, tx + tw + 32, ty + 40), radius=20, fill=(14, 22, 48))
        x = tx + 16
        for t, col in ((t1, (255, 255, 255)), (t2, AMBER), (t3, (255, 255, 255))):
            draw.text((x, ty + 9), t, font=tag_font, fill=col)
            x += draw.textlength(t, font=tag_font)
        col_x0, col_x1 = 628, 1148
        _pill(draw, (col_x0, 92), pill_text, pill_font, color=pill_color)
        _draw_headline(draw, title, (col_x0, 150, col_x1, 470), max_size=60, min_size=36, max_lines=5)
        brand_y = 520
        _brand(draw, col_x0, brand_y, align="left")
    else:
        pf = pill_font
        pw = draw.textlength(pill_text, font=pf) + 36
        _pill(draw, ((W - pw) / 2, 90), pill_text, pf, color=pill_color)
        _draw_headline(draw, title, (110, 150, W - 110, 470), max_size=76, min_size=44, max_lines=4, align="center")
        _brand(draw, W // 2, 520, align="center")
    canvas.save(out_path, "JPEG", quality=88, optimize=False, progressive=True)


def _brand(draw, x, y, align="left"):
    name_font = _font(FONT_XB, 34)
    url_font = _font(FONT_B, 24)
    name, url = "TechByDave", "techbydave.com"
    nw = draw.textlength(name, font=name_font)
    uw = draw.textlength(url, font=url_font)
    dot = 14
    total = dot + 14 + nw + 26 + uw
    x0 = x if align == "left" else x - total / 2
    draw.ellipse((x0, y + 13, x0 + dot, y + 13 + dot), fill=AMBER)
    draw.text((x0 + dot + 14, y), name, font=name_font, fill=(255, 255, 255))
    draw.text((x0 + dot + 14 + nw + 26, y + 9), url, font=url_font, fill=SKY)


def make_covers(posts, images_dir, out_dir, slugify, image_name):
    """Builds covers for every post. Returns {slug: {"wide", "thumb", "share"}} with paths relative
    to the site's images/ folder. A post whose photo can't be read still gets a text-only share card."""
    os.makedirs(out_dir, exist_ok=True)
    done = {}
    photos = {}
    for meta in posts:
        slug = meta["slug"]
        img = (meta.get("image") or "").strip()
        photo = None
        if img and not img.startswith("http"):
            name = image_name(img)
            path = os.path.join(images_dir, name)
            if os.path.isfile(path):
                try:
                    if name not in photos:
                        photos[name] = _load(path)
                    photo = photos[name]
                except Exception as e:  # unusual file: text-only share card, no wide cover
                    print(f"NOTE: couldn't read '{name}' for the cover ({e}).")
        entry = {}
        try:
            if photo is not None:
                make_wide(photo, os.path.join(out_dir, f"{slug}-1600.webp"), os.path.join(out_dir, f"{slug}-640.webp"))
                entry["wide"] = f"_c/{slug}-1600.webp"
                entry["thumb"] = f"_c/{slug}-640.webp"
            make_share(meta.get("title", ""), meta.get("verdict", ""), photo, os.path.join(out_dir, f"{slug}-share.jpg"))
            entry["share"] = f"_c/{slug}-share.jpg"
        except Exception as e:
            print(f"NOTE: couldn't make the cover for '{slug}' ({e}).")
        if entry:
            done[slug] = entry
    return done

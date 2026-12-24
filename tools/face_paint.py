"""The Sneakz face print: the flat artwork that tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py        writes tools/chassis/face.png (the box top, K px per face pixel)

Pale mint with a fine dark speckle, two golden halftone bands slanting behind the knob rows, and a golden cat burglar
sneaking up behind the title: the lamp is its nose, the footswitch its mouth. Dark green lettering, a thin frame with the
Greasy.wtf mark reading down the channel at the lower left. All drawn here. Lighting, hardware and relief come from
Blender. It also holds the palette and the small drawing helpers make_skin.py shares. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402  the Greasy.wtf mark (tools/brand/greasy-wtf.svg), the family logo

FONT_JURA = os.path.join(HERE, "fonts", "Jura-VF.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
OUT = os.path.join(HERE, "chassis")
K = 5                                   # print pixels per face pixel
SS = 3
W, HT = 1280, 628
W_FACE = 400                            # the face canvas covers x 0..400 in face pixels
SWEEP = 290.0

# Palette: read off photos of the pedal by eye, muted a step (house rule 2026-12-09)
METAL = (190, 215, 195)              # the pale mint enclosure
METAL_DK = (150, 176, 156)
FLAKE = (92, 118, 102)               # its speckle is darker than the paint
INK = (22, 56, 36)                   # the dark green print
GOLD = (224, 190, 58)                # the golden yellow
GOLD_HI = (240, 214, 104)
LED_RED = (236, 40, 34)
SLOT_FILL = (28, 48, 36)
INK_DARK = (20, 46, 31)


def font(path, size):
    return ImageFont.truetype(path, size)


def jura(size, weight="Bold"):
    f = ImageFont.truetype(FONT_JURA, size)
    f.set_variation_by_name(weight)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm", stroke=0):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right. stroke: extra weight (px)."""
    widths = [d.textlength(ch, font=fnt) + stroke for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    for ch, w_ in zip(text, widths):
        d.text((x + stroke / 2, xy[1]), ch, font=fnt, fill=fill, anchor="lm", stroke_width=int(stroke), stroke_fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    d = ImageDraw.Draw(Image.new("L", (4, 4)))
    return sum(d.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def fit_label(dst, xy, text, fnt, fill, max_w, track=0.0, stroke=0):
    """A label centred on xy, condensed sideways (never shrunk in height) when it is wider than max_w, the way the
    pedal's own square condensed lettering fits under a knob. dst: an RGBA layer or an RGB page."""
    w = text_width(text, fnt, track) + stroke * len(text)
    hgt = int(fnt.size * 1.7)
    t = Image.new("RGBA", (int(w + fnt.size), hgt), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(t), (t.width / 2, hgt / 2), text, fnt, fill, track=track, stroke=stroke)
    if w > max_w:
        t = t.resize((max(1, int(t.width * max_w / w)), hgt), Image.LANCZOS)
    comp(dst, t, (int(round(xy[0] - t.width / 2)), int(round(xy[1] - hgt / 2))))


def comp(dst, src, pos=(0, 0)):
    if dst.mode == "RGB":
        dst.paste(src, pos, src)
    else:
        dst.alpha_composite(src, pos)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = math.radians(angle_deg)
    p = xx * math.cos(a) + yy * math.sin(a)
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    out = np.array(c1, np.float32)[None, None, :] * (1 - t[..., None]) + np.array(c2, np.float32)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def blur_arr(a, r):
    im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(r))
    return np.asarray(im, np.float32) / 255


def frac_to_angle(f, sweep=SWEEP):
    return math.radians(-90 - sweep / 2 + sweep * f)


def flake_metal(w, h, base, seed, flake=0.010, grain=4.0):
    """Metallic paint with a fine flake: small bright and dark specks on a slightly mottled base."""
    rng = np.random.default_rng(seed)
    a = np.zeros((h, w, 3), np.float32) + np.array(base, np.float32)
    mott = rng.normal(0, 1, (h // 8 + 2, w // 8 + 2)).astype(np.float32)
    mott = np.asarray(Image.fromarray(np.clip(mott * 40 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.BICUBIC),
                      np.float32) / 40 - 3.2
    a += mott[..., None] * 1.6
    a += rng.normal(0, grain, (h, w))[..., None]
    sp = rng.random((h, w))
    bright = sp < flake
    dark = (sp > 1 - flake * 0.6)
    a[bright] = a[bright] * 0.35 + np.array(FLAKE, np.float32) * 0.65
    a[dark] *= 0.86
    return a


def smooth(points, n=8):
    """Catmull-Rom through the points (open)."""
    if len(points) < 3:
        return points
    out = []
    pts_ = [points[0]] + list(points) + [points[-1]]
    for i in range(1, len(pts_) - 2):
        p0, p1, p2, p3 = pts_[i - 1], pts_[i], pts_[i + 1], pts_[i + 2]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 +
                                    (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in range(2)))
    out.append(points[-1])
    return out


def smooth_closed(points, n=8):
    pts_ = list(points) + list(points[:3])
    return smooth(pts_, n)[n: n * (len(points) + 1)]


def draw_rot_text(layer, text, fnt, fill, center, angle, track, stroke=0):
    """Text rotated by `angle` degrees (counter-clockwise), centred on `center` (layer pixels)."""
    w = int(text_width(text, fnt, track) + fnt.size + stroke * len(text))
    t = Image.new("RGBA", (w, int(fnt.size * 1.6)), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(t), (w / 2, t.height / 2), text, fnt, fill, track=track, stroke=stroke)
    t = t.rotate(angle, resample=Image.BICUBIC, expand=True)
    layer.alpha_composite(t, (int(center[0] - t.width / 2), int(center[1] - t.height / 2)))


def halftone(k, cells, box=None):
    """A 45 degree dot screen. cells(x, y) -> 0..1 dot size at a face pixel. Returns an L mask at k x."""
    m = Image.new("L", (W_FACE * k, HT * k), 0)
    d = ImageDraw.Draw(m)
    p = 5.4
    for j in range(int(HT / p * 2)):
        for i in range(int(W_FACE / p) + 1):
            x, y = (i + 0.5 * (j % 2)) * p, j * p / 2
            v = cells(x, y)
            if v <= 0.03:
                continue
            r = p * 0.56 * math.sqrt(min(1.0, v)) * k
            d.ellipse([x * k - r, y * k - r, x * k + r, y * k + r], fill=255)
    return m


def band(x, y, row):
    """How deep (0..1) a face pixel lies in the golden band behind a knob row: it climbs to the right."""
    c = G.KY[row] + 6 - (x - 194) * 0.16
    return max(0.0, 1.0 - abs(y - c) / 50.0)


CX, EY = G.LEDS["main"]                 # the cat's axis and its nose


def mirror(pts):
    return [(2 * CX - x, y) for x, y in pts]


def cat():
    """The burglar, symmetrical about the lamp: (head outline, mask band, right eye, right pupil)."""
    q = lambda pts: [(CX + (x - CX) * 0.92, y) for x, y in pts]
    right = q([(CX, 304), (CX + 40, 306), (CX + 66, 300), (CX + 104, 276), (CX + 124, 298), (CX + 130, 352), (CX + 133, 410), (CX + 129, 460),
             (CX + 112, 508), (CX + 84, 552), (CX + 66, 590)])
    head = smooth(right) + smooth(mirror(right))[::-1]
    r = q([(CX, 424), (CX + 34, 415), (CX + 76, 407), (CX + 114, 408), (CX + 131, 420), (CX + 130, 440), (CX + 116, 460), (CX + 82, 474), (CX + 44, 470),
         (CX + 20, 456), (CX, 450)])
    mask = smooth(r) + smooth(mirror(r))[::-1]
    eye = smooth_closed(q([(CX + 32, 444), (CX + 52, 430), (CX + 78, 424), (CX + 104, 430), (CX + 94, 448), (CX + 70, 458), (CX + 46, 456)]))
    pupil = smooth_closed(q([(CX + 72, 426), (CX + 79, 440), (CX + 71, 456), (CX + 64, 442)]))
    return head, mask, eye, pupil


def text_block(text, w, h, fnt, stroke, track):
    """One title line stretched to w x h pixels: square letters with an even, heavy stroke. Returns an L mask."""
    t = Image.new("L", (int(text_width(text, fnt, track) + fnt.size + stroke * len(text) * 2), int(fnt.size * 1.8)), 0)
    tracked(ImageDraw.Draw(t), (t.width / 2, t.height / 2), text, fnt, 255, track=track, stroke=stroke)
    return t.crop(t.getbbox()).resize((int(w), int(h)), Image.LANCZOS)


def paint():
    k = K
    size = (W_FACE * k, HT * k)
    sc = lambda ps: [(x * k, y * k) for x, y in ps]
    x0, y0, x1, y1 = G.BORDER
    rng_paint = flake_metal(size[0], size[1], METAL, 106, flake=0.0, grain=2.0)
    # the speckle: single dark grains, print-sized, so that they survive the scaling to the screen
    rng = np.random.default_rng(106)
    sp = Image.new("L", size, 0)
    sd = ImageDraw.Draw(sp)
    for x, y, r, a in zip(rng.random(5200) * size[0], rng.random(5200) * size[1], 0.35 + 0.55 * rng.random(5200) ** 2, rng.integers(60, 170, 5200)):
        sd.ellipse([x - r * k, y - r * k, x + r * k, y + r * k], fill=int(a))
    im = Image.fromarray(np.clip(rng_paint, 0, 255).astype(np.uint8), "RGB")

    def lay(mask, col, alpha=1.0):
        im.paste(Image.new("RGB", size, col), (0, 0), mask.point(lambda v: int(v * alpha)))

    clip = Image.new("L", size, 0)
    ImageDraw.Draw(clip).rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=7 * k, fill=255)
    chan = Image.new("L", size, 255)
    ImageDraw.Draw(chan).rectangle([0, (G.CHANNEL_Y - 6) * k, (G.CHANNEL_X + 6) * k, HT * k], fill=0)
    both = Image.fromarray(np.minimum(np.asarray(clip), np.asarray(chan)))
    mul = lambda a, b: Image.fromarray((np.asarray(a, np.uint16) * np.asarray(b, np.uint16) // 255).astype(np.uint8))

    # ---- the golden bands: solid in the middle, falling apart into dots
    dots = halftone(k, lambda x, y: max(0.0, max(band(x, y, 0), band(x, y, 1)) * 1.25 - 0.05))
    lay(mul(dots, clip), GOLD)
    # ---- the cat: solid gold, its fur falling apart into dots towards the chin
    head, mask, eye, pupil = cat()
    hm = Image.new("L", size, 0)
    ImageDraw.Draw(hm).polygon(sc(head), fill=255)
    solid = halftone(k, lambda x, y: 1.15 if y < 480 else max(0.12, 1.15 - (y - 480) / 105.0))
    full = Image.new("L", size, 0)
    ImageDraw.Draw(full).rectangle([0, 0, size[0], 470 * k], fill=255)
    fur = Image.fromarray(np.maximum(np.asarray(solid), np.asarray(full)))
    lay(mul(mul(hm, both), Image.new("L", size, 255)), METAL)                 # clean ground under the head
    lay(mul(mul(hm, both), fur), GOLD)
    d = ImageDraw.Draw(im)
    mm = Image.new("L", size, 0)
    ImageDraw.Draw(mm).polygon(sc(mask), fill=255)
    lay(mm, INK)
    for e, pu in ((eye, pupil), (mirror(eye), mirror(pupil))):
        d.polygon(sc(e), fill=GOLD_HI)
        d.polygon(sc(pu), fill=INK)
    lx, ly = G.LEDS["main"]
    d.ellipse([(lx - 14) * k, (ly - 14) * k, (lx + 14) * k, (ly + 14) * k], fill=INK)
    # muzzle: a line from the nose, the lip round the footswitch, whiskers
    d.line(sc([(lx, ly + 13), (lx, ly + 34)]), fill=INK, width=int(2.2 * k))
    sx, sy = G.STOMP
    d.arc([(sx - 54) * k, (sy - 54) * k, (sx + 54) * k, (sy + 54) * k], 200, 340, fill=INK, width=int(2.2 * k))
    for s in (-1, 1):
        for a, b, c in (((50, 488), (84, 483), (118, 472)), ((54, 502), (86, 503), (119, 501)), ((56, 516), (86, 525), (114, 536))):
            pts = [(lx + s * q[0], q[1]) for q in (a, b, c)]
            if s < 0:
                pts = [q for q in smooth(pts) if q[0] > G.CHANNEL_X + 9 or q[1] < G.CHANNEL_Y - 9]
            else:
                pts = smooth(pts)
            if len(pts) > 1:
                d.line(sc(pts), fill=INK, width=int(1.7 * k), joint="curve")

    # ---- the frame with the mark's channel
    lw = int(2.2 * k)
    d.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=7 * k, outline=INK, width=lw)
    chx, chy = G.CHANNEL_X, G.CHANNEL_Y
    d.line(sc([(x0, chy), (chx - 8, chy)]), fill=INK, width=lw)
    d.arc([(chx - 16) * k, chy * k - lw // 2, chx * k + lw // 2, (chy + 16) * k], 270, 360, fill=INK, width=lw)
    d.line(sc([(chx, chy + 8), (chx, y1)]), fill=INK, width=lw)
    m = gc_mark.mask(G.MARK_LEN * k).rotate(-90, expand=True)
    im.paste(Image.new("RGB", m.size, INK), (int((x0 + chx) / 2 * k - m.width / 2), int((chy + y1) / 2 * k - m.height / 2)), m)

    # ---- knob names and scales, dark on a clean strip of paint
    lab = jura(17 * k)
    names = (("A CURVE", 0, 0), ("D CURVE", 1, 0), ("LEVEL", 2, 0), ("A LENGTH", 0, 1), ("D LENGTH", 1, 1), ("AUTO THRESH", 2, 1))
    for t, c, r in names:
        fit_label(im, ((G.KX[c] - (3 if c == 2 else 0)) * k, G.LABEL_Y[r] * k), t, lab, rgba(INK), (72 if c == 2 else 80) * k, track=0.4 * k, stroke=1.0 * k)
    d = ImageDraw.Draw(im)
    leg = jura(13 * k)

    def at(c, r, f, rad):
        a = frac_to_angle(f)
        return G.KX[c] + math.cos(a) * rad, G.KY[r] + math.sin(a) * rad

    def small(c, r, f, rad, t, dx=0, dy=0):
        x, y = at(c, r, f, rad)
        tracked(d, ((x + dx) * k, (y + dy) * k), t, leg, INK, track=0, stroke=0.7 * k)

    for c, r, fs in ((0, 1, (0.5,)), (1, 1, (0.5,)), (2, 0, (0.0, 0.5, 1.0))):
        for f in fs:
            d.line(sc([at(c, r, f, 38), at(c, r, f, 44)]), fill=INK, width=int(2 * k))
    for c in (0, 1):                                                          # ~10 ms, 1 s, 6 s
        small(c, 1, 0.0, 44, ".01", dx=-4, dy=-3)
        small(c, 1, 1.0, 44, "6", dx=3, dy=-3)
        small(c, 1, 0.5, 50, "1", dx=8, dy=2)
    small(2, 0, 0.0, 46, "-", dx=-3, dy=-1)
    small(2, 0, 1.0, 46, "+", dx=4, dy=-1)
    for c, fall in ((0, False), (1, True)):                                   # the curve at both ends and at noon
        for f, bend in ((0.0, 1.0), (0.5, 0.0), (1.0, -1.0)):
            x, y = at(c, 0, f, 49 if f != 0.5 else 48)
            x += {0.0: -4, 0.5: 0, 1.0: 4}[f]
            y += {0.0: -6, 0.5: 0, 1.0: -6}[f]
            s = 5.2
            pts = []
            for i in range(17):
                t = i / 16
                v = t ** (2.0 ** (2.3 * bend)) if not fall else 1 - t ** (2.0 ** (-2.3 * bend))
                pts.append((x - s + 2 * s * t, y + s - 2 * s * v))
            d.line(sc(pts), fill=INK, width=int(2 * k), joint="curve")
    for t, f in (("1", 0.17), ("2", 0.35), ("3", 0.5), ("4", 0.645)):          # the tempo multiples
        small(2, 1, f, 47, t)
    small(2, 1, 0.0, 44, "LFO", dx=-4, dy=-2)
    small(2, 1, 1.0, 44, "MAN", dx=-5, dy=-2)

    # ---- the title: two square lines, flush left and right
    for t, y in (("SNEAKZ", G.TITLE_Y[0]), ("IN+OUT", G.TITLE_Y[1])):
        tw, th = (G.TITLE_X[1] - G.TITLE_X[0]) * k, 39 * k
        tm = text_block(t, tw, th, jura(60 * k), 3.4 * k, 3.0 * k)
        im.paste(Image.new("RGB", tm.size, INK), (int(G.TITLE_X[0] * k), int(y * k - th / 2)), tm)
    # ---- lamps' names, jack legends, triangles
    lay_ = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_rot_text(lay_, "CLOCK/KEY", jura(13 * k), rgba(INK), (325 * k, 396 * k), 90, 0.4 * k, stroke=0.7 * k)
    draw_rot_text(lay_, "9VDC", jura(13 * k), rgba(INK), (325 * k, 520 * k), 90, 0.6 * k, stroke=0.7 * k)
    im.paste(lay_, (0, 0), lay_)
    d = ImageDraw.Draw(im)
    tracked(d, ((G.LEDS["trig"][0] - 28) * k, G.LEDS["trig"][1] * k), "TRIG", leg, INK, track=0.4 * k, stroke=0.7 * k)
    tracked(d, ((G.LEDS["env"][0] + 26) * k, G.LEDS["env"][1] * k), "ENV", leg, INK, track=0.4 * k, stroke=0.7 * k)
    for tx, ty, s in ((x1, 330, -1), (x1, 444, -1), (x0, 444 - 16, 1)):
        d.polygon(sc([(tx, ty - 7), (tx, ty + 7), (tx + s * 10, ty)]), fill=INK)
    # the speckle lies in the paint and shows a little through the print
    im.paste(Image.new("RGB", size, (74, 100, 84)), (0, 0), sp.point(lambda v: int(v * 0.8)))
    return im.crop((G.PED_X0 * k, G.PED_Y0 * k, (G.PED_X0 + G.PED_PX_W) * k, (G.PED_Y0 + G.PED_PX_H) * k))


def main():
    os.makedirs(OUT, exist_ok=True)
    im = paint()
    im.save(os.path.join(OUT, "face.png"), optimize=True)
    print("face_paint: face.png %d x %d" % im.size)


if __name__ == "__main__":
    main()

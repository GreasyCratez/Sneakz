#!/usr/bin/env python3
"""Sneakz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

tools/chassis/pedal.png is a path-traced plate of our own model (tools/render_pedal.py, Blender; the print is
tools/face_paint.py): a portrait die-cast box in speckled mint lying on a butcher-block desk (chassis/desk.png,
tools/desk_wood.py). The plate, the desk, the deck knob and anchors.json are checked in, so this script needs only Pillow
and numpy.

PEDAL  Left: the pedal. Live on it: the six knob pointers (film strips drawn in the plate's perspective from the
       anchors), the ENV lamp (follows the envelope), the TRIG lamp (blinks when one starts), the on lamp and the
       footswitch. Right: the control deck, a sheet of the same paint, with the Q-Link columns: A the envelope (A Length,
       A Curve, D Length, D Curve), B what fires it (Auto Thresh, Level, Clock, Key Mode: the pedal's own knobs and
       jacks), C and D ours (Hold, Floor, Detect, Restart / Stereo, Key Cut, Output). Then the SHAPE window, which
       draws the two curves with a live level meter, and the TRIGGER key.
BENT   The circuit-bent controller board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

Q-Links (vertical columns, house rule): a frame is one rectangle per column, on the deck. Program Mode Q-Links carry the
sixteen main controls.

    python tools/make_skin.py <params.json> <out dir> [--preview <dir>]

MIT, (c) 2026 GreasyCratez.
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
import gc_mark  # noqa: E402  the Greasy.wtf mark (tools/brand/greasy-wtf.svg), the family logo since 2026-12-12
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face_geom as G  # noqa: E402
from face_paint import (FONT_SEMI, FONT_MED, METAL, INK, GOLD, GOLD_HI, LED_RED, SLOT_FILL,  # noqa: E402
                        INK_DARK, W, HT, SS, SWEEP, font, jura, rgba, argb, mix, tracked, fit_label, comp,
                        downsample, linear, blur_arr, frac_to_angle, flake_metal)

CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)

MARK_W = 120     # px; the mark stops reading under about 90

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/sneak_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Output", "A Curve", "A Length", "D Curve", "D Length", "Level", "Auto Thresh", "Stomp", "Trigger", "Key Mode", "Clock",
          "Detect", "Restart", "Stereo", "Hold", "Floor", "Key Cut",
          "Steps", "Bounce", "Starve", "Thump", "Jitter", "Leak", "Law", "Bend", "Env Lamp", "Trig Lamp"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Key Mode": ["One Shot", "Gate", "Swell"], "Clock": ["Off", "1 Bar", "1/2", "1/4", "1/8", "1/16"], "Detect": ["Level", "Onset"],
           "Restart": ["Zero", "Glide"], "Stereo": ["Link", "Dual", "Pan"], "Law": ["Stock", "Flip", "Fold"]}
BOOLS = ["Stomp", "Trigger", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Geometry: the pedal comes from the plate; the deck hangs off the pedal's right-most pixel
# ------------------------------------------------------------------------------------------------------------------
MARGIN = 26                                  # wood showing round the deck
GAP = 22                                     # wood between the pedal and the deck


def _pedal_right():
    """The pedal's right-most solid pixel on the screen (its side jacks), read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


PX = _pedal_right() + GAP
PY = MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN

FACE_S = 76                                  # a pedal knob's film strip cell (the pointer only)
OBK = 62                                     # a deck knob's film strip cell
LABEL_PAD = 26
VAL_H = 30
VAL_W = 108
CELL_W = 112
COL_X = tuple(PX + 72 + 134 * i for i in range(4))           # deck columns A..D (centres)
D_TOP = (78, 206, 334, 462)                  # cell tops of a column
ENV_N = 17                                   # pictures of the env lamp and meter (kEnvFrames in src/Sneakz.cpp)
CURVE_N = 33                                 # pictures of one drawn curve
SW2, SH_ = 134, 150                          # one half of the SHAPE window
METER_H = 18
SHAPE_CX = PX + 552 + (PW - 564) // 2        # the axis of the window and the key
SHAPE_X, SHAPE_Y = SHAPE_CX - SW2, 104
METER_Y = SHAPE_Y + SH_ + 10
KEY_TRIG = (SHAPE_CX - 125, 338, 250, 104)


def fpos(name):
    return ANCH["knobs"][name]["c"]


# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def pointer_strip(name, frames=127, positions=None):
    """The white pointer of one pedal knob, turned in the plate's own perspective: the anchors give the knob top's
    centre and one pointer radius along x and along y on the screen. Returns (strip, x, y) of the cell."""
    a = ANCH["knobs"][name]
    c, ex, ey = (np.array(a[k], float) for k in ("c", "ex", "ey"))
    x0, y0 = int(round(c[0])) - FACE_S // 2, int(round(c[1])) - FACE_S // 2
    k = 4
    strip = Image.new("RGBA", (FACE_S, FACE_S * frames), (0, 0, 0, 0))
    pw = 4.3 * k
    for fi in range(frames):
        f = positions[fi] if positions else fi / (frames - 1)
        th = math.radians(-SWEEP / 2 + SWEEP * f)                 # clockwise from noon
        d = math.sin(th) * (ex - c) + math.cos(th) * (ey - c)
        p0 = (c + 0.20 * d - (x0, y0)) * k
        p1 = (c + 1.02 * d - (x0, y0)) * k
        im = Image.new("RGBA", (FACE_S * k, FACE_S * k), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        for off, col in (((k * 0.6, k * 1.0), (0, 0, 0, 150)), ((0, 0), (244, 242, 236, 255))):
            q0, q1 = (p0[0] + off[0], p0[1] + off[1]), (p1[0] + off[0], p1[1] + off[1])
            dr.line([q0, q1], fill=col, width=int(pw))
            for x, y in (q0, q1):
                dr.ellipse([x - pw / 2, y - pw / 2, x + pw / 2, y + pw / 2], fill=col)
        strip.paste(downsample(im, FACE_S, FACE_S), (0, fi * FACE_S))
    return strip, x0, y0


def clean_render(path):
    """A Blender part on a transparent film: its soft shadow fades out before the frame's edge, so no square shows."""
    im = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32)
    al = im[..., 3:4]
    h, w = al.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot(xx - w / 2, yy - h / 2) / (w / 2)
    win = np.clip((0.98 - r) / 0.22, 0, 1)[..., None]
    solid = np.clip((al - 150.0) / 80.0, 0.0, 1.0)
    al = al * (1.0 - (1.0 - win) * (1.0 - solid))
    return Image.fromarray(np.clip(np.concatenate([im[..., :3], al], axis=2), 0, 255).astype(np.uint8), "RGBA")


# the deck knob render (render_pedal.py --knob): 300 px wide, the knob's widest diameter is 300 / 1.45 px
DK_RES = 300
DK_D = DK_RES / 1.45
_PPI = DK_D / (2 * G.KNOB_R * G.UNIT)
DK_TOP_CY = DK_RES / 2 - G.KNOB_H * 0.985 * math.sin(math.radians(12)) * _PPI
DK_MID_CY = (DK_TOP_CY + DK_RES / 2) / 2
DK_TOP_R = DK_D / 2 * 0.78


def knob_strip(size, frames=127, sweep=SWEEP, ring="uni"):
    """Deck knob: the pedal's cap (rendered) inside a golden value ring, lit from the left end ("uni") or from noon
    ("bi"), with the white pointer painted on it."""
    big = size * SS
    c = big / 2
    dia = size * 0.70 * SS
    s = dia / DK_D
    base = clean_render(os.path.join(CHASSIS, "deck_knob.png"))
    base = base.resize((int(round(DK_RES * s)), int(round(DK_RES * s))), Image.LANCZOS)
    ox, oy = c - DK_RES / 2 * s, c - DK_MID_CY * s
    tx, ty = ox + DK_RES / 2 * s, oy + DK_TOP_CY * s
    R = DK_TOP_R * s
    body = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    body.paste(base, (int(round(ox)), int(round(oy))), base)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    ra = big * 0.462
    rw = max(2.6 * SS, big * 0.052)
    box = [c - ra, c - ra, c + ra, c + ra]
    a_lo = -90 - sweep / 2
    pw = 2.7 * SS
    for fi in range(frames):
        f = fi / (frames - 1)
        ang = frac_to_angle(f, sweep)
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.arc(box, a_lo, a_lo + sweep, fill=(30, 30, 32, 210), width=int(rw))
        lo, hi = (a_lo, a_lo + sweep * f) if ring == "uni" else sorted((-90.0, a_lo + sweep * f))
        if hi - lo > 0.8:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).arc(box, lo, hi, fill=rgba(GOLD, 120), width=int(rw * 2.2))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(rw * 0.6)))
            d = ImageDraw.Draw(im)
            d.arc(box, lo, hi, fill=rgba(GOLD), width=int(rw))
        if ring == "bi":
            d.line([(c, c - ra - rw * 0.9), (c, c - ra + rw * 0.9)], fill=rgba(INK), width=int(SS * 1.4))
        im.alpha_composite(body)
        d = ImageDraw.Draw(im)
        ux, uy = math.cos(ang), math.sin(ang) * math.cos(math.radians(12))
        p0, p1 = (tx + ux * R * 0.22, ty + uy * R * 0.22), (tx + ux * R * 0.96, ty + uy * R * 0.96)
        d.line([p0, p1], fill=(244, 242, 236, 255), width=int(pw))
        for x, y in (p0, p1):
            d.ellipse([x - pw / 2, y - pw / 2, x + pw / 2, y + pw / 2], fill=(244, 242, 236, 255))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def lit(height, albedo, light=(-0.52, -0.64, 0.56), amb=0.34, diff=0.72, spec=0.30, shin=26.0):
    """One top-left light on a height map (pixels). albedo: HxWx3 float. Returns HxWx3 float 0..255."""
    gy, gx = np.gradient(height)
    n = np.dstack([-gx, -gy, np.ones_like(height)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    L = np.array(light, np.float32)
    L /= np.linalg.norm(L)
    dif = np.clip((n * L).sum(2), 0, 1)
    Hv = L + np.array([0, 0, 1], np.float32)
    Hv /= np.linalg.norm(Hv)
    sp = np.clip((n * Hv).sum(2), 0, 1) ** shin
    return albedo * (amb + diff * dif)[..., None] + 255.0 * spec * sp[..., None]


def chrome(height, base=200.0):
    """Polished chrome: an environment gradient from the surface normal (sky above, a dark band, floor glow below)."""
    gy, gx = np.gradient(height)
    n = np.dstack([-gx, -gy, np.ones_like(height)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    ny = n[..., 1]
    nx = n[..., 0]
    env = 0.55 + 0.45 * np.tanh(-ny * 4.0)           # tilted up = bright
    env = env - 0.55 * np.exp(-((ny - 0.18) / 0.10) ** 2)    # the dark band
    env = env + 0.25 * np.exp(-((nx + 0.45) / 0.25) ** 2)    # a side light
    v = np.clip(env, 0.05, 1.0) * base + 40
    return np.dstack([v, v * 0.99, v * 0.96])


def screw(size):
    big = size * SS
    c = big / 2
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    r = np.hypot(xx + 0.5 - c, yy + 0.5 - c)
    R = big * 0.42
    h = np.sqrt(np.clip(1 - (r / R) ** 2, 0, 1)) * big * 0.18
    col = chrome(h, 170.0)
    a = np.clip((R - r) / 1.5 + 0.5, 0, 1) * 255
    im = Image.fromarray(np.dstack([np.clip(col, 0, 255), a]).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    for ang in (35, 125):
        u = math.radians(ang)
        d.line([(c - math.cos(u) * R * 0.6, c - math.sin(u) * R * 0.6), (c + math.cos(u) * R * 0.6, c + math.sin(u) * R * 0.6)],
               fill=(60, 60, 64, 255), width=int(big * 0.09))
    return downsample(im, size, size)


def rr_mask(w, h, r, k=1):
    m = Image.new("L", (w * k, h * k), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=r * k, fill=255)
    return m


def lamp_led(size, colour, frames_lit):
    """A small domed red LED in a dark bezel. frames_lit: list of bools, one per frame."""
    out = Image.new("RGBA", (size, size * len(frames_lit)), (0, 0, 0, 0))
    big = size * SS
    c = big / 2
    for fi, on in enumerate(frames_lit):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.34, c - big * 0.34, c + big * 0.34, c + big * 0.34], fill=(40, 36, 32, 255))
        d.ellipse([c - big * 0.34, c - big * 0.34, c + big * 0.34, c + big * 0.34], outline=(96, 90, 80, 255), width=SS)
        yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
        rr = np.hypot(xx + 0.5 - c, yy + 0.5 - c) / (big * 0.25)
        lo = np.array(colour if on else (70, 14, 12), np.float32)
        hi = np.array(mix(colour, (255, 240, 220), 0.6) if on else (140, 40, 34), np.float32)
        t = np.clip(np.hypot(xx + 0.5 - c * 0.86, yy + 0.5 - c * 0.84) / (big * 0.26), 0, 1)[..., None]
        lens = hi * (1 - t) + lo * t
        a = np.clip((1 - rr) * big * 0.25 / 1.5 + 0.5, 0, 1) * 255
        lens_im = Image.fromarray(np.dstack([lens, a]).astype(np.uint8), "RGBA")
        im = Image.alpha_composite(im, lens_im)
        hl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(hl).ellipse([c - big * 0.14, c - big * 0.17, c - big * 0.02, c - big * 0.08], fill=(255, 255, 255, 170))
        im = Image.alpha_composite(im, hl.filter(ImageFilter.GaussianBlur(SS * 0.6)))
        out.paste(downsample(im, size, size), (0, fi * size))
    return out


def curve_strip(rise):
    """Half of the SHAPE window: the attack (left) or the decay (right) as a golden line over its own filled shape, one
    picture per position of its CURVE knob, computed with the engine's own formula (src/sneak_engine.h)."""
    k = 3
    w, h = SW2, SH_
    strip = Image.new("RGBA", (w, h * CURVE_N), (0, 0, 0, 0))
    m_out, m_top, m_bot = 14, 18, 14
    for fi in range(CURVE_N):
        kk = 7.0 * (1.0 - 2.0 * fi / (CURVE_N - 1))
        im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pts = []
        for i in range(81):
            t = i / 80
            if rise:
                v = t if abs(kk) < 0.02 else math.expm1(kk * t) / math.expm1(kk)
                x = m_out + (w - m_out) * t
            else:
                v = 1 - t if abs(kk) < 0.02 else 1 - math.expm1(-kk * t) / math.expm1(-kk)
                x = (w - m_out) * t
            pts.append((x * k, (h - m_bot - (h - m_top - m_bot) * v) * k))
        base = (h - m_bot) * k
        d.polygon([(pts[0][0], base)] + pts + [(pts[-1][0], base)], fill=rgba(GOLD, 62))
        glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).line(pts, fill=rgba(GOLD, 130), width=int(6 * k), joint="curve")
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(2.5 * k)))
        ImageDraw.Draw(im).line(pts, fill=rgba(GOLD_HI), width=int(2.6 * k), joint="curve")
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


def meter_strip():
    """The envelope's level now, as a bar of 16 golden cells growing from the left."""
    w, h, n = 2 * SW2 - 28, METER_H, ENV_N - 1
    strip = Image.new("RGBA", (w, h * ENV_N), (0, 0, 0, 0))
    cw = w / n
    for fi in range(ENV_N):
        im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for i in range(n):
            d.rounded_rectangle([(i * cw + 1.5) * SS, 3 * SS, ((i + 1) * cw - 1.5) * SS, (h - 3) * SS], radius=2 * SS,
                                fill=rgba(mix(GOLD, GOLD_HI, i / n)) if i < fi else (52, 78, 60, 255))
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


def env_lamp(size):
    """The ENV lamp on the pedal: from dark to full red with the envelope."""
    two = lamp_led(size, LED_RED, [False, True])
    off, on = two.crop((0, 0, size, size)), two.crop((0, size, size, 2 * size))
    strip = Image.new("RGBA", (size, size * ENV_N), (0, 0, 0, 0))
    for fi in range(ENV_N):
        strip.paste(Image.blend(off, on, (fi / (ENV_N - 1)) ** 0.7), (0, fi * size))
    return strip


def trigger_pad(on):
    """The TRIGGER key: a chrome footswitch in its own little mint box, beside the pedal's."""
    w, h = KEY_TRIG[2], KEY_TRIG[3]
    k = 3
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([5 * k, 8 * k, (w - 1) * k, (h - 1) * k], radius=14 * k, fill=(10, 26, 16, 150))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(3 * k)))
    bw, bh = (w - 8) * k, (h - 8) * k
    m = np.asarray(rr_mask(bw // k, bh // k, 14, k), np.float32) / 255
    alb = flake_metal(bw, bh, METAL, 9, flake=0.0, grain=2.0)
    rgb = lit(blur_arr(m, 4 * k) * 10 * k, alb, amb=0.60, diff=0.52, spec=0.10, shin=20.0)
    im.alpha_composite(Image.fromarray(np.dstack([np.clip(rgb, 0, 255), m * 255]).astype(np.uint8), "RGBA"), (3 * k, 2 * k))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([11 * k, 10 * k, (w - 13) * k, (h - 14) * k], radius=8 * k, outline=rgba(INK), width=int(1.6 * k))
    # the footswitch: washer, bushing, domed button; pressed a little when on
    cx, cy, R = 62 * k, (h / 2 - 2) * k, 34 * k
    yy, xx = np.mgrid[0:h * k, 0:w * k].astype(np.float32)
    rr = np.hypot(xx - cx, yy - cy)
    hgt = np.where(rr < R, 6.0 * k, 0) + np.where(rr < R * 0.80, 6.0 * k, 0)
    dome = R * (0.50 if on else 0.56)
    hgt = blur_arr(hgt / (30 * k), 1.2 * k) * 30 * k + np.where(rr < dome, np.sqrt(np.clip(1 - (rr / dome) ** 2, 0, 1)), 0) * (5 if on else 11) * k
    col = chrome(hgt, 190.0) * (0.86 if on else 1.0)
    a = np.clip((R - rr) / 2 + 0.5, 0, 1) * 255
    im.alpha_composite(Image.fromarray(np.dstack([np.clip(col, 0, 255), a]).astype(np.uint8), "RGBA"))
    d = ImageDraw.Draw(im)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(60, 66, 62, 255), width=k)
    d.ellipse([cx - dome, cy - dome, cx + dome, cy + dome], outline=(70, 76, 72, 255), width=k)
    tracked(d, (168 * k, (h / 2 - 2) * k), "TRIGGER", jura(24 * k), rgba(INK), track=1.2 * k, stroke=0.9 * k)
    return downsample(im, w, h)


# ------------------------------------------------------------------------------------------------------------------
# The desk and the sheets lying on it
# ------------------------------------------------------------------------------------------------------------------
def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (tools/chassis/desk.png, render_pedal.py --desk)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def sheet(w, h, seed, base=METAL):
    """A sheet of the pedal's mint paint with a lit top-left edge, a shaded right / bottom lip and four screws."""
    k = 2
    bm = np.asarray(rr_mask(w, h, 18, k), np.float32) / 255
    hgt = blur_arr(bm, 4 * k) * 8 * k
    alb = flake_metal(w * k, h * k, base, seed, flake=0.0010, grain=2.0)
    rgb = lit(hgt, alb, amb=0.62, diff=0.48, spec=0.08, shin=20.0)
    yy = np.linspace(0, 1, h * k, dtype=np.float32)[:, None, None]
    rgb = rgb * (1.04 - 0.11 * yy)
    im = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), bm * 255]).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=18 * k, outline=(96, 122, 104, 230), width=k + 1)
    d.line([(20 * k, 2 * k), ((w - 20) * k, 2 * k)], fill=(236, 230, 214, 130), width=k)
    d.line([(2 * k, 20 * k), (2 * k, (h - 20) * k)], fill=(236, 230, 214, 90), width=k)
    im = downsample(im, w, h)
    sc = screw(14)
    for sx, sy in ((6, 6), (w - 20, 6), (6, h - 20), (w - 20, h - 20)):
        im.alpha_composite(sc, (sx, sy))
    return im


def lay_sheet(im, pan, x, y):
    """Lay a sheet on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's
    (the key light is up and to the left)."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def slot(page, cx, y, w=VAL_W, h=VAL_H, fill=SLOT_FILL):
    k = SS
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=8 * k, fill=rgba(SLOT_FILL, 250),
                        outline=(16, 34, 23, 230), width=int(1.4 * k))
    d.line([(8 * k, 3 * k), (w * k - 8 * k, 3 * k)], fill=(0, 0, 0, 150), width=2 * k)
    d.line([(8 * k, h * k - 2 * k), (w * k - 8 * k, h * k - 2 * k)], fill=(236, 248, 238, 170), width=k)
    comp(page, downsample(im, w, h), (int(cx - w / 2), int(y)))


def ticks(d, cx, cy, rad, fracs, col, width=2, ln=5):
    for f in fracs:
        a = frac_to_angle(f)
        d.line([(cx + math.cos(a) * rad, cy + math.sin(a) * rad), (cx + math.cos(a) * (rad + ln), cy + math.sin(a) * (rad + ln))],
               fill=col, width=width)


def halftone_corner(pan, w, h):
    """The face's slanting golden halftone band across the sheet's lower right corner."""
    k = 3
    lay = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    p = 7.0
    for j in range(int(h / p * 2)):
        for i in range(int(w / p) + 1):
            x, y = (i + 0.5 * (j % 2)) * p, j * p / 2
            v = 1.0 - abs(y - (h - 62 - (x - w * 0.8) * 0.22)) / 60.0
            v = v * min(1.0, max(0.0, (x - w * 0.60) / (w * 0.22)))
            if v > 0.04:
                r = p * 0.54 * math.sqrt(min(1.0, v)) * k
                d.ellipse([x * k - r, y * k - r, x * k + r, y * k + r], fill=rgba(GOLD, 200))
    lay = downsample(lay, w, h)
    lay.putalpha(Image.fromarray(np.minimum(np.asarray(lay.getchannel("A")), np.asarray(rr_mask(w, h, 18)))))
    pan.alpha_composite(lay)


COLUMNS = (("A Length", "A Curve", "D Length", "D Curve"), ("Auto Thresh", "Level", "Clock", "Key Mode"),
           ("Hold", "Floor", "Detect", "Restart"), ("Stereo", "Key Cut", "Output"))


def draw_pedal_tab():
    im = desk()
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
    pan = sheet(PW, PH, 21)
    halftone_corner(pan, PW, PH)
    lay_sheet(im, pan, PX, PY)
    im.alpha_composite(plate)                  # last: the pedal's shadow lies across the sheet's near edge
    d = ImageDraw.Draw(im, "RGBA")
    ink = rgba(INK)
    tracked(d, (PX + 26, 47), "THE PEDAL'S OWN", jura(17), ink, track=2.0, anchor="lm", stroke=0.4)
    ox = COL_X[2] - 56
    d.rounded_rectangle([ox, 35, ox + 64, 59], radius=12, fill=rgba(GOLD))
    tracked(d, (ox + 32, 47), "OURS", jura(17), ink, track=2, stroke=0.4)
    tracked(d, (ox + 78, 47), "NOT ON THE PEDAL", jura(16), ink, track=2.0, anchor="lm", stroke=0.4)
    d.line([(PX + 16, 66), (PX + PW - 16, 66)], fill=rgba(INK, 120), width=1)
    d.line([(COL_X[2] - 67, 34), (COL_X[2] - 67, 60)], fill=rgba(INK, 120), width=1)
    for cx, names in zip(COL_X, COLUMNS):
        for top, nm in zip(D_TOP, names):
            fit_label(im, (cx, top + 12), nm.upper(), jura(17), ink, CELL_W - 4, track=1.0, stroke=0.7)
            cy = top + LABEL_PAD + OBK // 2
            n = len(CHOICES[nm]) if nm in CHOICES else 2
            ticks(d, cx, cy, 33, [i / (n - 1) for i in range(n) if 2 * i != n - 1], ink, 2, 5)
            slot(im, cx, top + LABEL_PAD + OBK + 4)
    # the SHAPE window: a dark glass with the two curves and the level meter
    x, y, w, h = SHAPE_X - 8, SHAPE_Y - 8, 2 * SW2 + 16, SH_ + METER_H + 26
    tracked(d, (SHAPE_CX - SW2 // 2, y - 13), "ATTACK", jura(16), ink, track=2.0, stroke=0.5)
    tracked(d, (SHAPE_CX + SW2 // 2, y - 13), "DECAY", jura(16), ink, track=2.0, stroke=0.5)
    k = SS
    g = linear(w * k, h * k, (34, 58, 44), (20, 38, 28)).convert("RGBA")
    g.putalpha(rr_mask(w, h, 12, k))
    gd = ImageDraw.Draw(g)
    gd.rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=12 * k, outline=(12, 28, 18, 255), width=2 * k)
    for i in range(1, 8):
        gx = (8 + 14 + (2 * SW2 - 28) * i / 8) * k
        gd.line([(gx, 22 * k), (gx, (8 + SH_ - 14) * k)], fill=(90, 126, 102, 120 if i == 4 else 55), width=k)
    gd.line([(20 * k, (8 + SH_ - 14) * k), ((w - 20) * k, (8 + SH_ - 14) * k)], fill=(110, 146, 122, 150), width=k)
    im.alpha_composite(downsample(g, w, h), (x, y))
    med = font(FONT_MED, 17)
    tracked(d, (SHAPE_CX, KEY_TRIG[1] + KEY_TRIG[3] + 16), "fires the envelope by hand", med, ink, track=0.2)
    gc_mark.stamp(im, SHAPE_CX - MARK_W // 2, 530, MARK_W, ink)
    return im.convert("RGB")


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def deck_knob(param, cx, top, col, strip="knob_ob.png", **kw):
    return dict(kind="knob", param=param, cx=cx, cy=top + LABEL_PAD + OBK // 2, size=OBK, strip=strip, frames=127,
                top=LABEL_PAD, gap=4, cw=CELL_W, pw=VAL_W, vcol=GOLD_HI, col=col, **kw)


def pedal_widgets():
    wg = []
    for name in G.KNOBS:                                    # the pedal's own six: pointers only, touch
        c = fpos(name)
        wg.append(dict(kind="face", param=name, x=int(round(c[0])) - FACE_S // 2, y=int(round(c[1])) - FACE_S // 2,
                       w=FACE_S, h=FACE_S, strip="ptr_%s.png" % name.replace(" ", "_").lower(), frames=127, col=""))
    for name, param, frames in (("env", "Env Lamp", ENV_N), ("trig", "Trig Lamp", 2), ("main", "Stomp", 2)):
        c = ANCH["lamps"][name]["c"]
        wg.append(dict(kind="led", param=param, cx=int(round(c[0])), cy=int(round(c[1])), size=20,
                       strip="led_%s.png" % name, frames=frames, col=""))
    fs = ANCH["footswitch"]
    s = int(round(fs["right"][0] - fs["left"][0])) + 18
    wg.append(dict(kind="key", param="Stomp", x=int(round(fs["c"][0])) - s // 2, y=int(round(fs["c"][1])) - s // 2, w=s, h=s,
                   img="stomp", col=""))
    for i, params in enumerate(COLUMNS):
        for r, p in enumerate(params):
            wg.append(deck_knob(p, COL_X[i], D_TOP[r], "ABCD"[i]))
    for param, strip, x, y, w, h, n in (("A Curve", "shape_a.png", SHAPE_X, SHAPE_Y, SW2, SH_, CURVE_N),
                                        ("D Curve", "shape_d.png", SHAPE_X + SW2, SHAPE_Y, SW2, SH_, CURVE_N),
                                        ("Env Lamp", "meter.png", SHAPE_X + 14, METER_Y, 2 * SW2 - 28, METER_H, ENV_N)):
        wg.append(dict(kind="pic", param=param, x=x, y=y, w=w, h=h, strip=strip, frames=n, col=""))
    # held while the finger is down (Gate); in the other modes the plugin lets it spring back as well
    wg.append(dict(kind="key", param="Trigger", x=KEY_TRIG[0], y=KEY_TRIG[1], w=KEY_TRIG[2], h=KEY_TRIG[3], img="key_trig", col="", spring=True))
    return wg


FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_dims(wd):
    kh = wd.get("hsize", wd["size"])
    return wd["cw"], wd["top"] + kh + wd["gap"] + VAL_H, kh


def cell_name(wd):
    if wd["kind"] == "face":
        return "cell_%s" % wd["strip"].split(".")[0]
    return "cell_%s_%d_%d_%d_%d_%s%s" % (wd["strip"].split(".")[0], wd["cw"], wd["top"], wd["gap"], wd["pw"],
                                          "m" if wd["param"] in CHOICES else "u", "q" if wd.get("qlink", True) else "t")


def knob_cell_def(wd):
    """Knob + value readout (deck), or the pointer alone (a knob on the pedal). Names and scales are in the background."""
    if wd["kind"] == "face":
        w, h = wd["w"], wd["h"]
        children = [focus_child(w, h),
                    entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "0 0 %d %d" % (w, h),
                          "No", "Show", "Always")]
        return component_definition(acts("knob overlay"), children, "00000000")
    w, h, kh = knob_dims(wd)
    kx = (w - wd["size"]) // 2
    pw = wd["pw"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "%d %d %d %d" % (kx, wd["top"], wd["size"], kh),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(wd["vcol"]), 22.0),
                      "%d %d %d %d" % ((w - pw) // 2, wd["top"] + kh + wd["gap"], pw, VAL_H), "No", "Show", "Always")]
    ov = "menu overlay" if wd["param"] in CHOICES else "knob overlay"
    return component_definition(acts(ov, qlink=wd.get("qlink", True)), children, "00000000")


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        w, h, kh = knob_dims(wd)
        return wd["cx"] - w // 2, wd["cy"] - kh // 2 - wd["top"], w, h
    if k == "led":
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def check_touch(tab, widgets):
    """Every touch target on a tab must stand alone: two that overlap means the later one swallows the earlier one's
    touches (Choirz 0.1.0 shipped controls buried this way; copied from Choruz 0.2.0). LED pictures may overlap."""
    boxes = [(wd["param"] + ("" if "idx" not in wd else " %d" % wd["idx"]), widget_box(wd)) for wd in widgets if wd["kind"] not in ("led", "pic")]
    bad = []
    for i, (na, (ax, ay, aw, ah)) in enumerate(boxes):
        for nb, (bx, by, bw, bh) in boxes[i + 1:]:
            if min(ax + aw, bx + bw) > max(ax, bx) and min(ay + ah, by + bh) > max(ay, by):
                bad.append("%s / %s" % (na, nb))
        if ax < 0 or ay < 0 or ax + aw > W or ay + ah > HT:
            bad.append("%s off the screen" % na)
    if bad:
        sys.exit("make_skin: touch areas overlap on %s: %s" % (tab, "; ".join(bad)))


def column_qrect(widgets, col, gap=8):
    boxes = [widget_box(wd) for wd in widgets if wd.get("col") == col]
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in boxes) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in boxes) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def pedal_qrects():
    wg = pedal_widgets()
    return [column_qrect(wg, c) for c in "ABCD"]


def tui_children(widgets, cell_defs):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", ("ResetOnGestureEnd/" if wd.get("spring") else "") + H(p))]
        k = wd["kind"]
        if k in ("knob", "face"):
            name = cell_name(wd)
            x, y, w, h = widget_box(wd)
            ch.append(entry(p + (" pointer" if k == "face" else ""), name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
        elif k == "key":
            ch.append(entry(p + " key", "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k in ("led", "pic"):
            x, y, w, h = widget_box(wd)
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + (" led" if k == "led" else " picture"), "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always",
                            remap=remap))
    # pictures first, so a control drawn later takes the touch
    return [c for c, wd in zip(ch, widgets) if wd["kind"] in ("led", "pic")] + \
        [c for c, wd in zip(ch, widgets) if wd["kind"] not in ("led", "pic")]


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff5e4330"                   # the desk's brown, so a late image never flashes grey
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), "ff121110")))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), "ff121110")))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], tui_children(pedal_widgets(), cell_defs), bgc, bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_qrects())),
            obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], bchildren, "ff121110", bg_image="bg_bent.png")),
                ("qlinkBoundsData", brects))]
    replacements = []
    for n, c in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(c))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def qmap(groups):
    m = {}
    for c, params in enumerate(groups):
        for r, p in enumerate(params):
            if p:
                m[13 + c - 4 * r] = P[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


PEDAL_COLS = [list(c) + [None] * (4 - len(c)) for c in COLUMNS]
PROGRAM_COLS = [["A Length", "A Curve", "D Length", "D Curve"], ["Auto Thresh", "Level", "Clock", "Key Mode"],
                ["Hold", "Floor", "Detect", "Restart"], ["Stereo", "Key Cut", "Output", "Trigger"]]


def build_qlinks():
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(PEDAL_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", qmap(PROGRAM_COLS)))


def check_qlinks():
    """Every Q-Linked parameter's deck control must sit inside its column's frame."""
    for tab, wg, cols, rects in (("PEDAL", pedal_widgets(), PEDAL_COLS, pedal_qrects()),):
        for c, params in enumerate(cols):
            for p in params:
                if not p:
                    continue
                boxes = [widget_box(wd) for wd in wg if wd["param"] == p and wd.get("col") == "ABCD"[c]]
                if not boxes:
                    sys.exit("make_skin: %s on %s has no control in column %s" % (p, tab, "ABCD"[c]))
                x, y, w, h = map(int, rects[c].split())
                for (bx, by, bw, bh) in boxes:
                    if bx < x or by < y or bx + bw > x + w or by + bh > y + h:
                        sys.exit("make_skin: %s on %s is outside its Q-Link frame" % (p, tab))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"A Length": 0.40, "A Curve": 0.36, "D Length": 0.52, "D Curve": 0.62, "Auto Thresh": 0.35, "Level": 0.5, "Clock": 0.0, "Key Mode": 0.0,
        "Hold": 0.2, "Floor": 0.0, "Detect": 1.0, "Restart": 0.0, "Stereo": 0.0, "Key Cut": 0.0, "Output": 0.5, "Stomp": 1, "Trigger": 0,
        "Env Lamp": 0.69, "Trig Lamp": 1}
DEMO_TEXT = {"A Length": "565 ms", "A Curve": "Exp 28", "D Length": "1.10 s", "D Curve": "Inv 24", "Auto Thresh": "-41 dB", "Level": "+0.0 dB",
             "Clock": "Off", "Key Mode": "One Shot", "Hold": "80 ms", "Floor": "Shut", "Detect": "Onset", "Restart": "Zero", "Stereo": "Link",
             "Key Cut": "Off", "Output": "+0.0 dB"}


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=None):
    im = bg.convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 21)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        v = DEMO.get(p, 0)
        if k in ("knob", "face"):
            fr = wd["frames"]
            fi = int(round(v * (fr - 1)))
            if k == "face":
                comp(im, frame(assets[wd["strip"]], fi, fr), (wd["x"], wd["y"]))
                continue
            w, h, kh = knob_dims(wd)
            x, y, _, _ = widget_box(wd)
            comp(im, frame(assets[wd["strip"]], fi, fr), (wd["cx"] - wd["size"] // 2, y + wd["top"]))
            d.text((wd["cx"], y + wd["top"] + kh + wd["gap"] + VAL_H / 2), DEMO_TEXT.get(p, ""), font=vf, fill=rgba(wd["vcol"]), anchor="mm")
        elif k == "key":
            comp(im, assets[wd["img"] + ("_on.png" if v >= 0.5 else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("led", "pic"):
            fr = wd["frames"]
            comp(im, frame(assets[wd["strip"]], int(round(v * (fr - 1))), fr), widget_box(wd)[:2])
    for q in (qrects or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    check_touch("PEDAL", pedal_widgets())
    check_qlinks()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for wd in pedal_widgets():
        if wd["kind"] == "face":
            save(wd["strip"], pointer_strip(wd["param"])[0])
    save("knob_ob.png", knob_strip(OBK))
    save("led_env.png", env_lamp(20))
    for n in ("trig", "main"):
        save("led_%s.png" % n, lamp_led(20, LED_RED, [False, True]))
    save("shape_a.png", curve_strip(True))
    save("shape_d.png", curve_strip(False))
    save("meter.png", meter_strip())
    fsw = [wd for wd in pedal_widgets() if wd.get("img") == "stomp"][0]
    clear = Image.new("RGBA", (fsw["w"], fsw["h"]), (0, 0, 0, 0))     # the footswitch is in the plate
    for on in (True, False):
        sfx = "_on.png" if on else "_off.png"
        save("stomp" + sfx, clear)
        save("key_trig" + sfx, trigger_pad(on))

    bg = draw_pedal_tab()
    bg.save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in pedal_widgets():
        if wd["kind"] in ("knob", "face"):
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = knob_cell_def(wd)
    tui = build_tui(cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for fn in os.listdir(a.preview):
            if fn.startswith("Sneakz - ") and fn.endswith(".png"):
                os.remove(os.path.join(a.preview, fn))
        render_preview(bg, pedal_widgets(), assets, pedal_qrects()).save(os.path.join(a.preview, "Sneakz - PEDAL.png"))
        render_preview(bg, pedal_widgets(), assets, None).save(os.path.join(a.preview, "Sneakz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Sneakz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()

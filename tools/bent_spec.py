"""bent_spec.py - Sneakz's BENT page: the controller board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Sneakz's board).

The board of a digitally controlled analog VCA pedal, as we imagine it (nobody has published the real one): the
controller (U1) with its 8 MHz crystal (Y1), the DAC that draws the envelope (U2), the VCA (U3), the comparator on the
input (U4), the envelope lamp (D1) and the clock / footswitch jack (J3). The bends:
  STEPS   the DAC's low data lines pulled                 -> the envelope climbs stairs
  BOUNCE  the end-of-decay flag wired back to the trigger -> it fires itself again, smaller and shorter
  STARVE  a trimpot in the VCA's bias                     -> it spits as it closes
  THUMP   the control voltage bodged into the audio       -> every envelope kicks
  JITTER  a finger on the crystal                         -> every length comes out different
  LEAK    a small cap across the VCA                      -> treble creeps past while it is shut
  LAW     three jumpers on the control voltage: STOCK / FLIP (inverted) / FOLD (two humps for one)
  BEND    the toggle that switches all of it in (down = the stock pedal)
Midnight solder mask, a cat burglar on tiptoe with a sack in the copper, REV GC-106.

Q-Links in COLUMNS (the house direction): left column Steps, Bounce, Starve, Thump; right column Jitter, Leak, Law, BEND.
The two-column layout, the mask and the cat are registered here at import, so bent_board.py stays byte-identical to the
family's master.
"""

import math

import bent_board as bb

# ---- Sneakz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("midnight", dict(sub=(20, 27, 42), pour=(46, 60, 88), hi=(58, 74, 104), hi2=(80, 98, 130),
                                     hatch=(74, 92, 124), panel=(13, 18, 29), line=(226, 232, 242), dim=(200, 209, 224),
                                     edge=(10, 14, 24), bevel=(72, 90, 122)))

_mascot_mask = bb.mascot_mask


def _cat_mask(kind, x, y, s=1.0):
    """A cat burglar on tiptoe: a domino mask, one paw to its lips, a sack over the shoulder, the tail in a hook."""
    if kind != "cat burglar":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        (ax, ay) = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def limb(p0, p1, w0, w1):
        ax, ay = p0
        bx, by = p1
        L = math.hypot(bx - ax, by - ay) or 1.0
        nx, ny = -(by - ay) / L, (bx - ax) / L
        poly([(ax + nx * w0, ay + ny * w0), (bx + nx * w1, by + ny * w1), (bx - nx * w1, by - ny * w1),
              (ax - nx * w0, ay - ny * w0)])
        ell(bx, by, w1, w1)

    # the tail: a thin hook up behind
    for k in range(26):
        t = k / 25
        a = math.radians(100 + 230 * t)
        ell(52 + 34 * math.cos(a) - 8 * t, 196 - 60 * t + 26 * math.sin(a), 7 - 1.5 * t, 7 - 1.5 * t)
    # the sack over the shoulder, tied at the neck
    ell(50, 92, 44, 48)
    poly([(74, 50), (92, 70), (112, 58), (98, 42)])
    ell(104, 48, 9, 9)
    poly([(30, 86), (62, 78), (66, 98), (34, 106)], 0)               # its label, cut out
    # body, leaning forward
    ell(118, 156, 34, 54)
    ell(128, 118, 27, 30)
    ell(104, 200, 32, 24)
    # head, ears, the mask with its two eyes
    ell(150, 66, 37, 32)
    poly([(118, 54), (118, 8), (146, 36)])
    poly([(152, 36), (178, 6), (184, 52)])
    poly([(112, 58), (150, 66), (190, 56), (188, 72), (168, 80), (150, 74), (132, 82), (114, 74)], 0)
    ell(134, 69, 5.5, 4.5)
    ell(169, 68, 5.5, 4.5)
    ell(152, 86, 4, 3, 0)                                            # the nose
    # arms: one back to the sack, one paw to the lips
    limb((112, 112), (92, 78), 10, 8)
    limb((140, 124), (184, 126), 10, 8)
    limb((184, 126), (170, 98), 8, 6)
    # legs: a long tiptoe stride
    limb((122, 206), (164, 232), 15, 10)
    limb((164, 232), (170, 278), 9, 6)
    poly([(164, 272), (200, 290), (196, 296), (164, 286)])
    limb((94, 208), (72, 246), 15, 9)
    limb((72, 246), (40, 270), 8, 6)
    poly([(44, 262), (34, 296), (28, 294), (32, 264)])
    # "shh": two little arcs by the paw, and the floor it does not touch
    extras.append((bb.bezier(T(204, 82), T(214, 90), T(214, 104), T(206, 112), 24), 2.0))
    extras.append((bb.bezier(T(216, 72), T(232, 88), T(232, 108), T(218, 122), 24), 2.0))
    extras.append(([T(12, 306), T(214, 306)], 2.0))
    dots.append((T(212, 58)[0], T(212, 58)[1], 3.0 * s))
    return m, extras, dots


bb.mascot_mask = _cat_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
Y1 = (430, 104)          # 8 MHz crystal (JITTER's finger)
U1 = (610, 104)          # the controller (BOUNCE)
U4 = (850, 104)          # the input comparator
D1 = (420, 236)          # envelope lamp
U2 = (520, 300)          # the DAC (STEPS)
JMP = (846, 300)         # LAW jumpers
U3 = (640, 452)          # the VCA (STARVE, THUMP, LEAK)
J3 = (840, 452)          # clock / footswitch jack
BIAS = (850, 196)        # the trimpot in the VCA's bias


def parts(d, lyr):
    _ = lyr
    bb.crystal(d, Y1[0], Y1[1], "8.000", w=64, h=24)
    bb.silk_text(d, (Y1[0] - 40, Y1[1] + 18), "Y1  8 MHz", 12)
    bb.dip(d, U1[0], U1[1], 20, 190, 58, ["MCU", "8-BIT"], print_size=14)
    bb.silk_text(d, (U1[0] - 96, U1[1] - 50), "U1", 14)
    bb.dip(d, U4[0], U4[1], 8, 70, 46, ["COMP"], print_size=12)
    bb.silk_text(d, (U4[0] - 36, U4[1] + 32), "U4  IN SENSE", 12)
    bb.trimpot(d, BIAS[0], BIAS[1], 26, 150)
    bb.silk_text(d, (BIAS[0] - 16, BIAS[1] + 20), "VR1  BIAS", 12)
    bb.led(d, D1[0], D1[1], 9, (226, 36, 40))
    bb.silk_text(d, (D1[0] - 28, D1[1] + 16), "D1  ENV", 12)
    bb.dip(d, U2[0], U2[1], 16, 150, 56, ["DAC", "12-BIT"], print_size=14)
    bb.silk_text(d, (U2[0] - 76, U2[1] - 50), "U2", 14)
    for k in range(3):                                      # LAW jumpers
        bb.silk_rect(d, (JMP[0] - 34 + k * 34 - 12, JMP[1] - 10, JMP[0] - 34 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 54, JMP[1] + 16), "JP1  CV LAW", 12)
    bb.dip(d, U3[0], U3[1], 14, 140, 54, ["VCA", "OTA"], print_size=14)
    bb.silk_text(d, (U3[0] - 70, U3[1] - 48), "U3", 14)
    bb.silk_rect(d, (J3[0] - 30, J3[1] - 22, J3[0] + 30, J3[1] + 22), r=6)
    for k in (-16, 0, 16):
        bb.solder_joint(d, J3[0] + k, J3[1], 5.0)
    bb.silk_text(d, (J3[0] - 34, J3[1] + 28), "J3  CLOCK/KEY", 12)
    bb.electrolytic(d, 450, 440, 15, "C9 100u")
    bb.film_box(d, 750, 58, 34, 18, "100n")
    bb.silk_text(d, (742, 76), "C4", 12)
    bb.resistor(d, 360, 430, 548)
    bb.silk_text(d, (388, 520), "R7", 13)


def _left(name, k, to):
    return dict(kind="knob", param=name, name=name, pad_dx=LPAD, to=to, path=bb.route_hv(lpad(k), to))


def _right(name, k, to):
    return dict(kind="knob", param=name, name=name, pad_dx=RPAD, to=to, path=bb.route_hv(rpad(k), to))


SPEC = dict(
    mask="midnight",
    title="SNEAKZ",
    rev="REV GC-106",
    mascot=("cat burglar", 565, 158, 0.85),
    seed=106,
    top=[_left("Steps", 0, (U2[0] - 60, U2[1] - 26)), _left("Bounce", 1, (U1[0] - 80, U1[1] + 28)),
         _left("Starve", 2, (U3[0] - 60, U3[1] - 26)), _left("Thump", 3, (450, 456))],
    bottom=[_right("Jitter", 0, (Y1[0] + 30, Y1[1] - 10)), dict(kind="knob", param="Leak", name="Leak", pad_dx=RPAD, to=(U3[0] + 72, 412),
                 path=[rpad(1), (792, rpad(1)[1]), (776, rpad(1)[1] + 16), (776, 396), (760, 412), (U3[0] + 72, 412)]),
            dict(kind="seg", param="Law", name="Law", options=["Stock", "Flip", "Fold"]),
            dict(kind="toggle", param="Bend", name="BEND")],
    traces=[
        [(Y1[0] + 34, Y1[1]), (U1[0] - 96, U1[1])],                                   # crystal -> controller
        [(U1[0] - 40, U1[1] + 30), (U2[0] + 20, U2[1] - 28)],                         # controller -> DAC bus
        [(U1[0] + 96, U1[1]), (U4[0] - 36, U4[1])],                                   # comparator -> controller
        [(U2[0] + 76, U2[1]), (JMP[0] - 50, JMP[1])],                                 # DAC -> the control voltage
        [(U2[0], U2[1] + 28), (U3[0] - 40, U3[1] - 28)],                              # control voltage -> VCA
        [(U3[0] + 70, U3[1]), (J3[0] - 30, J3[1])],                                   # ground
        [(D1[0], D1[1] + 10), (U2[0] - 70, U2[1] - 20)],                              # envelope lamp
    ],
    parts=parts,
    tape=[(372, 470, 70, 20, -8, 106)],
    wires=[
        ((BIAS[0] - 12, BIAS[1] - 6), (770, 220), (740, 380), (U3[0] + 40, U3[1] - 28), (226, 60, 60)),            # STARVE
        ((U1[0] + 60, U1[1] + 30), (690, 190), (560, 190), (U1[0] - 60, U1[1] + 30), (240, 200, 40)),              # BOUNCE
        ((464, 436), (500, 416), (560, 408), (U3[0] - 20, U3[1] - 28), (60, 160, 236)),              # THUMP
    ],
    leads=[((U2[0] - 60, U2[1] + 28), (U2[0] + 50, U2[1] + 28), 20, 160, (220, 40, 40), 50)],                      # STEPS
    glue=[(Y1[0], Y1[1], 40, 22)],
    kapton=[(U3[0] + 40, U3[1] + 38, 60, 14, -6, 21)],
    sticker=(880, 360),
    notes=[
        (396, 146, "finger here = JITTER", 18, -3),
        (372, 378, "low bits pulled = STEPS", 18, 2),
        (712, 126, "again!", 19, -3),
        (716, 502, "4p7 across it = LEAK", 17, 2),
        (520, 532, "CV into the audio = THUMP", 18, 2),
        (770, 26, "shh!", 24, 3),
        (856, 574, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250)],
    tag=(860, 410),
    legend=(522, 572),
)

PRODUCT = "Sneakz"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Steps": (0.5, "50 %"), "Bounce": (0.6, "60 %"), "Starve": (0.0, "Off"), "Thump": (0.2, "20 %"),
        "Jitter": (0.35, "35 %"), "Leak": (0.0, "Off"), "Law": (0, ""), "Bend": (1, "")}

"""Sneakz face geometry, shared by the print (face_paint.py), the 3D bake (render_pedal.py) and the skin (make_skin.py).
No dependencies.

Positions are in "face pixels": the box top runs from (PED_X0, PED_Y0) for PED_PX_W x PED_PX_H, the grid Foxhole uses
(the two pedals share one box). Knob, lamp and jack places were estimated from straight-on photos of the pedal. Model
space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
PED_X0, PED_Y0 = 30, 6
PED_PX_W, PED_PX_H = 329, 616
PED_W = 3.40                            # inches across
UNIT = PED_W / PED_PX_W                 # inches per face pixel
PED_L = PED_PX_H * UNIT                 # 6.37 deep
PED_H = 1.30                            # box height
CORNER = 22 * UNIT                      # corner radius

KX = (100, 198, 297)                    # knob columns
KY = (92, 214)                          # knob rows
LABEL_Y = (147, 266)                    # the names under them
KNOB_R = 33.0                           # the knob's widest radius
KNOB_H = 0.50                           # knob height, inches
# name -> (x, y)
KNOBS = {"A Curve": (KX[0], KY[0]), "D Curve": (KX[1], KY[0]), "Level": (KX[2], KY[0]),
         "A Length": (KX[0], KY[1]), "D Length": (KX[1], KY[1]), "Auto Thresh": (KX[2], KY[1])}

LEDS = {"env": (70, 294), "trig": (318, 294), "main": (194, 452)}
LED_R = 7.2                             # lens radius
STOMP = (194, 548)
NUT_R = 38.0                            # footswitch hex nut, centre to corner

BORDER = (54, 37, 336, 604)             # the inset frame
CHANNEL_X, CHANNEL_Y = 97, 482          # the maker's-mark channel along the lower left
MARK_LEN = 96                           # the Greasy.wtf mark, reading down the channel
TITLE_X = (78, 310)                     # the title lines, flush at both ends
TITLE_Y = (329, 381)

JACKS = ((1, 330), (1, 444), (-1, 444))  # (side, face y)


def model_xy(x, y):
    """Face pixels -> inches on the box top."""
    return ((x - PED_X0) - PED_PX_W / 2.0) * UNIT, (PED_PX_H / 2.0 - (y - PED_Y0)) * UNIT

"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --knob] [-- --dry]
[-- --cpu]  (Blender 5.x),
after python tools/face_paint.py and python tools/desk_wood.py --out build/desk.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the plate, 1280 x 628, RGBA on a
transparent film with the pedal's own shadow; make_skin.py lays it over the desk), desk.png (--desk: the butcher-block
desk alone under the same lights, the background of the pages), deck_knob.png (--knob: one knob for the control deck) and
anchors.json (where every live part sits on the screen). All geometry, materials and lighting are original. Positions are
in face pixels / inches (face_geom.py). Same route as Junkz 0.2.0 / Prismz (handbook pedal-3d-process.md,
desk-and-margins.md). --dry prints where the box lands on the screen and renders nothing (for framing).

The box: a portrait die-cast box in pale mint paint with a fine dark speckle under a thin clear coat, the print
(face.png) on the top. Six black scalloped domed knobs (the white pointer is a live film strip in the skin), a chrome
footswitch (washer, hex nut, threaded bushing, black button), three small red lamps in chrome bezels, three side jacks.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
PROJ = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS          # the desk alone (desk.png)
KNOB = "--knob" in ARGS          # one knob for the deck (deck_knob.png)
DRY = "--dry" in ARGS            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SCRATCH = PROJ / "build" / "desk"
SW, SH = 1280, 628
KNOB_RES = 300
TILT_DEG = 12.0


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", TILT_DEG))
DIST = arg("dist", 28.6)
LENS = arg("lens", 70.0)
SHX = arg("shx", 0.0)
CAMX = arg("camx", 5.2)
SHY = arg("shy", 0.0)
KEY = arg("key", 1.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in () if "--cpu" in ARGS else ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = (KNOB_RES, KNOB_RES) if KNOB else (SW, SH)
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


METAL = srgb((190, 215, 195))          # the print's ground, exactly (face_paint.METAL)
FLAKE = srgb((104, 132, 114))        # dark specks on the bare walls; the top has its own in the print
chrome = material("Chrome", (0.86, 0.85, 0.82), 1.0, 0.10)
nickel = material("Satin nickel", (0.62, 0.61, 0.58), 1.0, 0.28)
black = material("Gloss black knob", (0.010, 0.010, 0.012), 0.0, 0.30, 0.35)
button = material("Black button", (0.012, 0.012, 0.014), 0.0, 0.18, 0.6)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.45)
redlens = material("Red lens", srgb((96, 10, 8)), 0.0, 0.10, 0.9)


def enclosure():
    """Satin mint paint: the print on the top, plain paint on the walls, a few dark specks in it."""
    m = material("Mint enclosure", METAL, 0.0, 0.46, 0.22)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / "face.png"))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    top = nt.nodes.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixn = nt.nodes.new("ShaderNodeMix")
    mixn.data_type = "RGBA"
    mixn.inputs["A"].default_value = (*METAL, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], mixn.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
    # the specks: small cells, a few of them dark
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 62.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    sc = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vor.outputs["Color"], sc.inputs["Color"])
    pick = nt.nodes.new("ShaderNodeMapRange")
    pick.inputs["From Min"].default_value = 0.935
    pick.inputs["From Max"].default_value = 0.965
    nt.links.new(sc.outputs["Red"], pick.inputs["Value"])
    amt = nt.nodes.new("ShaderNodeMath")
    amt.operation = "MULTIPLY"
    amt.inputs[1].default_value = 0.40
    nt.links.new(pick.outputs["Result"], amt.inputs[0])
    flake = nt.nodes.new("ShaderNodeMix")
    flake.data_type = "RGBA"
    flake.inputs["B"].default_value = (*FLAKE, 1)
    nt.links.new(amt.outputs["Value"], flake.inputs["Factor"])
    nt.links.new(mixn.outputs["Result"], flake.inputs["A"])
    nt.links.new(flake.outputs["Result"], bsdf.inputs["Base Color"])
    return m


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def rounded_box(name, w, l, h, z0, r, mat, bevel):
    """A die-cast box: a rounded rectangle extruded, its top edge rolled."""
    bm = bmesh.new()
    pts = []
    n = 12
    for cx, cy, a0 in ((w / 2 - r, l / 2 - r, 0), (-w / 2 + r, l / 2 - r, 90), (-w / 2 + r, -l / 2 + r, 180),
                       (w / 2 - r, -l / 2 + r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    lo = [bm.verts.new((x, y, z0)) for x, y in pts]
    hi = [bm.verts.new((x, y, z0 + h)) for x, y in pts]
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.faces.new(hi)
    bm.faces.new(list(reversed(lo)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    mod = o.modifiers.new("Cast edge", "BEVEL")
    mod.width = bevel
    mod.segments = 10
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    for f in me.polygons:
        f.use_smooth = True
    normal = o.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
    normal.keep_sharp = True
    return o


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, lobes=0, depth=0.0, seg=264):
    """A turned part from (z, r, scallop weight) rings, closed with a point on the axis. lobes > 0 cuts that many
    rounded flutes into the rings where the weight is above 0."""
    bm = bmesh.new()
    loops = []
    for z, r, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            cut = 1.0 - depth * kw * (0.5 + 0.5 * math.cos(lobes * a)) ** 2.2 if lobes else 1.0
            loop.append(bm.verts.new((r * cut * math.cos(a), r * cut * math.sin(a), z)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    top = bm.verts.new((0, 0, profile[-1][0] + 0.002))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob(name, x, y, z0, R, h):
    """The pedal's cap: a tall skirt with eleven rounded flutes, a rolled lip, a shallow domed top."""
    prof = [(0.00 * h, 0.96 * R, 1.0), (0.04 * h, 1.00 * R, 1.0), (0.14 * h, 1.00 * R, 1.0), (0.55 * h, 0.95 * R, 1.0),
            (0.72 * h, 0.91 * R, 0.85), (0.82 * h, 0.86 * R, 0.45), (0.89 * h, 0.82 * R, 0.10), (0.94 * h, 0.79 * R, 0.0),
            (0.955 * h, 0.76 * R, 0.0), (0.935 * h, 0.72 * R, 0.0), (0.945 * h, 0.68 * R, 0.0), (0.975 * h, 0.52 * R, 0.0),
            (0.992 * h, 0.30 * R, 0.0), (1.00 * h, 0.08 * R, 0.0)]
    return lathe(name, x, y, z0, prof, black, lobes=11, depth=0.115)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


def lights():
    area("Key softbox", (-8.5, 3.0, 12), 1350 * KEY, (1.0, 0.97, 0.92), 9, 7)
    area("Front fill", (1.5, -11, 7.0), 420 * KEY, (1.0, 0.98, 0.95), 10, 3)
    area("Right edge", (9, 1, 5.5), 430 * KEY, (0.86, 0.92, 1.0), 4, 6)
    area("Back strip", (0, 11, 7.0), 380 * KEY, (1.0, 0.92, 0.82), 10, 1.2)


def add_camera(target, dist):
    bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * dist, math.cos(TILT) * dist)))
    cam = bpy.context.object
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    return cam


R_IN = G.KNOB_R * G.UNIT

if KNOB:
    # one knob for the control deck, the pedal's own, seen a little from the front, on its own soft shadow
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.12
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    bpy.context.object.is_shadow_catcher = True
    knob("Deck knob", 0, 0, 0.0, R_IN, G.KNOB_H)
    area("Key softbox", (-3.0, 2.2, 5.0), 75, (1.0, 0.97, 0.92), 3.5, 2.5, aim=(0, 0, 0.2))
    area("Front fill", (0.8, -4.0, 2.6), 7, (1.0, 0.98, 0.95), 4, 1.2, aim=(0, 0, 0.2))
    area("Right edge", (3.6, 0.4, 2.0), 30, (0.86, 0.92, 1.0), 1.6, 2.4, aim=(0, 0, 0.2))
    area("Back strip", (0, 4.0, 2.4), 24, (1.0, 0.92, 0.82), 4, 0.5, aim=(0, 0, 0.2))
    cam = add_camera(Vector((0, 0, G.KNOB_H * 0.0)), 12.0)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2 * R_IN * 1.45
    scene.render.filepath = str(OUT / "deck_knob.png")
    bpy.ops.render.render(write_still=True)
    sys.exit(0)

# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief, 192 px per inch).
# Under the pedal it is the shadow catcher, so the plate carries the pedal's real shadow and the wood's warm bounce;
# with --desk it is rendered by itself, as the page background.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, CAMX
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(SCRATCH / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(SCRATCH / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

H = G.PED_H
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK

rounded_box("Die-cast box", G.PED_W, G.PED_L, H - 0.02, 0.02, G.CORNER, enclosure(), 0.13)
rounded_box("Base plate", G.PED_W - 0.05, G.PED_L - 0.05, 0.05, 0.0, G.CORNER, rubber, 0.01)

U = G.UNIT
anchors = {}

# ---- six knobs ----
for name, (px, py) in G.KNOBS.items():
    x, y = G.model_xy(px, py)
    R = R_IN
    cyl("Pot nut", (x, y, H + 0.010), R * 0.62, 0.020, nickel, bevel=0.004, n=6)
    knob("Knob " + name, x, y, H + 0.016, R, G.KNOB_H)
    ztop = H + 0.016 + G.KNOB_H * 0.985
    rt = R * 0.78
    anchors[name] = dict(c=(x, y, ztop), ex=(x + rt, y, ztop), ey=(x, y + rt, ztop))

# ---- footswitch: washer, hex nut, threaded bushing, a black domed button ----
fx, fy = G.model_xy(*G.STOMP)
NR = G.NUT_R * U
cyl("Switch washer", (fx, fy, H + 0.010), NR * 1.04, 0.020, nickel, bevel=0.004)
o = cyl("Switch nut", (fx, fy, H + 0.065), NR, 0.095, chrome, bevel=0.016, n=6)
o.rotation_euler = (0, 0, math.radians(0))
cyl("Switch collar", (fx, fy, H + 0.135), NR * 0.70, 0.060, chrome, bevel=0.014)
cyl("Switch thread", (fx, fy, H + 0.185), NR * 0.62, 0.070, nickel, bevel=0.006)
for k in range(3):
    cyl("Thread ridge", (fx, fy, H + 0.165 + 0.024 * k), NR * 0.645, 0.010, chrome, bevel=0.004)
cyl("Switch lip", (fx, fy, H + 0.228), NR * 0.60, 0.022, chrome, bevel=0.009)
BR = NR * 0.47
lathe("Switch button", fx, fy, H + 0.22, [(0.0, BR, 0), (0.07, BR, 0), (0.105, BR * 0.93, 0), (0.135, BR * 0.70, 0),
                                          (0.152, BR * 0.38, 0)], button, seg=96)

# ---- three lamps: a chrome bezel and a red dome; the skin lights them ----
LAMPS = {}
for name, (px, py) in G.LEDS.items():
    x, y = G.model_xy(px, py)
    r = G.LED_R * U
    cyl("Lamp bezel", (x, y, H + 0.014), r * 1.32, 0.028, chrome, bevel=0.010, n=48)
    lathe("Lamp " + name, x, y, H + 0.02, [(0.0, r, 0), (0.025, r, 0), (0.05, r * 0.86, 0), (0.068, r * 0.55, 0)],
          redlens, seg=64)
    LAMPS[name] = (x, y, r, H + 0.075)

# ---- jacks in the side walls ----
for side, py in G.JACKS:
    jx = side * G.PED_W / 2
    jy = G.model_xy(G.PED_X0, py)[1]
    rot = (0, side * math.pi / 2, 0)
    cyl("Jack washer", (jx + side * 0.008, jy, 0.66), 0.27, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (jx + side * 0.050, jy, 0.66), 0.245, 0.070, chrome, rot, bevel=0.014, n=6)
    cyl("Jack barrel", (jx + side * 0.130, jy, 0.66), 0.185, 0.095, rubber, rot, bevel=0.030)
    cyl("Jack bore", (jx + side * 0.179, jy, 0.66), 0.095, 0.004, nickel, rot, bevel=0)

lights()

# camera: in front of and above the pedal, the pedal framed on the left of the screen
cam = add_camera(Vector((CAMX, 0.0, H * 0.55)), DIST)
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors.items()}}
layout["lamps"] = {n: dict(c=pixel((x, y, z)), ex=pixel((x + r, y, z))) for n, (x, y, r, z) in LAMPS.items()}
layout["footswitch"] = dict(c=pixel((fx, fy, H + 0.2)), left=pixel((fx - NR, fy, H + 0.1)), right=pixel((fx + NR, fy, H + 0.1)))
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk_draft.png" if DRAFT else "desk.png"))
else:
    (OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
    scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)

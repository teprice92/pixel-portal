"""Pictures of the slim case:  pip install bpy; python hardware/case-slim/render.py [name ...]

Optional: SCREEN=path/to/1280x720.png puts a screenshot of the app on the display.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

import build_case as bc

HERE = os.path.dirname(os.path.abspath(__file__))
SCREEN = os.environ.get("SCREEN", "")
SAMPLES = int(os.environ.get("SAMPLES", "48"))
COL = {"body": (.060, .032, .19, 1), "accent": (.05, .75, .85, 1), "glass": (.004, .004, .006, 1), "metal": (.5, .52, .56, 1),
       "pcb": (.02, .22, .08, 1), "carrier": (.8, .1, .6, 1), "plug": (.03, .03, .035, 1), "desk": (.62, .60, .60, 1)}


def material(name, rough=.55, spec=.35, metal=0.0, emit=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = COL.get(name, (1, 1, 1, 1))
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = spec
    if emit:
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(emit)
        m.node_tree.links.new(t.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Base Color"].default_value = (0, 0, 0, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    return m


def add(name, solid, mat):
    g = solid.to_mesh()
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(g.vert_properties)[:, :3].tolist(), [], np.asarray(g.tri_verts).tolist())
    me.materials.append(mat)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(24))
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def main():
    want = sys.argv[1:]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    parts, shoes, hw, plugs, _ = bc.assembled()
    M = {"body": material("body"), "accent": material("accent", .4), "glass": material("glass", .08, .5), "metal": material("metal", .35, .5, .9),
         "pcb": material("pcb", .5), "carrier": material("carrier"), "plug": material("plug", .6), "desk": material("desk", .7, .2)}
    ob = {n: add(n, m, M[{"button_cap": "accent", "button_carrier": "carrier"}.get(n, "body")]) for n, m in parts.items()}
    ob |= {f"shoe_{a}": add(f"shoe_{a}", s[0], M["body"]) for a, s in shoes.items()}
    ob |= {n: add(n, m, M["glass" if n == "glass" else "pcb" if n == "pi_board" else "plug" if n in ("switch", "pi_gpio") else "metal"]) for n, m in hw.items()}
    ob["pi_gpio"].hide_render = True
    ob |= {n: add(n, m, M["plug"]) for n, m in plugs.items()}
    if SCREEN:
        x0, z0, y = bc.CX - bc.VIEW_W / 2, bc.GLASS_H / 2 - bc.VIEW_H / 2, bc.FRONT_T - .02
        me = bpy.data.meshes.new("screen")
        me.from_pydata([(x0, y, z0), (x0 + bc.VIEW_W, y, z0), (x0 + bc.VIEW_W, y, z0 + bc.VIEW_H), (x0, y, z0 + bc.VIEW_H)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new()
        for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv.data[i].uv = c
        me.materials.append(material("screen", .3, 0, emit=os.path.abspath(SCREEN)))
        ob["screen"] = bpy.data.objects.new("screen", me)
        scn.collection.objects.link(ob["screen"])
    desk = add("desk", bc.box(-3000, 3000, -3000, 3000, -5, 0), M["desk"])

    scn.render.engine = "CYCLES"
    scn.cycles.samples, scn.cycles.use_denoising, scn.cycles.max_bounces = SAMPLES, True, 4
    scn.view_settings.view_transform = "Standard"
    w = scn.world = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (.80, .84, .95, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = .45

    def lamp(loc, size, power, target=(bc.CX, 20, 50)):
        d = bpy.data.lights.new("l", "AREA")
        d.size, d.energy = size, power
        o = bpy.data.objects.new("l", d)
        o.location = loc
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        scn.collection.objects.link(o)
    lamp((-350, -350, 550), 300, 4.5e6)
    lamp((650, 150, 450), 250, 4.0e6)
    lamp((-250, 600, 420), 300, 3.5e6)
    cam = scn.camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scn.collection.objects.link(cam)
    cam.data.clip_start, cam.data.clip_end = 1, 20000

    def stand(angle):
        """Case coordinates → standing on the desk at `angle`."""
        a = math.radians(angle)
        r = Matrix.Rotation(-a, 4, "X")
        c = shoes[angle][2] if angle in shoes else bc.DESK_C
        return Matrix.Translation((0, 0, c)) @ r                         # the desk line p·n = c lands on z = 0

    def shot(name, loc, target, lens=60, size=(1600, 1000), pose=bc.TILT, hide=(), show=(), move=None, ortho=0):
        if want and name not in want:
            return
        m = stand(pose) if pose is not None else Matrix.Identity(4)
        for n, o in ob.items():
            o.matrix_world = m @ Matrix.Translation((move or {}).get(n, (0, 0, 0)))
            o.hide_render = (n in plugs or n.startswith("shoe_") or n == "pi_gpio") and n not in show or n in hide
        desk.hide_render = pose is None
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        cam.data.type, cam.data.ortho_scale = ("ORTHO", ortho) if ortho else ("PERSP", 1)
        scn.render.resolution_x, scn.render.resolution_y = size
        scn.render.filepath = os.path.join(HERE, "renders", name + ".png")
        bpy.ops.render.render(write_still=True)

    c = bc.CX
    mid = (c, 25, 50)
    shot("desk", (c - 230, -370, 170), mid)
    shot("front", (c, -480, 130), (c, 20, 50), lens=70)
    shot("back", (c + 230, 370, 200), (c, 30, 48), show=("plug_power_right_angle",))
    shot("back_left", (c - 260, 330, 170), (c, 30, 48))
    shot("side", (c + 900, 28, 52), (c, 28, 52), ortho=170, size=(1400, 1000))
    shot("lean", (c - 230, -370, 170), mid, pose=30, show=("shoe_30",))
    shot("side_30", (c + 900, 34, 55), (c, 34, 55), ortho=170, size=(1400, 1000), pose=30, show=("shoe_30",))
    shot("underside", (c - 150, -230, -190), (c, 25, 30), pose=None)
    shot("inside", (c - 90, -300, 130), (c, 20, 42), pose=None, hide=("frame", "glass", "screen", "lcd_module") + tuple(n for n in hw if n.startswith(("pi_", "stand"))))
    fwd = {n: (0, -55, 0) for n in ("glass", "screen", "lcd_module")} | {"frame": (0, -120, 0)}
    fwd |= {n: (0, -15, 0) for n in hw if n.startswith(("pi_", "stand"))} | {n: (0, 60, 0) for n in ("shell", "button_cap", "button_carrier", "switch")}
    shot("exploded", (c + 330, -330, 190), (c, -20, 45), pose=None, move=fwd, lens=48)


if __name__ == "__main__":
    main()

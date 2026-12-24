"""Makes a mod for And So They Did from figures on your own computer, with Blender and the add-on Layfigure.

    blender -b --factory-startup --python convert.py -- cast.json [--who nora] [--only body or portraits] [--out FOLDER]

cast.json says who gets which figure: copy cast.example.json and change it. README.md explains it, and what may be done
with the result: it is for you, on your computer, and not for passing on.
"""
import argparse
import datetime
import json
import math
import os
import subprocess
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import body  # noqa: E402
import check  # noqa: E402

ID = "layfigure_people"
# What a face does in the game, as controls of the figure. A little more than natural, because faces are small on the screen
FACES = {
    "smile": {"facs_ctrl_MouthSmile": 1.0, "facs_ctrl_CheekSquint": 0.4, "facs_ctrl_MouthDimple": 0.2},
    "frown": {"facs_ctrl_MouthFrown": 1.0, "facs_ctrl_MouthShrugLower": 0.3},
    "open": {"facs_ctrl_vAA": 0.6, "facs_bs_JawOpen": 0.4},
    "press": {"facs_ctrl_MouthPress": 0.8, "facs_ctrl_NoseSneer": 0.4},
    "wide": {"facs_ctrl_EyeWide": 1.0},
    "brows_up": {"facs_ctrl_BrowUp": 0.8, "facs_ctrl_BrowInnerUp": 0.2},
    "brows_sad": {"facs_ctrl_BrowInnerUp": 1.0},
    "brows_down": {"facs_ctrl_BrowDown": 0.9, "facs_ctrl_BrowSqueeze": 0.6},
    "blink": {"facs_ctrl_EyeBlink": 1.0},
}
# The eight moods of the game for the pictures: one of Layfigure's faces, and how much of it
MOODS = {"calm": ("NONE", 0), "happy": ("HAPPY", 1), "tender": ("HAPPY", 0.4), "sad": ("SAD", 1), "angry": ("ANGRY", 1),
         "worried": ("SCARED", 0.5), "startled": ("SURPRISED", 1), "put_off": ("DISGUSTED", 1)}
LASHES = body.hex_color("1c1512")
ON_THE_FACE = ("Eyes", "Mouth", "Eyelashes", "Eyebrows", "Tear")


def full(path, base):
    path = os.path.expanduser(path)
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(base, path))


def settings(path):
    with open(path, encoding="utf-8-sig") as f:
        cast = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    for name in ("layfigure", "game", "mods"):
        if name not in cast:
            raise SystemExit(f"{path}: \"{name}\" is missing. cast.example.json has all of them")
        cast[name] = full(cast[name], base)
    cast["libraries"] = [full(p, base) for p in cast["libraries"]]
    for folder in (cast["layfigure"], cast["game"], *cast["libraries"]):
        if not os.path.isdir(folder):
            raise SystemExit(f"{path}: there is no folder {folder}")
    return cast


def no_repository(folder):
    """What comes out belongs to its makers. It must not slip into a repository and from there to everybody."""
    at = os.path.abspath(folder)
    while True:
        git = os.path.join(at, ".git")                   # an empty folder with that name is none; a worktree has a file
        if os.path.isfile(git) or os.path.isfile(os.path.join(git, "HEAD")):
            raise SystemExit(f"{folder} is inside the repository {at}. Take a folder outside of it: what comes out is only for this computer")
        if at == os.path.dirname(at):
            return
        at = os.path.dirname(at)


# -- the figure -------------------------------------------------------------------------------------------------------
def dress(cast, look):
    """Loads the figure with everything it wears."""
    sys.path.insert(0, cast["layfigure"])
    os.environ["LAYFIGURE_LIBRARY"] = os.pathsep.join(cast["libraries"])
    import layfigure
    from layfigure.bl import runtime
    from layfigure.bl.common import figure_of
    layfigure.register()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.layfigure.scan()
    bpy.ops.layfigure.load(path=look["figure"])
    arm = figure_of(bpy.context.active_object)
    if arm is None or "hip" not in arm.data.bones or "l_upperarm" not in arm.data.bones:
        raise SystemExit(f"{look['figure']}: this is no figure of the ninth generation. Others have other bones")
    for path in look.get("add", []):
        bpy.context.view_layer.objects.active = arm
        if bpy.ops.layfigure.load(path=path) != {"FINISHED"}:
            raise SystemExit(f"{path}: it can't be loaded")
    bpy.context.view_layer.objects.active = arm
    if arm.layfigure.rig_pending != arm.layfigure.rig_applied:
        runtime.fit_rig(bpy.context, arm)               # the joints of the changed shape
    bpy.context.view_layer.update()
    return arm


def pieces_of(arm, look):
    """The skin first, and what every other piece is."""
    from layfigure.bl.common import meshes_of
    hair = [w.lower() for w in look.get("hair", ["hair", "cap"])]
    dyed = [w.lower() for w in look.get("dye", [])]
    tint = body.hex_color(look["hair_color"]) if "hair_color" in look else None
    skin, others, found = [], [], set()
    for o in meshes_of(arm):
        name = o.name.lower()
        if o.layfigure_mesh.role == "BASE":
            skin.append(body.Piece(o, "skin"))
        elif any(w.lower() in name for w in ON_THE_FACE):
            others.append(body.Piece(o, "face", tint=LASHES if "lash" in name else None))
        elif not len(o.data.polygons) or any(w in name for w in hair):
            others.append(body.Piece(o, "hair", tint=tint))
        else:
            mine = {w for w in dyed if w in name}
            found |= mine
            others.append(body.Piece(o, "wear", dye=bool(mine)))
    if set(dyed) - found:
        raise SystemExit(f"\"dye\": nothing they wear is called {', '.join(sorted(set(dyed) - found))}. There is {', '.join(p.obj.name for p in others if p.kind == 'wear') or 'nothing'}")
    # Brows and lashes come without a color of their own, and would stay grey
    own = next((s for s in (body.shade(p) for p in others if p.kind == "hair" and "cap" not in p.obj.name.lower()) if s is not None), body.hex_color("3a2a20"))
    for p in others:
        if p.kind == "face" and "brow" in p.obj.name.lower():
            p.tint = body.hex_color(look["brow_color"]) if "brow_color" in look else (tint if tint is not None else own) * 0.85
    return skin + others


def faces_of(arm):
    from layfigure.bl import runtime
    known, right = {m.name for m in arm.layfigure.morphs}, runtime.state_for(arm.layfigure.figure_path).graph.canon
    faces = {name: {right(d): v for d, v in dials.items() if right(d) in known} for name, dials in FACES.items()}
    lacking = [name for name, dials in faces.items() if not dials]
    if lacking:
        print(f"NOTE the figure has no controls for {', '.join(lacking)}: that part of the face stays as it is")
    return {name: dials for name, dials in faces.items() if dials}


def dial_setter(arm):
    """Sets controls on top of what the figure's own shape has them at, and turns the jaw and the lids with them."""
    from layfigure.bl import pose, runtime
    own = {m.name: m.raw for m in arm.layfigure.morphs}
    head = {"head", *(b.name for b in arm.data.bones["head"].children_recursive)}

    def put(dials):
        runtime.set_values(arm, {d: own.get(d, 0) + v for d, v in dials.items()})
        _, (_, bones) = runtime.evaluate(arm)            # set_values only moves the skin, and leaves the bones to us
        pose.apply_daz_channels(arm, {(bone, what): total * factor for (bone, what), (total, factor) in bones.items() if bone in head and what.startswith(("rotation", "translation"))})
        bpy.context.view_layer.update()
    return put


def blank(path):
    """A graphics card that is short of memory gives a picture of nothing, and no error."""
    import numpy as np
    image = bpy.data.images.load(path)
    seen = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(seen)
    bpy.data.images.remove(image)
    return seen.reshape(-1, 4)[:, :3].std(0).max() < 0.03


def portraits(arm, look, color, folder, size):
    """The face in every mood, for the top left of the screen."""
    from layfigure.bl import speech
    for p in pieces_of(arm, look):
        if p.dye:
            body.paint(p, body.hex_color(color))
        elif p.tint is not None and "cap" not in p.obj.name.lower():   # a cap is the skin under the hair
            body.paint(p, p.tint)
    scene = bpy.context.scene
    scene.world = scene.world or bpy.data.worlds.new("World")
    sky = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    sky.inputs[0].default_value, sky.inputs[1].default_value = (0.75, 0.8, 0.77, 1), 0.6
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    added = [camera]
    for energy, turn in ((3.2, (55, 0, 35)), (1.2, (70, 0, -50)), (1.5, (60, 0, 180))):
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy, sun.rotation_euler = energy, [math.radians(a) for a in turn]
        added.append(sun)
    for o in added:
        scene.collection.objects.link(o)
    scene.camera, camera.data.lens = camera, 85
    face = arm.matrix_world @ arm.pose.bones["head"].head + Vector((0, -0.02, 0.06))
    camera.location = face + Vector((-0.16, -0.86, 0.02))
    camera.rotation_euler = (face - camera.location).to_track_quat("-Z", "Y").to_euler()
    # The picture is small: so may be what it is made of, which saves most of the time and of the graphics card's memory
    bpy.context.preferences.system.gl_texture_limit = "CLAMP_1024"
    scene.eevee.taa_render_samples = 24
    scene.render.use_simplify, scene.render.simplify_subdivision_render = True, 1
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    os.makedirs(folder, exist_ok=True)
    put = dial_setter(arm)
    for mood, (emotion, strength) in MOODS.items():
        dials, *_ = speech.emotion_settings(arm, emotion, strength)
        if emotion != "NONE" and not dials:
            raise SystemExit(f"the figure has no controls for a face that is {mood}")
        put(dials)
        scene.render.filepath = os.path.join(folder, mood + ".png")
        for _ in range(3):
            bpy.ops.render.render(write_still=True)
            if not blank(scene.render.filepath):
                break
            print(f"NOTE the picture for {mood} came out blank, once more", flush=True)
        else:
            raise SystemExit(f"the picture for {mood} stays blank. Close what else uses the graphics card, and try again")
        put(dict.fromkeys(dials, 0))
    for o in added:
        bpy.data.objects.remove(o)


# -- the mod ----------------------------------------------------------------------------------------------------------
def card(mod, cast):
    """The mod.json, and a list of what is in it for whoever made it. The game leaves names with _ alone."""
    os.makedirs(mod, exist_ok=True)
    with open(os.path.join(mod, "mod.json"), "w", encoding="utf-8") as f:
        json.dump({"id": ID, "name": "Layfigure People", "version": "1.0", "maker": cast.get("maker") or "Made on this computer",
                   "license": "Only for whoever converted it. Don't pass it on", "format": 1,
                   "about": "Other bodies and faces for people of the town, made on this computer from figures that are here."}, f, indent=2)


def note_sources(mod, who, look):
    path = os.path.join(mod, "_sources.json")
    known = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            known = json.load(f)
    known[who] = {"files": [look["figure"], *look.get("add", [])], "license": "That of each product. Ask its maker before anything leaves this computer",
                  "date": datetime.date.today().isoformat(), "changes": "fewer triangles and bones, smaller pictures, faces as shapes, skin under clothes left out"}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(known, f, indent=2)


def one(cast, who, look, color, mod, only):
    arm = dress(cast, look)
    if only != "portraits":
        pieces = pieces_of(arm, look)
        body.calm_modifiers([p.obj for p in pieces])
        bpy.context.view_layer.update()
        body.capture(pieces, faces_of(arm), dial_setter(arm))
        os.makedirs(os.path.join(mod, "people"), exist_ok=True)
        path = os.path.join(mod, "people", who + ".glb")
        body.write(path + ".new", arm, pieces, look.get("tall"), look.get("triangles", 40_000), look.get("pictures", 1024))
        os.replace(path + ".new", path)                  # the game may be reading the folder
    if only != "body":
        portraits(arm, look, color, os.path.join(mod, "portraits", who), look.get("portrait", 320))
    note_sources(mod, who, look)


def main():
    ask = argparse.ArgumentParser(prog="convert.py")
    ask.add_argument("cast")
    ask.add_argument("--who", action="append", help="only this person; can be there more than once")
    ask.add_argument("--only", choices=["body", "portraits"])
    ask.add_argument("--out", help="another folder for the mod than the one in cast.json")
    ask.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    asked = ask.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    cast = settings(asked.cast)
    mods = os.path.abspath(asked.out) if asked.out else cast["mods"]
    no_repository(mods)
    mod, people = os.path.join(mods, ID), check.residents(cast["game"])
    everybody = cast["people"].get("*", {})
    wanted = asked.who or [w for w in cast["people"] if w != "*"]
    for who in wanted:
        if who not in cast["people"]:
            raise SystemExit(f"{asked.cast} says nothing about {who}")
        if why := check.not_for(who, people):
            raise SystemExit(why)
    card(mod, cast)
    if asked.one:
        for who in wanted:
            mine = cast["people"][who]
            one(cast, who, everybody | mine | {"add": everybody.get("add", []) + mine.get("add", [])}, people[who][1], mod, asked.only)
        return
    failed = []
    for who in wanted:                                   # each in a Blender of their own: figures are large
        print(f"== {who}", flush=True)
        more = ["--only", asked.only] if asked.only else []
        done = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.abspath(__file__), "--",
                               os.path.abspath(asked.cast), "--one", "--who", who, "--out", mods, *more], check=False)
        if done.returncode:
            failed.append(who)
    wrong = [f"{who} didn't work out: see above" for who in failed] + check.folder(mod, people)
    print("\n".join(wrong) or f"Everything fits. The mod is in {mod}")
    raise SystemExit(bool(wrong))


if __name__ == "__main__":
    main()

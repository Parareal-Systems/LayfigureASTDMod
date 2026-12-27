"""A dressed figure in Blender: what belongs to it, its faces, its rest and its portraits.

Two kinds work. Figures that Layfigure loaded, and bodies with the game's own bones, such as people/start.glb in the
game's guides. This module changes the scene, so ui.py only calls it in a second Blender, on a copy.
"""
import math
import os
import re

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import body, glb, link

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
# The same for a body that has the game's nine faces
OWN_MOODS = {"calm": {}, "happy": {"smile": 1}, "tender": {"smile": 0.4}, "sad": {"frown": 0.8, "brows_sad": 1}, "angry": {"press": 0.7, "brows_down": 1},
             "worried": {"brows_sad": 0.7, "frown": 0.3}, "startled": {"wide": 1, "open": 0.5, "brows_up": 1}, "put_off": {"frown": 0.6, "press": 0.5, "brows_down": 0.5}}
LASHES = body.hex_color("1c1512")
# In small letters. Brown boots are no brows, and a cape is no cap
ON_THE_FACE = re.compile(r"eyes(?![a-z])|lash(es)?(?![a-z])|brows?(?![a-z])|mouth|teeth|tongue|tears?(?![a-z])")
HAIR = re.compile(r"hair|(?<![a-z])(skull)?cap(?![a-z])")


# -- what is there ----------------------------------------------------------------------------------------------------
def own_bones(arm):
    return not link.loaded(arm) and {"pelvis", "upperarm_l", "thigh_l", "head"} <= {b.name for b in arm.data.bones}


def usable(arm):
    return arm is not None and arm.type == "ARMATURE" and (own_bones(arm) or (link.loaded(arm) and {"hip", "l_upperarm"} <= {b.name for b in arm.data.bones}))


def of(obj):
    """The figure that something belongs to, or None."""
    for _ in range(6):
        if obj is None or usable(obj):
            return obj
        rig = next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object), None) if obj.type == "MESH" else None
        obj = rig or obj.parent
    return None


def strands(obj, arm):
    """What shows hair that has no faces of its own: Layfigure hides the mesh, and draws curves with nearly the same name."""
    return [] if len(obj.data.polygons) else [c for c in arm.children_recursive if c.type == "CURVES" and c.name.startswith(obj.name)]


def parts(arm):
    """Every mesh of the figure that one can see, the skin first."""
    found = [o for o in arm.children_recursive if o.type == "MESH" and len(o.data.vertices)]
    found += [o for o in bpy.context.scene.objects if o.type == "MESH" and o not in found and any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]
    seen = [o for o in found if any(s.name in bpy.context.view_layer.objects and s.visible_get() for s in (o, *strands(o, arm)))]
    return sorted(seen, key=lambda o: (kind_of(o, arm) != "skin", o.name))


def kind_of(obj, arm, hair=()):
    """skin, face, hair or wear, by what it is called. hair: other words for hair."""
    name = obj.name.lower()
    if link.loaded(arm):
        if obj.layfigure_mesh.role == "BASE":
            return "skin"
    elif name.split(".")[0] in ("head", "body"):
        return "skin"
    if ON_THE_FACE.search(name):
        return "face"
    return "hair" if not len(obj.data.polygons) or (any(w.lower() in name for w in hair) if hair else HAIR.search(name)) else "wear"


def solid(pieces):
    """What to say about lashes and caps that one can't see through. In the game they would be black bars and a helmet."""
    def pictures(piece, socket):
        shaders = [body.shader_of(m) for m in piece.obj.data.materials]
        return {picture.name for s in shaders if s for picture in [body.upstream(s.inputs[socket])] if picture}
    skin, out = set().union(*(pictures(p, "Base Color") for p in pieces if p.kind == "skin")), []
    for p in pieces:
        name = p.obj.name
        if "lash" in name.lower() and not pictures(p, "Alpha"):
            out.append(f"{name} has no picture that says where there are no lashes, so they are solid. Put on a material for eyelashes")
        elif p.kind == "hair" and pictures(p, "Base Color") & skin and not pictures(p, "Alpha"):
            out.append(f"{name} has the picture of the skin and covers the forehead. The skin was put on after the hair: put the hair on once more")
    return out


def pieces_of(arm, look):
    """The skin first, and what every other piece is. look["pieces"] may say it for each of them, by name."""
    chosen, dyed, found = look.get("pieces"), [w.lower() for w in look.get("dye", [])], set()
    tint = body.hex_color(look["hair_color"]) if "hair_color" in look else None
    skin, others = [], []
    for o in parts(arm) if chosen is None else [bpy.data.objects[n] for n in chosen]:
        name, mine = o.name.lower(), chosen[o.name] if chosen else {}
        kind = mine.get("kind") or kind_of(o, arm, look.get("hair", ()))
        if kind == "skin":
            skin.append(body.Piece(o, "skin"))
        elif kind == "face":
            others.append(body.Piece(o, "face", tint=LASHES if "lash" in name else None))
        elif kind == "hair":
            others.append(body.Piece(o, "hair", tint=tint))
        else:
            words = {w for w in dyed if w in name}
            found |= words
            others.append(body.Piece(o, "wear", dye=bool(words or mine.get("dye"))))
    if len(skin) != 1:
        raise SystemExit(f"There has to be one skin, and this figure has {len(skin)}: {', '.join(p.obj.name for p in skin) or 'none'}")
    if set(dyed) - found:
        raise SystemExit(f"\"dye\": nothing they wear is called {', '.join(sorted(set(dyed) - found))}. There is {', '.join(p.obj.name for p in others if p.kind == 'wear') or 'nothing'}")
    # Brows and lashes come without a color of their own, and would stay grey
    own = next((s for s in (body.shade(p) for p in others if p.kind == "hair" and "cap" not in p.obj.name.lower()) if s is not None), body.hex_color("3a2a20"))
    for p in others:
        if p.kind == "face" and "brow" in p.obj.name.lower():
            p.tint = body.hex_color(look["brow_color"]) if "brow_color" in look else (tint if tint is not None else own) * 0.85
    return skin + others


# -- getting it ready -------------------------------------------------------------------------------------------------
def stand(arm):
    """At rest, upright, at the origin and looking at us: that is how the game wants a body."""
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for block in (arm, *(o.data.shape_keys for o in parts(arm) if o.data.shape_keys)):
        if block.animation_data:
            block.animation_data.action = None
            for track in block.animation_data.nla_tracks:
                track.mute = True
    for bone in arm.pose.bones:                          # not their size: Layfigure keeps the figure's shape in it
        bone.rotation_mode, bone.rotation_quaternion, bone.location = "QUATERNION", (1, 0, 0, 0), (0, 0, 0)
    bpy.context.view_layer.update()
    here, arm.parent = arm.matrix_world.copy(), None
    arm.matrix_world = here
    bpy.context.view_layer.update()
    names = ("l_thigh", "r_thigh", "hip", "head") if link.loaded(arm) else ("thigh_l", "thigh_r", "pelvis", "head")
    left, right, low, high = (arm.matrix_world @ arm.pose.bones[n].head for n in names)
    if (high - low).normalized().z < 0.95:
        raise SystemExit("The figure lies or leans. Take away the turn of the whole figure, and export it again")
    side = left - right
    here = Matrix.Rotation(-math.atan2(side.y, side.x), 4, "Z") @ here if abs(math.atan2(side.y, side.x)) > 0.01 else here
    here.translation.x = here.translation.y = 0
    arm.matrix_world = here
    bpy.context.view_layer.update()


def adopt(arm, look):
    """A body with the game's bones gets the names that body.py knows, and its skin in one piece."""
    skin = [o for o in parts(arm) if kind_of(o, arm) == "skin" and ("pieces" not in look or o.name in look["pieces"])]
    names = {b.name: body.FROM[b.name] for b in arm.data.bones if b.name in body.FROM}
    if lacking := set(body.FROM) - set(names):
        raise SystemExit(f"These bones are missing: {', '.join(sorted(lacking))}")
    if len(skin) > 1:
        head = next((o for o in skin if o.data.shape_keys), skin[0])
        bpy.ops.object.select_all(action="DESELECT")
        for o in skin:
            o.select_set(True)
        bpy.context.view_layer.objects.active = head
        gone = {o.name for o in skin} - {head.name}
        bpy.ops.object.join()
        if "pieces" in look:
            look["pieces"] = {n: what for n, what in look["pieces"].items() if n not in gone}
    for ours, theirs in names.items():
        arm.data.bones[ours].name = theirs               # the groups of the meshes follow


# -- its face ---------------------------------------------------------------------------------------------------------
class Face:
    """Moves the face of a figure. put({control: value}) sets some of them on top of the figure's own."""

    def __init__(self, arm, pieces):
        if link.loaded(arm):
            runtime, speech = link.part("bl.runtime"), link.part("bl.speech")
            known, right = {m.name for m in arm.layfigure.morphs}, runtime.state_for(arm.layfigure.figure_path).graph.canon
            self.faces = {name: {right(d): v for d, v in dials.items() if right(d) in known} for name, dials in FACES.items()}
            self.moods = {mood: speech.emotion_settings(arm, *how)[0] for mood, how in MOODS.items()}
            self.put = self._dials(arm, runtime, link.part("bl.pose"))
        else:
            there = {k.name for p in pieces if p.obj.data.shape_keys for k in p.obj.data.shape_keys.key_blocks}
            self.faces = {f: {f: 1.0} if f in there else {} for f in glb.FACES}
            self.moods = {mood: {f: v for f, v in dials.items() if f in there} for mood, dials in OWN_MOODS.items()}
            self.put = self._shapes(pieces)
        lacking = [name for name, dials in self.faces.items() if not dials]
        if lacking:
            print(f"NOTE The figure has no controls for {', '.join(lacking)}: that part of the face stays as it is", flush=True)
        self.faces = {name: dials for name, dials in self.faces.items() if dials}

    @staticmethod
    def _dials(arm, runtime, pose):
        own = {m.name: m.raw for m in arm.layfigure.morphs}
        head = {"head", *(b.name for b in arm.data.bones["head"].children_recursive)}

        def put(dials):
            runtime.set_values(arm, {d: own.get(d, 0) + v for d, v in dials.items()})
            _, (_, bones) = runtime.evaluate(arm)        # set_values only moves the skin, and leaves the jaw and the lids to us
            pose.apply_daz_channels(arm, {(bone, what): total * factor for (bone, what), (total, factor) in bones.items()
                                          if bone in head and what.startswith(("rotation", "translation"))})
            bpy.context.view_layer.update()
        return put

    @staticmethod
    def _shapes(pieces):
        for p in pieces:                                 # Blender 5.3 shows the first change of a new shape key only with the next one
            for key in p.obj.data.shape_keys.key_blocks[1:] if p.obj.data.shape_keys else ():
                key.value = 0
        bpy.context.view_layer.update()

        def put(dials):
            for p in pieces:
                keys = p.obj.data.shape_keys.key_blocks if p.obj.data.shape_keys else {}
                for name, value in dials.items():
                    if name in keys:
                        keys[name].value = value
            bpy.context.view_layer.update()
        return put


def white_eyes(pieces):
    """Whether the middle of an eye has no pupil: then something went wrong with its picture."""
    for p in pieces:
        layer = p.obj.data.uv_layers.active
        if p.kind != "face" or "eyes" not in p.obj.name.lower() or not layer:
            continue
        uvs = np.empty(len(layer.uv) * 2, np.float32)
        layer.uv.foreach_get("vector", uvs)
        uvs = uvs.reshape(-1, 2)
        for i, material in enumerate(p.obj.data.materials):
            picture = body.upstream(body.shader_of(material).inputs["Base Color"]) if body.shader_of(material) else None
            mine = [c for f in p.obj.data.polygons if f.material_index == i for c in f.loop_indices]
            if picture is None or not mine or body.seen_through(material):
                continue
            x, y = ((uvs[mine].min(0) + uvs[mine].max(0)) / 2 % 1 * 256).astype(int)
            if body.pixels(picture, 256)[:, :3].reshape(256, 256, 3)[max(y - 3, 0):y + 4, max(x - 3, 0):x + 4].mean() > 0.6:
                return True
    return False


# -- portraits --------------------------------------------------------------------------------------------------------
def blank(path):
    """A graphics card that is short of memory gives a picture of nothing, and no error."""
    image = bpy.data.images.load(path)
    seen = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(seen)
    bpy.data.images.remove(image)
    return seen.reshape(-1, 4)[:, :3].std(0).max() < 0.03


def studio(arm, pieces, size):
    """The scene for the pictures, whatever the one was that the figure stood in."""
    scene, mine = bpy.context.scene, {o for p in pieces for o in strands(p.obj, arm) or [p.obj]}
    for o in scene.objects:
        o.hide_render = o not in mine
    for o in mine:
        o.hide_render = False
    sky = bpy.data.worlds.new("studio")
    sky.use_nodes = True
    ground = next(n for n in sky.node_tree.nodes if n.type == "BACKGROUND")
    ground.inputs[0].default_value, ground.inputs[1].default_value = (0.75, 0.8, 0.77, 1), 0.6
    scene.world = sky
    for energy, turn in ((3.2, (55, 0, 35)), (1.2, (70, 0, -50)), (1.5, (60, 0, 180))):
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy, sun.rotation_euler = energy, [math.radians(a) for a in turn]
        scene.collection.objects.link(sun)
    render = scene.render
    render.engine = next(e for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT") if e in {i.identifier for i in render.bl_rna.properties["engine"].enum_items} | {"BLENDER_EEVEE"})
    # The picture is small: so may be what it is made of, which saves most of the time and of the graphics card's memory
    bpy.context.preferences.system.gl_texture_limit = "CLAMP_1024"
    scene.eevee.taa_render_samples = 24
    render.use_simplify, render.simplify_subdivision_render = True, 1
    render.resolution_x = render.resolution_y = size
    render.resolution_percentage = 100
    render.use_border = render.film_transparent = render.use_compositing = render.use_sequencer = render.use_multiview = False
    render.image_settings.file_format, render.image_settings.color_mode = "PNG", "RGB"
    scene.view_settings.view_transform, scene.view_settings.look = "AgX", "None"
    scene.view_settings.exposure, scene.view_settings.gamma = 0, 1
    for name in dir(render):                             # Blender writes the name of the file and more into every picture
        if name.startswith("use_stamp"):
            setattr(render, name, False)
    return scene


def materials_of(piece, arm):
    """Those one sees. Curves can get theirs from a modifier, and then it isn't in their own list."""
    found = {m.name for m in piece.obj.data.materials if m}
    graph = bpy.context.evaluated_depsgraph_get()
    for o in strands(piece.obj, arm):
        shape = o.evaluated_get(graph).evaluated_geometry()   # its parts are gone as soon as nobody holds it
        found |= {m.name for m in (*o.data.materials, *(shape.curves.materials if shape.curves else ())) if m}
    return [bpy.data.materials[name] for name in sorted(found)]


def portraits(arm, pieces, face, color, folder, size):
    """The face in every mood, for the top left of the screen."""
    for p in pieces:
        if p.dye:
            body.paint(p.obj.data.materials, body.hex_color(color))
        elif p.tint is not None and "cap" not in p.obj.name.lower():   # a cap is the skin under the hair
            body.paint(materials_of(p, arm), p.tint)
    scene = studio(arm, pieces, size)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.lens = camera, 85
    at = arm.matrix_world @ arm.pose.bones["head"].head + Vector((0, -0.02, 0.06))
    eyes = [c.z for p in pieces if "eyes" in p.obj.name.lower() for c in (p.obj.matrix_world @ v.co for v in p.obj.data.vertices)]
    at.z = (min(eyes) + max(eyes)) / 2 if eyes else at.z   # heads begin at another height on every body
    camera.location = at + Vector((-0.16, -0.86, 0.02))
    camera.rotation_euler = (at - camera.location).to_track_quat("-Z", "Y").to_euler()
    os.makedirs(folder, exist_ok=True)
    for mood, dials in face.moods.items():
        if mood != "calm" and not dials:
            print(f"NOTE The figure has no controls for a face that is {mood}: the calm picture is used", flush=True)
            continue
        print(f"STEP The portrait: {mood}", flush=True)
        face.put(dials)
        scene.render.filepath = os.path.join(folder, mood + ".png")
        for _ in range(3):
            bpy.ops.render.render(write_still=True)
            if not blank(scene.render.filepath):
                break
            print(f"The picture for {mood} came out blank, once more", flush=True)
        else:
            raise SystemExit(f"The picture for {mood} stays blank. Close what else uses the graphics card, and try again")
        face.put(dict.fromkeys(dials, 0))

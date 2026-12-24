"""Makes the residents' stand-in body, its motion and its eight portraits from the Genesis 9 starter content.

    tools/dev.sh people

Everything goes into the game's user folder (user://people and user://portraits/everyone): Daz content stays out of
git, out of the builds and away from AI tools (CLAUDE.md). Without these files the game shows its people made of boxes.

The motion is Quaternius' Universal Animation Library 1 and 2 (CC0), fitted to the figure. What they lack (working at a
counter, eating, reading, lying) is posed here, on top of their standing and sitting.
"""
import argparse
import datetime
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.abspath(os.environ["LAYFIGURE_PATH"]))
import layfigure  # noqa: E402
from layfigure.bl import runtime, speech  # noqa: E402
from layfigure.bl.common import figure_of, meshes_of  # noqa: E402

FPS = 30
G9 = "/People/Genesis 9/"
ANATOMY, MATERIALS = G9 + "Anatomy/Daz Originals/Base Anatomy/", G9 + "Materials/Daz Originals/Base Materials/"
CLOTHES, HAIR = G9 + "Clothing/Daz Originals/Base Clothing/", G9 + "Hair/Daz Originals/Base Hair/"
PARTS = [ANATOMY + "Genesis 9 Eyes.duf", ANATOMY + "Genesis 9 Mouth.duf", ANATOMY + "Genesis 9 Eyelashes.duf",
         ANATOMY + "Eyebrows Card/Style 01/G9 Eyebrows Card Style 01.duf",
         HAIR + "G9 Base dForce Pixie Hair.duf",
         CLOTHES + "G9 Base Shirt.duf", CLOTHES + "G9 Base Shorts.duf",
         MATERIALS + "G9 Feminine Skin 02 MAT.duf", MATERIALS + "G9 Mouth MAT 01.duf",
         MATERIALS + "Eyes/Sclera/G9 Sclera 01 Light.duf", MATERIALS + "Eyes/Iris Brown/G9 Iris 02 Hazel.duf",
         CLOTHES + "Materials/G9 Base Shirt White - Custom.duf", CLOTHES + "Materials/G9 Base Shorts Gray.duf"]
# The table in docs/design/02-simulation.md: the game's mood, Layfigure's face and its strength
MOODS = {"calm": ("NONE", 0), "happy": ("HAPPY", 1), "tender": ("HAPPY", 0.4), "sad": ("SAD", 1), "angry": ("ANGRY", 1),
         "worried": ("SCARED", 0.5), "startled": ("SURPRISED", 1), "put_off": ("DISGUSTED", 1)}
HAIR_COLOR, LASH_COLOR = (0.075, 0.04, 0.022, 1), (0.02, 0.012, 0.008, 1)


# -- the figure -------------------------------------------------------------------------------------------------------
def load_figure():
    layfigure.register()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.layfigure.scan()
    bpy.ops.layfigure.load(path=G9 + "Genesis 9.duf")
    arm = figure_of(bpy.context.active_object)
    for path in PARTS:
        bpy.context.view_layer.objects.active = arm
        bpy.ops.layfigure.load(path=path)
    for o in bpy.data.objects:
        for slot in o.material_slots:
            name = slot.material.name if slot.material else ""
            color = LASH_COLOR if name.startswith("Eyelashes") else HAIR_COLOR if name.startswith("Eyebrows") else None
            if color:
                shader = principled(slot.material)
                for link in list(shader.inputs["Base Color"].links):
                    slot.material.node_tree.links.remove(link)
                shader.inputs["Base Color"].default_value, shader.inputs["Roughness"].default_value = color, 0.7
    bpy.context.view_layer.objects.active = arm
    return arm


def principled(material):
    return next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def faces(arm):
    """Every face the game shows, as slider values: the moods, a blink and an open mouth."""
    known = {m.name for m in arm.layfigure.morphs}
    all_faces = {mood: speech.emotion_settings(arm, emotion, strength)[0] for mood, (emotion, strength) in MOODS.items()}
    blink = [n for n in ("facs_ctrl_EyeBlink", "facs_ctrl_EyesBlink", "facs_bs_EyeBlinkLeft_div2", "facs_bs_EyeBlinkRight_div2",
                         "facs_bs_EyeBlinkLeft", "facs_bs_EyeBlinkRight") if n in known]
    blink = blink[:1] if blink and blink[0].startswith("facs_ctrl") else blink[:2]
    all_faces["blink"] = dict.fromkeys(blink, 1.0)
    all_faces["talk"] = {speech.viseme_dials(arm)["AA"]: 0.7}
    for name, dials in all_faces.items():
        if name != "calm" and not dials:
            raise SystemExit(f"no face controls for {name}")
    return all_faces


# -- the portraits ----------------------------------------------------------------------------------------------------
def portraits(arm, all_faces, out, size):
    scene = bpy.context.scene
    scene.world = scene.world or bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.8, 0.77, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    added = []
    for energy, turn in ((3.2, (55, 0, 35)), (1.2, (70, 0, -50)), (1.5, (60, 0, 180))):
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy, sun.rotation_euler = energy, [math.radians(a) for a in turn]
        added.append(sun)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    added.append(camera)
    for o in added:
        scene.collection.objects.link(o)
    scene.camera, camera.data.lens = camera, 85
    face = arm.matrix_world @ arm.pose.bones["head"].head + Vector((0, -0.02, 0.06))
    camera.location = face + Vector((-0.14, -0.74, 0.02))
    camera.rotation_euler = (face - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = size
    os.makedirs(out, exist_ok=True)
    for mood in MOODS:
        runtime.set_values(arm, all_faces[mood])
        scene.render.filepath = os.path.join(out, mood + ".png")
        bpy.ops.render.render(write_still=True)
        runtime.set_values(arm, dict.fromkeys(all_faces[mood], 0))
        print(f"PORTRAIT {mood}")
    for o in added:
        bpy.data.objects.remove(o)


# -- the body for the game --------------------------------------------------------------------------------------------
def points(obj):
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    out = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", out)
    return out.reshape(-1, 3)


def capture(arm, all_faces, meshes):
    """How far each face moves each point of each mesh."""
    calm = {o.name: points(o) for o in meshes}
    moved = {o.name: {} for o in meshes}
    for name, dials in all_faces.items():
        if name == "calm":
            continue
        runtime.set_values(arm, dials)
        bpy.context.view_layer.update()
        for o in meshes:
            delta = points(o) - calm[o.name]
            if np.abs(delta).max() > 2e-4:
                moved[o.name][name] = delta
        runtime.set_values(arm, dict.fromkeys(dials, 0))
    bpy.context.view_layer.update()
    return calm, moved


def picture(source, size, name):
    small = source.copy()
    small.name = name
    small.scale(size, size)
    small.pack()
    return small


def plain_material(old, name, size, keep_color=True):
    """The game's material: one picture, one roughness, and the cloth's normal map."""
    shader = principled(old)
    new = bpy.data.materials.new(name)
    new.use_nodes = True
    tree, own = new.node_tree, principled(new)
    own.inputs["Base Color"].default_value = shader.inputs["Base Color"].default_value
    own.inputs["Roughness"].default_value = 0.6

    def upstream(socket):
        todo = [link.from_node for link in socket.links]
        while todo:
            node = todo.pop()
            if node.type == "TEX_IMAGE" and node.image:
                return node.image
            todo += [link.from_node for s in node.inputs for link in s.links]
        return None

    image = upstream(shader.inputs["Base Color"]) if keep_color else None
    if image:
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = picture(image, size, name + "_color")
        tree.links.new(node.outputs["Color"], own.inputs["Base Color"])
    normal = upstream(shader.inputs["Normal"])
    if normal:
        node, bump = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeNormalMap")
        node.image = picture(normal, size, name + "_normal")
        node.image.colorspace_settings.name = "Non-Color"
        tree.links.new(node.outputs["Color"], bump.inputs["Color"])
        tree.links.new(bump.outputs["Normal"], own.inputs["Normal"])
    alpha = upstream(shader.inputs["Alpha"])
    if alpha:
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = picture(alpha, size, name + "_alpha")
        tree.links.new(node.outputs["Color"], own.inputs["Alpha"])
    return new


def covered(body, coords, garments):
    """The points of the skin with cloth right above them, leaving two rings at every edge of the cloth."""
    trees = [BVHTree.FromPolygons([Vector(c) for c in points(g)], [p.vertices[:] for p in g.data.polygons]) for g in garments]
    hidden = np.zeros(len(coords), dtype=bool)
    for i, v in enumerate(body.data.vertices):
        at = Vector(coords[i])
        hidden[i] = any(t.ray_cast(at - v.normal * 0.003, v.normal, 0.05)[0] is not None for t in trees)
    edges = np.array([e.vertices[:] for e in body.data.edges])
    for _ in range(2):
        edge = hidden[edges[:, 0]] != hidden[edges[:, 1]]
        hidden[edges[edge].ravel()] = False
    return hidden


def game_mesh(obj, name, coords, moved, share, materials, drop=None, protect=None):
    """A plain copy: fewer triangles, few materials, and the faces as shape keys taken from the nearest old point."""
    mesh = obj.data.copy()
    copy = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(copy)
    for g in obj.vertex_groups:
        if g.name not in copy.vertex_groups:
            copy.vertex_groups.new(name=g.name)
    if mesh.shape_keys:
        copy.shape_key_clear()
    mesh.vertices.foreach_set("co", coords.ravel())
    names = [m.name if m else "" for m in mesh.materials]
    slots = [materials(n) for n in names]
    import bmesh
    b = bmesh.new()
    b.from_mesh(mesh)
    b.verts.ensure_lookup_table()
    gone = [f for f in b.faces if slots[f.material_index] is None or (drop is not None and all(drop[v.index] for v in f.verts))]
    bmesh.ops.delete(b, geom=gone, context="FACES")
    b.to_mesh(mesh)
    b.free()
    used = list(dict.fromkeys(s for s in slots if s))
    index = [used.index(slots[p.material_index]) for p in mesh.polygons]
    mesh.materials.clear()
    for m in used:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", index)
    if share < 1:
        less = copy.modifiers.new("less", "DECIMATE")
        less.ratio = share
        if protect is not None:
            group = copy.vertex_groups.new(name="protect")
            for v in mesh.vertices:
                if protect(v.co):
                    group.add([v.index], 1, "REPLACE")
            less.vertex_group, less.invert_vertex_group, less.vertex_group_factor = "protect", True, 10
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(copy.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        copy.modifiers.clear()
        copy.data = mesh
        if protect is not None:
            copy.vertex_groups.remove(copy.vertex_groups["protect"])
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    if moved:
        tree = KDTree(len(coords))
        for i, c in enumerate(coords):
            tree.insert(c, i)
        tree.balance()
        near = np.array([tree.find(v.co)[1] for v in mesh.vertices])
        here = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", here)
        copy.shape_key_add(name="calm", from_mix=False)
        for face, delta in moved.items():
            key = copy.shape_key_add(name=face, from_mix=False)
            key.data.foreach_set("co", here + delta[near].ravel())
    return copy


def hair_ribbons(strands, count, material):
    """The strands are too heavy for a game: every so many-th becomes a flat ribbon that lies on the head."""
    mesh = strands.data
    coords = points(strands) if len(points(strands)) == len(mesh.vertices) else np.array([v.co[:] for v in mesh.vertices])
    after = {}
    for e in mesh.edges:
        a, b = sorted(e.vertices)
        after.setdefault(a, b)
    starts = sorted(set(after) - set(after.values()))
    chains = []
    for start in starts:
        chain = [start]
        while chain[-1] in after:
            chain.append(after[chain[-1]])
        chains.append(chain)
    if not chains:
        raise SystemExit("the hair has no strands")
    keep = np.random.default_rng(7).permutation(len(chains))[:count]
    middle = coords.mean(axis=0)
    verts, polys = [], []
    for k in keep:
        line = coords[chains[k]]
        line = line[np.linspace(0, len(line) - 1, 6).round().astype(int)]
        along = np.gradient(line, axis=0)
        side = np.cross(along, line - middle)
        side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-6)
        width = np.array([0.0045, 0.005, 0.005, 0.0045, 0.003, 0.0008])[:, None]
        first = len(verts)
        verts += [*(line - side * width), *(line + side * width)]
        polys += [(first + i, first + i + 1, first + 7 + i, first + 6 + i) for i in range(5)]
    data = bpy.data.meshes.new("hair")
    data.from_pydata([tuple(v) for v in verts], [], polys)
    data.materials.append(material)
    data.polygons.foreach_set("use_smooth", [True] * len(data.polygons))
    hair = bpy.data.objects.new("hair", data)
    bpy.context.collection.objects.link(hair)
    hair.vertex_groups.new(name="head").add(range(len(verts)), 1, "REPLACE")
    print(f"HAIR {len(chains)} strands, {len(keep)} ribbons")
    return hair


def simple_skeleton(arm, meshes):
    """The face is in the shape keys, so its bones go, and the toes and palms too: their weights go to the bone above."""
    bones = arm.data.bones
    keep = {"hip", "pelvis", "spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head"}
    for s in "lr":
        keep |= {f"{s}_{n}" for n in ("thigh", "shin", "foot", "toes", "shoulder", "upperarm", "forearm", "hand",
                                      "thightwist1", "thightwist2", "forearmtwist1", "forearmtwist2", "upperarmtwist1", "upperarmtwist2",
                                      *(f"{f}{i}" for f in ("thumb", "index", "mid", "ring", "pinky") for i in (1, 2, 3)))}
    into = {}
    for b in bones:
        up = b
        while up.name not in keep:
            up = up.parent
        into[b.name] = up.name
    for o in meshes:
        names = {g.index: into.get(g.name) for g in o.vertex_groups}
        weights = [{} for _ in o.data.vertices]
        for v in o.data.vertices:
            for g in v.groups:
                if names.get(g.group) and g.weight > 0:
                    weights[v.index][names[g.group]] = weights[v.index].get(names[g.group], 0) + g.weight
        o.vertex_groups.clear()
        groups = {}
        for i, w in enumerate(weights):
            best = sorted(w.items(), key=lambda x: -x[1])[:4] or [("head", 1.0)]
            total = sum(x for _, x in best)
            for name, x in best:
                if name not in groups:
                    groups[name] = o.vertex_groups.new(name=name)
                groups[name].add([i], x / total, "REPLACE")
        o.parent = arm
        o.modifiers.new("Armature", "ARMATURE").object = arm
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for b in list(arm.data.edit_bones):
        if b.name not in keep:
            for child in list(b.children):
                child.use_connect = False
                child.parent = arm.data.edit_bones[into[b.name]]
            arm.data.edit_bones.remove(b)
    for b in arm.data.edit_bones:
        b.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for b in arm.data.bones:
        b.inherit_scale = "FULL"


# -- motion -----------------------------------------------------------------------------------------------------------
# A pose is where the hip is, and how far each bone is turned from its rest, in the world. A bone without a turn of its
# own follows the bone above it.
MAP = {"pelvis": "hip", "spine_01": "spine1", "spine_02": "spine2", "spine_03": "spine3", "neck_01": "neck1", "Head": "head"}
for _s in "lr":
    MAP |= {f"clavicle_{_s}": f"{_s}_shoulder", f"upperarm_{_s}": f"{_s}_upperarm", f"lowerarm_{_s}": f"{_s}_forearm", f"hand_{_s}": f"{_s}_hand",
            f"thigh_{_s}": f"{_s}_thigh", f"calf_{_s}": f"{_s}_shin", f"foot_{_s}": f"{_s}_foot", f"ball_{_s}": f"{_s}_toes"}
    for _a, _b in (("thumb", "thumb"), ("index", "index"), ("middle", "mid"), ("ring", "ring"), ("pinky", "pinky")):
        MAP |= {f"{_a}_0{_i}_{_s}": f"{_s}_{_b}{_i}" for _i in (1, 2, 3)}


def frame(along, across):
    """A turn that has its first axis along one direction and its second as near as possible to another."""
    x = along.normalized()
    z = x.cross(across).normalized()
    return Matrix((x, z.cross(x), z)).transposed()


class Rig:
    def __init__(self, arm):
        self.arm = arm
        self.bones = [b.name for b in arm.data.bones]          # parents come first
        self.up = {b.name: b.parent.name if b.parent else None for b in arm.data.bones}
        self.head = {b.name: b.head_local.copy() for b in arm.data.bones}
        self.rest = {b.name: b.matrix_local.to_3x3().to_quaternion() for b in arm.data.bones}
        self.leg = self.head["l_thigh"].z - self.head["l_foot"].z

    def solve(self, hip, turns):
        turn, at = {}, {}
        for b in self.bones:
            up = self.up[b]
            turn[b] = turns.get(b) or (turn[up] if up else Quaternion())
            at[b] = at[up] + turn[up] @ (self.head[b] - self.head[up]) if up else hip.copy()
        return turn, at

    def palm(self, s):
        fingers = self.head[f"{s}_mid1"] - self.head[f"{s}_hand"]
        thumbward = self.head[f"{s}_index1"] - self.head[f"{s}_pinky1"]
        return fingers, fingers.cross(thumbward) * (1 if s == "l" else -1)

    def reach(self, hip, turns, s, wrist, fingers, palm, elbow=None, curl=0.35):
        """Puts a hand somewhere: the wrist, where the fingers point and where the palm looks."""
        turn, at = self.solve(hip, {k: v for k, v in turns.items() if not k.startswith(s + "_") or k.endswith(("thigh", "shin", "foot", "toes", "shoulder"))})
        out = 1 if s == "l" else -1
        elbow = elbow or Vector((out * 0.55, 0.25, -1))
        a, b, c = (self.head[f"{s}_{n}"] for n in ("upperarm", "forearm", "hand"))
        upper, fore = (b - a).length, (c - b).length
        start = at[f"{s}_upperarm"]
        way = wrist - start
        far = min(max(way.length, abs(upper - fore) + 0.02), (upper + fore) * 0.995)
        way.normalize()
        bend = (elbow - way * elbow.dot(way)).normalized()
        along = (upper**2 + far**2 - fore**2) / (2 * far)
        joint = start + way * along + bend * math.sqrt(max(upper**2 - along**2, 0))
        end = start + way * far
        # The elbow is a hinge: its axis stands on both parts of the arm, at rest and now
        hinge0, hinge = (b - a).cross(c - b), (joint - start).cross(end - joint)
        for name, before, after in (("upperarm", b - a, joint - start), ("forearm", c - b, end - joint)):
            turns[f"{s}_{name}"] = (frame(after, hinge) @ frame(before, hinge0).transposed()).to_quaternion()
        turns[f"{s}_hand"] = (frame(fingers, palm) @ frame(*self.palm(s)).transposed()).to_quaternion()
        axis = fingers.cross(palm).normalized()
        for f in ("index", "mid", "ring", "pinky"):
            for i in (1, 2, 3):
                turns[f"{s}_{f}{i}"] = Quaternion(axis, curl * i) @ turns[f"{s}_hand"]
        for i in (1, 2, 3):
            turns.pop(f"{s}_thumb{i}", None)
        return end


def library(rig, path):
    """The clips of one of Quaternius' files, as poses of our figure."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    theirs = next(o for o in new if o.type == "ARMATURE")
    head = {b.name: theirs.matrix_world @ b.head_local for b in theirs.data.bones}
    rest = {b.name: (theirs.matrix_world @ b.matrix_local).to_quaternion() for b in theirs.data.bones}
    scale = rig.leg / (head["thigh_l"].z - head["foot_l"].z)
    fit = {}
    for s in "lr":
        for a, b in (("upperarm", "lowerarm"), ("lowerarm", "hand"), ("thigh", "calf"), ("calf", "foot"),
                     *((f"{f}_0{i}", f"{f}_0{i + 1}") for f in ("thumb", "index", "middle", "ring", "pinky") for i in (1, 2))):
            a, b = f"{a}_{s}", f"{b}_{s}"
            fit[a] = (rig.head[MAP[b]] - rig.head[MAP[a]]).rotation_difference(head[b] - head[a])
        for f in ("thumb", "index", "middle", "ring", "pinky"):
            fit[f"{f}_03_{s}"] = fit[f"{f}_02_{s}"]
        fingers, thumbward = head[f"middle_01_{s}"] - head[f"hand_{s}"], head[f"index_01_{s}"] - head[f"pinky_01_{s}"]
        ours = rig.head[f"{s}_index1"] - rig.head[f"{s}_pinky1"]
        fit[f"hand_{s}"] = (frame(fingers, thumbward) @ frame(rig.palm(s)[0], ours).transposed()).to_quaternion()
    clips = {}

    def read(name):
        if name not in clips:
            action = next(a for a in bpy.data.actions if a.name.split(".")[0] == name and theirs.name in {o.name for o in new})
            theirs.animation_data_create().action = action
            if not theirs.animation_data.action_slot and action.slots:
                theirs.animation_data.action_slot = action.slots[0]
            first, last = action.frame_range
            count = max(2, round((last - first) / bpy.context.scene.render.fps * FPS))
            poses = []
            for i in range(count):
                t = first + (last - first) * i / count
                bpy.context.scene.frame_set(int(t), subframe=t % 1)
                turns = {}
                for a, b in MAP.items():
                    m = theirs.matrix_world @ theirs.pose.bones[a].matrix
                    turns[b] = m.to_quaternion() @ rest[a].inverted() @ fit.get(a, Quaternion())
                hip = (theirs.matrix_world @ theirs.pose.bones["pelvis"].matrix).translation - head["pelvis"]
                poses.append((rig.head["hip"] + hip * scale, turns))
            clips[name] = poses
        return clips[name]

    return read, new


def centered(poses, both=True):
    """On the spot: the clip's own way over the floor taken out."""
    middle = sum((h for h, _ in poses), Vector()) / len(poses)
    return [(Vector((h.x - middle.x, h.y - middle.y if both else h.y, h.z)), t) for h, t in poses]


def posed(rig, base, seconds, change):
    """A base clip repeated for some seconds with something done on top; change(hip, turns, part of the clip)."""
    loops = max(1, round(seconds * FPS / len(base)))
    count = loops * len(base)
    out = []
    for i in range(count):
        hip, turns = base[i % len(base)]
        turns = dict(turns)
        change(hip, turns, i / count)
        out.append((hip, turns))
    return out


def nod(turns, degrees):
    turn = Quaternion((1, 0, 0), math.radians(degrees))       # forward and down
    turns["head"] = turn @ turns["head"]
    turns["neck1"] = Quaternion((1, 0, 0), math.radians(degrees / 2)) @ turns["neck1"]


def make_clips(rig, folder):
    one, first = library(rig, os.path.join(folder, "ual1_free_2026-10-08/UAL1_Standard.glb"))
    stand, sit = centered(one("Idle_Loop")), centered(one("Sitting_Idle_Loop"))
    clips = {"idle": stand, "walk": centered(one("Walk_Loop"), False), "talk": centered(one("Idle_Talking_Loop")), "sit": sit,
             "sit_talk": centered(one("Sitting_Talking_Loop")), "dance": centered(one("Dance_Loop")), "jog": centered(one("Jog_Fwd_Loop")),
             "repair": centered(one("Fixing_Kneeling")), "use": centered(one("Interact"))}
    for o in first:
        bpy.data.objects.remove(o)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    two, second = library(rig, os.path.join(folder, "ual2_free_2026-10-08/UAL2_Standard.glb"))
    clips |= {"phone": centered(two("Idle_TalkingPhone_Loop")), "argue": centered(two("Idle_No_Loop")), "garden": centered(two("Farm_Harvest"))}
    for o in second:
        bpy.data.objects.remove(o)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)

    V, wave = Vector, lambda t, times, phase=0.0: math.sin(math.tau * (t * times + phase))
    ahead, down = V((0, -1, 0)), V((0, 0, -1))

    def side(s):
        return 1 if s == "l" else -1

    def work(hip, turns, t):       # stirring and cutting at a counter
        nod(turns, 22)
        rig.reach(hip, turns, "r", V((-0.1 + 0.05 * wave(t, 5), -0.36 + 0.05 * wave(t, 5, 0.25), 1.04)), V((0.35, -1, -0.25)), V((0.5, 0, -1)), curl=0.6)
        rig.reach(hip, turns, "l", V((0.16, -0.35 + 0.012 * wave(t, 2), 1.02)), V((-0.45, -1, -0.2)), V((-0.6, 0, -1)), curl=0.4)

    def paint(hip, turns, t):
        rig.reach(hip, turns, "r", V((-0.08 + 0.12 * wave(t, 2), -0.44, 1.26 + 0.07 * wave(t, 3))), V((0.1, -1, 0.15)), V((1, 0, -0.2)), curl=0.55)
        rig.reach(hip, turns, "l", V((0.2, -0.26, 1.05)), V((-0.6, -1, 0)), V((0, 0, 1)), curl=0.3)

    def wash(hip, turns, t):       # both hands in the hair
        turn, at = rig.solve(hip, turns)
        top = at["head"] + V((0, -0.02, 0.13))
        for s in "lr":
            rig.reach(hip, turns, s, top + V((side(s) * 0.15, 0.02 * wave(t, 6), 0.03 * wave(t, 6, 0.25 * side(s)))),
                      V((-side(s) * 0.7, 0.1, 0.7)), V((-side(s), 0, -0.6)), V((side(s), -0.5, 0.1)), 0.25)

    def guitar(hip, turns, t):
        nod(turns, 14)
        rig.reach(hip, turns, "r", V((-0.1, -0.25, 1.03 + 0.05 * wave(t, 8))), V((0.8, -0.3, -0.5)), V((0.2, 1, 0)), V((-1, 0.2, -0.6)), 0.3)
        rig.reach(hip, turns, "l", V((0.42 + 0.03 * wave(t, 2), -0.24, 1.2)), V((-0.3, -0.5, 0.8)), V((-0.2, 0.9, 0.4)), curl=0.6)

    def hug(hip, turns, t):
        nod(turns, 8)
        for s, high in (("l", 1.3), ("r", 1.18)):
            rig.reach(hip, turns, s, V((side(s) * 0.13, -0.43, high + 0.015 * wave(t, 2))), V((-side(s), -0.45, 0)), V((-side(s) * 0.3, 1, 0)), V((side(s), 0, -0.5)), 0.15)

    def eat(hip, turns, t):        # down to the plate and up to the mouth, three times
        turn, at = rig.solve(hip, turns)
        mouth = at["head"] + turn["head"] @ V((-0.04, -0.19, -0.07))
        plate = V((-0.12, hip.y - 0.4, hip.z + 0.2))
        up = (1 - math.cos(math.tau * t * 3)) / 2
        up = up * up * (3 - 2 * up)
        nod(turns, 12 * (1 - up))
        rig.reach(hip, turns, "r", plate.lerp(mouth, up) + V((0, -0.06 * math.sin(math.pi * up), 0)), V((0.6, -0.6, -0.3)).lerp(V((0.7, 0.55, 0.3)), up),
                  V((0.4, 0.3, -1)).lerp(V((0.1, 1, -0.3)), up), curl=0.6)
        rig.reach(hip, turns, "l", V((0.17, hip.y - 0.38, hip.z + 0.17)), V((-0.6, -1, 0)), down, curl=0.25)

    def desk(hip, turns, t):
        nod(turns, 18)
        for s in "lr":
            rig.reach(hip, turns, s, V((side(s) * 0.11, hip.y - 0.4, hip.z + 0.23 + 0.008 * wave(t, 9, 0.25 * side(s)))), V((-side(s) * 0.2, -1, -0.1)), down,
                      curl=0.3 + 0.1 * wave(t, 11, 0.2 * side(s)))

    def read(hip, turns, t):
        nod(turns, 26)
        for s in "lr":
            rig.reach(hip, turns, s, V((side(s) * 0.12, hip.y - 0.32, hip.z + 0.3 + 0.006 * wave(t, 1))), V((-side(s) * 0.35, -0.8, 0.5)), V((-side(s) * 0.4, 0.5, 0.8)), curl=0.4)

    clips["work"], clips["paint"], clips["guitar"] = (posed(rig, stand, 5, c) for c in (work, paint, guitar))
    clips["wash"], clips["hug"] = posed(rig, stand, 2.5, wash), posed(rig, stand, 2.5, hug)
    clips["eat"], clips["desk"], clips["read"] = (posed(rig, sit, 6, c) for c in (eat, desk, read))

    # Lying on the back: standing straight with the arms down, turned over as a whole. The head goes to the back.
    over = Quaternion((1, 0, 0), math.radians(-90))
    calm, lying = stand[0][1], []
    for i in range(4 * FPS):
        turns = {b: Quaternion() for b in ("hip", "l_thigh", "r_thigh", "l_shin", "r_shin")}
        for s in "lr":
            spread = Quaternion((0, 1, 0), math.radians(-4 * side(s)))
            turns[f"{s}_thigh"] = turns[f"{s}_shin"] = spread
            turns[f"{s}_foot"] = Quaternion((1, 0, 0), math.radians(25))
        rise = 0.6 * wave(i / (4 * FPS), 1)
        turns["spine3"] = Quaternion((1, 0, 0), math.radians(-rise))
        turns["neck1"] = turns["head"] = Quaternion((1, 0, 0), math.radians(6))
        for s in "lr":
            for b in ("upperarm", "forearm", "hand"):
                turns[f"{s}_{b}"] = calm[f"{s}_{b}"]
        lying.append((V((0, 0.1, 0.12)), {b: over @ q for b, q in turns.items()}))
    clips["lie"] = lying
    return clips


def write_clip(rig, name, poses):
    arm = rig.arm
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    arm.animation_data_create().action = action
    last = {}
    for i in range(len(poses) + 1):                          # the first pose again at the end, so that it closes
        hip, turns = poses[i % len(poses)]
        turn, _ = rig.solve(hip, turns)
        for s in "lr":                                       # the lower arm twists along its length, not at the wrist
            axis = turn[f"{s}_forearm"] @ (rig.head[f"{s}_hand"] - rig.head[f"{s}_forearm"]).normalized()
            by = turn[f"{s}_hand"] @ turn[f"{s}_forearm"].inverted()
            by.make_compatible(Quaternion())
            twist = Quaternion((by.w, *(axis * axis.dot(Vector((by.x, by.y, by.z))))))
            if twist.magnitude > 1e-4:
                twist.normalize()
                for bone, part in (("forearmtwist1", 0.3), ("forearmtwist2", 0.7)):
                    turn[f"{s}_{bone}"] = Quaternion().slerp(twist, part) @ turn[f"{s}_forearm"]
        for b in rig.bones:
            world, up = turn[b] @ rig.rest[b], rig.up[b]
            local = (turn[up] @ rig.rest[up]).inverted() @ world if up else world
            still = rig.rest[up].inverted() @ rig.rest[b] if up else rig.rest[b]
            q = still.inverted() @ local
            if b in last:
                q.make_compatible(last[b])
            last[b] = q
            bone = arm.pose.bones[b]
            bone.rotation_mode, bone.rotation_quaternion = "QUATERNION", q
            bone.keyframe_insert("rotation_quaternion", frame=i)
            if up is None:
                bone.location = rig.rest[b].inverted() @ (hip - rig.head[b])
                bone.keyframe_insert("location", frame=i)
    return action


def show(arm, action, at):
    arm.animation_data.action = action
    arm.animation_data.action_slot = action.slots[0]
    bpy.context.scene.frame_set(at)
    bpy.context.view_layer.update()


def walk_speed(rig, poses):
    """Meters per second: how fast the foot on the floor goes back."""
    feet = {s: [rig.solve(h, t)[1][f"{s}_foot"] for h, t in poses] for s in "lr"}
    speeds = []
    for i in range(len(poses)):
        low = min("lr", key=lambda s: feet[s][i].z)
        speeds.append((feet[low][(i + 1) % len(poses)].y - feet[low][i].y) * FPS)
    return float(np.median(speeds))


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("out", help="the game's user folder")
    ask.add_argument("--motion", required=True, help="the folder with Quaternius' two libraries")
    ask.add_argument("--size", type=int, default=320)
    ask.add_argument("--only", choices=["body", "portraits"], help="half of the work: the two can run side by side")
    asked = ask.parse_args(sys.argv[sys.argv.index("--") + 1:])

    arm = load_figure()
    all_faces = faces(arm)
    if asked.only != "body":
        portraits(arm, all_faces, os.path.join(asked.out, "portraits/everyone"), asked.size)
    if asked.only == "portraits":
        return

    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type == "SUBSURF":
                m.show_viewport = False
    parts = {o.name: o for o in meshes_of(arm) if len(o.data.polygons)}
    strands = next(o for o in meshes_of(arm) if not len(o.data.polygons))
    calm, moved = capture(arm, all_faces, list(parts.values()))
    made = {}

    def find(word):
        return next(o for n, o in parts.items() if word in n)

    def shared(key, old, size, keep_color=True):
        if key not in made:
            made[key] = plain_material(bpy.data.materials[old], key, size, keep_color)
        return made[key]

    def skin(name):
        kind = name.split(".")[0]
        kind = {"Fingernails": "Nails", "Toenails": "Nails", "Mouth Cavity": "Head"}.get(kind, kind)
        return shared("skin_" + kind.lower(), name if kind == "Nails" else next(
            m.name for m in find("Genesis 9").data.materials if m.name.split(".")[0] == kind), {"Head": 2048, "Nails": 256}.get(kind, 1024))

    body = parts["Genesis 9"]
    hidden = covered(body, calm[body.name], [find("Shirt"), find("Shorts")])
    neck = arm.data.bones["neck2"].head_local.z
    hair = bpy.data.materials.new("hair")
    hair.use_nodes = True
    principled(hair).inputs["Base Color"].default_value, principled(hair).inputs["Roughness"].default_value = HAIR_COLOR, 0.55
    hair.use_backface_culling = False
    wanted = [(body, "body", 0.62, skin, hidden, lambda c: c.z > neck),
              (find("Shirt"), "shirt", 0.4, lambda n: shared("shirt", n, 1024, False), None, None),
              (find("Shorts"), "shorts", 0.4, lambda n: shared("shorts", n, 1024), None, None),
              (find("Eyes"), "eyes", 1, lambda n: None if "Moisture" in n else shared(n.split(".")[0].lower().replace(" ", "_"), n, 512), None, None),
              (find("Mouth"), "mouth", 0.35, lambda n: shared("mouth_" + n.split(".")[0].lower(), n, 512), None, None),
              (find("Eyelashes"), "lashes", 1, lambda n: shared("lashes", n, 512), None, None),
              (find("Eyebrows"), "brows", 0.6, lambda n: shared("brows_" + n.split(".")[0].lower(), n, 512), None, None),
              (find("Cap"), "cap", 1, lambda n: hair, None, None)]
    meshes = [game_mesh(o, name, calm[o.name], moved[o.name], share, materials, drop, protect)
              for o, name, share, materials, drop, protect in wanted]
    meshes.append(hair_ribbons(strands, 1500, hair))
    # The game colors the shirt for each person
    principled(made["shirt"]).inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1)
    for o in list(bpy.data.objects):
        if o not in meshes and o is not arm:
            bpy.data.objects.remove(o)
    simple_skeleton(arm, meshes)
    for o in meshes:
        o.data.calc_loop_triangles()
        print(f"MESH {o.name}: {len(o.data.loop_triangles)} triangles, faces {[k.name for k in o.data.shape_keys.key_blocks][1:] if o.data.shape_keys else []}")
    triangles = sum(len(o.data.loop_triangles) for o in meshes)

    bpy.context.scene.render.fps = FPS
    rig = Rig(arm)
    clips = make_clips(rig, asked.motion)
    bpy.context.scene.render.fps = FPS
    actions = {name: write_clip(rig, name, poses) for name, poses in clips.items()}
    skin_mesh, cloth = meshes[0], meshes[2]
    show(arm, actions["sit"], 0)
    knee = arm.pose.bones["l_shin"].head.y
    seat = points(cloth)
    seat = float(seat[seat[:, 1] > knee * 0.4][:, 2].min())   # the cloth under the hips, not under the knees
    show(arm, actions["lie"], 0)
    bed = float(min(points(skin_mesh)[:, 2].min(), points(cloth)[:, 2].min()))
    show(arm, actions["idle"], 0)
    tall = float(points(meshes[-1])[:, 2].max())
    facts = {"tall": round(tall, 3), "seat": round(seat, 3), "bed": round(bed, 3), "walk": round(walk_speed(rig, clips["walk"]), 3),
             "triangles": triangles, "clips": {n: round(len(p) / FPS, 2) for n, p in clips.items()}}
    print("FACTS", json.dumps(facts))

    folder = os.path.join(asked.out, "people")
    os.makedirs(folder, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in [arm, *meshes]:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(folder, "everyone.glb"), use_selection=True, export_animation_mode="ACTIONS", export_force_sampling=True,
                              export_optimize_animation_size=True, export_image_format="WEBP", export_morph_normal=False, export_apply=False,
                              export_def_bones=False, export_yup=True)
    with open(os.path.join(folder, "everyone.json"), "w", encoding="utf-8") as f:
        json.dump(facts, f, indent=2)
    today = datetime.date.today().isoformat()
    with open(os.path.join(folder, "sources.json"), "w", encoding="utf-8") as f:
        json.dump({"everyone.glb: figure, skin, hair, clothes": {
            "maker": "Daz 3D", "link": "https://www.daz3d.com/genesis-9-starter-essentials", "license": "Daz EULA; the Interactive License has to be bought before this goes into any build",
            "date": today, "changes": "fewer triangles and bones, smaller pictures, hair as ribbons, faces as shape keys"},
            "everyone.glb: motion": {
            "maker": "Quaternius", "link": "https://quaternius.itch.io/universal-animation-library and universal-animation-library-2", "license": "CC0",
            "date": today, "changes": "fitted to Genesis 9; working, eating, reading and lying posed on top"}}, f, indent=2)


main()

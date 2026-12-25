"""Tries closet.py without anybody's figure: MakeHuman's free body with its sliders, clothes, hair and skins (all CC0).

    blender -b --factory-startup --python-exit-code 1 --python tests/free_closet.py -- TOOLS DATA OUT [quick|game]

TOOLS is the folder tools/people of the game, whose build.py reads MakeHuman's files, and DATA is what its README.md asks
for (only shapes and assets are used). OUT becomes a mod for the game. With quick it has two of everything. With game it has
more shapes and none of those that are only a test: tools/people/closet.py of the game goes on from there.
"""
import glob
import importlib.util
import json
import os
import re
import shutil
import sys

import bpy
import numpy as np

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
sys.dont_write_bytecode = True
from people_exporter import body, check, closet, glb  # noqa: E402

TOOLS, DATA, OUT = [os.path.abspath(p) for p in sys.argv[sys.argv.index("--") + 1:][:3]]
QUICK, GAME = "quick" in sys.argv, "game" in sys.argv
spec = importlib.util.spec_from_file_location("free_people", os.path.join(TOOLS, "build.py"))
free = importlib.util.module_from_spec(spec)
spec.loader.exec_module(free)
SHAPES, ASSETS = os.path.join(DATA, "shapes"), os.path.join(DATA, "assets")
START = {"age": 0.6, "height": 0.52, "weight": 0.5, "race": {"caucasian": 1}}
TALL = 1.7
# A name for the players, and the shapes at both ends of it. "?" is the left and the right side
FINE = [("Head width", "head/head-scale-horiz"), ("Head depth", "head/head-scale-depth"), ("Head height", "head/head-scale-vert"), ("Fat in the face", "head/head-fat"),
        ("Oval face", "head/head-oval", ""), ("Round face", "head/head-round", ""), ("Square face", "head/head-square", ""), ("Forehead height", "forehead/forehead-scale-vert"),
        ("Temples", "forehead/forehead-temple"), ("Brow height", "eyebrows/eyebrows-trans-down", "eyebrows/eyebrows-trans-up"), ("Brow angle", "eyebrows/eyebrows-angle-down", "eyebrows/eyebrows-angle-up"),
        ("Eye size", "eyes/?-eye-scale"), ("Eye height", "eyes/?-eye-trans-down", "eyes/?-eye-trans-up"), ("Eye distance", "eyes/?-eye-trans-in", "eyes/?-eye-trans-out"),
        ("Eye corners", "eyes/?-eye-corner1-down", "eyes/?-eye-corner1-up"), ("Bags under the eyes", "eyes/?-eye-bag"), ("Nose width", "nose/nose-scale-horiz"), ("Nose length", "nose/nose-scale-vert"),
        ("Nose depth", "nose/nose-scale-depth"), ("Nose hump", "nose/nose-hump"), ("Nose tip", "nose/nose-point-down", "nose/nose-point-up"), ("Nostril width", "nose/nose-nostrils-width"),
        ("Mouth width", "mouth/mouth-scale-horiz"), ("Mouth height", "mouth/mouth-trans-down", "mouth/mouth-trans-up"), ("Upper lip", "mouth/mouth-upperlip-volume"), ("Lower lip", "mouth/mouth-lowerlip-volume"),
        ("Mouth corners", "mouth/mouth-angles-down", "mouth/mouth-angles-up"), ("Chin width", "chin/chin-width"), ("Chin height", "chin/chin-height"), ("Chin forward", "chin/chin-prominent"), ("Jaw bones", "chin/chin-bones"),
        ("Cheek bones", "cheek/?-cheek-bones"), ("Cheek volume", "cheek/?-cheek-volume"), ("Ear size", "ears/?-ear-scale"), ("Ears that stick out", "ears/?-ear-wing"),
        ("Neck width", "neck/neck-scale-horiz"), ("Neck length", "neck/neck-scale-vert"), ("Shoulder width", "torso/measure-shoulder-dist"), ("Chest", "torso/measure-bust-circ"), ("Waist", "torso/measure-waist-circ"),
        ("Hips", "torso/measure-hips-circ"), ("Belly", "stomach/stomach-tone"), ("Arm muscles", "arms/?-upperarm-muscle"), ("Arm length", "arms/measure-lowerarm-length"),
        ("Thighs", "legs/measure-thigh-circ"), ("Calves", "legs/measure-calf-circ"), ("Leg length", "legs/measure-lowerleg-height")]

MORE = [("Nose bridge", "nose/nose-width1"), ("Nose middle", "nose/nose-width2"), ("Nose curve", "nose/nose-curve-concave", "nose/nose-curve-convex"), ("Nose base", "nose/nose-base-down", "nose/nose-base-up"),
        ("Nose tip width", "nose/nose-point-width"), ("Nostril flare", "nose/nose-flaring"), ("Eye opening", "eyes/?-eye-height2"), ("Outer eye corners", "eyes/?-eye-corner2-down", "eyes/?-eye-corner2-up"),
        ("Eye fold", "eyes/?-eye-eyefold-down", "eyes/?-eye-eyefold-up"), ("Inner eye fold", "eyes/?-eye-epicanthus-out", "eyes/?-eye-epicanthus-in"), ("Eye depth", "eyes/?-eye-push1-in", "eyes/?-eye-push1-out"),
        ("Bow of the lips", "mouth/mouth-cupidsbow"), ("Upper lip height", "mouth/mouth-upperlip-height"), ("Lower lip height", "mouth/mouth-lowerlip-height"), ("Mouth forward", "mouth/mouth-trans-backward", "mouth/mouth-trans-forward"),
        ("Lines by the mouth", "mouth/mouth-laugh-lines-out", "mouth/mouth-laugh-lines-in"), ("Chin cleft", "chin/chin-cleft"), ("Jaw length", "chin/chin-jaw-drop"), ("Jaw forward", "chin/chin-prognathism"),
        ("Pointed chin", "chin/chin-triangle", ""), ("Hollow cheeks", "cheek/?-cheek-inner-incr", "cheek/?-cheek-inner-decr"), ("Cheek height", "cheek/?-cheek-trans-down", "cheek/?-cheek-trans-up"),
        ("Long face", "head/head-rectangular", ""), ("Heart-shaped face", "head/head-invertedtriangular", ""), ("Diamond face", "head/head-diamond", ""), ("Pear-shaped face", "head/head-triangular", ""),
        ("Back of the head", "head/head-back-scale-depth"), ("Ear lobes", "ears/?-ear-lobe"), ("Pointed ears", "ears/?-ear-shape-pointed", ""), ("Brow depth", "eyebrows/eyebrows-trans-backward", "eyebrows/eyebrows-trans-forward"),
        ("Forehead bulge", "forehead/forehead-nubian"), ("Uneven brows", "asym/asym-brown-1-l", "asym/asym-brown-1-r"), ("Uneven eyes", "asym/asym-eye-1-l", "asym/asym-eye-1-r"),
        ("Uneven nose", "asym/asym-nose-1-l", "asym/asym-nose-1-r"), ("Uneven mouth", "asym/asym-mouth-1-l", "asym/asym-mouth-1-r"), ("Uneven jaw", "asym/asym-jaw-1-l", "asym/asym-jaw-1-r")]

# Bodies that are more than MakeHuman's own weight and muscles make of them: how much of which shape
HEAVY = {"stomach/stomach-tone-decr": .5, "torso/measure-waist-circ-incr": .9, "torso/measure-underbust-circ-incr": .8, "torso/measure-bust-circ-incr": .4, "torso/measure-hips-circ-incr": .6, "legs/measure-thigh-circ-incr": .8,
         "legs/?-upperleg-fat-incr": .5, "legs/measure-calf-circ-incr": .5, "arms/measure-upperarm-circ-incr": .8, "arms/?-lowerarm-fat-incr": .6, "head/head-fat-incr": .8, "neck/neck-double-incr": .9, "neck/measure-neck-circ-incr": .8}
THIN = {"torso/measure-waist-circ-decr": .5, "torso/measure-hips-circ-decr": .3, "legs/measure-thigh-circ-decr": .5, "arms/measure-upperarm-circ-decr": .4, "head/head-fat-decr": .6}
STRONG = {"torso/torso-muscle-pectoral-incr": .7, "torso/torso-muscle-dorsi-incr": .6, "torso/torso-vshape-incr": .6, "arms/?-upperarm-muscle-incr": .9, "arms/?-upperarm-shoulder-muscle-incr": .8, "arms/?-lowerarm-muscle-incr": .7,
          "legs/?-upperleg-muscle-incr": .6, "legs/?-lowerleg-muscle-incr": .6, "neck/measure-neck-circ-incr": .5}
BELLY = {"stomach/stomach-pregnant-incr": .5, "stomach/stomach-tone-decr": .5}


def to_blender(at):
    return np.stack([at[:, 0], -at[:, 2], at[:, 1]], 1)


def painted(name, picture, alpha=False, bumps=None):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree, shader = material.node_tree, body.shader_of(material)
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(picture, check_existing=True)
    tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    if alpha:
        tree.links.new(node.outputs["Alpha"], shader.inputs["Alpha"])
    if bumps:
        other, turn = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeNormalMap")
        other.image = bpy.data.images.load(bumps, check_existing=True)
        tree.links.new(other.outputs["Color"], turn.inputs["Color"])
        tree.links.new(turn.outputs["Normal"], shader.inputs["Normal"])
    return material


class Free:
    """MakeHuman's body as a source for closet.py."""

    def __init__(self):
        self.shapes = s = free.Shapes(SHAPES)
        self.first = s.body(START | {"male": 0})
        inside = s.spans["body"]
        self.low = self.first[inside, 1].min()
        self.unit = TALL / (self.first[inside, 1].max() - self.low)
        self.now, self.on = self.first, {}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.arm = self._bones()
        used, corners = np.unique(s.faces[..., 0], return_inverse=True)
        self.body_points = used
        faces = np.stack([corners.reshape(-1, 3), s.faces[..., 1]], -1)
        skin = self._object("Body", lambda at: at[used], faces, s.uvs, s.weights[used], painted("Skin", self._skin("young_caucasian_female")), True)
        assert skin.name == "Body"
        for name, kind, what in (("Eyes", "eyes", "low-poly"), ("Brows", "eyebrows", "eyebrow001"), ("Lashes", "eyelashes", "eyelashes01")):
            picture = f"{ASSETS}/eyes/materials/brown_eye.png" if kind == "eyes" else glob.glob(f"{ASSETS}/{kind}/{what}/*.png")[0]
            self._fitted(name, f"{ASSETS}/{kind}/{what}/{what}.mhclo", painted(name, picture, kind != "eyes"), kind != "eyes")
        self.sliders = self._sliders()

    # -- the body ----
    def _place(self, at):
        return to_blender((at - [0, self.low, 0]) * self.unit)

    def _bones(self):
        arm = bpy.data.objects.new("Free", bpy.data.armatures.new("Free"))
        bpy.context.scene.collection.objects.link(arm)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        at = self._heads()
        for i, name in enumerate(glb.BONES):
            bone = arm.data.edit_bones.new(name)
            bone.head = at[name]
            bone.tail = at[name] + np.array([0, 0, 0.05])
            bone.parent = arm.data.edit_bones[glb.BONES[glb.PARENT[i]]] if glb.PARENT[i] >= 0 else None
        bpy.ops.object.mode_set(mode="OBJECT")
        return arm

    def _heads(self):
        s = self.shapes
        return {b: self._place(self.now[s.spans[s.rig[b]["head"]["cube_name"]]].mean(0)[None])[0] if b != "Root" else np.zeros(3) for b in glb.BONES}

    def _object(self, name, where, faces, uvs, weights, material, moves=False):
        """where: from the points of the body to those of this."""
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self._place(where(self.first)).tolist(), [], faces[..., 0].tolist())
        layer = mesh.uv_layers.new(name="UVMap")
        at = uvs[faces[..., 1].reshape(-1)] * [1, -1] + [0, 1]
        layer.uv.foreach_set("vector", at.astype(np.float32).ravel())
        mesh.materials.append(material)
        o = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(o)
        o.parent = self.arm
        o.modifiers.new("rig", "ARMATURE").object = self.arm
        for b, bone in enumerate(self.shapes.bones):
            rows = np.flatnonzero(weights[:, b] > 1e-3)
            if len(rows):
                group = o.vertex_groups.new(name=bone if self.arm.data.bones.get(bone) else body.FROM[bone])
                for v in rows.tolist():
                    group.add([v], float(weights[v, b]), "REPLACE")
        if moves:
            o.shape_key_add(name="Basis")
            for face, units in free.FACES.items():
                key = o.shape_key_add(name=face, from_mix=False)
                key.data.foreach_set("co", self._place(where(self.shapes.face(self.first, "caucasian", units))).astype(np.float32).ravel())
        mesh.update()
        self.on[name] = where
        return o

    def _fitted(self, name, path, material, moves=False, faces=None):
        item = free.Fitted(path)
        rows = item.faces if faces is None else item.faces[faces]
        used, corners = np.unique(rows[..., 0], return_inverse=True)
        return self._object(name, lambda at: item.fit(at)[used], np.stack([corners.reshape(-1, 3), rows[..., 1]], -1), item.uvs, item.weights(self.shapes.weights)[used], material, moves)

    # -- what closet.py asks ----
    def points(self, piece):
        return self._place(self.on[piece.obj.name](self.now))

    def joints(self):
        at = self._heads()
        return body.hips({b: at[b] for b in body.FROM})

    def shape(self, slider, value):
        self.now = self.first if slider is None else self.first + (slider.key[value > 0] * abs(value))

    def _sliders(self):
        s, zero = self.shapes, np.zeros_like(self.first)
        out = []

        def ends(name, low, high):
            both = []
            for path in (low, high):
                change = zero.copy()
                for side in ("l", "r") if path and "?" in path else ("",):
                    assert not path or s.add(change, path.replace("?", side), 1), path
                both.append(change)
            return name, both

        def other(**changed):
            return s.body(START | {"male": 0} | changed) - self.first
        out.append(closet.Slider("masculine", "Masculine", 0, 1, True, [zero, other(male=1)]))
        out.append(closet.Slider("african", "African", 0, 1, True, [zero, other(race={"african": 1})]))
        out.append(closet.Slider("asian", "Asian", 0, 1, True, [zero, other(race={"asian": 1})]))
        out.append(closet.Slider("elder", "Older", 0, 1, True, [zero, other(age=0.95)]))
        if not GAME:
            out += self._tests(zero, other)

        def and_more(change, some):
            for path, share in some.items():
                for side in ("l", "r") if "?" in path else ("",):
                    assert s.add(change, path.replace("?", side), share), path
            return change
        if GAME:
            out.append(closet.Slider("muscles", "Muscles", -1, 1, False, [other(muscle=0), and_more(other(muscle=1), STRONG)]))
            out.append(closet.Slider("weight", "Weight", -1, 1, False, [and_more(other(weight=0), THIN), and_more(other(weight=1, muscle=.3), HEAVY)]))
            out.append(closet.Slider("belly", "Belly", -1, 1, False, [and_more(zero.copy(), {"stomach/stomach-tone-incr": 1}), and_more(zero.copy(), BELLY)]))
        else:
            out.append(closet.Slider("muscles", "Muscles", -1, 1, False, [other(muscle=0), other(muscle=1)]))
            out.append(closet.Slider("weight", "Weight", -1, 1, False, [other(weight=0.1), other(weight=0.95)]))
        for name, *paths in [f for f in FINE if f[0] != "Belly"] + MORE if GAME else FINE:
            low, high = (paths[0] + "-decr", paths[0] + "-incr") if len(paths) == 1 else ("", paths[0]) if paths[1] == "" else paths
            name, both = ends(name, low, high)
            out.append(closet.Slider(re.sub(r"\W+", "_", name.lower()), name, -1.0 if low else 0, 1.0, False, both))
        return out[:10] + out[10::6] if QUICK else out

    @staticmethod
    def _tests(zero, other):
        out = []
        out.append(closet.Slider("child", "Little one", 0, 1, True, [zero, other(age=0.19)]))              # both have to be refused: this one by its id,
        out.append(closet.Slider("small", "Small", 0, 1, True, [zero, other(age=0.2)]))                    # and this one by its shape
        out.append(closet.Slider("other_face", "Other", 0, 1, False, [zero, other(male=1, race={"asian": 1})], parts=True))
        return out

    def garments(self):
        out = []
        for folder in sorted(glob.glob(f"{ASSETS}/hair/*/")):
            what = os.path.basename(folder[:-1])
            out.append(closet.Garment(re.sub(r"(\D+)0?(\d+)", r"\1 \2", what).capitalize() + " hair", hair=True, picture=folder + what + ".thumb", key=(folder + what, None)))
        for folder in sorted(glob.glob(f"{ASSETS}/clothes/*suit0*/")):
            what = os.path.basename(folder[:-1])
            item = free.Fitted(folder + what + ".mhclo")
            at = item.fit(self.first)
            piece, hips = free.parts(item.faces[..., 0], len(at)), self.first[self.shapes.spans["joint-pelvis"]].mean(0)[1]
            upper = np.array([at[piece == piece[f[0]]][:, 1].mean() > hips * 1.08 for f in item.faces[..., 0]])
            name = re.sub(r"(fe)?male_(\w+?)suit0(\d)", lambda m: f"{m[2]} {'W' if m[1] else 'M'}{m[3]}", what).capitalize()
            for half, faces in (("shirt", upper), ("trousers", ~upper)) if upper.any() and not upper.all() else (("outfit", None),):
                out.append(closet.Garment(f"{name} {half}", key=(folder + what, faces)))
        for folder in sorted(glob.glob(f"{ASSETS}/clothes/shoes0*/")) + sorted(glob.glob(f"{ASSETS}/clothes/fedora*/")):
            what = os.path.basename(folder[:-1])
            out.append(closet.Garment(re.sub(r"_|0", " ", what).capitalize(), key=(folder + what, None)))
        return [g for i, g in enumerate(out) if g.hair and i < 2 or "Casual" in g.name and g.name[8] in "1" or g.name in ("Shoes 1", "Fedora 1")] if QUICK else out

    def wear(self, garment):
        path, faces = garment.key
        picture, bumps = glob.glob(f"{path}_diffuse*.png") or glob.glob(os.path.dirname(path) + "/*diffuse*.png"), glob.glob(f"{path}_normal*.png")
        self.worn = self._fitted(garment.name, glob.glob(os.path.dirname(path) + "/*.mhclo")[0], painted(garment.name, picture[0], garment.hair, bumps[0] if bumps else None), False, faces)
        return [self.worn]

    def take_off(self):
        self.shape(None, 0)
        mesh = self.worn.data
        self.on.pop(self.worn.name)
        bpy.data.objects.remove(self.worn)
        bpy.data.meshes.remove(mesh)

    @staticmethod
    def _skin(what):
        return next(p for p in sorted(glob.glob(f"{ASSETS}/skins/{what}/*.png")))

    def paints(self, o, what, most):
        node = body.upstream_node(body.shader_of(o.data.materials[0]).inputs["Base Color"])
        before = node.image
        if what == "skin":
            for folder in sorted(glob.glob(f"{ASSETS}/skins/*_*/"))[:2 if QUICK else 40]:
                name = os.path.basename(folder[:-1])
                if "special" not in name:
                    node.image = bpy.data.images.load(self._skin(name), check_existing=True)
                    age, *rest = name.split("_")
                    yield " ".join(rest).capitalize() + {"young": "", "middleage": ", lines", "old": ", wrinkles"}[age], ""
        elif what == "eyes":
            for path in sorted(glob.glob(f"{ASSETS}/eyes/materials/*_eye.png")):
                node.image = bpy.data.images.load(path, check_existing=True)
                yield os.path.basename(path)[:-8].capitalize(), ""
        elif o.name.endswith("shirt"):
            shader = body.shader_of(o.data.materials[0])
            tree, base = shader.id_data, shader.inputs["Base Color"]
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            mix.inputs[0].default_value = 1
            next(s for s in mix.inputs if s.identifier == "B_Color").default_value = (0.12, 0.12, 0.14, 1)
            tree.links.new(node.outputs["Color"], next(s for s in mix.inputs if s.identifier == "A_Color"))
            tree.links.new(next(s for s in mix.outputs if s.identifier == "Result_Color"), base)
            yield "Dark", ""
            tree.links.new(node.outputs["Color"], base)
        node.image = before


shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
said = []
source = Free()
right = {f: np.abs(source.shapes.face(source.first, "caucasian", units) - source.first).max() * source.unit for f, units in free.FACES.items()}
made = closet.build(source, "free", "Free people", OUT, "free_closet", {"paints": 3, "skins": 40, "eyes": 12}, lambda line: (said.append(line), print(line, flush=True)), 512 if QUICK else 1024)
with open(os.path.join(OUT, "mod.json"), "w", encoding="utf-8") as f:
    json.dump({"id": "free_closet", "name": "Free closet", "version": "1.0", "maker": "MakeHuman community", "license": "CC0 1.0", "format": 1, "about": "Bodies, faces and clothes to try the page with."}, f, indent=2)
ids = {s["id"] for s in made["sliders"]}
assert "child" not in ids and "small" not in ids, "nobody may be made a child"
assert {"masculine", "weight"} <= ids, ids
apart = {s["group"] for s in made["sliders"] if s["id"].endswith("_other_face")}
assert GAME or {"Nose", "Mouth", "Eyes", "Jaw and cheeks", "Head"} <= apart, apart
assert all(p.get("picture") for p in made["skins"] + made["eyes"]), "every skin and all eyes have a small picture"
slots = {p["slot"] for p in made["pieces"]}
assert {"hair", "top", "bottom", "shoes"} <= slots, slots
assert all(p["with"] for p in made["pieces"] if p["slot"] == "top")
# Each face alone, and not on top of the ones before it
model, numbers = check.look(os.path.join(OUT, "closets", "free", "body.glb"))
head = next(m for m in model["meshes"] if m["name"] == "Head")
for face, far in right.items():
    index = head["primitives"][0]["targets"][head["extras"]["targetNames"].index(face)]["POSITION"]
    assert abs(check.change(model, numbers, index) - far) < 0.012, (face, far, check.change(model, numbers, index))
assert not (wrong := check.closet(OUT, "free")), wrong
print("FREE CLOSET OK", len(ids), "sliders,", len(made["pieces"]), "pieces,", len(made["skins"]), "skins")

"""Tries body.py without anybody's figure: a free body gets the bone names of a figure, and goes through all of it.

    blender -b --factory-startup --python-exit-code 1 --python tests/free_figure.py -- BODY.glb OUT.glb

BODY.glb is one of the game's own people (MakeHuman, CC0). The result has to fit the game as they do.
"""
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.dont_write_bytecode = True
import body  # noqa: E402
import check  # noqa: E402
import glb  # noqa: E402

source, out = sys.argv[sys.argv.index("--") + 1:]
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.ops.import_scene.gltf(filepath=source)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
meshes = {o.name.split(".")[0]: o for o in bpy.data.objects if o.type == "MESH" and len(o.vertex_groups)}
names = {b.name: body.FROM[b.name] for b in arm.data.bones if b.name in body.FROM}
for ours, theirs in names.items():
    arm.data.bones[ours].name = theirs                  # the importer's vertex groups follow
for o in meshes.values():
    assert not {g.name for g in o.vertex_groups} & set(names) - set(names.values()) - {"head"}, "the groups have to have the new names"

# The pictures lie beside the game's bodies: KIND.NAME.webp
for material in {m for o in meshes.values() for m in o.data.materials}:
    kind, name = material.name.split(".")[:2]
    picture = os.path.join(os.path.dirname(os.path.abspath(source)), f"{kind}.{name}.webp")
    if os.path.exists(picture):
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(picture)
        shader = body.shader_of(material)
        material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
        if kind in ("hair", "brows", "lashes"):
            material.node_tree.links.new(node.outputs["Alpha"], shader.inputs["Alpha"])

# The skin in one piece again, with its faces
bpy.ops.object.select_all(action="DESELECT")
for name in ("Body", "Head"):
    meshes[name].select_set(True)
bpy.context.view_layer.objects.active = meshes["Head"]
bpy.ops.object.join()
pieces = [body.Piece(meshes["Head"], "skin")]
KIND = {"Eyes": "face", "Brows": "face", "Lashes": "face", "Hair": "hair"}
pieces += [body.Piece(o, KIND.get(n, "wear"), dye=n == "Clothes", tint=body.hex_color("4a2f22") if n in ("Hair", "Brows") else None)
           for n, o in meshes.items() if n not in ("Body", "Head")]


def put(dials):
    for p in pieces:
        keys = p.obj.data.shape_keys
        for name, value in dials.items():
            if keys and name in keys.key_blocks:
                keys.key_blocks[name].value = value


body.calm_modifiers([p.obj for p in pieces])
body.capture(pieces, {f: {f: 1.0} for f in glb.FACES}, put)
count = body.write(out, arm, pieces, tall=1.8, most=20_000, size=512)
wrong, facts = check.body(out)
print(facts, wrong)
assert not wrong, wrong
assert count == facts["triangles"] <= 21_000 and len(facts["faces"]) == 9 and facts["dyed"] >= 1
j, data = check.look(out)
head = next(m for m in j["meshes"] if m["name"] == "Head")
top = max(check.numbers(j, data, p["attributes"]["POSITION"])[:, 1].max() for p in head["primitives"])
assert abs(top - 1.8) < 0.02, top
if any(i.name.endswith(".webp") for i in bpy.data.images):
    assert len(j["images"]) >= 5 and any(m.get("alphaMode") == "MASK" for m in j["materials"]), "the pictures have to be in it, and hair has holes"

# Whoever has a trunk with nothing over it is refused. The game's bodies have none, so the clothes play the skin here
bare = body.Piece(meshes["Clothes"], "skin")
bare.calm = body.points(bare.obj)
try:
    body.write(out + ".bare", arm, [bare])
except SystemExit as e:
    print("refused:", e)
else:
    raise AssertionError("nobody may be undressed")
print("FREE FIGURE OK")

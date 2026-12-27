"""Tries body.py without anybody's figure: a free body gets the bone names of a figure, and goes through all of it.

    blender -b --factory-startup --python-exit-code 1 --python tests/free_figure.py -- BODY.glb OUT.glb

BODY.glb is one of the game's own people (MakeHuman, CC0). The result has to fit the game as they do.
"""
import os
import sys

import bpy
import numpy as np

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
sys.dont_write_bytecode = True
import free_body  # noqa: E402
from people_exporter import body, check, figure, glb  # noqa: E402

source, out = sys.argv[sys.argv.index("--") + 1:]
arm, meshes = free_body.load(source, body)
look = {"dye": ["clothes"], "hair_color": "4a2f22"}



def feed(material, socket, number):
    """A picture of 64 by 64 for one input of a material. number is what each point has, from the row it is in."""
    image = bpy.data.images.new(socket, 64, 64, is_data=True)
    image.pixels.foreach_set(np.repeat(np.repeat(np.broadcast_to(number, 64), 64), 4).astype(np.float32))
    image.pack()                                         # a copy of a picture has only what is saved
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    material.node_tree.links.new(node.outputs["Color"], body.shader_of(material).inputs[socket])
    return image


# What a library brings beside the picture: a color over it, as Layfigure does that, and how rough something is
skin, cloth = meshes["Head"].data.materials[0], meshes["Clothes"].data.materials[0]
if not body.upstream(body.shader_of(skin).inputs["Base Color"]):
    feed(skin, "Base Color", 0.5)
tree, base, mix = skin.node_tree, body.shader_of(skin).inputs["Base Color"], skin.node_tree.nodes.new("ShaderNodeMix")
mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
mix.inputs[0].default_value = 1
next(s for s in mix.inputs if s.identifier == "B_Color").default_value = (0.5, 0.7, 0.9, 1)
tree.links.new(base.links[0].from_socket, next(s for s in mix.inputs if s.identifier == "A_Color"))
tree.links.new(next(s for s in mix.outputs if s.identifier == "Result_Color"), base)
feed(skin, "Roughness", 0.3)
feed(cloth, "Roughness", np.linspace(0.2, 1, 64))
feed(cloth, "Metallic", np.repeat([0, 1], 32))
body.shader_of(skin).inputs["Metallic"].default_value = 1  # without a picture it isn't believed

figure.stand(arm)
figure.adopt(arm, look)
pieces = figure.pieces_of(arm, look)
assert pieces[0].kind == "skin" and {p.obj.name.split(".")[0]: p.kind for p in pieces[1:]}.items() >= {"Eyes": "face", "Hair": "hair", "Clothes": "wear"}.items()
assert "Locks Hair" in [p.obj.name for p in pieces if p.kind == "hair"], "hair of strands has a hidden mesh"
assert not figure.white_eyes(pieces)
face = figure.Face(arm, pieces)

body.calm_modifiers([p.obj for p in pieces])
assert set(face.faces) == set(glb.FACES)
body.capture(pieces, face.faces, face.put)
count = body.write(out, arm, pieces, tall=1.8, most=20_000, size=512)
wrong, facts = check.body(out)
print(facts, wrong)
assert not wrong, wrong
assert count == facts["triangles"] <= 21_000 and len(facts["faces"]) == 9 and facts["dyed"] >= 1
j, data = check.look(out)
assert {"Locks_Hair_Ribbons", "Hair_Under"} <= {m["name"] for m in j["meshes"]}, "strands become ribbons, with a cap under them"
head = next(m for m in j["meshes"] if m["name"] == "Head")
top = max(check.numbers(j, data, p["attributes"]["POSITION"])[:, 1].max() for p in head["primitives"])
assert abs(top - 1.8) < 0.02, top
if any(i.name.endswith(".webp") for i in bpy.data.images):
    assert len(j["images"]) >= 5 and any(m.get("alphaMode") == "MASK" for m in j["materials"]), "the pictures have to be in it, and hair has holes"

flat, rough = ([m["pbrMetallicRoughness"] for m in j["materials"] if m["name"].startswith(kind)] for kind in ("skin.", "top."))
flat, rough = flat[0], next(m for m in rough if m["roughnessFactor"] == 1)
assert np.allclose(flat["baseColorFactor"][:3], (0.5, 0.7, 0.9), atol=1e-3) and "baseColorTexture" in flat, "the color over a picture is lost"
assert abs(flat["roughnessFactor"] - 0.3) < 0.01 and "metallicRoughnessTexture" not in flat, flat
assert "metallicRoughnessTexture" in rough and rough["metallicFactor"] == 1 and flat["metallicFactor"] == 0, (rough, flat)
view = j["bufferViews"][j["images"][j["textures"][rough["metallicRoughnessTexture"]["index"]]["extensions"]["EXT_texture_webp"]["source"]]["bufferView"]]
with open(out + ".webp", "wb") as f:
    f.write(data[view["byteOffset"]:view["byteOffset"] + view["byteLength"]])
rows = body.pixels(bpy.data.images.load(os.path.abspath(out + ".webp")), 64).reshape(64, 64, -1)[:, :, :3].mean(1)
assert rows[4, 1] < 0.35 and rows[-4, 1] > 0.85 and rows[4, 2] < 0.1 and rows[-4, 2] > 0.9, rows[[4, -4]]

# One portrait. The strands are drawn with a material of their own, and it has to take the color of the hair
face.moods = {"calm": {}}
figure.portraits(arm, pieces, face, "aa3344", os.path.splitext(out)[0], 160)
assert os.listdir(os.path.splitext(out)[0]) == ["calm.png"]
drawn = body.shader_of(bpy.data.materials["Drawn Strands"]).inputs["Base Color"].default_value
assert np.allclose(drawn[:3], body.linear(body.hex_color("4a2f22")), atol=1e-3), drawn[:]

# Whoever has a trunk with nothing over it is refused. The game's bodies have none, so the clothes play the skin here
bare = body.Piece(next(p for p in pieces if p.dye).obj, "skin")
bare.calm = body.points(bare.obj)
try:
    body.write(out + ".bare", arm, [bare])
except SystemExit as e:
    print("refused:", e)
else:
    raise AssertionError("nobody may be undressed")

# A picture that isn't there: the bundle wouldn't be whole
lost = bpy.data.images.new("lost", 8, 8)
lost.source, lost.filepath = "FILE", os.path.join(os.path.dirname(os.path.abspath(out)), "nowhere", "sleeve.png")
body.upstream_node(body.shader_of(cloth).inputs["Roughness"]).image = lost
try:
    body.write(out + ".lost", arm, pieces, tall=1.8, most=20_000, size=512)
except SystemExit as e:
    assert "sleeve.png" in str(e) and "nowhere" not in str(e), e
    print("refused:", e)
else:
    raise AssertionError("a bundle without one of its pictures may not be written")
print("FREE FIGURE OK")

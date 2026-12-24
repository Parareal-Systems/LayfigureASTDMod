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
assert "Locks_Hair" in [m["name"] for m in j["meshes"]]
head = next(m for m in j["meshes"] if m["name"] == "Head")
top = max(check.numbers(j, data, p["attributes"]["POSITION"])[:, 1].max() for p in head["primitives"])
assert abs(top - 1.8) < 0.02, top
if any(i.name.endswith(".webp") for i in bpy.data.images):
    assert len(j["images"]) >= 5 and any(m.get("alphaMode") == "MASK" for m in j["materials"]), "the pictures have to be in it, and hair has holes"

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
print("FREE FIGURE OK")

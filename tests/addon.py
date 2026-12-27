"""Tries the installed add-on from the button to the .zip, with a free body. test.sh runs it.

    blender -b --python-exit-code 1 --python tests/addon.py -- BODY.glb GAME'S_FILES OUT_FOLDER
"""
import importlib
import json
import os
import shutil
import sys
import zipfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import free_body  # noqa: E402

source, game, out = [os.path.abspath(p) for p in sys.argv[sys.argv.index("--") + 1:]]
NAME = "bl_ext.user_default.people_exporter"
assert NAME in bpy.context.preferences.addons, "the add-on has to be installed and switched on"
body, bundle, check, job, ui = (importlib.import_module(f"{NAME}.{m}") for m in ("body", "bundle", "check", "job", "ui"))
shutil.rmtree(out, ignore_errors=True)
SECRET = "somebodys_own_folder"
os.makedirs(os.path.join(out, SECRET))

arm, meshes = free_body.load(source, body)
# As people leave their scenes: somewhere else, turned, in a pose, with other settings
arm.location, arm.rotation_mode, arm.rotation_euler = (2, 1, 0.3), "XYZ", (0, 0, 0.7)
arm.pose.bones["upperarm_l"].rotation_mode = "XYZ"
arm.pose.bones["upperarm_l"].rotation_euler = (0.4, 0.2, 0)
scene, box = bpy.context.scene, bpy.data.objects.new("box", bpy.data.meshes.new("box"))
box.data.from_pydata([(1, 0.5, 0), (3, 0.5, 0), (3, 0.5, 3), (1, 0.5, 3)], [], [(0, 1, 2, 3)])  # right in front of the face
scene.collection.objects.link(box)
scene.render.resolution_percentage, scene.render.film_transparent = 10, True
bpy.context.view_layer.objects.active = meshes["Clothes"]
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, SECRET, "scene.blend"))
bpy.context.view_layer.update()


def state():
    return ([(o.name, [round(v, 5) for row in o.matrix_world for v in row]) for o in sorted(bpy.data.objects, key=lambda o: o.name)],
            sorted(m.name for m in bpy.data.materials), sorted(b.name for b in arm.data.bones), tuple(arm.pose.bones["upperarm_l"].rotation_euler),
            [(k.name, k.value) for k in meshes["Head"].data.shape_keys.key_blocks], scene.render.engine, scene.render.resolution_percentage, bpy.data.filepath, len(scene.objects))


def export(**changed):
    for name, value in changed.items():
        setattr(settings, name, value)
    try:
        bpy.ops.people_exporter.export()
    except RuntimeError:                                 # that is how Blender hands on an error
        assert not ui.Work.good
    print("EXPORT", ui.Work.good, ui.Work.lines)
    assert ui.Work.now is None and not [f for f in os.listdir(bpy.app.tempdir) if f.startswith("people_exporter")], "nothing of the copy may stay"
    return ui.Work.good, " ".join(ui.Work.lines)


settings, file = scene.people_exporter, os.path.join(out, "people.zip")
bpy.context.preferences.addons[NAME].preferences.game = game
people = check.residents(game)
child = next(w for w, (age, _) in people.items() if age == "child")
grown = [w for w, (age, _) in people.items() if age == "adult"]
assert child not in [i[0] for i in ui.town()["items"]] and set(grown) <= {i[0] for i in ui.town()["items"]}
meshes["Clothes"].people_exporter.dye = True
before = state()

good, said = export(who=grown[0], file=file, own_hair=True, hair=(0.6, 0.2, 0.1), tall=1.7, triangles=20_000, pictures="512", maker="")
assert good, said
assert state() == before, "the scene has to stay as it was"
with zipfile.ZipFile(file) as z:
    names, everything = z.namelist(), b"".join(z.read(n) for n in z.namelist())
    card = json.loads(z.read("my_people/mod.json"))
    assert b'"Locks_Hair_Ribbons"' in z.read(f"my_people/people/{grown[0]}.glb"), "hair of strands has a hidden mesh"
assert sorted(names) == sorted(["my_people/mod.json", "my_people/_sources.json", f"my_people/people/{grown[0]}.glb", *(f"my_people/portraits/{grown[0]}/{m}.png" for m in check.MOODS)]), names
assert (card["id"], card["version"], card["license"], card["maker"]) == ("my_people", "1.0", "All rights reserved", "Somebody"), card
for private in (SECRET, "scene.blend", os.path.expanduser("~"), os.path.basename(os.path.expanduser("~")) + "/", bpy.app.tempdir):
    assert private.encode() not in everything, f"{private} is in the mod"

# A second person goes into the same file, and the first one stays
assert export(who=grown[1], portraits=False)[0]
card, inside, _ = bundle.inside(file)
assert inside == sorted(grown[:2]) and card["version"] == "1.1", (inside, card)

# What has to be refused leaves the file as it is
whole = open(file, "rb").read()
assert "is a child" in str(check.not_for(child, people))
paper = os.path.join(out, "job.json")
with open(paper, "w", encoding="utf-8") as f:
    json.dump({"who": child, "people": people, "figure": arm.name, "look": {}, "portraits": False, "file": file, "id": "my_people", "name": "x", "maker": "",
               "license": "x", "sources": [], "answer": os.path.join(out, "answer.json")}, f)
job.main(paper)
with open(os.path.join(out, "answer.json"), encoding="utf-8") as f:
    assert "is a child" in json.load(f)["wrong"][0]
for name, kind in (("Clothes", "skin"), ("Body", "NONE"), ("Head", "NONE")):    # the game's bodies have no skin under the clothes, so the clothes play it
    meshes[name].people_exporter.kind = kind
good, said = export()
assert not good and "Everybody in the game is dressed" in said, said
for name in ("Clothes", "Body", "Head"):
    meshes[name].people_exporter.kind = "AUTO"
good, said = export(id="other_people")
assert not good and "is another mod" in said, said
good, said = export(id="Not Good")
assert not good and "can't be used" in said, said
settings.id = ""
painted, shader = bpy.data.images.new("painted", 8, 8), body.shader_of(meshes["Clothes"].data.materials[0])
painted.pixels[0] = 0.5
node = shader.id_data.nodes.new("ShaderNodeTexImage")
node.image = painted
good, said = export()
assert not good and "aren't saved" in said and "painted" in said, said
shader.id_data.nodes.remove(node)
foreign = os.path.join(out, "holiday.zip")
with zipfile.ZipFile(foreign, "w") as z:
    z.writestr("beach.txt", "sun")
good, said = export(file=foreign)
assert not good and "it is no mod" in said and zipfile.ZipFile(foreign).namelist() == ["beach.txt"], said
os.makedirs(os.path.join(out, "repo", ".git"))
open(os.path.join(out, "repo", ".git", "HEAD"), "w").close()
good, said = export(file=os.path.join(out, "repo", "people.zip"))
assert not good and "inside the repository" in said, said
arm.rotation_euler = (1.5, 0, 0)
good, said = export(file=file)
assert not good and "lies or leans" in said, said
assert open(file, "rb").read() == whole, "a refused export may not change the file"
print("ADD-ON OK")

"""Makes one person, from a figure that is dressed and in the scene. convert.py and the add-on both end up here."""
import json
import os
import shutil
import tempfile
import traceback

import bpy

from . import body, bundle, check, figure, link, sheets


def person(arm, who, look, color, mod, only=None):
    """Writes the body and the portraits of one person into the folder of a mod."""
    own = not link.loaded(arm)
    figure.stand(arm)
    if own:
        figure.adopt(arm, look)
    pieces = figure.pieces_of(arm, look)
    for p in pieces:                                     # Blender doesn't work out the shape of what is hidden
        p.obj.hide_viewport = False
        p.obj.hide_set(False)
    if figure.white_eyes(pieces):
        print("NOTE The middle of the eyes is white. Put the material of the iris on once more, and export again", flush=True)
    for line in figure.solid(pieces):
        print(f"NOTE {line}", flush=True)
    face = figure.Face(arm, pieces)
    if only != "portraits":
        print("STEP The body and its nine faces", flush=True)
        body.calm_modifiers([p.obj for p in pieces])
        bpy.context.view_layer.update()
        body.capture(pieces, face.faces, face.put)
        os.makedirs(os.path.join(mod, "people"), exist_ok=True)
        path = os.path.join(mod, "people", who + ".glb")
        body.write(path + ".new", arm, pieces, look.get("tall"), look.get("triangles", 48_000), look.get("pictures", 1024))
        os.replace(path + ".new", path)                  # the game may be reading the folder
    if only != "body":
        folder = os.path.join(mod, "portraits", who)
        shutil.rmtree(folder, ignore_errors=True)        # a mood that isn't made any more must not stay behind
        figure.portraits(arm, pieces, face, color, folder, look.get("portrait", 320))


def main(path):
    """In the second Blender, which has a copy of the scene open. What came of it goes into a file for the first one."""
    with open(path, encoding="utf-8") as f:
        job = json.load(f)
    done = {"wrong": [], "file": job["file"]}
    try:
        bundle.no_repository(os.path.dirname(os.path.abspath(job["file"])))
        people = {who: tuple(what) for who, what in job["people"].items()}
        who = job["who"]
        if why := check.not_for(who, people):
            raise SystemExit(why)
        arm = bpy.data.objects.get(job["figure"])
        if not figure.usable(arm):
            raise SystemExit("The figure can't be read any more. Is the add-on that made it switched on in Blender's settings?")
        sheets.mend()
        store = link.loaded(arm)
        license = bundle.PRIVATE if store else job["license"]
        with tempfile.TemporaryDirectory(dir=os.path.dirname(path)) as mod:
            if os.path.exists(job["file"]):
                before, _, _ = bundle.inside(job["file"])
                if before["id"] != job["id"]:
                    raise SystemExit(f"{job['file']} is another mod, with the id {before['id']}. Take another name for the file")
                bundle.unpack(job["file"], mod)
                if before["license"] == bundle.PRIVATE:   # one figure of the store is enough
                    license = bundle.PRIVATE
            person(arm, who, job["look"], people[who][1], mod, None if job["portraits"] else "body")
            bundle.card(mod, job["name"], job["maker"], license, job["id"])
            bundle.note_sources(mod, who, job["sources"], "That of each product. Ask its maker before anything leaves your computers" if store else license)
            print("STEP Checking and packing", flush=True)
            done["wrong"] = check.folder(mod, people)
            if not done["wrong"]:
                done["inside"] = [n for n in bundle.pack(mod, job["file"]) if n.startswith("people/")]
                done["bytes"] = os.path.getsize(job["file"])
    except SystemExit as e:
        done["wrong"].append(str(e))
    except Exception as e:  # noqa: BLE001 - whatever it is, whoever waits in the other Blender has to hear of it
        traceback.print_exc()
        done["wrong"].append(f"{type(e).__name__}: {e}")
    with open(job["answer"] + ".new", "w", encoding="utf-8") as f:
        json.dump(done, f)
    os.replace(job["answer"] + ".new", job["answer"])

"""Says whether a mod with people is one that And So They Did can show.

    python3 -m people_exporter.check MOD [--game FOLDER]

MOD is the folder or the .zip, such as mods/layfigure_people. It only reads names and numbers, and needs numpy. With the game's own
files (see README.md) it also knows who lives in the town and how old they are.
"""
import argparse
import glob
import json
import os
import re
import struct
import tempfile
import zipfile

import numpy as np

from . import bundle, glb

MOODS = ("calm", "happy", "tender", "sad", "angry", "worried", "startled", "put_off")
MANY = 50_000      # triangles: from here on the game says that it gets slow
ID = re.compile("[a-z][a-z0-9_]{2,39}")
SOURCE_FILES = (".duf", ".dsf", ".dse", ".dhdm")


def residents(game):
    """Everybody in the game's files, with their age and the color of their clothes."""
    people = {}
    for path in glob.glob(os.path.join(glob.escape(game), "**", "*.json"), recursive=True):
        if os.path.basename(os.path.dirname(path)) in ("households", "neighbors"):
            with open(path, encoding="utf-8-sig") as f:
                text = "\n".join(line for line in f.read().splitlines() if not line.lstrip().startswith("//"))
            people |= {p["id"]: (p["age"], p["color"].lstrip("#")) for p in json.loads(text).get("people", [])}
    if not people:
        raise SystemExit(f"{game}: there are no households in it. It has to be the folder with the game's own files, see README.md")
    return people


def not_for(who, people):
    """Why somebody can't have a body from here. Only grown-ups do: the figures are adults."""
    if who not in people:
        return f"nobody in the game has the id \"{who}\". There are: {', '.join(sorted(i for i, (age, _) in people.items() if age in ('adult', 'elder')))}"
    if people[who][0] not in ("adult", "elder"):
        return f"{who} is a {people[who][0]}, and these figures are adults. Children and teens keep the game's own body"
    return None


def look(path):
    """The list in words at the front of a .glb, and the numbers behind it."""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 20 or data[:4] != b"glTF" or data[16:20] != b"JSON":
        raise ValueError("this is no .glb file")
    size = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20:20 + size]), data[28 + size:]


def numbers(j, data, index):
    a = j["accessors"][index]
    kind, wide = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
    view = j["bufferViews"][a["bufferView"]]
    return np.frombuffer(data, kind, a["count"] * wide, view.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)


def change(j, data, index):
    """How far a face moves the point it moves most, in meters."""
    a = j["accessors"][index]
    if "sparse" not in a:
        return float(np.linalg.norm(numbers(j, data, index), axis=1).max()) if "bufferView" in a else 0.0
    view = j["bufferViews"][a["sparse"]["values"]["bufferView"]]
    kind, whole = ("<i2", 32767) if a["componentType"] == 5122 else ("<f4", 1)
    return float(np.linalg.norm(np.frombuffer(data, kind, a["sparse"]["count"] * 3, view["byteOffset"]).reshape(-1, 3) / whole, axis=1).max())


def body(path):
    """What is wrong with a body, and a few facts about it."""
    wrong = []
    j, data = look(path)
    nodes = j["nodes"]
    names = [n.get("name", "") for n in nodes]
    missing = [b for b in glb.BONES if b not in names]
    if missing:
        return [f"these bones are missing: {', '.join(missing)}"], {}
    if "Head" not in names:
        wrong.append("no mesh is called Head")
    if len(set(names)) < len(names):
        wrong.append("two parts have the same name")
    if any("compression" in e for e in j.get("extensionsRequired", [])):
        wrong.append("it is compressed")
    if any("uri" in part for part in j["buffers"] + j.get("images", [])):
        wrong.append("something belongs to it that isn't inside")

    where, how = {}, {}
    for b, bone in enumerate(glb.BONES):
        node = nodes[names.index(bone)]
        at, turn = np.array(node.get("translation", [0, 0, 0]), float), glb.matrix(node.get("rotation", [0, 0, 0, 1]))
        up = glb.BONES[glb.PARENT[b]] if glb.PARENT[b] >= 0 else None
        if up and names.index(bone) not in nodes[names.index(up)].get("children", []):
            return [f"{bone} doesn't hang on {up}"], {}
        where[bone], how[bone] = (where[up] + how[up] @ at, how[up] @ turn) if up else (at, turn)
    fits = glb.turns(where)
    crooked = [b for b in glb.BONES if np.abs(fits[b] - how[b]).max() > 0.002]
    if crooked:
        wrong.append(f"these bones are turned in a way that doesn't fit the game's motions: {', '.join(crooked)}")
    if np.linalg.norm(where["Root"]) > 1e-4:
        wrong.append("Root isn't at the origin")
    if where["upperarm_l"][0] < where["upperarm_r"][0] or where["ball_l"][2] < where["foot_l"][2]:
        wrong.append("it doesn't look along +Z")

    joints = j["skins"][0]["joints"]
    back = numbers(j, data, j["skins"][0]["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    for joint, one in zip(joints, back):
        bone = names[joint]
        if np.abs(one[:3, :3] - how[bone].T).max() > 0.002 or np.abs(one[:3, 3] + how[bone].T @ where[bone]).max() > 0.002:
            wrong.append(f"the skin isn't tied to {bone} where the bone is")
    low, high, triangles, faces = np.full(3, np.inf), np.full(3, -np.inf), 0, {}
    for mesh in j["meshes"]:
        for k, face in enumerate(mesh.get("extras", {}).get("targetNames", [])):
            far = max(change(j, data, part["targets"][k]["POSITION"]) for part in mesh["primitives"])
            faces[face] = max(faces.get(face, 0), round(far * 1000))
        for part in mesh["primitives"]:
            points = numbers(j, data, part["attributes"]["POSITION"])
            if not np.isfinite(points).all():
                wrong.append(f"{mesh['name']} has points that are nowhere")
            low, high = np.minimum(low, points.min(0)), np.maximum(high, points.max(0))
            triangles += j["accessors"][part["indices"]]["count"] // 3
    if not 1.2 < high[1] - low[1] < 2.4 or abs(low[1]) > 0.05:
        wrong.append(f"it goes from {low[1]:.2f} m to {high[1]:.2f} m: it has to stand on the floor and be as tall as a grown-up")
    if set(faces) - set(glb.FACES):
        wrong.append(f"the game knows no face called {', '.join(sorted(set(faces) - set(glb.FACES)))}")
    wrong += [f"the face \"{face}\" moves something by {far} mm" for face, far in faces.items() if not 1 <= far <= 80]
    if triangles > MANY:
        wrong.append(f"it has {triangles} triangles. Many like this make the game slow")
    return wrong, {"tall": round(float(high[1]), 2), "triangles": triangles, "faces": faces, "materials": len(j.get("materials", [])),
                   "dyed": sum(m["name"].startswith("top.") for m in j.get("materials", [])), "megabytes": round(os.path.getsize(path) / 1e6, 1)}


SLOTS = ("hair", "top", "bottom", "whole", "shoes", "extra")
TRUNK = ("pelvis", "spine_01", "spine_02")                # skin on these is under clothes, always, and so it is in no file


def closet(mod, name):
    """What is wrong with a closet, one line each."""
    wrong, home = [], os.path.join(mod, "closets")
    with open(os.path.join(home, name + ".json"), encoding="utf-8") as f:
        text = f.read()
    j = json.loads(text)
    files = set(re.findall(r'"([a-z0-9_]+/[a-z0-9_]+\.(?:glb|webp))"', text))
    wrong += [f"{file} is missing" for file in sorted(files) if not os.path.isfile(os.path.join(home, *file.split("/")))]
    wrong += [f"{file} belongs to nothing" for file in sorted(f"{name}/{f}" for f in os.listdir(os.path.join(home, name))) if file not in files]
    if not j["skins"]:
        wrong.append("there is no skin")
    by = {slot: [p for p in j["pieces"] if p["slot"] == slot] for slot in SLOTS}
    if sum(map(len, by.values())) != len(j["pieces"]):
        wrong.append("a piece has a slot that the game doesn't know")
    if not by["whole"] and not any(p.get("with") for p in by["top"]):
        wrong.append("nothing covers a whole person")
    sliders = {s["id"] + sign for s in j["sliders"] for sign in "+-"}
    for file in sorted(f for f in files if f.endswith(".glb")):
        if not os.path.isfile(os.path.join(home, *file.split("/"))):
            continue
        g, data = look(os.path.join(home, *file.split("/")))
        for mesh in g["meshes"]:
            for face in set(mesh["extras"]["targetNames"]) - sliders - set(glb.FACES):
                wrong.append(f"{file}: {mesh['name']} has a slider {face} that isn't in the list")
            for part in mesh["primitives"]:
                at = numbers(g, data, part["attributes"]["POSITION"])
                if not np.isfinite(at).all() or np.abs(at).max() > 3:
                    wrong.append(f"{file}: {mesh['name']} has points that are nowhere")
                if file == j["body"] and mesh["name"] in ("Head", "Body"):
                    bone = np.take_along_axis(numbers(g, data, part["attributes"]["JOINTS_0"]), numbers(g, data, part["attributes"]["WEIGHTS_0"]).argmax(1)[:, None], 1)[:, 0]
                    if bare := int(np.isin(bone, [glb.BONES.index(b) for b in TRUNK]).sum()):
                        wrong.append(f"{file}: {bare} points of the skin are on the trunk. They have to stay out")
    return wrong


def folder(mod, people=None):
    """Everything that is wrong with a mod, one line each."""
    wrong = []
    try:
        with open(os.path.join(mod, "mod.json"), encoding="utf-8") as f:
            card = json.load(f)
        if not ID.fullmatch(card["id"]):
            wrong.append(f"mod.json: the id \"{card['id']}\" can't be used")
        wrong += [f"mod.json: \"{field}\" is empty" for field in ("name", "version", "maker", "license") if not card[field].strip()]
        if card["format"] != 1:
            wrong.append("mod.json: \"format\" has to be 1")
    except (OSError, ValueError, KeyError) as e:
        wrong.append(f"mod.json: {type(e).__name__}: {e}")
    for path in sorted(glob.glob(os.path.join(glob.escape(mod), "**", "*"), recursive=True)):
        name = os.path.relpath(path, mod).replace(os.sep, "/")
        kind, _, rest = name.partition("/")
        if kind == "closets" and rest.endswith(".json"):
            wrong += [f"{name}: {w}" for w in closet(mod, rest[:-5])]
        if name.lower().endswith(SOURCE_FILES):
            wrong.append(f"{name}: a file of the store has no place in a mod")
        if kind not in ("people", "portraits") or not os.path.isfile(path):
            continue
        parts = os.path.splitext(rest)[0].split("/")
        if people and (why := not_for(parts[0], people)):
            wrong.append(f"{name}: {why}")
        if kind == "portraits" and len(parts) > 1 and parts[1] not in MOODS:
            wrong.append(f"{name}: there is no mood \"{parts[1]}\"")
        if kind == "people":
            try:
                problems, facts = body(path)
            except (ValueError, KeyError, IndexError) as e:
                problems, facts = [f"it is damaged ({type(e).__name__}: {e})"], {}
            wrong += [f"{name}: {p}" for p in problems]
            print(f"{name}: {', '.join(f'{k} {v}' for k, v in facts.items())}")
    return wrong


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("mod")
    ask.add_argument("--game", help="the folder with the game's own files")
    asked = ask.parse_args()
    people = residents(asked.game) if asked.game else None
    if zipfile.is_zipfile(asked.mod):
        with tempfile.TemporaryDirectory() as here:
            bundle.unpack(asked.mod, here)
            wrong = folder(here, people)
    else:
        wrong = folder(asked.mod, people)
    print("\n".join(wrong) or "Everything fits.")
    raise SystemExit(bool(wrong))


if __name__ == "__main__":
    main()

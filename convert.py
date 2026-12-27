"""Makes a mod for And So They Did from figures on your own computer, with Blender and the add-on Layfigure.

    blender -b --factory-startup --python convert.py -- cast.json [--who nora] [--only body or portraits] [--out FOLDER] [--zip FILE]

cast.json says who gets which figure: copy cast.example.json and change it. README.md explains it, and what may be done
with the result: it is for you, on your own computers, and not for passing on.
"""
import argparse
import json
import os
import subprocess
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from people_exporter import bundle, check, job, link, sheets  # noqa: E402


def full(path, base):
    path = os.path.expanduser(path)
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(base, path))


def settings(path, folders=("layfigure", "game", "mods")):
    with open(path, encoding="utf-8-sig") as f:
        cast = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    for name in folders:
        if name not in cast:
            raise SystemExit(f"{path}: \"{name}\" is missing. The example beside this file has all of them")
        cast[name] = full(cast[name], base)
    cast["libraries"] = [full(p, base) for p in cast["libraries"]]
    for folder in (*(cast[name] for name in folders if name != "mods"), *cast["libraries"]):
        if not os.path.isdir(folder):
            raise SystemExit(f"{path}: there is no folder {folder}")
    return cast


# -- the figure -------------------------------------------------------------------------------------------------------
def dress(cast, look):
    """Loads the figure with everything it wears."""
    sys.path.insert(0, cast["layfigure"])
    os.environ["LAYFIGURE_LIBRARY"] = os.pathsep.join(cast["libraries"])
    import layfigure
    layfigure.register()
    sheets.mend()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.layfigure.scan()
    bpy.ops.layfigure.load(path=look["figure"])
    arm = link.part("bl.common").figure_of(bpy.context.active_object)
    if arm is None or "hip" not in arm.data.bones or "l_upperarm" not in arm.data.bones:
        raise SystemExit(f"{look['figure']}: this is no figure of the ninth generation. Others have other bones")
    # Hair last: its cap has a surface called Head, like the skin, and a skin put on after it would paint over the cap
    for path in sorted(look.get("add", []), key=lambda p: "/hair/" in p.lower()):
        bpy.context.view_layer.objects.active = arm
        if bpy.ops.layfigure.load(path=path) != {"FINISHED"}:
            raise SystemExit(f"{path}: it can't be loaded")
    bpy.context.view_layer.objects.active = arm
    if arm.layfigure.rig_pending != arm.layfigure.rig_applied:
        link.part("bl.runtime").fit_rig(bpy.context, arm)  # the joints of the changed shape
    bpy.context.view_layer.update()
    library, lost = link.part("bl.common").get_library(), set()
    for path in [look["figure"], *look.get("add", [])]:  # Layfigure goes on without them, and doesn't say so
        for material in link.part("dson.scene").parse_scene(library, path).materials:
            lost |= {c["image"] for c in material.channels.values() if c.get("image") and not library.resolve(c["image"]) and not os.path.isfile(c["image"])}
    for picture in sorted(lost):
        print(f"NOTE {picture} isn't in your libraries, so it is missing in the mod too", flush=True)
    return arm


def one(cast, who, look, color, mod, only):
    job.person(dress(cast, look), who, look, color, mod, only)
    bundle.note_sources(mod, who, [look["figure"], *look.get("add", [])], "That of each product. Ask its maker before anything leaves your computers")


def main():
    ask = argparse.ArgumentParser(prog="convert.py")
    ask.add_argument("cast")
    ask.add_argument("--who", action="append", help="only this person; can be there more than once")
    ask.add_argument("--only", choices=["body", "portraits"])
    ask.add_argument("--out", help="another folder for the mod than the one in cast.json")
    ask.add_argument("--zip", help="also packs all of the mod into this file, for another computer of yours")
    ask.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    asked = ask.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    cast = settings(asked.cast)
    mods = os.path.abspath(asked.out) if asked.out else cast["mods"]
    bundle.no_repository(mods)
    if asked.zip:
        bundle.no_repository(os.path.dirname(os.path.abspath(asked.zip)))
    mod, people = os.path.join(mods, bundle.ID), check.residents(cast["game"])
    everybody = cast["people"].get("*", {})
    wanted = asked.who or [w for w in cast["people"] if w != "*"]
    for who in wanted:
        if who not in cast["people"]:
            raise SystemExit(f"{asked.cast} says nothing about {who}")
        if why := check.not_for(who, people):
            raise SystemExit(why)
    if asked.one:
        for who in wanted:
            mine = cast["people"][who]
            one(cast, who, everybody | mine | {"add": everybody.get("add", []) + mine.get("add", [])}, people[who][1], mod, asked.only)
        return
    bundle.card(mod, maker=cast.get("maker", ""))
    failed = []
    for who in wanted:                                   # each in a Blender of their own: figures are large
        print(f"== {who}", flush=True)
        more = ["--only", asked.only] if asked.only else []
        done = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.abspath(__file__), "--",
                               os.path.abspath(asked.cast), "--one", "--who", who, "--out", mods, *more], check=False)
        if done.returncode:
            failed.append(who)
    wrong = [f"{who} didn't work out: see above" for who in failed] + check.folder(mod, people)
    if asked.zip and not wrong:
        bundle.pack(mod, asked.zip)
    print("\n".join(wrong) or f"Everything fits. The mod is in {mod}" + (f" and {asked.zip}" if asked.zip else ""))
    raise SystemExit(bool(wrong))


if __name__ == "__main__":
    main()

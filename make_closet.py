"""Makes a closet for And So They Did from your library: a body with sliders, and skins, eyes, hair and clothes for it.

    blender -b --factory-startup --python-exit-code 1 --python make_closet.py -- closet.json [--out FOLDER] [--zip FILE] [--few]

With it, the game's page about people has a part where you shape and dress them. Copy closet.example.json and change it.
README.md explains it, and what may be done with the result: it is for you, on your own computers, and not for passing on.
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import convert  # noqa: E402
from people_exporter import bundle, check, closet, store  # noqa: E402

ID, NAME = "layfigure_closet", "Layfigure Closet"
FEW = {"people": 3, "heads": 2, "bodies": 3, "sliders": 8, "hair": 2, "clothes": 7, "skins": 2, "eyes": 2, "paints": 1}


def main():
    ask = argparse.ArgumentParser(prog="make_closet.py")
    ask.add_argument("recipe")
    ask.add_argument("--out", help="another folder for the mod than the one in the recipe")
    ask.add_argument("--zip", help="also packs the mod into this file, for another computer of yours")
    ask.add_argument("--few", action="store_true", help="only a few of each kind, to see quickly whether it works")
    asked = ask.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    recipe = convert.settings(asked.recipe, ("layfigure", "mods"))
    mods = os.path.abspath(asked.out) if asked.out else recipe["mods"]
    for folder in (mods, *([os.path.dirname(os.path.abspath(asked.zip))] if asked.zip else ())):
        bundle.no_repository(folder)
    if asked.few:
        recipe["most"] = recipe.get("most", {}) | FEW
    mod, started = os.path.join(mods, ID), time.time()
    used = [recipe["figure"], *recipe.get("add", [])]
    source = store.Store(convert.dress(recipe, {"figure": recipe["figure"], "add": recipe.get("add", [])}), recipe, lambda line: print(line, flush=True))
    os.makedirs(mod, exist_ok=True)
    made = closet.build(source, "library", recipe.get("name") or "My library", mod, ID, source.most, lambda line: print(f"{time.time() - started:.0f}s {line}", flush=True))
    bundle.card(mod, name=NAME, maker=recipe.get("maker", ""), id=ID, about="A body with sliders, and skins, hair and clothes for it.")
    bundle.note_sources(mod, "library", used + sorted(source.used), "That of each product. Ask its maker before anything leaves your computers")
    wrong = check.closet(mod, "library")
    if asked.zip and not wrong:
        bundle.pack(mod, asked.zip)
    print("\n".join(wrong) or f"Everything fits: {len(made['sliders'])} sliders, {len(made['skins'])} skins, {len(made['eyes'])} eyes and {len(made['pieces'])} pieces. The mod is in {mod}")
    raise SystemExit(bool(wrong))


if __name__ == "__main__":
    main()

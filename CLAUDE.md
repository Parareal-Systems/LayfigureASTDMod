# Notes for working on this repo

Tools that make a mod for And So They Did (`../and-so-they-did`) from figures on the owner's computer, with the add-on Layfigure (`../Layfigure/Layfigure`): a Blender add-on in `people_exporter/`, and `convert.py` and `make_closet.py` for the command line. README.md explains them, and `TODO.md` has what is open.

## Rules

- **Nothing of the store goes in here,** raw or converted: no figures, bodies, pictures or renders. `.gitignore` stops the usual files. Results go to a folder outside of every repository.
- **Never look at a render, a portrait or a body made from the store's content,** and never open the store's website with a tool. Numbers are fine: sizes, counts, how far a face moves, whether a picture is blank. The owner looks.
- **To see something yourself,** run `./test.sh`, put `~/.cache/people_exporter_test/addon/people.zip` into a folder, and take a picture of the game with it: `tools/dev.sh shot /tmp/a.png --mods=FOLDER --cast=nora,sam --faces` in the game's repository. The portraits in that `.zip` are of a free body, too.
- **Adults only, and always dressed.** `check.not_for` and `body.write` refuse the rest, and for a closet `closet.too_young`, `Tailor._grown`, `Tailor.outfits` and `check.closet`. Don't weaken any of them.
- **A mod with a store figure in it keeps the license `bundle.PRIVATE`,** also when others are added. No path of this computer goes into a mod: `tests/addon.py` looks for that.
- No "DAZ" or "Genesis" in the mod's name. Don't promise that converting is allowed: that isn't settled.
- **This repository is public** since December 24, 2026, by the owner's word. Nothing private goes in: no paths of a computer, no names of products somebody owns, no plans for the game. Its settings are in `../pulumi-github/repositories.yaml`.
- US English, plain words, short sentences.

## Checks

```
./test.sh
blender -b --factory-startup --python tests/gaps.py -- BODY.glb
python3 -m people_exporter.check MOD --game ../and-so-they-did/content
```

- `test.sh` takes about 15 seconds. It doesn't need Layfigure, so **convert one store figure as well** after a change, and compare its numbers: triangles, materials, how far the faces move, and that its hair is among the meshes.
- **The closet with free bodies:** `MAKEHUMAN=FOLDER ./test.sh` tries it, too, with a few pieces. `tests/free_closet.py` alone makes the whole one, and with the word `game` at the end one with more sliders and none that are only a test. The folder has `shapes` and `assets`, as the README of `tools/people` in the game's repository says. The whole one takes about a minute, and one may look at it.
- **The closet of the store:** `make_closet.py -- closet.json --few`, and look at its numbers only.
- **The pipeline** (`.github/workflows/extension.yml`) only builds the add-on, installs it in an empty Blender and loads it. When `version` in `people_exporter/blender_manifest.toml` is a new one on `main`, it publishes the `.zip` as a release. It can't run `test.sh`: the game's bodies aren't public.
- `gaps.py` counts where one looks into the clothes from inside. The game's own bodies have about 0.15 %.
- On this computer, pin Blender to the efficiency cores (`taskset -c 16-27`), and run no more than two at once.

## Things that are easy to get wrong

- **Blender 5.3 shows the first change of a new shape key only with the next one.** `figure.Face` touches all keys once, or every face has the one before it on top.
- **The skin of a closet has no trunk in its model, and none in its pictures** (`Piece.shown`). The library's own small pictures of skins aren't used: they show more than a face.
- **Never change the scene in `ui.py`.** All of that happens in the second Blender.
- **Hair of strands** is a hidden mesh without faces, and curves beside it that show it, with a material from a modifier. `figure.strands` finds them, and `hair.py` makes ribbons of them, with a cap under all hair.
- **What Blender works out lives only as long as somebody holds it:** keep `evaluated_geometry()` in a variable while its parts are used.
- **`sheets.py` changes Layfigure's functions while Blender runs,** and none of its files. It leaves a Layfigure alone that does it right by itself.

What the game asks of a body is in its `docs/modding/models.md`, `Figure.Missing` in `game/src/Figure.cs` and `Content.LookAt` in `core/src/ModContent.cs`. When its bones or its motions change, `bones.json` has to follow.

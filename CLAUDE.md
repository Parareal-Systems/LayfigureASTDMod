# Notes for working on this repo

Tools that make a mod for And So They Did (`../and-so-they-did`) from figures on the owner's computer, with the add-on Layfigure (`../Layfigure/Layfigure`). README.md explains them.

## Rules

- **Nothing of the store goes in here,** raw or converted: no figures, bodies, pictures or renders. `.gitignore` stops the usual files. Results go to a folder outside of every repository.
- **Never look at a render, a portrait or a body made from the store's content,** and never open the store's website with a tool. Numbers are fine: sizes, counts, how far a face moves, whether a picture is blank. The owner looks.
- **To see something yourself,** send a free body through `tests/free_figure.py`, put it into a mod, and take a picture of the game: `tools/dev.sh shot /tmp/a.png --mods=FOLDER --cast=nora,sam --faces` in the game's repository.
- **Adults only, and always dressed.** `check.not_for` and `body.write` refuse the rest. Don't weaken either.
- No "DAZ" or "Genesis" in the mod's name. Don't promise that converting is allowed: that isn't settled.
- Nothing about the game goes into a public repository. This one is local until the owner says otherwise.
- US English, plain words, short sentences.

## Checks

```
blender -b --factory-startup --python-exit-code 1 --python tests/free_figure.py -- ../and-so-they-did/game/people/nora.glb OUT.glb
python3 check.py FOLDER_OF_A_MOD --game ../and-so-they-did/content
```

What the game asks of a body is in its `docs/modding/models.md`, `Figure.Missing` in `game/src/Figure.cs` and `Content.LookAt` in `core/src/ModContent.cs`. When its bones or its motions change, `bones.json` has to follow.

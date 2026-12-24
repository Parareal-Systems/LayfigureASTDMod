# Layfigure People, a mod for And So They Did

Gives people of the town other bodies, faces and portraits, made from figures on your own computer. This folder has only the tools and these instructions. The mod itself is made on your computer, and stays there.

It needs [Blender](https://www.blender.org) 5.3 or later, the add-on Layfigure, and figures of the ninth generation that you own, unpacked in a library that Layfigure can read. The free starter content is enough to begin with.

## Before you begin

- **Not settled: may you do this with content you have bought?** The licenses of the store were written for pictures and films, and for games by whoever holds a special license. Whether a player may convert figures for a game they play alone isn't clear, and we don't promise it. Read the license of each product, and ask its maker or the store when in doubt.
- **Never pass on what comes out.** Not the mod, not one body out of it, and not on a page for mods either. It contains the work of the figures' makers. The tool refuses to write into a git repository for the same reason.
- **Keep it away from AI tools.** The store doesn't allow its content there, renders included.
- **Only grown-ups.** The figures are adults, so children and teens of the town keep the game's own body. The tool refuses anything else.
- **Everybody is dressed.** Skin under clothes isn't written at all, and a figure without a top and trousers or a skirt is refused.

## Making the mod

1. Get the game's own files: open **Mods** in the game, then the guides. Beside them the game writes a folder called `game`. The tool looks there for who lives in the town, and how old they are.
2. Copy `cast.example.json` to `cast.json`, and say in it where things are and who gets which figure.
3. Run it:

   ```
   blender -b --factory-startup --python convert.py -- cast.json
   ```

4. Go back to the game. **Layfigure People** is in the list of mods, and the people have their new bodies.

It takes one to two minutes for each person. `--who nora` does only one, `--only body` or `--only portraits` half of the work, and `--out FOLDER` writes somewhere else than into the game's folder.

### What is in cast.json

| Field | What it says |
| --- | --- |
| `layfigure` | The folder that has the add-on's folder `layfigure` in it |
| `libraries` | Your libraries. The first one wins when two have the same file |
| `game` | The folder `game` beside the guides |
| `mods` | The game's folder of mods. On Linux `~/.local/share/godot/app_userdata/And So They Did/mods`, on Windows `%APPDATA%\Godot\app_userdata\And So They Did\mods`, written out |
| `maker` | Your name, for the list of mods |
| `people` | Everybody who gets another body, by their id in the game. What is under `*` counts for all of them |

And for each person:

| Field | What it says | Without it |
| --- | --- | --- |
| `figure` | The figure, by its path in the library | It is needed |
| `add` | Everything else: eyes, mouth, lashes, brows, skin, hair, clothes, in the order they are put on. What is under `*` comes first | Nothing |
| `dye` | Pieces of clothing that take the person's own color in the game, by a part of their name | None |
| `hair_color`, `brow_color` | Such as `4a2f22`. The brows follow the hair | As the hair is |
| `hair` | Parts of names that mean hair | `hair` and `cap` |
| `tall` | In meters | As the figure is |
| `triangles` | About how many | 40000 |
| `pictures` | The width of the face's picture; the others have half | 1024 |
| `portrait` | The width of the portraits | 320 |

Paths can begin with `~`, or start at the folder of `cast.json`.

## When something looks wrong

- **Look at the portraits first,** in `layfigure_people/portraits`. When something is wrong there, it is wrong in the figure: try the same files in Blender with Layfigure.
- **"The picture stays blank":** the graphics card is out of memory. Close other programs that use it.
- **The game keeps the usual body:** the list of mods says why. `python3 check.py FOLDER_OF_THE_MOD` says it, too (it needs numpy).

## How it works

| File | What it does |
| --- | --- |
| `convert.py` | Reads `cast.json`, loads the figures through Layfigure, makes the portraits and the mod's card |
| `body.py` | Turns a dressed figure in Blender into a body for a game: nine faces as shapes, fewer triangles, few materials, small pictures. Brows and lashes are single hairs, so they are never thinned out |
| `glb.py` | Writes the `.glb`, with the bones the game's motions need |
| `bones.json` | Those bones, measured from the free library the motions are from (CC0) |
| `check.py` | Reads a finished mod and says what doesn't fit |
| `tests/free_figure.py` | Sends one of the game's own free bodies through `body.py`. It needs no figures of the store |
| `old/` | `make.py` and `render.py` as they were in the game's repository until December 23, 2026. Nothing uses them |

The motions are the game's own. A body only has to have the same bones, turned the same way at rest, and lying at its own joints.

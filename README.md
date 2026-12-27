# Layfigure People, a mod for And So They Did

Gives people of the town other bodies, faces and portraits, made from figures on your own computer. This folder has only the tools and these instructions. The mod itself is made on your computer.

**The game can't get this one from GitHub:** what is there to download is the add-on for Blender, and no mod. You make the mod with the tools below, and drop its `.zip` on the window of the game.

**Or make people in the game itself:** [a closet](#a-closet-for-the-game) puts sliders, skins, eyes, hair and clothes from your library on the game's page about people. You shape and dress them there.

For one finished person there are two ways, and both make the same:

- **The add-on for Blender:** dress a figure, press a button, and get one `.zip` that the game reads on any computer.
- **`convert.py`:** a list says who gets which figure, and all of them are made in one go.

It needs [Blender](https://www.blender.org) 5.3 or later. For figures of the ninth generation it also needs the add-on Layfigure and a library that Layfigure can read. The free starter content is enough to begin with. A body of your own with the game's bones works without either.

## Before you begin

- **Not settled: may you do this with content you have bought?** The licenses of the store were written for pictures and films, and for games by whoever holds a special license. Whether a player may convert figures for a game they play alone isn't clear, and we don't promise it. Read the license of each product, and ask its maker or the store when in doubt.
- **Never pass on what comes out of store figures.** Not the mod, not one body out of it, and not on a page for mods either. It contains the work of the figures' makers. The `.zip` is for your own other computers, and says so in its license. The tools refuse to write into a git repository for the same reason.
- **Keep it away from AI tools.** The store doesn't allow its content there, renders included.
- **Only grown-ups.** The figures are adults, so children and teens of the town keep the game's own body. The tools refuse anything else.
- **Everybody is dressed.** Skin under clothes isn't written at all, and a figure without a top and trousers or a skirt is refused.

## With the add-on

1. Get `people_exporter-VERSION.zip` from the [newest release](https://github.com/Parareal-Systems/LayfigureASTDMod/releases/latest). In Blender: **Edit > Preferences > Get Extensions**, then **Install from Disk** in the menu at the top right. `./build.sh` makes the same file in `dist/`.
2. In the game, open **Mods**, then the guides. The game writes a folder `modding/game` with its own files. The add-on finds it by itself, or you choose it in the add-on's preferences. It says who lives in the town, and how old they are.
3. Load a figure with Layfigure and dress it. In the sidebar of the 3D view (key N) is the tab **So They Did**.
4. Choose the person, and under **What They Wear** press the brush at the clothes that take the person's own color. What is hidden isn't exported.
5. Choose a file, and press **Export Person**. It takes about a minute, and you can go on working: a second Blender does it on a copy, so your scene stays as it is.

**On the other computer,** drop the `.zip` on the window of the game, or put it into the game's folder of mods. Nothing else is needed there: no Blender, no library, no add-on.

**More than one person:** export the next one into the same file. Whoever is in it already stays, a person who is exported again is replaced, and the mod gets a new version number.

The figure can stand anywhere, in any pose, and turned to any side. It has to stand upright. The face it has in the scene is its calm face, so leave smiles out.

**A body of your own,** such as `people/start.glb` from the game's guides, has to have the game's bones, and may have its nine faces as shape keys. Then the license is yours to choose, under **The Mod**.

## With convert.py

It isn't in the add-on's `.zip`: get this whole folder, with `git clone` or as **Source code** beside the release.

1. Get the game's own files: open **Mods** in the game, then the guides. Beside them the game writes a folder called `game`. The tool looks there for who lives in the town, and how old they are.
2. Copy `cast.example.json` to `cast.json`, and say in it where things are and who gets which figure.
3. Run it:

   ```
   blender -b --factory-startup --python convert.py -- cast.json
   ```

4. Go back to the game. **Layfigure People** is in the list of mods, and the people have their new bodies.

It takes one to two minutes for each person. `--who nora` does only one, `--only body` or `--only portraits` half of the work, `--out FOLDER` writes somewhere else than into the game's folder, and `--zip FILE` also packs everything into one file for another computer.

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
| `add` | Everything else: eyes, mouth, lashes, brows, skin, hair, clothes, in the order they are put on. What is under `*` comes first, and hair always last: a skin that is put on after it would paint over its cap. The base lashes need one of the materials for eyelashes, or they are solid | Nothing |
| `dye` | Pieces of clothing that take the person's own color in the game, by a part of their name | None |
| `hair_color`, `brow_color` | Such as `4a2f22`. The brows follow the hair | As the hair is |
| `hair` | Parts of names that mean hair | `hair` and `cap` |
| `tall` | In meters | As the figure is |
| `triangles` | About how many. A third of them is for hair of strands | 48000 |
| `pictures` | The width of the face's picture; the others have half | 1024 |
| `portrait` | The width of the portraits | 320 |

Paths can begin with `~`, or start at the folder of `cast.json`.

## A closet for the game

A closet is one body with sliders, and skins, eyes, hair and clothes that fit it. With it in the game, open **People of the town**, choose a grown-up, and press **Shape and dress**.

As with `convert.py`, get this whole folder: the add-on's `.zip` doesn't have it.

1. Copy `closet.example.json` to `closet.json`, and say in it where things are.
2. Try it with a few things first. That takes about a minute:

   ```
   blender -b --factory-startup --python-exit-code 1 --python make_closet.py -- closet.json --few
   ```

3. Run it again without `--few`. With the numbers of the example it takes some minutes. `--out FOLDER` and `--zip FILE` work as above.

| Field | What it says | Without it |
| --- | --- | --- |
| `layfigure`, `libraries`, `mods`, `maker` | As in `cast.json` | They are needed, but for `maker` |
| `name` | What the closet is called in the game | My library |
| `figure`, `add` | The figure, with its eyes, mouth, lashes and a material for them, brows and first skin, and without hair and clothes | They are needed |
| `start` | Sliders that are always on, by their names, such as `{"Base Feminine": 0.5}` | The figure as it is |
| `people` | Parts of names: only these characters become sliders | As many different ones as `most` allows |
| `clothes` | Beginnings of paths: only clothes from there | All that are made for the figure |
| `skip` | Words: whatever has one of them in its path or name stays out | Nothing more than the tool leaves out itself |
| `most` | How many of each kind: `people`, `heads`, `bodies`, `sliders`, `hair`, `clothes`, `skins`, `eyes`, and `paints` for each piece | As in the example |

- **Characters become three kinds of sliders:** all of somebody, only their body, and their head in parts. So a face can have the nose of one and the mouth of another.
- **Clothes follow the skin under them** when a slider moves it. They are put a few millimeters over the skin first, because clothes of different makers have to go over each other.
- **Skins** count when a preset paints all of the body. Make-up alone is left out.

**What a closet never has:**

- **Children.** Sliders that are about being young are left out by their names. The others are measured: a shape that is too small, or has too large a head for its body, is left out or only goes as far as a grown-up does. The game checks all sliders together once more.
- **Anybody undressed.** The skin of the trunk isn't in the model, and is painted over in the pictures. Each top says which trousers and skirts it goes with, and the game offers nothing else. What covers too little is left out.
- **High heels,** because people stand flat in the game.

Everything under [Before you begin](#before-you-begin) counts for a closet, too. It has many products in it, and is only for you.

## What is in the mod

Everything a person needs is inside, taken from your library while it is made: the shape with its nine faces, the hair, the clothes, and for each of them the picture, the color over it, the holes, the bumps, how rough it is, and where clothes have metal. The game never looks for your library. Pictures are made smaller, and one that is the same all over becomes a number.

- **A picture that Blender can't find** stops the export, and so does one that you painted on and haven't saved. The mod would lack them.
- **A picture that isn't in your library** is left out by Layfigure without a word. `convert.py` names those. The add-on can't, so look at the figure in Blender first.
- **Metal and the pores of skin** need a Layfigure that reads their pictures: a newer one than its release 0.1.0. An older one makes some clothes metal from top to bottom in Blender, and so in the portraits. In the body, such clothes have no metal.
- **Left out on purpose:** light that shines through skin, glow, and pores from a small picture that repeats.
- **The files of the library stay where they are.** None of them is in this folder or in the add-on, and the mod has only what was made from them.

## When something looks wrong

- **Look at the portraits first,** in `layfigure_people/portraits`. When something is wrong there, it is wrong in the figure: try the same files in Blender with Layfigure.
- **White eyes:** the material of the iris is missing. Put it on once more, and export again. In a scene that was made before the add-on was installed, do that for every figure: an older Layfigure puts the iris of the starter content in the wrong place, and the add-on mends that only for what is loaded after it.
- **"The picture stays blank":** the graphics card is out of memory. Close other programs that use it.
- **The game keeps the usual body:** the list of mods says why. `python3 -m people_exporter.check MOD` says it, too, for a folder or a `.zip` (it needs numpy).

## How it works

| File | What it does |
| --- | --- |
| `people_exporter/` | The add-on, and everything both ways share |
| `ui.py` | The panel, and the second Blender behind the button |
| `job.py` | Makes one person, from a figure that is dressed |
| `figure.py` | What belongs to a figure, its nine faces, its rest and its portraits |
| `sheets.py` | Puts the iris where the eye is, and the white of the eye behind it |
| `body.py` | Turns a dressed figure into a body for a game: nine faces as shapes, fewer triangles, few materials, small pictures. Brows and lashes are single hairs, so they are never thinned out |
| `hair.py` | Hair for a game: strands become ribbons with strands drawn on them, and a cap in the color of the hair lies under all of it, so that no skin shows between them |
| `glb.py`, `bones.json` | Writes the `.glb`, with the bones the game's motions need, measured from the free library the motions are from (CC0) |
| `bundle.py` | The mod's card, where everything is from, and the `.zip` |
| `check.py` | Reads a finished mod and says what doesn't fit |
| `link.py` | Finds Layfigure in this Blender |
| `convert.py` | Reads `cast.json`, and loads and dresses the figures through Layfigure |
| `make_closet.py` | Reads `closet.json`, and makes a closet |
| `closet.py` | Measures what sliders do, fits clothes over the body, and writes all of it. It asks a source for everything |
| `store.py` | The source that reads your library through Layfigure |
| `test.sh` | Builds the add-on and tries everything with one of the game's own free bodies, in a Blender with settings of its own |
| `old/` | `make.py` and `render.py` as they were in the game's repository until December 23, 2026. Nothing uses them |

The motions are the game's own. A body only has to have the same bones, turned the same way at rest, and lying at its own joints.

## License

The tools are free software under the GNU General Public License, version 3 or later: see `LICENSE`. That is about the tools. What you make with them has the license of what you put in.

"""The panel in Blender's sidebar, and the export behind its button.

The work is done by a second Blender on a copy of the scene. So Blender can be used in the meantime, and the scene stays
as it is: making a body turns the figure to the front, moves its face and gives it other materials.
"""
import atexit
import json
import os
import shutil
import subprocess
import tempfile

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty, StringProperty

from . import bundle, check, figure, link, sheets

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = [("AUTO", "By Its Name", "Eyes, brows, hair and caps are known by their names. Everything else is clothing"),
         ("wear", "Clothing", "Covers the body"), ("hair", "Hair", "Takes the color of the hair"),
         ("face", "Face", "Eyes, mouth, brows and lashes"), ("skin", "Skin", "The body itself. There is only one"), ("NONE", "Leave Out", "Isn't exported")]
KIND_WORDS = {k: words for k, words, _ in KINDS}


# -- who lives in the town --------------------------------------------------------------------------------------------
def games_files():
    """The folder that the game writes beside its guides, where Godot keeps what belongs to a game."""
    home = os.path.expanduser("~")
    for base in (os.environ.get("APPDATA", ""), os.environ.get("XDG_DATA_HOME", ""), os.path.join(home, ".local", "share"), os.path.join(home, "Library", "Application Support")):
        for godot in ("godot", "Godot"):
            path = os.path.join(base, godot, "app_userdata", "And So They Did", "modding", "game")
            if base and os.path.isdir(path):
                return path
    return ""


_town = {"folder": None, "people": {}, "items": [("NONE", "Nobody yet", "Choose the folder with the game's files")], "wrong": ""}


def town():
    """Read once for each folder. Blender needs the list of a menu to be kept."""
    addon = bpy.context.preferences.addons.get(__package__)
    folder = bpy.path.abspath(addon.preferences.game) if addon and addon.preferences.game else games_files()
    if folder != _town["folder"]:
        people, wrong = {}, "Set the folder with the game's files"
        if folder:
            try:
                people, wrong = check.residents(folder), ""
            except (SystemExit, OSError, ValueError, KeyError) as e:
                wrong = str(e)
        grown = sorted(who for who in people if not check.not_for(who, people))
        items = [(who, who.replace("_", " ").title(), f"{who}, {people[who][0]}", i) for i, who in enumerate(grown)]
        _town.update(folder=folder, people=people, wrong=wrong, items=items or [("NONE", "Nobody yet", "Choose the folder with the game's files", 0)])
    return _town


# -- settings ---------------------------------------------------------------------------------------------------------
class PeopleExporterPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    game: StringProperty(name="Game's Files", subtype="DIR_PATH",
                         description="The folder \"game\" that the game writes beside its guides: Mods, then the guides. Empty: look for it where the game puts it")

    def draw(self, context):
        self.layout.prop(self, "game")
        self.layout.label(text=town()["wrong"] or f"{len(_town['items'])} grown-ups live in {_town['folder']}")


class PeopleExporterPiece(bpy.types.PropertyGroup):
    kind: EnumProperty(name="Kind", items=KINDS, description="What this piece is")
    dye: BoolProperty(name="Takes the Person's Color", description="In the game, this piece of clothing has the person's own color")


class PeopleExporterSettings(bpy.types.PropertyGroup):
    who: EnumProperty(name="Person", description="Who in the town gets this body. Only grown-ups can", items=lambda self, context: town()["items"])
    tall: FloatProperty(name="Height", description="How tall they are in the game. 0: as tall as the figure", default=0, min=0, max=2.2, subtype="DISTANCE", unit="LENGTH")
    own_hair: BoolProperty(name="Hair Color", description="Give the hair and the brows another color")
    hair: FloatVectorProperty(name="Hair Color", subtype="COLOR_GAMMA", size=3, min=0, max=1, default=(0.29, 0.18, 0.13))
    own_brows: BoolProperty(name="Brow Color", description="Give the brows a color of their own. Otherwise they follow the hair")
    brows: FloatVectorProperty(name="Brow Color", subtype="COLOR_GAMMA", size=3, min=0, max=1, default=(0.22, 0.14, 0.1))
    portraits: BoolProperty(name="Portraits", description="Also take the eight pictures for the top left of the screen", default=True)
    triangles: IntProperty(name="Triangles", description="About how many the body has. The game's own people have 28,000, and above 50,000 it warns", default=40_000, min=5_000, max=49_000)
    pictures: EnumProperty(name="Textures", description="The width of the face's texture. The others have half", default="1024", items=[(s, s, "") for s in ("512", "1024", "2048")])
    name: StringProperty(name="Name", description="What the mod is called in the game's list", default="")
    id: StringProperty(name="Id", description="Small letters, digits and _. Two mods with the same id can't be used at once", default="")
    maker: StringProperty(name="Made By", description="Your name, or none. Whoever gets the file can read it", default="")
    license: StringProperty(name="License", description="What others may do with it, such as CC0 1.0 or All rights reserved", default="All rights reserved")
    file: StringProperty(name="File", subtype="FILE_PATH", description="The .zip. If it is there already, this person is added to the others in it", default="")


def hex_of(color):
    return "".join(f"{round(c * 255):02x}" for c in color)


def shown_name(settings, store):
    return settings.name.strip() or (bundle.NAME if store else "My People")


def shown_id(settings, store):
    return settings.id.strip() or (bundle.ID if store else "my_people")


def library_path(path):
    """Where a file is inside its library. What is before that is nobody's business."""
    return path if path.startswith("/") and not os.path.exists(path) else os.path.basename(path)


def job_of(context, arm):
    """Everything the second Blender has to know."""
    settings, store, home = context.scene.people_exporter, link.loaded(arm), town()
    if home["wrong"]:
        raise SystemExit(home["wrong"] + ", in the add-on's preferences")
    if why := check.not_for(settings.who, home["people"]):
        raise SystemExit(why)
    if not settings.file.strip():
        raise SystemExit("Choose a file for the mod")
    file = os.path.abspath(bpy.path.abspath(settings.file.strip()))
    file = file if file.lower().endswith(".zip") else file + ".zip"
    bundle.no_repository(os.path.dirname(file))
    if not check.ID.fullmatch(shown_id(settings, store)):
        raise SystemExit(f"The id \"{shown_id(settings, store)}\" can't be used. Take three or more small letters, digits and _")
    pieces = {o.name: {"kind": None if o.people_exporter.kind == "AUTO" else o.people_exporter.kind, "dye": o.people_exporter.dye}
              for o in figure.parts(arm) if o.people_exporter.kind != "NONE"}
    materials = {m for n in pieces for m in bpy.data.objects[n].data.materials if m and m.node_tree}
    if painted := sorted({n.image.name for m in materials for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image and n.image.is_dirty}):
        raise SystemExit(f"These pictures have changes that aren't saved, and the bundle would miss them: {', '.join(painted)}. Save them in the Image Editor first")
    look = {"pieces": pieces, "triangles": settings.triangles, "pictures": int(settings.pictures)}
    look |= {"tall": settings.tall} if settings.tall > 0 else {}
    look |= {"hair_color": hex_of(settings.hair)} if settings.own_hair else {}
    look |= {"brow_color": hex_of(settings.brows)} if settings.own_brows else {}
    sources = [library_path(arm.layfigure.figure_path)] if store else []
    sources += [library_path(bpy.data.objects[n].layfigure_mesh.figure_path) for n in pieces] if store else [n for n in pieces]
    return {"who": settings.who, "people": home["people"], "figure": arm.name, "look": look, "portraits": settings.portraits, "file": file,
            "id": shown_id(settings, store), "name": shown_name(settings, store), "maker": settings.maker, "license": settings.license,
            "sources": list(dict.fromkeys(sources))}


# -- the export -------------------------------------------------------------------------------------------------------
class Work:
    """The second Blender. Only one at a time: it needs the graphics card and much memory."""
    now = None
    lines, good = [], True                               # what came of the last one, for the panel

    def __init__(self, job):
        self.folder = tempfile.mkdtemp(prefix="people_exporter_", dir=bpy.app.tempdir)
        self.answer, self.log, self.step, self.stopped = os.path.join(self.folder, "answer.json"), os.path.join(self.folder, "log.txt"), "Copying the scene", False
        try:
            scene, paper = os.path.join(self.folder, "scene.blend"), os.path.join(self.folder, "job.json")
            bpy.ops.wm.save_as_mainfile(filepath=scene, copy=True)
            with open(paper, "w", encoding="utf-8") as f:
                json.dump(job | {"answer": self.answer}, f)
            start = f"import sys, importlib; sys.dont_write_bytecode = True; sys.path.insert(0, {os.path.dirname(HERE)!r}); importlib.import_module({os.path.basename(HERE) + '.job'!r}).main({paper!r})"
            with open(self.log, "w", encoding="utf-8") as out:
                self.process = subprocess.Popen([bpy.app.binary_path, "-b", scene, "--python-expr", start], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except BaseException:
            shutil.rmtree(self.folder, ignore_errors=True)
            raise
        Work.now, Work.lines, Work.good = self, [], True

    def said(self):
        try:
            with open(self.log, encoding="utf-8", errors="replace") as f:
                return f.read().splitlines()
        except OSError:
            return []

    def running(self):
        steps = [line[5:] for line in self.said() if line.startswith("STEP ")]
        self.step = steps[-1] if steps else self.step
        return self.process.poll() is None

    def finish(self):
        """What came of it, and nothing of the copy stays."""
        said = self.said()
        notes = [line[5:] for line in said if line.startswith("NOTE ")]
        try:
            with open(self.answer, encoding="utf-8") as f:
                done = json.load(f)
        except (OSError, ValueError):
            done = {"wrong": ["Stopped" if self.stopped else "The second Blender ended without an answer. " + " / ".join(line for line in said[-4:] if line.strip())]}
        Work.good = not done["wrong"]
        if Work.good:
            who = ", ".join(n[7:-4] for n in done["inside"])
            Work.lines = [f"Done: {done['file']}", f"{done['bytes'] / 1e6:.1f} MB, with {who}", *notes]
        else:
            Work.lines = [*done["wrong"], *notes]
        self.close()

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        shutil.rmtree(self.folder, ignore_errors=True)
        Work.now = None


@atexit.register
def _stop():
    if Work.now:
        Work.now.close()


class PEOPLE_EXPORTER_OT_export(bpy.types.Operator):
    bl_idname = "people_exporter.export"
    bl_label = "Export Person"
    bl_description = "Write this figure into the mod, as the body and the portraits of the person. Takes one to three minutes, and Blender can be used meanwhile"

    @classmethod
    def poll(cls, context):
        return Work.now is None and figure.of(context.object) is not None

    def execute(self, context):
        try:
            Work(job_of(context, figure.of(context.object)))
        except SystemExit as e:
            Work.lines, Work.good = [str(e)], False
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        except (OSError, RuntimeError) as e:
            Work.lines, Work.good = [f"The scene can't be copied: {e}"], False
            self.report({"ERROR"}, Work.lines[0])
            return {"CANCELLED"}
        if bpy.app.background:                           # from a script there is nobody to wait for
            Work.now.process.wait()
            return self.end()
        self.timer = context.window_manager.event_timer_add(0.5, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
        if Work.now and Work.now.running():
            return {"PASS_THROUGH"}
        context.window_manager.event_timer_remove(self.timer)
        return self.end()

    def end(self):
        if Work.now:
            Work.now.finish()
        self.report({"INFO"} if Work.good else {"ERROR"}, Work.lines[0] if Work.lines else "Stopped")
        return {"FINISHED"} if Work.good else {"CANCELLED"}


class PEOPLE_EXPORTER_OT_stop(bpy.types.Operator):
    bl_idname = "people_exporter.stop"
    bl_label = "Stop"
    bl_description = "Stop the export. A mod that was there before stays as it was"

    def execute(self, context):
        if Work.now:
            Work.now.stopped = True
            Work.now.process.kill()
        return {"FINISHED"}


# -- the panel --------------------------------------------------------------------------------------------------------
def wrapped(layout, text, width, icon="NONE"):
    """Blender's labels don't wrap."""
    line = ""
    for word in text.split() + [None]:
        if line and (word is None or len(line) + len(word) + 1 > width):
            layout.label(text=line, icon=icon)
            line, icon = "", "BLANK1" if icon != "NONE" else "NONE"
        line = f"{line} {word}".strip() if word else ""


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "So They Did"


class PEOPLE_EXPORTER_PT_person(_Panel, bpy.types.Panel):
    bl_label = "Export a Person"

    def draw(self, context):
        sheets.mend()                                    # Layfigure may have been switched on after us
        layout, settings, arm = self.layout, context.scene.people_exporter, figure.of(context.object)
        layout.use_property_split, layout.use_property_decorate = True, False
        width = max(20, int(context.region.width / (7.5 * context.preferences.system.ui_scale)) - 6)
        if arm is None:
            wrapped(layout, "Click on a figure from Layfigure, or on a body with the game's bones.", width, "INFO")
            return
        store = link.loaded(arm)
        layout.label(text=arm.name, icon="ARMATURE_DATA")
        if town()["wrong"]:
            wrapped(layout, _town["wrong"], width, "ERROR")
            addon = context.preferences.addons.get(__package__)
            if addon:
                layout.prop(addon.preferences, "game")
        else:
            layout.prop(settings, "who")
        layout.prop(settings, "tall")
        for on, color in (("own_hair", "hair"), ("own_brows", "brows")):
            row = layout.row(heading=getattr(type(settings), "bl_rna").properties[on].name)
            row.prop(settings, on, text="")
            sub = row.row()
            sub.active = getattr(settings, on)
            sub.prop(settings, color, text="")
        layout.separator()
        layout.prop(settings, "file")
        if store:
            box = layout.box().column(align=True)
            wrapped(box, "Only for your own computers. The figure and its clothes are the work of their makers: don't pass the file on.", width, "ERROR")
        if Work.now:
            layout.label(text=Work.now.step, icon="SORTTIME")
            layout.operator("people_exporter.stop", icon="CANCEL")
        else:
            row = layout.row()
            row.scale_y = 1.4
            row.operator("people_exporter.export", icon="EXPORT")
        if Work.lines:
            box = layout.box().column(align=True)
            for i, line in enumerate(Work.lines):
                wrapped(box, line, width, ("CHECKMARK" if Work.good else "ERROR") if i == 0 else "BLANK1")


class PEOPLE_EXPORTER_PT_pieces(_Panel, bpy.types.Panel):
    bl_label = "What They Wear"
    bl_parent_id = "PEOPLE_EXPORTER_PT_person"

    @classmethod
    def poll(cls, context):
        return figure.of(context.object) is not None

    def draw(self, context):
        layout, arm = self.layout, figure.of(context.object)
        width = max(20, int(context.region.width / (7.5 * context.preferences.system.ui_scale)) - 6)
        wrapped(layout.column(align=True), "The brush: this piece takes the person's color in the game. What is hidden isn't exported.", width)
        for o in figure.parts(arm):
            mine, guess = o.people_exporter, figure.kind_of(o, arm)
            split = layout.split(factor=0.55, align=True)
            split.label(text=o.name)
            row = split.row(align=True)
            row.prop_menu_enum(mine, "kind", text=KIND_WORDS[guess if mine.kind == "AUTO" else mine.kind])
            sub = row.row(align=True)
            sub.enabled = (guess if mine.kind == "AUTO" else mine.kind) == "wear"
            sub.prop(mine, "dye", text="", icon="BRUSH_DATA")


class PEOPLE_EXPORTER_PT_mod(_Panel, bpy.types.Panel):
    bl_label = "The Mod"
    bl_parent_id = "PEOPLE_EXPORTER_PT_person"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return figure.of(context.object) is not None

    def draw(self, context):
        layout, settings = self.layout, context.scene.people_exporter
        store = link.loaded(figure.of(context.object))
        layout.use_property_split, layout.use_property_decorate = True, False
        layout.prop(settings, "name", placeholder=shown_name(settings, store))
        layout.prop(settings, "id", placeholder=shown_id(settings, store))
        layout.prop(settings, "maker", placeholder="Somebody")
        if not store:
            layout.prop(settings, "license")
        layout.separator()
        layout.prop(settings, "portraits")
        layout.prop(settings, "triangles")
        layout.prop(settings, "pictures")


CLASSES = (PeopleExporterPreferences, PeopleExporterPiece, PeopleExporterSettings, PEOPLE_EXPORTER_OT_export, PEOPLE_EXPORTER_OT_stop,
           PEOPLE_EXPORTER_PT_person, PEOPLE_EXPORTER_PT_pieces, PEOPLE_EXPORTER_PT_mod)


def _late():
    sheets.mend()


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.people_exporter = PointerProperty(type=PeopleExporterSettings)
    bpy.types.Object.people_exporter = PointerProperty(type=PeopleExporterPiece)
    sheets.mend()
    bpy.app.timers.register(_late, first_interval=1)     # Layfigure may come after us in the list


def unregister():
    if bpy.app.timers.is_registered(_late):
        bpy.app.timers.unregister(_late)
    if Work.now:
        Work.now.close()
    sheets.unmend()
    del bpy.types.Object.people_exporter
    del bpy.types.Scene.people_exporter
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)

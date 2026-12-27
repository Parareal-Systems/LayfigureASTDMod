"""What a closet is made of when it comes from your library: Layfigure loads it, and closet.py asks for it piece by piece.

There is far more in most libraries than one closet can hold, so the recipe says how many of each kind, and this takes them
from as many makers as it can. closet.example.json has the recipe, and README.md explains it.
"""
import re

import bpy

from . import body, closet, figure, link

MOST = {"people": 12, "heads": 10, "bodies": 14, "sliders": 60, "hair": 10, "clothes": 40, "skins": 12, "eyes": 12, "paints": 3}
# Of all the clothes: how many of each kind, so that every top finds its trousers
SHARE = {"top": 0.3, "bottom": 0.25, "whole": 0.15, "shoes": 0.15, "extra": 0.15}
# Sliders that change nothing a player could want to change: details finer than the model, one side alone, helpers for poses
# and for clothes, and the heads that people made after pictures of somebody real
SKIP = (r"\bHD\b|details?\b|asymmetry|strength|automatic|corrective|focal|cavity|realism|\bfix\b|\bfit\b|adjust|nipple|areola|genital|navel|\b(left|right)\b"
        r"|/photo\b|/morph loader|/general/misc|/tools\b|/eyelashes")
PART_OF_HAIR = r"(?i)(?<!and )\b(bun|bangs?|beard|mustache|moustache|clips?|pins?|extensions?|flyaways|bow)\b"
# Clothes that nobody goes to town in, and those of children
NOT_WORN = r"\bbras?\b|bralette|pant(y|ies)\b|thong|lingerie|underwear|undies|bikini|\bbriefs?\b|boxers?\b|garter|swim|\bnude\b|school"
HEAD, BODY = re.compile(r"(?i)[ _]*\bhead\b\s*$|_head\s*$"), re.compile(r"(?i)[ _]*\bbody\b\s*$|_body\s*$")


def spread(rows, many, of):
    """So many of them, one from each group after the other. of: what group a row is in."""
    groups = {}
    for row in rows:
        groups.setdefault(of(row), []).append(row)
    out, order = [], sorted(groups)
    while len(out) < many and any(groups.values()):
        for name in order:
            if groups[name] and len(out) < many:
                out.append(groups[name].pop(0))
    return out


class Store:
    follows = True                                       # a slider on clothes takes Layfigure long, and there are many of both

    def __init__(self, arm, recipe, say=print):
        self.arm, self.recipe, self.say, self.used, self.seen = arm, recipe, say, set(), set()
        self.most = MOST | recipe.get("most", {})
        self.runtime, self.match = link.part("bl.runtime"), link.part("bl.match")
        self.ui = bpy.context.window_manager.layfigure
        self.words = [w.lower() for w in recipe.get("skip", [])]
        labels = {}
        for m in arm.layfigure.morphs:
            if m.kind == "SHAPE":
                labels.setdefault(m.label.lower(), m.name)
        self.start = {}
        for label, value in recipe.get("start", {}).items():
            if label.lower() not in labels:
                raise SystemExit(f"\"start\": the figure has no slider called {label}")
            self.start[labels[label.lower()]] = value
        self.start |= {m.name: m.raw for m in arm.layfigure.morphs if m.raw and m.name not in self.start}
        self.skin = next(o for o in figure.parts(arm) if o.layfigure_mesh.role == "BASE")
        self.shape(None, 0)
        self.sliders = self._sliders()

    def _left_out(self, *texts):
        text = " ".join(texts).lower()
        return closet.too_young(*texts) or any(w in text for w in self.words)

    # -- sliders ----
    def _sliders(self):
        rows = [m for m in self.arm.layfigure.morphs if m.kind == "SHAPE" and not m.hidden and m.name not in self.start and m.vmin < m.vmax]
        young = [m for m in rows if closet.too_young(m.name, m.label, m.group)]
        rows = [m for m in rows if not self._left_out(m.name, m.label, m.group) and not re.search(SKIP, f"{m.group} {m.label}".lower(), re.I)]
        self.say(f"NOTE left out: {len(young)} sliders that are about being young")
        labels, only = {m.label.lower() for m in rows}, [w.lower() for w in self.recipe.get("people", [])]
        somebody = [m for m in rows if "/people" in m.group.lower()]
        heads, bodies = [m for m in somebody if HEAD.search(m.label)], [m for m in somebody if BODY.search(m.label) or "/full body" in m.group.lower() and not HEAD.search(m.label)]
        whole = [m for m in somebody if m not in heads and m not in bodies and (f"{m.label} head".lower() in labels or f"{m.label} body".lower() in labels)]
        others = [m for m in rows if m not in somebody]

        def chosen(some, many):
            if only:
                return [m for m in some if any(w in m.label.lower() for w in only)][:many]
            base = [m for m in some if re.match(r"(?i)base (feminine|masculine)\b", m.label)]
            return base + spread([m for m in some if m not in base], max(0, many - len(base)), lambda m: m.sex)
        taken, out = set(), []
        for some, people, parts in ((chosen(whole, self.most["people"]), True, False), (chosen(heads, self.most["heads"]), False, True), (chosen(bodies, self.most["bodies"]), False, False),
                                    (spread(others, self.most["sliders"], lambda m: m.group), False, False)):
            for m in some:
                name = closet.shown((HEAD if parts else BODY if m in bodies else re.compile("$^")).sub("", m.label).strip(" !"))
                one = closet.Slider(closet.id_of(m.name, taken), name, max(m.vmin, -1.0), min(m.vmax, 1.0), people, m.name, parts=parts)
                if m in bodies:
                    one.part, one.group = "body", "Somebody's body"
                out.append(one)
        return out

    def shape(self, slider, value):
        self.runtime.set_values(self.arm, self.start | ({slider.key: value} if slider else {}), replace=True)
        if self.arm.layfigure.rig_pending != self.arm.layfigure.rig_applied:
            self.runtime.fit_rig(bpy.context, self.arm)
        if slider is None and len(self.skin.data.shape_keys.key_blocks if self.skin.data.shape_keys else ()) > 80:
            self.runtime.clean_keys(self.arm)
        bpy.context.view_layer.update()

    @staticmethod
    def points(piece):
        return body.points(piece.obj)

    def joints(self):
        return body.joints_of(self.arm)

    # -- clothes ----
    def _rows(self, tab):
        """What the library has for this figure, without what the recipe leaves out."""
        bases = self.match.family_bases(self.ui)
        families = self.match.figure_families(self.ui, self.arm)
        kind = self.match._figure_gen(self.arm, families)
        rows = [r for r in self.ui.content if r.kind == "WEARABLE" and r.tab == tab and self.match.fits(r.path, families, kind, bases) == 2]
        rows = [r for r in rows if not re.search(NOT_WORN, r.path.replace("_", " "), re.I)]
        return [r for r in rows if not self._left_out(r.path) and "/anatomy/" not in r.path.lower() and "developer kit" not in r.path.lower()]

    @staticmethod
    def _maker(row):
        return "/".join(row.path.lower().split("/")[:6])

    def garments(self):
        named = self.recipe.get("clothes") or []
        rows = self._rows("CLOTHES")
        if named:
            rows = [r for r in rows if any(r.path.lower().startswith(n.lower()) for n in named)]
        kinds = {}
        for r in rows:
            name = closet.shown(r.name)
            slot = next((slot for slot, words in closet.SLOTS.items() if re.search(rf"(?i)\b({words})\b", name)), "extra")
            kinds.setdefault(slot, []).append(r)
        some = [r for slot, share in SHARE.items() for r in spread(kinds.get(slot, []), max(1, round(self.most["clothes"] * share)), self._maker)]
        # Whole hair first: a bun or a beard alone goes over other hair
        hair = spread(sorted(self._rows("HAIR"), key=lambda r: bool(re.search(PART_OF_HAIR, r.name.replace("_", " ")))), self.most["hair"], self._maker)
        self.say(f"CLOTHES {len(some)} of {len(rows)}, HAIR {len(hair)} of {len(self._rows('HAIR'))}")
        return [closet.Garment(closet.shown(r.name), hair=r in hair, picture=r.thumb, key=r.path) for r in hair + some]

    def wear(self, garment):
        self.shape(None, 0)
        self.before = {o.name for o in bpy.data.objects}
        bpy.context.view_layer.objects.active = self.arm
        try:
            if bpy.ops.layfigure.load(path=garment.key) != {"FINISHED"}:
                raise SystemExit("it can't be loaded")
        except RuntimeError as e:
            raise SystemExit(str(e).strip().splitlines()[-1][:160]) from None
        self.used.add(garment.key)
        out = []
        for o in figure.parts(self.arm):
            what = (o.layfigure_mesh.figure_path.lower(), o.layfigure_mesh.geometry_id)
            if o.name not in self.before and what not in self.seen and (garment.hair or not re.search(NOT_WORN, o.name.replace("_", " "), re.I)):  # an outfit and its shirt alone are two files with one shirt
                self.seen.add(what)
                out.append(o)
        return out

    def take_off(self):
        for o in [o for o in bpy.data.objects if o.name not in self.before]:
            bpy.data.objects.remove(o)
        bpy.data.orphans_purge(do_recursive=True)
        bpy.context.view_layer.update()

    # -- colors ----
    def paints(self, o, what, most):
        """Presets that paint all of a mesh. One that paints a part of it would depend on what was there before."""
        slots = {(m.get("layfigure_group") or m.name) for m in o.data.materials if m}
        rows = [self.ui.content[i] for i in sorted(self.match.materials_for(self.ui, o, self.arm))]
        rows = [r for r in rows if not self._left_out(r.path) and r.targets]
        if what == "eyes":
            rows = [r for r in rows if re.search(r"(?i)iris|eyes?\b", r.path)]
            whole = [r for r in rows if re.search(r"(?i)iris", r.path)] or rows
        else:
            whole = [r for r in rows if slots <= {line.partition("|")[2] for line in r.targets.split("\n")}]
        used = set()
        for r in spread(whole, most, self._maker):
            bpy.context.view_layer.objects.active = o
            try:
                done = bpy.ops.layfigure.load(path=r.path) == {"FINISHED"}
            except RuntimeError:
                done = False
            if not done:
                continue
            name = closet.shown(r.name)
            if what == "skin" and (name.lower() in used or re.fullmatch(r"(?i)[\d\s]*(skin|body|all|base|full)?[\d\s]*(mat)?", name)):
                name = closet.shown(r.folder.rsplit("/", 1)[-1]) + " " + name    # "01 Skin" says nothing without its folder
            used.add(name.lower())
            self.used.add(r.path)
            yield name, r.thumb

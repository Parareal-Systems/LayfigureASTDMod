"""Writes a closet: one body with sliders, and the skins, eyes, hair and clothes that fit it. The game makes people of it.

It is told what there is by a source: store.py has the figures that Layfigure loads, and tests/free_closet.py a free body.
A source has

    arm                          the figure at rest, with its skin, eyes, mouth, brows and lashes and nothing else
    sliders                      a list of Slider
    shape(slider, value)         moves one of them, or puts all back with None
    points(piece), joints()      where everything is now
    garments()                   what it can wear, as Garment
    wear(garment), take_off()    puts one on and gives its meshes, and takes it off again
    paints(object, what, most)   other materials for a mesh, as (name, picture), each of them on the mesh while its turn lasts
    follows                      True when clothes and hair go wherever the skin under them goes. Otherwise shape() moves them, too

The rules are those of body.py, for whatever players put together: the skin of the trunk is in no file, and only what covers
it is offered together. Sliders that make somebody younger than a grown-up are left out, by their names and by their numbers.
"""
import hashlib
import json
import os
import re
from dataclasses import dataclass, field

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import body, glb, hair

# The same words as in Closets.cs of the game, which refuses a closet with one of them
YOUNG = re.compile(r"young|child|\bkids?\b|teen|toddler|\bbaby|\bbabies|infant|preteen|adolescen|juvenile|\bminor\b|school ?(girl|boy)|\blolis?\b|\bshotas?\b|\bages?\b|\byears? old\b|\b\d+ ?(yo|yrs?|years?)\b", re.I)
SMALLEST, TALL = 1.5, (1.5, 2.0)                         # meters
HEAD_SHARE = 1.1                                         # a head this much larger for the body than at the start is a child's
HAIRY = 0.3                                              # hair that covers less of where it grows is only a bun or a beard
COVERS = 0.85                                            # so much of the trunk has to be under clothes, as in body.write
MOVES = 3e-4                                             # meters: a point that moves less stays where it is
# So far over the skin a piece lies at least, in meters: a shirt over trousers, and a jacket over a shirt
OVER = {"shoes": 0.002, "bottom": 0.004, "whole": 0.006, "top": 0.006, "extra": 0.009}
DEEP = 0.035                                             # skin that is so far over the cloth is meant to be under it
TRIANGLES = {"skin": 15_000, "eyes": 1_600, "mouth": 2_200, "brows": 2_400, "lashes": 1_800, "hair": 24_000, "top": 6_500, "bottom": 5_000, "whole": 10_000, "shoes": 3_500, "extra": 2_000}
SLOTS = {"top": r"shirt|top|blouse|sweater|hoodie|jacket|coat|cardigan|vest|tee|tank|polo|tunic|pullover|blazer|bra\b",
         "bottom": r"pants?|jeans|trousers|shorts?|skirt|leggings|chinos|slacks|kilt|bottoms?",
         "whole": r"dress|gown|jumpsuit|bodysuit|robe|overalls?|romper|catsuit|kimono|onesie|suit",
         "shoes": r"shoes?|boots?|sneakers?|sandals?|loafers?|heels?|slippers?|flats|pumps"}
WHERE = (("Brows", r"brows?"), ("Eyes", r"eyes?|eyelids?|lids?|iris"), ("Nose", r"nose|nostrils?|nasal"), ("Mouth", r"mouth|lips?|philtrum"),
         ("Jaw and cheeks", r"jaw|chin|cheeks?|cheekbones?"), ("Ears", r"ears?|earlobes?"), ("Neck", r"neck|throat"), ("Head", r"head|face|facial|forehead|temples?|skull|cranium"),
         ("Chest", r"chest|breasts?|bust|pecs?|pectorals?|torso|ribs?|ribcage|back"), ("Shoulders and arms", r"shoulders?|arms?|forearms?|hands?|fingers?|biceps|traps"),
         ("Waist and hips", r"waist|hips?|belly|stomach|abs|abdomen|glutes?|buttocks?|pelvis"), ("Legs", r"legs?|thighs?|calf|calves|shins?|knees?|feet|foot|toes?"))


@dataclass
class Slider:
    id: str
    name: str
    low: float
    high: float
    people: bool = False                                 # a whole face or body, to begin with
    key: object = None                                   # for the source
    part: str = ""                                       # found out by its numbers
    group: str = ""
    parts: bool = False                                  # somebody's head, to be taken apart: their nose, their mouth and so on


@dataclass
class Garment:
    name: str
    hair: bool = False
    slot: str = ""                                       # empty: by its name and by what it covers
    picture: str = ""                                    # a file
    key: object = None


@dataclass
class Worn:
    """One piece, after it was measured."""
    id: str
    name: str
    slot: str
    hidden: object                                       # the points of the skin with cloth over them
    inner: object                                        # and those that nobody can look at
    entry: dict = field(default_factory=dict)


def too_young(*words):
    return any(YOUNG.search(w.replace("_", " ")) for w in words if w)


def id_of(name, taken):
    """Small letters, digits and _, and not twice."""
    one = re.sub(r"[^a-z0-9]+", "_", re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower()).strip("_")[:50] or "piece"
    many, now = 2, one
    while now in taken:
        now, many = f"{one}_{many}", many + 1
    taken.add(now)
    return now


def shown(name):
    """The name of a file as players read it: without the kind of figure it is for."""
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name.replace("_", " "))
    name = re.sub(r"(?i)\b(for )?(genesis ?\d(\.\d)?( ?(fe)?male)?|g\d(\.\d)?[mf]?)\b|\bdforce\b|\bmats?\b|[!~]", " ", name)
    return re.sub(r"\s+", " ", name).strip(" -.") or "Piece"


def where(name, part):
    return next((group for group, words in WHERE if re.search(rf"(?i)\b({words})\b", name)), "Head" if part == "face" else "Whole body")


# -- the models -------------------------------------------------------------------------------------------------------
def to_gltf(at):
    """From Blender's directions to those of glTF. Where the floor is, and how tall somebody is, is up to the game."""
    at = np.asarray(at, float)
    return np.stack([at[..., 0], at[..., 2], -at[..., 1]], -1)


class Shapes(glb.Writer):
    """A model of a closet: no pictures and no bones to move, but what every slider does to it."""

    def __init__(self):
        self.json = {"asset": {"version": "2.0", "generator": "LayfigureASTDMod"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [],
                     "accessors": [], "bufferViews": [], "buffers": [{}], "images": [], "extras": {}, "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"]}
        self.bin, self.triangles, self.points, self.order = bytearray(), 0, 0, []

    def _change(self, change, least):
        """In whole numbers of 1/32767 m, and only for what moves."""
        at = np.flatnonzero(np.abs(change).max(1) > least)
        if len(at) == 0:
            return None
        values, few = np.round(change[at].clip(-1, 1) * 32767).astype("<i2"), len(change) < 65_536
        self.json["accessors"].append({
            "componentType": 5122, "normalized": True, "count": len(change), "type": "VEC3", "min": np.minimum(values.min(0), 0).tolist(), "max": np.maximum(values.max(0), 0).tolist(),
            "sparse": {"count": len(at), "indices": {"bufferView": self._view(at.astype("<u2" if few else "<u4").tobytes()), "componentType": 5123 if few else 5125},
                       "values": {"bufferView": self._view(values.tobytes())}}})
        return len(self.json["accessors"]) - 1

    def patch(self, name, points, corners, uvs, weights, surfaces, shifts, new=True, least=MOVES):
        """surfaces: a name and which triangles have it. shifts: how far something moves each point, by its name."""
        top = np.argsort(-weights, 1)[:, :4]
        share = np.take_along_axis(weights, top, 1)
        whole = np.floor(share / share.sum(1, keepdims=True) * 255).astype(int)
        whole[:, 0] += 255 - whole.sum(1)
        used = np.unique(corners)
        shifts = {k: v for k, v in shifts.items() if np.abs(v[used]).max() > least}
        primitives, first = [], self.points if new else self.first
        for material, mine in surfaces:
            if not mine.any():
                continue
            pairs, order = np.unique(np.concatenate([corners[mine].reshape(-1, 1), np.round(uvs[mine].reshape(-1, 2) * 65536)], 1).astype(np.int64), axis=0, return_inverse=True)
            v = pairs[:, 0]
            self.json["materials"].append({"name": material})
            targets = [self._change(change[v], least) for change in shifts.values()]
            nothing = None
            if None in targets:                          # every part has all of the names, and this one doesn't move
                self.json["accessors"].append({"componentType": 5122, "normalized": True, "count": len(v), "type": "VEC3", "min": [0, 0, 0], "max": [0, 0, 0]})
                nothing = len(self.json["accessors"]) - 1
            primitives.append({"attributes": {
                "POSITION": self._numbers(points[v].astype("<f4"), "VEC3", 5126, 34962, True), "TEXCOORD_0": self._numbers((pairs[:, 1:] / 65536).astype("<f4"), "VEC2", 5126, 34962),
                "JOINTS_0": self._numbers(np.where(whole[v] > 0, top[v], 0).astype("u1"), "VEC4", 5121, 34962), "WEIGHTS_0": self._numbers(whole[v].astype("u1"), "VEC4", 5121, 34962, normalized=True),
                "_POINT": self._numbers((v + first).astype("<f4"), "SCALAR", 5126, 34962)},
                "indices": self._numbers(order.reshape(-1).astype("<u4"), "SCALAR", 5125, 34963), "material": len(self.json["materials"]) - 1,
                "targets": [{"POSITION": nothing if t is None else t} for t in targets]})
            self.order.append(np.flatnonzero(mine))
            self.triangles += len(order.reshape(-1)) // 3
        if new:
            self.first, self.points = first, first + len(points)
        if primitives:
            for p in primitives:
                if not p["targets"]:
                    del p["targets"]
            self.json["meshes"].append({"name": name, "primitives": primitives, "extras": {"targetNames": list(shifts)}})
            self.json["nodes"].append({"name": name, "mesh": len(self.json["meshes"]) - 1})
            self.json["scenes"][0]["nodes"].append(len(self.json["nodes"]) - 1)


class Files:
    """Takes what body.take_material finds as files and numbers, instead of putting it into a .glb."""

    def __init__(self, folder, name):
        self.folder, self.name, self.found, self.kept = folder, name, {}, set()

    def file(self, data):
        name = hashlib.sha256(data).hexdigest()[:20] + ".webp"
        if name not in self.kept:
            with open(os.path.join(self.folder, self.name, name), "wb") as f:
                f.write(data)
            self.kept.add(name)
        return f"{self.name}/{name}"

    def material(self, name, color=(1, 1, 1), roughness=0.7, picture=None, bumps=None, holes=False, both_sides=True, shine=None, metal=0.0):
        seen = body.bright_to_seen(np.asarray(color, float)).clip(0, 1)
        self.found[name] = {"color": "#" + "".join(f"{round(c * 255):02x}" for c in seen), "rough": round(float(roughness), 3), "metal": round(float(metal), 3), "holes": bool(holes)} \
            | {k: self.file(v) for k, v in (("picture", picture), ("bumps", bumps), ("shine", shine)) if v}

    def of(self, piece, kind, size, tmp):
        """How all of the materials of a piece look now."""
        self.found = {}
        for material in piece.obj.data.materials:
            if material is None or body.seen_through(material):
                continue
            name = surface(kind, material)
            if name not in self.found:
                body.take_material(self, name, material, piece, size if name.lower() in ("skin.head", "skin.skin") or piece.kind == "hair" and not piece.made_for else size // 2, tmp)
        return self.found

    def small(self, path, tmp):
        """The little picture that lies beside a file of the library, for the page in the game."""
        import bpy
        if not path or not os.path.isfile(path):
            return {}
        image = bpy.data.images.load(path)
        try:
            return {"picture": self.file(body.webp(body.pixels(image, 96)[:, :3], None, 96, tmp))}
        except (SystemExit, RuntimeError):
            return {}
        finally:
            bpy.data.images.remove(image)


def surface(kind, material):
    name = material.get("layfigure_group") or re.sub(r"\.\d{3}$", "", material.name)
    return f"{kind}.{re.sub(r'[^A-Za-z0-9]+', '_', name)}"


def kind_of(piece):
    """What the game should know about a part of the face: brows take the color of the hair."""
    name = piece.obj.name.lower()
    return piece.kind if piece.kind != "face" else "brows" if "brow" in name else "lashes" if "lash" in name else "eyes" if "eyes" in name else "mouth"


# -- measuring --------------------------------------------------------------------------------------------------------
class Tailor:
    def __init__(self, source, name, folder, say=print, size=1024):
        import bpy
        from . import figure
        self.source, self.name, self.say, self.size, self.tmp = source, name, say, size, bpy.app.tempdir
        self.folder = os.path.join(folder, "closets")
        os.makedirs(os.path.join(self.folder, name), exist_ok=True)
        self.files, self.taken, self.worn = Files(self.folder, name), set(), []
        arm = source.arm
        figure.stand(arm)
        if figure.own_bones(arm):
            figure.adopt(arm, {})
        self.pieces = figure.pieces_of(arm, {})
        self.skin = self.pieces[0]
        if any(p.kind in ("wear", "hair") for p in self.pieces):
            raise SystemExit("The figure of a closet stands there without clothes and hair: those come from the lists")
        for p in self.pieces:
            p.obj.hide_viewport = False
            p.obj.hide_set(False)
            if kind_of(p) == "brows":
                p.tint = np.ones(3)                      # light and dark only: the game puts the color of the hair over it
        body.calm_modifiers([p.obj for p in self.pieces])
        face = figure.Face(arm, self.pieces)
        body.capture(self.pieces, face.faces, face.put)
        self.into = body.bones_above(arm)
        self.weight = {p: body.weights(p.obj, self.into) for p in self.pieces}
        self.main = self.weight[self.skin].argmax(1)
        self.joints = source.joints()
        self.above, self.neckline, self.trunk = body.trunk_of(self.skin, self.main, self.joints)
        self.sole = self.skin.calm[:, 2].min()
        self.eyes = np.concatenate([p.calm for p in self.pieces if kind_of(p) == "eyes"])
        self.surface = BVHTree.FromPolygons([Vector(c) for c in self.skin.calm], [f.vertices[:] for f in self.skin.obj.data.polygons])
        self.shifts, self.joint_shifts = {p: {} for p in self.pieces}, {}
        self.regions = self._regions()
        self.sliders = [made for s in source.sliders for made in self._slider(s)]
        source.shape(None, 0)

    # A head is large on a child
    def _head(self, at):
        head = at[self.main == glb.BONES.index("head"), 2]
        return (head.max() - head.min()) / (at[:, 2].max() - at[:, 2].min())

    def _grown(self, at):
        return bool(np.isfinite(at).all()) and at[:, 2].max() - at[:, 2].min() >= SMALLEST and self._head(at) <= self._head(self.skin.calm) * HEAD_SHARE

    def _measure(self, slider, pieces):
        """What a slider does at both ends, for one step of it."""
        out = {}
        for sign, end in (("+", slider.high), ("-", slider.low)):
            if not end:
                continue
            self.source.shape(slider, end)
            out[sign] = ({p: (self.source.points(p) - p.calm) / abs(end) for p in pieces}, {b: (at - self.joints[b]) / abs(end) for b, at in self.source.joints().items()}, abs(end))
        return out

    def _slider(self, s):
        if too_young(s.id, s.name):
            self.say(f"NOTE left out: {s.id}, which is about being young")
            return []
        found = self._measure(s, self.pieces)
        if not s.parts:
            return [s] if self._keep(s, found) else []
        out = []                                         # (the joints stay: a head taken apart is no larger one)
        for region, share in self.regions.items():
            one = Slider(f"{id_of(region, set())}_{s.id}", s.name, s.low, s.high, part="face", group=region)
            if self._keep(one, {sign: ({p: by[p] * share[p][:, None] for p in by}, {b: np.zeros(3) for b in joints}, far) for sign, (by, joints, far) in found.items()}):
                out.append(one)
        return out

    def _regions(self):
        """Which part of a face every point belongs to, in shares that are one together, so that nothing tears between a nose and a mouth."""
        at, eyes = self.skin.calm, [p for p in self.pieces if kind_of(p) == "eyes"]
        if not eyes or "smile" not in self.skin.moved:
            return {}
        balls = np.concatenate([p.calm for p in eyes])
        left, right = balls[balls[:, 0] > 0].mean(0), balls[balls[:, 0] < 0].mean(0)
        far = np.linalg.norm(self.skin.moved["smile"], axis=1)
        corner = [at[np.flatnonzero(side)[far[side].argmax()]] for side in (at[:, 0] > 0.005, at[:, 0] < -0.005)]
        mouth, eye, wide = (corner[0] + corner[1]) / 2, (left + right) / 2, left[0] - right[0]
        middle = np.abs(at[:, 0]) < 0.01
        nose = at[middle & (at[:, 2] > mouth[2]) & (at[:, 2] < eye[2])]
        tip = nose[nose[:, 1].argmin()]
        front = at[middle & (at[:, 2] < mouth[2]) & (at[:, 2] > mouth[2] - wide)]
        chin = front[front[:, 1].argmin()]
        head = at[self.main == glb.BONES.index("head")]
        ears = [head[head[:, 0].argmax()], head[head[:, 0].argmin()]]
        self.face = {"eye": left, "nose": tip, "corner": corner[0]}
        up, front_of = np.array([0, 0, wide * 0.38]), lambda p: np.array([p[0], p[1] - 0.012, p[2]])
        # Lines through the middle of each part, and how far it reaches, in shares of the way from eye to eye
        lines = {"Brows": ([(front_of(left) + up + [wide * k, 0, 0], front_of(left) + up + [wide * j, 0, 0]) for k, j in ((-0.25, 0.3),)] + [(front_of(right) + up + [wide * k, 0, 0], front_of(right) + up + [wide * j, 0, 0]) for k, j in ((-0.3, 0.25),)], 0.17),
                 "Eyes": ([(front_of(left) - [wide * 0.2, 0, 0], front_of(left) + [wide * 0.2, 0, 0]), (front_of(right) - [wide * 0.2, 0, 0], front_of(right) + [wide * 0.2, 0, 0])], 0.2),
                 "Nose": ([(np.array([0, tip[1] + 0.02, eye[2]]), tip)], 0.24), "Mouth": ([(corner[0], corner[1])], 0.2),
                 "Jaw and cheeks": ([(chin, ears[0] - [0.01, 0, wide * 0.6]), (chin, ears[1] - [-0.01, 0, wide * 0.6])], 0.42), "Ears": ([(ears[0], ears[0] + [0, 0, 0.02]), (ears[1], ears[1] + [0, 0, 0.02])], 0.3)}

        def near(points, a, b):
            a, b = np.asarray(a, float), np.asarray(b, float)
            along = np.clip((points - a) @ (b - a) / max((b - a) @ (b - a), 1e-9), 0, 1)
            return np.linalg.norm(points - a - along[:, None] * (b - a), axis=1)

        def shares(points):
            some = {name: np.exp(-(np.min([near(points, *line) for line in all_], 0) / (reach * wide)) ** 2 * 1.2) for name, (all_, reach) in lines.items()}
            some["Head"] = np.full(len(points), 0.06)    # whatever is far from all of them
            whole = sum(some.values())
            return {name: s / whole for name, s in some.items()}
        out = {name: {} for name in (*lines, "Head")}
        for p in self.pieces:
            if kind_of(p) in ("eyes", "mouth"):          # hard things stay as they are, and go where their middle goes
                mine = np.zeros((len(p.calm), 3))
                for side in ((p.calm[:, 0] > 0), (p.calm[:, 0] <= 0)) if kind_of(p) == "eyes" else (np.ones(len(p.calm), bool),):
                    if side.any():
                        mine[side] = front_of(p.calm[side].mean(0))
            else:
                mine = p.calm
            for name, s in shares(mine).items():
                out[name][p] = s
        return out

    def _keep(self, s, found):
        """Whether a slider is one for the closet, and what it does."""
        moved = {sign: np.linalg.norm(by[self.skin], axis=1) for sign, (by, _, _) in found.items()}
        if max(m.max() for m in moved.values()) < 1e-3 and max(np.abs(by[p]).max() for by, _, _ in found.values() for p in self.pieces) < 1e-3:
            return False                                 # nothing that one can see
        for sign, (by, _, far) in found.items():         # a part of the face goes only so far, and a whole person goes or doesn't
            goes = next((part for part in ((1,) if s.people else (1, 0.75, 0.5, 0.25)) if self._grown(self.skin.calm + by[self.skin] * far * part)), 0)
            if not goes:
                self.say(f"NOTE left out: {s.id}, whose shape isn't that of a grown-up")
                return False
            s.high, s.low = (s.high * goes, s.low) if sign == "+" else (s.high, s.low * goes)
        up = np.isin(self.main, body.NECK_UP)
        both = sum(moved.values())
        s.part = s.part or ("people" if s.people else "face" if both[up].sum() > both.sum() * 0.6 else "body")
        s.group = "" if s.people else s.group or where(s.name, s.part)
        for sign, (by, joints, _) in found.items():
            for p in self.pieces:
                self.shifts[p][s.id + sign] = by[p].astype(np.float32)
            self.joint_shifts[s.id + sign] = joints
        return True

    def put_away(self):
        """The rows of a slider with everything that moves, for those that are in the closet."""
        return [{"id": s.id, "name": s.name, "part": s.part, "group": s.group, "low": round(s.low, 3), "high": round(s.high, 3)} for s in self.sliders]

    # -- clothes ----
    def _covers(self, hidden, bones):
        region = np.isin(self.main, [glb.BONES.index(b) for b in bones])
        return float(hidden[region].mean()) if region.any() else 0.0

    def _slot(self, garment, name, hidden):
        """By what it covers, and by its name where that leaves two."""
        chest, hips, feet = self._covers(hidden, ("spine_02",)), self._covers(hidden, ("pelvis",)), self._covers(hidden, ("foot_l", "foot_r"))
        named = garment.slot or next((slot for slot, words in SLOTS.items() if re.search(rf"(?i)\b({words})\b", shown(name))), "")
        if feet > 0.4 and chest < 0.2 and hips < 0.2:
            return "shoes"
        if hidden[self.trunk].mean() >= COVERS and named not in ("top", "bottom"):
            return "whole"
        if chest > 0.5 and named != "bottom":
            return "top"
        if hips > 0.5:
            return "bottom"
        return "extra"

    def put_on(self, garment, most):
        """Measures one thing out of the library, which can be several pieces, and writes them."""
        objects = self.source.wear(garment)
        try:
            found = []
            for o in objects:
                piece = body.Piece(o, "hair" if garment.hair else "wear")
                body.calm_modifiers([o])
                o.hide_viewport = False
                o.hide_set(False)
                piece.calm = self.source.points(piece)
                if not len(piece.calm) or not np.isfinite(piece.calm).all():
                    continue
                hidden = np.zeros(len(self.skin.calm), bool)
                if piece.kind == "wear" and len(o.data.polygons):
                    hidden, _ = body.covered(self.skin, [piece], self.neckline, DEEP)
                name = garment.name if len(objects) == 1 else o.name
                found.append((piece, name, "hair" if garment.hair else self._slot(garment, name, hidden), hidden))
            if garment.hair and found:                       # its locks, its bun and its cap are one thing to put on
                locks, grown = hair.ready([f[0] for f in found], self.skin, self.weight[self.skin], lambda p: body.weights(p.obj, self.into), self.eyes, TRIANGLES["hair"] * 0.8)
                if grown < HAIRY:
                    self.say(f"NOTE left out: {garment.name}, which covers {grown:.0%} of where hair grows. It goes over other hair, and people wear only one")
                    return
                self.weight |= {p: p.weights for p in locks if p.made_for}
                self._write(garment, locks[0], garment.name, "hair", np.zeros(len(self.skin.calm), bool), most, locks[1:])
                self.say(f"HAIR {garment.name}: {sum(1 for p in locks if not p.made_for)} parts of its own, {', '.join(f'{p.obj.name} {len(p.obj.data.polygons) * 2}' for p in locks if p.made_for)}, covers {grown:.0%} of where hair grows")
                return
            for slot in ("top", "bottom", "whole", "shoes"):   # of two shirts, the one over the other comes on top as something more
                same = sorted((f for f in found if f[2] == slot), key=lambda f: -f[3].sum())
                for f in same[1:]:
                    found[found.index(f)] = (*f[:2], "extra", f[3])
            low = min((f[0].calm[:, 2].min() for f in found), default=self.sole)
            if low < self.sole - 0.025:
                self.say(f"NOTE left out: {garment.name}, which has heels {100 * (self.sole - low):.0f} cm high. People stand flat in the game")
                return
            for piece, name, slot, hidden in found:
                mine = shown(garment.name)
                if len(found) > 1 and not set(re.findall(r"[a-z]{4,}", mine.lower())) & set(re.findall(r"[a-z]{4,}", shown(name).lower())):
                    name = f"{mine}, {shown(name).lower()}"  # "Pants" alone says little
                self._write(garment, piece, name, slot, hidden, most)
        finally:
            self.source.take_off()

    def _over(self, piece, least):
        """The points of a piece where none of them is in the skin. What lay under something else still does."""
        out = np.array(piece.calm)
        for i, c in enumerate(piece.calm):
            at, up, _, far = self.surface.find_nearest(Vector(c), DEEP)
            if at is not None and (high := (Vector(c) - at).dot(up)) < least:
                out[i] += np.array(up) * (least - high) * 0.9
        return out

    def _carried(self, piece, sliders, points):
        """What sliders do to some points of clothes that go where the skin under them goes."""
        some = {s.id + sign for s in sliders for sign in "+-"}
        edges = np.array([e.vertices[:] for e in piece.obj.data.edges]).reshape(-1, 2)
        smooth = piece.kind == "wear" and len(edges) > 0     # between the legs of a skirt the nearest skin changes from one point to the next
        used, back = (np.arange(len(piece.calm)), points) if smooth else np.unique(points, return_inverse=True)
        faces, corners, share = self.skin.obj.data.polygons, np.zeros((len(used), 4), int), np.zeros((len(used), 4))
        for i, c in enumerate(piece.calm[used]):
            at, _, face, _ = self.surface.find_nearest(Vector(c))
            mine = list(faces[face].vertices)[:4]
            close = 1 / (np.linalg.norm(self.skin.calm[mine] - np.array(at), axis=1) + 1e-4)
            corners[i, :len(mine)], share[i, :len(mine)] = mine, close / close.sum()
        many = np.maximum(np.bincount(edges.ravel(), minlength=len(used)), 1)[:, None] if smooth else None
        out = {}
        for slider, by in self.shifts[self.skin].items():
            if slider not in some or not by.any():
                continue
            mine = np.einsum("ij,ijk->ik", share, by[corners])
            if np.abs(mine).max() < MOVES:
                continue
            for _ in range(4 if smooth else 0):
                around = np.stack([np.bincount(edges[:, 0], mine[edges[:, 1], k], len(mine)) + np.bincount(edges[:, 1], mine[edges[:, 0], k], len(mine)) for k in range(3)], 1)
                mine = np.where(many > 0, mine * 0.5 + around / many * 0.5, mine)
            out[slider] = mine[back].astype(np.float32)
        return out

    def _write(self, garment, piece, name, slot, hidden, most, more=()):
        """more: other parts of the same hair, which go into the same file."""
        follow = [s for s in self.sliders if getattr(self.source, "follows", False) or s.key is None or piece.made_for]  # (a part of a head is known on the skin only)
        shifts = {s.id + sign: by[piece].astype(np.float32) for s in self.sliders if s not in follow for sign, (by, _, _) in self._measure(s, [piece]).items()}
        self.source.shape(None, 0)
        inner = np.zeros(len(hidden), bool)
        if piece.kind == "wear" and len(piece.obj.data.polygons):
            piece.calm = self._over(piece, OVER[slot])
            hidden, inner = body.covered(self.skin, [piece], self.neckline, DEEP)
        one = id_of(shown(name), self.taken)
        out = Shapes()
        all_ = [piece, *more]
        count = [sum(len(f.vertices) - 2 for f in p.obj.data.polygons) for p in all_]
        # Beside hair of strands, pins and pearls with a million triangles get only a few
        room, own = TRIANGLES[slot], [c for p, c in zip(all_, count) if not p.made_for]
        room = room * 0.2 if any(p.made_for and not len(p.made_for.obj.data.polygons) for p in all_) else room
        part = [1.0 if p.made_for else min(1.0, room / TRIANGLES[slot] * max(c ** 0.5 / sum(o ** 0.5 for o in own), 0.04)) for p, c in zip(all_, count)]
        if not [p for p, share in zip(all_, part) if self._patches(out, p, p.obj.name if more else name, slot, TRIANGLES[slot] * share, shifts if p is piece else {}, follow=self.sliders if more else follow)]:
            return
        out.save(os.path.join(self.folder, self.name, one + ".glb"))
        kind = "hair" if slot == "hair" and "cap" not in name.lower() else "wear"

        def surfaces():
            for p in all_:
                if p.made_for:
                    hair.color_again(p)
            return {k: v for p in all_ for k, v in self.files.of(p, "wear" if more and "cap" in p.obj.name.lower() else kind, self.size, self.tmp).items()}
        entry = {"id": one, "name": shown(name), "slot": slot, "model": f"{self.name}/{one}.glb", "surfaces": surfaces()} | self.files.small(garment.picture, self.tmp)
        paints, ids = [], set()
        for paint, picture in self.source.paints(piece.obj, "wear", 0 if piece.made_for or any(not p.made_for for p in more) else most):    # (the game colors hair by itself)
            now = surfaces()
            if now != entry["surfaces"] and now not in [p["surfaces"] for p in paints]:
                paints.append({"id": id_of(shown(paint), ids), "name": shown(paint), "surfaces": now} | self.files.small(picture, self.tmp))
        if paints:
            entry["paints"] = paints
        self.worn.append(Worn(one, shown(name), slot, hidden, inner, entry))
        self.say(f"PIECE {slot} {one}: {out.triangles} triangles, {len(paints)} more patterns, covers {hidden[self.trunk].mean():.0%} of the trunk")

    def _patches(self, out, piece, name, slot, budget, shifts, faces=None, follow=()):
        """The triangles of a piece, fewer of them, with what moves them."""
        clear = np.array([m is None or body.seen_through(m) for m in piece.obj.data.materials] or [False])
        slots = np.array([f.material_index for f in piece.obj.data.polygons])
        show = ~clear[np.minimum(slots, len(clear) - 1)]
        if not show.any():
            return False
        count = sum(len(f.vertices) - 2 for f, s in zip(piece.obj.data.polygons, show) if s)
        whole = piece.made_for or count <= 800 or body.of_strips(piece)
        if whole and not piece.made_for and count > budget * 1.5:
            show = body.largest(piece, show, budget * 1.5)
        at, corners, uvs, which, near = body.thin(piece, 1.0 if whole else min(1.0, budget / count), show)
        kind = kind_of(piece) if piece.kind != "wear" else "wear"
        kind = "wear" if kind == "hair" and "cap" in name.lower() else kind
        weight = self.weight[piece] if piece in self.weight else body.weights(piece.obj, self.into)
        out.patch(re.sub(r"[^A-Za-z0-9]+", "_", name) or "Piece", to_gltf(at), corners, uvs - np.floor(uvs.min(1, keepdims=True) + 1e-4), weight[near], self._surfaces(piece, kind, which),
                  {k: to_gltf(v) for k, v in ({k: v[near] for k, v in (shifts | (faces or {})).items()} | (self._carried(piece, follow, near) if follow else {})).items()},
                  least=MOVES if slot == "face" else 1e-3)
        return True

    @staticmethod
    def _surfaces(piece, kind, which):
        by = {}
        for i in np.unique(which):
            material = piece.obj.data.materials[i] if i < len(piece.obj.data.materials) else None
            name = surface(kind, material) if material else f"{kind}.plain"
            by[name] = by.get(name, np.zeros(len(which), bool)) | (which == i)
        return list(by.items())

    # -- the body, when it is known what can cover it ----
    def outfits(self):
        """What goes together: a top with a bottom that leaves no gap, or something whole."""
        tops, bottoms = [w for w in self.worn if w.slot == "top"], [w for w in self.worn if w.slot == "bottom"]
        for w in self.worn:
            if w.slot == "whole" and w.hidden[self.trunk].mean() < COVERS:
                w.slot = w.entry["slot"] = "extra"
        pairs = [(t, b) for t in tops for b in bottoms if (t.hidden | b.hidden)[self.trunk].mean() >= COVERS]
        for t in tops:
            t.entry["with"] = [b.id for a, b in pairs if a is t]
            if not t.entry["with"]:                      # it leaves a gap over everything there is
                self.say(f"NOTE left out: {t.id}, which goes with no trousers or skirt here")
        lost = {t.id for t in tops if not t.entry["with"]} | {b.id for b in bottoms if all(b is not x for _, x in pairs)}
        self.worn = [w for w in self.worn if w.id not in lost]
        for one in lost:
            os.remove(os.path.join(self.folder, self.name, one + ".glb"))
        return [[w] for w in self.worn if w.slot == "whole"] + [list(p) for p in pairs]

    def body(self, outfits):
        """The skin that some outfit shows, and the face. What is under all of them isn't written, and the trunk never."""
        skin, faces = self.skin, self.skin.obj.data.polygons
        under = self.trunk & ~self.above
        shows = np.zeros(len(faces), bool)
        for outfit in outfits:
            inner = np.any([w.inner for w in outfit], 0)
            shows |= np.array([not inner[f.vertices].all() for f in faces], bool)
        keep = shows & np.array([not under[f.vertices].any() for f in faces], bool)
        skin.shown = keep
        neck = self.joints["neck_01"][2]
        count = sum(len(f.vertices) - 2 for f, k in zip(faces, keep) if k)
        at, corners, uvs, which, near = body.thin(skin, min(1.0, TRIANGLES["skin"] / count), keep, lambda c: c.z > neck)
        weight = self.weight[skin][near]
        up = np.isin(weight.argmax(1)[corners], body.NECK_UP).any(1)
        uvs = uvs - np.floor(uvs.min(1, keepdims=True) + 1e-4)
        shifts = {k: to_gltf(v[near]) for k, v in self.shifts[skin].items()}
        out, surfaces = Shapes(), self._surfaces(skin, "skin", which)
        out.patch("Head", to_gltf(at), corners, uvs, weight, [(m, mine & up) for m, mine in surfaces], {f: to_gltf(c[near]) for f, c in skin.moved.items()} | shifts)
        out.patch("Body", to_gltf(at), corners, uvs, weight, [(m, mine & ~up) for m, mine in surfaces], shifts, new=False)
        order = np.concatenate(out.order)
        for p in self.pieces[1:]:
            self._patches(out, p, p.obj.name, "face", TRIANGLES[kind_of(p)], self.shifts[p], p.moved)
        hiding = [w for w in self.worn if w.inner.any()]
        words = (len(hiding) + 31) // 32
        bits = np.zeros((out.triangles, words), "<u4")
        for i, w in enumerate(hiding):
            bits[:len(order), i // 32] |= w.inner[near][corners[order]].all(1).astype("<u4") << (i % 32)
        numbers = {"sliders": list(self.joint_shifts), "hiding": [w.id for w in hiding]}
        numbers["joints"] = out._numbers(to_gltf([self.joints[b] for b in glb.BONES]).astype("<f4"), "VEC3", 5126)
        if self.joint_shifts:
            numbers["joint_shifts"] = out._numbers(to_gltf([by[b] for by in self.joint_shifts.values() for b in glb.BONES]).astype("<f4"), "VEC3", 5126)
        if hiding:
            numbers["hidden"] = out._numbers(bits.reshape(-1), "SCALAR", 5125)
        with open(os.path.join(os.path.dirname(os.path.abspath(glb.__file__)), "bones.json"), encoding="utf-8") as f:
            numbers["bones"] = [{"name": b["name"], "parent": glb.BONES.index(b["parent"]) if b["parent"] else -1, "at": b["at"], "turn": b["turn"]} for b in json.load(f)["bones"]]
        out.json["extras"] = numbers
        out.save(os.path.join(self.folder, self.name, "body.glb"))
        self.say(f"BODY {out.triangles} triangles, {len(self.sliders)} sliders, {len(hiding)} pieces hide some of it, and {1 - keep.mean():.0%} of the skin isn't written")

    def paint(self, piece, kind, most):
        """Other skins, or other eyes. The one it has now is the first."""
        first, all_, ids = dict(self.files.of(piece, kind, self.size, self.tmp)), [], set()
        for name, _ in self.source.paints(piece.obj, kind, most):    # (the library's own pictures of a skin show more than a face)
            now = dict(self.files.of(piece, kind, self.size, self.tmp))
            if set(now) == set(first) and now not in [p["surfaces"] for p in all_]:
                all_.append({"id": id_of(shown(name), ids), "name": shown(name), "surfaces": now} | self._sample(piece))
        return all_ or [{"id": "own", "name": "Own", "surfaces": first}]


    def _sample(self, piece):
        """A small picture of a skin or of eyes: the middle of the face, or the iris, as it is on the sheet."""
        if not self.regions:
            return {}
        at, mesh = piece.calm, piece.obj.data
        if piece is self.skin:
            around = [a * [side, 1, 1] for a, side in ((self.face["nose"], 1), (self.face["eye"], 1), (self.face["eye"], -1), (self.face["corner"], 1), (self.face["corner"], -1))]
            points = [int(np.linalg.norm(at - a, axis=1).argmin()) for a in around]
        else:
            points = [int(np.where(at[:, 0] > 0, at[:, 1], 9).argmin())]
            points += [i for i in np.flatnonzero(np.abs(np.linalg.norm(at - at[points[0]], axis=1) - 0.0065) < 0.0015)[:12].tolist()]
        layer, uvs, slot = mesh.uv_layers.active.uv, {}, None
        for f in mesh.polygons:
            for v, loop in zip(f.vertices, f.loop_indices):
                if v in points and v not in uvs:
                    uvs[v] = np.array(layer[loop].vector)
                    slot = f.material_index if v == points[0] else slot
        middle, material = uvs[points[0]], mesh.materials[slot]
        shader = body.shader_of(material)
        image = shader and body.upstream(shader.inputs["Base Color"])
        half = max((np.abs(uvs[p] - middle).max() for p in points if p in uvs and np.abs(uvs[p] - middle).max() < 0.45), default=0) * 1.25
        if not image or not half:
            return {}
        rows, side = body.pixels(image, 1024)[:, :3].reshape(1024, 1024, 3), 96
        up, right = np.array([0, 1.0]), np.array([1.0, 0])
        if piece is self.skin:                           # some sheets have the face on its side
            right = uvs[points[1]] - uvs[points[2]]
            right = right / max(np.linalg.norm(right), 1e-6)
            up = np.array([-right[1], right[0]])
            up = -up if (uvs[points[3]] + uvs[points[4]] - 2 * middle) @ up > 0 else up
        across, high = np.meshgrid(np.linspace(-half, half, side), np.linspace(-half, half, side))
        pick = np.clip((middle % 1 + across[..., None] * right + high[..., None] * up) * 1024, 0, 1023).astype(int)
        return {"picture": self.files.file(body.webp(rows[pick[..., 1], pick[..., 0]].reshape(-1, 3) * body.bright_to_seen(body.tint(shader.inputs["Base Color"])).clip(0, 1), None, side, self.tmp))}


def build(source, name, title, folder, mod, most, say=print, size=1024):
    """All of a closet into the folder of a mod. most: how many of each kind."""
    tailor = Tailor(source, name, folder, say, size)
    say(f"SLIDERS {len(tailor.sliders)} of {len(source.sliders)}")
    for garment in source.garments():
        try:
            tailor.put_on(garment, most.get("paints", 4))
        except SystemExit as e:
            say(f"NOTE left out: {garment.name}: {e}")
    outfits = tailor.outfits()
    if not outfits:
        raise SystemExit("Nothing in the lists covers the trunk. Everybody in the game is dressed: add a top and trousers or a skirt")
    tailor.body(outfits)
    surfaces, eyes = {}, []
    for p in tailor.pieces[1:]:
        kind = kind_of(p)
        if kind == "eyes":
            eyes = tailor.paint(p, kind, most.get("eyes", 10))
            continue
        now = dict(tailor.files.of(p, kind, size, tailor.tmp))
        if kind == "brows":
            now = {k: v | {"color": "#3a2a20"} for k, v in now.items()}
        if kind == "lashes" and not any(v["holes"] for v in now.values()):
            say("NOTE The lashes have no picture that says where there are none, so they are solid. Add a material for eyelashes to \"add\"")
        surfaces |= now
    skins = tailor.paint(tailor.skin, "skin", most.get("skins", 12))
    closet = {"id": f"{mod}.{name}", "name": title, "body": f"{name}/body.glb", "tall": list(TALL), "sliders": tailor.put_away(), "skins": skins, "eyes": eyes, "surfaces": surfaces,
              "pieces": [w.entry for w in tailor.worn]}
    used = json.dumps(closet)
    for file in os.listdir(os.path.join(tailor.folder, name)):      # patterns of a piece that was left out in the end, and what an earlier run made
        if f"{name}/{file}" not in used:
            os.remove(os.path.join(tailor.folder, name, file))
    with open(os.path.join(tailor.folder, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(closet, f, indent=1, ensure_ascii=False)
    return closet

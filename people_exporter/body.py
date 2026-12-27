"""Turns a dressed figure in Blender into a body for And So They Did. It knows nothing of where the figure is from."""
import os

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import glb

# The game's bones and those of the figure. A bone that isn't here gives what it moves to the one above it
FROM = {"pelvis": "hip", "spine_01": "spine1", "spine_02": "spine2", "spine_03": "spine3", "neck_01": "neck1", "head": "head"}
for _s in "lr":
    FROM |= {f"clavicle_{_s}": f"{_s}_shoulder", f"upperarm_{_s}": f"{_s}_upperarm", f"lowerarm_{_s}": f"{_s}_forearm", f"hand_{_s}": f"{_s}_hand",
             f"thigh_{_s}": f"{_s}_thigh", f"calf_{_s}": f"{_s}_shin", f"foot_{_s}": f"{_s}_foot", f"ball_{_s}": f"{_s}_toes"}
    for _a, _b in (("thumb", "thumb"), ("index", "index"), ("middle", "mid"), ("ring", "ring"), ("pinky", "pinky")):
        FROM |= {f"{_a}_0{_i}_{_s}": f"{_s}_{_b}{_i}" for _i in (1, 2, 3)}
TO = {theirs: ours for ours, theirs in FROM.items()}
TRUNK = [glb.BONES.index(b) for b in ("pelvis", "spine_01", "spine_02")]
NECKLINE = [glb.BONES.index(b) for b in ("spine_02", "spine_03", "neck_01", "clavicle_l", "clavicle_r")]
NECK_UP = [glb.BONES.index(b) for b in ("neck_01", "head")]
CHANGES_SHAPE = {"SUBSURF", "MULTIRES", "NODES", "DISPLACE", "SOLIDIFY", "DECIMATE", "REMESH", "TRIANGULATE", "PARTICLE_SYSTEM"}


class Piece:
    """The skin, a piece of clothing, hair or whatever else belongs to a figure."""

    def __init__(self, obj, kind, dye=False, tint=None):
        self.obj, self.kind = obj, kind                 # kind: skin, wear, hair, face (eyes, mouth, lashes, brows)
        self.dye, self.tint = dye, tint                 # in the color of the person's clothes, or in one of its own
        self.calm, self.moved = None, {}
        self.shown = None                               # which faces come along, when the picture should have no more than those
        self.made_for, self.weights = None, None        # for what hair.py made: the hair it belongs to, and what moves its points


def calm_modifiers(objects):
    """No rounding and no thickness: every point has to be one of the mesh."""
    for o in objects:
        for m in o.modifiers:
            if m.type in CHANGES_SHAPE:
                m.show_viewport = False


def points(obj):
    """Where the points are in the world, with the shape and the pose of the moment."""
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    if len(mesh.vertices) != len(obj.data.vertices):
        raise SystemExit(f"{obj.name}: its modifiers add points ({', '.join(m.type for m in obj.modifiers if m.show_viewport)}). Turn them off or leave the piece out")
    out = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", out)
    to = np.array(obj.matrix_world, float)
    return out.reshape(-1, 3) @ to[:3, :3].T + to[:3, 3]


def capture(pieces, faces, set_dials):
    """How far each face moves each point. faces: the game's names, with dials for set_dials."""
    set_dials({})
    for p in pieces:
        p.calm = points(p.obj)
    for name, dials in faces.items():
        set_dials(dials)
        bpy.context.view_layer.update()
        for p in pieces:
            change = points(p.obj) - p.calm
            if np.abs(change).max() > 2e-4:
                p.moved[name] = change
        set_dials(dict.fromkeys(dials, 0))
    bpy.context.view_layer.update()


def joints_of(arm):
    """Where the figure's joints are, by the names of the game's bones."""
    return hips({ours: np.array(arm.matrix_world @ arm.pose.bones[theirs].head, float) for ours, theirs in FROM.items()})


def hips(at):
    # The hips of the game lie between the legs' joints. A figure's own lie higher, and it would sink into chairs
    middle = (at["thigh_l"] + at["thigh_r"]) / 2
    at["pelvis"] = middle + np.array([0, -0.01, 0.015]) * (middle[2] - at["foot_l"][2])
    at["Root"] = np.zeros(3)
    return at


def bones_above(arm):
    """For each bone of the figure: the game's bone that moves what hangs on it."""
    into = {}
    for b in arm.data.bones:
        up = b
        while up is not None and up.name not in TO:
            up = up.parent
        into[b.name] = glb.BONES.index(TO[up.name]) if up else glb.BONES.index("pelvis")
    return into


def weights(obj, into):
    names = {g.index: into.get(g.name) for g in obj.vertex_groups}
    whole = into.get(obj.parent_bone) if obj.parent_type == "BONE" else None
    out = np.zeros((len(obj.data.vertices), len(glb.BONES)))
    for v in obj.data.vertices:
        for g in v.groups:
            bone = names.get(g.group)
            if bone is not None:
                out[v.index, bone] += g.weight
    # What hangs on one bone as a whole goes with it, and what hangs on nothing is on the head: hair
    out[out.sum(1) < 1e-6, glb.BONES.index("head") if whole is None else whole] = 1
    return out / out.sum(1, keepdims=True)


# -- fewer triangles --------------------------------------------------------------------------------------------------
def thin(piece, share, keep_faces=None, protect=None):
    """The piece as triangles, only so many of them, and for every new point the old one it is at."""
    source = piece.obj.data
    mesh = source.copy()
    copy = bpy.data.objects.new("thin", mesh)
    bpy.context.collection.objects.link(copy)
    if mesh.shape_keys:
        copy.shape_key_clear()
    mesh.vertices.foreach_set("co", piece.calm.astype(np.float32).ravel())
    if keep_faces is not None and not keep_faces.all():
        import bmesh
        b = bmesh.new()
        b.from_mesh(mesh)
        b.faces.ensure_lookup_table()
        bmesh.ops.delete(b, geom=[b.faces[i] for i in np.flatnonzero(~keep_faces)], context="FACES")
        b.to_mesh(mesh)
        b.free()
    mesh.update()
    if share < 1:
        less = copy.modifiers.new("less", "DECIMATE")
        less.ratio = share
        # An open edge that gets shorter leaves a gap: at the collar, at the sleeves, and where a model is cut for its picture
        sides = np.bincount([i for f in mesh.polygons for i in (mesh.loops[k].edge_index for k in f.loop_indices)], minlength=len(mesh.edges))
        # (hair is hardly anything but open edges, and would lose its shape instead)
        safe = {i for e, n in zip(mesh.edges, sides) if n == 1 for i in e.vertices} if piece.kind in ("skin", "wear") else set()
        safe |= {v.index for v in mesh.vertices if protect(v.co)} if protect is not None else set()
        if safe:
            copy.vertex_groups.new(name="protect").add(list(safe), 1, "REPLACE")
            less.vertex_group, less.invert_vertex_group, less.vertex_group_factor = "protect", True, 10
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(copy.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    at = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", at)
    corners, loops, slot = np.empty(count * 3, np.int32), np.empty(count * 3, np.int32), np.empty(count, np.int32)
    mesh.loop_triangles.foreach_get("vertices", corners)
    mesh.loop_triangles.foreach_get("loops", loops)
    mesh.loop_triangles.foreach_get("material_index", slot)
    uvs = np.zeros(len(mesh.loops) * 2, np.float32)
    layer = next((u for u in mesh.uv_layers if u.active_render), None)
    if layer:
        layer.uv.foreach_get("vector", uvs)
    uvs = uvs.reshape(-1, 2)[loops].reshape(-1, 3, 2)
    uvs[..., 1] = 1 - uvs[..., 1]                        # glTF counts from the top
    at, corners = at.reshape(-1, 3), corners.reshape(-1, 3)
    # Lips and lids touch each other: of the old points nearby, the one that looks the same way is meant
    now, before = glb.smooth(at, corners), np.empty(len(source.vertices) * 3, np.float32)
    source.vertices.foreach_get("normal", before)
    before = before.reshape(-1, 3)
    tree = KDTree(len(piece.calm))
    for i, c in enumerate(piece.calm):
        tree.insert(c, i)
    tree.balance()
    near = np.empty(len(at), int)
    for i, c in enumerate(at):
        some = tree.find_n(c, 4)
        far = some[0][2] * 1.5 + 2e-4
        near[i] = max((s for s in some if s[2] <= far), key=lambda s: before[s[1]] @ now[i])[1]
    bpy.data.objects.remove(copy)
    return at, corners, uvs, slot, near


def strips(piece):
    """For every point, the first point of what it hangs together with."""
    to = np.arange(len(piece.obj.data.vertices))
    edges = np.array([e.vertices[:] for e in piece.obj.data.edges]).reshape(-1, 2)
    while len(edges):
        low = to[edges].min(1)
        new = to.copy()
        for side in (0, 1):                              # each root takes the lowest that any of its points knows of
            np.minimum.at(new, to[edges[:, side]], low)
        while (new[new] != new).any():
            new = new[new]
        if (new == to).all():
            break
        to = new
    return to


def of_strips(piece):
    """Brows and lashes are hundreds of hairs with a few triangles each. Fewer of those would only leave scraps."""
    count = len(np.unique(strips(piece)))
    return count > 50 and len(piece.obj.data.polygons) / count < 30


def largest(piece, show, most):
    """Of hair made of strips, those that cover most, and no more triangles than that."""
    mesh = piece.obj.data
    whose = strips(piece)[[p.vertices[0] for p in mesh.polygons]]
    names, which = np.unique(whose, return_inverse=True)
    area = np.bincount(which, [p.area if s else 0 for p, s in zip(mesh.polygons, show)], len(names))
    count = np.bincount(which, [len(p.vertices) - 2 if s else 0 for p, s in zip(mesh.polygons, show)], len(names))
    order = np.argsort(-area / np.maximum(count, 1) ** 0.5)
    keep = np.zeros(len(names), bool)
    keep[order[np.cumsum(count[order]) <= most]] = True
    return show & keep[which]


# -- pictures ---------------------------------------------------------------------------------------------------------
def shader_of(material):
    return next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if material and material.node_tree else None


def upstream_node(socket):
    """The first picture that feeds something, as the node that has it."""
    todo = [link.from_node for link in socket.links]
    while todo:
        node = todo.pop(0)
        if node.type == "TEX_IMAGE" and node.image:
            return node
        todo += [link.from_node for s in node.inputs for link in s.links]
    return None


def upstream(socket):
    node = upstream_node(socket)
    return node.image if node else None


def tint(socket):
    """The color a picture is multiplied with on its way. Clothes and hair of many colors often share one picture that way."""
    color = np.ones(3)
    while socket.links and socket.links[0].from_node.type == "MIX":
        node = socket.links[0].from_node
        a, b = (next(s for s in node.inputs if s.identifier == i) for i in ("A_Color", "B_Color"))
        if node.data_type != "RGBA" or node.blend_type != "MULTIPLY" or b.links:
            break
        color, socket = color * (1 + node.inputs[0].default_value * (np.array(b.default_value[:3]) - 1)), a
    return color.clip(0, 1)


SOLID = 0.4                                              # so much of a pixel has to be there for the game to draw it


def pixels(image, size):
    if not min(image.size):
        raise SystemExit(f"The picture {os.path.basename(image.filepath.replace(chr(92), '/')) or image.name} can't be found or read, and without it the bundle isn't whole")
    small = image.copy()
    small.scale(size, size)
    out = np.empty(size * size * small.channels, np.float32)
    small.pixels.foreach_get(out)
    channels = small.channels
    bpy.data.images.remove(small)
    out = out.reshape(-1, channels)
    return np.repeat(out[:, :1], 3, 1) if channels < 3 else out


def filled(alpha, whole):
    """
    What a smaller picture says is solid, made as much as in the whole one. A strand that is thinner than a pixel only leaves a
    faint one, which a game doesn't draw, and so hair would get thinner with every step.
    """
    want = (whole > SOLID).mean()
    if not 0 < want < 1 or (alpha > SOLID).mean() >= want:
        return alpha
    least = max(np.quantile(alpha, 1 - want), 0.02)
    return (alpha * min(SOLID * 1.01 / least, 6)).clip(0, 1)


def webp(rgb, alpha, size, folder):
    """The bytes of a picture."""
    image = bpy.data.images.new("picture", size, size, alpha=alpha is not None)
    image.alpha_mode = "CHANNEL_PACKED" if alpha is not None else "NONE"
    whole = np.ones((size * size, 4), np.float32)
    whole[:, :3] = rgb
    if alpha is not None:
        whole[:, 3] = alpha
    image.pixels.foreach_set(whole.ravel())
    image.filepath_raw, image.file_format = os.path.join(folder, "picture.webp"), "WEBP"
    image.save(quality=86)
    bpy.data.images.remove(image)
    with open(os.path.join(folder, "picture.webp"), "rb") as f:
        data = f.read()
    os.remove(os.path.join(folder, "picture.webp"))
    if data[8:12] != b"WEBP":
        raise SystemExit("this Blender can't write WebP pictures")
    return data


def linear_all(c):
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def linear(color):
    return linear_all(np.asarray(color[:3], float))


def bright_to_seen(c):
    """From the numbers a shader works with to those in a picture."""
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-6) ** (1 / 2.4) - 0.055)


def hex_color(text):
    return np.array([int(text[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def seen_through(material):
    """Tears and the wet layer of the eyes are clear, and a game shows them as fog."""
    shader = shader_of(material)
    if any(word in material.name for word in ("Moisture", "Tear", "Cornea")):
        return True
    if not shader:
        return False
    alpha, glass = shader.inputs["Alpha"], shader.inputs.get("Transmission Weight")
    return (not alpha.links and alpha.default_value < 0.3) or bool(glass and not glass.links and glass.default_value > 0.5)


def alike(material, piece, size):
    """What a material comes to in the game. Those with the same are only one there, which is quicker to draw."""
    shader = shader_of(material)
    if not shader:
        return None, piece.kind, piece.dye
    names = [getattr(upstream(shader.inputs[i]), "name", None) for i in ("Base Color", "Alpha", "Normal", "Roughness", "Metallic")]
    base = shader.inputs["Base Color"]
    plain = tuple(round(float(c), 3) for c in (tint(base) if names[0] else base.default_value[:3])) if piece.tint is None and not piece.dye else None
    return (*names, plain, piece.kind, piece.dye, tuple(piece.tint) if piece.tint is not None else None, size)


def paint(materials, color):
    """Gives something another color in Blender, for the pictures: the light and dark of its own picture stay."""
    for material in materials:
        shader = shader_of(material)
        if not shader:
            continue
        tree, base, to = material.node_tree, shader.inputs["Base Color"], [*linear(color), 1]
        source = upstream_node(base)
        for link in list(base.links):
            tree.links.remove(link)
        base.default_value, shader.inputs["Roughness"].default_value = to, max(0.6, shader.inputs["Roughness"].default_value)
        if source:
            bright = float(np.median(linear_all(pixels(source.image, 128)[:, :3]) @ [0.2126, 0.7152, 0.0722]))
            grey, mix = tree.nodes.new("ShaderNodeRGBToBW"), tree.nodes.new("ShaderNodeVectorMath")
            mix.operation = "SCALE"
            mix.inputs[0].default_value = [c * 0.6 / max(bright, 0.02) for c in to[:3]]
            tree.links.new(source.outputs["Color"], grey.inputs[0])
            tree.links.new(grey.outputs[0], mix.inputs["Scale"])
            tree.links.new(mix.outputs[0], base)


def shade(piece):
    """The color of hair, as it looks: for brows that nobody gave a color. What covers most of it counts."""
    area = np.zeros(max(len(piece.obj.data.materials), 1))
    for f in piece.obj.data.polygons:
        area[min(f.material_index, len(area) - 1)] += f.area
    for material in [piece.obj.data.materials[i] for i in np.argsort(-area, kind="stable") if i < len(piece.obj.data.materials)]:
        shader = shader_of(material)
        if shader:
            base = shader.inputs["Base Color"]
            source = upstream(base)
            return bright_to_seen(linear(np.median(pixels(source, 128)[:, :3], 0)) * tint(base) if source else np.array(base.default_value[:3]))
    return None


SMOOTHEST, EVEN = 0.15, 0.04                              # as shiny as the game's own eyes; and a picture with less in it is one number


def take_material(out, name, material, piece, size, folder):
    """Its picture and the color over it, with holes where it has them, its bumps, and how rough it is."""
    shader = shader_of(material)
    color, picture, bumps, alpha, shine, metal = np.array([0.6, 0.6, 0.6]), None, None, None, None, 0.0
    rough = {"skin": 0.62, "hair": 0.7, "wear": 0.85, "face": 0.4}[piece.kind]
    if shader:
        base = shader.inputs["Base Color"]
        source = upstream(base)
        color = tint(base) if source else np.array(base.default_value[:3])
        holes = upstream(shader.inputs["Alpha"])
        rgb = pixels(source, size)[:, :3] if source else None
        if holes:
            alpha, whole = pixels(holes, size), pixels(holes, min(2048, max(holes.size))) if piece.kind == "hair" else None
            # What Blender takes is what is plugged in. A picture can have holes in its colors, and beside them an alpha that is nearly full
            plug = shader.inputs["Alpha"].links[0]
            colors = plug.from_node.type == "TEX_IMAGE" and plug.from_socket.name == "Color"
            channel = 3 if not colors and alpha.shape[1] == 4 and alpha[:, 3].min() < 0.99 else 0
            alpha = alpha[:, channel] if whole is None else filled(alpha[:, channel], whole[:, channel])
            if alpha.min() > 0.9:
                alpha = None
        if piece.dye or piece.tint is not None:
            to = np.ones(3) if piece.dye else piece.tint
            color = np.ones(3) if piece.dye else linear(piece.tint)
            if rgb is not None:                          # only its light and dark, as bright as white cloth, under the new color
                grey = rgb @ [0.2126, 0.7152, 0.0722]
                seen = grey[alpha > 0.4] if alpha is not None and (alpha > 0.4).any() else grey
                rgb, color = np.outer((grey * 0.78 / max(np.median(seen), 0.05)).clip(0, 1), to), np.ones(3)
        if rgb is None and alpha is not None:
            rgb, color = np.tile(bright_to_seen(color), (size * size, 1)), np.ones(3)
        shown = drawn_on(piece, list(piece.obj.data.materials).index(material), size) if piece.shown is not None else None
        if rgb is not None and shown is not None:        # what is left out of the model isn't in its picture either
            rgb = np.where(shown[:, None], rgb, rgb[shown].mean(0) if shown.any() else 0.5)
        if rgb is not None:
            picture = webp(rgb, alpha, size, folder)
        normal, dull = upstream_node(shader.inputs["Normal"]), upstream(shader.inputs["Roughness"])
        if normal and not any(link.from_node.type == "MAPPING" for link in normal.inputs["Vector"].links):
            waves = pixels(normal.image, size)[:, :3]    # (one that repeats is too fine for a game)
            bumps = webp(waves if shown is None else np.where(shown[:, None], waves, [0.5, 0.5, 1.0]), None, size, folder)
        # Metal counts only with a picture that says where it is: an older Layfigure makes the whole of such clothes metal
        half, where = size // 2, upstream(shader.inputs["Metallic"])
        seen = pixels(dull, half)[:, 0].clip(SMOOTHEST, 1) if dull and piece.kind != "hair" else np.full(half * half, rough)
        steel = pixels(where, half)[:, 0] if where and piece.kind == "wear" else np.zeros(half * half)
        rough, metal = float(seen.mean()), float(steel.mean())
        if max(seen.std(), steel.std()) > EVEN:          # glTF reads how rough it is from the green, and metal from the blue
            shine, rough, metal = webp(np.stack([np.ones_like(seen), seen, steel], 1), None, half, folder), 1.0, float(steel.std() > EVEN or metal > EVEN)
    elif piece.tint is not None:
        color = linear(piece.tint)
    out.material(name, color, rough, picture, bumps, alpha is not None, shine=shine, metal=metal)


def drawn_on(piece, slot, size):
    """The pixels of a picture that the faces to be shown use, and a few around them."""
    mesh = piece.obj.data
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    loops, face, which = np.empty(count * 3, np.int32), np.empty(count, np.int32), np.empty(count, np.int32)
    mesh.loop_triangles.foreach_get("loops", loops)
    mesh.loop_triangles.foreach_get("polygon_index", face)
    mesh.loop_triangles.foreach_get("material_index", which)
    uvs = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector", uvs)
    uvs = uvs.reshape(-1, 2)[loops].reshape(-1, 3, 2)[piece.shown[face] & (which == slot)]
    uvs = uvs - np.floor(uvs.min(1, keepdims=True) + 1e-4) if len(uvs) else uvs
    out, steps = np.zeros((size, size), bool), 14
    for i in range(steps + 1):
        for j in range(steps + 1 - i):
            at = np.clip((uvs[:, 0] * i + uvs[:, 1] * j + uvs[:, 2] * (steps - i - j)) / steps * size, 0, size - 1).astype(int)
            out[at[:, 1], at[:, 0]] = True
    for _ in range(max(2, size // 200)):
        out[1:] |= out[:-1].copy()
        out[:-1] |= out[1:].copy()
        out[:, 1:] |= out[:, :-1].copy()
        out[:, :-1] |= out[:, 1:].copy()
    return out.ravel()


# -- the whole body ---------------------------------------------------------------------------------------------------
def covered(skin, garments, neckline, deep=0.003):
    """
    deep: skin that lies so far over the cloth counts as under it, too.
    The points of the skin with cloth above them, and those of them that nobody can look at: two rings at every edge of the
    cloth are left out, and at the neckline whatever has the cloth further off than two centimeters.
    """
    trees = [BVHTree.FromPolygons([Vector(c) for c in g.calm], [p.vertices[:] for p in g.obj.data.polygons]) for g in garments]
    hidden, inner = np.zeros(len(skin.calm), bool), np.zeros(len(skin.calm), bool)
    for i, v in enumerate(skin.obj.data.vertices):
        at = Vector(skin.calm[i])
        off = [hit[3] - deep + 0.003 for hit in (t.ray_cast(at - v.normal * deep, v.normal, 0.077 + deep) for t in trees) if hit[0] is not None]
        hidden[i], inner[i] = bool(off), bool(off) and (not neckline[i] or min(off) < 0.023)
    edges = np.array([e.vertices[:] for e in skin.obj.data.edges])
    for _ in range(2):
        edge = inner[edges[:, 0]] != inner[edges[:, 1]]
        inner[edges[edge].ravel()] = False
    return hidden, inner


def trunk_of(skin, main, joints):
    """The points above a hand's width under the shoulders, those a neckline may show, and those that clothes have to cover."""
    above = skin.calm[:, 2] > joints["upperarm_l"][2] - 0.06 * (skin.calm[:, 2].max() - joints["foot_l"][2])
    trunk = np.isin(main, TRUNK) | np.array([any(skin.obj.vertex_groups[g.group].name.endswith("_pectoral") and g.weight > 0.3 for g in v.groups) for v in skin.obj.data.vertices], bool)
    return above, above & np.isin(main, NECKLINE), trunk


def shares(pieces, skin_faces, most):
    """How much of its triangles each piece keeps, so that all of them together are few enough."""
    count = {p: sum(len(f.vertices) - 2 for f in p.obj.data.polygons) for p in pieces}
    count[pieces[0]] = skin_faces
    whole = {p for p in pieces if count[p] <= 800 or p.made_for or of_strips(p)}
    room, share = max(most - sum(count[p] for p in whole), most // 3), {}
    # The skin has the face in it, and of what is in the mouth one sees little
    want = {p: count[p] ** 0.75 * (2.2 if p.kind == "skin" else 0.4 if "Mouth" in p.obj.name else 1) for p in pieces if p not in whole}
    for p in sorted(want, key=lambda p: count[p] / want[p]):    # what needs less than its part leaves the rest to the others
        part = room * want[p] / sum(want[q] for q in want if q not in share)
        share[p] = min(1.0, part / count[p])
        room -= share[p] * count[p]
    return share


def write(path, arm, pieces, tall=None, most=48_000, size=1024):
    """
    Writes a body. The first piece is the skin; capture() was there before. Everybody is dressed: skin under clothes isn't
    written at all, and a figure whose clothes leave the trunk open is refused.
    """
    from . import hair
    skin, joints, into = pieces[0], joints_of(arm), bones_above(arm)
    weight = {p: weights(p.obj, into) for p in pieces}
    locks, eyes = [p for p in pieces if p.kind == "hair"], [p.calm for p in pieces if p.kind == "face" and "eyes" in p.obj.name.lower()]
    if locks and eyes:
        dressed, _ = hair.ready(locks, skin, weight[skin], weight.get, np.concatenate(eyes), most // 3)
        pieces = [p for p in pieces if p not in locks] + dressed
        weight |= {p: p.weights for p in dressed if p.made_for}
    worn = [p for p in pieces if p.kind == "wear" and len(p.obj.data.polygons)]
    top = skin.calm[:, 2].max()
    above, neckline, trunk = trunk_of(skin, weight[skin].argmax(1), joints)
    hidden, inner = covered(skin, worn, neckline)
    if trunk.any() and hidden[trunk].mean() < 0.85:
        raise SystemExit(f"The clothes cover only {hidden[trunk].mean():.0%} of the trunk. Everybody in the game is dressed: add a top and trousers or a skirt")
    under = trunk & ~above                               # what a neckline shows stays. The rest of the trunk is never written
    keep = np.array([not (inner[f.vertices].all() or under[f.vertices].any()) for f in skin.obj.data.polygons], bool)

    floor = min(p.calm[:, 2].min() for p in pieces)
    scale = tall / (top - floor) if tall else 1.0

    def place(at):                                       # from Blender's directions to those of glTF
        at = (np.asarray(at, float) - [0, 0, floor]) * scale
        return np.stack([at[..., 0], at[..., 2], -at[..., 1]], -1)

    root = joints.pop("Root")
    joints = {bone: place(at) for bone, at in joints.items()} | {"Root": root}
    out = glb.Writer(joints)
    neck = float((arm.matrix_world @ arm.pose.bones["neck1"].head).z)
    share = shares(pieces, sum(len(f.vertices) - 2 for f, k in zip(skin.obj.data.polygons, keep) if k), most)
    names, known = set(glb.BONES) | {"Head", "Body"}, {}
    folder = bpy.app.tempdir
    for p in pieces:
        if not len(p.obj.data.polygons):
            raise SystemExit(f"{p.obj.name} has no faces, and it isn't known where the head is that it grows on: the figure needs eyes")
        clear = np.array([m is None or seen_through(m) for m in p.obj.data.materials] or [False])
        slots = np.array([f.material_index for f in p.obj.data.polygons])
        show = ~clear[np.minimum(slots, len(clear) - 1)] & (keep if p is skin else True)
        if not show.any():
            continue
        at, corners, uvs, slot, near = thin(p, share.get(p, 1.0), show, (lambda c: c.z > neck) if p is skin else None)
        here = place(at)
        normals = glb.smooth(here, corners)
        # All the skin lies in one picture or in one for each part of it, side by side
        uvs = uvs - np.floor(uvs.min(1, keepdims=True) + 1e-4)
        rows, faces = weight[p][near], {f: (c[near] * scale)[:, [0, 2, 1]] * [1, 1, -1] for f, c in p.moved.items()}
        surfaces, prefix = [], "top." if p.dye else f"{p.kind}."
        for i in np.unique(slot):
            material = p.obj.data.materials[i] if i < len(p.obj.data.materials) else None
            wide = size if p.kind == "skin" and material and material.name.startswith("Head") else size // 2
            key = alike(material, p, wide)
            if key not in known:
                known[key] = f"{prefix}{len(known)}"
                take_material(out, known[key], material, p, wide, folder)
            same = next((n for n, (m, _) in enumerate(surfaces) if m == known[key]), None)
            if same is None:
                surfaces.append((known[key], slot == i))
            else:
                surfaces[same] = known[key], surfaces[same][1] | (slot == i)
        if p is skin:
            up = np.isin(rows.argmax(1)[corners], NECK_UP).any(1)
            out.mesh("Head", here, normals, corners, uvs, rows, [(m, mine & up) for m, mine in surfaces], faces)
            out.mesh("Body", here, normals, corners, uvs, rows, [(m, mine & ~up) for m, mine in surfaces])
            continue
        name = base = "".join(c if c.isalnum() else "_" for c in p.obj.name)
        while name in names:
            name = f"{base}_{len(names)}"
        names.add(name)
        out.mesh(name, here, normals, corners, uvs, rows, surfaces, faces)
    out.save(path)
    return out.triangles

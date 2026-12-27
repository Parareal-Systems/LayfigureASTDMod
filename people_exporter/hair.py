"""Hair for a game. Strands become ribbons with strands drawn on them, and under all hair lies a cap in its color, so that
nobody looks bald where there is less of it than in the library.

A head has up to a hundred thousand strands, and a game can show a few thousand triangles of them. So strands that go the
same way are bundled, and every bundle is one ribbon, as wide as the bundle is.
"""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import body

STEPS = (3, 4, 5, 6, 8, 10, 13, 17, 22, 28, 36)          # so many points a ribbon can have
STRAIGHT = 0.0012                                        # meters: a ribbon may cut a curve short by so much
WIDTH = (0.0022, 0.0085)                                 # half of a ribbon, in meters
SHEET, COLUMNS = 512, 4                                  # the picture: three columns of strands, and the last one for the cap
LIFT = 0.0015                                            # how far the cap lies over the skin
# Where hair grows, for hair that doesn't say it: how high a point has to be for how far back it is. Both count from the
# eyes, in shares of the way to the top and to the back of the head. The ears stay free
LINE = np.array([(-0.4, 0.64), (0.12, 0.6), (0.3, 0.3), (0.42, 0.32), (0.62, 0.32), (0.66, -0.2), (0.8, -0.6), (1.1, -0.7)])


# -- strands ----------------------------------------------------------------------------------------------------------
def chains(mesh):
    """The points of every strand from its root to its tip, as the first one and how many there are, and the order they are in."""
    edges = np.empty(len(mesh.edges) * 2, np.int32)
    mesh.edges.foreach_get("vertices", edges)
    edges = np.sort(edges.reshape(-1, 2), 1)
    after = np.full(len(mesh.vertices), -1)
    after[edges[:, 0]] = edges[:, 1]
    starts = np.setdiff1d(edges[:, 0], edges[:, 1])
    if (edges[:, 1] == edges[:, 0] + 1).all():           # one after the other, as nearly always
        ends = np.setdiff1d(edges[:, 1], edges[:, 0])
        return starts, ends - starts + 1, np.arange(len(mesh.vertices))
    order, first, many = [], [], []
    for start in starts:
        first.append(len(order))
        while start >= 0:
            order.append(start)
            start = after[start]
        many.append(len(order) - first[-1])
    return np.array(first), np.array(many), np.array(order)


def along(starts, many, order, steps):
    """Which points of each strand to take, for so many of them at even distances."""
    return order[starts[:, None] + np.round(np.linspace(0, 1, steps)[None] * (many - 1)[:, None]).astype(int)]


def steps_for(coords, starts, many, order, most=300):
    """The fewest points with which these strands keep their curves."""
    some = np.random.default_rng(3).permutation(len(starts))[:most]
    fine = coords[along(starts[some], many[some], order, 2 * STEPS[-1] - 1)]
    at = np.linspace(0, 1, fine.shape[1])
    for steps in STEPS:
        rough = coords[along(starts[some], many[some], order, steps)]
        whole = at * (steps - 1)
        low = np.minimum(whole.astype(int), steps - 2)
        part = (whole - low)[None, :, None]
        if np.linalg.norm(rough[:, low] * (1 - part) + rough[:, low + 1] * part - fine, axis=2).mean() < STRAIGHT:
            return steps
    return STEPS[-1]


def bundles(lines, count):
    """For every strand, which bundle it is in. Those that go the same way all along are in one."""
    if len(lines) <= count:
        return np.arange(len(lines))
    pick = np.unique(np.linspace(0, lines.shape[1] - 1, min(8, lines.shape[1])).round().astype(int))
    what = (lines[:, pick] * np.linspace(1.4, 0.7, len(pick))[None, :, None]).reshape(len(lines), -1).astype(np.float32)
    root = np.floor(lines[:, 0] / 0.008).astype(int)
    order = np.lexsort((np.random.default_rng(7).random(len(lines)), root[:, 0], root[:, 1], root[:, 2]))
    middle = what[order[np.linspace(0, len(lines) - 1, count).round().astype(int)]]
    for turn in range(3):
        far = (middle ** 2).sum(1)
        mine = np.concatenate([(far - 2 * what[i:i + 4096] @ middle.T).argmin(1) for i in range(0, len(what), 4096)])
        if turn == 2:
            break
        many = np.bincount(mine, minlength=len(middle))
        some = many > 0
        middle = np.stack([np.bincount(mine, what[:, k], len(middle)) for k in range(what.shape[1])], 1)[some].astype(np.float32) / many[some, None]
    return np.unique(mine, return_inverse=True)[1]


def outward(at, middle):
    """Away from the head, and below it away from the line down through its middle."""
    away = at - np.stack([np.full(at.shape[:-1], middle[0]), np.full(at.shape[:-1], middle[1]), np.minimum(at[..., 2], middle[2])], -1)
    return away / np.linalg.norm(away, axis=-1, keepdims=True).clip(1e-6)


def ribbons(piece, middle, triangles):
    """Strands as a mesh: its points, its faces, where these are in the picture, and the point of a strand that each one is at."""
    coords = np.asarray(piece.calm, float)
    starts, many, order = chains(piece.obj.data)
    if not len(starts):
        raise SystemExit(f"{piece.obj.name}: the hair has no strands")
    steps = steps_for(coords, starts, many, order)
    which = along(starts, many, order, steps)
    lines = coords[which]
    mine = bundles(lines, max(60, round(triangles / (2 * (steps - 1)))))
    count = mine.max() + 1
    size = np.bincount(mine, minlength=count)
    mean = np.stack([np.bincount(mine, lines[:, t, k], count) / size for t in range(steps) for k in range(3)], 1).reshape(count, steps, 3)
    off = np.linalg.norm(lines - mean[mine], axis=2).sum(1)
    first = np.lexsort((off, mine))
    guide = first[np.searchsorted(mine[first], np.arange(count))]    # the strand in the middle of each bundle leads it
    line = lines[guide]
    # Which way it faces changes slowly, or each piece of it would catch the light by itself
    calm = line.copy()
    for _ in range(3):
        calm[:, 1:-1] = (calm[:, :-2] + 2 * calm[:, 1:-1] + calm[:, 2:]) / 4
    ahead = np.gradient(calm, axis=1)
    side = np.cross(outward(calm, middle), ahead)
    side /= np.linalg.norm(side, axis=2, keepdims=True).clip(1e-9)
    for t in range(1, steps):                            # a ribbon doesn't turn over on its way
        side[:, t] *= np.where((side[:, t] * side[:, t - 1]).sum(1) < 0, -1, 1)[:, None]
    aside = ((lines - line[mine]) * side[mine]).sum(2)
    wide = np.stack([np.sqrt(np.bincount(mine, aside[:, t] ** 2, count) / size) for t in range(steps)], 1)
    wide = np.clip(1.9 * wide, *WIDTH) * np.where(np.linspace(0, 1, steps) > 0.99, 0.75, 1)
    points = np.concatenate([line - side * wide[..., None], line + side * wide[..., None]], 1)
    k = np.arange(count)[:, None] * 2 * steps + np.arange(steps - 1)[None]
    faces = np.stack([k, k + steps, k + steps + 1, k + 1], -1).reshape(-1, 4)
    # Its front looks away from the head
    a, b, c = (points.reshape(-1, 3)[faces[:, i]] for i in (0, 1, 2))
    if (np.cross(b - a, c - b) * outward((a + c) / 2, middle)).sum(1).mean() < 0:
        faces = faces[:, ::-1]
    luck = np.random.default_rng(11)
    left = luck.integers(0, COLUMNS - 1, count) / COLUMNS + 0.004
    right = left + 1 / COLUMNS - 0.008
    turned = luck.random(count) < 0.5
    left, right = np.where(turned, right, left), np.where(turned, left, right)
    down = np.linspace(0.01, 0.99, steps)
    uvs = np.stack([np.concatenate([np.repeat(left[:, None], steps, 1), np.repeat(right[:, None], steps, 1)], 1), np.tile(np.concatenate([down, down]), (count, 1))], -1)
    near = np.concatenate([which[guide], which[guide]], 1)
    return points.reshape(-1, 3), faces, uvs.reshape(-1, 2), near.reshape(-1)


# -- the cap under it -------------------------------------------------------------------------------------------------
def head_of(skin, head, eyes):
    """What the lines on a head are counted from: the eyes, the top and the back. head: which points of the skin are on it."""
    at = skin.calm[head]
    eye = np.asarray(eyes, float).mean(0)
    top, back = at[:, 2].max(), at[at[:, 2] > eye[2] - 0.03, 1].max()
    return eye, top, back, np.array([0, (eye[1] + back) / 2, eye[2] + (top - eye[2]) * 0.35])


def grown(skin, head, frame):
    """The points of the skin where hair grows on nearly everybody."""
    eye, top, back, _ = frame
    far, high = (skin.calm[:, 1] - eye[1]) / (back - eye[1]), (skin.calm[:, 2] - eye[2]) / (top - eye[2])
    return head & (high > np.interp(far, LINE[:, 0], LINE[:, 1]))


def rooted(skin, head, roots):
    """The points of the skin with strands growing around them."""
    tree = KDTree(len(roots))
    for i, r in enumerate(roots):
        tree.insert(r, i)
    tree.balance()
    many = np.zeros(len(skin.calm))
    for i in np.flatnonzero(head):
        many[i] = len(tree.find_range(skin.calm[i], 0.006))
    return many >= max(2, 0.2 * np.median(many[many > 0])) if (many > 0).any() else many > 0


def under(skin, normals, where, trees):
    """Which of these points have hair over them."""
    out = np.zeros(len(skin.calm), bool)
    for i in np.flatnonzero(where):
        at, up = Vector(skin.calm[i]) + Vector(normals[i]) * 5e-4, Vector(normals[i])
        out[i] = any(t.ray_cast(at, up, 0.07)[0] is not None for t in trees)
    return out


def normals_of(skin):
    out = np.empty(len(skin.obj.data.vertices) * 3, np.float32)
    skin.obj.data.vertices.foreach_get("normal", out)
    return out.reshape(-1, 3)


def cap(skin, where):
    """The skin at these points once more, a little higher, and thinner toward its edge."""
    faces = [tuple(f.vertices) for f in skin.obj.data.polygons if where[list(f.vertices)].all()]
    if len(faces) < 20:
        return None
    used = np.unique(np.concatenate([np.array(f) for f in faces]))
    sides = {}
    for f in faces:
        for a, b in zip(f, (*f[1:], f[0])):
            sides[min(a, b), max(a, b)] = sides.get((min(a, b), max(a, b)), 0) + 1
    edge = np.unique([v for pair, n in sides.items() if n == 1 for v in pair])
    tree = KDTree(len(edge))
    for i, v in enumerate(edge):
        tree.insert(skin.calm[v], i)
    tree.balance()
    at = skin.calm[used]
    far = np.array([tree.find(p)[2] for p in at])
    new = np.full(len(skin.calm), -1)
    new[used] = np.arange(len(used))
    x = (at[:, 0] - at[:, 0].min()) / max(np.ptp(at[:, 0]), 1e-6)
    uvs = np.stack([1 - 1 / COLUMNS + 0.006 + x * (1 / COLUMNS - 0.012), np.clip(far / 0.016, 0.02, 0.98)], 1)
    return at + normals_of(skin)[used] * LIFT, [tuple(new[list(f)]) for f in faces], uvs, used


# -- its picture ------------------------------------------------------------------------------------------------------
def sheet():
    """Strands to put on ribbons, light and dark, with nothing between them. Roots are below, tips above."""
    known = bpy.data.images.get("hair strands")
    if known:
        return known
    luck, wide = np.random.default_rng(5), SHEET // COLUMNS
    out = np.zeros((SHEET, SHEET, 4), np.float32)
    out[..., :3] = 0.62
    v = np.arange(SHEET) / SHEET
    for column in range(COLUMNS - 1):
        for _ in range(95):
            x = wide * (0.5 + np.clip(luck.normal(0, 0.27), -0.47, 0.47)) + luck.uniform(-5, 5) * np.sin(luck.uniform(1, 5) * v + luck.uniform(0, 6))
            thick, end, bright = luck.uniform(1.6, 4.2), 1 - abs(luck.normal(0, 0.16)), luck.uniform(0.45, 1)
            half = thick / 2 * np.clip((end - v) / 0.22, 0, 1) ** 0.5 * np.clip((v - luck.uniform(-0.04, 0.05)) / 0.02, 0, 1)   # no hairline is cut with a ruler
            across = np.arange(wide)[None] - x[:, None]
            on = np.abs(across) < half[:, None]
            shine = bright * (1 - 0.25 * (across / np.maximum(half[:, None], 0.3)) ** 2)
            part = out[:, column * wide:(column + 1) * wide]
            part[on, :3], part[on, 3] = shine[on][:, None], 1
    lines = luck.uniform(0, 1, wide)
    part = out[:, -wide:]
    part[..., :3] = (0.5 + 0.22 * luck.uniform(0, 1, wide))[None, :, None]
    part[..., 3] = lines[None] < 0.15 + 1.1 * v[:, None]
    image = bpy.data.images.new("hair strands", SHEET, SHEET, alpha=True)
    image.alpha_mode = "CHANNEL_PACKED"
    image.pixels.foreach_set(out.ravel())
    image.update()
    image.pack()                                         # or a copy of it would be empty
    return image


def color_of(piece):
    """How the hair looks, in the numbers of a shader."""
    shown = body.shade(piece)
    return np.ones(3) * 0.1 if shown is None else body.linear(shown)


def material(name, color):
    made = bpy.data.materials.new(name)
    made.use_nodes = True
    tree, shader = made.node_tree, body.shader_of(made)
    picture, over = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeMix")
    picture.image = sheet()
    over.data_type, over.blend_type = "RGBA", "MULTIPLY"
    over.inputs[0].default_value = 1
    a, b = (next(s for s in over.inputs if s.identifier == i) for i in ("A_Color", "B_Color"))
    b.default_value = (*color, 1)
    tree.links.new(picture.outputs["Color"], a)
    tree.links.new(next(s for s in over.outputs if s.identifier == "Result_Color"), shader.inputs["Base Color"])
    tree.links.new(picture.outputs["Alpha"], shader.inputs["Alpha"])
    return made


def color_again(piece):
    """What was made for some hair takes the color that this hair has now."""
    for m in piece.obj.data.materials:
        over = next(n for n in m.node_tree.nodes if n.type == "MIX")
        next(s for s in over.inputs if s.identifier == "B_Color").default_value = (*color_of(piece.made_for), 1)


# -- all of it --------------------------------------------------------------------------------------------------------
def piece_of(name, made_for, points, faces, uvs, near, weights, moved):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(p) for p in points], [], [tuple(int(i) for i in f) for f in faces])
    layer, loops = mesh.uv_layers.new(name="UVMap"), np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    layer.uv.foreach_set("vector", np.asarray(uvs, np.float32)[loops].ravel())
    layer.active_render = True
    mesh.materials.append(material(name, color_of(made_for)))
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    out = body.Piece(obj, "hair", tint=made_for.tint)
    out.calm, out.made_for, out.weights = np.asarray(points, np.float32), made_for, weights[near]
    out.moved = {face: change[near] for face, change in moved.items()}
    return out


def ready(pieces, skin, skin_weights, weights_of, eyes, triangles):
    """
    Hair as a game can show it. Strands become ribbons, whatever has faces stays, and a cap comes under it.
    weights_of: what gives the weights of a piece. Returns the new list, and how much of where hair grows this hair covers.
    """
    head = skin_weights.argmax(1) == body.glb.BONES.index("head")
    if not head.any():
        return pieces, 0.0
    frame = head_of(skin, head, eyes)
    strands, solid = [p for p in pieces if not len(p.obj.data.polygons)], [p for p in pieces if len(p.obj.data.polygons)]
    out, where = list(solid), np.zeros(len(skin.calm), bool)
    want = np.array([len(chains(p.obj.data)[0]) ** 0.5 for p in strands])
    for p, share in zip(strands, want / want.sum() if len(want) else []):
        out.append(piece_of(f"{p.obj.name} Ribbons", p, *ribbons(p, frame[3], triangles * share), weights_of(p), p.moved))
        starts, many, order = chains(p.obj.data)
        roots = p.calm[order[starts]]
        where |= rooted(skin, head, roots[np.random.default_rng(2).permutation(len(roots))[:20_000]])
    grows = grown(skin, head, frame)
    if solid:
        trees = [BVHTree.FromPolygons([Vector(c) for c in p.calm], [f.vertices[:] for f in p.obj.data.polygons]) for p in solid]
        where |= under(skin, normals_of(skin), grows, trees)
    made = cap(skin, where)
    if made:
        points, faces, uvs, used = made
        out.append(piece_of("Hair Under", max(pieces, key=lambda p: len(p.obj.data.vertices)), points, faces, uvs, used, skin_weights, skin.moved))
    return out, float(where[grows].mean()) if grows.any() else 1.0

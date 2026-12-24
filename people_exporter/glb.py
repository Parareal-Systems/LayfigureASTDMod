"""Writes a person as a .glb file that And So They Did can move. Only needs numpy.

The game has one set of motions for everybody. They fit a body when its bones have the names, the parents and the turns
in bones.json, and lie at its own joints. Directions here are those of glTF: Y is up, and the person looks along +Z.
"""
import json
import os
import struct

import numpy as np

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bones.json"), encoding="utf-8") as _f:
    _table = json.load(_f)["bones"]
BONES = [b["name"] for b in _table]                     # parents come first
PARENT = [BONES.index(b["parent"]) if b["parent"] else -1 for b in _table]
FACES = ("smile", "frown", "open", "press", "wide", "brows_up", "brows_sad", "brows_down", "blink")
# The back and the shoulders keep the shape of their own body, and only turn like those of the motion
OWN_SHAPE = {"Root", "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r"}


def matrix(q):
    x, y, z, w = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def quaternion(m):
    """x, y, z, w of a turn. The largest of the four is found first, so that nothing is divided by almost zero."""
    four = np.array([[m[0, 0] - m[1, 1] - m[2, 2], m[0, 1] + m[1, 0], m[0, 2] + m[2, 0], m[2, 1] - m[1, 2]],
                     [0, m[1, 1] - m[0, 0] - m[2, 2], m[1, 2] + m[2, 1], m[0, 2] - m[2, 0]],
                     [0, 0, m[2, 2] - m[0, 0] - m[1, 1], m[1, 0] - m[0, 1]],
                     [0, 0, 0, m[0, 0] + m[1, 1] + m[2, 2]]])
    values, vectors = np.linalg.eigh(four, UPLO="U")
    q = vectors[:, -1]
    return q if q[3] >= 0 else -q


def between(a, b):
    """The shortest turn from one direction to another."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), a @ b
    if c < -0.99999:
        raise ValueError("two directions are opposite: the joints can't be right")
    x = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + x + x @ x / (1 + c)


def frame(along, across):
    """A turn that has its first axis along one direction and its second as near as possible to another."""
    x = along / np.linalg.norm(along)
    z = np.cross(x, across)
    z /= np.linalg.norm(z)
    return np.array([x, np.cross(z, x), z]).T


WHERE = {b["name"]: np.array(b["at"]) for b in _table}   # the body the motions were made for, in a T
TURN = {b["name"]: matrix(b["turn"]) for b in _table}


def turns(joints):
    """How every bone is turned at rest in a body with these joints."""
    out = {}
    for b, bone in enumerate(BONES):
        side, up = bone[-2:], BONES[PARENT[b]] if PARENT[b] >= 0 else None
        child = next((BONES[c] for c, p in enumerate(PARENT) if p == b), None)
        if bone in OWN_SHAPE:
            out[bone] = np.eye(3)
        elif bone.startswith("hand"):                    # where the fingers point, and where the thumb is
            fingers, thumb = "middle_01" + side, ("index_01" + side, "pinky_01" + side)
            out[bone] = (frame(joints[fingers] - joints[bone], joints[thumb[0]] - joints[thumb[1]])
                         @ frame(WHERE[fingers] - WHERE[bone], WHERE[thumb[0]] - WHERE[thumb[1]]).T)
        elif child is None:
            out[bone] = out[up]
        elif bone.split("_")[0] in ("thumb", "index", "middle", "ring", "pinky"):
            out[bone] = between(out["hand" + side] @ (WHERE[child] - WHERE[bone]), joints[child] - joints[bone]) @ out["hand" + side]
        else:
            out[bone] = between(WHERE[child] - WHERE[bone], joints[child] - joints[bone])
    return {bone: turn @ TURN[bone] for bone, turn in out.items()}


def smooth(points, triangles):
    """A direction for every point: the middle of those of its triangles, the large ones first."""
    n = np.cross(points[triangles[:, 1]] - points[triangles[:, 0]], points[triangles[:, 2]] - points[triangles[:, 0]])
    out = np.zeros_like(points, dtype=float)
    for c in range(3):
        np.add.at(out, triangles[:, c], n)
    long = np.linalg.norm(out, axis=1, keepdims=True)
    return np.where(long > 1e-12, out / long.clip(1e-12), [0.0, 1.0, 0.0])


class Writer:
    def __init__(self, joints):
        self.json = {"asset": {"version": "2.0", "generator": "LayfigureASTDMod"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
                     "skins": [], "materials": [], "textures": [], "images": [], "samplers": [{}], "accessors": [], "bufferViews": [], "buffers": [{}]}
        self.bin = bytearray()
        self.triangles = 0
        self._materials, self._pictures = {}, {}
        self._skeleton(joints)

    def _view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.json["bufferViews"].append({"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)} | ({"target": target} if target else {}))
        self.bin += data
        return len(self.json["bufferViews"]) - 1

    def _numbers(self, array, kind, code, target=None, bounds=False, **more):
        one = {"bufferView": self._view(array.tobytes(), target), "componentType": code, "count": len(array), "type": kind} | more
        if bounds:
            one |= {"min": array.min(0).tolist(), "max": array.max(0).tolist()}
        self.json["accessors"].append(one)
        return len(self.json["accessors"]) - 1

    def _change(self, change):
        """How far a face moves each point. Most of them stay where they are, and only the others are written."""
        at = np.flatnonzero(np.abs(change).max(1) > 2e-5).astype("<u4")
        if len(at) == 0:
            at = np.array([0], "<u4")
        values = change[at].astype("<f4")
        self.json["accessors"].append({
            "componentType": 5126, "count": len(change), "type": "VEC3", "min": np.minimum(values.min(0), 0).tolist(), "max": np.maximum(values.max(0), 0).tolist(),
            "sparse": {"count": len(at), "indices": {"bufferView": self._view(at.tobytes()), "componentType": 5125}, "values": {"bufferView": self._view(values.tobytes())}}})
        return len(self.json["accessors"]) - 1

    def _skeleton(self, joints):
        how = turns(joints)
        back = np.tile(np.eye(4), (len(BONES), 1, 1))
        for b, bone in enumerate(BONES):
            at, turn = joints[bone], how[bone]
            back[b, :3, :3], back[b, :3, 3] = turn.T, -turn.T @ at
            if PARENT[b] >= 0:
                up = BONES[PARENT[b]]
                at, turn = how[up].T @ (at - joints[up]), how[up].T @ turn
            children = [c for c, p in enumerate(PARENT) if p == b]
            self.json["nodes"].append({"name": bone, "translation": at.tolist(), "rotation": quaternion(turn).tolist()} | ({"children": children} if children else {}))
        self.json["scenes"][0]["nodes"].append(0)
        self.json["skins"].append({"joints": list(range(len(BONES))), "skeleton": 0,
                                   "inverseBindMatrices": self._numbers(back.transpose(0, 2, 1).reshape(-1, 16).astype("<f4"), "MAT4", 5126)})

    def _picture(self, data):
        if data not in self._pictures:
            self.json["images"].append({"bufferView": self._view(data), "mimeType": "image/webp"})
            self.json["textures"].append({"sampler": 0, "extensions": {"EXT_texture_webp": {"source": len(self.json["images"]) - 1}}})
            self._pictures[data] = len(self.json["textures"]) - 1
        return {"index": self._pictures[data]}

    def material(self, name, color=(1, 1, 1), roughness=0.7, picture=None, bumps=None, holes=False, both_sides=True, shine=None, metal=0.0):
        """A material whose name begins with "top." takes the color of the person's clothes in the game."""
        plain = {"baseColorFactor": [*map(float, color), 1.0], "metallicFactor": float(metal), "roughnessFactor": float(roughness)}
        if picture:
            plain["baseColorTexture"] = self._picture(picture)
        if shine:
            plain["metallicRoughnessTexture"] = self._picture(shine)
        self.json["materials"].append({"name": name, "pbrMetallicRoughness": plain, "doubleSided": both_sides} | ({"normalTexture": self._picture(bumps)} if bumps else {})
                                      | ({"alphaMode": "MASK", "alphaCutoff": 0.4} if holes else {}))
        self._materials[name] = len(self.json["materials"]) - 1

    def mesh(self, name, points, normals, triangles, uvs, weights, surfaces, faces=None):
        """
        triangles: three points each. uvs: a place in the picture for every corner of every triangle, from its top left.
        weights: a row for every point and a column for every bone. surfaces: material and which triangles have it.
        """
        top = np.argsort(-weights, 1)[:, :4]
        share = np.take_along_axis(weights, top, 1)
        share = share / share.sum(1, keepdims=True)
        whole = np.floor(share * 255).astype(int)
        whole[:, 0] += 255 - whole.sum(1)
        primitives = []
        for material, mine in surfaces:
            if not mine.any():
                continue
            # A point with two places in the picture becomes two points
            corners = np.concatenate([triangles[mine].reshape(-1, 1), np.round(uvs[mine].reshape(-1, 2) * 65536)], 1).astype(np.int64)
            pairs, order = np.unique(corners, axis=0, return_inverse=True)
            v, order = pairs[:, 0], order.reshape(-1)
            one = {"attributes": {
                "POSITION": self._numbers(points[v].astype("<f4"), "VEC3", 5126, 34962, True), "NORMAL": self._numbers(normals[v].astype("<f4"), "VEC3", 5126, 34962),
                "TEXCOORD_0": self._numbers((pairs[:, 1:] / 65536).astype("<f4"), "VEC2", 5126, 34962),
                "JOINTS_0": self._numbers(np.where(whole[v] > 0, top[v], 0).astype("u1"), "VEC4", 5121, 34962),
                "WEIGHTS_0": self._numbers(whole[v].astype("u1"), "VEC4", 5121, 34962, normalized=True)},
                "indices": self._numbers(order.astype("<u4"), "SCALAR", 5125, 34963), "material": self._materials[material]}
            if faces:
                one["targets"] = [{"POSITION": self._change(change[v])} for change in faces.values()]
            primitives.append(one)
            self.triangles += len(order) // 3
        if not primitives:
            return
        self.json["meshes"].append({"name": name, "primitives": primitives} | ({"extras": {"targetNames": list(faces)}, "weights": [0] * len(faces)} if faces else {}))
        self.json["nodes"].append({"name": name, "mesh": len(self.json["meshes"]) - 1, "skin": 0})
        self.json["scenes"][0]["nodes"].append(len(self.json["nodes"]) - 1)

    def save(self, path):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.json["buffers"][0]["byteLength"] = len(self.bin)
        if self.json["images"]:
            self.json["extensionsUsed"] = self.json["extensionsRequired"] = ["EXT_texture_webp"]
        text = json.dumps({k: v for k, v in self.json.items() if v != []}, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(self.bin)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(self.bin), b"BIN\0") + self.bin)

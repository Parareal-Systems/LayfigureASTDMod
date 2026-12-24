"""One of the game's own people (MakeHuman, CC0) in an empty scene, with the pictures that lie beside it."""
import os
import sys

import bpy

sys.dont_write_bytecode = True


def load(path, body):
    """body is the module of that name: the installed add-on and this folder both have one."""
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.import_scene.gltf(filepath=path)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    meshes = {o.name.split(".")[0]: o for o in arm.children_recursive if o.type == "MESH"}
    for material in {m for o in meshes.values() for m in o.data.materials}:
        kind, name = material.name.split(".")[:2]
        picture = os.path.join(os.path.dirname(os.path.abspath(path)), f"{kind}.{name}.webp")
        if os.path.exists(picture):
            node = material.node_tree.nodes.new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(picture)
            shader = body.shader_of(material)
            material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
            if kind in ("hair", "brows", "lashes"):
                material.node_tree.links.new(node.outputs["Alpha"], shader.inputs["Alpha"])
    meshes["Locks Hair"] = _strands(arm, meshes["Hair"])
    return arm, meshes


def _strands(arm, hair):
    """Hair as Layfigure has it: a hidden mesh of lines, and curves that show them."""
    top = max((hair.matrix_world @ v.co for v in hair.data.vertices), key=lambda c: c.z)
    at, lines = [], []
    for i in range(60):
        x = (i - 30) * 0.002
        lines += [(len(at) + k, len(at) + k + 1) for k in range(7)]
        at += [(top.x + x, top.y + k * 0.01, top.z + 0.005 - k * k * 0.001) for k in range(8)]
    mesh, curves = bpy.data.meshes.new("Locks Hair"), bpy.data.hair_curves.new("Locks Hair Strands")
    mesh.from_pydata(at, lines, [])
    curves.add_curves([8] * 60)
    curves.points.foreach_set("position", [c for point in at for c in point])
    mesh.materials.append(hair.data.materials[0])
    curves.materials.append(bpy.data.materials.new("Drawn Strands"))
    source, shown = bpy.data.objects.new("Locks Hair", mesh), bpy.data.objects.new("Locks Hair Strands", curves)
    for o in (source, shown):
        bpy.context.scene.collection.objects.link(o)
        o.parent = arm
    source.hide_viewport = source.hide_render = True
    return source

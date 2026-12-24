"""How much of the front of a body looks into the clothes from inside, where skin should be. Nobody has to look at it.

    blender -b --factory-startup --python tests/gaps.py -- BODY.glb [MORE.glb]
"""
import os
import sys

import bpy
from mathutils import Vector

for path in sys.argv[sys.argv.index("--") + 1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    neck, left = (arm.matrix_world @ arm.pose.bones[b].head for b in ("neck_01", "upperarm_l"))
    graph = bpy.context.evaluated_depsgraph_get()
    seen, inside = 0, 0
    for up in (0.0, 0.25, 0.5):                          # from straight ahead and from above, as the camera of the game
        for x in range(-40, 41):
            for z in range(-60, 21):
                at = Vector((left.x * x / 40, neck.y, neck.z + z * 0.003))
                way = Vector((0, 1, -up)).normalized()
                hit, _, normal, _, what, _ = bpy.context.scene.ray_cast(graph, at - way * 1.5, way)
                if hit and what.type == "MESH" and "air" not in what.name:
                    seen += 1
                    inside += normal.dot(way) > 0 and what.name.split(".")[0] not in ("Body", "Head")
    print(f"GAPS {os.path.basename(path)}: {inside} of {seen} rays, {inside / max(seen, 1):.2%}", flush=True)

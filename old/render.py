"""Renders one resident's portrait in every mood, from a Genesis 9 figure with Layfigure's face controls.

    LAYFIGURE_PATH=../Layfigure/Layfigure LAYFIGURE_LIBRARY=/path/to/LayfigureLibrary \\
        blender -b --factory-startup --python tools/portraits/render.py -- OUT --figure "/People/.../Somebody.duf" [--wear "/People/.../Hair.duf" ...]

Put the pictures in the game's user folder, as portraits/ID/MOOD.png, and that person shows them. The figure stays in
its library: only pictures come out. They are not for git, and not for any AI tool (CLAUDE.md).
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.abspath(os.environ["LAYFIGURE_PATH"]))
import layfigure  # noqa: E402
from layfigure.bl import runtime, speech  # noqa: E402
from layfigure.bl.common import figure_of  # noqa: E402

# The table in docs/design/02-simulation.md: the game's mood, Layfigure's face and its strength
MOODS = {"calm": ("NONE", 0), "happy": ("HAPPY", 1), "tender": ("HAPPY", 0.4), "sad": ("SAD", 1), "angry": ("ANGRY", 1),
         "worried": ("SCARED", 0.5), "startled": ("SURPRISED", 1), "put_off": ("DISGUSTED", 1)}
BASE = "/People/Genesis 9/Anatomy/Daz Originals/Base Anatomy/Genesis 9 "


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("out")
    ask.add_argument("--figure", required=True)
    ask.add_argument("--wear", action="append", default=[])
    ask.add_argument("--size", type=int, default=320)
    asked = ask.parse_args(sys.argv[sys.argv.index("--") + 1:])

    layfigure.register()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.layfigure.scan()
    bpy.ops.layfigure.load(path=asked.figure)
    arm = figure_of(bpy.context.active_object)
    for path in (BASE + "Eyes.duf", BASE + "Mouth.duf", *asked.wear):
        bpy.context.view_layer.objects.active = arm
        bpy.ops.layfigure.load(path=path)
    bpy.context.view_layer.objects.active = arm

    scene = bpy.context.scene
    scene.world = scene.world or bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.8, 0.77, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    for energy, turn in ((3.2, (55, 0, 35)), (1.2, (70, 0, -50)), (1.5, (60, 0, 180))):
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy, sun.rotation_euler = energy, [math.radians(a) for a in turn]
        scene.collection.objects.link(sun)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.lens = camera, 85
    face = arm.matrix_world @ arm.pose.bones["head"].head + Vector((0, 0, 0.07))
    camera.location = face + Vector((-0.18, -1.0, 0.03))
    camera.rotation_euler = (face - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = asked.size

    os.makedirs(asked.out, exist_ok=True)
    known = {m.name: m.raw for m in arm.layfigure.morphs}
    for mood, (emotion, strength) in MOODS.items():
        dials, *_ = speech.emotion_settings(arm, emotion, strength)
        if emotion != "NONE" and not dials:
            raise SystemExit(f"{asked.figure}: no face controls for {emotion}")
        runtime.set_values(arm, {d: known[d] + v for d, v in dials.items()})
        scene.render.filepath = os.path.join(asked.out, mood + ".png")
        bpy.ops.render.render(write_still=True)
        runtime.set_values(arm, {d: known[d] for d in dials})
        print(f"PORTRAIT {mood}: {len(dials)} face controls")


main()

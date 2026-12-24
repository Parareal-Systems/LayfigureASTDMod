"""People for And So They Did: writes a figure of the open scene as a mod that the game reads on any computer.

This folder is the Blender extension. convert.py beside it uses the same parts from the command line. Nothing here needs
Blender before register() is called, so that check.py runs without it.
"""


def register():
    from . import ui
    ui.register()


def unregister():
    from . import ui
    ui.unregister()

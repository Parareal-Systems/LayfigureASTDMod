"""Finds the add-on Layfigure, whatever it is called in this Blender: an installed extension has a longer name."""
import importlib
import sys


def name():
    return next((n for n, m in list(sys.modules.items()) if (n == "layfigure" or n.endswith(".layfigure")) and hasattr(m, "register")), None)


def part(path):
    """One of its modules, such as bl.runtime."""
    if name() is None:
        raise SystemExit("The add-on Layfigure isn't switched on in this Blender. Figures of the store need it")
    return importlib.import_module(f"{name()}.{path}")


def loaded(arm):
    """Whether Layfigure made this figure. Any other body has to have the game's own bones."""
    return name() is not None and hasattr(arm, "layfigure") and bool(arm.layfigure.is_figure and arm.layfigure.figure_path)

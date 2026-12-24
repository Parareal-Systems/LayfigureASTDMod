"""Puts the iris where the eye is, and the white of the eye behind it.

The picture of an eye is made of layers on a square sheet. In a Layfigure without keep_layers() two things go wrong with them:

- The iris often comes as a picture of only the upper half of the sheet. Layfigure stretches it over all of the sheet, or
  cuts the sheet down to it, and then the middle of the eye is white. Of the 1092 layered pictures in the library this was
  tried on, that happens to 168, all of them eyes.
- The white and the iris can be put on one after the other. Each has a picture of its own for the same place, so the second
  takes the first away. The presets with both in them have the iris over the white, and so do we.

mend() changes that in the running Blender only, and none of Layfigure's files. Eyes put on before it stay as they are.
A Layfigure that does both by itself has keep_layers(), and is left alone. Take this file out when nobody has an older one.
"""
import os
import threading

import numpy as np

from . import link

_lock = threading.RLock()
_white, _iris = {}, {}                                  # the layers put on last, by what the picture is called


def _size(path):
    try:
        import OpenImageIO as oiio
    except ImportError:
        from PIL import Image
        with Image.open(path) as image:
            return image.size
    source = oiio.ImageInput.open(path)
    if source is None:
        raise OSError(f"{path}: {oiio.geterror()}")
    spec = source.spec()
    source.close()
    return spec.width, spec.height


def on_sheet(pixels, wide, high):
    """The picture at its own size in the upper left of an empty sheet."""
    out = np.zeros((high, wide, pixels.shape[2]), pixels.dtype)
    rows, columns = min(high, pixels.shape[0]), min(wide, pixels.shape[1])
    out[:rows, :columns] = pixels[:rows, :columns]
    return out


def _whole(entry, find):
    """The picture with everything an eye needs, the size of its sheet, and which files fill only a part of that."""
    wide, high = (int(n) for n in (entry.get("map_size") or (0, 0)))
    maps = [m for m in entry.get("map") or () if m.get("active", True) and (m.get("url") or m.get("color"))]
    pictures = [m for m in maps if m.get("url")]
    if len(maps) < 2 or wide < 1 or high < 1 or not all(find(m) for m in pictures):
        return entry, wide, high, set()

    def part(m):                                         # one of the same shape is only a smaller picture of the whole sheet
        w, h = _size(find(m))
        return not m.get("xoffset") and not m.get("yoffset") and w * high != h * wide and w <= wide and h <= high
    over = [m for m in pictures if part(m)]
    name = entry.get("id", "")
    if name.lower().startswith("eye"):
        under = [m for m in pictures if m not in over and "sclera" in os.path.basename(find(m)).lower()]
        if over and len(over) == len(pictures):
            _iris[name] = over
            under = _white.get(name, [])
            entry = entry | {"map": [m for m in maps if m not in over] + under + over}
        elif under and len(under) == len(pictures):
            _white[name] = under
            over = _iris.get(name, [])
            entry = entry | {"map": maps + over}
        elif over and under:
            _iris[name], _white[name] = over, under
    return entry, wide, high, {find(m) for m in over}


def mend():
    """Does nothing without Layfigure, or when it was done before."""
    if link.name() is None:
        return
    scene = link.part("dson.scene")
    if not all(hasattr(scene, n) for n in ("_layered_image", "_composite", "_url_path", "cache_root")) or hasattr(scene._layered_image, "first") or hasattr(scene, "keep_layers"):
        return
    first = scene._layered_image

    def layered(lib, entry):
        whole, wide, high, small = _whole(entry, lambda m: lib.resolve(scene._url_path(m["url"])))
        if not small:
            return first(lib, entry)
        with _lock:
            root, composite = scene.cache_root, scene._composite
            scene.cache_root = lambda: os.path.join(root(), "sheets")       # not the ones it has made before
            scene._composite = lambda layers, out, read, write: composite(
                layers, out, lambda path: on_sheet(read(path), wide, high) if path in small else read(path), write)
            try:
                return first(lib, whole)
            finally:
                scene.cache_root, scene._composite = root, composite

    layered.first = first
    scene._layered_image = layered


def unmend():
    if link.name() is not None:
        scene = link.part("dson.scene")
        scene._layered_image = getattr(scene._layered_image, "first", scene._layered_image)

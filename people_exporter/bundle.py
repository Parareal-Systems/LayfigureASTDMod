"""The mod around the bodies: its card, where everything is from, and the .zip that goes to another computer."""
import datetime
import json
import os
import re
import zipfile

ID = "layfigure_people"
NAME = "Layfigure People"
# Figures of the store are the work of their makers, and nobody may hand them on
PRIVATE = "Only for whoever made it, on their own computers. Don't pass it on"
CARD, SOURCES = "mod.json", "_sources.json"             # the game leaves names with _ alone
OURS = re.compile(r"mod\.json|_sources\.json|closets/[a-z][a-z0-9_]*(\.json|/[a-z0-9][a-z0-9_]*\.(glb|webp))|people/[a-z][a-z0-9_]*\.glb|portraits/[a-z][a-z0-9_]*/[a-z_]+\.png")
MOST = 200_000_000                                       # bytes in one file: the game reads no larger ones


def no_repository(folder):
    """What comes out belongs to its makers. It must not slip into a repository and from there to everybody."""
    at = os.path.abspath(folder)
    while True:
        git = os.path.join(at, ".git")                   # an empty folder with that name is none; a worktree has a file
        if os.path.isfile(git) or os.path.isfile(os.path.join(git, "HEAD")):
            raise SystemExit(f"{folder} is inside the repository {at}. Take a folder outside of it: what comes out is not for passing on")
        if at == os.path.dirname(at):
            return
        at = os.path.dirname(at)


def _read(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write(path, what):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(what, f, indent=2, ensure_ascii=False)


def after(version):
    """The number for the next one: 1.0 becomes 1.1."""
    start, last = re.fullmatch(r"(.*?)(\d*)", version).groups()
    return f"{start}{int(last) + 1}" if last else f"{version or '1'}.1"


def card(mod, name=NAME, maker="", license=PRIVATE, id=ID, about="Other bodies and faces for people of the town."):
    """The mod.json. Every change gets a new number, so that everybody can tell which one they have."""
    os.makedirs(mod, exist_ok=True)
    before = _read(os.path.join(mod, CARD))
    _write(os.path.join(mod, CARD), {
        "id": id, "name": name.strip() or NAME, "version": after(before["version"]) if before else "1.0", "maker": maker.strip() or "Somebody",
        "license": license.strip() or PRIVATE, "format": 1, "about": about})


def note_sources(mod, who, files, license):
    path = os.path.join(mod, SOURCES)
    _write(path, _read(path) | {who: {"files": files, "license": license, "date": datetime.date.today().isoformat(),
                                      "changes": "fewer triangles and bones, smaller pictures, faces as shapes, skin under clothes left out"}})


def inside(path):
    """The card and the people of a bundle that is there already."""
    try:
        with zipfile.ZipFile(path) as z:
            names = {n.replace("\\", "/") for n in z.namelist()}
            root = min((n[:-len(CARD)] for n in names if n.split("/")[-1] == CARD and n.count("/") < 2), key=len, default=None)
            if root is None:
                raise SystemExit(f"{path} is there already, and it is no mod. Take another name")
            return json.loads(z.read(root + CARD)), sorted(n[len(root) + 7:-4] for n in names if n.startswith(root + "people/") and n.endswith(".glb")), root
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        raise SystemExit(f"{path} is there already, and it can't be read ({e}). Take another name") from None


def unpack(path, folder):
    """Only what this tool writes itself. A bundle with anything else in it isn't ours to change."""
    _, _, root = inside(path)
    with zipfile.ZipFile(path) as z:
        for entry in z.infolist():
            name = entry.filename.replace("\\", "/")
            if entry.is_dir():
                continue
            name = name[len(root):] if name.startswith(root) else ""
            if not OURS.fullmatch(name) or entry.file_size > MOST:
                raise SystemExit(f"{path} has {entry.filename} in it, which this tool didn't write. Take another name for the new bundle")
            to = os.path.join(folder, *name.split("/"))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with z.open(entry) as source, open(to, "wb") as out:
                out.write(source.read(MOST))


def pack(mod, path):
    """One .zip with the folder in it. It takes the place of the old one only when it is whole."""
    with open(os.path.join(mod, CARD), encoding="utf-8") as f:
        root = json.load(f)["id"]
    names = sorted(os.path.relpath(os.path.join(at, f), mod).replace(os.sep, "/") for at, _, files in os.walk(mod) for f in files)
    names = [n for n in names if OURS.fullmatch(n)]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with zipfile.ZipFile(path + ".new", "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            z.write(os.path.join(mod, *name.split("/")), f"{root}/{name}")
    os.replace(path + ".new", path)
    return names

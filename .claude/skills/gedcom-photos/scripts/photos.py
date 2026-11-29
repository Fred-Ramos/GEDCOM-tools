"""
Add a person's photo (a screenshot, a scan, any image) to a GEDCOM JSON tree and its .zip.

    python3 photos.py find TREE.json "maria 1961"            # who is it? (name words, optional year)
    python3 photos.py info IMAGE                              # image size, to choose a crop box
    python3 photos.py crop IMAGE [--box X0,Y0,X1,Y1] --out P.jpg  # preview the portrait
    python3 photos.py add TREE.json @I0001@ IMAGE [--box X0,Y0,X1,Y1] [--replace | --extra] [--name FILE]

Every photo becomes the same: the largest 4:5 portrait that fits in the image (or in --box, pixels of
the source image, e.g. one person of a group), centred, trimmed off the longer side, and scaled to
600 x 750. Nothing is padded: the screenshot must leave some room around the head.
`add` saves it as JPEG (the format the app's .ftz uses for faces) as <photo folder>/<ID>.jpg
(e.g. FamilyTree_photos/I0001.jpg, the folder the tree already uses), links it to the person
(OBJE -> FILE -> FORM jpg) and rewrites TREE.json and TREE.zip (.ged + all photos).
A person who already has a photo needs --replace (the new one replaces it) or --extra (kept as a
second photo; the book and the .ftz show the first). Needs Pillow (pip install pillow).
"""
import argparse
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO_ROOT / "src"))
from gedcom_tools.converter import collect_photos, name_parts, photo_links, write_outputs  # noqa: E402

ASPECT = 4 / 5            # width / height of the book's portrait frame
OUT_SIZE = (600, 750)     # every photo ends up exactly this size
QUALITY = 87


def as_list(v):
    return v if isinstance(v, list) else [] if v is None else [v]


def norm(text):
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", " ", text)


def ref(v):
    return v.get("_PREF") if isinstance(v, dict) else v


def year(event):
    e = as_list(event)
    e = e[0] if e else None
    date = e.get("DATE") if isinstance(e, dict) else None
    found = re.findall(r"\d{3,4}", str(date or ""))
    return found[-1] if found else ""


def describe(tree, p):
    people = {x["_PDEF"]: x for x in tree.get("INDI", [])}
    fams = {f["_PDEF"]: f for f in tree.get("FAM", [])}
    name = lambda x: " ".join(" ".join(name_parts(x.get("NAME", ""))).split()) or "(no name)"
    years = f"{year(p.get('BIRT'))}-{year(p.get('DEAT'))}".strip("-")
    parents, spouses = [], []
    for fc in as_list(p.get("FAMC")):
        f = fams.get(ref(fc), {})
        parents += [name(people[ref(f[t])]) for t in ("HUSB", "WIFE") if ref(f.get(t)) in people]
    for fs in as_list(p.get("FAMS")):
        f = fams.get(ref(fs), {})
        spouses += [name(people[ref(f[t])]) for t in ("HUSB", "WIFE")
                    if ref(f.get(t)) in people and ref(f.get(t)) != p["_PDEF"]]
    photos = [f.get("_NAME") if isinstance(f, dict) else f
              for o in as_list(p.get("OBJE")) if isinstance(o, dict) for f in as_list(o.get("FILE"))]
    return (f"{p['_PDEF']}  {name(p)}" + (f" ({years})" if years else "") +
            (f" | parents: {', '.join(parents)}" if parents else "") +
            (f" | spouse: {', '.join(spouses)}" if spouses else "") +
            (f" | photo: {', '.join(photos)}" if photos else ""))


def portrait_box(size, box=None):
    """The largest 4:5 rectangle inside the image (or inside `box`), centred: the longer side is trimmed."""
    x0, y0, x1, y1 = box if box else (0, 0, *size)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(size[0], x1), min(size[1], y1)
    w, h = x1 - x0, y1 - y0
    if w / h > ASPECT:
        cut = w - h * ASPECT
        x0, x1 = x0 + cut / 2, x1 - cut / 2
    else:
        cut = h - w / ASPECT
        y0, y1 = y0 + cut / 2, y1 - cut / 2
    return tuple(round(v) for v in (x0, y0, x1, y1))


def make_jpeg(image_path, box=None):
    """The portrait as JPEG bytes, always OUT_SIZE; returns (bytes, notes)."""
    from PIL import Image, ImageOps
    notes = []
    with Image.open(image_path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "L"):
            flat = Image.new("RGB", im.size, "white")
            flat.paste(im, mask=im.getchannel("A") if "A" in im.getbands() else None)
            im = flat
        crop = im.convert("RGB").crop(portrait_box(im.size, box))
        if OUT_SIZE[0] / crop.size[0] > 2:
            notes.append(f"enlarged {OUT_SIZE[0] / crop.size[0]:.1f}x: the source is small, the photo may look soft")
        photo = crop.resize(OUT_SIZE, Image.LANCZOS)
        out = io.BytesIO()
        photo.save(out, "JPEG", quality=QUALITY, optimize=True)
        return out.getvalue(), notes


def parse_box(text):
    if not text:
        return None
    parts = [int(round(float(v))) for v in text.replace(" ", "").split(",")]
    if len(parts) != 4 or parts[2] <= parts[0] or parts[3] <= parts[1]:
        sys.exit("a box is X0,Y0,X1,Y1 in pixels of the source image, with X1 > X0 and Y1 > Y0")
    return parts


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find"); f.add_argument("tree"); f.add_argument("query")
    i = sub.add_parser("info"); i.add_argument("image")
    c = sub.add_parser("crop"); c.add_argument("image"); c.add_argument("--box"); c.add_argument("--out", required=True)
    a = sub.add_parser("add"); a.add_argument("tree"); a.add_argument("person"); a.add_argument("image")
    a.add_argument("--box"); a.add_argument("--name", help="file name inside the photo folder (default <ID>.jpg)")
    g = a.add_mutually_exclusive_group(); g.add_argument("--replace", action="store_true"); g.add_argument("--extra", action="store_true")
    args = ap.parse_args()

    if args.cmd == "info":
        from PIL import Image
        with Image.open(args.image) as im:
            print(f"{args.image}: {im.size[0]} x {im.size[1]} px, {im.format} {im.mode}")
        return
    if args.cmd == "crop":
        data, notes = make_jpeg(args.image, parse_box(args.box))
        Path(args.out).write_bytes(data)
        print(f"Preview written: {args.out} ({OUT_SIZE[0]} x {OUT_SIZE[1]} px, {len(data) // 1024} KB)"
              + "".join(f"; {n}" for n in notes))
        return

    tree_path = Path(args.tree)
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    if args.cmd == "find":
        words = norm(args.query).split()
        hits = []
        for p in tree.get("INDI", []):
            names = " ".join(n.get("_NAME", "") if isinstance(n, dict) else str(n) for n in as_list(p.get("NAME")))
            text = norm(names) + f" {year(p.get('BIRT'))} {year(p.get('DEAT'))}"
            if all(re.search(rf"\b{re.escape(w)}", text) for w in words):
                hits.append(describe(tree, p))
        print(f"{len(hits)} match(es) for {args.query!r}:")
        for h in hits[:40]:
            print("  " + h)
        return

    # add
    person = next((p for p in tree.get("INDI", []) if p.get("_PDEF") == args.person), None)
    if not person:
        sys.exit(f"No person {args.person} in {tree_path.name}")
    if person.get("OBJE") and not (args.replace or args.extra):
        sys.exit(f"{args.person} already has a photo: use --replace or --extra.\n  " + describe(tree, person))
    photos = collect_photos(str(tree_path), tree)
    links = photo_links(tree)
    folder = links[0].rsplit("/", 1)[0] if links and "/" in links[0] else tree_path.stem + "_photos"
    file_name = args.name or args.person.strip("@") + ".jpg"
    if not file_name.lower().endswith((".jpg", ".jpeg")):
        file_name += ".jpg"
    link = f"{folder}/{file_name}"
    data, notes = make_jpeg(args.image, parse_box(args.box))
    new = {"FILE": {"_NAME": link, "FORM": "jpg"}}
    old = as_list(person.get("OBJE"))
    objs = [new] + old[1:] if args.replace else (old + [new] if args.extra else [new])
    link_of = lambda o: json.dumps(o.get("FILE") if isinstance(o, dict) else o, sort_keys=True)
    seen, person["OBJE"] = set(), []
    for o in objs:                                       # never the same file twice
        if link_of(o) not in seen:
            seen.add(link_of(o))
            person["OBJE"].append(o)
    if len(person["OBJE"]) == 1:
        person["OBJE"] = person["OBJE"][0]
    photos[link] = data
    # Only the photos the tree still links to go into the zip.
    photos = {k: v for k, v in photos.items() if k in photo_links(tree)}
    missing = [l for l in photo_links(tree) if l not in photos]
    print(f"{args.person}: {link} ({OUT_SIZE[0]} x {OUT_SIZE[1]} px, {len(data) // 1024} KB)" + "".join(f"; {n}" for n in notes)
          + (" replaces the previous photo" if args.replace else " added as an extra photo" if args.extra else ""))
    print(write_outputs(str(tree_path.with_suffix("")), tree, photos))
    if missing:
        print("WARNING: linked photos not found:", ", ".join(missing))


if __name__ == "__main__":
    main()

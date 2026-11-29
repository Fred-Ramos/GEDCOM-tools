"""
Rename place texts in a tree: every PLAC whose whole text is a key of the map gets the new text
(its MAP coordinates stay). Used to unify spellings of one place ("Exemplo de Baixo" / "Exemplo
d. Baixo") or fix a text, after the user agreed to the changes.

The map is a JSON file {"old text": "new text"}. coords.json gets each new text as a key (a copy of
the old entry when the new text had none). If the old and new texts both have coordinates and they
differ, nothing is written: settle coords.json first. The tree is updated in place (.json + .zip);
the previous .json is kept once as TREE_places/before_renames.json.

Usage:
    python3 rename_places.py TREE.json --map RENAMES.json [--dry-run]
"""
import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "src"))
from places_lib import as_list, load_coords, place_name, walk_places  # noqa: E402
from gedcom_tools.converter import collect_photos, write_outputs  # noqa: E402


def same_place(a, b):
    return (a.get("lat"), a.get("lon"), bool(a.get("skip"))) == (b.get("lat"), b.get("lon"), bool(b.get("skip")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tree")
    ap.add_argument("--map", required=True, help='JSON file {"old text": "new text"}')
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    tree_path = Path(args.tree)
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    renames = {k: v for k, v in json.loads(Path(args.map).read_text(encoding="utf-8")).items() if k != v}
    folder = tree_path.with_name(tree_path.stem + "_places")
    coords = load_coords(folder)

    conflicts = [f"{old!r} {coords[old]} vs {new!r} {coords[new]}" for old, new in renames.items()
                 if old in coords and new in coords and not same_place(coords[old], coords[new])]
    if conflicts:
        print("Different coordinates for old and new text - nothing written:")
        for c in conflicts:
            print("  -", c)
        sys.exit(1)

    used = Counter()
    for _, _, node, key in walk_places(tree):
        values = []
        for value in as_list(node[key]):
            new = renames.get(place_name(value))
            if new:
                used[place_name(value)] += 1
                value = {**value, "_NAME": new} if isinstance(value, dict) else new
            values.append(value)
        node[key] = values if isinstance(node[key], list) else values[0]
    for old, new in sorted(renames.items()):
        print(f"  {old!r} -> {new!r}  ({used[old]} uses)")
    unused = [old for old in renames if not used[old]]
    print(f"{len(renames) - len(unused)} texts renamed, {sum(used.values())} uses" +
          (f"; not in the tree: {unused}" if unused else ""))
    if args.dry_run:
        print("Dry run: nothing written.")
        return

    for old, new in renames.items():
        if old in coords and new not in coords:
            coords[new] = dict(coords[old])
    backup = folder / "before_renames.json"
    if not backup.exists():
        folder.mkdir(exist_ok=True)
        shutil.copyfile(tree_path, backup)
        print(f"Previous tree kept as {backup}")
    (folder / "coords.json").write_text(json.dumps(coords, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(write_outputs(str(tree_path.with_suffix("")), tree, collect_photos(str(tree_path), tree)))


if __name__ == "__main__":
    main()

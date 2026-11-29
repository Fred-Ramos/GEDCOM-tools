"""
Add the country at the end of every place text that has none ("Sé, Exemplo" -> "Sé, Exemplo, Portugal").

The country of a place comes from TREE_places/coords.json:
- the entry's "country", when one was written by hand (a place without coordinates, or a correction);
  "country": "" means "leave this place without a country";
- otherwise the country of the GeoNames town nearest to the entry's coordinates (web/towns, offline),
  named with --names (ISO code = name in the tree's language).
A text that already ends with a country (a --names value, or a coords.json entry of level "country")
is left alone. Places that get no country are listed with the reason.

coords.json gets the new texts as keys, and every changed entry records its "country" (the old keys
stay, so a tree that still has the old text gets the same answers). The tree is updated in place
(.json + .zip); the previous .json is kept once as TREE_places/before_countries.json.

Usage:
    python3 add_countries.py TREE.json --names PT=Portugal,BR=Brasil [--dry-run] [--list]
"""
import argparse
import json
import math
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))
from places_lib import as_list, load_coords, place_name, walk_places  # noqa: E402
from gedcom_tools.converter import collect_photos, write_outputs  # noqa: E402

TOWNS = REPO / "web" / "towns"
FAR_KM = 30          # a nearest town further than this is reported for checking
BORDER_KM = 25       # another country's town this close (or under twice the distance): near a border


def norm(text):
    text = unicodedata.normalize("NFD", str(text)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def js_value(path):
    """The data literal of a web/towns file: `const X = <JSON>;` up to the module line."""
    text = path.read_text(encoding="utf-8")
    start = text.index("= ", text.index("const ")) + 2
    end = text.rindex(";", 0, text.index("if (typeof module"))
    return json.loads(text[start:end])


class Towns:
    """Nearest GeoNames town (1,000+ inhabitants) to a point, from the book's town files."""

    def __init__(self):
        self.cells = defaultdict(set)
        for cc, cells in js_value(TOWNS / "index.js").items():
            for c in cells:
                self.cells[c].add(cc)
        self.files = {}

    def towns(self, cc):
        if cc not in self.files:
            self.files[cc] = js_value(TOWNS / f"{cc}.js")
        return self.files[cc]

    def nearest(self, lat, lon):
        """(country code, town name, km, other country or None) or None. The other country is one whose
        nearest town is almost as close: the place may be near a border, so it must be checked."""
        row, col = math.floor(lat / 2) + 45, math.floor(lon / 2) + 90
        for reach in (1, 2, 4):
            countries = set()
            for dr in range(-reach, reach + 1):
                for dc in range(-reach, reach + 1):
                    countries |= self.cells.get((row + dr) * 180 + (col + dc) % 180, set())
            per_country = []
            for cc in countries:
                towns = [(km(lat, lon, tlat / 100, tlon / 100), name) for name, tlat, tlon, *_ in self.towns(cc)]
                if towns:
                    per_country.append((*min(towns), cc))
            if per_country:
                per_country.sort()
                (d, name, cc), rest = per_country[0], per_country[1:]
                other = rest[0][2] if rest and rest[0][0] < max(BORDER_KM, 2 * d) else None
                return cc, name, d, other
        return None


def km(lat1, lon1, lat2, lon2):
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371 * math.hypot(x, math.radians(lat2 - lat1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tree")
    ap.add_argument("--names", required=True, help="ISO codes and country names, e.g. PT=Portugal,BR=Brasil")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list", action="store_true", help="print every change, not only a summary")
    args = ap.parse_args()
    names = dict(kv.split("=", 1) for kv in args.names.split(",") if "=" in kv)
    tree_path = Path(args.tree)
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    folder = tree_path.with_name(tree_path.stem + "_places")
    coords = load_coords(folder)
    known = {norm(n) for n in names.values()} | {norm(k) for k, c in coords.items() if c.get("level") == "country"}

    towns = Towns()
    decided = {}            # place text -> (country or None, note)
    uses = Counter()
    for _, _, node, key in walk_places(tree):
        for value in as_list(node[key]):
            text = place_name(value)
            uses[text] += 1
            if text in decided:
                continue
            c = coords.get(text, {})
            last = norm(text.split(",")[-1])
            if last in known or any(last.endswith(" " + k) for k in known):   # also "City Country" without a comma
                decided[text] = (None, "already has a country")
            elif "country" in c:
                decided[text] = (c["country"] or None, "coords.json" if c["country"] else "coords.json: no country")
            elif isinstance(c.get("lat"), (int, float)):
                found = towns.nearest(c["lat"], c["lon"])
                if not found:
                    decided[text] = (None, "no town near the coordinates")
                elif found[0] not in names:
                    decided[text] = (None, f"nearest town {found[1]} is in {found[0]}: add {found[0]}=<name> to --names")
                else:
                    far = (f" - CHECK: {found[2]:.0f} km away" if found[2] > FAR_KM else
                           f" - CHECK: near the border with {found[3]}" if found[3] else "")
                    decided[text] = (names[found[0]], f"near {found[1]} ({found[2]:.0f} km){far}")
            else:
                decided[text] = (None, "no coordinates: write \"country\" in coords.json (\"\" for none)")

    changes = {t: f"{t}, {c}" for t, (c, _) in decided.items() if c}
    by_country = Counter()
    for t, new in changes.items():
        by_country[decided[t][0]] += uses[t]
    print(f"{len(changes)} of {len(decided)} places get a country ({sum(by_country.values())} uses):")
    for country, n in by_country.most_common():
        print(f"  {country}: {sum(1 for t in changes if decided[t][0] == country)} places, {n} uses")
    shown = [(t, n) for t, (c, n) in decided.items() if args.list or "CHECK" in n or (not c and n != "already has a country")]
    if shown:
        print("Changes and places without a country:" if args.list else "To check, and places without a country:")
        for t, note in sorted(shown):
            print(f"  {t!r} -> {changes.get(t, '(unchanged)')!r}   [{note}]")
    if args.dry_run:
        print("Dry run: nothing written.")
        return

    for _, _, node, key in walk_places(tree):
        values = []
        for value in as_list(node[key]):
            new = changes.get(place_name(value))
            if new and isinstance(value, dict):
                value = {**value, "_NAME": new}
            elif new:
                value = new
            values.append(value)
        node[key] = values if isinstance(node[key], list) else values[0]
    for old, new in changes.items():
        if old in coords:
            coords[old]["country"] = decided[old][0]
            coords[new] = dict(coords[old])
    backup = folder / "before_countries.json"
    if not backup.exists():
        folder.mkdir(exist_ok=True)
        shutil.copyfile(tree_path, backup)
        print(f"Previous tree kept as {backup}")
    (folder / "coords.json").write_text(json.dumps(coords, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(write_outputs(str(tree_path.with_suffix("")), tree, collect_photos(str(tree_path), tree)))


if __name__ == "__main__":
    main()

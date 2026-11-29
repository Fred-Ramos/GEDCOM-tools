---
name: gedcom-places
description: Add map coordinates (and, on request, the country) to the places of a GEDCOM JSON tree (from a Quick Family Tree .ftz) - every PLAC gets a GEDCOM MAP (LATI/LONG), worked out place by place and asked to the user when a place is ambiguous - so the family book can draw its birthplace map and other genealogy programs can show the places. Use when the user wants coordinates, geocoding, a map of places, or to locate the places of their family tree.
---

# Places → coordinates

Rules: [rules.md](rules.md). Read it fully before giving any coordinates.

All commands run from the repository root. `SK=.claude/skills/gedcom-places/scripts`.

## Workflow

1. **Get the JSON tree**, normally the latest one (e.g. `X_processed_surnames.json`).
2. **List the places:** `python3 $SK/extract_places.py X.json` writes `X_places/places.json` and
   prints every place without an answer yet: how often it is used, in which events, and a few
   people as examples.
3. **Work out the coordinates** (rules sections 1-3) and write them to `X_places/coords.json`.
   Use the family's other places (parents, spouse, the same person's other events) to tell
   which of several places with the same name is meant.
4. **Ask the user** about every place that stays ambiguous (rules section 4), with the
   AskUserQuestion tool, up to 4 per call, your best proposal first. Tell the user up front how
   many questions there are. Record "no coordinates" answers as `{"skip": "reason"}`.
5. **Apply:** `python3 $SK/apply_places.py X.json`. Adding coordinates changes nothing else, so
   the tree is updated in place (`X.json` + `X.zip`); the previous JSON is kept once as
   `X_places/before.json`. Use `--out STEM` to write elsewhere, `--dry-run` to check first.
6. **Report:** how many places and uses got coordinates, which were left out and why, and the
   answers the user gave.

## Countries in the place texts

GEDCOM places go from the smallest to the largest part, ending with the country, so other programs
match them. When the user wants it (rules section 6):
1. `python3 $SK/add_countries.py X.json --names PT=Portugal,ES=Espanha --dry-run --list` shows every
   place with the country it would get: from the GeoNames town nearest to its coordinates
   (`web/towns`, offline), named in the tree's own language by `--names`. A code missing from
   `--names` is reported; add it.
2. Read the whole list. Places marked CHECK (far from any town, or near a border) and places without
   coordinates need a decision: write `"country": "<name>"` (or `""` for none) in their
   `coords.json` entry, from the text and the family, and ask the user when it stays unclear.
3. Run it without `--dry-run`. The country is appended to the text ("Sé, Exemplo" ->
   "Sé, Exemplo, Portugal"); coordinates stay; `coords.json` gets the new texts as keys; the
   previous tree is kept once as `X_places/before_countries.json`.

## Unifying spellings

When the user agrees (rules section 7), write the changes as whole texts in
`X_places/renames.json` (`{"old text": "new text"}`), check them with
`python3 $SK/rename_places.py X.json --map X_places/renames.json --dry-run`, then run it without
`--dry-run`. Coordinates stay; `coords.json` gets the new texts; the previous tree is kept once as
`X_places/before_renames.json`. It stops if an old and a new text have different coordinates.

`coords.json` stays in the `X_places/` folder, so a later run (for example after the notes or
surnames skills rebuilt the tree) only needs step 5 again, plus answers for new places.

The book (`web/book.js` + `web/bookmap.js`) draws a birthplace map from these coordinates; nothing
else in the book shows them.

These files contain personal family data. Keep them local (`*.json`, `*.ged`, `*.zip` are gitignored).
Examples in this skill use invented or generic places; keep it that way, because the repository is public.

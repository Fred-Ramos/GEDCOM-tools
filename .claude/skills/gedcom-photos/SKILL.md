---
name: gedcom-photos
description: Add a photo of a person to a family tree (GEDCOM JSON + its .zip) from a pasted screenshot, a scan or any image file - find the person, crop it to the same 600x750 portrait as every other photo, convert it to JPEG, name it after the person's ID, link it (OBJE) and rebuild the .zip. Use when the user pastes or gives a picture and says who it is, or wants to add, replace or change someone's photo in the tree.
---

# Photos → the tree

All commands run from the repository root. `P=.claude/skills/gedcom-photos/scripts/photos.py`.
Needs Pillow (`pip install pillow`).

## The image
A pasted screenshot is saved by Claude Code; its path is shown with the image
(`[Image: source: /…/images/N.png]`). Use that path. If there is no path, ask the user to save the
image as a file in the repository folder (it stays local: `*_photos/` and `*.zip` are gitignored,
other image files must not be committed either).

## Workflow (for each picture)
1. **Which tree:** the current processed tree (e.g. `X_updated.json` with `X_updated.zip`); ask if unclear.
2. **Who:** `python3 $P find X.json "words of the name [year]"` lists the matches with years,
   parents, spouse and current photo. One match → that person. Several or none → ask the user
   (AskUserQuestion), showing years and parents for each candidate.
3. **Crop:** every photo becomes the same: the largest 4:5 portrait that fits, centred (the longer
   side is trimmed), scaled to exactly 600 x 750. The user leaves room around the head, so trimming
   is safe. Look at the image (Read it) and check the preview:
   `python3 $P crop IMAGE --out <scratchpad>/preview.jpg`, then Read the preview.
   Use `--box X0,Y0,X1,Y1` (pixels of the source; `python3 $P info IMAGE` gives the size) only to
   choose the area: one person of a group, a face far from the centre, app bars to leave out.
   If even then the head would be cut, do not add it: tell the user the screenshot needs more room.
   **Tilted head** (or when the user asks to straighten it): `--rotate DEG` turns the picture DEG
   degrees clockwise (negative: counter-clockwise) before cropping. Measure the tilt on an enlarged
   crop with a pixel grid: the angle of the line through the pupils (and the mouth corners),
   `DEG = -atan2(y_right - y_left, x_right - x_left)` in degrees (right = the eye on the right of the
   picture; a higher right eye gives a positive, clockwise turn). The portrait is the largest 4:5
   inside the turned picture, so give a `--box` around the head to centre it, and check the preview.
   A small source is enlarged (the script warns when it is more than 2x).
4. **Existing photo:** if `find` shows one, ask whether the new one **replaces** it (`--replace`) or is
   kept as an **extra** photo (`--extra`; the book and the .ftz show only the first), unless the user
   already said.
5. **Add:** `python3 $P add X.json @I0001@ IMAGE [--box X0,Y0,X1,Y1] [--replace | --extra]`.
   The photo is saved as `<the tree's photo folder>/<ID>.jpg` (e.g. `X_updated_photos/I0001.jpg`;
   `--name` for another file name), linked as `OBJE` → `FILE` → `FORM jpg`, and `X.json` + `X.zip`
   (the .ged + every linked photo) are rewritten. A replaced photo leaves the zip.
6. **Report:** person (ID, name, years), file name, size, and whether it replaced or was added.
   Several pictures: one line each.

These are family photos and data: keep them local, never commit them or send them anywhere.

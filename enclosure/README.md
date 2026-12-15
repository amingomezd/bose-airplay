# Enclosure

A two-part 3D-printable case for the YD-ESP32-S3 board (an ESP32-S3-DevKitC-1 clone): a base
with two screw posts and a flat lid. Both USB-C ports face out through one window on the short
side.

| Base | Lid |
|---|---|
| ![Base](images/base.png) | ![Lid](images/lid.png) |

> **Not test-printed yet.** The board outline comes from the manufacturer's drawing, corrected
> from photos. Two values were never measured: how far the header pins stick out below the board
> (`PIN_BELOW`, assumed 8.6 mm) and how thick the cable plugs are (`PLUG_THICKNESS`, the window
> fits 9.6 mm). Check them against your board and cables before printing, and adjust if needed.

| File | What it is |
|---|---|
| `base.stl` | Base, 68.9 × 43.3 × 19.2 mm |
| `lid.stl` | Lid, 68.9 × 43.3 × 4.7 mm |
| `assembled.stl` | Both parts side by side, for a preview |
| `generate_stl.py` | Parametric generator for the files above |
| `images/` | Renders of the base and lid, for the READMEs |

## Printing

- Units are millimetres. Print at 1:1 scale.
- PLA or PETG. No carbon-fibre or metal-filled filament: they can affect the Wi-Fi antenna.
- 0.2 mm layers, 0.4 mm nozzle, 3 or more perimeters, 20 % infill or more.
- No supports. The parts are already oriented for printing: the base with its floor on the bed,
  the lid with its outer face on the bed.
- The lid closes with two #4 × 1/2" sheet-metal screws (about M2.9 × 13 mm, not included).

To check the print size: the walls are 2 mm thick, the holes in the base posts are 2.6 mm across
and the holes in the lid's tabs are 3.8 mm across.

## Changing the measurements

Edit the values near the top of `generate_stl.py` and run it again. It needs Python 3:

```bash
python3 -m venv .venv
.venv/bin/pip install -r enclosure/requirements.txt
.venv/bin/python enclosure/generate_stl.py
```

It rewrites the three STL files and checks that each mesh is watertight.

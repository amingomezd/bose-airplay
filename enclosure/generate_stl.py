#!/usr/bin/env python3
"""Generates the STL files for an enclosure for the YD-ESP32-S3 board (an ESP32-S3-DevKitC-1 clone).

Two parts: a base with two screw towers and a flat lid.
All measurements are in millimetres. To adjust the enclosure, change the
values in the "Measurements" section and run it again:

    python enclosure/generate_stl.py

Dependencies: pip install -r enclosure/requirements.txt

Axes: X along the board, with the USB edge at x = 0;
      Y across the board, with the "5Vin" pin row at y = 0;
      Z upwards, with the outer face of the base at z = 0.
"""
import struct
import sys
from pathlib import Path

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold

SCRIPT_DIR = Path(__file__).resolve().parent
SEGMENTS = 64  # segments per full circle

# ----------------------------------------------------------------------------
# Measurements
# ----------------------------------------------------------------------------
# Board. Starting point: the manufacturer's drawing (ESP32-S3-Metric.pdf from VCC-GND Studio).
# Values marked "photo" were corrected by measuring two photos of the actual board,
# using the pins themselves (2.54 mm pitch, rows 25.4 mm apart) as a ruler.
# The origin is set by the pins: the first pin of each row is at x = 1.91
# and the rows are at y = 1.27 and y = 26.67.
PCB_X = (0.15, 57.5)     # photo: PCB edges along the length (drawing: 0 to 57.15)
PCB_Y = (0.3, 27.65)     # photo: PCB edges across the width (drawing: 0 to 27.94)
PCB_WIDTH = 27.94        # total width, including the protruding yellow pin headers
PCB_THICKNESS = 1.6
TOTAL_LENGTH = 63.39     # photo and drawing: tip of the antenna
MODULE_Y = (4.97, 22.97) # photo and drawing: band taken up by the module (and antenna) across the width
PIN_BELOW = 8.6          # NOT MEASURED: from the underside of the board to the tips of the pins
COMPONENT_HEIGHT = 3.3   # tallest component above the top face
USB_AXIS = 1.6           # height of the USB-C axis above the top face
USB_Y = (7.8, 19.8)      # photo: centre of each USB-C across the width (drawing: 7.97 and 19.97)
BUTTONS = ((28.7, 19.0), (33.9, 19.0))  # photo: BOOT and RST (x, y)

# Clearances between the board and the enclosure.
CLEAR_Y = 0.7            # on each side, across the width
CLEAR_X_USB = 0.5        # between the USB edge and the wall
CLEAR_X_ANTENNA = 1.2    # between the antenna tip and the wall
CLEAR_PIN = 0.6          # between the pin tips and the floor
CLEAR_STOP = 0.5         # between the board edge and the stops on the antenna side
CLEAR_HOLD_DOWN = 0.4    # between the components and the lid ribs

# Enclosure.
WALL = 2.0
FLOOR = 2.0
LID = 2.0
R_OUTER = 3.0            # outer corner radius
R_INNER = 1.0            # inner corner radius
CHAMFER = 0.5            # chamfer on the edges that touch the print bed

# USB window: opening through which both connectors enter with their overmould.
PLUG_WIDTH = 12.8        # maximum width of each overmould (photo: both are about 11)
PLUG_THICKNESS = 9.6     # maximum thickness of each overmould (NOT MEASURED on the current cables)

# #4 x 1/2" sheet-metal screws (2.9 mm thread); #6 also fits as a replacement.
LUG_X = 32.0             # position of the towers along the length
LUG_RADIUS = 4.0
LUG_OUTSET = 1.0         # how far the screw axis sits outside the wall
PILOT_HOLE = 2.6         # where the screw bites (base)
PILOT_HOLE_DEPTH = 12.5
COUNTERSINK = (3.2, 0.6) # diameter and depth of the recess at the pilot hole entrance
CLEARANCE_HOLE = 3.8     # where the screw passes through (lid)

# Lid.
LIP_CLEAR = 0.35         # between the lid lip and the base wall
LIP_THICKNESS = 1.2
LIP_HEIGHT = 2.5
SLOTS_X = (39.5, 43.7, 47.9, 52.1, 56.3)
SLOT = (1.8, 16.0)       # width and length of each ventilation slot
BUTTON_HOLE = 3.5

# Base ribs the board rests on.
RIB = 1.6
RIB_X = (18.0, 54.0)
RIB_DY = 7.0             # distance from each rib to the board centreline

# ----------------------------------------------------------------------------
# Derived measurements
# ----------------------------------------------------------------------------
XI0, XI1 = PCB_X[0] - CLEAR_X_USB, TOTAL_LENGTH + CLEAR_X_ANTENNA
YI0, YI1 = -CLEAR_Y, PCB_WIDTH + CLEAR_Y
XO0, XO1, YO0, YO1 = XI0 - WALL, XI1 + WALL, YI0 - WALL, YI1 + WALL
MID_Y = PCB_WIDTH / 2
Z_PCB_B = FLOOR + PIN_BELOW + CLEAR_PIN      # underside of the board
Z_PCB_T = Z_PCB_B + PCB_THICKNESS            # top face of the board
Z_USB = Z_PCB_T + USB_AXIS                   # USB axis
Z_WINDOW = Z_USB - PLUG_THICKNESS / 2        # bottom edge of the window
Z_RIM = Z_USB + PLUG_THICKNESS / 2           # top edge of the base = inner face of the lid
Z_TOP = Z_RIM + LID
WIN_Y0, WIN_Y1 = USB_Y[0] - PLUG_WIDTH / 2, USB_Y[1] + PLUG_WIDTH / 2
LUGS = ((LUG_X, YO0 - LUG_OUTSET), (LUG_X, YO1 + LUG_OUTSET))


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def rect(x0, y0, x1, y1, r=0.0):
    """Rectangle, with rounded corners if r > 0."""
    if r <= 0:
        return CrossSection.square((x1 - x0, y1 - y0)).translate((x0, y0))
    core = CrossSection.square((x1 - x0 - 2 * r, y1 - y0 - 2 * r)).translate((x0 + r, y0 + r))
    return core.offset(r, JoinType.Round, 2.0, SEGMENTS)


def disc(x, y, r):
    return CrossSection.circle(r, SEGMENTS).translate((x, y))


def prism(section, z0, z1):
    return section.extrude(z1 - z0).translate((0, 0, z0))


def chamfered_prism(section, z0, z1, chamfer, bottom):
    """Prism of a convex section with a chamfer on the bottom or top edge."""
    thin = 1e-3
    smaller = section.offset(-chamfer, JoinType.Round, 2.0, SEGMENTS)
    if bottom:
        parts = [prism(smaller, z0, z0 + thin), prism(section, z0 + chamfer, z1)]
    else:
        parts = [prism(section, z0, z1 - chamfer), prism(smaller, z1 - thin, z1)]
    return Manifold.batch_hull(parts)


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def cylinder(x, y, d, z0, z1):
    return Manifold.cylinder(z1 - z0, d / 2, d / 2, SEGMENTS).translate((x, y, z0))


def union(parts):
    total = parts[0]
    for p in parts[1:]:
        total = total + p
    return total


def outer_shell(z0, z1, chamfer_bottom):
    """Outer body: rounded rectangle plus the two lugs, chamfered."""
    parts = [chamfered_prism(rect(XO0, YO0, XO1, YO1, R_OUTER), z0, z1, CHAMFER, chamfer_bottom)]
    for lx, ly in LUGS:
        parts.append(chamfered_prism(disc(lx, ly, LUG_RADIUS), z0, z1, CHAMFER, chamfer_bottom))
    return union(parts)


# ----------------------------------------------------------------------------
# Parts
# ----------------------------------------------------------------------------
def make_base(with_supports=True):
    body = outer_shell(0, Z_RIM, chamfer_bottom=True)
    body -= prism(rect(XI0, YI0, XI1, YI1, R_INNER), FLOOR, Z_RIM + 1)
    # USB window, open at the top (closed by the lid)
    body -= box(XO0 - 1, XI0 + 0.1, WIN_Y0, WIN_Y1, Z_WINDOW, Z_RIM + 1)
    # holes the screws bite into
    for lx, ly in LUGS:
        body -= cylinder(lx, ly, PILOT_HOLE, Z_RIM - PILOT_HOLE_DEPTH, Z_RIM + 1)
        body -= cylinder(lx, ly, COUNTERSINK[0], Z_RIM - COUNTERSINK[1], Z_RIM + 1)
    if not with_supports:
        return body

    inside = []
    # central ribs: the board rests on them, between the two pin rows
    x0, x1 = RIB_X
    for cy in (MID_Y - RIB_DY, MID_Y + RIB_DY):
        inside.append(box(x0, x1, cy - RIB / 2, cy + RIB / 2, FLOOR - 0.2, Z_PCB_B))
    for cx in (x0 + RIB / 2, x1 - RIB / 2):
        inside.append(box(cx - RIB / 2, cx + RIB / 2,
                          MID_Y - RIB_DY, MID_Y + RIB_DY, FLOOR - 0.2, Z_PCB_B))
    # stops in the free corners next to the antenna: keep the board from sliding when a cable is plugged in
    xs = PCB_X[1] + CLEAR_STOP
    inside.append(box(xs, XI1 + 0.2, YI0 - 0.2, MODULE_Y[0] - 0.9, FLOOR - 0.2, Z_PCB_T + 1.0))
    inside.append(box(xs, XI1 + 0.2, MODULE_Y[1] + 0.9, YI1 + 0.2, FLOOR - 0.2, Z_PCB_T + 1.0))
    return body + union(inside)


def make_lid():
    """Lid in its assembled position (outer face at z = Z_TOP)."""
    plate = outer_shell(Z_RIM, Z_TOP, chamfer_bottom=False)
    width, length = SLOT
    for x in SLOTS_X:
        plate -= prism(rect(x - width / 2, MID_Y - length / 2, x + width / 2, MID_Y + length / 2, width / 2 - 0.01),
                       Z_RIM - 1, Z_TOP + 1)
    for bx, by in BUTTONS:
        plate -= cylinder(bx, by, BUTTON_HOLE, Z_RIM - 1, Z_TOP + 1)
    for lx, ly in LUGS:
        plate -= cylinder(lx, ly, CLEARANCE_HOLE, Z_RIM - 1, Z_TOP + 1)

    # lip that centres the lid inside the base
    h = LIP_CLEAR
    outer = rect(XI0 + h, YI0 + h, XI1 - h, YI1 - h, max(R_INNER - h, 0.3))
    g = h + LIP_THICKNESS
    lip = chamfered_prism(outer, Z_RIM - LIP_HEIGHT, Z_RIM + 0.2, 0.4, bottom=True)
    lip -= prism(rect(XI0 + g, YI0 + g, XI1 - g, YI1 - g), Z_RIM - LIP_HEIGHT - 1, Z_RIM)
    # no lip over the USB window, so it does not get in the way of the connectors
    lip -= box(XI0 - 1, XI0 + g + 0.01, WIN_Y0, WIN_Y1, Z_RIM - LIP_HEIGHT - 1, Z_RIM)

    # ribs that keep the board from lifting
    zr = Z_PCB_T + COMPONENT_HEIGHT + CLEAR_HOLD_DOWN
    ribs = [
        box(2.5, 4.5, 4.0, PCB_WIDTH - 4.0, zr, Z_RIM + 0.2),      # over both USB connectors
        box(45.0, 46.6, 7.0, PCB_WIDTH - 7.0, zr, Z_RIM + 0.2),    # over the module
    ]
    return plate + lip + union(ribs)


def make_board():
    """Approximate volume of the board and the cable overmoulds, only used to check for collisions."""
    p = [box(PCB_X[0], PCB_X[1], PCB_Y[0], PCB_Y[1], Z_PCB_B, Z_PCB_T)]
    cables = []
    p.append(box(TOTAL_LENGTH - 25.5, TOTAL_LENGTH, MODULE_Y[0], MODULE_Y[1], Z_PCB_T, Z_PCB_T + COMPONENT_HEIGHT))
    for cy in (1.27, PCB_WIDTH - 1.27):
        p.append(box(0.64, 56.52, cy - 1.27, cy + 1.27, Z_PCB_B - 2.5, Z_PCB_B))          # yellow header strip
        p.append(box(1.59, 55.57, cy - 0.32, cy + 0.32, Z_PCB_B - PIN_BELOW, Z_PCB_T + 1.8))  # pins
    for cy in USB_Y:
        p.append(box(-1.2, 7.0, cy - 4.47, cy + 4.47, Z_PCB_T, Z_PCB_T + 3.3))              # connector
        cables.append(box(XO0 - 25, -1.2, cy - PLUG_WIDTH / 2 + 0.2, cy + PLUG_WIDTH / 2 - 0.2,
                          Z_USB - PLUG_THICKNESS / 2 + 0.1, Z_USB + PLUG_THICKNESS / 2 - 0.1))  # cable overmould
    for bx, by in BUTTONS:
        p.append(box(bx - 1.6, bx + 1.6, by - 2.1, by + 2.1, Z_PCB_T, Z_PCB_T + 2.4))
    return union(p), union(cables)


def for_printing(lid):
    """Flips the lid so its outer face lies on the bed, at z = 0."""
    return lid.rotate((180, 0, 0)).translate((0, YO0 + YO1, Z_TOP))


# ----------------------------------------------------------------------------
# Output and checks
# ----------------------------------------------------------------------------
def triangles(m):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3]
    t = np.asarray(mesh.tri_verts, dtype=np.int64)
    return v, t


def write_stl(m, path):
    v, t = triangles(m)
    p = v[t]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    length = np.linalg.norm(n, axis=1)
    n = n / np.where(length == 0, 1, length)[:, None]
    rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, p
    with open(path, "wb") as f:
        f.write(b"YD-ESP32-S3 enclosure, units: mm".ljust(80, b" "))
        f.write(struct.pack("<I", len(t)))
        f.write(rec.tobytes())
    return len(t)


def verify_stl(path):
    """Reads the file back and checks the mesh is watertight: every edge shared by 2 triangles."""
    data = Path(path).read_bytes()
    n = struct.unpack("<I", data[80:84])[0]
    assert len(data) == 84 + 50 * n, "unexpected file size"
    rec = np.frombuffer(data, offset=84, count=n,
                        dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    pts = rec["v"].reshape(-1, 3)
    _, idx = np.unique(np.round(pts, 4), axis=0, return_inverse=True)
    tri = idx.reshape(-1, 3)
    edges = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    directed, counts_d = np.unique(edges, axis=0, return_counts=True)
    watertight = bool((counts == 2).all()) and bool((counts_d == 1).all())
    return n, watertight, pts.min(axis=0), pts.max(axis=0)


def main():
    base = make_base()
    lid = make_lid()
    board, cables = make_board()
    everything = board + cables
    walls = make_base(with_supports=False)
    lid_on_bed = for_printing(lid)

    failures = []

    def check(name, cond, detail=""):
        print(f"  [{'ok' if cond else 'FAIL'}] {name} {detail}")
        if not cond:
            failures.append(name)

    print("Geometry")
    for name, m in (("base", base), ("lid", lid)):
        check(f"{name}: valid solid", m.status().name == "NoError" and not m.is_empty())
        check(f"{name}: single piece", len(m.decompose()) == 1, f"({len(m.decompose())})")
        print(f"        volume {m.volume() / 1000:.2f} cm3")
    check("base and lid do not overlap", (base ^ lid).volume() < 1e-6, f"({(base ^ lid).volume():.4f} mm3)")
    check("board and cables do not collide with the base", (base ^ everything).volume() < 1e-6,
          f"({(base ^ everything).volume():.4f} mm3)")
    check("board and cables do not collide with the lid", (lid ^ everything).volume() < 1e-6,
          f"({(lid ^ everything).volume():.4f} mm3)")
    # the board touches the base ribs on purpose; clearance is measured against the walls, floor and lid
    g_walls, g_lid, g_support = walls.min_gap(board, 2.0), lid.min_gap(board, 2.0), base.min_gap(board, 2.0)
    check("board-to-wall clearance >= 0.4 mm", g_walls >= 0.4 - 1e-6, f"({g_walls:.2f} mm)")
    check("board-to-lid clearance >= 0.4 mm", g_lid >= 0.4 - 1e-6, f"({g_lid:.2f} mm)")
    check("board rests on the ribs", g_support < 1e-6, f"({g_support:.2f} mm)")

    print("Files")
    outputs = {
        "base.stl": base,
        "lid.stl": lid_on_bed,
        # both parts in a single file, 8 mm apart, already oriented for printing
        "assembled.stl": base + lid_on_bed.translate((0, (YO1 - YO0) + 2 * (LUG_RADIUS + LUG_OUTSET) + 8, 0)),
    }
    for name, m in outputs.items():
        path = SCRIPT_DIR / name
        write_stl(m, path)
        n, watertight, lo, hi = verify_stl(path)
        d = hi - lo
        check(f"{name}: watertight mesh", watertight, f"({n} triangles)")
        check(f"{name}: sits on z = 0", abs(lo[2]) < 1e-4)
        print(f"        size {d[0]:.2f} x {d[1]:.2f} x {d[2]:.2f} mm")

    print("Measurements")
    print(f"  outside           {XO1 - XO0:.2f} x {YO1 - YO0:.2f} x {Z_TOP:.2f} mm")
    print(f"  width at lugs     {(YO1 - YO0) + 2 * (LUG_RADIUS + LUG_OUTSET):.2f} mm")
    print(f"  inner cavity      {XI1 - XI0:.2f} x {YI1 - YI0:.2f} mm")
    print(f"  USB window        {WIN_Y1 - WIN_Y0:.2f} x {Z_RIM - Z_WINDOW:.2f} mm")
    print(f"  board raised      {Z_PCB_B - FLOOR:.2f} mm above the inner floor")
    print(f"  total plastic     {(base.volume() + lid.volume()) / 1000:.2f} cm3")

    if failures:
        sys.exit("Failed checks: " + ", ".join(failures))


if __name__ == "__main__":
    main()

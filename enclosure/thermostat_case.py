"""
Thermostat enclosure: wall mount (holds the base board) + front cover (holds the CrowPanel).

Outputs (out/): wall_mount, cover_front, cover_back and spacer (.step and .stl), assembly.step, and report.txt with
the computed stack-up and every clearance check. README.md describes the parts.

Run: .venv/bin/python thermostat_case.py      (needs the reference models in ref/, see README.md)

World coordinates (mm): X right and Y up as seen from the room, Z out of the wall (wall face at Z = 0).
Origin X/Y = center of the panel PCB.

Hardware:
  base board: 4x M3 heat-set inserts 5.7 long x 4.6 OD, M3 x 8 screws
  panel:      4x M3 x 16 from the back piece's step face, through spacers and the panel's corner slots,
              self-tapping into 2.6 mm pilots in the front piece (ties the two cover pieces together)
              (an insert boss would hit the glass edge; the pilot boss is trimmed flat on that side)
  wall:       drywall anchors, countersunk holes for #8 / 4 mm flat-head screws (WALL_SCREW_*)
Material: PETG-CF.
"""
import math
import os
from pathlib import Path

import cadquery as cq
import numpy as np

HERE = Path(__file__).parent
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
REF = HERE / "ref"
PANEL_STEP = REF / "crowpanel-advance-5-noshell.step"   # Elecrow "00-5_0-view-v12_10_asm(without shell).stp"
# kicad-cli pcb export step (see README)
BOARD_STEP = REF / "baseboard.step"

# ------------------------------------------------------------------------------------------------ parameters
# Panel (from Elecrow's model): PCB 132 x 80.3 x 1.6, glass/LCD 120.7 x 76.3 x 5.7 below it.
P_W, P_H, P_T = 132.0, 80.3, 1.6
GLASS = (5.9, 126.6, 2.0, 78.3)          # panel coords x0, x1, y0, y1
GLASS_T = 5.7
P_CORNER_R = 3.0                          # panel PCB corner radius (measured in the STEP)
P_SLOTS = [(3.0, 3.0), (129.0, 3.0), (3.0, 77.3), (129.0, 77.3)]   # corner M3 slots (panel coords)
P_CX, P_CY = 66.0, 40.15                  # panel coords of the world origin
P_CONNECTORS = [(20, 32), (40, 52), (60, 72)]   # the 3 cable connectors on the top edge (x ranges, panel coords)
P_CONN_Y = (70.8, 77.2)
# Sockets with a cable plugged in (panel coords x0, x1, y0, y1; Elecrow's "back" photo): I2C-OUT is the top-edge
# socket nearest the middle, UART0-IN the 4-pin XH on the bottom edge by the USB-C corner. The other two top
# sockets (UART0-OUT, UART1-OUT) are empty.
PANEL_PLUGS = {"I2C-OUT": (60.0, 72.0, 70.8, 77.2), "UART0-IN": (107.0, 122.0, 2.0, 7.9)}
PLUG_ENVELOPE = 16.0                      # plug + wires bent over, from the panel PCB back (measured)
USB = (124.6, 131.9, 35.7, 44.6)          # USB-C on the left edge (panel coords)

# Base board (KiCad coords, mm, y down). Outline 100..210 x 50..125, center (155, 87.5).
B_CX, B_CY = 155.0, 87.5
B_W, B_H, B_T = 110.0, 75.0, 1.6
B_HOLES = [(104, 54), (206, 54), (104, 121), (206, 121)]
B_WIRE_HOLE = (130.0, 90.0, 9.0)          # 18 mm hole the wall wires come through
B_TONGUE = (198.0, 210.0, 80.0, 95.0)     # SHT40 tongue region (approx), for vent placement
# Lying caps (no 3D model in KiCad): name, KiCad box, diameter.
# They sit down in board cutouts (the boxes are the cutouts). CAP_F_H below sets how far they stand out.
B_CAPS = [("C1", (103.1, 131.65, 66.4, 79.6), 12.5), ("C9", (116.2, 131.7, 53.35, 62.15), 8.0)]
# Panel cable plug mated into the base board's right-angle connector(s): KiCad box, height above the B face
# (J8, XH-5 opening toward the board center; the plug and the cable leaving it take ~15 mm)
B_PLUGS = [(173.0, 188.0, 57.5, 73.5, 7.0)]
J1_HEIGHT = 10.5                          # blue 5 mm terminals, ~10 mm (user); the KiCad model is a taller Phoenix
J1_BOX = (116.8, 142.5, 99.9, 109.7)
SCREW_HEAD = (5.6, 3.2)                   # M3 socket head on the B side at each corner hole (dia, height)
# Corner holes held by a printed pin (flush with the B face, nothing proud) instead of a screw, e.g. under a plug
# The corner at KiCad (206,121) sits under the UART0-IN plug, so it gets a pin.
PIN_HOLES = [h for h in os.environ.get("PIN_HOLES", "206,121").split(";") if h]
LOC_PIN_D = 3.0                           # printed locating pin in the 3.2 mm hole

# Fit / printing
CLR = 0.3              # general clearance per side
WALL = 2.4             # cover walls
LIP = 0.0              # front face beyond the glass (0 = flush glass)
PLATE_T = 3.0          # wall plate
GAP_CLR = 1.0          # clearance between the two boards' tallest parts
C1_WALL_CLR = 1.0      # C1 hangs into a window in the plate; this is its distance from the wall
PIVOT_TILT = 12.0      # the cover is hung on the hinge bars tilted (bottom out) up to this, then swung shut
REAR_GAP = 1.5         # the cover's rear rim stands this far off the wall (shadow gap; lets the top swing)
INSERT_HOLE, INSERT_DEPTH, INSERT_BOSS = 4.0, 7.4, 8.0     # M3 x 5.7 x 4.6 insert; M3 x 8 goes 0.7 past it
PILOT, PILOT_BOSS = 2.6, 6.2                               # M3 self-tap for the panel
PILOT_SKIN = 0.4                                           # plastic left in front of the pilot hole
# The cover is two pieces (the panel is wider than the plinth, so it can't go in from the back of one piece):
# the front piece (slab, open at the back) takes the panel face down; the back piece (plinth + two flaps that
# plug the slab's back beside the plinth) goes on behind it. Four M3 x 16 from the step face go through a
# flap, a printed spacer tube and the panel's corner hole into the pilot: one screw clamps all three.
TIE_SCREW_L = 16.0                                         # M3 x 16 button/socket head (bulk bin)
TIE_HOLE = 3.4                                             # clearance through the flap
SPACER_OD, SPACER_ID = 5.5, 3.0                            # ID snug on the thread so it stays on the screw
FLAP_FIT = 0.25                                            # flap-to-slab clearance per side
USB_BELOW = 4.5                                            # USB-C plug overmold reaches this far behind the PCB

# Look: front slab on a stepped-in plinth, chamfered edges, flush glass, hex grilles
PLINTH_IN = float(os.environ.get("PLINTH_IN", "57.0"))   # plinth inner half-width (base board +-55, UART plug -56)
CORNER_R = 5.0                                            # slab corners (plan view)
FRONT_CHAMFER = 1.6                                       # 8 layers at 0.2: a filament swap here = black face
SLAB_BACK_CHAMFER = 1.2
SLAB_SKIN = 1.6                                           # back skin of the slab, behind the panel
HEX_F, HEX_WEB = 2.2, 1.0                                 # grille: hex across flats, web between them

# Hinge (top) and magnetic catch (bottom)
HINGE_X = [-47.0, 47.0]                    # inside the plinth, clear of the I2C-OUT plug (X -6..6)
HOOK_W, HOOK_T, PIN_R, HCLR, HPOST = 8.0, 2.0, 2.5, 0.3, 3.0
LEG_BELOW = 1.5                            # the hook's back leg reaches this far below the bar axis
MAG_D, MAG_T = 6.0, 2.0                    # 6 x 2 mm disc magnets, 2 pairs
MAG_X = [-30.0, 30.0]
MAG_SKIN, MAG_BOSS, MAG_GAP, MAG_BACK = 0.4, 0.6, 0.5, 0.8
# Wall screws (flush, under the base board)
WALL_SCREW_X, WALL_SCREW_Y = 44.0, (12.0, -24.0)
MIN_WIRE_SLOT = (12.0, 38.0, -29.5, 2.5)   # smallest wire opening: x0, x1, y0, y1
WALL_SCREW_D, WALL_SCREW_HEAD = 4.5, 8.6                   # #8 / 4 mm flat head, 90 degree countersink

WALL_RECESS = 0.0      # how far C1/C9 may sink into a drywall cut-out behind the plate window (0 = none)
for _k in ("PIVOT_TILT", "LIP", "PLUG_ENVELOPE", "J1_HEIGHT", "PLATE_T", "WALL_RECESS", "C1_WALL_CLR", "MAG_D", "MAG_T"):
    if _k in os.environ:
        globals()[_k] = float(os.environ[_k])



# Wall-side height of C1/C9 as fitted. Level with L1/the relays (~4.2 mm); J1 is the tallest
# part on the panel side.
CAP_F_H = float(os.environ.get("CAP_F_H", "4.2"))


def cap_heights(dia):
    """(F-side, B-side) height of a lying cap above each board face."""
    f = min(CAP_F_H, dia)     # CAP_F_H toward the wall (capped at the cap's size), the rest toward the panel
    return f, max(0.0, dia - B_T - f)


CAP_F = max(cap_heights(d)[0] for _n, _b, d in B_CAPS)
# Plate windows for the caps when they stand further toward the wall than the other F-side parts allow for
CAP_WINDOWS = CAP_F > 4.2 + 0.01

# ------------------------------------------------------------------------------------------------ helpers
report = []


def note(s):
    report.append(s)
    print(s)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def rbox(x0, x1, y0, y1, z0, z1, r):
    w = cq.Workplane("XY").workplane(offset=z0).center((x0 + x1) / 2, (y0 + y1) / 2)
    return w.rect(x1 - x0, y1 - y0).extrude(z1 - z0).edges("|Z").fillet(r)


def cyl(x, y, z0, z1, d):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(d / 2).extrude(z1 - z0)


# Panel coords -> world (screen faces +Z, rotated 180 deg about Y)
def pw(px, py):
    return -(px - P_CX), py - P_CY


# ------------------------------------------------------------------------------------------------ height maps
GRID = float(os.environ.get("GRID", "0.5"))
GX = np.arange(-80, 80, GRID)
GY = np.arange(-60, 50, GRID)


def empty():
    return np.zeros((len(GY), len(GX)))


def stamp(m, x0, x1, y0, y1, h):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    ix = (GX + GRID > xa) & (GX < xb)
    iy = (GY + GRID > ya) & (GY < yb)
    m[np.ix_(iy, ix)] = np.maximum(m[np.ix_(iy, ix)], h)


def solids_of(path):
    return cq.importers.importStep(str(path)).solids().vals()


note("Loading models ...")
panel_solids = solids_of(PANEL_STEP)
board_solids = solids_of(BOARD_STEP)

# Panel back: depth (behind the PCB back face, toward the wall) per world X/Y. Faces above z = 0.05.
panel_h = empty()
for s in panel_solids:
    for f in s.Faces():
        bb = f.BoundingBox()
        if bb.zmax > 0.05 and bb.zmin > -0.05:
            (ax, ay), (bx, by) = pw(bb.xmin, bb.ymin), pw(bb.xmax, bb.ymax)
            stamp(panel_h, ax, bx, ay, by, bb.zmax)
for _name, (x0, x1, y0, y1) in PANEL_PLUGS.items():
    (ax, ay), (bx, by) = pw(x0, y0), pw(x1, y1)
    stamp(panel_h, ax, bx, ay, by, PLUG_ENVELOPE)


def bw(kx, ky, shift):  # KiCad coords -> world (B side faces the room: mirrored X)
    return -(kx - B_CX), -(ky - B_CY) - shift


def board_maps(shift):
    """B side (toward the panel) and F side (toward the wall) heights above each board face."""
    bmap, fmap = empty(), empty()
    for s in board_solids:
        for f in s.Faces():
            bb = f.BoundingBox()
            kx0, kx1, ky0, ky1 = bb.xmin, bb.xmax, -bb.ymax, -bb.ymin   # export Y = -KiCad y
            (ax, ay), (bx2, by2) = bw(kx0, ky0, shift), bw(kx1, ky1, shift)
            if bb.zmin < -0.05 and bb.zmax < 0.05:             # B side
                stamp(bmap, ax, bx2, ay, by2, -bb.zmin)
            elif bb.zmin > 1.55 and bb.xlen < 60:               # F side (skip the board itself)
                stamp(fmap, ax, bx2, ay, by2, bb.zmax - 1.6)
    # J1: real terminal height, not the KiCad model's
    (ax, ay), (bx2, by2) = bw(J1_BOX[0], J1_BOX[2], shift), bw(J1_BOX[1], J1_BOX[3], shift)
    iy = (GY + GRID > min(ay, by2)) & (GY < max(ay, by2))
    ix = (GX + GRID > min(ax, bx2)) & (GX < max(ax, bx2))
    bmap[np.ix_(iy, ix)] = J1_HEIGHT
    for kx, ky in B_HOLES:
        if f"{kx},{ky}" in PIN_HOLES:
            continue
        x, y = bw(kx, ky, shift)
        r = SCREW_HEAD[0] / 2
        stamp(bmap, x - r, x + r, y - r, y + r, SCREW_HEAD[1])
    for _n, (x0, x1, y0, y1), d in B_CAPS:
        (ax, ay), (bx2, by2) = bw(x0, y0, shift), bw(x1, y1, shift)
        hf, hb = cap_heights(d)
        stamp(fmap, ax, bx2, ay, by2, hf)
        stamp(bmap, ax, bx2, ay, by2, hb)
    for x0, x1, y0, y1, h in B_PLUGS:
        (ax, ay), (bx2, by2) = bw(x0, y0, shift), bw(x1, y1, shift)
        stamp(bmap, ax, bx2, ay, by2, h)
    return bmap, fmap


def shifted(m, dy):
    """m moved by dy in +Y (whole cells)."""
    k = int(round(dy / GRID))
    out = np.zeros_like(m)
    if k >= 0:
        out[k:, :] = m[:len(GY) - k, :]
    else:
        out[:k, :] = m[-k:, :]
    return out


def board_mask(shift, margin=1.0):
    """Cells the base board (plus a margin) covers: only there does the panel's back stack against the board.
    Elsewhere the panel's parts reach past the board's B face (checked against the plate separately)."""
    m = empty()
    stamp(m, -B_W / 2 - margin, B_W / 2 + margin, -B_H / 2 - shift - margin, B_H / 2 - shift + margin, 1.0)
    return m > 0


def required_gap(bmap, shift):
    """Board-B-face to panel-back gap that clears everything in the final position. The cover swings shut on
    a top hinge, so the boards meet face to face (the swing itself is checked by check_fit.py)."""
    s = np.where(board_mask(shift), bmap + panel_h, 0.0)
    i = np.unravel_index(np.argmax(s), s.shape)
    return s[i] + GAP_CLR, (GX[i[1]], GY[i[0]], 0.0)


# Choose the board's downward shift (it slides under the panel's top-edge cable plugs) by minimizing the gap,
# but keep it small: every mm of shift is a mm of extra enclosure height at the bottom.
PIN_Z = PLATE_T + HCLR + HOOK_T + HCLR + PIN_R    # bar axis: room for the back leg between bar and plate
PIN_Y = (pw(0, P_H)[1] + CLR) - 0.6 - 0.3 - PIN_R  # just inside the plate's top edge
best = None
for shift in np.arange(-4, 14.1, GRID):
    if B_H / 2 - shift + 0.5 > PIN_Y - max(PIN_R, LEG_BELOW):   # the hinge bars/hooks would land on the board
        continue
    bmap, fmap = board_maps(shift)
    g, where = required_gap(bmap, shift)
    cost = g + 0.05 * abs(shift)   # depth first; height (shift) only breaks ties
    if os.environ.get("SWEEP"):
        print(f"  shift {shift:5.1f}: gap {g:5.1f} at X{where[0]:.0f} Y{where[1]:.0f}")
    if best is None or cost < best[0] - 1e-6:
        best = (cost, shift, g, where, bmap, fmap)
_, SHIFT, GAP, GAP_AT, BMAP, FMAP = best
note(f"Base board shifted down {SHIFT:.0f} mm under the panel; board-to-panel gap {GAP:.1f} mm "
     f"(limited at X{GAP_AT[0]:.0f} Y{GAP_AT[1]:.0f})")

# ------------------------------------------------------------------------------------------------ stack-up (Z)
# Everything on the F side except C1/C9 must clear the plate; C1 and C9 get windows through the plate.
fside = empty()
for s in board_solids:
    for f in s.Faces():
        bb = f.BoundingBox()
        if bb.zmin > 1.55 and bb.xlen < 60:
            fside_h = bb.zmax - 1.6
            (ax, ay), (bx2, by2) = bw(bb.xmin, -bb.ymax, SHIFT), bw(bb.xmax, -bb.ymin, SHIFT)
            stamp(fside, ax, bx2, ay, by2, fside_h)
if not CAP_WINDOWS:   # the caps' wall-side bulge has to clear the plate like everything else
    for _n, (x0, x1, y0, y1), d in B_CAPS:
        (ax, ay), (bx2, by2) = bw(x0, y0, SHIFT), bw(x1, y1, SHIFT)
        stamp(fside, ax, bx2, ay, by2, cap_heights(d)[0])
BOARD_F = PLATE_T + 0.8 + float(fside.max())
if CAP_WINDOWS:  # caps hang through windows in the plate toward the wall
    BOARD_F = max(BOARD_F, C1_WALL_CLR + CAP_F - WALL_RECESS)
BOARD_B = BOARD_F + B_T
PANEL_BACK = BOARD_B + GAP
PANEL_FRONT = PANEL_BACK + P_T
GLASS_FRONT = PANEL_FRONT + GLASS_T
FRONT = GLASS_FRONT + LIP
STANDOFF_TOP = BOARD_F
note(f"Stack (from the wall): plate 0-{PLATE_T}, base board {BOARD_F:.1f}-{BOARD_B:.1f}, "
     f"panel PCB {PANEL_BACK:.1f}-{PANEL_FRONT:.1f}, glass to {GLASS_FRONT:.1f}, front face {FRONT:.1f} mm")

# ------------------------------------------------------------------------------------------------ outlines (X/Y)
gx0, gy0 = pw(GLASS[1], GLASS[2])
gx1, gy1 = pw(GLASS[0], GLASS[3])
px0, py0 = pw(P_W, 0)
px1, py1 = pw(0, P_H)
bx0, by0 = -B_W / 2, -B_H / 2 - SHIFT
bx1, by1 = B_W / 2, B_H / 2 - SHIFT
# The cover is a front slab (holds the panel; full size) on a narrower plinth (holds the base board and the
# mount; stepped in at the sides so the slab seems to float off the wall). Top and bottom run flush.
SX0, SX1 = px0 - CLR, px1 + CLR                  # slab interior (the panel)
IX0, IX1 = -PLINTH_IN, PLINTH_IN                 # plinth interior
IY1 = py1 + CLR
# Bottom: room for the magnet posts between the base board's bottom edge and the cover's bottom wall
MAG_STACK = MAG_BOSS + MAG_GAP + MAG_SKIN + MAG_T + 0.1 + MAG_BACK   # cover inner face -> back of the post
IY0 = min(py0 - CLR, by0 - 0.5 - MAG_STACK)
OX0, OX1, OY0, OY1 = SX0 - WALL, SX1 + WALL, IY0 - WALL, IY1 + WALL
PX0, PX1 = IX0 - WALL, IX1 + WALL                # plinth outside
# Slab: from its back face to the front. Behind the panel PCB it keeps a cavity for the USB-C plug and the
# panel screw heads, closed by a skin at the back.
# The slab's cavity takes whatever is on the panel's back outside the plinth: the BOOT/RESET tact switches on
# the right edge (9 mm), the USB-C plug, the panel screw heads.
OUTSIDE = np.where((GX[None, :] < IX0 + 0.5) | (GX[None, :] + GRID > IX1 - 0.5), panel_h, 0)
_i = np.unravel_index(np.argmax(OUTSIDE), OUTSIDE.shape)
note(f"Tallest panel part outside the plinth: {OUTSIDE[_i]:.1f} mm at X{GX[_i[1]]:.1f} Y{GY[_i[0]]:.1f}")
SLAB_BACK = min(PANEL_BACK - max(float(OUTSIDE.max()) + 0.5, 3.5) - SLAB_SKIN, PANEL_BACK - USB_BELOW - 0.8)
note(f"Cover outside {OX1 - OX0:.1f} W x {OY1 - OY0:.1f} H x {FRONT:.1f} D mm: front slab "
     f"{FRONT - SLAB_BACK:.1f} mm thick on a plinth {PX1 - PX0:.1f} wide (steps in {PX0 - OX0:.1f} mm each side)")
if os.environ.get("DEPTH_ONLY"):
    raise SystemExit

# Wall plate: inside the plinth walls with clearance.
PL_X0, PL_X1, PL_Y0, PL_Y1 = IX0 + 0.6, IX1 - 0.6, IY0 + 0.6, IY1 - 0.6

# ------------------------------------------------------------------------------------------------ wall mount
mount = rbox(PL_X0, PL_X1, PL_Y0, PL_Y1, 0, PLATE_T, 4.0)

# Standoffs with heat-set inserts; a corner under a panel plug gets a printed locating pin instead of a screw
board_holes_w = [bw(kx, ky, SHIFT) for kx, ky in B_HOLES]
for (kx, ky), (x, y) in zip(B_HOLES, board_holes_w):
    mount = mount.union(cyl(x, y, PLATE_T - 0.01, STANDOFF_TOP, INSERT_BOSS))
    if f"{kx},{ky}" in PIN_HOLES:
        mount = mount.union(cyl(x, y, STANDOFF_TOP - 0.01, STANDOFF_TOP + B_T - 0.1, LOC_PIN_D))
    else:
        mount = mount.cut(cyl(x, y, STANDOFF_TOP - INSERT_DEPTH, STANDOFF_TOP + 0.1, INSERT_HOLE))
# Windows for C1 and C9 (only if they hang into the plate)
windows = []
for _n, (x0, x1, y0, y1), _d in (B_CAPS if CAP_WINDOWS else []):
    (ax, ay), (bx2, by2) = bw(x0, y0, SHIFT), bw(x1, y1, SHIFT)
    w = (min(ax, bx2) - 1.0, max(ax, bx2) + 1.0, min(ay, by2) - 1.0, max(ay, by2) + 1.0)
    windows.append(w)
    mount = mount.cut(rbox(*w, -1, PLATE_T + 1, 1.5))
# Wire opening: a rounded slot under the board's 18 mm hole, generous for a hand-cut drywall hole
wx, wy = bw(B_WIRE_HOLE[0], B_WIRE_HOLE[1], SHIFT)
WIRE_SLOT = (wx - 13, wx + 13, min(wy - 22, MIN_WIRE_SLOT[2]), max(wy + 10, MIN_WIRE_SLOT[3]))
mount = mount.cut(rbox(*WIRE_SLOT, -1, PLATE_T + 1, 6))
# Wall screws: 4 countersunk holes, flush, under the base board (the plinth leaves no margin beside it)
wall_screws = [(-WALL_SCREW_X, WALL_SCREW_Y[0]), (-WALL_SCREW_X, WALL_SCREW_Y[1]),
               (WALL_SCREW_X, WALL_SCREW_Y[0]), (WALL_SCREW_X, WALL_SCREW_Y[1])]
for x, y in wall_screws:
    mount = mount.cut(cyl(x, y, -1, PLATE_T + 1, WALL_SCREW_D))
    cs = (cq.Workplane("XY").workplane(offset=PLATE_T - (WALL_SCREW_HEAD - WALL_SCREW_D) / 2).center(x, y)
          .circle(WALL_SCREW_D / 2).workplane(offset=(WALL_SCREW_HEAD - WALL_SCREW_D) / 2 + 0.01)
          .circle(WALL_SCREW_HEAD / 2).loft())
    mount = mount.cut(cs)

# Hinge (top): two round bars standing off the plate on posts. The cover's U-hooks drop over them with the
# cover tilted, and it swings shut about the bar axis. X positions keep clear of the panel's plugged sockets.
for hx in HINGE_X:
    x0, x1 = hx - HOOK_W / 2 - 0.6, hx + HOOK_W / 2 + 0.6
    bar = cq.Workplane("YZ").workplane(offset=x0 - HPOST).center(PIN_Y, PIN_Z).circle(PIN_R).extrude(x1 - x0 + 2 * HPOST)
    posts = (box(x0 - HPOST, x0, PIN_Y - PIN_R, PL_Y1, PLATE_T - 0.01, PIN_Z + PIN_R)
             .union(box(x1, x1 + HPOST, PIN_Y - PIN_R, PL_Y1, PLATE_T - 0.01, PIN_Z + PIN_R)))
    mount = mount.union(bar).union(posts)
    # pocket under the hook: its back leg swings toward the plate as the cover tilts
    mount = mount.cut(box(hx - HOOK_W / 2 - 0.6, hx + HOOK_W / 2 + 0.6, PIN_Y - LEG_BELOW - 0.8, PL_Y1 + 1,
                          PLATE_T - 1.2, PLATE_T + 0.01))

# Magnetic catch (bottom): a post on the plate below the base board's bottom edge holds a disc magnet facing
# down; a matching magnet in the cover's bottom wall faces up. They line up when the cover is shut.
MAG_Y_COVER = (IY0 + MAG_BOSS - MAG_SKIN - MAG_T - 0.1, IY0 + MAG_BOSS - MAG_SKIN)   # cover pocket (Y)
POST_Y0 = IY0 + MAG_BOSS + MAG_GAP                                                  # post face (Y)
MAG_Y_POST = (POST_Y0 + MAG_SKIN, POST_Y0 + MAG_SKIN + MAG_T + 0.1)
POST_Y1 = MAG_Y_POST[1] + MAG_BACK
MAG_R = (MAG_D + 0.2) / 2
MAG_Z = PLATE_T + 0.3 + MAG_R                    # magnet center height
for mx in MAG_X:
    mount = mount.union(box(mx - MAG_R - 1.0, mx + MAG_R + 1.0, POST_Y0, POST_Y1, PLATE_T - 0.01, MAG_Z + MAG_R))
    mount = mount.cut(box(mx - MAG_R, mx + MAG_R, MAG_Y_POST[0], MAG_Y_POST[1], MAG_Z - MAG_R, MAG_Z + MAG_R + 1))

# ------------------------------------------------------------------------------------------------ cover
slab = rbox(OX0, OX1, OY0, OY1, SLAB_BACK, FRONT, CORNER_R)
slab = slab.faces(">Z").edges().chamfer(FRONT_CHAMFER)
slab = slab.faces("<Z").edges().chamfer(SLAB_BACK_CHAMFER)
plinth = rbox(PX0, PX1, OY0, OY1, REAR_GAP, SLAB_BACK + SLAB_BACK_CHAMFER + 0.01, 3.0)
cover = slab.union(plinth)
# Inside: the plinth is open to the wall up to the panel; the slab has a cavity behind the panel PCB
cover = cover.cut(rbox(IX0, IX1, IY0, IY1, -1, PANEL_BACK, 3.0))
cover = cover.cut(rbox(SX0, SX1, IY0, IY1, SLAB_BACK + SLAB_SKIN, PANEL_BACK, 3.0))
# Panel PCB pocket, then the glass: flush with the front face
cover = cover.cut(rbox(px0 - CLR, px1 + CLR, py0 - CLR, py1 + CLR, PANEL_BACK - 0.01, PANEL_FRONT + 0.01, 1.8))
cover = cover.cut(rbox(gx0 - CLR, gx1 + CLR, gy0 - CLR, gy1 + CLR, PANEL_FRONT, FRONT + 1, 1.0))
# Panel screw bosses: in the frame in front of the PCB, pilot for M3 self-tap, trimmed at the glass. The
# screws go in from behind, through holes in the slab's back skin.
for sx, sy in P_SLOTS:
    x, y = pw(sx, sy)
    boss = cyl(x, y, PANEL_BACK - 0.01, GLASS_FRONT, PILOT_BOSS)
    boss = boss.cut(box(gx0 - CLR, gx1 + CLR, gy0 - CLR, gy1 + CLR, PANEL_FRONT - 0.01, GLASS_FRONT + 1))
    cover = cover.union(boss.intersect(box(OX0, OX1, OY0, OY1, PANEL_FRONT - 0.01, GLASS_FRONT)))
    cover = cover.cut(cyl(x, y, PANEL_FRONT - 0.5, FRONT - PILOT_SKIN, PILOT))
# USB-C opening on the left
(ux0, uy0), (ux1, uy1) = pw(USB[1], USB[2]), pw(USB[0], USB[3])
cover = cover.cut(rbox(OX0 - 1, ux1 + 1, min(uy0, uy1) - 1.5, max(uy0, uy1) + 1.5,
                       PANEL_BACK - USB_BELOW, PANEL_FRONT + 1.0, 0.8))


def hex_grille(wall, a0, a1, z0, z1):
    """Hex holes through a plinth wall: wall = 'left' (a = world Y), 'top' or 'bottom' (a = world X).
    Points of the hexes run along Z (the print direction) so the holes print without support."""
    p = HEX_F + HEX_WEB
    r = HEX_F / math.sqrt(3)
    if wall == "left":
        pl, amap = cq.Plane((PX0 - 1, 0, 0), (0, 0, 1), (1, 0, 0)), -1      # local v = -Y
    elif wall == "top":
        pl, amap = cq.Plane((0, OY1 + 1, 0), (0, 0, 1), (0, -1, 0)), -1     # local v = -X
    else:
        pl, amap = cq.Plane((0, OY0 - 1, 0), (0, 0, 1), (0, 1, 0)), 1       # local v = X
    pts = []
    rows = np.arange(z0 + r, z1 - r + 1e-6, p * math.sqrt(3) / 2)
    for i, u in enumerate(rows):
        off = p / 2 if i % 2 else 0.0
        for a in np.arange(a0 + HEX_F / 2 + off, a1 - HEX_F / 2 + 1e-6, p):
            pts.append((u, amap * a))
    return cq.Workplane(pl).pushPoints(pts).polygon(6, 2 * r).extrude(WALL + 2)


# Grilles: left wall and bottom wall by the SHT40 tongue (fresh air past the sensor), top wall for the
# panel's heat. They stay on the plinth, behind the slab, so they're hardly seen from the front.
tx0, ty0 = bw(B_TONGUE[1], B_TONGUE[3], SHIFT)
tx1, ty1 = bw(B_TONGUE[0], B_TONGUE[2], SHIFT)
GZ0, GZ1 = REAR_GAP + 4.5, SLAB_BACK - 1.5
tyc = (ty0 + ty1) / 2
cover = cover.cut(hex_grille("left", tyc - 12, tyc + 12, GZ0, GZ1))
cover = cover.cut(hex_grille("bottom", IX0 + 3, IX0 + 21, GZ0, GZ1))
cover = cover.cut(hex_grille("top", -26, 26, GZ0, GZ1))
# Top rear edge chamfer, and a relief in the top wall's inside above the plate, so the cover can tilt on the hinge
cover = cover.cut(cq.Workplane("YZ").workplane(offset=OX0 - 1)
                  .polyline([(OY1 + 1, REAR_GAP - 1), (OY1 + 1, REAR_GAP + 3.5), (OY1 - 3.5, REAR_GAP - 1)]).close()
                  .extrude(OX1 - OX0 + 2))
cover = cover.cut(box(IX0, IX1, IY1 - 0.01, IY1 + 1.4, REAR_GAP - 1, PIN_Z + PIN_R + 2.0))
# U-hooks: hang inside the top wall, wrap the hinge bars (channel concentric with the bar)
for hx in HINGE_X:
    z0, z1 = PIN_Z - PIN_R - HCLR - HOOK_T, PIN_Z + PIN_R + HCLR + HOOK_T
    blk = box(hx - HOOK_W / 2, hx + HOOK_W / 2, PIN_Y - LEG_BELOW, IY1 + 0.01, z0, z1)
    chan = (cq.Workplane("YZ").workplane(offset=hx - HOOK_W / 2 - 1).center(PIN_Y, PIN_Z).circle(PIN_R + HCLR)
            .extrude(HOOK_W + 2))
    chan = chan.union(box(hx - HOOK_W / 2 - 1, hx + HOOK_W / 2 + 1, PIN_Y - LEG_BELOW - 1, PIN_Y,
                          PIN_Z - PIN_R - HCLR, PIN_Z + PIN_R + HCLR))
    web = box(hx - HOOK_W / 2, hx + HOOK_W / 2, PIN_Y, IY1 + 1.5, z0, z1)   # up into the top wall
    cover = cover.union(blk.union(web).cut(chan))
# Magnet bosses on the inside of the bottom wall, above the plate; the magnet slides in from the rear rim
for mx in MAG_X:
    cover = cover.union(box(mx - MAG_R - 1.2, mx + MAG_R + 1.2, IY0 - 0.01, IY0 + MAG_BOSS,
                            PLATE_T + 0.3, MAG_Z + MAG_R + 1.0))
    cover = cover.cut(box(mx - MAG_R, mx + MAG_R, MAG_Y_COVER[0], MAG_Y_COVER[1], REAR_GAP - 1, MAG_Z + MAG_R))

# ------------------------------------------------------------------------------------------------ split
# Seam: the slab's back face beside the plinth, the skin's front face across the plinth's width, so the back
# piece prints flat on the skin plane (flaps and all four plinth walls on the bed).
SEAM_Z = SLAB_BACK + SLAB_SKIN
front_zone = (box(OX0 - 5, OX1 + 5, OY0 - 5, OY1 + 5, SEAM_Z, FRONT + 5)
              .union(box(PX1, OX1 + 5, OY0 - 5, OY1 + 5, SLAB_BACK, SEAM_Z + 0.01))
              .union(box(OX0 - 5, PX0, OY0 - 5, OY1 + 5, SLAB_BACK, SEAM_Z + 0.01)))
# Front piece: the slab, with the cavity open through the back.
front_piece = (cover.intersect(front_zone)
               .cut(rbox(SX0, SX1, IY0, IY1, SLAB_BACK - 1, PANEL_BACK + 0.01, 3.0)))
# Back piece: the plinth, plus flaps that plug the slab's back opening beside it (flush with the slab's back)
flaps = (rbox(SX0 + FLAP_FIT, SX1 - FLAP_FIT, IY0 + FLAP_FIT, IY1 - FLAP_FIT, SLAB_BACK, SLAB_BACK + SLAB_SKIN,
              3.0 - FLAP_FIT)
         .cut(rbox(IX0, IX1, IY0, IY1, SLAB_BACK - 1, SLAB_BACK + SLAB_SKIN + 1, 3.0)))
back_piece = cover.cut(front_zone).union(flaps)
tie_xy = [pw(sx, sy) for sx, sy in P_SLOTS]
for x, y in tie_xy:
    back_piece = back_piece.cut(cyl(x, y, SLAB_BACK - 1, SLAB_BACK + SLAB_SKIN + 1, TIE_HOLE))
SPACER_L = PANEL_BACK - (SLAB_BACK + SLAB_SKIN)
spacer = cyl(0, 0, 0, SPACER_L, SPACER_OD).cut(cyl(0, 0, -1, SPACER_L + 1, SPACER_ID))
cover = front_piece.union(back_piece)          # assembled, for the checks and check_fit

# ------------------------------------------------------------------------------------------------ checks
def check(name, ok, detail=""):
    note(f"[{'OK' if ok else 'FAIL'}] {name}{(': ' + detail) if detail else ''}")


for name, part in (("wall mount", mount), ("cover front piece", front_piece), ("cover back piece", back_piece)):
    n = len(part.solids().vals())
    check(f"{name} is one connected solid", n == 1, f"{n} solids")
check("panel fits the cover", px0 - CLR >= SX0 - 1e-6 and px1 + CLR <= SX1 + 1e-6)
check("plinth clears the panel's plugs and parts behind the slab",
      float(np.where((GX[None, :] < IX0 + 0.5) | (GX[None, :] + GRID > IX1 - 0.5), panel_h, 0).max())
      <= PANEL_BACK - SLAB_BACK - SLAB_SKIN - 0.5, f"cavity {PANEL_BACK - SLAB_BACK - SLAB_SKIN:.1f} mm")
check("base board fits the cover", bx0 >= IX0 and bx1 <= IX1 and by0 >= IY0 and by1 <= IY1,
      f"board X {bx0:.1f}..{bx1:.1f} Y {by0:.1f}..{by1:.1f}")
if CAP_WINDOWS:
    check("C1 clears the wall", BOARD_F - CAP_F + WALL_RECESS >= 0.5, f"{BOARD_F - CAP_F:.1f} mm")
note("C1/C9 fitted from the wall side"
     f" (sunk in cutouts): stand {CAP_F:.1f} mm toward the wall, "
     f"{max(cap_heights(d)[1] for _n, _b, d in B_CAPS):.1f} mm toward the panel"
     f"{', through windows in the plate' if CAP_WINDOWS else ''}")
check("F-side parts clear the plate", BOARD_F - float(fside.max()) >= PLATE_T + 0.5,
      f"tallest other F part {fside.max():.1f} mm, room {BOARD_F - PLATE_T:.1f}")
check("insert hole leaves material at the wall", STANDOFF_TOP - INSERT_DEPTH >= 0.5,
      f"{STANDOFF_TOP - INSERT_DEPTH:.1f} mm behind the hole")
check("M3 x 8 fits the insert hole", 8 - B_T <= INSERT_DEPTH, f"{8 - B_T:.1f} into {INSERT_DEPTH}")
# Assembly paths: the panel drops into the front piece from behind; the back piece goes on straight after it
_vol = lambda a: sum(v.Volume() for v in a.solids().vals())
_path = rbox(px0, px1, py0, py1, SLAB_BACK - 30, PANEL_FRONT - 0.02, P_CORNER_R).union(
        rbox(gx0, gx1, gy0, gy1, PANEL_FRONT - 0.1, GLASS_FRONT, 1.0))
check("panel drops into the front piece from behind", _vol(front_piece.intersect(_path)) < 0.01,
      f"{_vol(front_piece.intersect(_path)):.2f} mm3 in the way")
for _sv in front_piece.intersect(_path).solids().vals():
    _bb = _sv.BoundingBox()
    note(f"  in the way: {_sv.Volume():.2f} mm3 at X{_bb.xmin:.1f}..{_bb.xmax:.1f} Y{_bb.ymin:.1f}..{_bb.ymax:.1f} Z{_bb.zmin:.2f}..{_bb.zmax:.2f}")
check("back piece goes on without hitting the front piece", _vol(front_piece.intersect(back_piece)) < 0.01)
check("back piece doesn't reach into the panel's path", _vol(back_piece.intersect(
      rbox(px0, px1, py0, py1, PANEL_BACK, PANEL_FRONT, 0.5))) < 0.01)
tip, pilot_end = SLAB_BACK + TIE_SCREW_L, FRONT - PILOT_SKIN
check(f"M3 x {TIE_SCREW_L:.0f} bites the pilot and stops short of its end",
      tip - PANEL_FRONT >= 3.0 and pilot_end - tip >= 0.8,
      f"{tip - PANEL_FRONT:.1f} mm of thread, {pilot_end - tip:.1f} mm to spare")
for x, y in tie_xy:
    ix = (GX + GRID > x - SPACER_OD / 2 - 0.3) & (GX < x + SPACER_OD / 2 + 0.3)
    iy = (GY + GRID > y - SPACER_OD / 2 - 0.3) & (GY < y + SPACER_OD / 2 + 0.3)
    pan = float(panel_h[np.ix_(iy, ix)].max())
    check(f"spacer at {x:.0f},{y:.0f} on the flap, clear of panel parts", pan <= 0.05 and abs(x) - SPACER_OD / 2 >= IX1
          and abs(x) + SPACER_OD / 2 <= SX1 - FLAP_FIT, f"tallest part under it {pan:.1f} mm")
check("USB-C opening stays in the slab", PANEL_BACK - USB_BELOW >= SLAB_BACK + 0.5)
for (x, y) in board_holes_w:
    hit = [n for (n, w) in zip(["C1", "C9"], windows) if w[0] - INSERT_BOSS / 2 < x < w[1] + INSERT_BOSS / 2
           and w[2] - INSERT_BOSS / 2 < y < w[3] + INSERT_BOSS / 2]
    check(f"standoff at {x:.0f},{y:.0f} clear of C1/C9 windows", not hit, ",".join(hit))
for (x, y) in wall_screws:  # flush countersunk heads may sit under the board; keep them off standoffs/openings
    r = WALL_SCREW_HEAD / 2 + 1.0
    bad = [f"standoff {sx:.0f},{sy:.0f}" for sx, sy in board_holes_w if math.hypot(x - sx, y - sy) < r + INSERT_BOSS / 2]
    bad += ["plate edge"] if not (PL_X0 + r <= x <= PL_X1 - r and PL_Y0 + r <= y <= PL_Y1 - r) else []
    bad += [n for n, w in zip(["C1", "C9", "wire slot"], windows + [WIRE_SLOT])
            if w[0] - r < x < w[1] + r and w[2] - r < y < w[3] + r]
    check(f"wall screw at {x:.0f},{y:.0f} clear of standoffs and openings", not bad, ", ".join(bad))
wslot_hits = [n for (n, w) in zip(["C1", "C9"], windows)
              if not (WIRE_SLOT[1] < w[0] or WIRE_SLOT[0] > w[1] or WIRE_SLOT[3] < w[2] or WIRE_SLOT[2] > w[3])]
# Overlapping is fine (one bigger opening); a thin sliver of plate between them is not.
slivers = [n for (n, w) in zip(["C1", "C9"], windows) if n not in wslot_hits and
           min(abs(WIRE_SLOT[2] - w[3]), abs(w[2] - WIRE_SLOT[3]), abs(WIRE_SLOT[0] - w[1]), abs(w[0] - WIRE_SLOT[1])) < 3.0]
check("wire slot and cap windows: merged or 3 mm apart", not slivers,
      f"merged with {','.join(wslot_hits)}" if wslot_hits else ",".join(slivers))
hinge_top_z = PIN_Z + PIN_R + HCLR + HOOK_T
for hx in HINGE_X:
    ix = (GX + GRID > hx - HOOK_W / 2 - 3.6) & (GX < hx + HOOK_W / 2 + 3.6)
    iy = (GY + GRID > PIN_Y - LEG_BELOW) & (GY < IY1)
    pan = float(panel_h[np.ix_(iy, ix)].max())
    check(f"hinge at X{hx:.0f} clears the panel's back", PANEL_BACK - pan - hinge_top_z >= 1.0,
          f"{PANEL_BACK - pan - hinge_top_z:.1f} mm")
    _hb = PIN_Y - max(PIN_R, LEG_BELOW)
    check(f"hinge at X{hx:.0f} is above the base board", _hb >= by1 + 0.5 - 1e-6 or hinge_top_z < BOARD_F - 1,
          f"bar/hook bottom {_hb:.1f}, board top {by1:.1f}")
off_board = float(np.where(board_mask(SHIFT), 0.0, panel_h).max())
check("panel parts beside the base board clear the plate", PANEL_BACK - off_board >= PLATE_T + 1.0,
      f"{PANEL_BACK - off_board - PLATE_T:.1f} mm")
check("hook back leg fits between bar and plate", PIN_Z - PIN_R - HCLR - HOOK_T >= PLATE_T + HCLR - 1e-6)
check("hinge posts inside the plate", all(abs(hx) + HOOK_W / 2 + 0.6 + HPOST <= PL_X1 for hx in HINGE_X))
check("magnet posts clear the base board", POST_Y1 + 0.5 <= by0 + 1e-6, f"{by0 - POST_Y1:.1f} mm")
check("magnet pockets: skin outside the cover", MAG_Y_COVER[0] - (IY0 - WALL) >= 0.4,
      f"{MAG_Y_COVER[0] - (IY0 - WALL):.2f} mm")
check("magnet posts clear the wire slot", all(not (WIRE_SLOT[0] - MAG_R - 1 < mx < WIRE_SLOT[1] + MAG_R + 1
                                                   and WIRE_SLOT[2] < POST_Y1) for mx in MAG_X))
note(f"Magnets: {MAG_D:.0f} x {MAG_T:.0f} mm, centers {MAG_Z:.1f} mm off the wall, faces "
     f"{MAG_Y_POST[0] - MAG_Y_COVER[1]:.1f} mm apart when shut")
for y, z in ((OY1 - 3.5, REAR_GAP), (OY1, REAR_GAP + 3.5)):   # top rear corner vs the wall when tilted
    dy, dz = y - PIN_Y, z - PIN_Z
    a = math.radians(PIVOT_TILT)
    zr = PIN_Z + dz * math.cos(a) - dy * math.sin(a)
    check(f"cover's top rear edge clears the wall at {PIVOT_TILT:.0f} deg tilt", zr >= 0.3, f"{zr:.1f} mm")
import json
(OUT / "geometry.json").write_text(json.dumps({"board_step": BOARD_STEP.name, "outline": [OX0, OX1, OY0, OY1],
                                               "wall_screws": wall_screws, "wire_slot": WIRE_SLOT, "pin_y": PIN_Y, "pin_z": PIN_Z, "tilt": PIVOT_TILT, "pl_y0": PL_Y0,
                                               "board_f": BOARD_F, "panel_back": PANEL_BACK, "shift": SHIFT}))

# ------------------------------------------------------------------------------------------------ export
for _old in ("cover.stl", "cover.step"):          # the one-piece cover can't be assembled; don't leave it around
    (OUT / _old).unlink(missing_ok=True)
for name, part in (("wall_mount", mount), ("cover_front", front_piece), ("cover_back", back_piece),
                   ("spacer", spacer)):
    cq.exporters.export(part, str(OUT / f"{name}.step"))
    cq.exporters.export(part, str(OUT / f"{name}.stl"), tolerance=0.05, angularTolerance=0.1)

# Preview pieces (render.py only): the two-tone split, the glass, a patch of wall
RND = OUT / "render"
RND.mkdir(exist_ok=True)
cq.exporters.export(cover, str(RND / "cover_assembled.step"))   # check_fit.py
cq.exporters.export(cover, str(RND / "cover_assembled.stl"), tolerance=0.05, angularTolerance=0.1)
_swap = FRONT - FRONT_CHAMFER
for _n, _part in (("cover_face", front_piece.intersect(box(OX0 - 5, OX1 + 5, OY0 - 5, OY1 + 5, _swap, FRONT + 5))),
                  ("cover_body", front_piece.intersect(box(OX0 - 5, OX1 + 5, OY0 - 5, OY1 + 5, -5, _swap))),
                  ("cover_back", back_piece),
                  ("glass", rbox(gx0, gx1, gy0, gy1, PANEL_FRONT, GLASS_FRONT - 0.05, 1.0)),
                  ("wall", box(OX0 - 60, OX1 + 60, OY0 - 60, OY1 + 60, -2, 0))):
    cq.exporters.export(_part, str(RND / f"{_n}.stl"), tolerance=0.05, angularTolerance=0.1)
note(f"Two-tone: swap from black to the body color at {FRONT_CHAMFER:.1f} mm print height (front piece face down)")
note(f"Spacers: 4 x {SPACER_OD} OD x {SPACER_L:.1f} mm long; tie screws 4 x M3 x {TIE_SCREW_L:.0f}")

# Assembly with both boards in place
asm = cq.Assembly()
asm.add(mount, name="wall_mount", color=cq.Color(0.25, 0.25, 0.28))
asm.add(front_piece, name="cover_front", color=cq.Color(0.15, 0.15, 0.16, 0.6))
asm.add(back_piece, name="cover_back", color=cq.Color(0.13, 0.27, 0.47, 0.6))
panel = cq.Workplane("XY").add(cq.importers.importStep(str(PANEL_STEP)).vals())
panel = panel.rotate((0, 0, 0), (0, 1, 0), 180).translate((P_CX, -P_CY, PANEL_BACK))
asm.add(panel, name="crowpanel", color=cq.Color(0.1, 0.4, 0.2))
board = cq.Workplane("XY").add(cq.importers.importStep(str(BOARD_STEP)).vals())
board = board.rotate((0, 0, 0), (0, 1, 0), 180).translate((B_CX, B_CY - SHIFT, BOARD_F + B_T))
asm.add(board, name="baseboard", color=cq.Color(0.2, 0.5, 0.2))
asm.save(str(OUT / "assembly.step"))
(OUT / "report.txt").write_text("\n".join(report) + "\n")
print("wrote", ", ".join(p.name for p in sorted(OUT.iterdir())))

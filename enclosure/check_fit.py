"""Interference check: final position, then the swing on the top hinge.

    .venv/bin/python check_fit.py        (after thermostat_case.py)

The cover (with the panel screwed in) is rotated about the hinge-bar axis, bottom out, in steps up to the tilt
it is hung at. At every step nothing may touch the mount or the base board, except the latch barb, which is
meant to ride over the plate's bottom edge in the last degree or two.
"""
import json
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).parent
OUT = HERE / "out"
g = json.loads((OUT / "geometry.json").read_text())

mount = cq.importers.importStep(str(OUT / "wall_mount.step")).val()
cover = cq.importers.importStep(str(OUT / "render" / "cover_assembled.step")).val()
panel = cq.importers.importStep(str(HERE / "ref/crowpanel-advance-5-noshell.step")).val()
# -0.15 mm: the glass and PCB rest on the cover's lip and ledge; ignore that face contact
panel = panel.rotate((0, 0, 0), (0, 1, 0), 180).translate((66.0, -40.15, g["panel_back"] - 0.15))
board = cq.importers.importStep(str(HERE / "ref" / g.get("board_step", "baseboard.step"))).val()
board = board.rotate((0, 0, 0), (0, 1, 0), 180).translate((155.0, 87.5 - g["shift"], g["board_f"] + 1.6))
# the barb's own zone at the bottom center (it is supposed to snap over the plate edge)
latch_zone = cq.Solid.makeBox(26, 8, 6, cq.Vector(-13, g["pl_y0"] - 4, 0))


def vol(a, b, skip_latch=False):
    x = a.intersect(b)
    v = x.Volume()
    if skip_latch and v > 0:
        v -= x.intersect(latch_zone).Volume()
    return v


bad = 0
print("final position")
for a, b, na, nb in ((mount, cover, "mount", "cover"), (cover, panel, "cover", "panel"),
                     (cover, board, "cover", "base board"), (mount, board, "mount", "base board"),
                     (mount, panel, "mount", "panel"), (panel, board, "panel", "base board")):
    v = vol(a, b)
    bad += v >= 0.5
    print(f"  {na:6} x {nb:10}: {v:8.2f} mm^3 {'OK' if v < 0.5 else 'OVERLAP'}")

print(f"swing on the hinge (bottom out), axis Y{g['pin_y']:.1f} Z{g['pin_z']:.1f}")
p0, p1 = (0, g["pin_y"], g["pin_z"]), (1, g["pin_y"], g["pin_z"])
for deg in (1, 2, 4, 6, 8, 10, g["tilt"]):
    c = cover.rotate(p0, p1, -deg)        # negative about +X = bottom swings away from the wall
    p = panel.rotate(p0, p1, -deg)
    vals = {"cover x mount": vol(c, mount, skip_latch=True), "cover x board": vol(c, board),
            "panel x board": vol(p, board), "panel x mount": vol(p, mount)}
    worst = max(vals.values())
    bad += worst >= 0.5
    print(f"  {deg:4.1f} deg: " + ", ".join(f"{k} {v:.2f}" for k, v in vals.items()) + ("  OK" if worst < 0.5 else "  OVERLAP"))
print("ALL CLEAR" if not bad else f"{bad} PROBLEM(S)")

"""Wall marking template: hold it on the wall, level it, mark the 4 screw holes and the wire opening.

Same coordinates as thermostat_case.py (X right, Y up seen from the room, mm). The outline is the
cover's outside, so the template shows exactly where the thermostat will sit. The numbers come from
out/geometry.json, so run thermostat_case.py first.

Print flat, lip up, no supports. The flat side goes against the wall, the lettering faces you.
Out: out/wall_template.stl / .step
"""
from pathlib import Path
import cadquery as cq

import json
_OUT = Path(__file__).resolve().parent / "out"
_g = json.loads((_OUT / "geometry.json").read_text())       # written by thermostat_case.py
OX0, OX1, OY0, OY1 = _g["outline"]                         # cover outside
SCREWS = [tuple(s) for s in _g["wall_screws"]]
WIRE_SLOT = tuple(_g["wire_slot"])                         # x0, x1, y0, y1 (corner radius 6)
CX, CY = (OX0 + OX1) / 2, (OY0 + OY1) / 2                  # center of the cover

T = 1.2              # plate thickness
LIP_H, LIP_D = 4.0, 12.0   # top lip: height (down from the top edge) and how far it stands off the wall
MARK_D = 3.0         # screw marking holes: pencil tip / awl / 1/8" pilot bit
ENGRAVE = 0.5
OUT = _OUT


def rbox(x0, x1, y0, y1, z0, z1, r):
    return (cq.Workplane("XY").workplane(offset=z0).center((x0 + x1) / 2, (y0 + y1) / 2)
            .rect(x1 - x0, y1 - y0).extrude(z1 - z0).edges("|Z").fillet(r))


def groove(x0, x1, y0, y1):  # engraved line in the room face
    return (cq.Workplane("XY").workplane(offset=T - ENGRAVE).center((x0 + x1) / 2, (y0 + y1) / 2)
            .rect(x1 - x0, y1 - y0).extrude(ENGRAVE + 0.1))


def text(s, x, y, size):
    return (cq.Workplane("XY").workplane(offset=T - ENGRAVE).center(x, y)
            .text(s, size, ENGRAVE + 0.1, kind="bold", combine=False))


t = rbox(OX0, OX1, OY0, OY1, 0, T, 3.0)
# Top lip for the level: its top face is the top of the thermostat
t = t.union(cq.Workplane("XY").center(CX, OY1 - LIP_H / 2).rect(OX1 - OX0 - 6.0, LIP_H).extrude(LIP_D))

for x, y in SCREWS:
    t = t.cut(cq.Workplane("XY").workplane(offset=-1).center(x, y).circle(MARK_D / 2).extrude(T + 2))
    # crosshair around each hole, so a mark can be checked after the template comes off
    t = t.cut(groove(x - 6, x - 2.5, y - 0.3, y + 0.3)).cut(groove(x + 2.5, x + 6, y - 0.3, y + 0.3))
    t = t.cut(groove(x - 0.3, x + 0.3, y - 6, y - 2.5)).cut(groove(x - 0.3, x + 0.3, y + 2.5, y + 6))

# Wire opening: trace inside it; the wall hole has to land inside this window
t = t.cut(rbox(*WIRE_SLOT, -1, T + 1, 6.0))

# Center: a marking hole plus full-length center lines, and V notches on the edges
t = t.cut(cq.Workplane("XY").workplane(offset=-1).center(CX, CY).circle(MARK_D / 2).extrude(T + 2))
t = t.cut(groove(CX - 0.3, CX + 0.3, OY0, OY1 - LIP_H - 1)).cut(groove(OX0, OX1, CY - 0.3, CY + 0.3))
for pts in ([(CX - 3, OY0 - 0.01), (CX + 3, OY0 - 0.01), (CX, OY0 + 3)],
            [(OX0 - 0.01, CY - 3), (OX0 - 0.01, CY + 3), (OX0 + 3, CY)],
            [(OX1 + 0.01, CY - 3), (OX1 + 0.01, CY + 3), (OX1 - 3, CY)]):
    t = t.cut(cq.Workplane("XY").workplane(offset=-1).polyline(pts).close().extrude(T + 2))
# center line continues down the front of the lip (a level still sits on a flat top)
t = t.cut(cq.Workplane("XY").workplane(offset=LIP_D - ENGRAVE).center(CX, OY1 - LIP_H / 2)
          .rect(0.6, LIP_H + 0.2).extrude(ENGRAVE + 0.1))

t = t.cut(text("LEVEL ON TOP", -30, OY1 - LIP_H - 5, 4.5))
t = t.cut(text("CENTER", CX - 14, CY + 4, 4))
t = t.cut(text("WIRES", (WIRE_SLOT[0] + WIRE_SLOT[1]) / 2, WIRE_SLOT[3] + 4, 4))
for x, y in SCREWS:   # labels under the holes, clear of the crosshairs and the wire window
    t = t.cut(text("SCREW", x, y - 9.5, 3.5))
t = t.cut(text("FLAT SIDE TO WALL", -25, OY0 + 6, 3.5))

OUT.mkdir(exist_ok=True)
cq.exporters.export(t, str(OUT / "wall_template.step"))
cq.exporters.export(t, str(OUT / "wall_template.stl"), tolerance=0.05, angularTolerance=0.1)
bb = t.val().BoundingBox()
print(f"wall_template: {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f} mm, center ({CX:.2f}, {CY:.2f})")

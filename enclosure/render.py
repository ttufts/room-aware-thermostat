"""Offscreen PNG renders of the STL outputs, for a quick visual check: .venv/bin/python render.py"""
import sys
from pathlib import Path

import vtk

OUT = Path(__file__).parent / "out"


def render(parts, name, azimuth, elevation, size=(1000, 750), zoom=1.0):
    ren = vtk.vtkRenderer()
    ren.SetBackground(0.94, 0.95, 0.97)
    for stl, color in parts:
        r = vtk.vtkSTLReader()
        r.SetFileName(str(OUT / stl))
        m = vtk.vtkPolyDataMapper()
        m.SetInputConnection(r.GetOutputPort())
        a = vtk.vtkActor()
        a.SetMapper(m)
        a.GetProperty().SetColor(*color)
        a.GetProperty().SetSpecular(0.2)
        ren.AddActor(a)
    cam = ren.GetActiveCamera()
    cam.SetPosition(0, 0, 1)
    cam.SetFocalPoint(0, 0, 0)
    cam.SetViewUp(0, 1, 0)
    ren.ResetCamera()
    cam.Azimuth(azimuth)
    cam.Elevation(elevation)
    cam.OrthogonalizeViewUp()
    ren.ResetCamera()
    cam.Zoom(zoom)
    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.AddRenderer(ren)
    win.SetSize(*size)
    win.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(win)
    w2i.Update()
    png = vtk.vtkPNGWriter()
    png.SetFileName(str(OUT / f"{name}.png"))
    png.SetInputConnection(w2i.GetOutputPort())
    png.Write()
    print("wrote", name)


MOUNT = (0.45, 0.5, 0.58)
COVER = (0.25, 0.27, 0.3)
BLUE = (0.13, 0.27, 0.47)      # Sailor Blue PLA-CF (approx.)
BLACK = (0.07, 0.07, 0.08)
GLASS_C = (0.02, 0.02, 0.03)
WALL_C = (0.93, 0.92, 0.89)
LOOK = [("render/wall.stl", WALL_C), ("render/cover_body.stl", BLUE), ("render/cover_face.stl", BLACK), ("render/cover_back.stl", BLUE),
        ("render/glass.stl", GLASS_C)]
views = {
    "look_front": (LOOK, 0, 0, (1200, 900), 2.2),
    "look_angle": (LOOK, 35, 12, (1200, 900), 2.2),
    "look_side": (LOOK, 75, 5, (1200, 900), 2.2),
    "look_below": (LOOK, 25, -35, (1200, 900), 2.2),
    "piece_front_inside": ([("cover_front.stl", BLUE)], 160, 25),
    "piece_back": ([("cover_back.stl", BLUE)], 200, 35),
    "piece_back_stepface": ([("cover_back.stl", BLUE)], 160, -25),
    "mount_front": ([("wall_mount.stl", MOUNT)], 25, 25),
    "cover_front": ([("render/cover_assembled.stl", COVER)], 30, 20),
    "cover_back": ([("render/cover_assembled.stl", COVER)], 160, 25),
    "cover_bottom": ([("render/cover_assembled.stl", COVER)], 20, -60),
    "mount_latch": ([("wall_mount.stl", MOUNT)], 10, -55),
    "mount_back": ([("wall_mount.stl", MOUNT)], 180, -15),
    "cover_hinge": ([("render/cover_assembled.stl", COVER)], 200, 50),
    "assembled_bottom": ([("wall_mount.stl", MOUNT), ("render/cover_assembled.stl", COVER)], 15, -50),
}
for name in sys.argv[1:] or views:
    render(*views[name][:1], name, *views[name][1:])

"""Regenerate the checkerboard and round-tooth roller prototypes in FreeCAD."""
import math
from pathlib import Path
import runpy

import FreeCAD as App
import Part

V = App.Vector
OUT = Path(__file__).resolve().parent
V2 = runpy.run_path(str(OUT.parent / 'rollers-v2' / 'build.py'))
BASE = V2['BASE']
LENGTH = BASE['LENGTH']


def checkerboard(core_radius=9):
    dots = []
    for row in range(22):
        z = 5 + 90 * row / 21
        for col in range(row % 2, 12, 2):
            angle = col * math.tau / 12
            center_radius = core_radius - 0.5
            center = V(center_radius * math.cos(angle), center_radius * math.sin(angle), z)
            dots.append(Part.makeSphere(1.5, center))
    return V2['surface'](core_radius, dots)


def round_brush(tooth_diameter=1.7, rows=10, lanes=20, end_margin=5):
    root_radius = 4.6
    tooth_radius = tooth_diameter / 2
    cap_center_radius = 10 - tooth_radius
    cap_diagonal = tooth_radius / math.sqrt(2)
    root = V(root_radius, 0, 0)
    shoulder = V(root_radius, tooth_radius, 0)
    cap_start = V(cap_center_radius, tooth_radius, 0)
    tip = V(10, 0, 0)
    profile = Part.Wire([
        Part.makeLine(root, shoulder),
        Part.makeLine(shoulder, cap_start),
        Part.Arc(cap_start, V(cap_center_radius + cap_diagonal, cap_diagonal, 0), tip).toShape(),
        Part.makeLine(tip, root),
    ])
    tooth_blank = Part.Face(profile).revolve(V(), V(1, 0, 0), 360)
    teeth = []
    for row in range(rows):
        z = end_margin + (LENGTH - 2 * end_margin) * row / (rows - 1)
        for col in range(row % 2, lanes, 2):
            tooth = tooth_blank.copy()
            tooth.rotate(V(), V(0, 0, 1), col * 360 / lanes)
            tooth.translate(V(0, 0, z))
            teeth.append(tooth)
    return V2['surface'](5, teeth)


def main():
    src = BASE['ASSEMBLY_PATH']
    doc = next((d for d in App.listDocuments().values() if d.FileName == str(src)), None)
    opened_here = doc is None
    if opened_here:
        doc = App.openDocument(str(src))
    try:
        for stem, label, make in (
            ('roller-checkerboard', 'Валик: 132 пупырышка в шахматной сетке', checkerboard),
            ('roller-round-brush', 'Валик-метёлка с круглыми зубцами', round_brush),
        ):
            blank = make()
            V2['verify_fit'](doc, blank.cut(Part.makeCylinder(BASE['BORE'], LENGTH)))
            BASE['export'](stem, label, blank, BASE['GOLD'], bore=BASE['BORE'])
    finally:
        if opened_here:
            App.closeDocument(doc.Name)
    print('Проверены посадка в вилке и сквозной канал под ось.')


if __name__ == '__main__':
    main()

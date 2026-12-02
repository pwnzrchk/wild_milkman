"""Generate the three revised rollers and verify their CAD fit."""
import math
from pathlib import Path
import runpy

import FreeCAD as App
import Part

V = App.Vector
OUT = Path(__file__).resolve().parent
BASE = runpy.run_path(str(OUT.parent / 'build.py'))
LENGTH = BASE['LENGTH']


def surface(radius, details):
    return BASE['solid'](Part.makeCylinder(radius, LENGTH).fuse(details).removeSplitter())


def dense_dots():
    dots = []
    for row in range(11):
        z = 5 + 9 * row
        for col in range(12):
            theta = (col + 0.5 * (row % 2)) * math.tau / 12
            dots.append(Part.makeSphere(1.5, V(8.5 * math.cos(theta),
                                                8.5 * math.sin(theta), z)))
    return surface(9, dots)


def deep_ribs():
    # Maintain the original 20 mm envelope by cutting the valleys deeper.
    outside = math.sqrt(10**2 - 0.85**2)
    points = [V(7.4, -1.45, 0), V(outside, -0.85, 0),
              V(outside, 0.85, 0), V(7.4, 1.45, 0)]
    rib = Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, LENGTH))
    ribs = []
    for index in range(12):
        copy = rib.copy()
        copy.rotate(V(), V(0, 0, 1), index * 30)
        ribs.append(copy)
    return surface(7.75, ribs)


def radial_brush():
    tooth_width = 1.6
    tip = math.sqrt(10**2 - (tooth_width / 2)**2)
    teeth = []
    for row in range(10):
        z = 5 + 10 * row
        for col in range(10):
            tooth = Part.makeBox(tip - 6.6, tooth_width, 2.4, V(6.6, -0.8, z - 1.2))
            tooth.rotate(V(), V(0, 0, 1), (col + 0.5 * (row % 2)) * 36)
            teeth.append(tooth)
    return surface(7, teeth)


def verify_fit(doc, shape):
    assert abs(shape.BoundBox.ZLength - LENGTH) < 1e-6
    assert max(vertex.Point.x**2 + vertex.Point.y**2 for vertex in shape.Vertexes) <= 100.00001
    bore_probe = Part.makeCylinder(BASE['BORE'] - 0.001, LENGTH)
    assert shape.common(bore_probe).Volume < 1e-6
    shape = shape.copy()
    shape.Placement = doc.Roller.getGlobalPlacement()
    for obj in (doc.Fork, doc.Axle, doc.WasherLeft, doc.WasherRight):
        assert not BASE['check_overlap'](shape, BASE['world'](obj)), obj.Name


def main():
    source = BASE['ASSEMBLY_PATH']
    doc = next((d for d in App.listDocuments().values() if d.FileName == str(source)), None)
    opened_here = doc is None
    if opened_here:
        doc = App.openDocument(str(source))
    try:
        for stem, label, make in (
            ('roller-dense-dots', 'Валик с густыми пупырышками', dense_dots),
            ('roller-deep-ribs', 'Валик с глубокими рёбрами', deep_ribs),
            ('roller-radial-brush', 'Валик-метёлка с прямыми радиальными зубцами', radial_brush),
        ):
            blank = make()
            verify_fit(doc, blank.cut(Part.makeCylinder(BASE['BORE'], LENGTH)))
            BASE['export'](stem, label, blank, BASE['GOLD'], bore=BASE['BORE'])
    finally:
        if opened_here:
            App.closeDocument(doc.Name)
    print('Все валики помещаются в вилку, канал оси свободен.')


if __name__ == '__main__':
    main()

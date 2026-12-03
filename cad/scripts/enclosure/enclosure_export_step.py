"""Export only the five finished plywood solids, without sketches or duplicate Pads."""
from pathlib import Path
import hashlib
import json
import FreeCAD as App
import Part


def main():
    folder = Path(__file__).resolve().parents[2] / 'enclosure/cutting-draft'
    source = folder / 'enclosure-cut.FCStd'
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    doc = App.openDocument(str(source))
    bodies = [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']
    assert len(bodies) == 5
    clean = App.newDocument('LowerEnclosureSolidsExport')
    objects = []
    for body in bodies:
        assert body.Shape.isValid() and len(body.Shape.Solids) == 1
        obj = clean.addObject('Part::Feature', body.Name)
        obj.Label = body.Label
        obj.Shape = body.Shape.copy()
        objects.append(obj)
    destination = folder / 'enclosure-panels.step'
    Part.export(objects, str(destination))
    back = Part.read(str(destination))
    assert back.isValid() and len(back.Solids) == 5
    assert abs(back.Volume - sum(o.Shape.Volume for o in objects)) < 1e-4
    assert before == hashlib.sha256(source.read_bytes()).hexdigest()
    text = destination.read_text()
    assert text.count('MANIFOLD_SOLID_BREP(') == 5
    assert 'GEOMETRIC_CURVE_SET(' not in text
    result = dict(file=destination.name, valid=True, solids=5,
                  sketch_curve_sets=0, source_unchanged=True,
                  layout_bounds_mm=[back.BoundBox.XLength, back.BoundBox.YLength,
                                    back.BoundBox.ZLength],
                  note='Solid geometry only; native FreeCAD sketch constraints do not transfer to KOMPAS.')
    (folder / 'step-export-validation.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
    App.closeDocument(clean.Name)
    App.closeDocument(doc.Name)


if __name__ == '__main__':
    main()

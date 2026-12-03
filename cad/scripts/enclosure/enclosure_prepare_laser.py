"""Lay out the native parametric enclosure flat and export clean laser contours."""
from pathlib import Path
import hashlib
import json
import importlib.util

import FreeCAD as App
import Part

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/'enclosure/parametric'/'enclosure-parametric.FCStd'
OUT = ROOT/'enclosure/parametric'/'laser'


def helpers():
    spec = importlib.util.spec_from_file_location('cutting_helpers',ROOT/'scripts/enclosure/enclosure_prepare_draft.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_contours(path):
    """Independent round trip of the deliberately small ASCII DXF entity subset."""
    lines = path.read_text().splitlines()
    pairs = list(zip(map(int,lines[::2]),lines[1::2]))
    polygons = []
    inside = False
    current = None
    for code,value in pairs:
        if code == 2 and value == 'ENTITIES':
            inside = True
            continue
        if not inside:
            continue
        if code == 0:
            if current is not None:
                assert current['closed'] and len(current['points']) == current['count']
                polygons.append(current)
            if value == 'ENDSEC':
                break
            assert value == 'LWPOLYLINE', 'Unexpected entity: '+value
            current = dict(points=[],closed=False)
        elif code == 8:
            current['layer'] = value
        elif code == 90:
            current['count'] = int(value)
        elif code == 70:
            current['closed'] = bool(int(value)&1)
        elif code == 10:
            current['points'].append([float(value),None])
        elif code == 20:
            current['points'][-1][1] = float(value)
    assert (70,'4') in pairs[pairs.index((9,'$INSUNITS'))+1:pairs.index((9,'$INSUNITS'))+2]
    return polygons


def main():
    OUT.mkdir(exist_ok=True)
    before = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    doc = App.openDocument(str(SOURCE))
    doc.Label = 'Нижний корпус — плоская раскладка для лазера, фанера 3 мм'
    sheet = doc.Dimensions
    sheet.set('A16','LayoutGap'); sheet.set('B16','10 mm')
    sheet.setAlias('B16','LayoutGap'); sheet.set('C16','Расстояние между деталями раскладки')
    placements = {
        'Bottom': ('0','0'),
        'Front': ('0','CaseWidth+LayoutGap'),
        'Rear': ('0','CaseWidth+CaseHeight+2*LayoutGap'),
        'Left': ('CaseLength+LayoutGap','0'),
        'Right': ('CaseLength+LayoutGap','CaseHeight+LayoutGap'),
    }
    bodies = [doc.getObject(n) for n in placements]
    for body in bodies:
        for path,expr in list(body.ExpressionEngine):
            if path.startswith('Placement.'):
                body.setExpression(path,None)
        body.Placement = App.Placement()
        for axis,value in zip(('x','y'),placements[body.Name]):
            if value != '0':
                expression = '+'.join('Dimensions.'+x for x in value.split('+'))
                expression = expression.replace('Dimensions.2*','2*Dimensions.')
                body.setExpression('Placement.Base.'+axis,expression)
    doc.recompute()
    h = helpers()
    panels = []
    for body in bodies:
        shape = body.Shape
        bounds = shape.BoundBox
        assert shape.isValid() and len(shape.Solids) == 1
        assert abs(bounds.ZMin)<1e-6 and abs(bounds.ZLength-3)<1e-6
        panel = dict(name=body.Name,kind='panel',offset_mm=[bounds.XMin,bounds.YMin],
                     dimensions_mm=[bounds.XLength,bounds.YLength],
                     contours=h.face_contours(shape,(0,1)),source_volume_mm3=shape.Volume,
                     preview_label=body.Label+'  '+str(round(bounds.XLength))+' x '+str(round(bounds.YLength))+' mm')
        assert abs(sum(h.area(c['points']) for c in panel['contours'])*3-shape.Volume)<1e-4
        panels.append(panel)
    distances = []
    for i,body in enumerate(bodies):
        for other in bodies[i+1:]:
            distance = body.Shape.distToShape(other.Shape)[0]
            distances.append(distance)
            assert distance >= 10-1e-5
    sketches = [o for o in doc.Objects if o.TypeId == 'Sketcher::SketchObject']
    assert len(sketches)==17 and all(s.FullyConstrained for s in sketches)
    combined = OUT/'enclosure-cut.dxf'
    h.write_dxf(combined,panels)
    for panel in panels:
        h.write_dxf(OUT/('panel-'+panel['name'].lower()+'.dxf'),[dict(panel,offset_mm=[0,0])])
    h.write_preview(OUT/'layout-preview.svg',panels)
    read_back = read_contours(combined)
    assert len(read_back)==37
    assert sum(p['layer']=='CUT_OUTER' for p in read_back)==5
    assert sum(p['layer']=='CUT_INNER' for p in read_back)==32
    def signature(points):
        return tuple(sorted(tuple(round(coordinate,9) for coordinate in point) for point in points))
    signatures = [signature(item['points']) for item in read_back]
    assert len(set(signatures))==37
    expected = [points for panel in panels for role,points in h.moved_contours(panel)]
    assert set(signatures)=={signature(points) for points in expected}
    bounds = Part.makeCompound([b.Shape for b in bodies]).BoundBox
    assert abs(bounds.XLength-520)<1e-5 and abs(bounds.YLength-300)<1e-5
    destination = OUT/'enclosure-flat.FCStd'
    doc.saveAs(str(destination))
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==before
    report = dict(units='mm',scale='1:1',plywood_mm=3,panels=5,
                  closed_contours=37,outer_contours=5,inner_contours=32,
                  duplicate_contours=0,min_panel_distance_mm=min(distances),
                  layout_bounds_mm=[bounds.XLength,bounds.YLength],
                  native_sketches=17,all_native_sketches_fully_constrained=True,
                  source_unchanged=True,kerf_compensation_mm=0,errors=[])
    (OUT/'validation.json').write_text(json.dumps(report,indent=2))
    (OUT/'panels.json').write_text(json.dumps(panels,ensure_ascii=False,indent=2))
    print(json.dumps(dict(file=str(destination),**report),ensure_ascii=False))


if __name__ == '__main__':
    main()

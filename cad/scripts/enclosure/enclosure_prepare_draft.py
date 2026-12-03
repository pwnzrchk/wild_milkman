"""Copy the five approved panels to an independent, flat cutting document.

Run inside FreeCAD. The source assembly is read only. Dimensions are mm;
contours are nominal and have no laser-kerf compensation.
"""
import hashlib
import json
import math
from pathlib import Path

import FreeCAD as App
import Part
import Sketcher

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'enclosure/cutting-draft'
SOURCE = ROOT/'assembly/draft/assembly-draft.FCStd'
DEST = OUT / 'enclosure-cut.FCStd'


def area(points):
    return sum(a[0]*b[1]-b[0]*a[1]
               for a, b in zip(points, points[1:]+points[:1]))/2


def face_contours(shape, axes):
    axis = ({0, 1, 2}-set(axes)).pop()
    candidates = [f for f in shape.Faces if abs(f.normalAt(0, 0)[axis]) > .999]
    face = max(candidates, key=lambda f: f.Area)
    bounds = shape.BoundBox
    origin = (bounds.XMin, bounds.YMin, bounds.ZMin)
    wires = [face.OuterWire]+[w for w in face.Wires if not w.isSame(face.OuterWire)]
    result = []
    for i, wire in enumerate(wires):
        if any(type(e.Curve).__name__ != 'Line' for e in wire.Edges):
            raise RuntimeError('Expected straight laser-cut contours')
        points = [[round(v.Point[a]-origin[a], 9) for a in axes]
                  for v in wire.OrderedVertexes]
        if len(points) > 1 and points[0] == points[-1]:
            points.pop()
        if len(points) < 3 or abs(area(points)) < 1e-6:
            raise RuntimeError('Degenerate contour')
        length = sum(math.dist(a, b) for a, b in zip(points, points[1:]+points[:1]))
        if abs(length-wire.Length) > 1e-5:
            raise RuntimeError('Wire vertex ordering changed its perimeter')
        if (area(points) > 0) != (i == 0):
            points.reverse()
        result.append({'role': 'outer' if i == 0 else 'inner', 'points': points})
    if abs(sum(area(c['points']) for c in result)-face.Area) > 1e-5:
        raise RuntimeError('Flattening lost an inner contour')
    return result


def moved_contours(panel):
    ox, oy = panel['offset_mm']
    for contour in panel['contours']:
        yield contour['role'], [[x+ox, y+oy] for x, y in contour['points']]


def write_dxf(path, panels):
    """Export complete R2000 DXF through the shared standards-aware writer.

    Only final closed cutting boundaries are passed to the exporter.
    No intermediate sketches, block inserts, groups or construction lines.
    """
    import importlib.util
    module_path = Path(__file__).resolve().parent / 'enclosure_export_dxf.py'
    spec = importlib.util.spec_from_file_location('_clean_dxf_writer', module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Keep export in this interpreter; do not spawn a Python process from
    # the macOS Qt GUI. Dependencies are declared in requirements.txt.
    try:
        module.activate_deps()
    except ImportError as error:
        raise RuntimeError('ezdxf is required for DXF export. Run cad/scripts/enclosure/enclosure_export_dxf.py in the export Python environment.') from error
    module.write_dxf(path, panels)


def write_preview(path, panels):
    """Reference drawing only; its labels are not laser cutting contours."""
    import html
    rows = ['<svg xmlns="http://www.w3.org/2000/svg" width="540mm" height="320mm" viewBox="-10 -310 540 320">',
            '<rect x="-10" y="-310" width="540" height="320" fill="white"/>']
    for panel in panels:
        commands = []
        for _, pts in moved_contours(panel):
            commands.append('M '+' L '.join(f'{x:.9f},{-y:.9f}' for x, y in pts)+' Z')
        fill = '#d8b788'
        rows.append(f'<path d="{" ".join(commands)}" fill="{fill}" fill-rule="evenodd" stroke="#242424" stroke-width="0.18"/>')
        x, y = panel['offset_mm']
        label = panel['preview_label']
        rows.append(f'<text x="{x+5}" y="{-y-8}" font-family="sans-serif" font-size="3.8">{html.escape(label)}</text>')
    rows.append('</svg>')
    path.write_text('\n'.join(rows), encoding='utf-8')


def main():
    sources = [d for d in App.listDocuments().values()
               if d.getObject('BayBottomJointed') and Path(d.FileName) == SOURCE]
    if len(sources) != 1:
        raise RuntimeError('Keep the approved assembly open; no source files are opened automatically')
    source = sources[0]
    source_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    source_state = (len(source.Objects), source.UndoCount)
    if 'LowerEnclosureCutting' in App.listDocuments():
        raise RuntimeError('A cutting document already exists; inspect before replacing it')
    OUT.mkdir(exist_ok=True)

    specs = [('BayBottomJointed', 'Bottom', (0, 1), (0, 0), (360, 150)),
             ('BayFront', 'Front', (0, 2), (0, 160), (360, 65)),
             ('BayRear', 'Rear', (0, 2), (0, 235), (360, 65)),
             ('BayLeft', 'Left', (1, 2), (370, 0), (150, 65)),
             ('BayRight', 'Right', (1, 2), (370, 75), (150, 65))]
    panels = []
    for name, short, axes, offset, dimensions in specs:
        obj = source.getObject(name)
        shape = obj.Shape.copy()
        shape.Placement = obj.getGlobalPlacement()
        if not shape.isValid() or len(shape.Solids) != 1:
            raise RuntimeError(name+' is not one valid solid')
        contours = face_contours(shape, axes)
        values = [p for c in contours for p in c['points']]
        measured = [max(p[i] for p in values)-min(p[i] for p in values) for i in (0, 1)]
        if any(abs(a-b) > 1e-5 for a, b in zip(measured, dimensions)):
            raise RuntimeError('Panel dimensions changed: '+name)
        if abs(sum(area(c['points']) for c in contours)*3-shape.Volume) > 1e-4:
            raise RuntimeError('Panel is not a constant-thickness 3-mm sheet')
        panels.append({'source_object': name, 'name': short, 'kind': 'panel',
                       'offset_mm': list(offset), 'dimensions_mm': list(dimensions),
                       'contours': contours, 'source_volume_mm3': shape.Volume,
                       'preview_label': f'{len(panels)+1} {short} {dimensions[0]} x {dimensions[1]} mm'})

    doc = App.newDocument('LowerEnclosureCutting')
    doc.Label = 'Нижний корпус — фанера 3 мм, раскладка для резки'
    params = doc.addObject('App::FeaturePython', 'CutParameters')
    params.Label = 'Материал и размеры корпуса'
    for name, value in [('Thickness',3),('CaseLength',360),('CaseWidth',150),('CaseHeight',65)]:
        params.addProperty('App::PropertyLength', name, 'Размеры')
        setattr(params,name,value)
    params.addProperty('App::PropertyString','SourceFile','Источник')
    params.SourceFile = str(SOURCE)
    params.addProperty('App::PropertyString','LaserFit','Изготовление')
    params.LaserFit = 'Номинальные контуры. Компенсация реза не добавлена.'
    checks = []
    tips = {}
    for p in panels:
        body = doc.addObject('PartDesign::Body',p['name'])
        body.Label = p['preview_label']
        body.Placement.Base = App.Vector(*p['offset_mm'],0)
        sketch = body.newObject('Sketcher::SketchObject',p['name']+'Outline')
        sketch.Label = 'Контуры 1:1 — '+p['name']
        lines = []
        for contour in p['contours']:
            pts = contour['points']
            lines += [Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0))
                      for a,b in zip(pts,pts[1:]+pts[:1])]
        sketch.addGeometry(lines,False)
        sketch.addConstraint([Sketcher.Constraint('Block',i) for i in range(len(lines))])
        pad = body.newObject('PartDesign::Pad',p['name']+'Sheet')
        pad.Label = 'Фанера 3 мм — '+p['name']
        pad.Profile = sketch
        pad.setExpression('Length','CutParameters.Thickness')
        pad.Refine = True
        doc.recompute()
        expected_volume = sum(area(c['points']) for c in p['contours'])*3
        if not sketch.FullyConstrained or not pad.Shape.isValid() or len(pad.Shape.Solids)!=1:
            raise RuntimeError('Invalid native cutting body '+p['name'])
        if abs(pad.Shape.Volume-expected_volume)>1e-4:
            raise RuntimeError('Native sketch lost an inner contour')
        if App.GuiUp:
            sketch.ViewObject.Visibility = False
            color = (0.84,0.69,0.48)
            body.ViewObject.ShapeColor = color
            pad.ViewObject.ShapeColor = color
            pad.ViewObject.LineColor = (0.15,0.15,0.15)
        tips[p['name']] = pad
        checks.append({'name':p['name'],'sketch_fully_constrained':sketch.FullyConstrained,
                       'solid_count':len(pad.Shape.Solids),'volume_mm3':pad.Shape.Volume})

    write_dxf(OUT/'enclosure-cut.dxf',panels)
    for p in panels:
        write_dxf(OUT/('panel-'+p['name'].lower()+'.dxf'),[dict(p,offset_mm=[0,0])])
    write_preview(OUT/'layout-preview.svg',panels)
    manifest={'units':'mm','scale':'1:1','thickness_mm':3,
              'assembled_external_mm':[360,150,65], 'layout_bounds_mm':[520,300],
              'part_gap_mm':10, 'kerf_compensation_mm':0,
              'note':'The preview labels are not present in DXF. Five enclosure panels only.',
              'source_file':str(SOURCE),'source_sha256':source_hash,
              'panels':panels,'native_checks':checks}
    (OUT/'cutting-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    if App.GuiUp:
        import FreeCADGui as Gui
        Gui.Selection.clearSelection()
        Gui.activeDocument().activeView().viewTop()
        Gui.activeDocument().activeView().fitAll()
        Gui.activeDocument().activeView().saveImage(str(OUT/'freecad-layout.png'),1600,1050,'White')
    doc.recompute()
    doc.saveAs(str(DEST))
    if source_state!=(len(source.Objects),source.UndoCount) or source_hash!=hashlib.sha256(SOURCE.read_bytes()).hexdigest():
        raise RuntimeError('Source assembly changed unexpectedly')
    print(json.dumps({'native_file':str(DEST),'parts':len(panels),
                      'contours':sum(len(p['contours']) for p in panels),
                      'layout_mm':[520,300],'source_unchanged':True},ensure_ascii=False))


if __name__ == '__main__':
    main()

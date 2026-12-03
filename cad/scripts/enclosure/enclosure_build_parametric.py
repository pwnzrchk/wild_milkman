"""Build the lower enclosure with native, dimension-driven Sketch/Pad/Pocket history.

Run with FreeCAD's bundled Python. Existing design documents are read only.
No imported shapes, frozen sketch geometry or Part::Feature solids build the model.
"""
from pathlib import Path
import hashlib
import json
import re

import FreeCAD as App
import Part
import Sketcher

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'enclosure/parametric'
V = App.Vector

VALUES = {
    'CaseLength': 360., 'CaseWidth': 150., 'CaseHeight': 65., 'Thickness': 3.,
    'CutMargin': 1., 'VentWidth': 5., 'VentHeight': 15.,
    'VentFirstX': 35., 'VentBottom': 17., 'VentPitch': 12., 'VentCount': 16,
}


def parameters(doc):
    sheet = doc.addObject('Spreadsheet::Sheet', 'Dimensions')
    sheet.Label = '00 Размеры корпуса — изменять здесь'
    rows = [
        ('CaseLength', 'Длина корпуса', '360 mm'),
        ('CaseWidth', 'Ширина корпуса', '150 mm'),
        ('CaseHeight', 'Высота корпуса', '65 mm'),
        ('Thickness', 'Толщина фанеры', '3 mm'),
        ('CutMargin', 'Выход профиля реза за край', '1 mm'),
        ('LongPitch', 'Шаг длинного шипа: 19 участков', '=(B2-2*B5)/19'),
        ('ShortPitch', 'Шаг короткого шипа: 9 участков', '=(B3-2*B5)/9'),
        ('CornerPitch', 'Шаг углового шипа: 7 участков', '=(B4-B5)/7'),
        ('VentWidth', 'Ширина вентиляционной прорези', '5 mm'),
        ('VentHeight', 'Высота вентиляционной прорези', '15 mm'),
        ('VentFirstX', 'Отступ первой прорези слева', '35 mm'),
        ('VentBottom', 'Отступ прорези от низа', '17 mm'),
        ('VentPitch', 'Шаг вентиляционных прорезей', '12 mm'),
        ('VentCount', 'Число вентиляционных прорезей', '16'),
    ]
    sheet.set('A1', 'Параметр'); sheet.set('B1', 'Значение'); sheet.set('C1', 'Описание')
    for index, (alias, label, value) in enumerate(rows, 2):
        sheet.set('A'+str(index), alias)
        sheet.set('B'+str(index), value)
        sheet.setAlias('B'+str(index), alias)
        sheet.set('C'+str(index), label)
    sheet.setStyle('A1:C1', 'bold', 'add')
    sheet.setColumnWidth('A', 130); sheet.setColumnWidth('B', 110)
    sheet.setColumnWidth('C', 340)
    sheet.setBackground('B7:B9', (0.87, 0.90, 0.94))
    doc.recompute()
    return sheet


def expression(text):
    return re.sub(r'\b[A-Za-z][A-Za-z0-9_]*\b', lambda m: 'Dimensions.'+m[0], text)


def numeric(text):
    p = dict(VALUES)
    p.update(LongPitch=(p['CaseLength']-2*p['Thickness'])/19,
             ShortPitch=(p['CaseWidth']-2*p['Thickness'])/9,
             CornerPitch=(p['CaseHeight']-p['Thickness'])/7)
    return float(eval(text, {'__builtins__': {}}, p))


def add_rectangle(sketch, x, y, width, height, prefix):
    """A normal constrained rectangle: four coincident corners, H/V, four dimensions."""
    a, b, w, h = map(numeric, (x, y, width, height))
    corners = [V(a,b,0), V(a+w,b,0), V(a+w,b+h,0), V(a,b+h,0)]
    first = sketch.GeometryCount
    sketch.addGeometry([Part.LineSegment(corners[i], corners[(i+1)%4]) for i in range(4)], False)
    constraints = [Sketcher.Constraint('Coincident',first+i,2,first+(i+1)%4,1)
                   for i in range(4)]
    constraints += [Sketcher.Constraint('Horizontal',first),
                    Sketcher.Constraint('Vertical',first+1),
                    Sketcher.Constraint('Horizontal',first+2),
                    Sketcher.Constraint('Vertical',first+3)]
    sketch.addConstraint(constraints)

    def dimension(constraint, name, formula):
        index = sketch.addConstraint(constraint)
        sketch.renameConstraint(index, prefix+'_'+name)
        sketch.setExpression('Constraints['+str(index)+']', expression(formula))

    dimension(Sketcher.Constraint('Distance',first,w), 'Width', width)
    dimension(Sketcher.Constraint('Distance',first+1,h), 'Height', height)
    if a == 0 and b == 0:
        sketch.addConstraint(Sketcher.Constraint('Coincident',first,1,-1,1))
    else:
        if a == 0:
            sketch.addConstraint(Sketcher.Constraint('PointOnObject',first,1,-2))
        else:
            dimension(Sketcher.Constraint('DistanceX',first,1,a), 'X', x)
        if b == 0:
            sketch.addConstraint(Sketcher.Constraint('PointOnObject',first,1,-1))
        else:
            dimension(Sketcher.Constraint('DistanceY',first,1,b), 'Y', y)


def sketch_rectangles(body, suffix, label, rectangles, top=True):
    sketch = body.newObject('Sketcher::SketchObject', body.Name+suffix)
    sketch.Label = body.Label[3:]+' | '+label
    if top:
        sketch.setExpression('Placement.Base.z', 'Dimensions.Thickness')
    for index, rect in enumerate(rectangles, 1):
        add_rectangle(sketch, *rect, 'R'+str(index))
    body.Document.recompute()
    if not sketch.FullyConstrained or sketch.solve() != 0:
        raise RuntimeError('Sketch is not fully constrained: '+sketch.Name)
    return sketch


def pocket(body, suffix, label, rectangles):
    profile = sketch_rectangles(body, suffix+'Sketch', label+' — эскиз', rectangles)
    feature = body.newObject('PartDesign::Pocket', body.Name+suffix)
    feature.Label = body.Label[3:]+' | '+label+' — вырезать насквозь'
    feature.Profile = profile
    feature.Type = 1  # Through all, normal to the XY datum plane.
    feature.Refine = True
    body.Document.recompute()
    check_feature(feature)
    return feature


def check_feature(feature):
    if feature.Shape.isNull() or not feature.Shape.isValid() or len(feature.Shape.Solids) != 1:
        raise RuntimeError('Invalid operation '+feature.Name+': '+str(feature.State))


def build_body(doc, name, label):
    body = doc.addObject('PartDesign::Body', name)
    body.Label = label
    width = 'CaseLength' if name in ('Bottom','Front','Rear') else 'CaseWidth'
    height = 'CaseWidth' if name == 'Bottom' else 'CaseHeight'
    base = sketch_rectangles(body, 'BaseSketch', '01 Заготовка — размерный прямоугольник',
                             [('0','0',width,height)], top=False)
    pad = body.newObject('PartDesign::Pad', name+'Pad')
    pad.Label = body.Label[3:]+' | 02 Заготовка — выдавливание толщины фанеры'
    pad.Profile = base
    pad.setExpression('Length', 'Dimensions.Thickness')
    pad.Refine = True
    doc.recompute()
    check_feature(pad)

    if name == 'Bottom':
        long_notches = []
        for i in range(0,19,2):
            for y in ('-CutMargin','CaseWidth-Thickness'):
                long_notches.append((f'Thickness+{i}*LongPitch',y,'LongPitch','Thickness+CutMargin'))
        pocket(body, 'LongJoints', '03 Пазы под длинные стенки', long_notches)
        short_notches = []
        for i in range(0,9,2):
            y = '-CutMargin' if i == 0 else f'Thickness+{i}*ShortPitch'
            h = ('Thickness+ShortPitch+CutMargin' if i in (0,8) else 'ShortPitch')
            for x in ('-CutMargin','CaseLength-Thickness'):
                short_notches.append((x,y,'Thickness+CutMargin',h))
        pocket(body, 'ShortJoints', '04 Пазы под торцевые стенки', short_notches)
    else:
        short = name in ('Left','Right')
        count = 9 if short else 19
        pitch = 'ShortPitch' if short else 'LongPitch'
        lower = [(f'Thickness+{i}*{pitch}','-CutMargin',pitch,'Thickness+CutMargin')
                 for i in range(1,count,2)]
        if not short:
            lower += [('-CutMargin','-CutMargin','Thickness+CutMargin','Thickness+CutMargin'),
                      ('CaseLength-Thickness','-CutMargin','Thickness+CutMargin','Thickness+CutMargin')]
        pocket(body, 'LowerJoints', '03 Нижние пазы — оставить ответные шипы', lower)
        corners = []
        for i in range(1 if short else 0,7,2):
            for x in ('-CutMargin',width+'-Thickness'):
                height_expr = 'CornerPitch+CutMargin' if i == 6 else 'CornerPitch'
                corners.append((x,f'Thickness+{i}*CornerPitch','Thickness+CutMargin',height_expr))
        pocket(body, 'CornerJoints', '04 Ответные пазы углов', corners)
        if not short:
            vent = pocket(body, 'Vent', '05 Одна вентиляционная прорезь',
                          [('VentFirstX','VentBottom','VentWidth','VentHeight')])
            pattern = body.newObject('PartDesign::LinearPattern', name+'VentPattern')
            pattern.Label = body.Label[3:]+' | 06 Вентиляция — линейный массив прорезей'
            pattern.Originals = [vent]
            pattern.Direction = (doc.getObject(name+'VentSketch'), ['H_Axis'])
            pattern.setExpression('Occurrences', 'Dimensions.VentCount')
            pattern.setExpression('Length', '(Dimensions.VentCount-1)*Dimensions.VentPitch')
            pattern.Refine = True
            body.Tip = pattern
            doc.recompute()
            check_feature(pattern)

    # Assembly placement belongs to the body, independent of the sketch support faces.
    if name in ('Front','Rear'):
        body.Placement.Rotation = App.Rotation(V(1,0,0),90)
        body.setExpression('Placement.Base.y', 'Dimensions.'+('Thickness' if name=='Front' else 'CaseWidth'))
    elif name in ('Left','Right'):
        body.Placement.Rotation = App.Rotation(V(1,1,1),120)
        if name == 'Right':
            body.setExpression('Placement.Base.x', 'Dimensions.CaseLength-Dimensions.Thickness')
    doc.recompute()
    return body


def validate(doc, bodies, compare_manifest=True):
    sketches = [o for o in doc.Objects if o.TypeId == 'Sketcher::SketchObject']
    errors = []
    for s in sketches:
        if not s.FullyConstrained or s.solve() != 0:
            errors.append(['sketch_not_constrained',s.Name])
        if any(c.Type == 'Block' for c in s.Constraints):
            errors.append(['frozen_geometry',s.Name])
    for body in bodies:
        check_feature(body.Tip)
    shapes = [b.Shape for b in bodies]
    for i,a in enumerate(shapes):
        for j,b in enumerate(shapes[i+1:],i+1):
            overlap = a.common(b).Volume
            if overlap > 1e-4:
                errors.append(['panels_overlap',bodies[i].Name,bodies[j].Name,overlap])
    differences = {}
    if compare_manifest:
        manifest = json.loads((ROOT/'enclosure/cutting-draft'/'cutting-manifest.json').read_text())
        for body,panel in zip(bodies,manifest['panels']):
            wires = []
            for contour in panel['contours']:
                vertices = [V(x,y,0) for x,y in contour['points']]
                wires.append(Part.Wire(Part.makePolygon(vertices+[vertices[0]]).Edges))
            face = Part.Face(wires[0])
            for wire in wires[1:]:
                face = face.cut(Part.Face(wire))
            reference = face.extrude(V(0,0,VALUES['Thickness']))
            local = body.Shape.copy()
            local.Placement = body.Placement.inverse().multiply(local.Placement)
            diff = local.cut(reference).Volume+reference.cut(local).Volume
            differences[body.Name] = diff
            if diff > 1e-4:
                errors.append(['nominal_geometry_changed',body.Name,diff])
    bounds = Part.makeCompound(shapes).BoundBox
    expected = [float(getattr(doc.Dimensions,name).Value)
                for name in ('CaseLength','CaseWidth','CaseHeight')]
    actual = [bounds.XLength,bounds.YLength,bounds.ZLength]
    if any(abs(a-b)>1e-5 for a,b in zip(actual,expected)):
        errors.append(['dimensions_did_not_update',actual,expected])
    result = dict(errors=errors, body_count=len(bodies), sketch_count=len(sketches),
                  all_sketches_fully_constrained=all(s.FullyConstrained for s in sketches),
                  block_constraints=0, outer_dimensions_mm=[bounds.XLength,bounds.YLength,bounds.ZLength],
                  geometry_difference_mm3=differences,
                  feature_tree={b.Name:[{'name':o.Name,'type':o.TypeId,'label':o.Label}
                                        for o in b.Group if o.isDerivedFrom('Sketcher::SketchObject') or
                                        o.isDerivedFrom('PartDesign::Feature')] for b in bodies})
    if errors:
        raise RuntimeError(json.dumps(result,ensure_ascii=False))
    return result


def setup_view(doc):
    """Show only the final stage of each body; keep its full history in the tree."""
    if not App.GuiUp:
        return
    import FreeCADGui as Gui
    for obj in doc.Objects:
        if obj.ViewObject:
            obj.ViewObject.Visibility = False
    for body in (o for o in doc.Objects if o.TypeId == 'PartDesign::Body'):
        body.ViewObject.Visibility = True
        body.Tip.ViewObject.Visibility = True
        for obj in (body,body.Tip):
            obj.ViewObject.ShapeColor = (0.79,0.63,0.43)
            obj.ViewObject.LineColor = (0.17,0.16,0.14)
    App.setActiveDocument(doc.Name)
    Gui.Selection.clearSelection()
    view = Gui.activeDocument().activeView()
    view.viewAxonometric()
    view.fitAll()


def save_preview(doc):
    if not App.GuiUp:
        return
    from pivy import coin
    import FreeCADGui as Gui
    view = Gui.activeDocument().activeView()
    view.viewAxonometric()
    shapes = [o.Shape for o in doc.Objects if o.TypeId == 'PartDesign::Body']
    bounds = Part.makeCompound(shapes).BoundBox
    rotation = view.getCameraOrientation()
    right = rotation.multVec(V(1,0,0)); up = rotation.multVec(V(0,1,0))
    back = rotation.multVec(V(0,0,1))
    corners = [V(x,y,z) for x in (bounds.XMin,bounds.XMax)
               for y in (bounds.YMin,bounds.YMax) for z in (bounds.ZMin,bounds.ZMax)]
    xs = [v.dot(right) for v in corners]; ys = [v.dot(up) for v in corners]
    camera = view.getCameraNode()
    position = bounds.Center + back*1000
    camera.position.setValue(position.x,position.y,position.z)
    camera.focalDistance.setValue(1000)
    camera.nearDistance.setValue(1); camera.farDistance.setValue(3000)
    camera.height.setValue(1.18*max(max(ys)-min(ys),(max(xs)-min(xs))/1.6))
    view.redraw()
    view.saveImage(str(OUT/'assembly-preview.png'),1600,1000,'White')


def main():
    OUT.mkdir(exist_ok=True)
    sources = [ROOT/'assembly/draft/assembly-draft.FCStd', ROOT/'enclosure/cutting-draft/enclosure-cut.FCStd']
    hashes = {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    doc = App.newDocument('ParametricLowerEnclosure')
    doc.Label = 'Нижний корпус — размерные эскизы и последовательные операции'
    sheet = parameters(doc)
    bodies = [build_body(doc,name,label) for name,label in
              [('Bottom','01 Дно'),('Front','02 Передняя стенка'),('Rear','03 Задняя стенка'),
               ('Left','04 Левый торец'),('Right','05 Правый торец')]]
    nominal = validate(doc,bodies)
    for name, new_value in [('CaseLength','370 mm'),('CaseWidth','160 mm'),
                            ('CaseHeight','70 mm'),('Thickness','3.2 mm')]:
        cell = sheet.getCellFromAlias(name)
        original = sheet.getContents(cell)
        sheet.set(cell,new_value)
        doc.recompute()
        validate(doc,bodies,False)
        sheet.set(cell,original)
        doc.recompute()
    nominal['parameter_rebuild_checks'] = ['CaseLength: 360 -> 370 -> 360 mm',
        'CaseWidth: 150 -> 160 -> 150 mm', 'CaseHeight: 65 -> 70 -> 65 mm',
        'Thickness: 3 -> 3.2 -> 3 mm']
    nominal = dict(nominal, **{'source_unchanged': all(hashes[str(p)]==hashlib.sha256(p.read_bytes()).hexdigest() for p in sources)})
    assert nominal['source_unchanged']
    validate(doc,bodies)
    destination = OUT/'enclosure-parametric.FCStd'
    doc.recompute()
    setup_view(doc)
    save_preview(doc)
    doc.saveAs(str(destination))
    (OUT/'validation.json').write_text(json.dumps(nominal,ensure_ascii=False,indent=2))
    print(json.dumps({'file':str(destination),'bodies':len(bodies),'sketches':nominal['sketch_count'],
                      'fully_constrained':nominal['all_sketches_fully_constrained'],
                      'errors':nominal['errors']},ensure_ascii=False))


if __name__ == '__main__':
    main()

"""Independent plywood enclosure matching the actual original upper platform.

Run main() inside FreeCAD. All six production panels have native Sketch/Pad/
Pocket history. Original documents are read only; output lives in matched-enclosure.
Dimensions and cuts are nominal: laser kerf is a machine-side setting.
"""
from pathlib import Path
import hashlib
import importlib.util
import itertools
import json
import math
import re
import shutil

import FreeCAD as App
import Part
import Sketcher

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'enclosure/fit-matched'
SOURCE = ROOT/'assembly/draft/assembly-draft.FCStd'
V = App.Vector


def module(filename, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


H = module('scripts/enclosure/enclosure_build_parametric.py', '_matched_native_helpers')
C = module('scripts/enclosure/enclosure_prepare_draft.py', '_matched_cutting_helpers')

DEFAULTS = dict(CaseLength=353., CaseWidth=150., CaseHeight=65., Thickness=3.,
                UpperWidth=123., UpperOffsetY=12., EndInset=6., TopTenonWidth=18.,
                TopTenonSpacing=60., FitClearance=0., CutMargin=1.,
                UpperSidePitch=10., UpperSideJointLength=130., UpperEndPitch=9.,
                VentWidth=5., VentHeight=15., VentFirstX=35., VentBottom=17.,
                VentPitch=12., VentCount=16.)
FORMULAS = dict(LongPitch='(CaseLength-2*Thickness)/19',
                ShortPitch='(CaseWidth-4*Thickness)/9',
                CornerPitch='(CaseHeight-Thickness)/7',
                TopTab1='UpperOffsetY+UpperWidth/2-TopTenonSpacing/2-TopTenonWidth/2',
                TopTab2='UpperOffsetY+UpperWidth/2+TopTenonSpacing/2-TopTenonWidth/2')
H.VALUES.update(DEFAULTS)
for _key, _formula in FORMULAS.items():
    H.VALUES[_key] = eval(_formula, {'__builtins__': {}}, H.VALUES)


def numeric(text):
    return float(eval(text, {'__builtins__': {}}, H.VALUES))


# The original helper's short pitch assumed flush end walls. Inset end walls
# need a positive material bridge around their closed floor mortises.
H.numeric = numeric


def add_rectangle(sketch, x, y, width, height, prefix):
    """Signed edge dimensions prevent narrow slots flipping during a rebuild."""
    a,b,w,h=map(numeric,(x,y,width,height))
    corners=[V(a,b,0),V(a+w,b,0),V(a+w,b+h,0),V(a,b+h,0)]
    first=sketch.GeometryCount
    sketch.addGeometry([Part.LineSegment(corners[i],corners[(i+1)%4])
                        for i in range(4)],False)
    sketch.addConstraint([Sketcher.Constraint('Coincident',first+i,2,first+(i+1)%4,1)
                          for i in range(4)] +
        [Sketcher.Constraint('Horizontal',first),Sketcher.Constraint('Vertical',first+1),
         Sketcher.Constraint('Horizontal',first+2),Sketcher.Constraint('Vertical',first+3)])

    def dimension(constraint,name,formula):
        index=sketch.addConstraint(constraint)
        sketch.renameConstraint(index,prefix+'_'+name)
        sketch.setExpression('Constraints['+str(index)+']',H.expression(formula))

    dimension(Sketcher.Constraint('DistanceX',first,1,first,2,w),'Width',width)
    dimension(Sketcher.Constraint('DistanceY',first+1,1,first+1,2,h),'Height',height)
    if a==0 and b==0:
        sketch.addConstraint(Sketcher.Constraint('Coincident',first,1,-1,1))
    else:
        if a==0:
            sketch.addConstraint(Sketcher.Constraint('PointOnObject',first,1,-2))
        else:
            dimension(Sketcher.Constraint('DistanceX',first,1,a),'X',x)
        if b==0:
            sketch.addConstraint(Sketcher.Constraint('PointOnObject',first,1,-1))
        else:
            dimension(Sketcher.Constraint('DistanceY',first,1,b),'Y',y)


H.add_rectangle=add_rectangle


def parameters(doc):
    sheet = doc.addObject('Spreadsheet::Sheet', 'Dimensions')
    sheet.Label = '00 Размеры — длина верха и низа одинакова'
    labels = {
        'CaseLength': 'Общая длина верха и низа, включая крайние шипы',
        'CaseWidth': 'Ширина нижнего основания',
        'CaseHeight': 'От низа корпуса до опорной плоскости верха',
        'Thickness': 'Толщина фанеры; исходный верх рассчитан на 3 мм',
        'UpperWidth': 'Ширина исходного верхнего основания с краевыми шипами',
        'UpperOffsetY': 'Отступ верха от переднего внешнего края основания',
        'EndInset': 'Отступ торцевых стенок от края: материал вокруг пазов',
        'TopTenonWidth': 'Ширина каждого из четырёх верхних шипов',
        'TopTenonSpacing': 'Расстояние между центрами двух шипов на торце',
        'FitClearance': 'Прибавка с каждой стороны паза; 0 = номинальная посадка',
        'CutMargin': 'Выход профиля выреза за край панели',
        'LongPitch': 'Шаг соединения длинной стенки с дном: 19 участков',
        'ShortPitch': 'Шаг нижних шипов торца; по краям оставлены перемычки',
        'CornerPitch': 'Шаг шипов торца в длинные стенки: 7 участков',
        'TopTab1': 'Начало первого верхнего шипа относительно нижнего основания',
        'TopTab2': 'Начало второго верхнего шипа относительно нижнего основания',
    }
    aliases = list(DEFAULTS) + list(FORMULAS)
    cells = {name: 'B'+str(i) for i, name in enumerate(aliases, 2)}
    sheet.set('A1', 'Параметр'); sheet.set('B1', 'Значение'); sheet.set('C1', 'Назначение')
    for row, name in enumerate(aliases, 2):
        sheet.set('A'+str(row), name)
        sheet.setAlias(cells[name], name)
        if name in DEFAULTS:
            val = str(DEFAULTS[name]) + ('' if name == 'VentCount' else ' mm')
        else:
            val = '=' + re.sub(r'\b[A-Za-z][A-Za-z0-9_]*\b',
                               lambda m: cells[m[0]], FORMULAS[name])
        sheet.set(cells[name], val)
        sheet.set('C'+str(row), labels.get(name, name))
    sheet.setStyle('A1:C1', 'bold', 'add')
    sheet.setColumnWidth('A', 160); sheet.setColumnWidth('B', 115)
    sheet.setColumnWidth('C', 490)
    doc.recompute()
    return sheet


def pad_blank(doc, name, label, width, height):
    body = doc.addObject('PartDesign::Body', name)
    body.Label = label
    profile = H.sketch_rectangles(body, 'OutlineSketch',
        '01 Размерный эскиз заготовки', [('0', '0', width, height)], top=False)
    pad = body.newObject('PartDesign::Pad', name+'Pad')
    pad.Label = label[3:]+' | 02 Выдавливание толщины фанеры'
    pad.Profile = profile
    pad.setExpression('Length', 'Dimensions.Thickness')
    pad.Refine = True
    doc.recompute()
    H.check_feature(pad)
    return body


def cut(body, name, label, rectangles):
    return H.pocket(body, name, label, rectangles)


def lower_body(doc, name, label):
    end = name in ('Left', 'Right')
    width = 'CaseWidth' if end else 'CaseLength'
    height = 'CaseWidth' if name == 'Bottom' else (
        'CaseHeight+Thickness' if end else 'CaseHeight')
    body = pad_blank(doc, name, label, width, height)
    if name == 'Bottom':
        slots = [(f'Thickness+{i}*LongPitch', y, 'LongPitch', 'Thickness+CutMargin')
                 for i in range(0, 19, 2)
                 for y in ('-CutMargin', 'CaseWidth-Thickness')]
        cut(body, 'LongJoints', '03 Шип-паз длинных стенок', slots)
        slots = [(x, f'2*Thickness+{i}*ShortPitch-FitClearance',
                  'Thickness+2*FitClearance', 'ShortPitch+2*FitClearance')
                 for x in ('EndInset-FitClearance',
                           'CaseLength-EndInset-Thickness-FitClearance')
                 for i in range(0, 9, 2)]
        cut(body, 'EndMortises', '04 Закрытые пазы нижних шипов торцов', slots)
    elif end:
        notches = [(f'2*Thickness+{i}*ShortPitch', '-CutMargin',
                    'ShortPitch', 'Thickness+CutMargin') for i in range(1, 9, 2)]
        notches += [('-CutMargin', '-CutMargin', '2*Thickness+CutMargin',
                     'Thickness+CutMargin'),
                    ('CaseWidth-2*Thickness', '-CutMargin',
                     '2*Thickness+CutMargin', 'Thickness+CutMargin')]
        cut(body, 'BottomTenons', '03 Пять нижних шипов в основание', notches)
        sides = [(x, f'Thickness+{i}*CornerPitch', 'Thickness+CutMargin',
                  'CornerPitch+CutMargin' if i == 6 else 'CornerPitch')
                 for x in ('-CutMargin', 'CaseWidth-Thickness')
                 for i in (0, 2, 4, 6)]
        # Last side cut may continue above the shoulder, which is deliberately
        # outside the two top tenons. It does not cut either top tenon.
        sides = [(x,y,w,'CornerPitch+Thickness+CutMargin' if y.startswith('Thickness+6*') else h)
                 for x,y,w,h in sides]
        cut(body, 'SideTenons', '04 Боковые шипы в длинные стенки', sides)
        upper = [('-CutMargin', 'CaseHeight', 'TopTab1+CutMargin', 'Thickness+CutMargin'),
                 ('TopTab1+TopTenonWidth', 'CaseHeight',
                  'TopTab2-TopTab1-TopTenonWidth', 'Thickness+CutMargin'),
                 ('TopTab2+TopTenonWidth', 'CaseHeight',
                  'CaseWidth-TopTab2-TopTenonWidth+CutMargin', 'Thickness+CutMargin')]
        cut(body, 'UpperTenons', '05 Два верхних шипа — посадка верхнего поддона', upper)
    else:
        notches = [(f'Thickness+{i}*LongPitch', '-CutMargin',
                    'LongPitch', 'Thickness+CutMargin') for i in range(1, 19, 2)]
        notches += [('-CutMargin','-CutMargin','Thickness+CutMargin','Thickness+CutMargin'),
                    ('CaseLength-Thickness','-CutMargin','Thickness+CutMargin','Thickness+CutMargin')]
        cut(body, 'LowerJoints', '03 Нижние шипы в основание', notches)
        slots = [(x, f'Thickness+{i}*CornerPitch-FitClearance',
                  'Thickness+2*FitClearance', 'CornerPitch+2*FitClearance')
                 for x in ('EndInset-FitClearance',
                           'CaseLength-EndInset-Thickness-FitClearance')
                 for i in (1, 3, 5)]
        cut(body, 'EndMortises', '04 Закрытые пазы боковых шипов торцов', slots)
        vents = [('VentFirstX+'+str(i)+'*VentPitch', 'VentBottom', 'VentWidth', 'VentHeight')
                 for i in range(16)]
        cut(body, 'Vents', '05 Вентиляционные прорези', vents)

    body.setExpression('Placement.Base.z', '-Dimensions.CaseHeight-Dimensions.Thickness')
    if name == 'Bottom':
        body.Placement.Base = V(-3, -12, -68)
        body.setExpression('Placement.Base.y', '-Dimensions.UpperOffsetY')
    elif name in ('Front','Rear'):
        body.Placement.Rotation = App.Rotation(V(1,0,0),90)
        body.Placement.Base.x = -3
        body.setExpression('Placement.Base.y', '-Dimensions.UpperOffsetY+' + (
            'Dimensions.Thickness' if name == 'Front' else 'Dimensions.CaseWidth'))
    else:
        body.Placement.Rotation = App.Rotation(V(1,1,1),120)
        body.setExpression('Placement.Base.x', '-3 mm+' + (
            'Dimensions.EndInset' if name == 'Left' else
            'Dimensions.CaseLength-Dimensions.EndInset-Dimensions.Thickness'))
        body.setExpression('Placement.Base.y', '-Dimensions.UpperOffsetY')
    doc.recompute()
    H.check_feature(body.Tip)
    return body


def upper_body(doc):
    body = pad_blank(doc, 'Upper', '06 Верхнее основание — исходный контур + ответные пазы',
                     'CaseLength', 'UpperWidth')
    # Rebuild the actual source outline rather than replacing it with a plain
    # rectangle or an imported BREP. Existing upper wall finger joints remain.
    left = [('-CutMargin', '-CutMargin', 'Thickness+CutMargin', 'Thickness+CutMargin'),
            ('-CutMargin', 'UpperWidth-Thickness', 'Thickness+CutMargin', 'Thickness+CutMargin')]
    left += [('-CutMargin', f'Thickness+{1+2*i}*UpperEndPitch',
              'Thickness+CutMargin', 'UpperEndPitch') for i in range(6)]
    cut(body, 'OriginalEndJoints', '03 Исходные шипы торца верхнего поддона', left)
    edges = []
    for y in ('-CutMargin', 'UpperWidth-Thickness'):
        edges += [(f'Thickness+{1+2*i}*UpperSidePitch', y,
                   'UpperSidePitch', 'Thickness+CutMargin') for i in range(6)]
        edges += [('Thickness+UpperSideJointLength',y,
                   'CaseLength-Thickness-UpperSideJointLength+CutMargin','Thickness+CutMargin')]
    outline = cut(body, 'OriginalSideJoints', '04 Исходные стыки боковых стенок верха', edges)
    slots = [(x, y, 'Thickness+2*FitClearance', 'TopTenonWidth+2*FitClearance')
             for x in ('EndInset-FitClearance',
                       'CaseLength-EndInset-Thickness-FitClearance')
             for y in ('TopTab1-UpperOffsetY-FitClearance',
                       'TopTab2-UpperOffsetY-FitClearance')]
    cut(body, 'LowerWallMortises', '05 Четыре ответных паза под шипы торцевых стенок', slots)
    body.Placement.Base = V(-3,0,-3)
    body.setExpression('Placement.Base.z', '-Dimensions.Thickness')
    doc.recompute()
    return body, outline


def world(shape, placement):
    result = shape.copy()
    result.Placement = placement.multiply(result.Placement)
    return result


def value(doc, alias):
    val = getattr(doc.Dimensions, alias)
    return float(val.Value if hasattr(val,'Value') else val)


def validate(doc, bodies, original_upper=None, original_outline=None):
    errors = []
    sketches = [o for o in doc.Objects if o.TypeId == 'Sketcher::SketchObject']
    for s in sketches:
        if not s.FullyConstrained or s.solve() != 0 or 'Invalid' in s.State:
            errors.append(['sketch_not_constrained',s.Name,s.getStatusString()])
        if any(c.Type == 'Block' for c in s.Constraints):
            errors.append(['blocked_geometry',s.Name])
    for o in doc.Objects:
        if o.isDerivedFrom('PartDesign::Feature') and o.TypeId != 'PartDesign::Body':
            if o.Shape.isNull() or not o.Shape.isValid() or len(o.Shape.Solids) != 1:
                errors.append(['invalid_history_feature',o.Name,str(o.State)])
    overlaps = []
    for a,b in itertools.combinations(bodies,2):
        overlap = a.Shape.common(b.Shape).Volume
        overlaps.append(dict(a=a.Name,b=b.Name,volume_mm3=overlap))
        if overlap > 1e-5:
            errors.append(['panels_overlap',a.Name,b.Name,overlap])
    bottom = doc.Bottom.Shape.BoundBox; upper = doc.Upper.Shape.BoundBox
    for a,b in [(bottom.XMin,upper.XMin),(bottom.XMax,upper.XMax),
                (bottom.XLength,value(doc,'CaseLength')),
                (bottom.YLength,value(doc,'CaseWidth'))]:
        if abs(a-b)>1e-6:
            errors.append(['outer_dimensions_mismatch',a,b])
    t=value(doc,'Thickness'); c=value(doc,'FitClearance')
    tab_width=value(doc,'TopTenonWidth')
    top_checks=[]
    original_world = world(doc.UpperOriginalSideJoints.Shape,doc.Upper.Placement)
    for end in (doc.Left,doc.Right):
        x=end.Shape.BoundBox.XMin
        for alias in ('TopTab1','TopTab2'):
            y=value(doc,alias)-value(doc,'UpperOffsetY')
            tongue=Part.makeBox(t,tab_width,t,V(x,y,-t))
            in_end=end.Shape.common(tongue).Volume
            in_upper=doc.Upper.Shape.common(tongue).Volume
            source_available=original_world.common(tongue).Volume
            expected=t*t*tab_width
            if abs(in_end-expected)>1e-5 or in_upper>1e-5 or abs(source_available-expected)>1e-5:
                errors.append(['top_tenon_not_matching',end.Name,alias,in_end,in_upper,source_available])
            # Lower the top slightly: the surrounding shoulder must stop it.
            lowered=doc.Upper.Shape.copy()
            lowered.translate(V(0,0,-0.1))
            stop=lowered.common(end.Shape).Volume
            if stop<1e-3:
                errors.append(['upper_not_supported',end.Name,stop])
            top_checks.append(dict(end=end.Name,tab=alias,tenon_volume_mm3=in_end,
                                   upper_overlap_mm3=in_upper,shoulder_stop_mm3=stop))
    source_difference=None
    if original_upper is not None:
        rebuilt=world(original_outline.Shape,doc.Upper.Placement)
        source_difference=rebuilt.cut(original_upper).Volume+original_upper.cut(rebuilt).Volume
        if source_difference>1e-4:
            errors.append(['source_upper_outline_changed',source_difference])
        cut_expected=4*t*(t+2*c)*(tab_width+2*c)
        removed=original_upper.Volume-doc.Upper.Shape.Volume
        if abs(removed-cut_expected)>1e-4:
            errors.append(['upper_difference_not_only_four_mortises',removed,cut_expected])
    gap_front=upper.YMin-(doc.Front.Shape.BoundBox.YMax)
    gap_rear=doc.Rear.Shape.BoundBox.YMin-upper.YMax
    if min(gap_front,gap_rear)<=0:
        errors.append(['no_side_gap',gap_front,gap_rear])
    result=dict(errors=errors,production_bodies=len(bodies),sketches=len(sketches),
                all_sketches_fully_constrained=all(s.FullyConstrained for s in sketches),
                imported_production_solids=0,block_constraints=0,
                upper_lower_length_mm=bottom.XLength,base_width_mm=bottom.YLength,
                body_height_to_upper_mm=value(doc,'CaseHeight'),
                side_gaps_to_inner_walls_mm=[gap_front,gap_rear],
                end_wall_inset_mm=value(doc,'EndInset'),
                top_tenon_checks=top_checks,panel_overlaps=overlaps,
                original_upper_outline_difference_mm3=source_difference,
                laser_kerf_compensation_mm=0,fit_clearance_per_side_mm=c,
                verification_scope='Nominal CAD only; no physical fit or strength test')
    if errors:
        raise RuntimeError(json.dumps(result,ensure_ascii=False))
    return result


def setup_view(doc):
    import FreeCADGui as Gui
    for o in doc.Objects:
        if o.ViewObject:
            o.ViewObject.Visibility=False
    for body in (o for o in doc.Objects if o.TypeId=='PartDesign::Body'):
        body.ViewObject.Visibility=True
        body.Tip.ViewObject.Visibility=True
        for o in (body,body.Tip):
            o.ViewObject.ShapeColor=(0.79,0.62,0.40) if body.Name!='Upper' else (0.91,0.77,0.54)
            o.ViewObject.LineColor=(0.22,0.17,0.10)
    doc.Upper.Tip.ViewObject.Transparency=50
    doc.Upper.ViewObject.Transparency=50
    App.setActiveDocument(doc.Name)
    Gui.Selection.clearSelection()
    view=Gui.activeDocument().activeView()
    view.viewAxonometric(); view.fitAll()


def export_flat(assembly_path, expected_volumes):
    destination=OUT/'enclosure-flat.FCStd'
    shutil.copyfile(assembly_path,destination)
    flat=App.openDocument(str(destination),True,True)
    flat.Label='Раскладка для резки — нижний корпус и верх с пазами'
    specs=[('Bottom',(0,0)),('Front',(0,160)),('Rear',(0,235)),
           ('Left',(363,0)),('Right',(363,85)),('Upper',(0,320))]
    panels=[]
    for name,offset in specs:
        body=flat.getObject(name)
        for axis in ('x','y','z'):
            body.setExpression('Placement.Base.'+axis,None)
        body.Placement=App.Placement(V(offset[0],offset[1],0),App.Rotation())
        body.ViewObject.Transparency=0
        body.Tip.ViewObject.Transparency=0
    flat.recompute()
    for name,offset in specs:
        body=flat.getObject(name)
        contours=C.face_contours(body.Shape,(0,1))
        bb=body.Shape.BoundBox
        if abs(body.Shape.Volume-expected_volumes[name])>1e-4:
            raise RuntimeError('Flattening changed volume: '+name)
        panel=dict(name=name,offset_mm=list(offset),dimensions_mm=[bb.XLength,bb.YLength],
                   contours=contours,preview_label=body.Label,source_volume_mm3=body.Shape.Volume)
        if abs(sum(C.area(c['points']) for c in contours)*value(flat,'Thickness')-body.Shape.Volume)>1e-4:
            raise RuntimeError('Not a constant thickness panel: '+name)
        panels.append(panel)
        C.write_dxf(OUT/('panel-'+name.lower()+'.dxf'),[dict(panel,offset_mm=[0,0])])
    for a,b in itertools.combinations([flat.getObject(n) for n,_ in specs],2):
        if a.Shape.distToShape(b.Shape)[0]<9.99:
            raise RuntimeError('Cut layout gap too small: '+a.Name+' '+b.Name)
    C.write_dxf(OUT/'enclosure-cut.dxf',panels)
    C.write_dxf(OUT/'enclosure-cut-lower.dxf',[p for p in panels if p['name']!='Upper'])
    (OUT/'panels.json').write_text(json.dumps(panels,ensure_ascii=False,indent=2))
    flat.recompute()
    flat.saveAs(str(destination))
    App.closeDocument(flat.Name)
    return dict(flat_file=str(destination),dxf_file=str(OUT/'enclosure-cut.dxf'),
                panels=len(panels),closed_contours=sum(len(p['contours']) for p in panels))


def main():
    if 'MatchedLowerEnclosure' in App.listDocuments():
        raise RuntimeError('Output document already open; inspect before rebuilding')
    OUT.mkdir(exist_ok=True)
    source_hash=hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    source=next((d for d in App.listDocuments().values() if d.FileName==str(SOURCE)),None)
    opened=source is None
    if opened:
        source=App.openDocument(str(SOURCE),True,True)
    original=source.TrayBase.Shape.copy()
    bounds=original.BoundBox
    if any(abs(a-b)>1e-5 for a,b in zip(
            [bounds.XMin,bounds.XMax,bounds.YMin,bounds.YMax,bounds.ZMin,bounds.ZMax],
            [-3,350,0,123,-3,0])):
        raise RuntimeError('Original upper geometry changed; remeasure before rebuilding')
    doc=App.newDocument('MatchedLowerEnclosure')
    doc.Label='Нижний корпус 353 × 150 — верх на торцевых шипах'
    sheet=parameters(doc)
    bodies=[lower_body(doc,n,l) for n,l in [('Bottom','01 Нижнее основание'),
        ('Front','02 Передняя длинная стенка'),('Rear','03 Задняя длинная стенка'),
        ('Left','04 Торец под хлебом — два верхних шипа'),
        ('Right','05 Торец под актуатором — два верхних шипа')]]
    top,outline=upper_body(doc)
    bodies.append(top)
    doc.recompute()
    nominal=validate(doc,bodies,original,outline)
    checks=[]
    for alias,new in [('CaseLength','363 mm'),('CaseWidth','156 mm'),
                      ('CaseHeight','70 mm'),('FitClearance','0.1 mm')]:
        cell=sheet.getCellFromAlias(alias)
        old=sheet.getContents(cell)
        sheet.set(cell,new); doc.recompute()
        validate(doc,bodies)
        checks.append(dict(parameter=alias,test_value=new))
        sheet.set(cell,old); doc.recompute()
        validate(doc,bodies,original,outline)
    nominal['parameter_rebuild_checks']=checks
    nominal['source_file_unchanged']=hashlib.sha256(SOURCE.read_bytes()).hexdigest()==source_hash
    if not nominal['source_file_unchanged']:
        raise RuntimeError('Source changed on disk during build')
    nominal['original_upper_bounds_mm']=[-3,350,0,123,-3,0]
    setup_view(doc)
    destination=OUT/'enclosure-assembly.FCStd'
    doc.recompute(); doc.saveAs(str(destination))
    nominal['assembly/draft/exports']=export_flat(destination,{b.Name:b.Shape.Volume for b in bodies})
    (OUT/'validation.json').write_text(json.dumps(nominal,ensure_ascii=False,indent=2))
    if opened:
        App.closeDocument(source.Name)
    setup_view(doc)
    import FreeCADGui as Gui
    Gui.activeDocument().activeView().saveImage(str(OUT/'assembly-preview.png'),1600,1000,'White')
    print(json.dumps(dict(file=str(destination),length_mm=353,width_mm=150,
                         gaps_mm=nominal['side_gaps_to_inner_walls_mm'],
                         bodies=len(bodies),sketches=nominal['sketches'],
                         exports=nominal['assembly/draft/exports'],errors=nominal['errors']),ensure_ascii=False))
    return doc


if __name__=='__main__':
    main()

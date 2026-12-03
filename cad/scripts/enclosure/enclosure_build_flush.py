"""Five laser-cuttable lower panels; ready-made upper base stays unchanged.

Primary artifact is a flat native FreeCAD document. A separate assembly shows
the original upper base resting in 3 mm deep end-wall outline notches.
"""
from pathlib import Path
import hashlib
import importlib.util
import itertools
import json
import re
import shutil

import FreeCAD as App
import Part

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'enclosure/fit-flush'
SOURCE=ROOT/'assembly/draft/assembly-draft.FCStd'
V=App.Vector
_spec=importlib.util.spec_from_file_location('_flush_helpers',ROOT/'scripts/enclosure/enclosure_build_matched.py')
M=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
H=M.H
C=M.C

DEFAULTS=dict(CaseLength=353.,CaseWidth=150.,CaseHeight=68.,Thickness=3.,
              UpperWidth=123.,UpperThickness=3.,UpperOffsetY=12.,EndInset=6.,
              FitClearance=0.,CutMargin=1.,VentWidth=5.,VentHeight=15.,
              VentFirstX=35.,VentBottom=17.,VentPitch=12.,PanelGap=10.)
FORMULAS=dict(LongPitch='(CaseLength-2*Thickness)/19',
              ShortPitch='(CaseWidth-4*Thickness)/9',
              CornerPitch='(CaseHeight-Thickness)/7')
H.VALUES.clear()
H.VALUES.update(DEFAULTS)
for _name,_formula in FORMULAS.items():
    H.VALUES[_name]=eval(_formula,{'__builtins__':{}},H.VALUES)


def parameters(doc):
    sheet=doc.addObject('Spreadsheet::Sheet','Dimensions')
    sheet.Label='00 Размеры — готовый верх не изменять'
    aliases=list(DEFAULTS)+list(FORMULAS)
    cells={name:'B'+str(i) for i,name in enumerate(aliases,2)}
    labels=dict(CaseLength='Общая внешняя длина, как у готового верха',
                CaseWidth='Ширина нижнего основания',
                CaseHeight='Полная высота нижних стенок; верхняя плоскость Z=0',
                Thickness='Толщина новых фанерных панелей',
                UpperWidth='Габарит готового верхнего основания по ширине',
                UpperThickness='Толщина готового верха = глубина опорной выемки',
                UpperOffsetY='Прежний передний внешний отступ верха',
                EndInset='Отступ торцевых стенок от края нижнего основания',
                FitClearance='Прибавка с каждой стороны нижних и боковых пазов',
                PanelGap='Минимальное расстояние между панелями в раскладке')
    for col,text in [('A1','Параметр'),('B1','Значение'),('C1','Назначение')]:
        sheet.set(col,text)
    for row,name in enumerate(aliases,2):
        sheet.set('A'+str(row),name)
        val=str(DEFAULTS[name])+' mm' if name in DEFAULTS else '='+re.sub(
            r'\b[A-Za-z][A-Za-z0-9_]*\b',lambda m:cells[m[0]],FORMULAS[name])
        sheet.set(cells[name],val)
        sheet.setAlias(cells[name],name)
        sheet.set('C'+str(row),labels.get(name,name))
    sheet.setStyle('A1:C1','bold','add')
    sheet.setColumnWidth('A',155); sheet.setColumnWidth('B',110)
    sheet.setColumnWidth('C',470)
    doc.recompute()
    return sheet


def panel(doc,name,label):
    end=name in ('Left','Right')
    width='CaseWidth' if end else 'CaseLength'
    height='CaseWidth' if name=='Bottom' else 'CaseHeight'
    body=M.pad_blank(doc,name,label,width,height)
    cut=M.cut
    if name=='Bottom':
        cuts=[(f'Thickness+{i}*LongPitch',y,'LongPitch','Thickness+CutMargin')
              for i in range(0,19,2) for y in ('-CutMargin','CaseWidth-Thickness')]
        cut(body,'LongJoints','03 Шип-паз длинных стенок',cuts)
        cuts=[(x,f'2*Thickness+{i}*ShortPitch-FitClearance',
               'Thickness+2*FitClearance','ShortPitch+2*FitClearance')
              for x in ('EndInset-FitClearance',
                        'CaseLength-EndInset-Thickness-FitClearance')
              for i in range(0,9,2)]
        cut(body,'EndMortises','04 Закрытые пазы нижних шипов торцов',cuts)
    elif end:
        cuts=[(f'2*Thickness+{i}*ShortPitch','-CutMargin',
               'ShortPitch','Thickness+CutMargin') for i in range(1,9,2)]
        cuts += [('-CutMargin','-CutMargin','2*Thickness+CutMargin','Thickness+CutMargin'),
                 ('CaseWidth-2*Thickness','-CutMargin','2*Thickness+CutMargin','Thickness+CutMargin')]
        cut(body,'BottomTenons','03 Пять нижних шипов в основание',cuts)
        cuts=[(x,f'Thickness+{i}*CornerPitch','Thickness+CutMargin',
               'CornerPitch+CutMargin' if i==6 else 'CornerPitch')
              for x in ('-CutMargin','CaseWidth-Thickness') for i in (0,2,4,6)]
        cut(body,'SideTenons','04 Боковые шипы в длинные стенки',cuts)
        cut(body,'UpperSeat','05 Опорная выемка 3 мм — верх заподлицо',[
            ('UpperOffsetY','CaseHeight-UpperThickness',
             'UpperWidth','UpperThickness+CutMargin')])
    else:
        cuts=[(f'Thickness+{i}*LongPitch','-CutMargin',
               'LongPitch','Thickness+CutMargin') for i in range(1,19,2)]
        cuts += [('-CutMargin','-CutMargin','Thickness+CutMargin','Thickness+CutMargin'),
                 ('CaseLength-Thickness','-CutMargin','Thickness+CutMargin','Thickness+CutMargin')]
        cut(body,'LowerJoints','03 Нижние шипы в основание',cuts)
        cuts=[(x,f'Thickness+{i}*CornerPitch-FitClearance',
               'Thickness+2*FitClearance','CornerPitch+2*FitClearance')
              for x in ('EndInset-FitClearance',
                        'CaseLength-EndInset-Thickness-FitClearance') for i in (1,3,5)]
        cut(body,'EndMortises','04 Закрытые пазы боковых шипов торцов',cuts)
        cut(body,'Vents','05 Вентиляция — 16 прорезей',[
            (f'VentFirstX+{i}*VentPitch','VentBottom','VentWidth','VentHeight') for i in range(16)])
    return body


def value(doc,alias):
    return float(getattr(doc.Dimensions,alias).Value)


NAMES=['Bottom','Front','Rear','Left','Right']


def arrange_flat(doc):
    exprs={'Bottom':('0 mm','0 mm'),
           'Front':('0 mm','Dimensions.CaseWidth+Dimensions.PanelGap'),
           'Rear':('0 mm','Dimensions.CaseWidth+Dimensions.CaseHeight+2*Dimensions.PanelGap'),
           'Left':('Dimensions.CaseLength+Dimensions.PanelGap','0 mm'),
           'Right':('Dimensions.CaseLength+Dimensions.PanelGap',
                    'Dimensions.CaseHeight+Dimensions.PanelGap')}
    for name in NAMES:
        body=doc.getObject(name)
        for axis in ('x','y','z'):
            body.setExpression('Placement.Base.'+axis,None)
        body.Placement=App.Placement()
        body.setExpression('Placement.Base.x',exprs[name][0])
        body.setExpression('Placement.Base.y',exprs[name][1])
    doc.recompute()


def arrange_assembly(doc):
    for name in NAMES:
        body=doc.getObject(name)
        for axis in ('x','y','z'):
            body.setExpression('Placement.Base.'+axis,None)
        body.Placement=App.Placement()
        body.setExpression('Placement.Base.z','-Dimensions.CaseHeight')
        if name in ('Front','Rear'):
            body.Placement.Rotation=App.Rotation(V(1,0,0),90)
            body.Placement.Base.x=-3
            body.setExpression('Placement.Base.y','-Dimensions.UpperOffsetY+'+(
                'Dimensions.Thickness' if name=='Front' else 'Dimensions.CaseWidth'))
        else:
            body.setExpression('Placement.Base.y','-Dimensions.UpperOffsetY')
            if name=='Bottom':
                body.Placement.Base.x=-3
            else:
                body.Placement.Rotation=App.Rotation(V(1,1,1),120)
                body.setExpression('Placement.Base.x','-3 mm+'+(
                    'Dimensions.EndInset' if name=='Left' else
                    'Dimensions.CaseLength-Dimensions.EndInset-Dimensions.Thickness'))
    doc.recompute()


def check_history(doc):
    sketches=[o for o in doc.Objects if o.TypeId=='Sketcher::SketchObject']
    for sketch in sketches:
        if sketch.solve()!=0 or not sketch.FullyConstrained or 'Invalid' in sketch.State:
            raise RuntimeError('Invalid or underconstrained sketch: '+sketch.Name)
        if any(c.Type=='Block' for c in sketch.Constraints):
            raise RuntimeError('Frozen sketch: '+sketch.Name)
    for obj in doc.Objects:
        if obj.isDerivedFrom('PartDesign::Feature'):
            H.check_feature(obj)
    return dict(native_bodies=5,sketches=len(sketches),fully_constrained=True,block_constraints=0)


def validate_flat(doc):
    result=check_history(doc)
    t=value(doc,'Thickness')
    bodies=[doc.getObject(n) for n in NAMES]
    for body in bodies:
        b=body.Shape.BoundBox
        if abs(b.ZMin)>1e-7 or abs(b.ZMax-t)>1e-7 or body.Placement.Rotation.Angle>1e-7:
            raise RuntimeError('Panel is not in the common XY plane: '+body.Name)
    distances=[]
    for a,b in itertools.combinations(bodies,2):
        distance=a.Shape.distToShape(b.Shape)[0]
        distances.append(dict(a=a.Name,b=b.Name,distance_mm=distance))
        if distance<value(doc,'PanelGap')-1e-6:
            raise RuntimeError('Flat panels are too close: '+a.Name+' '+b.Name)
    bounds=Part.makeCompound([b.Shape for b in bodies]).BoundBox
    result.update(all_panels_in_xy_plane=True,common_z_range_mm=[0,t],
                  layout_size_mm=[bounds.XLength,bounds.YLength],panel_distances=distances,
                  upper_in_cutting_document=False)
    return result


def validate_assembly(doc,original):
    result=check_history(doc)
    bodies=[doc.getObject(n) for n in NAMES]
    top=doc.ReadyUpper.Shape
    overlaps=[]
    for a,b in itertools.combinations(bodies+[doc.ReadyUpper],2):
        volume=a.Shape.common(b.Shape).Volume
        if volume>1e-5:
            raise RuntimeError('Assembly interference: '+a.Name+' '+b.Name+' '+str(volume))
        overlaps.append(dict(a=a.Name,b=b.Name,volume_mm3=volume))
    difference=top.cut(original).Volume+original.cut(top).Volume
    if difference>1e-5:
        raise RuntimeError('Ready-made upper base was modified')
    top_z=top.BoundBox.ZMax
    for body in bodies[1:]:
        if abs(body.Shape.BoundBox.ZMax-top_z)>1e-6:
            raise RuntimeError('Wall top is not flush: '+body.Name)
    stop_checks=[]
    lowered=top.copy(); lowered.translate(V(0,0,-0.1))
    for end in (doc.Left,doc.Right):
        stop=lowered.common(end.Shape).Volume
        if stop<1e-3:
            raise RuntimeError('No support under ready-made upper base: '+end.Name)
        # A probe across the original base thickness must find no old top tenon.
        seat=Part.makeBox(value(doc,'Thickness'),value(doc,'UpperWidth'),
                          value(doc,'UpperThickness'),
                          V(end.Shape.BoundBox.XMin,0,-value(doc,'UpperThickness')))
        overlap=end.Shape.common(seat).Volume
        if overlap>1e-5:
            raise RuntimeError('Unexpected material in upper seat: '+end.Name)
        stop_checks.append(dict(end=end.Name,lowering_0_1mm_interference_mm3=stop,
                                material_in_seat_mm3=overlap))
    gaps=[top.BoundBox.YMin-doc.Front.Shape.BoundBox.YMax,
          doc.Rear.Shape.BoundBox.YMin-top.BoundBox.YMax]
    result.update(upper_geometry_difference_mm3=difference,upper_unchanged=True,
        upper_top_and_wall_tops_z_mm=top_z,seat_depth_mm=value(doc,'UpperThickness'),
        seat_floor_z_mm=-value(doc,'UpperThickness'),support_checks=stop_checks,
        side_gaps_mm=gaps,upper_lower_length_mm=doc.Bottom.Shape.BoundBox.XLength,
        panel_overlaps=overlaps)
    return result


def setup_view(doc,flat):
    import FreeCADGui as Gui
    for obj in doc.Objects:
        if obj.ViewObject:
            obj.ViewObject.Visibility=False
    for name in NAMES:
        body=doc.getObject(name)
        body.ViewObject.Visibility=True; body.Tip.ViewObject.Visibility=True
        for obj in (body,body.Tip):
            obj.ViewObject.ShapeColor=(0.81,0.65,0.44)
            obj.ViewObject.LineColor=(0.17,0.13,0.08)
    top=doc.getObject('ReadyUpper')
    if top:
        top.ViewObject.Visibility=True
        top.ViewObject.ShapeColor=(0.55,0.73,0.89)
        top.ViewObject.LineColor=(0.10,0.25,0.4)
        top.ViewObject.Transparency=25
    App.setActiveDocument(doc.Name)
    Gui.Selection.clearSelection()
    view=Gui.activeDocument().activeView()
    view.viewTop() if flat else view.viewAxonometric()
    view.fitAll()
    view.saveImage(str(OUT/('cutting-layout.png' if flat else 'assembly-preview.png')),
                   1600,1000,'White')


def export_dxf(doc):
    panels=[]
    for name in NAMES:
        body=doc.getObject(name)
        box=body.Shape.BoundBox
        contours=C.face_contours(body.Shape,(0,1))
        area=sum(C.area(c['points']) for c in contours)
        if abs(area*value(doc,'Thickness')-body.Shape.Volume)>1e-4:
            raise RuntimeError('DXF contour lost material: '+name)
        p=dict(name=name,offset_mm=[box.XMin,box.YMin],dimensions_mm=[box.XLength,box.YLength],
               contours=contours,source_volume_mm3=body.Shape.Volume,preview_label=body.Label)
        panels.append(p)
        C.write_dxf(OUT/('panel-'+name.lower()+'.dxf'),[dict(p,offset_mm=[0,0])])
    C.write_dxf(OUT/'enclosure-cut.dxf',panels)
    (OUT/'panels.json').write_text(json.dumps(panels,ensure_ascii=False,indent=2))
    return dict(panels=5,closed_contours=sum(len(p['contours']) for p in panels),
                units='mm',scale='1:1',upper_included=False)


def main():
    if 'FlushLowerEnclosure' in App.listDocuments():
        raise RuntimeError('Output is already open; inspect before replacing it')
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
        raise RuntimeError('Original upper base changed; remeasure before building')
    doc=App.newDocument('FlushLowerEnclosure')
    doc.Label='РЕЗКА — пять панелей, готовый верх без изменений'
    sheet=parameters(doc)
    for name,label in [('Bottom','01 Нижнее основание 353 × 150'),
                       ('Front','02 Передняя стенка'),('Rear','03 Задняя стенка'),
                       ('Left','04 Торец под хлебом — опорная выемка 3 мм'),
                       ('Right','05 Торец под актуатором — опорная выемка 3 мм')]:
        panel(doc,name,label)
    arrange_flat(doc)
    flat_check=validate_flat(doc)
    rebuilds=[]
    for alias,new in [('CaseLength','363 mm'),('CaseWidth','156 mm'),('CaseHeight','73 mm')]:
        cell=sheet.getCellFromAlias(alias); old=sheet.getContents(cell)
        sheet.set(cell,new); doc.recompute(); validate_flat(doc)
        sheet.set(cell,old); doc.recompute(); validate_flat(doc)
        rebuilds.append(dict(parameter=alias,test_value=new))
    setup_view(doc,True)
    flat_path=OUT/'enclosure-flat.FCStd'
    doc.saveAs(str(flat_path))
    exports=export_dxf(doc)
    assembly_path=OUT/'enclosure-assembly.FCStd'
    shutil.copyfile(flat_path,assembly_path)
    assembly=App.openDocument(str(assembly_path),False,False)
    assembly.Label='Проверка сборки — готовый верх заподлицо'
    arrange_assembly(assembly)
    ref=assembly.addObject('Part::Feature','ReadyUpper')
    ref.Label='90 ГОТОВЫЙ ВЕРХ — без изменений, в резку не включать'
    ref.Shape=original.copy()
    assembly.recompute()
    assembly_check=validate_assembly(assembly,original)
    setup_view(assembly,False)
    assembly.saveAs(str(assembly_path))
    if opened:
        App.closeDocument(source.Name)
    setup_view(doc,True)
    doc.save()
    report=dict(errors=[],flat=flat_check,assembly=assembly_check,exports=exports,
        parameter_rebuild_checks=rebuilds,
        source_unchanged=hashlib.sha256(SOURCE.read_bytes()).hexdigest()==source_hash,
        laser_kerf_compensation_mm=0,physical_fit_tested=False)
    if not report['source_unchanged']:
        raise RuntimeError('Source file changed on disk')
    (OUT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(dict(flat_file=str(flat_path),dxf=str(OUT/'enclosure-cut.dxf'),
                         assembly=str(assembly_path),layout_mm=flat_check['layout_size_mm'],
                         upper_unchanged=True,seat_depth_mm=3,errors=[]),ensure_ascii=False))
    return doc


if __name__=='__main__':
    main()

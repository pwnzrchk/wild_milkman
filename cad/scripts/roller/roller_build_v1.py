"""Editable rail-free fork and roller V1, individual native files and STL.

Only printed parts are production bodies. Metal hardware, eye and actuator
case in the assembly are dimensional references, not strength-rated parts.
"""
from pathlib import Path
import importlib.util
import itertools
import json
import math
import re

import FreeCAD as App
import Part
import Sketcher
import Mesh
import MeshPart

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'roller/assembly-v1'
V=App.Vector
_spec=importlib.util.spec_from_file_location('_simple_roller_helpers',ROOT/'scripts/enclosure/enclosure_build_matched.py')
M=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
H=M.H

DEFAULTS=dict(RollerDiameter=20.,RollerLength=100.,AxleDiameter=6.5,
              RollerBore=7.,CheekBore=6.8,RollerEndGap=0.7,CheekThickness=5.,
              CheekFront=-10.,ForkHeight=20.,RollerAxisOffset=7.,
              RodAxisOffset=15.,BridgeFront=16.,BridgeThickness=8.,
              PinOffset=26.,RearProjection=13.,PinDiameter=6.5,PinBore=6.8,
              EyeDiameter=18.,EyeThickness=8.,EyeHole=7.,RodDiameter=19.,
              SaddleClearance=0.2,EyeRodOverlap=2.,BreadHeight=15.,
              AxleLength=120.,CaseFrontDistance=15.,CaseDiameter=35.,
              CaseBore=19.5,Stroke=0.,MaxStroke=100.,CutMargin=1.)
FORMULAS=dict(InnerHalf='RollerLength/2+RollerEndGap',
              OuterHalf='InnerHalf+CheekThickness',
              BridgeRear='PinOffset+RearProjection',
              BridgeTop='RodAxisOffset-EyeThickness/2',
              BridgeBottom='BridgeTop-BridgeThickness',
              SaddleStart='PinOffset+EyeDiameter/2-EyeRodOverlap',
              SaddleDiameter='RodDiameter+2*SaddleClearance',
              ForkBaseHeight='BreadHeight+RollerDiameter/2-RollerAxisOffset',
              RollerAxisHeight='BreadHeight+RollerDiameter/2',
              RodAxisHeight='ForkBaseHeight+RodAxisOffset',
              EyeTop='RodAxisOffset+EyeThickness/2')
H.VALUES.clear(); H.VALUES.update(DEFAULTS)
for _key,_formula in FORMULAS.items():
    H.VALUES[_key]=eval(_formula,{'__builtins__':{}},H.VALUES)


def number(text):
    return float(eval(text,{'__builtins__':{}},H.VALUES))


def parameters(doc):
    sheet=doc.addObject('Spreadsheet::Sheet','Dimensions')
    sheet.Label='00 Размеры V1 — проушина 8 мм пока допущение'
    aliases=list(DEFAULTS)+list(FORMULAS)
    cells={a:'B'+str(i) for i,a in enumerate(aliases,2)}
    labels=dict(RollerDiameter='Наружный диаметр из референса',
        RollerLength='Рабочая длина из референса',AxleDiameter='Металлическая ось, не печатать',
        RollerBore='Отверстие для свободного вращения на оси 6,5',
        CheekBore='Посадочные отверстия оси в вилке',
        RollerEndGap='Зазор от торца валика до щеки с каждой стороны',
        EyeDiameter='ДОПУЩЕНИЕ: наружный диаметр проушины из референса',
        EyeThickness='ДОПУЩЕНИЕ: толщина проушины; не вычислена по хлебу',
        EyeHole='Подтверждённое пользователем отверстие наконечника',
        RodDiameter='Подтверждённый пользователем диаметр штока 19 мм',
        BreadHeight='ДОПУЩЕНИЕ: 1,5 см = 15 мм',
        PinDiameter='Гладкий металлический палец со съёмной фиксацией',
        PinBore='Отверстие пальца в печатной поперечине',
        RearProjection='Выступ вилки назад от центра пальца',
        CaseFrontDistance='ДОПУЩЕНИЕ: от пальца до корпуса при втянутом штоке',
        CaseDiameter='Справочный корпус актуатора, не подтверждён замером',
        Stroke='Положение сборки: выдвижение, 0…100 мм')
    for cell,text in [('A1','Параметр'),('B1','Значение'),('C1','Назначение')]: sheet.set(cell,text)
    for row,name in enumerate(aliases,2):
        sheet.set('A'+str(row),name)
        val='='+str(DEFAULTS[name])+' mm' if name in DEFAULTS else '='+re.sub(
            r'\b[A-Za-z][A-Za-z0-9_]*\b',lambda m:cells[m[0]],FORMULAS[name])
        sheet.set(cells[name],val); sheet.setAlias(cells[name],name)
        sheet.set('C'+str(row),labels.get(name,name))
    sheet.setStyle('A1:C1','bold','add')
    sheet.setColumnWidth('A',160); sheet.setColumnWidth('B',110); sheet.setColumnWidth('C',440)
    doc.recompute()
    return sheet


def val(doc,name):
    return float(getattr(doc.Dimensions,name).Value)


def circles(body,name,label,specs,z='0',rotation=None,x='0',y='0'):
    sketch=body.newObject('Sketcher::SketchObject',name)
    sketch.Label=label
    if rotation: sketch.Placement.Rotation=rotation
    for axis,formula in [('x',x),('y',y),('z',z)]:
        sketch.setExpression('Placement.Base.'+axis,H.expression(formula))
    for index,(cx,cy,diameter) in enumerate(specs,1):
        a,b,d=map(number,(cx,cy,diameter))
        geo=sketch.addGeometry(Part.Circle(V(a,b,0),V(0,0,1),d/2),False)
        ci=sketch.addConstraint(Sketcher.Constraint('Diameter',geo,d))
        sketch.renameConstraint(ci,'C'+str(index)+'_Diameter')
        sketch.setExpression('Constraints['+str(ci)+']',H.expression(diameter))
        if a==0 and b==0:
            sketch.addConstraint(Sketcher.Constraint('Coincident',geo,3,-1,1))
        else:
            if a==0: sketch.addConstraint(Sketcher.Constraint('PointOnObject',geo,3,-2))
            else:
                ci=sketch.addConstraint(Sketcher.Constraint('DistanceX',geo,3,a))
                sketch.setExpression('Constraints['+str(ci)+']',H.expression(cx))
            if b==0: sketch.addConstraint(Sketcher.Constraint('PointOnObject',geo,3,-1))
            else:
                ci=sketch.addConstraint(Sketcher.Constraint('DistanceY',geo,3,b))
                sketch.setExpression('Constraints['+str(ci)+']',H.expression(cy))
    body.Document.recompute()
    if not sketch.FullyConstrained or sketch.solve()!=0 or 'Invalid' in sketch.State:
        raise RuntimeError('Invalid circular sketch '+sketch.Name)
    return sketch


def pad(body,name,label,profile,length):
    obj=body.newObject('PartDesign::Pad',name)
    obj.Label=label; obj.Profile=profile
    obj.setExpression('Length',H.expression(length)); obj.Refine=True
    body.Document.recompute(); H.check_feature(obj)
    return obj


def pocket(body,name,label,profile,length=None,reversed=False):
    obj=body.newObject('PartDesign::Pocket',name)
    obj.Label=label; obj.Profile=profile; obj.Reversed=reversed; obj.Refine=True
    if length is None: obj.Type=1
    else: obj.setExpression('Length',H.expression(length))
    body.Document.recompute(); H.check_feature(obj)
    return obj


def fork(doc):
    body=doc.addObject('PartDesign::Body','Fork')
    body.Label='01 Простая П-вилка — без рельс'
    base=H.sketch_rectangles(body,'BridgeSketch','01 Поперечина — размерный эскиз',[
        ('BridgeFront','-OuterHalf','BridgeRear-BridgeFront','2*OuterHalf')],top=False)
    base.setExpression('Placement.Base.z','Dimensions.BridgeBottom')
    doc.recompute()
    pad(body,'BridgePad','02 Поперечина толщиной 8 мм',base,'BridgeThickness')
    cheek=H.sketch_rectangles(body,'CheeksSketch','03 Две щеки — зазоры по 0,7 мм',[
        ('CheekFront','-OuterHalf','BridgeRear-CheekFront','CheekThickness'),
        ('CheekFront','InnerHalf','BridgeRear-CheekFront','CheekThickness')],top=False)
    pad(body,'CheeksPad','04 Щёки толщиной 5 мм',cheek,'ForkHeight')
    bore=circles(body,'AxleHoleSketch','05 Ось валика — отверстия Ø6,8',
        [('0','RollerAxisOffset','CheekBore')],
        rotation=App.Rotation(V(1,0,0),90),y='-OuterHalf')
    pocket(body,'AxleHole','06 Сквозное отверстие через обе щеки',bore)
    mount=circles(body,'MountHoleSketch','07 Палец крепления — отверстие Ø6,8',
        [('PinOffset','0','PinBore')],z='ForkHeight')
    pocket(body,'MountHole','08 Отверстие под металлический палец Ø6,5',mount)
    saddle=circles(body,'SaddleSketch','09 Седло под шток Ø19 — зазор 0,2',
        [('0','RodAxisOffset','SaddleDiameter')],
        rotation=App.Rotation(V(1,1,1),120),x='SaddleStart')
    pocket(body,'Saddle','10 Короткое седло — ограничение поворота вилки',saddle,
           'BridgeRear-SaddleStart+CutMargin',True)
    return body


def roller(doc):
    body=doc.addObject('PartDesign::Body','Roller')
    body.Label='01 Валик Ø20 × 100 — ось Ø6,5'
    profile=circles(body,'RollerOutlineSketch','01 Наружный диаметр Ø20',[
        ('0','0','RollerDiameter')])
    pad(body,'RollerPad','02 Цилиндр длиной 100 мм',profile,'RollerLength')
    bore=circles(body,'RollerBoreSketch','03 Отверстие Ø7 под металлическую ось Ø6,5',[
        ('0','0','RollerBore')],z='RollerLength')
    pocket(body,'RollerBore','04 Сквозное отверстие для свободного вращения',bore)
    return body


def check_native(doc):
    sketches=[o for o in doc.Objects if o.TypeId=='Sketcher::SketchObject']
    for s in sketches:
        if not s.FullyConstrained or s.solve()!=0 or 'Invalid' in s.State:
            raise RuntimeError('Unconstrained sketch '+s.Name)
        if any(c.Type=='Block' for c in s.Constraints): raise RuntimeError('Frozen sketch '+s.Name)
    for o in doc.Objects:
        if o.isDerivedFrom('PartDesign::Feature'): H.check_feature(o)
    return dict(sketches=len(sketches),all_sketches_fully_constrained=True,block_constraints=0)


def appearance(doc,bodies,filename):
    import FreeCADGui as Gui
    for o in doc.Objects:
        if o.ViewObject: o.ViewObject.Visibility=False
    for body in bodies:
        body.ViewObject.Visibility=True; body.Tip.ViewObject.Visibility=True
        color=(.22,.48,.72) if body.Name=='Fork' else (.86,.73,.49)
        for o in (body,body.Tip):
            o.ViewObject.ShapeColor=color; o.ViewObject.LineColor=(.13,.16,.19)
    App.setActiveDocument(doc.Name); Gui.Selection.clearSelection()
    view=Gui.activeDocument().activeView()
    view.viewAxonometric(); view.fitAll()
    view.saveImage(str(OUT/filename),1500,950,'White')


def export_print(doc,body,stem):
    check_native(doc)
    shape=body.Shape.copy(); b=shape.BoundBox
    shape.translate(V(-b.XMin,-b.YMin,-b.ZMin))
    mesh=MeshPart.meshFromShape(Shape=shape,LinearDeflection=.03,AngularDeflection=.08,Relative=False)
    stl=OUT/(stem+'.stl'); mesh.write(str(stl))
    back=Mesh.Mesh(str(stl))
    if not back.isSolid() or back.hasNonManifolds() or back.countComponents()!=1:
        raise RuntimeError('Invalid STL '+stem)
    volume_error=abs(abs(back.Volume)-shape.Volume)/shape.Volume
    if volume_error>.003: raise RuntimeError('STL tessellation volume error '+stem)
    shape.exportStep(str(OUT/(stem+'.step')))
    reread=Part.read(str(OUT/(stem+'.step')))
    if not reread.isValid() or len(reread.Solids)!=1 or abs(reread.Volume-shape.Volume)>1e-4:
        raise RuntimeError('STEP round trip changed '+stem)
    return dict(name=stem,bounds_mm=[b.XLength,b.YLength,b.ZLength],
        volume_mm3=shape.Volume,stl_closed=True,stl_components=1,stl_facets=back.CountFacets,
        stl_relative_volume_error=volume_error,step_round_trip=True)


def reference(doc,name,label,shape,color=(.64,.67,.70),moving=True):
    obj=doc.addObject('Part::Feature',name)
    obj.Label=label; obj.Shape=shape
    obj.ViewObject.ShapeColor=color; obj.ViewObject.LineColor=(.17,.19,.22)
    if moving: obj.setExpression('Placement.Base.x','-Dimensions.Stroke')
    return obj


def assembly_references(doc):
    p={a:val(doc,a) for a in list(DEFAULTS)+list(FORMULAS)}
    z=p['ForkBaseHeight']; px=p['PinOffset']; eye_bottom=z+p['BridgeTop']
    eye=Part.makeCylinder(p['EyeDiameter']/2,p['EyeThickness'],V(px,0,eye_bottom)).cut(
        Part.makeCylinder(p['EyeHole']/2,p['EyeThickness']+2,V(px,0,eye_bottom-1)))
    reference(doc,'ActuatorEye','Проушина: Ø7 подтверждён, Ø18 × 8 — допущение',eye)
    rod=reference(doc,'ActuatorRod','Шток Ø19 — подтверждён пользователем',
        Part.makeCylinder(p['RodDiameter']/2,50,V(p['SaddleStart'],0,p['RodAxisHeight']),V(1,0,0)))
    # A native cylinder keeps the tube length in the reference updated with stroke.
    doc.removeObject(rod.Name)
    rod=doc.addObject('Part::Cylinder','ActuatorRod')
    rod.Label='Шток Ø19 — справочная кинематика'
    rod.Placement.Rotation=App.Rotation(V(0,1,0),90)
    rod.setExpression('Radius','Dimensions.RodDiameter/2')
    rod.setExpression('Height','50 mm+Dimensions.Stroke')
    rod.setExpression('Placement.Base.x','Dimensions.SaddleStart-Dimensions.Stroke')
    rod.setExpression('Placement.Base.z','Dimensions.RodAxisHeight')
    rod.ViewObject.ShapeColor=(.68,.70,.72)
    tube=Part.makeCylinder(p['CaseDiameter']/2,60,V(px+p['CaseFrontDistance'],0,p['RodAxisHeight']),V(1,0,0)).cut(
         Part.makeCylinder(p['CaseBore']/2,62,V(px+p['CaseFrontDistance']-1,0,p['RodAxisHeight']),V(1,0,0)))
    reference(doc,'ActuatorCase','Корпус актуатора — условный габарит из референса',tube,(.38,.41,.44),False)
    axle=Part.makeCylinder(p['AxleDiameter']/2,p['AxleLength'],
                          V(0,-p['AxleLength']/2,p['RollerAxisHeight']),V(0,1,0))
    reference(doc,'MetalAxle','МЕТАЛЛ: ось Ø6,5 × 120 — не печатать',axle)
    for suffix,start in [('Front',-p['OuterHalf']-3.3),('Rear',p['OuterHalf']+.3)]:
        collar=Part.makeCylinder(6,3,V(0,start,p['RollerAxisHeight']),V(0,1,0)).cut(
               Part.makeCylinder(3.4,5,V(0,start-1,p['RollerAxisHeight']),V(0,1,0)))
        reference(doc,'AxleCollar'+suffix,'МЕТАЛЛ: стопор оси — справочный габарит',collar)
    pin=Part.makeCylinder(p['PinDiameter']/2,p['EyeTop'],V(px,0,z)).fuse(
        Part.makeCylinder(5.5,2,V(px,0,z+p['EyeTop'])))
    groove=Part.makeCylinder(3.6,.9,V(px,0,z+1.25)).cut(
           Part.makeCylinder(2.8,1.1,V(px,0,z+1.15)))
    pin=pin.cut(groove).removeSplitter()
    reference(doc,'EyePin','МЕТАЛЛ: палец Ø6,5 с головкой и канавкой — не печатать',pin)
    washer=Part.makeCylinder(6,.8,V(px,0,z+2.2)).cut(
           Part.makeCylinder(3.5,1,V(px,0,z+2.1)))
    reference(doc,'PinWasher','МЕТАЛЛ: шайба под поперечиной',washer)
    ring=Part.makeCylinder(5.5,.8,V(px,0,z+1.3)).cut(
         Part.makeCylinder(2.9,1,V(px,0,z+1.2)))
    ring=ring.cut(Part.makeBox(6,2,1.2,V(px,-1,z+1.1))).removeSplitter()
    reference(doc,'PinClip','МЕТАЛЛ: съёмный фиксатор в канавке — условный типоразмер',ring)
    bread=reference(doc,'BreadReference','Хлеб высотой 15 — ориентир, не печатать',
        Part.makeBox(110,110,p['BreadHeight'],V(-55,-55,0)),(.77,.64,.44),False)
    bread.ViewObject.Transparency=85
    doc.recompute()


def check_assembly(doc):
    result=check_native(doc)
    errors=[]; checks=[]
    pairs=[('Fork','Roller'),('Fork','MetalAxle'),('Fork','ActuatorEye'),
           ('Fork','ActuatorRod'),('Fork','EyePin'),('Fork','PinWasher'),
           ('Fork','PinClip'),('Roller','MetalAxle'),('EyePin','ActuatorEye'),
           ('EyePin','ActuatorRod'),('EyePin','PinWasher'),('EyePin','PinClip'),
           ('Fork','AxleCollarFront'),('Fork','AxleCollarRear')]
    for a,b in pairs:
        overlap=doc.getObject(a).Shape.common(doc.getObject(b).Shape).Volume
        if overlap>1e-5: errors.append(['interference',a,b,overlap])
        checks.append(dict(a=a,b=b,overlap_mm3=overlap))
    for name in ['Fork','Roller','MetalAxle','EyePin','PinWasher','PinClip']:
        overlap=doc.getObject(name).Shape.common(doc.BreadReference.Shape).Volume
        if overlap>1e-5: errors.append(['bread_interference',name,overlap])
    slide=[]
    cell=doc.Dimensions.getCellFromAlias('Stroke')
    for stroke in [0,50,100]:
        doc.Dimensions.set(cell,str(stroke)+' mm'); doc.recompute()
        gap=doc.Fork.Shape.distToShape(doc.ActuatorCase.Shape)[0]
        overlap=doc.Fork.Shape.common(doc.ActuatorCase.Shape).Volume
        if gap<1.99 or overlap>1e-5: errors.append(['case_interference',stroke,gap,overlap])
        rod_overlap=doc.Fork.Shape.common(doc.ActuatorRod.Shape).Volume
        if rod_overlap>1e-5: errors.append(['rod_interference',stroke,rod_overlap])
        slide.append(dict(stroke_mm=stroke,case_distance_mm=gap,rod_overlap_mm3=rod_overlap))
    doc.Dimensions.set(cell,'0 mm'); doc.recompute()
    result.update(errors=errors,interferences=checks,stroke_checks=slide,
        roller_bottom_mm=val(doc,'RollerAxisHeight')-val(doc,'RollerDiameter')/2,
        roller_axis_height_mm=val(doc,'RollerAxisHeight'),rod_axis_height_mm=val(doc,'RodAxisHeight'),
        no_rails=True,prototype_only=True,strength_rated=False,rod_anti_rotation_verified=False,
        assumed_eye_outer_diameter_mm=18,assumed_eye_thickness_mm=8,
        user_confirmed_rod_diameter_mm=19,user_confirmed_eye_hole_mm=7)
    if errors: raise RuntimeError(json.dumps(result,ensure_ascii=False))
    return result


def assembly_view(doc,filename,exploded=False):
    import FreeCADGui as Gui
    appearance(doc,[doc.Fork,doc.Roller],'parts-preview.png')
    for name in ['ActuatorEye','ActuatorRod','ActuatorCase','MetalAxle',
                 'AxleCollarFront','AxleCollarRear','EyePin','PinWasher','PinClip']:
        doc.getObject(name).ViewObject.Visibility=True
    doc.BreadReference.ViewObject.Visibility=not exploded
    if exploded:
        doc.Roller.Placement.Base.z-=18
        for name in ['MetalAxle','AxleCollarFront','AxleCollarRear']:
            doc.getObject(name).Placement.Base.y-=25
        for name in ['EyePin','PinWasher','PinClip']:
            doc.getObject(name).Placement.Base.z+=22
        doc.ActuatorEye.Placement.Base.z+=10
    view=Gui.activeDocument().activeView(); view.viewAxonometric(); view.fitAll()
    view.saveImage(str(OUT/filename),1600,1000,'White')
    if exploded:
        doc.Roller.Placement.Base.z+=18
        for name in ['MetalAxle','AxleCollarFront','AxleCollarRear']:
            doc.getObject(name).Placement.Base.y+=25
        for name in ['EyePin','PinWasher','PinClip']:
            doc.getObject(name).Placement.Base.z-=22
        doc.ActuatorEye.Placement.Base.z-=10
        doc.recompute()


def main():
    if any(n in App.listDocuments() for n in ['SimpleForkV1','SimpleRollerV1','SimpleRollerAssemblyV1']):
        raise RuntimeError('V1 documents already open; inspect before rebuilding')
    OUT.mkdir(exist_ok=True)
    records=[]
    for docname,stem,builder in [('SimpleForkV1','fork-roller-v1',fork),('SimpleRollerV1','roller-smooth-v1',roller)]:
        doc=App.newDocument(docname); doc.Label='V1 — '+('простая вилка' if stem=='fork-roller-v1' else 'валик Ø20 × 100')
        sheet=parameters(doc); body=builder(doc)
        check_native(doc)
        if stem=='fork-roller-v1':
            for alias,new in [('EyeThickness','7.5 mm'),('RodDiameter','20 mm')]:
                cell=sheet.getCellFromAlias(alias); old=sheet.getContents(cell)
                sheet.set(cell,new); doc.recompute(); check_native(doc)
                sheet.set(cell,old); doc.recompute(); check_native(doc)
        records.append(export_print(doc,body,stem))
        appearance(doc,[body],stem.removesuffix('-v1')+'-preview-v1.png')
        doc.saveAs(str(OUT/(stem+'.FCStd')))
    assembly=App.newDocument('SimpleRollerAssemblyV1'); assembly.Label='V1 — валик на штоке Ø19 без рельс'
    parameters(assembly); fb=fork(assembly); rb=roller(assembly)
    fb.setExpression('Placement.Base.x','-Dimensions.Stroke')
    fb.setExpression('Placement.Base.z','Dimensions.ForkBaseHeight')
    rb.Placement.Rotation=App.Rotation(V(1,0,0),90)
    rb.setExpression('Placement.Base.x','-Dimensions.Stroke')
    rb.setExpression('Placement.Base.y','Dimensions.RollerLength/2')
    rb.setExpression('Placement.Base.z','Dimensions.RollerAxisHeight')
    assembly.recompute(); assembly_references(assembly)
    report=check_assembly(assembly)
    report['print_parts']=records
    report['notes']=['STL dimensions are mm, scale 1:1',
        'Eye outer diameter and thickness are assumptions pending a real measurement',
        'Metal pin groove and retaining hardware are schematic, not certified DIN geometry',
        'Bearing fits, printed strength and material suitability for food contact are not physically verified']
    assembly_view(assembly,'exploded-preview.png',True)
    assembly_view(assembly,'assembly-preview.png')
    assembly.saveAs(str(OUT/'roller-assembly-v1.FCStd'))
    (OUT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    (OUT/'parameters.json').write_text(json.dumps({**DEFAULTS,**{
        k:val(assembly,k) for k in FORMULAS}},ensure_ascii=False,indent=2))
    print(json.dumps(dict(folder=str(OUT),print_parts=records,errors=report['errors'],
                         roller_axis_height_mm=25,rod_axis_height_mm=33),ensure_ascii=False))
    return assembly


if __name__=='__main__': main()

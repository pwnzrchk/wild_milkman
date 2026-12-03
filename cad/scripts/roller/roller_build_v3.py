"""V3: solid cross-drilled Ø19 rod and a printable retained roller axle.

Production parts: fork, roller, headed axle, two identical washers.
The axle is trapped by its integral head and a real metal split cotter pin.
V3 enlarges the underside pocket and reverses the mounting screw: head below, locknut above.
All production parts have native dimension-driven sketches and features.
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
OUT=ROOT/'roller/assembly-v3'
V=App.Vector
spec=importlib.util.spec_from_file_location('_roller_v3_helpers',ROOT/'scripts/roller/roller_build_v1.py')
B=importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
H=B.H

DEFAULTS=dict(RollerDiameter=20.,RollerLength=100.,RollerBore=7.,
    AxleDiameter=6.5,CheekBore=6.8,RollerEndGap=.7,CheekThickness=5.,
    CheekFront=-10.,ForkHeight=20.,RollerAxisOffset=7.,RodAxisOffset=22.,
    BridgeFront=16.,BridgeFloor=0.,SeatCenterRise=4.,
    PinOffset=26.,RearProjection=13.,PinBore=6.6,
    RodDiameter=19.,RodHole=7.,RodHoleFromEnd=10.,SaddleClearance=.2,
    CavityDiameter=16.,CavityDepth=8.,ActualNutAF=10.,ActualNutHeight=6.,
    BoltDiameter=6.,BoltLength=35.,BoltHeadDiameter=10.,BoltHeadHeight=6.,
    MountWasherDiameter=12.,MountWasherThickness=1.6,
    BreadHeight=15.,WasherDiameter=12.,WasherBore=6.8,WasherThickness=1.,
    AxleHeadDiameter=12.,AxleHeadThickness=3.,AxialPlay=.4,
    CotterDiameter=1.6,CotterHole=2.,CotterEndLand=3.,
    CaseFrontDistance=15.,CaseDiameter=35.,CaseBore=19.5,
    Stroke=0.,MaxStroke=100.,CutMargin=1.)
FORMULAS=dict(InnerHalf='RollerLength/2+RollerEndGap',
    OuterHalf='InnerHalf+CheekThickness',BridgeRear='PinOffset+RearProjection',
    BridgeTop='RodAxisOffset-SeatCenterRise',BridgeBottom='BridgeFloor',
    BridgeThickness='BridgeTop-BridgeFloor',SaddleStart='PinOffset-RodHoleFromEnd',
    SaddleDiameter='RodDiameter+2*SaddleClearance',
    ForkBaseHeight='BreadHeight+RollerDiameter/2-RollerAxisOffset',
    RollerAxisHeight='BreadHeight+RollerDiameter/2',RodAxisHeight='ForkBaseHeight+RodAxisOffset',
    RodTop='RodAxisOffset+RodDiameter/2',BoltBearing='CavityDepth-MountWasherThickness',
    BoltTip='BoltBearing+BoltLength',HeadBottom='BoltBearing-BoltHeadHeight',
    NutTop='RodTop+MountWasherThickness+ActualNutHeight',ThreadProjection='BoltTip-NutTop',
    AxleHeadInner='-OuterHalf-WasherThickness-AxialPlay/2',
    AxleHeadOuter='AxleHeadInner-AxleHeadThickness',
    CotterCenter='OuterHalf+WasherThickness+AxialPlay/2+CotterDiameter/2',
    AxleTip='CotterCenter+CotterEndLand',AxleLength='AxleTip-AxleHeadOuter',
    AxleStemLength='AxleLength-AxleHeadThickness',
    CotterFromHead='CotterCenter-AxleHeadOuter')
H.VALUES.clear(); H.VALUES.update(DEFAULTS)
for key,formula in FORMULAS.items():
    H.VALUES[key]=eval(formula,{'__builtins__':{}},H.VALUES)


def parameters(doc):
    sheet=doc.addObject('Spreadsheet::Sheet','Dimensions')
    sheet.Label='00 Размеры V3 — цельный шток Ø19, отверстие в 10 мм от торца'
    aliases=list(DEFAULTS)+list(FORMULAS)
    cells={a:'B'+str(i) for i,a in enumerate(aliases,2)}
    labels=dict(RodDiameter='Подтверждено: цельный круглый металлический стержень',
        RodHole='Поперечное отверстие, диапазон пользователя 6,5…7,0 мм',
        RodHoleFromEnd='Подтверждено: от плоского торца до центра отверстия',
        AxleDiameter='Печатная ось; для нагруженной версии можно заменить металлом',
        AxleHeadDiameter='Головка оси не проходит в отверстия щёк',
        CotterHole='Поперечное отверстие под металлический шплинт',
        CotterEndLand='От центра отверстия шплинта до конца оси',
        AxialPlay='Общий осевой свободный ход между наружными фиксаторами',
        WasherThickness='Две печатные шайбы по 1 мм',
        CavityDiameter='Свободный круглый карман снизу, без фиксации шестигранника',
        CavityDepth='Глубина под головку и металлическую шайбу',
        HeadBottom='Заглубление низа головки относительно нижней плоскости вилки',
        ThreadProjection='Выход резьбы над самоконтрящейся гайкой',
        CaseFrontDistance='ДОПУЩЕНИЕ: расстояние от отверстия до корпуса при втянутом штоке',
        CaseDiameter='Справочный габарит корпуса из прежнего референса',
        BreadHeight='Принято 15 мм; это не толщина наконечника')
    for cell,text in [('A1','Параметр'),('B1','Значение'),('C1','Назначение')]: sheet.set(cell,text)
    for row,name in enumerate(aliases,2):
        sheet.set('A'+str(row),name)
        text='='+str(DEFAULTS[name])+' mm' if name in DEFAULTS else '='+re.sub(
            r'\b[A-Za-z][A-Za-z0-9_]*\b',lambda m:cells[m[0]],FORMULAS[name])
        sheet.set(cells[name],text); sheet.setAlias(cells[name],name)
        sheet.set('C'+str(row),labels.get(name,name))
    sheet.setStyle('A1:C1','bold','add')
    sheet.setColumnWidth('A',165); sheet.setColumnWidth('B',115); sheet.setColumnWidth('C',470)
    doc.recompute(); return sheet


def val(doc,name): return float(getattr(doc.Dimensions,name).Value)


def hexagon(body,name,label,af,z):
    s=body.newObject('Sketcher::SketchObject',name); s.Label=label
    s.setExpression('Placement.Base.z',H.expression(z))
    points=[('PinOffset+'+af+'/2',af+'*0.288675134594813'),
            ('PinOffset',af+'*0.577350269189626'),
            ('PinOffset-'+af+'/2',af+'*0.288675134594813'),
            ('PinOffset-'+af+'/2','-'+af+'*0.288675134594813'),
            ('PinOffset','-'+af+'*0.577350269189626'),
            ('PinOffset+'+af+'/2','-'+af+'*0.288675134594813')]
    vertices=[V(B.number(x),B.number(y),0) for x,y in points]
    s.addGeometry([Part.LineSegment(vertices[i],vertices[(i+1)%6]) for i in range(6)],False)
    s.addConstraint([Sketcher.Constraint('Coincident',i,2,(i+1)%6,1) for i in range(6)])
    for i,(x,y) in enumerate(points):
        for kind,formula,initial in [('DistanceX',x,vertices[i].x),('DistanceY',y,vertices[i].y)]:
            ci=s.addConstraint(Sketcher.Constraint(kind,i,1,initial))
            s.setExpression('Constraints['+str(ci)+']',H.expression(formula))
    body.Document.recompute()
    if not s.FullyConstrained or s.solve()!=0: raise RuntimeError('Hexagon is not constrained')
    return s


def fork(doc):
    body=B.fork(doc)
    body.Label='01 Вилка V3 — седло под цельный шток Ø19'
    doc.BridgePad.Label='02 Поперечина 18 мм — карман глубже, перемычка сохранена'
    doc.MountHoleSketch.Label='07 Отверстие Ø6,6 под винт М6'
    doc.MountHole.Label='08 М6 через круглое сечение штока'
    doc.SaddleSketch.Label='09 Ложе Ø19,4 начинается точно от торца штока'
    doc.Saddle.Label='10 Полное ложе под конец стержня — отдельной проушины нет'
    cavity=B.circles(body,'ForkHardwarePocketSketch','11 Круглый свободный карман Ø16',
        [('PinOffset','0','CavityDiameter')])
    B.pocket(body,'ForkHardwarePocket','12 Карман глубиной 8 — головка с шайбой утоплены',cavity,'CavityDepth',True)
    return body


def roller(doc):
    body=B.roller(doc)
    body.Label='01 Валик Ø20 × 100 — под печатную ось Ø6,5'
    doc.RollerBoreSketch.Label='03 Отверстие Ø7 под ось Ø6,5'
    return body


def axle(doc):
    body=doc.addObject('PartDesign::Body','Axle')
    body.Label='01 Печатная ось — головка и отверстие под шплинт'
    head=B.circles(body,'AxleHeadSketch','01 Головка Ø12 — осевой упор',[
        ('0','0','AxleHeadDiameter')])
    B.pad(body,'AxleHeadPad','02 Головка толщиной 3 мм',head,'AxleHeadThickness')
    stem=B.circles(body,'AxleStemSketch','03 Рабочая ось Ø6,5',[
        ('0','0','AxleDiameter')],z='AxleHeadThickness')
    B.pad(body,'AxleStemPad','04 Стержень — длина по пакету щёк и шайб',stem,'AxleStemLength')
    cross=B.circles(body,'AxleCotterSketch','05 Поперечное отверстие Ø2, в 3 мм от конца',[
        ('0','CotterFromHead','CotterHole')],x='-AxleDiameter/2',
        rotation=App.Rotation(V(1,1,1),120))
    B.pocket(body,'AxleCotterHole','06 Отверстие под металлический шплинт Ø1,6',cross,None,True)
    return body


def washer(doc,name='Washer'):
    body=doc.addObject('PartDesign::Body',name); body.Label='01 Печатная шайба — изготовить 2 штуки'
    s=B.circles(body,name+'Sketch','01 Шайба Ø12, отверстие Ø6,8',[
        ('0','0','WasherDiameter'),('0','0','WasherBore')])
    B.pad(body,name+'Pad','02 Толщина шайбы 1 мм',s,'WasherThickness')
    return body


def appearance(doc,bodies,filename):
    import FreeCADGui as Gui
    for o in doc.Objects:
        if o.ViewObject: o.ViewObject.Visibility=False
    for b in bodies:
        b.ViewObject.Visibility=True; b.Tip.ViewObject.Visibility=True
        color=(.22,.48,.72) if b.Name=='Fork' else (.86,.73,.49) if b.Name=='Roller' else (.46,.66,.44)
        for o in (b,b.Tip): o.ViewObject.ShapeColor=color; o.ViewObject.LineColor=(.13,.16,.19)
    App.setActiveDocument(doc.Name); Gui.Selection.clearSelection()
    view=Gui.activeDocument().activeView(); view.viewAxonometric(); view.fitAll()
    view.saveImage(str(OUT/filename),1500,950,'White')


def export_print(doc,body,stem,horizontal=False,quantity=1):
    B.check_native(doc)
    shape=body.Shape.copy(); source=shape.BoundBox
    if horizontal: shape.rotate(V(0,0,0),V(0,1,0),90)
    bounds=shape.BoundBox; shape.translate(V(-bounds.XMin,-bounds.YMin,-bounds.ZMin))
    mesh=MeshPart.meshFromShape(Shape=shape,LinearDeflection=.03,AngularDeflection=.08,Relative=False)
    target=OUT/(stem+'.stl'); mesh.write(str(target)); check=Mesh.Mesh(str(target))
    if not check.isSolid() or check.hasNonManifolds() or check.countComponents()!=1:
        raise RuntimeError('STL is not one closed solid: '+stem)
    error=abs(abs(check.Volume)-shape.Volume)/shape.Volume
    if error>.003: raise RuntimeError('STL volume changed: '+stem)
    body.Shape.exportStep(str(OUT/(stem+'.step')))
    back=Part.read(str(OUT/(stem+'.step')))
    step_error=abs(back.Volume-body.Shape.Volume)
    if not back.isValid() or len(back.Solids)!=1 or step_error>max(1e-4,body.Shape.Volume*1e-7):
        raise RuntimeError('STEP round trip: '+stem)
    return dict(part=stem,quantity=quantity,source_bounds_mm=[source.XLength,source.YLength,source.ZLength],
        print_bounds_mm=[bounds.XLength,bounds.YLength,bounds.ZLength],stl_closed=True,
        stl_components=1,stl_facets=check.CountFacets,relative_mesh_volume_error=error,
        step_volume_error_mm3=step_error)


def ref(doc,name,label,shape,color=(.62,.65,.68),moving=True):
    return B.reference(doc,name,label,shape,color,moving)


def hex_prism(af,height,z,px):
    r=af/math.sqrt(3)
    points=[V(px+r*math.cos(math.pi/6+i*math.pi/3),r*math.sin(math.pi/6+i*math.pi/3),z)
            for i in range(6)]
    return Part.Face(Part.makePolygon(points+[points[0]])).extrude(V(0,0,height))


def references(doc):
    p={n:val(doc,n) for n in list(DEFAULTS)+list(FORMULAS)}
    rod=doc.addObject('Part::Cylinder','RodBlank'); rod.Label='Справочный цельный шток Ø19'
    rod.Placement.Rotation=App.Rotation(V(0,1,0),90)
    for prop,expr in [('Radius','Dimensions.RodDiameter/2'),('Height','70 mm+Dimensions.Stroke'),
        ('Placement.Base.x','Dimensions.SaddleStart-Dimensions.Stroke'),
        ('Placement.Base.z','Dimensions.RodAxisHeight')]: rod.setExpression(prop,expr)
    hole=doc.addObject('Part::Cylinder','RodCrossHole'); hole.Label='Поперечное отверстие, 10 мм от торца'
    for prop,expr in [('Radius','Dimensions.RodHole/2'),('Height','2*Dimensions.RodDiameter'),
        ('Placement.Base.x','Dimensions.PinOffset-Dimensions.Stroke'),
        ('Placement.Base.z','Dimensions.RodAxisHeight-Dimensions.RodDiameter')]: hole.setExpression(prop,expr)
    drilled=doc.addObject('Part::Cut','ActuatorRod'); drilled.Label='ЦЕЛЬНЫЙ ШТОК Ø19, отверстие Ø7 в 10 мм от торца'
    drilled.Base=rod; drilled.Tool=hole; drilled.Refine=True
    drilled.ViewObject.ShapeColor=(.60,.64,.68)
    px=p['PinOffset']; z=p['ForkBaseHeight']
    case=Part.makeCylinder(p['CaseDiameter']/2,60,V(px+p['CaseFrontDistance'],0,p['RodAxisHeight']),V(1,0,0)).cut(
        Part.makeCylinder(p['CaseBore']/2,62,V(px+p['CaseFrontDistance']-1,0,p['RodAxisHeight']),V(1,0,0)))
    ref(doc,'ActuatorCase','Корпус — справочный габарит, измерение ещё нужно',case,(.36,.40,.44),False)
    bearing=z+p['BoltBearing']; head_bottom=z+p['HeadBottom']
    bolt=Part.makeCylinder(p['BoltDiameter']/2,p['BoltLength'],V(px,0,bearing)).fuse(
        Part.makeCylinder(p['BoltHeadDiameter']/2,p['BoltHeadHeight'],V(px,0,head_bottom)))
    bolt=bolt.cut(hex_prism(5,3.1,head_bottom-.1,px)).removeSplitter()
    ref(doc,'MountBolt','МЕТАЛЛ: М6×35 ISO4762, головкой снизу, шестигранник 5',bolt)
    def metal_washer(name,label,base_z):
        shape=Part.makeCylinder(p['MountWasherDiameter']/2,p['MountWasherThickness'],V(px,0,base_z)).cut(
            Part.makeCylinder(3.2,p['MountWasherThickness']+2,V(px,0,base_z-1)))
        ref(doc,name,label,shape)
    metal_washer('MountBottomWasher','МЕТАЛЛ: нижняя шайба М6, толщина 1,6',bearing)
    metal_washer('MountWasher','МЕТАЛЛ: верхняя шайба М6, толщина 1,6',z+p['RodTop'])
    nut_base=z+p['RodTop']+p['MountWasherThickness']
    nut=hex_prism(p['ActualNutAF'],p['ActualNutHeight'],nut_base,px)
    nut=nut.cut(Part.makeCylinder(3.1,p['ActualNutHeight']+2,V(px,0,nut_base-1)))
    ref(doc,'MountNut','МЕТАЛЛ: самоконтрящаяся гайка М6 DIN985, высота 6, сверху',nut)
    cy=p['CotterCenter']; rz=p['RollerAxisHeight']
    cotter=Part.makeCylinder(.7,14,V(-7,cy,rz),V(1,0,0))
    cotter=cotter.fuse(Part.makeTorus(1.1,.35,V(-7,cy,rz),V(0,1,0)))
    cotter=cotter.fuse(Part.makeCylinder(.35,3,V(6.5,cy,rz),V(1,0,1).normalize())).removeSplitter()
    ref(doc,'AxleCotter','МЕТАЛЛ: шплинт Ø1,6×12 — усики развести после установки',cotter,(.72,.51,.24))
    bread=ref(doc,'BreadReference','Хлеб высотой 15 — ориентир, не печатать',
        Part.makeBox(110,110,p['BreadHeight'],V(-55,-55,0)),(.78,.65,.46),False)
    bread.ViewObject.Transparency=85
    doc.recompute(); rod.ViewObject.Visibility=False; hole.ViewObject.Visibility=False


def place(doc):
    fork=doc.Fork
    fork.setExpression('Placement.Base.x','-Dimensions.Stroke')
    fork.setExpression('Placement.Base.z','Dimensions.ForkBaseHeight')
    for name in ['Roller','Axle','WasherLeft','WasherRight']:
        o=doc.getObject(name)
        o.setExpression('Placement.Base.x','-Dimensions.Stroke')
        o.setExpression('Placement.Base.z','Dimensions.RollerAxisHeight')
    doc.Roller.Placement.Rotation=App.Rotation(V(1,0,0),90)
    doc.Roller.setExpression('Placement.Base.y','Dimensions.RollerLength/2')
    for name in ['Axle','WasherLeft','WasherRight']:
        doc.getObject(name).Placement.Rotation=App.Rotation(V(1,0,0),-90)
    doc.Axle.setExpression('Placement.Base.y','Dimensions.AxleHeadOuter')
    doc.WasherLeft.setExpression('Placement.Base.y','-Dimensions.OuterHalf-Dimensions.WasherThickness')
    doc.WasherRight.setExpression('Placement.Base.y','Dimensions.OuterHalf')
    doc.recompute()


def validate_assembly(doc):
    result=B.check_native(doc); errors=[]; checks=[]
    names=['Fork','Roller','Axle','WasherLeft','WasherRight','ActuatorRod',
           'MountBolt','MountBottomWasher','MountWasher','MountNut','AxleCotter']
    for a,b in itertools.combinations(names,2):
        overlap=doc.getObject(a).Shape.common(doc.getObject(b).Shape).Volume
        checks.append(dict(a=a,b=b,overlap_mm3=overlap))
        if overlap>1e-5: errors.append(['interference',a,b,overlap])
    for name in names:
        overlap=doc.getObject(name).Shape.common(doc.BreadReference.Shape).Volume
        if overlap>1e-5: errors.append(['bread_interference',name,overlap])
    head_stop=doc.Axle.Shape.copy(); head_stop.translate(V(0,.5,0))
    head_hit=head_stop.common(doc.WasherLeft.Shape).Volume
    cotter_stop=doc.AxleCotter.Shape.copy(); cotter_stop.translate(V(0,-.5,0))
    cotter_hit=cotter_stop.common(doc.WasherRight.Shape).Volume
    if min(head_hit,cotter_hit)<1e-3: errors.append(['axial_retention_missing',head_hit,cotter_hit])
    slide=[]; cell=doc.Dimensions.getCellFromAlias('Stroke')
    for position in [0,50,100]:
        doc.Dimensions.set(cell,str(position)+' mm'); doc.recompute()
        gap=doc.Fork.Shape.distToShape(doc.ActuatorCase.Shape)[0]
        rod_overlap=doc.Fork.Shape.common(doc.ActuatorRod.Shape).Volume
        if gap<1.99 or rod_overlap>1e-5: errors.append(['travel_interference',position,gap,rod_overlap])
        slide.append(dict(stroke_mm=position,case_distance_mm=gap,rod_overlap_mm3=rod_overlap))
    doc.Dimensions.set(cell,'0 mm'); doc.recompute()
    p={n:val(doc,n) for n in list(DEFAULTS)+list(FORMULAS)}
    web=p['RodAxisOffset']-p['SaddleDiameter']/2-p['CavityDepth']
    if web<4: errors.append(['insufficient_geometric_pocket_roof',web])
    if p['HeadBottom']<.3: errors.append(['head_not_fully_recessed',p['HeadBottom']])
    if p['ThreadProjection']<2: errors.append(['insufficient_locknut_projection',p['ThreadProjection']])
    if p['CavityDiameter']-p['MountWasherDiameter']<2: errors.append(['insufficient_hardware_radial_clearance'])
    result.update(errors=errors,interferences=checks,travel=slide,
        solid_rod_diameter_mm=p['RodDiameter'],rod_cross_hole_mm=p['RodHole'],
        rod_hole_from_flat_end_mm=p['RodHoleFromEnd'],separate_eye_present=False,
        printed_axle_length_mm=p['AxleLength'],axle_cross_hole_from_tip_mm=p['CotterEndLand'],
        axial_stop_tests=dict(head_shift_0_5mm_overlap_mm3=head_hit,
                             cotter_shift_minus_0_5mm_overlap_mm3=cotter_hit),
        axial_play_mm=p['AxialPlay'],head_diameter_mm=p['AxleHeadDiameter'],
        washer_bore_mm=p['WasherBore'],fork_bore_mm=p['CheekBore'],
        pocket_roof_minimum_mm=web,
        hardware_cavity_diameter_mm=p['CavityDiameter'],hardware_cavity_depth_mm=p['CavityDepth'],
        head_recess_below_fork_bottom_mm=p['HeadBottom'],
        washer_radial_clearance_mm=(p['CavityDiameter']-p['MountWasherDiameter'])/2,
        thread_projection_above_locknut_mm=p['ThreadProjection'],
        bolt_head_bottom_height_mm=p['ForkBaseHeight']+p['HeadBottom'],
        bolt_end_height_over_tray_mm=p['ForkBaseHeight']+p['BoltTip'],
        rod_axis_height_mm=p['RodAxisHeight'],roller_axis_height_mm=p['RollerAxisHeight'],
        no_rails=True,prototype_only=True,strength_rated=False,physical_fit_tested=False,
        rod_anti_rotation_verified=False)
    if errors: raise RuntimeError(json.dumps(result,ensure_ascii=False))
    return result


def assembly_view(doc,filename,exploded=False,detail=False):
    import FreeCADGui as Gui
    bodies=[doc.getObject(n) for n in ['Fork','Roller','Axle','WasherLeft','WasherRight']]
    appearance(doc,bodies,'parts-preview.png')
    for n in ['ActuatorRod','ActuatorCase','MountBolt','MountBottomWasher','MountWasher','MountNut','AxleCotter']:
        doc.getObject(n).ViewObject.Visibility=True
    doc.BreadReference.ViewObject.Visibility=not(exploded or detail)
    changed={}
    if exploded:
        for name,axis,offset in [('Roller','z',-18),('Axle','y',-25),
            ('WasherLeft','y',-32),('WasherRight','y',32),('AxleCotter','y',38),
            ('MountBolt','z',-20),('MountBottomWasher','z',-16),('MountWasher','z',16),('MountNut','z',20)]:
            o=doc.getObject(name); changed[name]=o.Placement
            placement=o.Placement
            base=placement.Base
            setattr(base,axis,getattr(base,axis)+offset)
            placement.Base=base
            o.Placement=placement
    if detail:
        for n in ['Fork','Roller','WasherLeft','ActuatorRod','ActuatorCase','MountBolt','MountBottomWasher','MountWasher','MountNut']:
            doc.getObject(n).ViewObject.Visibility=False
    view=Gui.activeDocument().activeView()
    view.viewAxonometric(); view.fitAll()
    if detail:
        rotation=App.Rotation(V(0,1,0),V(0,0,1),V(1,1,1),'ZYX')
        view.setCameraOrientation(rotation.Q)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name,'WasherRight')
        Gui.Selection.addSelection(doc.Name,'AxleCotter')
        Gui.runCommand('Std_ViewFitSelection')
        Gui.Selection.clearSelection()
        view.redraw()
    view.saveImage(str(OUT/filename),1600,1000,'White')
    for name,placement in changed.items(): doc.getObject(name).Placement=placement
    if detail:
        for n in ['Fork','Roller','WasherLeft','ActuatorRod','ActuatorCase','MountBolt','MountBottomWasher','MountWasher','MountNut']:
            doc.getObject(n).ViewObject.Visibility=True
    doc.recompute()


def hardware_section(doc):
    """Render an actual centre section; this is a preview, not a print part."""
    import FreeCADGui as Gui
    section_doc=App.newDocument('V3HardwareSection')
    try:
        window=Part.makeBox(36,.2,45,V(10,-.1,15))
        for name in ['Fork','ActuatorRod','MountBolt','MountBottomWasher','MountWasher','MountNut']:
            source=doc.getObject(name)
            shape=source.Shape.common(window)
            if shape.isNull(): continue
            obj=section_doc.addObject('Part::Feature',name+'Section')
            obj.Label='Сечение: '+source.Label; obj.Shape=shape
            obj.ViewObject.ShapeColor=source.ViewObject.ShapeColor
            obj.ViewObject.LineColor=(.12,.12,.12)
        section_doc.recompute(); App.setActiveDocument(section_doc.Name)
        view=Gui.activeDocument().activeView()
        view.setCameraOrientation(App.Rotation(V(1,0,0),V(0,0,1),V(0,-1,0),'ZXY').Q)
        view.fitAll(); view.saveImage(str(OUT/'hardware-section.png'),1200,900,'White')
    finally:
        App.closeDocument(section_doc.Name); App.setActiveDocument(doc.Name)


def main():
    docnames=['ForkV3','RollerV3','AxleV3','WasherV3','RollerAssemblyV3']
    if any(n in App.listDocuments() for n in docnames): raise RuntimeError('V3 output already open')
    OUT.mkdir(exist_ok=True); records=[]
    for docname,stem,builder,qty in [('ForkV3','fork-roller-v3',fork,1),('RollerV3','roller-smooth-v3',roller,1),
        ('AxleV3','axle-roller-v3',axle,1),('WasherV3','washer-axle-v3',washer,2)]:
        doc=App.newDocument(docname); doc.Label='V3 — '+stem
        sheet=parameters(doc); body=builder(doc)
        body.addProperty('App::PropertyInteger','PrintQuantity','Печать'); body.PrintQuantity=qty
        B.check_native(doc)
        if docname=='ForkV3':
            for alias,new in [('RodDiameter','20 mm'),('RodHoleFromEnd','11 mm')]:
                cell=sheet.getCellFromAlias(alias); old=sheet.getContents(cell)
                sheet.set(cell,new); doc.recompute(); B.check_native(doc)
                sheet.set(cell,old); doc.recompute(); B.check_native(doc)
        records.append(export_print(doc,body,stem,docname=='AxleV3',qty))
        appearance(doc,[body],stem.removesuffix('-v3')+'-preview-v3.png'); doc.saveAs(str(OUT/(stem+'.FCStd')))
    assembly=App.newDocument('RollerAssemblyV3'); assembly.Label='V3 — цельный шток Ø19 и съёмная печатная ось'
    parameters(assembly); fork(assembly); roller(assembly); axle(assembly)
    washer(assembly,'WasherLeft'); washer(assembly,'WasherRight')
    place(assembly); references(assembly)
    report=validate_assembly(assembly); report['print_parts']=records
    report['hardware']=['M6 x 35 ISO4762 fully threaded socket screw, head diameter10 height6',
        'M6 DIN985 locknut AF10 overall height6, insert facing up',
        '2 x M6 DIN125 washer OD12 thickness1.6','ISO1234 split cotter pin 1.6 x 12']
    report['assumptions']=['Cross hole orientation is vertical, as in the reference',
        'Case front is15mm behind hole at fullretraction; actual measurement pending',
        'Breadheight15mm; no full actuator force, wear or foodcontact validation']
    assembly_view(assembly,'exploded-preview.png',True)
    assembly_view(assembly,'retention-detail.png',detail=True)
    assembly_view(assembly,'assembly-preview.png')
    hardware_section(assembly)
    assembly.saveAs(str(OUT/'roller-assembly-v3.FCStd'))
    (OUT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    (OUT/'parameters.json').write_text(json.dumps({**DEFAULTS,**{n:val(assembly,n) for n in FORMULAS}},
                                               ensure_ascii=False,indent=2))
    print(json.dumps(dict(folder=str(OUT),errors=report['errors'],parts=records,
        rod_axis_height_mm=report['rod_axis_height_mm'],axial_play_mm=report['axial_play_mm'],
        retention=report['axial_stop_tests']),ensure_ascii=False))
    return assembly


if __name__=='__main__': main()

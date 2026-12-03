"""Update a copy of the full reference with native V3 mechanics and flush panels.

The original full reference and the individual production files are preserved.
Run main(copy_document) in the FreeCAD GUI Python environment.
"""
from pathlib import Path
import hashlib
import importlib.util
import itertools
import json
import shutil

import FreeCAD as App
import FreeCADGui as Gui
import Part

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'assembly/reference-v3'
V=App.Vector


def load_v3():
    spec=importlib.util.spec_from_file_location('_reference_roller_v3',ROOT/'scripts/roller/roller_build_v3.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def world_shape(obj):
    result=obj.Shape.copy()
    result.Placement=obj.getGlobalPlacement()
    return result


def value(sheet,name):
    return float(getattr(sheet,name).Value)


def delete_group(doc,name,removed):
    obj=doc.getObject(name)
    if not obj:return
    if hasattr(obj,'Group'):
        for child in list(obj.Group):delete_group(doc,child.Name,removed)
    removed.append(obj.Name)
    doc.removeObject(obj.Name)


def property_value(obj,kind,name,amount,group='Референс V3'):
    if name not in obj.PropertiesList:obj.addProperty(kind,name,group)
    setattr(obj,name,amount)


def set_pose(doc,stroke=0,lid_angle=95):
    if not 0<=stroke<=100:raise ValueError('Stroke must be 0...100 mm')
    doc.Parameters.ActuatorExtension=stroke
    doc.Parameters.LidAngle=lid_angle
    doc.HeaterLid.Placement=App.Placement(
        V(doc.Parameters.HeaterShiftX.Value,0,0),
        App.Rotation(V(1,0,0),-lid_angle),V(0,134,23))
    doc.recompute()


def reference_supports(doc,root):
    supports=doc.addObject('App::Part','ActuatorSupportsV3')
    supports.Label='04 Опоры актуатора — компоновка, корпус требуется измерить'
    root.addObject(supports)
    property_value(supports,'App::PropertyString','Status',
        'Схематические опоры по прежнему габариту Ø35; не включены в пакет печати.')
    rear=doc.addObject('Part::Box','RearMountSpacerV3')
    rear.Label='Проставка под прежнее заднее крепление — условно 15 мм'
    rear.Length=18;rear.Width=24
    rear.setExpression('Height','Parameters.ActuatorLift')
    rear.Placement.Base=V(335,48,0);supports.addObject(rear)
    blank=doc.addObject('Part::Box','FrontSupportBlankV3')
    blank.Label='Габарит передней опоры — после замера корпуса'
    blank.Length=16;blank.Width=48
    blank.setExpression('Height','Parameters.ActuatorAxisHeight-8 mm')
    blank.Placement.Base=V(180,36,0);supports.addObject(blank)
    tool=doc.addObject('Part::Cylinder','FrontSupportSeatV3')
    tool.Label='Условное ложе Ø35,4 под корпус Ø35'
    tool.Radius=17.7;tool.Height=18
    tool.Placement=App.Placement(V(179,60,40),App.Rotation(V(0,0,1),V(1,0,0)))
    tool.setExpression('Placement.Base.z','Parameters.ActuatorAxisHeight')
    supports.addObject(tool)
    seat=doc.addObject('Part::Cut','FrontActuatorSupportV3')
    seat.Label='Передняя опора корпуса — только компоновка'
    seat.Base=blank;seat.Tool=tool;seat.Refine=True;supports.addObject(seat)
    for obj in (rear,seat):
        obj.ViewObject.ShapeColor=(.30,.49,.62);obj.ViewObject.LineColor=(.12,.16,.20)
    doc.recompute();blank.ViewObject.Visibility=False;tool.ViewObject.Visibility=False
    return supports


def integrate(doc):
    if doc.getObject('RollerMechanismV3'):raise RuntimeError('V3 is already installed')
    before_upper=world_shape(doc.TrayBase)
    before_upper_solids={n:world_shape(doc.getObject(n)) for n in ['TrayBase','TrayFront','TrayRear','TrayEnd']}
    removed=[]
    for name in ['GuideAssembly','RollerCarriage','ActuatorRod','ElectronicsBay',
                 'BayJointOriginals','LayoutSketches']:
        delete_group(doc,name,removed)
    if doc.getObject('BayBottom'):delete_group(doc,'BayBottom',removed)

    root=doc.DraftAssembly
    root.Label='Размазыватель масла — референс V3, без направляющих'
    params=doc.Parameters
    property_value(params,'App::PropertyLength','MinRodExposure',25)
    property_value(params,'App::PropertyLength','RollerParkX',119)
    property_value(params,'App::PropertyDistance','HeaterShiftX',-7)
    property_value(params,'App::PropertyLength','ActuatorAxisHeight',40)
    property_value(params,'App::PropertyLength','ActuatorLift',15)
    params.Status='Референс V3: печатная вилка, ось со шплинтом, без рельс; физические испытания не выполнены.'
    params.BayLength=353;params.BayWidth=150;params.BayHeight=68

    old_names={o.Name for o in doc.Objects}
    doc.mergeProject(str(ROOT/'roller/assembly-v3/roller-assembly-v3.FCStd'))
    added=[o.Name for o in doc.Objects if o.Name not in old_names]
    sheet=doc.getObject('Dimensions')
    if not sheet or sheet.TypeId!='Spreadsheet::Sheet':raise RuntimeError('V3 dimension sheet name changed')
    sheet.Label='00 Размеры вилки V3 — шток Ø19, ось 40 мм'
    for alias,expression in [('Stroke','=Parameters.ActuatorExtension'),
                             ('BreadHeight','=Parameters.BreadThickness'),
                             ('RollerDiameter','=Parameters.RollerDiameter'),
                             ('RollerLength','=Parameters.RollerWidth'),
                             ('MaxStroke','=Parameters.MaxStroke')]:
        sheet.set(sheet.getCellFromAlias(alias),expression)
    # Keep dependencies one-way: Parameters -> spreadsheet -> native features.
    # FreeCAD treats a sheet/property-object dependency loop as cyclic even
    # when individual cells would appear mathematically independent.
    fork_base_cell=sheet.getCellFromAlias('ForkBaseHeight')
    sheet.set(sheet.getCellFromAlias('RodAxisOffset'),
              '=Parameters.ActuatorAxisHeight-'+fork_base_cell)
    params.setExpression('RollerParkX','160 mm-MinRodExposure-16 mm')
    params.setExpression('ActuatorLift','ActuatorAxisHeight-25 mm')
    for name in ['ActuatorCase','BreadReference']:
        doc.removeObject(name)
    mechanism=doc.addObject('App::Part','RollerMechanismV3')
    mechanism.Label='05 Валик и держатель V3 — пять печатных деталей'
    root.addObject(mechanism)
    for name in added:
        obj=doc.getObject(name)
        if obj is None:continue
        if obj.TypeId in ['Spreadsheet::Sheet','PartDesign::Body','Part::Cylinder','Part::Cut','Part::Feature']:
            mechanism.addObject(obj)
    mechanism.setExpression('Placement.Base.x','Parameters.RollerParkX')
    mechanism.Placement.Base.y=60

    doc.ActuatorFixed.setExpression('Placement.Base.z','Parameters.ActuatorLift')
    # The old Ø14 casing bore cannot contain the measured Ø19 rod.
    doc.ActuatorTube.Shape=Part.makeCylinder(17.5,155,V(160,60,25),V(1,0,0)).cut(
        Part.makeCylinder(9.75,157,V(159,60,25),V(1,0,0)))
    doc.ActuatorTube.Label='Корпус Ø35, канал Ø19,5 — габарит корпуса условный'
    doc.ActuatorFixed.DesignNote=(
        'Шток Ø19, отверстие Ø6,5–7 в 10 мм от торца, минимальный вылет 25–26 мм подтверждены. '
        'Корпус, мотор и заднее крепление остаются габаритами старого референса. '
        'Ось штока 40 мм над поддоном; в референсе подъём прежнего актуатора на 15 мм.')
    reference_supports(doc,root)

    # Keep the lid, hinge, servo and both sensors aligned as one installation.
    # The V3 fork moves the parked roller 6 mm toward the lid; shift that
    # reference installation 7 mm to retain 1 mm of parked closed-lid clearance.
    for name in ['HeaterLid','LidDrive','OpticalLimits']:
        doc.getObject(name).setExpression('Placement.Base.x','Parameters.HeaterShiftX')
    doc.ServoShelf.setExpression('Placement.Base.x','25 mm+Parameters.HeaterShiftX')

    old_names={o.Name for o in doc.Objects}
    doc.mergeProject(str(ROOT/'enclosure/fit-flush/enclosure-assembly.FCStd'))
    added=[o.Name for o in doc.Objects if o.Name not in old_names]
    upper_copy=doc.ReadyUpper
    upper_diff=upper_copy.Shape.cut(before_upper).Volume+before_upper.cut(upper_copy.Shape).Volume
    if upper_diff>1e-5:raise RuntimeError('Upper reference mismatch')
    doc.removeObject('ReadyUpper')
    enclosure=doc.addObject('App::Part','ElectronicsBay')
    enclosure.Label='09 Нижний корпус — последняя версия 353 × 150 × 68'
    root.addObject(enclosure)
    for name in added:
        obj=doc.getObject(name)
        if obj is None:continue
        if obj.TypeId in ['Spreadsheet::Sheet','PartDesign::Body']:enclosure.addObject(obj)
    sheet_enclosure=next(doc.getObject(n) for n in added if doc.getObject(n) and
                         doc.getObject(n).TypeId=='Spreadsheet::Sheet')
    sheet_enclosure.Label='00 Размеры нижнего корпуса — готовый верх не менять'

    # Make room for the latest end wall at X=341...344. These electronics
    # remain reference envelopes rather than manufacturing mounting details.
    for name in ['BTSBoard','BTSHeatsink','BTSTerminal']:
        obj=doc.getObject(name);placement=obj.Placement;placement.Base.x-=9;obj.Placement=placement
    for name in ['SSR','SSRLabel']:
        obj=doc.getObject(name);placement=obj.Placement;placement.Base.x-=10;obj.Placement=placement

    doc.recompute()
    differences={n:world_shape(doc.getObject(n)).cut(shape).Volume+
                 shape.cut(world_shape(doc.getObject(n))).Volume for n,shape in before_upper_solids.items()}
    if max(differences.values())>1e-5:raise RuntimeError('Original upper geometry changed')
    info=doc.addObject('App::FeaturePython','ReferenceV3Info');root.addObject(info)
    info.Label='00 Что изменено и что ещё требует примерки'
    for name,text in dict(
        ProductionParts='Вилка, валик, ось, 2 шайбы — копия V3 с родной историей; STL отдельно в print/.',
        ActuatorSupports='Опоры актуатора показаны схематически по прежнему корпусу; печатать их без замеров нельзя.',
        RodMeasurement='Ø19; отверстие Ø6,5–7; центр в 10 мм от торца; вылет минимум 25–26 мм.',
        LidInstallation='Крышка, петля, серво и датчики сдвинуты на 7 мм к началу поддона для зазора с валиком.',
        Limits='Не подтверждены прочность печатной оси, защита штока от вращения и физические посадки.'
    ).items():property_value(info,'App::PropertyString',name,text)
    set_pose(doc,0,95)
    return dict(removed_objects=removed,upper_geometry_difference_mm3=differences,
                v3_sheet=sheet.Name,enclosure_sheet=sheet_enclosure.Name)


def validate(doc,v3):
    native=v3.B.check_native(doc)
    body_names=['Fork','Roller','Axle','WasherLeft','WasherRight','Bottom','Front','Rear','Left','Right']
    body_checks=[];errors=[]
    for name in body_names:
        obj=doc.getObject(name);shape=world_shape(obj)
        check=dict(name=name,valid=shape.isValid(),solids=len(shape.Solids),volume_mm3=shape.Volume)
        if not check['valid'] or check['solids']!=1:errors.append(['invalid_native_body',name])
        body_checks.append(check)
    remnants=[o.Name for o in doc.Objects if o.Name.startswith(('Guide','SleeveLink')) or
              o.Name in ['RollerCarriage','FrontEye','FrontPin','ForkCrossbar','ForkFront','ForkRear','RollerAxle']]
    if remnants:errors.append(['old_rail_or_carriage_objects',remnants])
    moving=['Fork','Roller','Axle','WasherLeft','WasherRight','ActuatorRod',
            'MountBolt','MountBottomWasher','MountWasher','MountNut','AxleCotter']
    fixed=['TrayBase','TrayFront','TrayRear','TrayEnd','ActuatorTube',
           'ActuatorMotor','ActuatorGearbox','FrontActuatorSupportV3','RearMountSpacerV3']
    poses=[]
    for stroke in [0,25,50,75,100]:
        set_pose(doc,stroke,95)
        moving_shapes={n:world_shape(doc.getObject(n)) for n in moving}
        fixed_shapes={n:world_shape(doc.getObject(n)) for n in fixed}
        overlaps=[]
        for a,b in itertools.product(moving,fixed):
            volume=moving_shapes[a].common(fixed_shapes[b]).Volume
            if volume>1e-5:overlaps.append(dict(a=a,b=b,volume_mm3=volume))
        lid=world_shape(doc.HeatingPlateWithFlags)
        for a in moving:
            volume=moving_shapes[a].common(lid).Volume
            if volume>1e-5:overlaps.append(dict(a=a,b='open_lid',volume_mm3=volume))
        if overlaps:errors.append(['motion_interference',stroke,overlaps])
        gap=moving_shapes['Fork'].distToShape(fixed_shapes['ActuatorTube'])[0]
        poses.append(dict(stroke_mm=stroke,fork_to_casing_gap_mm=gap,overlaps=overlaps,
            roller_axis=[float(doc.RollerMechanismV3.Placement.Base.x)-stroke,60,25]))
    set_pose(doc,0,0)
    closed_lid=world_shape(doc.HeatingPlateWithFlags)
    parked_lid=[]
    for name in moving:
        shape=world_shape(doc.getObject(name));volume=shape.common(closed_lid).Volume
        parked_lid.append(dict(part=name,overlap_mm3=volume,distance_mm=shape.distToShape(closed_lid)[0]))
        if volume>1e-5:errors.append(['closed_lid_at_park',name,volume])
    electronics=[]
    for part in list(doc.Electronics.Group):
        if not hasattr(part,'Shape') or part.Shape.isNull():continue
        for wall in ['Bottom','Front','Rear','Left','Right']:
            volume=world_shape(part).common(world_shape(doc.getObject(wall))).Volume
            if volume>1e-5:electronics.append(dict(part=part.Name,wall=wall,overlap_mm3=volume))
    if electronics:errors.append(['electronics_to_new_panels',electronics])
    set_pose(doc,0,95)
    result=dict(errors=errors,native_history=native,bodies=body_checks,no_rails=not remnants,
        motion_checks=poses,closed_lid_at_park=parked_lid,electronics_to_panels=electronics,
        rod_axis_height_mm=value(doc.Dimensions,'RodAxisHeight'),roller_axis_height_mm=25,
        assumed_actuator_lift_mm=15,minimum_measured_rod_exposure_mm=25,
        fork_under_rod_length_mm=23,clearance_at_minimum_exposure_mm=2,
        native_enclosure_included=True,physical_fit_tested=False,strength_rated=False,
        actuator_case_dimensions_measured=False,actuator_supports_manufacturing_ready=False,
        rod_anti_rotation_verified=False)
    (OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    if errors:raise RuntimeError(json.dumps(errors,ensure_ascii=False))
    return result


def setup_view(doc,filename='assembly-open.png'):
    for name in ['OriginalSource','ReferenceModels','Body']:
        obj=doc.getObject(name)
        if obj:obj.ViewObject.Visibility=False
    for name in ['DraftAssembly','UpperTray','FoodEnvelope','ActuatorFixed','ActuatorSupportsV3',
                 'RollerMechanismV3','HeaterLid','LidDrive','OpticalLimits','ElectronicsBay','Electronics']:
        doc.getObject(name).ViewObject.Visibility=True
    for name in ['Fork','Roller','Axle','WasherLeft','WasherRight','Bottom','Front','Rear','Left','Right']:
        obj=doc.getObject(name);obj.ViewObject.Visibility=True;obj.Tip.ViewObject.Visibility=True
        if name in ['Bottom','Front','Rear','Left','Right']:
            for o in [obj,obj.Tip]:
                o.ViewObject.ShapeColor=(.81,.65,.44)
                o.ViewObject.Transparency=35 if name!='Bottom' else 0
    doc.RodBlank.ViewObject.Visibility=False;doc.RodCrossHole.ViewObject.Visibility=False
    doc.FrontSupportBlankV3.ViewObject.Visibility=False;doc.FrontSupportSeatV3.ViewObject.Visibility=False
    App.setActiveDocument(doc.Name);Gui.Selection.clearSelection()
    view=Gui.activeDocument().activeView();view.viewAxonometric();view.fitAll()
    view.saveImage(str(OUT/filename),1800,1150,'White')


def package_parts():
    source=ROOT/'roller/assembly-v3'
    entries=[]
    for name,qty in [('fork-roller',1),('roller-smooth',1),('axle-roller',1),('washer-axle',2)]:
        filename=name+'-v3.stl';shutil.copy2(source/filename,OUT/'print'/filename)
        entries.append(dict(file='print/'+filename,quantity=qty,units='mm',
            sha256=hashlib.sha256((source/filename).read_bytes()).hexdigest()))
    (OUT/'print-manifest.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2))
    return entries


def main(doc):
    OUT.mkdir(exist_ok=True);(OUT/'print').mkdir(exist_ok=True)
    v3=load_v3()
    integration=integrate(doc)
    report=validate(doc,v3);report['integration']=integration
    report['print_parts']=package_parts()
    (OUT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    setup_view(doc)
    set_pose(doc,0,0);setup_view(doc,'assembly-closed.png')
    set_pose(doc,100,95);setup_view(doc,'assembly-extended.png')
    set_pose(doc,0,95);setup_view(doc)
    doc.Label='РЕФЕРЕНС V3 — новая вилка, ось со шплинтом, без рельс'
    doc.recompute();doc.saveAs(str(OUT/'assembly-reference-v3.FCStd'))
    print(json.dumps(dict(file=doc.FileName,errors=report['errors'],
        no_rails=report['no_rails'],native_history=report['native_history'],
        rod_axis_height_mm=report['rod_axis_height_mm']),ensure_ascii=False))
    return report

"""Build the agreed concept inside the existing FreeCAD document.

Run through FreeCAD MCP execute_code, or as a FreeCAD macro. Dimensions in mm.
The source laser-cut geometry is retained separately and never reshaped.
"""
import json
import math
from pathlib import Path

import FreeCAD as App
import Part

ROOT = Path(__file__).resolve().parents[2]
ROOT.mkdir(parents=True, exist_ok=True)
(ROOT / 'assembly/draft/previews').mkdir(exist_ok=True)

doc = App.ActiveDocument
if doc is None:
    doc = App.openDocument(str(ROOT/'assembly/draft/references/layout-source.FCStd'))
source = doc.getObject('Part__Feature')
if source is None:
    raise RuntimeError('Original Part__Feature is required')
if doc.getObject('DraftAssembly'):
    raise RuntimeError('Draft already exists; do not build a duplicate')
original = [s.copy() for s in source.Shape.Solids]
if len(original) != 4:
    raise RuntimeError('Expected the original base and three laser-cut walls')

WOOD = (0.74, 0.55, 0.32)
METAL = (0.73, 0.78, 0.81)
DARK = (0.20, 0.26, 0.31)
BLUE = (0.16, 0.39, 0.58)
GREEN = (0.08, 0.43, 0.29)
HEAT = (0.85, 0.32, 0.16)
V = App.Vector

doc.openTransaction('Butter spreader concept assembly')

assembly = doc.addObject('App::Part', 'DraftAssembly')
assembly.Label = 'Размазыватель масла — черновая сборка'

def group(name, label, parent=assembly):
    obj = doc.addObject('App::Part', name)
    obj.Label = label
    parent.addObject(obj)
    return obj

def style(obj, color, transparency=0):
    obj.addProperty('App::PropertyColor', 'DraftColor', 'Appearance')
    obj.DraftColor = color
    obj.addProperty('App::PropertyInteger', 'DraftTransparency', 'Appearance')
    obj.DraftTransparency = transparency
    if App.GuiUp:
        obj.ViewObject.ShapeColor = color
        obj.ViewObject.LineColor = (0.18, 0.20, 0.22)
        obj.ViewObject.Transparency = transparency
        obj.ViewObject.LineWidth = 1.0
    return obj

def visible(obj, state):
    if 'DraftVisible' not in obj.PropertiesList:
        obj.addProperty('App::PropertyBool', 'DraftVisible', 'Appearance')
    obj.DraftVisible = state
    if App.GuiUp:
        obj.ViewObject.Visibility = state

def note(obj, value):
    obj.addProperty('App::PropertyString', 'DesignNote', 'Черновик')
    obj.DesignNote = value
    return obj

def shape(name, label, geometry, parent, color, transparency=0):
    obj = doc.addObject('Part::Feature', name)
    obj.Label = label
    obj.Shape = geometry
    parent.addObject(obj)
    style(obj, color, transparency)
    return obj

def box(name, label, base, size, parent, color, transparency=0):
    obj = doc.addObject('Part::Box', name)
    obj.Label = label
    obj.Length, obj.Width, obj.Height = size
    obj.Placement.Base = V(*base)
    parent.addObject(obj)
    return style(obj, color, transparency)

def cyl(name, label, base, radius, height, axis, parent, color):
    obj = doc.addObject('Part::Cylinder', name)
    obj.Label = label
    obj.Radius, obj.Height = radius, height
    obj.Placement = App.Placement(V(*base), App.Rotation(V(0, 0, 1), V(*axis)))
    parent.addObject(obj)
    return style(obj, color)

def matrix(rows, translation):
    m = App.Matrix()
    for i in range(3):
        for j in range(3):
            setattr(m, 'A%d%d' % (i + 1, j + 1), rows[i][j])
        setattr(m, 'A%d4' % (i + 1), translation[i])
    return m

def transformed(solid, rows, translation):
    result = solid.copy()
    result.transformShape(matrix(rows, translation), True)
    return result

params = doc.addObject('App::FeaturePython', 'Parameters')
params.Label = 'Параметры и положения (мм / градусы)'
assembly.addObject(params)
for name, value in [('BreadLength', 110), ('BreadWidth', 110), ('BreadThickness', 15),
                    ('RollerDiameter', 20), ('RollerWidth', 100), ('MaxStroke', 100),
                    ('LidLength', 40), ('LidWidth', 110), ('LidThickness', 6),
                    ('BayLength', 360), ('BayWidth', 150), ('BayHeight', 65),
                    ('PlywoodThickness', 3), ('PSULength', 215), ('PSUWidth', 115),
                    ('PSUHeight', 30)]:
    params.addProperty('App::PropertyLength', name, 'Размеры')
    setattr(params, name, value)
params.addProperty('App::PropertyLength', 'ActuatorExtension', 'Положение')
params.ActuatorExtension = 0
params.addProperty('App::PropertyAngle', 'LidAngle', 'Положение')
params.LidAngle = 95
params.addProperty('App::PropertyString', 'Status', 'Черновик')
params.Status = 'Габаритный макет. Монтажные отверстия, нагрев и прочность не проверены.'

source_group = doc.addObject('App::DocumentObjectGroup', 'OriginalSource')
source_group.Label = 'Исходная раскладка — сохранена'
source_group.addObject(source)
visible(source, False)
visible(source_group, False)

tray = group('UpperTray', '01 Верх — существующая фанера 3 мм')
shape('TrayBase', 'Дно — исходный лазерный контур',
      transformed(original[0], [[0,0,-1],[1,0,0],[0,-1,0]], [0,120,0]), tray, WOOD)
shape('TrayFront', 'Передняя стенка — исходная, высота 15 мм',
      transformed(original[1], [[0,0,-1],[0,-1,0],[-1,0,0]], [0,3,-142]), tray, WOOD)
shape('TrayRear', 'Задняя стенка — исходная, высота 15 мм',
      transformed(original[2], [[0,0,-1],[0,1,0],[1,0,0]], [0,120,-25]), tray, WOOD)
shape('TrayEnd', 'Торцевая стенка — исходная, высота 15 мм',
      transformed(original[3], [[0,-1,0],[1,0,0],[0,0,1]], [0,120,-25]), tray, WOOD)
box('ServoShelf', 'Дополнительная полка крепления серво — условно',
    (25,123,-3), (95,21,3), tray, WOOD)

food = group('FoodEnvelope', '02 Хлеб и масло — габариты')
bread = box('Bread', 'Хлеб 110 × 110 × 15 мм', (5,5,0), (110,110,15), food, (0.78,0.58,0.32))
for property_name, expression in [('Length','Parameters.BreadLength'),
                                  ('Width','Parameters.BreadWidth'),
                                  ('Height','Parameters.BreadThickness')]:
    bread.setExpression(property_name, expression)
box('Butter', 'Масло 24 × 18 × 5 мм — условно', (83,21,15), (24,18,5), food, (0.96,0.82,0.30))

fixed = group('ActuatorFixed', '03 Актуатор CNMAWAY — неподвижная часть')
note(fixed, 'Подтверждено: 24 В, 300 Н, 35 мм/с, ход 100 мм. Длина между осями 200–300 мм и прочие размеры — допущения HTML.')
tube = Part.makeCylinder(17.5,155,V(160,60,25),V(1,0,0)).cut(
       Part.makeCylinder(7,156,V(159.5,60,25),V(1,0,0)))
shape('ActuatorTube', 'Корпус штока Ø35 — условно', tube, fixed, METAL)
cyl('ActuatorMotor', 'Мотор Ø30 × 75 — условно', (240,27,25), 15,75,(1,0,0),fixed,DARK)
box('ActuatorGearbox', 'Редуктор — условный габарит', (310,9,5),(30,68,40),fixed,DARK)
rear_eye = Part.makeCylinder(9,8,V(345,60,21)).cut(Part.makeCylinder(3.25,10,V(345,60,20)))
shape('RearEye', 'Задняя проушина Ø6,5 — условно',rear_eye,fixed,METAL)
box('RearEyeNeck','Соединение задней проушины',(336,54,21),(9,12,8),fixed,METAL)
mount = Part.makeBox(18,24,3,V(335,48,0)).fuse(Part.makeBox(14,14,17,V(338,53,3)))
mount = mount.cut(Part.makeCylinder(3.25,22,V(345,60,-1)))
shape('ActuatorMount','Крепление актуатора — предварительное',mount,fixed,BLUE)
cyl('RearMountPin','Палец заднего крепления Ø6',(345,60,2),3,32,(0,0,1),fixed,METAL)

guides = group('GuideAssembly', '04 Направляющие вилки — предлагаемый вариант')
note(guides,'Две направляющие Ø6, длина 155 мм. Тип подшипников и креплений нужно уточнить.')
for suffix,y in [('Front',1),('Rear',117)]:
    cyl('Guide'+suffix,'Направляющая Ø6 — '+suffix,(10,y,33),3,155,(1,0,0),guides,METAL)
    for x in (10,160):
        support=Part.makeBox(9,10,33,V(x-2,y-5,0)).cut(
                Part.makeCylinder(3.15,11,V(x-3,y,33),V(1,0,0)))
        # The upper semicircle remains open; the rail is represented separately.
        shape('GuideSupport'+suffix+str(x),'Опора направляющей — условно',support,guides,BLUE)

moving = group('RollerCarriage', '05 Подвижная вилка и свободный валик')
moving.setExpression('Placement.Base.x','-Parameters.ActuatorExtension')
note(moving,'Парковка: центр валика X=125 мм; конец хода: X=25 мм. Возврат по хлебу без подъёма.')
roller=cyl('Roller','Валик Ø20 × 100 мм',(125,10,25),10,100,(0,1,0),moving,(0.88,0.87,0.78))
roller.setExpression('Radius','Parameters.RollerDiameter / 2')
roller.setExpression('Height','Parameters.RollerWidth')
cyl('RollerAxle','Ось свободного валика Ø4',(125,6,25),2,108,(0,1,0),moving,METAL)
bar=Part.makeBox(10,108,4,V(140,6,16)).cut(Part.makeCylinder(3.25,6,V(145,60,15)))
shape('ForkCrossbar','Вилка — поперечина с отверстием под палец',bar,moving,BLUE)
for suffix,y in [('Front',6),('Rear',111)]:
    cheek=Part.makeBox(25,3,12,V(123,y,18)).cut(
          Part.makeCylinder(2.15,5,V(125,y-1,25),V(0,1,0)))
    shape('Fork'+suffix,'Вилка — щека '+suffix,cheek,moving,BLUE)
    sleeve=Part.makeCylinder(6,10,V(120,1 if suffix=='Front' else 117,33),V(1,0,0)).cut(
           Part.makeCylinder(3.15,12,V(119,1 if suffix=='Front' else 117,33),V(1,0,0)))
    shape('GuideSleeve'+suffix,'Втулка направляющей — '+suffix,sleeve,moving,BLUE)
    box('SleeveLink'+suffix,'Соединение втулки с вилкой',
        (126,4 if suffix=='Front' else 111,26),(4,5,7),moving,BLUE)
front_eye=Part.makeCylinder(9,8,V(145,60,21)).cut(Part.makeCylinder(3.25,10,V(145,60,20)))
shape('FrontEye','Передняя проушина актуатора Ø6,5 — условно',front_eye,moving,METAL)
cyl('FrontPin','Палец вилки Ø6',(145,60,16),3,18,(0,0,1),moving,METAL)
rod=cyl('ActuatorRod','Выдвижной шток Ø12 — условно',(154,60,25),6,8,(1,0,0),fixed,METAL)
rod.setExpression('Height','8 mm + Parameters.ActuatorExtension')
rod.setExpression('Placement.Base.x','154 mm - Parameters.ActuatorExtension')

lid = group('HeaterLid', '06 Крышка — цельный металлический блок')
note(lid,'Сплошной металл 110 × 40 × 6 мм. Материал, нагреватель, масса и фактическая передача серво ещё не выбраны.')
# Geometry uses world coordinates in the closed pose; the group rotates about X.
plate=box('HeatingPlate','Металлическая крышка 110 × 40 × 6 мм',(75,5,20),(40,110,6),lid,METAL)
plate.setExpression('Length','Parameters.LidLength')
plate.setExpression('Width','Parameters.LidWidth')
plate.setExpression('Height','Parameters.LidThickness')
box('LidHingeArm','Крышка — соединение с осью петли',(85.5,115,21),(24,19,4),lid,METAL)
box('HeaterEnvelope','Нагреватель — только условная зона',(78,8,26),(34,104,0.8),lid,HEAT)
lid.Placement = App.Placement(V(0,0,0),App.Rotation(V(1,0,0),-95),V(0,134,23))
params.addProperty('App::PropertyString','PoseHelp','Положение')
params.PoseHelp = 'Три положения задаются макросами Open / Heat / Pass; угол крышки обновляется через pose_set_draft.py.'

hinge = group('LidDrive','07 Петля и сервопривод — черновое крепление')
cyl('HingeAxle','Ось крышки Ø6',(80,134,23),3,35,(1,0,0),hinge,METAL)
for x in (80,110):
    block=Part.makeBox(5,10,26,V(x,129,0)).cut(Part.makeCylinder(3.15,7,V(x-1,134,23),V(1,0,0)))
    shape('HingeBearing'+str(x),'Опора петли — предварительная',block,hinge,BLUE)
servo=box('ServoBody','MG996R — условный габарит и ориентация',(35,124,16),(40,20,41),hinge,DARK)
note(servo,'Габарит и положение выходного вала нужно сверить с реальным сервоприводом; крепёж пока схематический.')
cyl('ServoShaft','Серво — выходной вал, условно',(75,134,23),3,5,(1,0,0),hinge,METAL)
for x in (30,77):
    box('ServoBracket'+str(x),'Опора серво — условно',(x,131,0),(3,13,16),hinge,BLUE)

limits=group('OpticalLimits','08 Два оптических датчика крышки — места установки')
exec(compile((ROOT/'scripts/assembly/flags_update_lid.py').read_text(), 'flags_update_lid.py', 'exec'), globals())

bay=group('ElectronicsBay','09 Нижний фанерный отсек 360 × 150 × 65 мм')
note(bay,'Черновой корпус из 3 мм фанеры. Полупрозрачные стенки показывают электронику; крепёж и вентиляцию уточнить.')
box('BayBottom','Съёмное нижнее дно',( -5,-12,-68),(360,150,3),bay,WOOD)
for name,label,base,size in [
 ('BayFront','Передняя стенка отсека',(-5,-12,-65),(360,3,62)),
 ('BayRear','Задняя стенка отсека',(-5,135,-65),(360,3,62)),
 ('BayLeft','Торец под хлебом',(-5,-9,-65),(3,144,62)),
 ('BayRight','Торец под актуатором',(352,-9,-65),(3,144,62))]:
    wall = Part.makeBox(*size,V(*base))
    if name in ('BayFront','BayRear'):
        cuts=[Part.makeBox(5,5,15,V(x,base[1]-1,-51)) for x in range(30,215,12)]
        wall=wall.cut(Part.makeCompound(cuts))
    shape(name,label,wall,bay,WOOD,65)
for x in (5,340):
    box('UpperSupportBeam'+str(x),'Опора верхнего поддона — два слоя по 3 мм',
        (x,-9,-9),(8,144,6),bay,WOOD)
    for y in (-8,126):
        box('BayPost'+str(x)+'_'+str(y),'Стойка верхнего поддона — условно',
            (x,y,-65),(8,8,56),bay,BLUE)

exec(compile((ROOT/'scripts/assembly/joints_update_bay.py').read_text(), 'joints_update_bay.py', 'exec'), {})

elect=group('Electronics','10 Электроника внутри нижнего отсека')
psu=box('PSUEnvelope','Mean Well LRS-350-24 — 215 × 115 × 30 мм',(10,3,-60),(215,115,30),elect,METAL)
note(psu,'Габариты по паспорту Mean Well. Клеммы, крепёжные отверстия и сетевой ввод ещё не разработаны.')
# Fan symbol is recessed into the top envelope, with room above for airflow.
cyl('PSUFan','Вентилятор БП — условный Ø44',(175,71,-30),22,0.8,(0,0,1),elect,DARK)
for k in range(4):
    a=k*math.pi/2
    cyl('FanScrew'+str(k),'Крепление решётки — обозначение',
        (175+27*math.cos(a),71+27*math.sin(a),-30),1.2,0.8,(0,0,1),elect,DARK)
box('PSUTerminals','Клеммная колодка БП — условно',(10,7,-55),(12,105,12),elect,DARK)

# Two levels allow the current electronics to share the remaining footprint.
for x in (239,324):
    for y in (54,118):
        cyl('PCBPost'+str(x)+'_'+str(y),'Стойка полки ESP32',(x,y,-65),2.5,27,(0,0,1),elect,METAL)
box('PCBShelf','Полка ESP32 над понижайкой',(235,50,-38),(104,81,2),elect,WOOD)
pcb=box('ESPExpansion','ESP32 + расширение — условные 95 × 75 × 25 мм',(239,53,-35),(95,75,1.6),elect,GREEN)
note(pcb,'На фото ESP32 30 pin. Приложенный STEP — ESP32-S3, поэтому реальный крепёж не копируется из него.')
for y in (58,117):
    box('ExpansionHeader'+str(y),'Разъёмы платы расширения',(247,y,-33.4),(75,3,8),elect,DARK)
box('ESPModulePCB','ESP32 — плата, условно',(258,73,-25),(54,28,1.6),elect,DARK)
box('ESPShield','ESP32 — экран модуля',(267,78,-23.4),(25,18,3),elect,METAL)
box('ESPUSB','USB ESP32 — условно',(307,80,-24),(8,10,4),elect,METAL)
box('BTSBoard','BTS7960 — условно 50 × 50 мм',(235,0,-60),(50,50,1.6),elect,BLUE)
box('BTSHeatsink','Радиатор BTS7960 — условно',(238,3,-58.4),(44,30,20),elect,DARK)
box('BTSTerminal','Клеммы BTS7960',(240,36,-58.4),(35,10,10),elect,GREEN)
box('SSR','SSR-40 DD — условно 60 × 45 × 24 мм',(290,3,-60),(60,45,24),elect,METAL)
box('SSRLabel','SSR — наклейка',(302,11,-36),(36,29,0.2),elect,(0.95,0.95,0.91))
box('DCBoard','Понижайка — условно 48 × 24 мм',(239,67,-61),(48,24,1.6),elect,BLUE)
box('DCInductor','Понижайка — катушка',(257,72,-59.4),(12,12,9),elect,DARK)

reference=doc.addObject('App::DocumentObjectGroup','ReferenceModels')
reference.Label='Справочные модели — не монтажная геометрия'
visible(reference,False)
# The supplied detailed S3 model stays outside the working assembly.
reference.addProperty('App::PropertyString','SourcePath','Reference')
reference.SourcePath='references/esp32-s3-reference.brep'

try:
    import Sketcher
    sketches=group('LayoutSketches','11 Эскизы компоновки (строительная геометрия)')
    sketch=doc.addObject('Sketcher::SketchObject','TopLayoutSketch')
    sketch.Label='План: поддон, хлеб и два положения валика'
    sketches.addObject(sketch)
    lines=[]
    for x,y,l,w in [(0,0,350,120),(5,5,110,110),(-5,-12,360,150)]:
        points=[V(x,y,0),V(x+l,y,0),V(x+l,y+w,0),V(x,y+w,0)]
        lines.extend(Part.LineSegment(points[i],points[(i+1)%4]) for i in range(4))
    lines.extend([Part.LineSegment(V(125,10,0),V(125,110,0)),
                  Part.LineSegment(V(25,10,0),V(25,110,0)),
                  Part.LineSegment(V(145,60,0),V(345,60,0))])
    for line in lines:
        index=sketch.addGeometry(line,True)
        sketch.addConstraint(Sketcher.Constraint('Block',index))
    visible(sketches,False)
    visible(sketch,False)
except ImportError:
    pass

doc.recompute()
doc.commitTransaction()
doc.Label='Размазыватель масла — черновик v1'
doc.saveAs(str(ROOT/'assembly/draft/assembly-draft.FCStd'))
if App.GuiUp:
    import FreeCADGui as Gui
    Gui.activeDocument().activeView().viewAxonometric()
    Gui.activeDocument().activeView().fitAll()
print('DRAFT_SAVED',str(ROOT/'assembly/draft/assembly-draft.FCStd'))
print('DRAFT_OBJECTS',len(doc.Objects))

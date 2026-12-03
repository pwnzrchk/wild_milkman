"""Build prototype rollers and sensor brackets with FreeCAD's Python API."""
import math
from pathlib import Path
import shutil

import FreeCAD as App
import FreeCADGui as Gui
import Mesh
import MeshPart
import Part

V = App.Vector
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "roller/profiles"
CAD_DIR = OUT / 'models'
STL_DIR = OUT / 'print'
ASSEMBLY_PATH = OUT / 'assembly-prototypes.FCStd'
SOURCE = ROOT / 'actuator/mount-v7/assembly-actuator-v7.FCStd'
BORE = 3.5
LENGTH = 100
BLUE = (0.20, 0.50, 0.69)
GOLD = (0.85, 0.65, 0.31)


def block(x, y, z, dx, dy, dz):
    return Part.makeBox(dx, dy, dz, V(x, y, z))


def solid(shape):
    assert shape.isValid() and len(shape.Solids) == 1 and shape.Volume > 0
    return shape


def feature(doc, name, label, shape, color):
    obj = doc.addObject('Part::Feature', name)
    obj.Label = label
    obj.Shape = shape
    obj.ViewObject.ShapeColor = color
    return obj


def export(stem, label, shape, color, bore=None, angular_deflection=0.12, output_dirs=(CAD_DIR, STL_DIR)):
    cad_dir, stl_dir = output_dirs
    cad_dir.mkdir(parents=True, exist_ok=True)
    stl_dir.mkdir(parents=True, exist_ok=True)
    doc = App.newDocument(stem.replace('-', '_'))
    doc.Label = label
    if bore is None:
        feature(doc, 'Bracket', label, solid(shape), color)
        final = shape
    else:
        body = feature(doc, 'RollerBlank', 'Поверхность валика', shape, color)
        tool = doc.addObject('Part::Cylinder', 'AxleBore')
        tool.Label = 'Отверстие под ось Ø7 мм'
        tool.Radius = bore
        tool.Height = LENGTH + 2
        tool.Placement.Base = V(0, 0, -1)
        cut = doc.addObject('Part::Cut', 'Roller')
        cut.Label = label
        cut.Base, cut.Tool, cut.Refine = body, tool, True
        doc.recompute()
        body.Visibility = tool.Visibility = False
        cut.ViewObject.ShapeColor = color
        final = solid(cut.Shape)
    doc.recompute()
    view = Gui.activeDocument().activeView()
    view.viewIsometric()
    view.fitAll()
    doc.saveAs(str(cad_dir / (stem + '.FCStd')))
    mesh = MeshPart.meshFromShape(Shape=final, LinearDeflection=0.035,
                                  AngularDeflection=angular_deflection, Relative=False)
    path = stl_dir / (stem + '.stl')
    mesh.write(str(path))
    loaded = Mesh.Mesh(str(path))
    assert loaded.isSolid()
    print(stem, loaded.BoundBox, loaded.CountFacets)
    return final


def rounded_dots():
    core = Part.makeCylinder(9, LENGTH)
    dots = []
    for row, z in enumerate(range(7, 95, 11)):
        for col in range(8):
            theta = (col + 0.5 * (row % 2)) * math.tau / 8
            dots.append(Part.makeSphere(1.5, V(8.5 * math.cos(theta),
                                                8.5 * math.sin(theta), z)))
    return solid(core.fuse(dots).removeSplitter())


def radial_ribs():
    # A shallow, broad root gives each rib support all the way up the print.
    points = [V(8.4, -1.45, 0), V(9.96, -0.85, 0),
              V(9.96, 0.85, 0), V(8.4, 1.45, 0)]
    rib = Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, LENGTH))
    ribs = []
    for index in range(8):
        copy = rib.copy()
        copy.rotate(V(), V(0, 0, 1), index * 45)
        ribs.append(copy)
    return solid(Part.makeCylinder(9, LENGTH).fuse(ribs).removeSplitter())


def cross_rings():
    # 45-degree ramps on both sides of each ring.
    profile = [(0, 0), (9, 0)]
    for z in range(6, 97, 10):
        profile.extend([(9, z - 2), (10, z - 1), (10, z + 1), (9, z + 2)])
    profile.extend([(9, LENGTH), (0, LENGTH)])
    points = [V(radius, 0, z) for radius, z in profile]
    return solid(Part.Face(Part.makePolygon(points + points[:1])).revolve(
        V(), V(0, 0, 1), 360))


def vert_slot(x0, x1, y, z, width, height):
    radius = width / 2
    ends = [Part.makeCylinder(radius, height, V(x, y, z)) for x in (x0, x1)]
    return ends[0].fuse([ends[1], block(x0, y - radius, z, x1 - x0, width, height)])


def rear_bracket():
    # X is along the PCB, Y is across it. The upper faces preserve PCB heights.
    rear = block(108.5, 127, 2.5, 35, 15, 3).fuse(block(108.5, 138, -15, 35, 4, 20.5))
    rear = rear.cut([
        vert_slot(111.5, 116.5, 133, 1.5, 3.2, 5),
        block(132.5, 128.5, 1.5, 11, 9, 5),
        *[Part.makeCylinder(1.75, 6, V(x, 137, -6), V(0, 1, 0)) for x in (112, 140)],
    ])
    return solid(rear.removeSplitter())


def world(obj):
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement()
    return shape


def lid_pose(doc, angle):
    pivot = V(0, 134, 23)
    rotation = App.Rotation(V(1, 0, 0), -angle)
    doc.HeaterLid.Placement = App.Placement(
        V(doc.Parameters.HeaterShiftX.Value, 0, 0) + pivot - rotation.multVec(pivot), rotation)
    doc.Parameters.LidAngle = angle
    doc.recompute()


def set_box_x(obj, x):
    obj.Placement.Base = V(x, obj.Placement.Base.y, obj.Placement.Base.z)


def check_overlap(a, b):
    return a.BoundBox.intersect(b.BoundBox) and a.common(b).Volume > 1e-5


def assembly(rear, rollers):
    path = ASSEMBLY_PATH
    shutil.copyfile(SOURCE, path)
    doc = App.openDocument(str(path))
    doc.Label = 'Молочник — варианты валика и задний уголок датчика'
    for name in ('EndstopShelfClosed', 'EndstopMountClosed', 'EndstopShelfOpen', 'EndstopMountOpen'):
        doc.removeObject(name)
    doc.OpticalLimits.DesignNote = ('Задний уголок для примерки. Проверить отверстие платы, '
                                   'разъём и положение оптического луча.')
    limits_placement = doc.OpticalLimits.getGlobalPlacement()
    local = rear.copy()
    local.Placement = limits_placement.inverse().multiply(rear.Placement)
    bracket = feature(doc, 'BracketOpen', 'Уголок датчика открытой крышки', local, BLUE)
    doc.OpticalLimits.addObject(bracket)

    # Move the rear optical gap farther from the hinge. The board starts at the
    # same X and the gap is now 15.5 mm from the mounting end of the PCB.
    for name in ('LidFlagOpen', 'LidFlagArmOpen', 'EndstopJawOpen4', 'EndstopJawOpen12'):
        obj = doc.getObject(name)
        set_box_x(obj, obj.Placement.Base.x + 8)
    doc.RearFlagBridge.Length = doc.RearFlagBridge.Length.Value + 8
    doc.recompute()
    solid(doc.HeatingPlateWithFlags.Shape)

    stationary = [doc.getObject(n) for n in (
        'TrayBase', 'TrayFront', 'TrayRear', 'Front', 'Rear', 'HingeAxle',
        'HingeBearing80', 'HingeBearing110', 'ServoBody', 'ActuatorTube',
        'FrontSupport', 'RearSupport', 'Fork', 'ActuatorRod')]
    sensor = [obj for obj in doc.OpticalLimits.Group if hasattr(obj, 'Shape')]
    for obj in stationary + sensor:
        if obj != bracket:
            assert not check_overlap(world(bracket), world(obj)), (bracket.Name, obj.Name)
    moving = ('LidFlagClosed', 'LidFlagArmClosed', 'LidFlagOpen', 'LidFlagArmOpen',
              'RearFlagBridge', 'RearFlagLink')
    for angle in range(96):
        lid_pose(doc, angle)
        for name in moving:
            for obj in sensor + stationary:
                assert not check_overlap(world(doc.getObject(name)), world(obj)), (angle, name, obj.Name)
        if angle in (0, 95):
            for suffix in ('Closed', 'Open'):
                jaw = world(doc.getObject('EndstopJaw' + suffix + '4')).BoundBox
                slot = block(jaw.XMax, jaw.YMin, jaw.ZMin, 3.5, 5, 9.5)
                volume = slot.common(world(doc.getObject('LidFlag' + suffix))).Volume
                assert (volume > 1) == ((angle == 0) == (suffix == 'Closed'))

    roller_placement = doc.Roller.getGlobalPlacement()
    mechanism = doc.RollerMechanismV3
    relative = mechanism.getGlobalPlacement().inverse().multiply(roller_placement)
    for index, (label, shape) in enumerate(rollers, 1):
        global_shape = shape.copy()
        global_shape.Placement = roller_placement
        for obj in (doc.Fork, doc.Axle, doc.WasherLeft, doc.WasherRight):
            assert not check_overlap(global_shape, world(obj)), (label, obj.Name)
        local = shape.copy()
        local.Placement = relative
        obj = feature(doc, 'RollerPrototype' + str(index), label, local, GOLD)
        mechanism.addObject(obj)
        obj.setExpression('Placement.Base.x', '-Dimensions.Stroke')
        obj.Visibility = False

    doc.recompute()
    Gui.activeDocument().activeView().viewIsometric()
    Gui.activeDocument().activeView().fitAll()
    doc.save()
    print('Общая сборка: крайние положения датчиков и ход флажков проверены.')


def main():
    rollers = []
    for stem, label, make in (
        ('roller-rounded-dots', 'Валик с округлыми выступами', rounded_dots),
        ('roller-radial-ribs', 'Валик с восемью радиальными рёбрами', radial_ribs),
        ('roller-cross-rings', 'Валик с поперечными кольцами', cross_rings),
    ):
        rollers.append((label, export(stem, label, make(), GOLD, bore=BORE)))
    rear = rear_bracket()
    local = rear.copy()
    bounds = local.BoundBox
    local.translate(V(-bounds.XMin, -bounds.YMin, -bounds.ZMin))
    brackets = ROOT / 'sensors/brackets'
    export('sensor-bracket-open', 'Уголок датчика открытой крышки', local, BLUE,
           output_dirs=(brackets, brackets))
    assembly(rear, rollers)


if __name__ == '__main__':
    main()

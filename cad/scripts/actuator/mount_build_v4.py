"""Build the measured actuator revision in a fresh FreeCAD session."""
from pathlib import Path

import FreeCAD as App
import FreeCADGui as Gui
import itertools
import math
import MeshPart
import Part

V = App.Vector
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "actuator/mount-v4"
SOURCE = ROOT / "assembly/reference-v3/assembly-reference-v3.FCStd"
AXIS_Y = 60
AXIS_Z = 40
HOUSING_BOTTOM_Z = AXIS_Z - 15
GEARBOX_BOTTOM_Z = HOUSING_BOTTOM_Z - 4.5
REAR_SEAT_Z = GEARBOX_BOTTOM_Z + 9.5
REAR_LUG_HEIGHT = 17
REAR_PIN_X = 345.25
REAR_HEAD_POCKET_DEPTH = 8
METAL = (0.72, 0.74, 0.77)
BLUE = (0.16, 0.50, 0.68)


def housing_wire(x, z=AXIS_Z):
    def point(u, v):
        return V(x, AXIS_Y - u, z + v)

    low, high = point(0, -15), point(0, 15)
    upper_left, lower_left = point(-20, 10), point(-20, -10)
    return Part.Wire([
        Part.Arc(low, point(15, 0), high).toShape(),
        Part.makeLine(high, upper_left),
        Part.makeLine(upper_left, lower_left),
        Part.makeLine(lower_left, low),
    ])


def feature(doc, name, label, shape, color):
    obj = doc.addObject("Part::Feature", name)
    obj.Label = label
    obj.Shape = shape
    obj.ViewObject.ShapeColor = color
    return obj


def checked(shape):
    assert shape.isValid() and len(shape.Solids) == 1 and shape.Volume > 0
    return shape


def vertical_bore(x, y, diameter, z=-1, depth=50):
    return Part.makeCylinder(diameter / 2, depth, V(x, y, z))


def rear_head_pocket():
    radius = 10.5 / math.sqrt(3)
    corners = [
        V(REAR_PIN_X + radius * math.cos(i * math.pi / 3),
          AXIS_Y + radius * math.sin(i * math.pi / 3), -1)
        for i in range(6)
    ]
    return Part.Face(Part.makePolygon(corners + corners[:1])).extrude(
        V(0, 0, REAR_HEAD_POCKET_DEPTH + 1))


def rear_support(seat_z=REAR_SEAT_Z):
    blank = Part.makeBox(29, 40, 6, V(321, 40, 0)).fuse(
        Part.makeBox(14.5, 22, seat_z, V(335.5, 49, 0))
    ).removeSplitter()
    return checked(blank.cut([
        vertical_bore(REAR_PIN_X, AXIS_Y, 6.6),
        rear_head_pocket(),
        vertical_bore(339, 44, 3.5),
        vertical_bore(339, 76, 3.5),
    ]).removeSplitter())


def rear_gearbox_and_lug(seat_z=REAR_SEAT_Z):
    gearbox = Part.makeBox(25, 76, 60 - GEARBOX_BOTTOM_Z, V(310, 6, GEARBOX_BOTTOM_Z))
    lug = Part.makeBox(17.5, 18, REAR_LUG_HEIGHT, V(335, 51, seat_z)).cut(
        vertical_bore(REAR_PIN_X, AXIS_Y, 6.5, z=seat_z - 1, depth=REAR_LUG_HEIGHT + 2)
    )
    return checked(gearbox), checked(lug)


def supports():
    profile = housing_wire(179)
    offset = profile.makeOffset2D(0.35)
    face = Part.Face(offset.Wires[0])
    nominal = Part.Face(profile)
    assert abs(nominal.common(face).Area - nominal.Area) < 1e-5
    seat_tool = face.extrude(V(24, 0, 0))
    front_blank = Part.makeBox(22, 62, 5, V(180, 32, 0)).fuse(
        Part.makeBox(22, 45, 37, V(180, 40, 0))
    ).removeSplitter()
    front = front_blank.cut([seat_tool, vertical_bore(191, 36, 3.5),
                             vertical_bore(191, 89, 3.5)]).removeSplitter()
    return checked(front), rear_support()


def export_support(stem, label, shape):
    doc = App.newDocument(stem.replace("-", "_"))
    doc.Label = label
    local = shape.copy()
    b = local.BoundBox
    local.translate(V(-b.XMin, -b.YMin, -b.ZMin))
    feature(doc, "Support", label, local, BLUE)
    doc.recompute()
    Gui.activeDocument().activeView().viewIsometric()
    Gui.activeDocument().activeView().fitAll()
    doc.saveAs(str(OUT / (stem + ".FCStd")))
    mesh = MeshPart.meshFromShape(Shape=local, LinearDeflection=0.05,
                                  AngularDeflection=0.12, Relative=False)
    assert mesh.isSolid()
    mesh.write(str(OUT / (stem + ".stl")))
    print(stem, local.BoundBox, mesh.CountFacets)


def world(obj):
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement()
    return shape


def set_roller_height(doc):
    dimensions = doc.Dimensions

    def set_dimension(alias, value):
        dimensions.set(dimensions.getCellFromAlias(alias), value)

    cell = dimensions.getCellFromAlias
    set_dimension("ForkHeight", f"={cell('BridgeThickness')}")
    set_dimension("RollerAxisHeight", f"={cell('BreadHeight')} + {cell('RollerDiameter')} / 2 - 0.75 mm")
    set_dimension("ForkBaseHeight", "=Parameters.ActuatorAxisHeight - 22 mm")
    set_dimension("RollerAxisOffset", f"={cell('RollerAxisHeight')} - {cell('ForkBaseHeight')}")
    doc.AxleCotter.setExpression("Placement.Base.z", "Dimensions.RollerAxisHeight - 25 mm")
    doc.CheeksPad.Label = "04 Щёки вровень с поперечиной"
    doc.recompute()


def verify_fit(doc):
    assert abs(doc.ActuatorFixed.Placement.Base.z) < 1e-8
    assert abs(world(doc.RearSupport).distToShape(world(doc.RearEye))[0]) < 1e-6
    assert abs(world(doc.FrontSupport).distToShape(world(doc.ActuatorTube))[0] - .35) < 1e-5
    assert abs(world(doc.CheeksPad).BoundBox.ZMax - world(doc.BridgePad).BoundBox.ZMax) < 1e-6
    bread_top = world(doc.Bread).BoundBox.ZMax
    roller_bottom = world(doc.Roller).BoundBox.ZMin
    assert abs(bread_top - roller_bottom - .75) < 1e-6
    checked(world(doc.Fork))
    print("Хлеб:", bread_top, "низ валика:", roller_bottom)

    moving = ("Fork", "Roller", "Axle", "WasherLeft", "WasherRight", "ActuatorRod",
              "MountBolt", "MountBottomWasher", "MountWasher", "MountNut", "AxleCotter")
    static = ("FrontSupport", "RearSupport", "ActuatorTube", "ActuatorFrontCollar",
              "ActuatorMotor", "ActuatorGearbox", "RearEye", "TrayBase", "TrayFront",
              "TrayRear", "TrayEnd")
    initial_stroke = doc.Parameters.ActuatorExtension.Value
    try:
        for stroke in (0, 25, 50, 75, 100):
            doc.Parameters.ActuatorExtension = stroke
            doc.recompute()
            parts = {name: world(doc.getObject(name)) for name in (*moving, *static)}
            for a, b in itertools.product(moving, static):
                assert parts[a].common(parts[b]).Volume < 1e-5, (stroke, a, b)
    finally:
        doc.Parameters.ActuatorExtension = initial_stroke
        doc.recompute()


def build():
    target = OUT / "assembly-actuator-v4.FCStd"
    assert not target.exists(), "Use a new output directory or archive the earlier revision"
    front, rear = supports()
    # Open a filesystem copy to avoid changing the document already open in FreeCAD.
    import shutil
    shutil.copyfile(SOURCE, target)
    doc = App.openDocument(str(target))
    doc.Label = "Молочник — актуатор и опоры, примерка V4"
    fixed = doc.ActuatorFixed
    fixed.setExpression("Placement.Base.z", None)
    fixed.Placement = App.Placement()
    for name in ("ActuatorTube", "ActuatorMotor", "ActuatorGearbox", "RearEye",
                 "RearEyeNeck", "ActuatorMount", "RearMountPin",
                 "FrontActuatorSupportV3", "FrontSupportSeatV3",
                 "FrontSupportBlankV3", "RearMountSpacerV3"):
        doc.removeObject(name)
    doc.ActuatorSupportsV3.Label = "04 Опоры актуатора — V4 для примерки"
    doc.ActuatorSupportsV3.Status = "Задняя площадка 30 мм по средним обмерам. Посадки проверить на устройстве."

    channel = Part.makeCylinder(9.85, 151, V(159, 60, 40), V(1, 0, 0))
    shell = Part.Face(housing_wire(168)).extrude(V(142, 0, 0)).cut(channel)
    collar = Part.Face(housing_wire(160)).extrude(V(8, 0, 0)).cut(channel)
    motor = Part.makeCylinder(18.5, 75, V(235, 25.5, 40), V(1, 0, 0))
    gearbox, lug = rear_gearbox_and_lug()
    for name, label, shape, color in [
        ("ActuatorTube", "Корпус штока — профиль 20 / 20 / 30, R15", shell, METAL),
        ("ActuatorFrontCollar", "Передняя крышка корпуса штока", collar, (.22, .24, .27)),
        ("ActuatorMotor", "Двигатель Ø37 — положение и длина ориентировочные", motor, METAL),
        ("ActuatorGearbox", "Редуктор — габарит для компоновки", gearbox, METAL),
        ("RearEye", "Задний выступ — сквозное отверстие", lug, METAL),
    ]:
        fixed.addObject(feature(doc, name, label, checked(shape), color))

    doc.ActuatorSupportsV3.addObject(feature(
        doc, "FrontSupport", "Передняя опора — ложе по профилю корпуса", front, BLUE))
    doc.ActuatorSupportsV3.addObject(feature(
        doc, "RearSupport", "Задняя опора — площадка под крепёжный выступ", rear, BLUE))
    doc.recompute()
    for support in (front, rear):
        for solid in (shell, collar, motor, gearbox, lug):
            assert support.common(solid).Volume < 1e-6
    assert abs(rear.distToShape(lug)[0]) < 1e-6

    set_roller_height(doc)
    verify_fit(doc)

    view = Gui.activeDocument().activeView()
    view.viewIsometric()
    view.fitAll()
    doc.save()
    view.saveImage(str(OUT / "assembly-preview-v4.png"), 1500, 1000, "Current")
    export_support("support-front-v4", "Передняя опора актуатора", front)
    export_support("support-rear-v4", "Задняя опора актуатора", rear)
    App.setActiveDocument(doc.Name)
    print("Проверено пять положений штока и посадка опор в CAD.")


if __name__ == "__main__":
    build()

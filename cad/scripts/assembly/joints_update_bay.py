"""Add nominal finger joints to the existing five 3-mm plywood bay panels.

Keep external dimensions, ventilation, upper tray, electronics and supports.
No fastener holes are added. Laser kerf remains to be calibrated.
"""
import FreeCAD as App
import Part

doc = App.ActiveDocument
bay = doc.getObject('ElectronicsBay') if doc else None
if bay is None:
    raise RuntimeError('Select the open draft assembly first')
if not bay.Placement.isIdentity():
    raise RuntimeError('Expected the original bay coordinate system')
doc.recompute()

names = ('BayBottom', 'BayFront', 'BayRear', 'BayLeft', 'BayRight')
originals = {}
for name in names:
    obj = doc.getObject(name)
    if 'JointOriginalShape' not in obj.PropertiesList:
        obj.addProperty('Part::PropertyPartShape', 'JointOriginalShape', 'Исходная геометрия')
        obj.JointOriginalShape = obj.Shape.copy()
        obj.setEditorMode('JointOriginalShape', 2)
    originals[name] = obj.JointOriginalShape.copy()

b = originals['BayBottom'].BoundBox
x0, x1, y0, y1, z0 = b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin
t = b.ZLength
floor_top = b.ZMax
wall_top = originals['BayFront'].BoundBox.ZMax
if abs(t-3) > 1e-6:
    raise RuntimeError('This draft expects nominal 3-mm plywood')

for kind, name, value in [('App::PropertyLength', 'FingerThickness', t),
                           ('App::PropertyInteger', 'BottomSegmentsLong', 19),
                           ('App::PropertyInteger', 'BottomSegmentsShort', 9),
                           ('App::PropertyInteger', 'CornerSegments', 7)]:
    if name not in bay.PropertiesList:
        bay.addProperty(kind, name, 'Шиповые соединения')
        setattr(bay, name, value)
counts = [bay.BottomSegmentsLong, bay.BottomSegmentsShort, bay.CornerSegments]
if any(n < 3 or n % 2 == 0 for n in counts):
    raise RuntimeError('Use odd segment counts >= 3')

V = App.Vector
def box(x, y, z, a, c, h):
    return Part.makeBox(a, c, h, V(x, y, z))

def union(shapes):
    return shapes[0].multiFuse(shapes[1:]).removeSplitter() if len(shapes)>1 else shapes[0]

walls = {n: originals[n] for n in names[1:]}
cuts_bottom = []
stats = {'bottom_tabs': 0, 'corner_tabs': 0}

# Long walls send fingers down through open edge notches in the floor.
pitch = (x1-x0-2*t)/bay.BottomSegmentsLong
for name, y in [('BayFront', y0), ('BayRear', y1-t)]:
    tabs = []
    for i in range(0, bay.BottomSegmentsLong, 2):
        tongue = box(x0+t+i*pitch, y, z0, pitch, t, t)
        tabs.append(tongue)
        cuts_bottom.append(tongue)
        stats['bottom_tabs'] += 1
    walls[name] = union([walls[name]]+tabs)

# Short end panels own alternate vertical fingers at all four corners.
z_pitch = (wall_top-floor_top)/bay.CornerSegments
for name, x in [('BayLeft', x0), ('BayRight', x1-t)]:
    tabs = []
    for long_name, y in [('BayFront', y0), ('BayRear', y1-t)]:
        corner_tabs = [box(x, y, floor_top+i*z_pitch, t, t, z_pitch)
                       for i in range(0, bay.CornerSegments, 2)]
        tabs += corner_tabs
        walls[long_name] = walls[long_name].cut(Part.makeCompound(corner_tabs)).removeSplitter()
        stats['corner_tabs'] += len(corner_tabs)
    # At floor corners, extend end-panel tabs to prevent isolated floor islands.
    pitch = (y1-y0-2*t)/bay.BottomSegmentsShort
    for i in range(0, bay.BottomSegmentsShort, 2):
        start = y0+t+i*pitch
        end = start+pitch
        if i == 0:
            start = y0
        if i == bay.BottomSegmentsShort-1:
            end = y1
        tongue = box(x, start, z0, t, end-start, t)
        tabs.append(tongue)
        cuts_bottom.append(tongue)
        stats['bottom_tabs'] += 1
    walls[name] = union([walls[name]]+tabs)

floor = originals['BayBottom'].cut(Part.makeCompound(cuts_bottom)).removeSplitter()
outputs = {'BayBottomJointed': floor, **walls}
for name, geometry in outputs.items():
    if not geometry.isValid() or len(geometry.Solids) != 1:
        raise RuntimeError(name+' must remain one valid solid')

bottom = doc.getObject('BayBottomJointed') or doc.addObject('Part::Feature', 'BayBottomJointed')
bay.addObject(bottom)
bottom.Label = 'Дно нижнего корпуса — пазы под шипы, 3 мм'
bottom.Shape = floor
archive = doc.getObject('BayJointOriginals') or doc.addObject('App::DocumentObjectGroup', 'BayJointOriginals')
archive.Label = 'Исходное дно нижнего корпуса — сохранено'
if doc.BayBottom in bay.Group:
    bay.removeObject(doc.BayBottom)
archive.addObject(doc.BayBottom)
if 'DraftVisible' not in archive.PropertiesList:
    archive.addProperty('App::PropertyBool', 'DraftVisible', 'Appearance')
archive.DraftVisible = False
if App.GuiUp:
    archive.ViewObject.Visibility = False
for name, geometry in walls.items():
    doc.getObject(name).Shape = geometry
for obj, shown in [(doc.BayBottom, False), (bottom, True)]:
    if 'DraftVisible' not in obj.PropertiesList:
        obj.addProperty('App::PropertyBool', 'DraftVisible', 'Appearance')
    obj.DraftVisible = shown
    if App.GuiUp:
        obj.ViewObject.Visibility = shown
for kind, prop, value in [('App::PropertyColor', 'DraftColor', (0.74,0.55,0.32)),
                           ('App::PropertyInteger', 'DraftTransparency', 0)]:
    if prop not in bottom.PropertiesList:
        bottom.addProperty(kind, prop, 'Appearance')
    setattr(bottom, prop, value)
if App.GuiUp:
    bottom.ViewObject.ShapeColor = tuple(bottom.DraftColor)[:3]
    bottom.ViewObject.LineColor = (0.18,0.20,0.22)

bay.DesignNote = ('Корпус 360 × 150 × 65 мм, фанера 3 мм. Дно и стены, '
                  'а также четыре угла соединены шипами. Номинальные пазы '
                  'без компенсации лазерного реза; размеры ожидают подтверждения. '
                  'Опоры и отверстия под устройства не перерабатывались.')
doc.recompute()
print('BAY_JOINTS', stats)

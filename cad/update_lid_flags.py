"""Two stationary endstops confirm lowered lid; flags travel with the lid.

Concept dimensions only: actual STLXY slot and mounting holes need measuring.
Run in the already open draft document; does not open or save documents.
"""
import FreeCAD as App

doc = App.ActiveDocument
lid = doc.getObject('HeaterLid') if doc else None
limits = doc.getObject('OpticalLimits') if doc else None
if lid is None or limits is None:
    raise RuntimeError('Open the draft assembly first')

def block(name, label, base, size, parent, color):
    obj = doc.getObject(name) or doc.addObject('Part::Box', name)
    parent.addObject(obj)
    obj.Label = label
    obj.Length, obj.Width, obj.Height = size
    obj.Placement = App.Placement(App.Vector(*base), App.Rotation())
    for kind, prop in [('App::PropertyColor', 'DraftColor'),
                       ('App::PropertyInteger', 'DraftTransparency')]:
        if prop not in obj.PropertiesList:
            obj.addProperty(kind, prop, 'Appearance')
    obj.DraftColor = color
    obj.DraftTransparency = 0
    if App.GuiUp:
        obj.ViewObject.ShapeColor = color
        obj.ViewObject.Visibility = True
    return obj

limits.Label = '08 Два датчика опущенной крышки'
if 'DesignNote' not in limits.PropertiesList:
    limits.addProperty('App::PropertyString', 'DesignNote', 'Черновик')
limits.DesignNote = ('Оба датчика подтверждают нижнее положение крышки. '
                     'Флажки закреплены на крышке; датчики неподвижны снаружи '
                     'передней стенки. Щель условно 5 мм, крепёж уточнить.')

# Keep internal names for compatibility with the original draft.
for suffix, x, number in [('Closed', 71, 1), ('Open', 97, 2)]:
    block('EndstopBoard'+suffix, 'Датчик нижнего положения '+str(number),
          (x, -18, 12), (22, 15, 1.6), limits, (0.75, 0.10, 0.10))
    for dx in (4, 12):
        block('EndstopJaw'+suffix+str(dx), 'Оптопара '+str(number),
              (x+dx, -15, 13.6), (3, 8, 9), limits, (0.20, 0.26, 0.31))
    block('EndstopShelf'+suffix, 'Полка датчика '+str(number)+' — условно',
          (x, -18, 10), (22, 18, 2), limits, (0.16, 0.39, 0.58))
    block('EndstopMount'+suffix, 'Кронштейн датчика '+str(number)+' — условно',
          (x, -3, -3), (22, 3, 13), limits, (0.16, 0.39, 0.58))
    block('LidFlagArm'+suffix, 'Вынос флажка '+str(number),
          (x+8.5, -12, 24), (2, 19, 2), lid, (0.95, 0.65, 0.10))
    block('LidFlag'+suffix, 'Флажок опущенной крышки '+str(number),
          (x+8.5, -12, 18), (2, 4, 8), lid, (0.95, 0.65, 0.10))

# Native editable dimensions and a single solid for neutral-format export.
params = doc.getObject('Parameters')
for name, value in [('LidFlagThickness', 2), ('LidFlagWidth', 4),
                    ('LidFlagDrop', 8), ('LidFlagReach', 17)]:
    if name not in params.PropertiesList:
        params.addProperty('App::PropertyLength', name, 'Флажки крышки')
        setattr(params, name, value)
for suffix, offset in [('Closed', '4.5 mm'),
                        ('Open', 'HeatingPlate.Length - 9.5 mm')]:
    arm = doc.getObject('LidFlagArm'+suffix)
    flag = doc.getObject('LidFlag'+suffix)
    for obj in (arm, flag):
        obj.setExpression('Length', 'Parameters.LidFlagThickness')
        obj.setExpression('Placement.Base.x', 'HeatingPlate.Placement.Base.x + '+offset)
        obj.setExpression('Placement.Base.y',
                          'HeatingPlate.Placement.Base.y - Parameters.LidFlagReach')
    arm.setExpression('Height', 'Parameters.LidFlagThickness')
    arm.setExpression('Width', 'Parameters.LidFlagReach + 2 mm')
    arm.setExpression('Placement.Base.z',
                      'HeatingPlate.Placement.Base.z + HeatingPlate.Height - Parameters.LidFlagThickness')
    flag.setExpression('Width', 'Parameters.LidFlagWidth')
    flag.setExpression('Height', 'Parameters.LidFlagDrop')
    flag.setExpression('Placement.Base.z',
                       'LidFlagArm'+suffix+'.Placement.Base.z + Parameters.LidFlagThickness - Parameters.LidFlagDrop')
    board = doc.getObject('EndstopBoard'+suffix)
    board.setExpression('Placement.Base.x', 'LidFlagArm'+suffix+'.Placement.Base.x - 8.5 mm')
    board.setExpression('Placement.Base.y', 'LidFlag'+suffix+'.Placement.Base.y - 6 mm')
    board.setExpression('Placement.Base.z', 'LidFlag'+suffix+'.Placement.Base.z - 6 mm')
    for dx in (4, 12):
        jaw = doc.getObject('EndstopJaw'+suffix+str(dx))
        jaw.setExpression('Placement.Base.x', 'EndstopBoard'+suffix+'.Placement.Base.x + '+str(dx)+' mm')
        jaw.setExpression('Placement.Base.y', 'EndstopBoard'+suffix+'.Placement.Base.y + 3 mm')
        jaw.setExpression('Placement.Base.z', 'EndstopBoard'+suffix+'.Placement.Base.z + 1.6 mm')
    for prefix in ('EndstopShelf', 'EndstopMount'):
        obj = doc.getObject(prefix+suffix)
        obj.setExpression('Placement.Base.x', 'EndstopBoard'+suffix+'.Placement.Base.x')
    shelf = doc.getObject('EndstopShelf'+suffix)
    shelf.setExpression('Placement.Base.y', 'EndstopBoard'+suffix+'.Placement.Base.y')
    shelf.setExpression('Placement.Base.z', 'EndstopBoard'+suffix+'.Placement.Base.z - 2 mm')

inputs = [doc.getObject(n) for n in ('HeatingPlate', 'LidFlagArmClosed',
          'LidFlagClosed', 'LidFlagArmOpen', 'LidFlagOpen')]
fused = doc.getObject('HeatingPlateWithFlags') or doc.addObject('Part::MultiFuse', 'HeatingPlateWithFlags')
lid.addObject(fused)
fused.Label = 'Нагревательная пластина с двумя флажками — единое тело'
fused.Shapes = inputs
fused.Refine = True
if 'DesignNote' not in fused.PropertiesList:
    fused.addProperty('App::PropertyString', 'DesignNote', 'Черновик')
fused.DesignNote = ('Отростки пластины входят в щели неподвижных оптопар. '
                    'Оба датчика подтверждают опускание. Размеры опытные, '
                    'не согласованы с фактической щелью STLXY.')
for obj, state in [(o, False) for o in inputs]+[(fused, True)]:
    if 'DraftVisible' not in obj.PropertiesList:
        obj.addProperty('App::PropertyBool', 'DraftVisible', 'Appearance')
    obj.DraftVisible = state
    if App.GuiUp:
        obj.ViewObject.Visibility = state
if 'DraftColor' not in fused.PropertiesList:
    fused.addProperty('App::PropertyColor', 'DraftColor', 'Appearance')
    fused.addProperty('App::PropertyInteger', 'DraftTransparency', 'Appearance')
fused.DraftColor = (0.73, 0.78, 0.81)
fused.DraftTransparency = 0
if App.GuiUp:
    fused.ViewObject.ShapeColor = (0.73, 0.78, 0.81)
doc.recompute()
if not fused.Shape.isValid() or len(fused.Shape.Solids) != 1:
    raise RuntimeError('Plate and flags must form one valid solid')

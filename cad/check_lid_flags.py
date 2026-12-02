"""Check nominal flag engagement and sampled motion, restore current pose."""
import json
from pathlib import Path
import FreeCAD as App
import Part

doc = App.ActiveDocument
lid = doc.HeaterLid
saved = App.Placement(lid.Placement)
stroke = doc.Parameters.ActuatorExtension.Value
errors = []
engagement = []

def world(name):
    obj = doc.getObject(name)
    s = obj.Shape.copy()
    s.Placement = obj.getGlobalPlacement()
    return s

def overlaps(a, b):
    return a.BoundBox.intersect(b.BoundBox) and a.common(b).Volume > 1e-5

try:
    for angle in (0, 5, 15, 45, 95):
        pivot = App.Vector(0, 134, 23)
        r = App.Rotation(App.Vector(1, 0, 0), -angle)
        lid.Placement = App.Placement(pivot-r.multVec(pivot), r)
        doc.recompute()
        for suffix, x in [('Closed', 71), ('Open', 97)]:
            flag = world('LidFlag'+suffix)
            slot = Part.makeBox(5, 8, 9, App.Vector(x+7, -15, 13.6))
            volume = flag.common(slot).Volume
            if angle in (0, 95):
                engagement.append([suffix, angle, round(volume, 4)])
            if angle == 0 and volume <= 0:
                errors.append(['no_closed_engagement', suffix])
            if angle == 95 and volume > 1e-5:
                errors.append(['open_still_engaged', suffix])
            for part in ('LidFlag', 'LidFlagArm'):
                for fixed in ('EndstopBoard', 'EndstopJaw'+suffix+'4',
                              'EndstopJaw'+suffix+'12', 'EndstopShelf', 'EndstopMount'):
                    name = fixed if 'Jaw' in fixed else fixed+suffix
                    if overlaps(world(part+suffix), world(name)):
                        errors.append(['flag_collision', angle, part+suffix, name])
    for extension in (0, 25, 50, 75, 100):
        doc.Parameters.ActuatorExtension = extension
        doc.recompute()
        for moving in ('Roller', 'ForkFront', 'ForkRear', 'GuideSleeveFront'):
            for obj in doc.OpticalLimits.Group:
                if hasattr(obj, 'Shape') and overlaps(world(moving), world(obj.Name)):
                    errors.append(['carriage_collision', extension, moving, obj.Name])
finally:
    lid.Placement = saved
    doc.Parameters.ActuatorExtension = stroke
    doc.recompute()

result = {'engagement_mm3': engagement, 'errors': errors,
          'limits': 'Sampled angles and stroke positions; nominal sensor geometry only.'}
Path('/Users/pwnzrchk/Documents/ChatGPT/molo4nik/cad/lid-flags-validation.json').write_text(
    json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False))
if errors:
    raise RuntimeError('Flag validation failed')

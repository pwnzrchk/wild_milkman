"""Check five interlocking sheets without changing the open model."""
import json
from pathlib import Path
import FreeCAD as App
import Part

doc = App.ActiveDocument
names = ['BayBottomJointed','BayFront','BayRear','BayLeft','BayRight']
objects = [doc.getObject(n) for n in names]
errors = []
for obj in objects:
    if not obj.Shape.isValid() or len(obj.Shape.Solids) != 1:
        errors.append(['invalid_panel',obj.Name])
for i, a in enumerate(objects):
    for b in objects[i+1:]:
        volume = a.Shape.common(b.Shape).Volume
        if volume > 1e-5:
            errors.append(['panel_overlap',a.Name,b.Name,volume])
base_names = ['BayBottom','BayFront','BayRear','BayLeft','BayRight']
old_shapes = [doc.getObject(n).JointOriginalShape for n in base_names]
new_shapes = [o.Shape for o in objects]
old = old_shapes[0].multiFuse(old_shapes[1:]).removeSplitter()
new = new_shapes[0].multiFuse(new_shapes[1:]).removeSplitter()
missing = old.cut(new).Volume
added = new.cut(old).Volume
if missing > 1e-4 or added > 1e-4:
    errors.append(['shell_envelope_changed',missing,added])
b = new.BoundBox
result = {'outer_dimensions_mm':[b.XLength,b.YLength,b.ZLength],
          'inner_clear_dimensions_mm':[b.XLength-6,b.YLength-6,b.ZLength-3],
          'plywood_mm':3,
          'panel_solids':[len(o.Shape.Solids) for o in objects],
          'nominal_geometry_difference_mm3':{'missing':missing,'added':added},
          'errors':errors,
          'note':'Nominal mating geometry only. Laser kerf, plywood variation and physical assembly have not been validated.'}
Path('/Users/pwnzrchk/Documents/ChatGPT/molo4nik/cad/bay-joints-validation.json').write_text(
    json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False))
if errors:
    raise RuntimeError('Bay joint validation failed')

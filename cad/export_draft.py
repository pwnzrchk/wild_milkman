"""Export valid CAD solids; STL is a geometric mock-up, not a heater material."""
import csv
import json
from pathlib import Path
import FreeCAD as App
import Part
import Import
import Mesh
import MeshPart

doc = App.ActiveDocument
root = Path('/Users/pwnzrchk/Documents/ChatGPT/molo4nik/cad/exports')
root.mkdir(exist_ok=True)
lid = doc.getObject('HeatingPlateWithFlags')
if lid is None or not lid.Shape.isValid() or len(lid.Shape.Solids) != 1:
    raise RuntimeError('Need one valid solid for the plate with flags')

# Export the component in its closed local coordinates, then place it on Z=0.
solid = lid.Shape.copy()
bb = solid.BoundBox
solid.translate(App.Vector(-bb.XMin, -bb.YMin, -bb.ZMin))
step = root/'heating-plate-with-flags.step'
stl = root/'heating-plate-with-flags_MOCKUP.stl'
solid.exportStep(str(step))
mesh = MeshPart.meshFromShape(Shape=solid, LinearDeflection=0.05,
                              AngularDeflection=0.15, Relative=False)
mesh.write(str(stl))
mesh_check = Mesh.Mesh(str(stl))
if not mesh_check.isSolid() or mesh_check.hasNonManifolds() or mesh_check.countComponents() != 1:
    raise RuntimeError('STL must contain one closed manifold component')
round_trip = Part.read(str(step))
if not round_trip.isValid() or len(round_trip.Solids) != 1:
    raise RuntimeError('STEP round trip must contain one valid solid')
if abs(round_trip.Volume-solid.Volume) > 1e-4:
    raise RuntimeError('STEP volume changed on round trip')

# Explicit leaf selection excludes hidden Boolean inputs, sketches, and source layout.
parts = [o for o in doc.Objects
         if o.TypeId != 'App::Part' and hasattr(o, 'Shape') and not o.Shape.isNull()
         and len(o.Shape.Solids) and o.ViewObject.isVisible()]
invalid = [o.Name for o in parts if not o.Shape.isValid()]
if invalid:
    raise RuntimeError('Invalid assembly components: '+str(invalid))
assembly_path = root/'butter-spreader-assembly.step'
# Export from the common parent so nested placements (raised lid) survive.
Import.export([doc.DraftAssembly], str(assembly_path))
assembly_check = Part.read(str(assembly_path))
expected = sum(len(o.Shape.Solids) for o in parts)
if not assembly_check.isValid() or len(assembly_check.Solids) != expected:
    raise RuntimeError('Assembly STEP changed its component solid count')
world_shapes = []
for obj in parts:
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement()
    world_shapes.append(shape)
expected_shape = Part.makeCompound(world_shapes)
expected_bounds = expected_shape.BoundBox
actual_bounds = assembly_check.BoundBox
if any(abs(getattr(expected_bounds, n)-getattr(actual_bounds, n)) > 1e-4
       for n in ('XMin','XMax','YMin','YMax','ZMin','ZMax')):
    raise RuntimeError('STEP assembly component placement changed')
if abs(assembly_check.Volume-expected_shape.Volume) > 1e-3:
    raise RuntimeError('STEP assembly volume changed')

with (root/'dimensions-mm.csv').open('w') as f:
    writer = csv.writer(f)
    writer.writerow(['parameter', 'value_mm'])
    for name in ('LidLength','LidWidth','LidThickness','LidFlagThickness',
                 'LidFlagWidth','LidFlagDrop','LidFlagReach'):
        writer.writerow([name, getattr(doc.Parameters, name).Value])

report = {'plate_solid_count': len(round_trip.Solids),
          'plate_volume_mm3': round_trip.Volume,
          'plate_bounds_mm': [solid.BoundBox.XLength, solid.BoundBox.YLength, solid.BoundBox.ZLength],
          'stl_closed': mesh_check.isSolid(),
          'stl_non_manifold': mesh_check.hasNonManifolds(),
          'stl_components': mesh_check.countComponents(),
          'stl_facets': mesh_check.CountFacets,
          'stl_volume_mm3': abs(mesh_check.Volume),
          'assembly_solids': len(assembly_check.Solids),
          'assembly_parts': [o.Name for o in parts],
          'note': 'STEP retains solid geometry, not native FreeCAD feature history. STL numeric units are mm. Heater STL is for an unheated fit-check mock-up only.'}
(root/'export-validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({k:v for k,v in report.items() if k != 'assembly_parts'},ensure_ascii=False))

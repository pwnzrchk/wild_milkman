"""Geometry and pose checks in FreeCADCmd; no GUI or original-file changes."""
import json
from pathlib import Path
import FreeCAD as App
import Part

ROOT=Path(__file__).resolve().parents[2]
doc=App.openDocument(str(ROOT/'assembly/draft/assembly-draft.FCStd'))
invalid=[]
for obj in doc.Objects:
    if hasattr(obj,'Shape') and not obj.Shape.isNull() and not obj.Shape.isValid():
        invalid.append(obj.Name)

def world(name):
    obj=doc.getObject(name)
    result=obj.Shape.copy()
    result.Placement=obj.getGlobalPlacement()
    return result

def intersection(a,b):
    aa,bb=world(a),world(b)
    if not aa.BoundBox.intersect(bb.BoundBox):
        return 0.0
    return aa.common(bb).Volume

tray_names=['TrayBase','TrayFront','TrayRear','TrayEnd']
tray_overlaps=[]
for i,a in enumerate(tray_names):
    for b in tray_names[i+1:]:
        volume=intersection(a,b)
        if volume>1e-4:
            tray_overlaps.append([a,b,round(volume,5)])

moving=['Roller','ForkCrossbar','ForkFront','ForkRear','GuideSleeveFront',
        'GuideSleeveRear','SleeveLinkFront','SleeveLinkRear','FrontEye']
fixed=tray_names+['GuideSupportFront10','GuideSupportFront160',
                 'GuideSupportRear10','GuideSupportRear160','ServoBody',
                 'HingeBearing80','HingeBearing110','HeatingPlate','LidHingeArm']
collisions=[]
positions=[]
params=doc.getObject('Parameters')
pose_source=(ROOT/'scripts/assembly/pose_set_draft.py').read_text()
POSE='open'
exec(compile(pose_source,'pose_set_draft.py','exec'),globals())
for extension in (0,25,50,75,100):
    params.ActuatorExtension=extension
    doc.recompute()
    bb=world('Roller').BoundBox
    positions.append({'extension_mm':extension,'roller_x_mm':(bb.XMin+bb.XMax)/2})
    for a in moving:
        for b in fixed:
            volume=intersection(a,b)
            if volume>1e-4:
                collisions.append({'extension_mm':extension,'objects':[a,b],'volume_mm3':round(volume,5)})

POSE='heat'
exec(compile(pose_source,'pose_set_draft.py','exec'),globals())
heat_bb=world('HeatingPlate').BoundBox
butter_bb=world('Butter').BoundBox
contact_gap=heat_bb.ZMin-butter_bb.ZMax
POSE='pass'
exec(compile(pose_source,'pose_set_draft.py','exec'),globals())
pass_bb=world('Roller').BoundBox

electronics=['PSUEnvelope','ESPExpansion','BTSBoard','SSR','DCBoard']
electronics_overlaps=[]
for i,a in enumerate(electronics):
    for b in electronics[i+1:]:
        volume=intersection(a,b)
        if volume>1e-4:
            electronics_overlaps.append([a,b,round(volume,5)])

report={'objects':len(doc.Objects),'invalid_shapes':invalid,
        'original_tray_part_overlaps':tray_overlaps,
        'positions':positions,'selected_motion_collisions':collisions,
        'closed_lid_to_butter_gap_mm':round(contact_gap,6),
        'pass_roller_center_x_mm':round((pass_bb.XMin+pass_bb.XMax)/2,6),
        'electronics_envelope_overlaps':electronics_overlaps,
        'limits':'Selected nominal poses and modeled shapes only; not hardware, force, thermal or full continuous-sweep validation.'}
(ROOT/'assembly/draft/validation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
print(json.dumps(report,ensure_ascii=False))
POSE='open'
exec(compile(pose_source,'pose_set_draft.py','exec'),globals())
assert not invalid,'Invalid shapes'
assert not tray_overlaps,'Laser-cut tray overlaps'
assert not collisions,'Motion collisions'
assert not electronics_overlaps,'Electronics overlap'
assert abs(contact_gap)<1e-5,'Lid does not contact butter'
assert abs((pass_bb.XMin+pass_bb.XMax)/2-25)<1e-5,'Wrong stroke placement'
print('DRAFT_CHECKS_PASS')

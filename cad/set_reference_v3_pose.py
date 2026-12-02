"""Convenient poses for the updated full reference. Run inside FreeCAD."""
from pathlib import Path
import runpy
import FreeCAD as App
import FreeCADGui as Gui


def set_reference_pose(pose='park'):
    poses={'park':(0,95),'heat':(0,0),'pass':(100,95)}
    if pose not in poses:raise ValueError('Use park, heat or pass')
    doc=App.ActiveDocument
    if doc is None or doc.getObject('RollerMechanismV3') is None:
        raise RuntimeError('Open butter-spreader-reference-v3.FCStd first')
    helper=runpy.run_path(str(Path(__file__).resolve().parent/'update_reference_v3.py'),
                         run_name='_reference_pose_helpers')
    helper['set_pose'](doc,*poses[pose])
    Gui.activeDocument().activeView().fitAll()
    return pose

"""FreeCAD macro helper: set POSE to 'open', 'heat', or 'pass'."""
import FreeCAD as App
POSE = globals().get('POSE', 'open')
doc = App.ActiveDocument
params = doc.getObject('Parameters')
if params is None:
    raise RuntimeError('Open butter-spreader-draft.FCStd first')
angle, extension = {'open':(95,0),'heat':(0,0),'pass':(95,100)}[POSE]
params.ActuatorExtension = extension
params.LidAngle = angle
pivot = App.Vector(0,134,23)
rotation = App.Rotation(App.Vector(1,0,0),-angle)
doc.getObject('HeaterLid').Placement = App.Placement(pivot-rotation.multVec(pivot),rotation)
doc.recompute()
if App.GuiUp:
    import FreeCADGui as Gui
    Gui.activeDocument().activeView().fitAll()
print('POSE',POSE,'LID',angle,'STROKE',extension)

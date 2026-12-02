"""Restore draft visibility and colors in an already open GUI document."""
import FreeCAD as App
import FreeCADGui as Gui

doc = App.ActiveDocument
if doc is None or doc.getObject('DraftAssembly') is None:
    raise RuntimeError('Open butter-spreader-draft.FCStd first')

# Headless saves have no GuiDocument.xml. Show the assembly hierarchy first,
# then hide origins, construction sketches and the retained source geometry.
for obj in doc.Objects:
    if obj.TypeId == 'App::Part':
        obj.ViewObject.Visibility = True
    if hasattr(obj, 'Shape') and not obj.Shape.isNull():
        obj.ViewObject.Visibility = True
    if 'DraftColor' in obj.PropertiesList:
        obj.ViewObject.ShapeColor = tuple(obj.DraftColor)[:3]
        obj.ViewObject.LineColor = (0.18, 0.20, 0.22)
        obj.ViewObject.Transparency = obj.DraftTransparency

for obj in doc.Objects:
    if obj.TypeId in ('App::Origin', 'App::Line', 'App::Plane'):
        obj.ViewObject.Visibility = False
    if 'DraftVisible' in obj.PropertiesList:
        obj.ViewObject.Visibility = obj.DraftVisible

Gui.Selection.clearSelection()
Gui.activeDocument().activeView().viewAxonometric()
Gui.activeDocument().activeView().fitAll()
Gui.activeDocument().activeView().redraw()
print('Draft appearance applied')

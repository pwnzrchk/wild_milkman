"""Export only the five final plywood panels; never export their feature history.

Run inside FreeCAD. The DXF stage is enclosure_export_dxf.py, using ezdxf.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import re
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Import

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'enclosure/laser-ready'
SOURCE=ROOT/'enclosure/fit-flush/enclosure-flat.FCStd'
SPECS=[('Bottom','BasePanel','panel-bottom','Основание'),
       ('Front','FrontWall','panel-front','Передняя стенка'),
       ('Rear','RearWall','panel-rear','Задняя стенка'),
       ('Left','LeftEnd','panel-left','Левый торец'),
       ('Right','RightEnd','panel-right','Правый торец')]


def helpers():
    spec=importlib.util.spec_from_file_location('_final_panel_contours',ROOT/'scripts/enclosure/enclosure_prepare_draft.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def step_encode(path,labels):
    text=path.read_text(encoding='utf-8')
    names=iter(labels)
    def solid_name(match):return match[1]+"'"+next(names)+"'"
    text=re.sub(r"(MANIFOLD_SOLID_BREP\s*\(\s*)'(?:[^']|'')*'",solid_name,text)
    text=text.replace("PRODUCT('CleanLowerEnclosure','CleanLowerEnclosure'",
                      "PRODUCT('Нижний корпус','Нижний корпус'")
    def string_encode(match):
        return re.sub(r'[^\x00-\x7f]+',lambda m:'\\X2\\'+m[0].encode('utf-16-be').hex().upper()+'\\X0\\',match[0])
    text=re.sub(r"'(?:[^']|'')*'",string_encode,text)
    text.encode('ascii')
    path.write_text(text,encoding='ascii')
    if text.count('MANIFOLD_SOLID_BREP(')!=len(labels):raise RuntimeError('Unexpected STEP solid count')
    if 'GEOMETRIC_CURVE_SET(' in text:raise RuntimeError('Sketches entered STEP export')
    return dict(solids=len(labels),free_sketch_curve_sets=0,unicode_encoding='STEP X2 UTF-16BE',
                file_schema=re.search(r'FILE_SCHEMA\(\((.*?)\)\)',text,re.S)[1],
                product_records=text.count('= PRODUCT('))


def hole_prisms(panel):
    ox,oy=panel['offset_mm']
    for contour in panel['contours']:
        if contour['role']!='inner':continue
        points=[App.Vector(x+ox,y+oy,0) for x,y in contour['points']]
        face=Part.Face(Part.makePolygon(points+[points[0]]))
        yield face.extrude(App.Vector(0,0,3))


def main():
    OUT.mkdir(exist_ok=True);(OUT/'panels').mkdir(exist_ok=True)
    original_hash=hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    with tempfile.NamedTemporaryFile(prefix='enclosure-final-source-',suffix='.FCStd',delete=False) as tmp:
        temporary=Path(tmp.name)
    shutil.copy2(SOURCE,temporary)
    source=App.openDocument(str(temporary),hidden=True)
    old=App.listDocuments().get('CleanLowerEnclosure')
    if old:App.closeDocument(old.Name)
    clean=App.newDocument('CleanLowerEnclosure')
    clean.Label='Нижний корпус — пять готовых панелей, без групп'
    C=helpers();panels=[];objects=[];probes=[]
    try:
        for source_name,name,stem,label in SPECS:
            body=source.getObject(source_name)
            shape=body.Shape.copy()
            if not shape.isValid() or len(shape.Solids)!=1:raise RuntimeError('Invalid final panel '+source_name)
            bounds=shape.BoundBox
            if abs(bounds.ZMin)>1e-7 or abs(bounds.ZMax-3)>1e-7:raise RuntimeError('Not a flat 3-mm panel')
            contours=C.face_contours(shape,(0,1))
            expected=sum(C.area(c['points']) for c in contours)*3
            if abs(shape.Volume-expected)>1e-4:raise RuntimeError('Contours disagree with final solid')
            panel=dict(name=name,source=source_name,stem=stem,label=label,
                offset_mm=[bounds.XMin,bounds.YMin],dimensions_mm=[bounds.XLength,bounds.YLength],
                contours=contours,volume_mm3=shape.Volume)
            for index,prism in enumerate(hole_prisms(panel)):
                overlap=shape.common(prism).Volume
                if overlap>1e-5:raise RuntimeError('Sketch rectangle is not an actual cut: '+source_name)
                probes.append(dict(panel=name,hole=index,tool_volume_mm3=prism.Volume,source_material_in_hole_mm3=overlap))
            obj=clean.addObject('Part::Feature',name);obj.Label=label;obj.Shape=shape
            obj.ViewObject.ShapeColor=(.81,.65,.44);obj.ViewObject.LineColor=(.12,.12,.12)
            panels.append(panel);objects.append(obj)
        clean.recompute()
        target=OUT/'enclosure-lower.FCStd';clean.saveAs(str(target))
        preferences=App.ParamGet('User parameter:BaseApp/Preferences/Mod/Part/STEP')
        scheme=preferences.GetString('Scheme','AP203')
        try:
            preferences.SetString('Scheme','AP203')
            combined=OUT/'enclosure-lower.step'
            Import.export(objects,str(combined))
            step_check=step_encode(combined,[p['label'] for p in panels])
            for obj,panel in zip(objects,panels):
                shape=obj.Shape.copy();b=shape.BoundBox
                shape.translate(App.Vector(-b.XMin,-b.YMin,-b.ZMin))
                single=App.newDocument('SinglePanelExport')
                try:
                    part=single.addObject('Part::Feature',panel['name']);part.Label=panel['label'];part.Shape=shape
                    path=OUT/'panels'/(panel['stem']+'.step')
                    Import.export([part],str(path));step_encode(path,[panel['label']])
                    reread=Part.read(str(path))
                    if not reread.isValid() or len(reread.Solids)!=1 or abs(reread.Volume-shape.Volume)>1e-4:
                        raise RuntimeError('Single STEP round-trip failed: '+panel['name'])
                finally:App.closeDocument(single.Name)
        finally:preferences.SetString('Scheme',scheme)
        back=Part.read(str(combined))
        if not back.isValid() or len(back.Solids)!=5:raise RuntimeError('Combined STEP must have only five valid solids')
        volume_error=abs(back.Volume-sum(p['volume_mm3'] for p in panels))
        if volume_error>1e-4:raise RuntimeError('STEP volume mismatch')
        for panel in panels:
            for prism in hole_prisms(panel):
                if back.common(prism).Volume>1e-5:raise RuntimeError('STEP filled a through-hole')
        readback=App.newDocument('StepNamesReadback')
        try:
            Import.insert(str(combined),readback.Name)
            labels=[o.Label for o in readback.Objects]
            for panel in panels:
                if panel['label'] not in labels:raise RuntimeError('Cyrillic STEP label lost: '+panel['label'])
            name_check=dict(expected=[p['label'] for p in panels],imported_labels=labels)
        finally:App.closeDocument(readback.Name)
        result=dict(source_file=str(SOURCE),source_sha256=original_hash,final_solids=5,
            source_final_tips={s:source.getObject(s).Tip.Name for s,_,_,_ in SPECS},
            all_panels_xy=True,thickness_mm=3,groups_in_clean_freecad=0,
            through_hole_probes=len(probes),hole_checks=probes,step=step_check,
            step_volume_error_mm3=volume_error,step_name_roundtrip=name_check,
            coreldraw_import_tested=False,solidworks_import_tested=False,physical_fit_tested=False)
        (OUT/'panels.json').write_text(json.dumps(panels,ensure_ascii=False,indent=2))
        (OUT/'cad-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
        App.setActiveDocument(clean.Name);Gui.activeDocument().activeView().viewTop();Gui.activeDocument().activeView().fitAll()
        clean.save()
        if hashlib.sha256(SOURCE.read_bytes()).hexdigest()!=original_hash:raise RuntimeError('Native source was modified')
        print(json.dumps(dict(folder=str(OUT),solids=5,hole_probes=len(probes),step=step_check,
                             cyrillic_names_verified=True),ensure_ascii=False))
    finally:
        App.closeDocument(source.Name);temporary.unlink(missing_ok=True)
    return clean


if __name__=='__main__':main()

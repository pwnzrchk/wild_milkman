"""Create five native KOMPAS parts on Windows; never import a STEP or FreeCAD body.

COM execution requires Windows, KOMPAS-3D v22+ and pywin32. The --dry-run mode
only writes the geometric operation plan and does not claim native validation.
API references are listed in README.md and kompas_constraints.py.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
DEFAULTS = dict(length=360., width=150., height=65., thickness=3.,
                long_segments=19, short_segments=9, corner_segments=7,
                cut_margin=1., vent_width=5., vent_height=15.,
                vent_first_x=35., vent_bottom=17., vent_pitch=12., vent_count=16)


def operation_plan(p):
    """Closed, disjoint rectangular profiles for genuine Sketch/Extrusion operations."""
    p = dict(DEFAULTS, **p)
    L, W, H, t = (float(p[k]) for k in ('length','width','height','thickness'))
    margin = float(p['cut_margin'])
    for key in ('length','width','height','thickness','cut_margin','vent_width',
                'vent_height','vent_first_x','vent_bottom','vent_pitch'):
        if not math.isfinite(float(p[key])) or float(p[key]) <= 0:
            raise ValueError('Positive finite dimension required: '+key)
    if L <= 4*t or W <= 4*t or H <= 2*t:
        raise ValueError('Enclosure is too small for these joints')
    for key in ('long_segments','short_segments','corner_segments'):
        n = p[key]
        if not isinstance(n,int) or n < 3 or n % 2 != 1:
            raise ValueError('Odd integer >= 3 required: '+key)
    count = p['vent_count']
    if not isinstance(count,int) or count < 1:
        raise ValueError('Positive integer required: vent_count')
    if p['vent_first_x']+(count-1)*p['vent_pitch']+p['vent_width'] >= L-t:
        raise ValueError('Ventilation exceeds panel width')
    if p['vent_bottom'] <= t or p['vent_bottom']+p['vent_height'] >= H:
        raise ValueError('Ventilation exceeds panel height')
    if p['vent_pitch'] <= p['vent_width']:
        raise ValueError('Ventilation rectangles overlap')
    pl=(L-2*t)/p['long_segments']; pw=(W-2*t)/p['short_segments']
    q=(H-t)/p['corner_segments']
    parts=[]
    for name in ('Bottom','Front','Rear','Left','Right'):
        short=name in ('Left','Right')
        size=[W,H] if short else [L,W if name=='Bottom' else H]
        stages=[dict(name='01 Заготовка',kind='pad',rectangles=[[0.,0.,*size]],depth=t)]
        if name=='Bottom':
            cuts=[[t+i*pl,y,pl,t+margin]
                  for i in range(0,p['long_segments'],2) for y in (-margin,W-t)]
            stages.append(dict(name='02 Пазы длинных стенок',kind='pocket',rectangles=cuts))
            cuts=[]
            for i in range(0,p['short_segments'],2):
                y=-margin if i==0 else t+i*pw
                h=t+pw+margin if i in (0,p['short_segments']-1) else pw
                cuts.extend([[x,y,t+margin,h] for x in (-margin,L-t)])
            stages.append(dict(name='03 Пазы торцевых стенок',kind='pocket',rectangles=cuts))
        else:
            n=p['short_segments'] if short else p['long_segments']
            pitch=pw if short else pl
            cuts=[[t+i*pitch,-margin,pitch,t+margin] for i in range(1,n,2)]
            if not short:
                cuts += [[-margin,-margin,t+margin,t+margin],
                         [L-t,-margin,t+margin,t+margin]]
            stages.append(dict(name='02 Нижние пазы и шипы',kind='pocket',rectangles=cuts))
            cuts=[[x,t+i*q,t+margin,q+(margin if i==p['corner_segments']-1 else 0)]
                  for i in range(1 if short else 0,p['corner_segments'],2)
                  for x in (-margin,size[0]-t)]
            stages.append(dict(name='03 Угловые пазы',kind='pocket',rectangles=cuts))
            if not short:
                cuts=[[p['vent_first_x']+i*p['vent_pitch'],p['vent_bottom'],
                       p['vent_width'],p['vent_height']] for i in range(count)]
                stages.append(dict(name='04 Вентиляционные прорези',kind='pocket',rectangles=cuts))
        parts.append(dict(name=name,size_mm=size,stages=stages))
    return dict(parameters=p,units='mm',parts=parts,
                native_execution='NOT_RUN',native_parts_generated=False)


class Kompas:
    """Type libraries are resolved from the local KOMPAS installation, not enum guesses."""
    LIBRARIES={
        'constants2d':'{75C9F5D0-B5B8-4526-8681-9903C567D2ED}',
        'constants3d':'{2CAF168C-7961-4B90-9DA2-701419BEEFE3}',
        'api5':'{0422828C-F174-495E-AC5D-D31014DBBE87}',
        'api7':'{69AC2981-37C0-4379-84FD-5DD2F3C0A520}',
    }

    def __init__(self):
        if os.name != 'nt':
            raise RuntimeError('Native .m3d creation requires KOMPAS on Windows. Use --dry-run for the operation plan.')
        try:
            import pythoncom
            from win32com.client import Dispatch, GetActiveObject, gencache
        except ImportError as exc:
            raise RuntimeError('Install Python 3 and pywin32 on Windows first: py -3 -m pip install pywin32') from exc
        pythoncom.CoInitialize()
        self.libs={name:gencache.EnsureModule(guid,0,1,0) for name,guid in self.LIBRARIES.items()}
        try:
            raw=GetActiveObject('KOMPAS.Application.5')
        except pythoncom.com_error:
            raw=Dispatch('KOMPAS.Application.5')
        self.app=self.as5('KompasObject',raw)
        self.app.Visible=True
        self.app7=self.as7('IApplication',self.app.ksGetApplication7())
        self.environment=dict(application=str(self.app7.ApplicationName),
                              build=str(self.app7.BuildNumber),platform=sys.platform,
                              python=sys.version)

    def c(self,name):
        for key in ('constants2d','constants3d'):
            if hasattr(self.libs[key].constants,name):
                return getattr(self.libs[key].constants,name)
        raise RuntimeError('Installed KOMPAS type library has no '+name)

    def as5(self,name,obj):
        return self._interface(self.libs['api5'],name,obj)

    def as7(self,name,obj):
        return self._interface(self.libs['api7'],name,obj)

    @staticmethod
    def _interface(module,name,obj):
        import pythoncom
        wrapper=getattr(module,name)
        ole=getattr(obj,'_oleobj_',obj)
        # TransferReference returns IUnknown. Query the requested dual interface,
        # rather than invoking its DISPIDs on an unrelated default interface.
        return wrapper(ole.QueryInterface(wrapper.CLSID,pythoncom.IID_IDispatch))


def require(ok,description):
    if not ok:
        raise RuntimeError('KOMPAS operation failed: '+description)


def create_part(api,part_plan,output,opened_documents=None):
    from kompas_constraints import add_rectangle,get_sketch_state
    doc=api.as5('ksDocument3D',api.app.Document3D())
    require(doc.Create(False,True),'Create native part')
    if opened_documents is not None:
        opened_documents.append(doc)
    part=api.as5('ksPart',doc.GetPart(api.c('pTop_Part')))
    part.name=part_plan['name']
    xy=part.GetDefaultEntity(api.c('o3d_planeXOY'))
    sketches=[]
    sketch_entities=[]
    operations=[]
    try:
        for stage_index,stage in enumerate(part_plan['stages'],1):
            print(part_plan['name']+': '+stage['name'],flush=True)
            sketch=api.as5('ksEntity',part.NewEntity(api.c('o3d_sketch')))
            sketch.name=stage['name']+' — эскиз'
            definition=api.as5('ksSketchDefinition',sketch.GetDefinition())
            require(definition.SetPlane(xy),'Sketch.SetPlane(XY)')
            require(sketch.Create(),'Sketch.Create')
            drawing=api.as5('ksDocument2D',definition.BeginEdit())
            rectangle_reports=[]
            try:
                for index,rect in enumerate(stage['rectangles'],1):
                    rectangle_reports.append(add_rectangle(api,drawing,rect,'S'+str(stage_index)+'R'+str(index)))
            finally:
                require(definition.EndEdit(),'Sketch.EndEdit')
            state=get_sketch_state(api,sketch)
            if not state['fully_constrained']:
                raise RuntimeError('Sketch '+sketch.name+' is not fully constrained: '+str(state))
            sketches.append(dict(name=sketch.name,state=state,rectangles=rectangle_reports))
            sketch_entities.append(sketch)
            additive=stage['kind']=='pad'
            feature=api.as5('ksEntity',part.NewEntity(api.c('o3d_baseExtrusion' if additive else 'o3d_cutExtrusion')))
            feature.name=stage['name']+(' — выдавливание '+str(stage['depth'])+' мм' if additive else ' — вырезать насквозь')
            feature_def=api.as5('ksBaseExtrusionDefinition' if additive else 'ksCutExtrusionDefinition',feature.GetDefinition())
            require(feature_def.SetSketch(sketch),'Extrusion.SetSketch')
            if additive:
                feature_def.directionType=api.c('dtNormal')
                require(feature_def.SetSideParam(True,api.c('etBlind'),stage['depth'],0.,False),'Pad depth')
            else:
                feature_def.cut=True
                feature_def.directionType=api.c('dtBoth')
                require(feature_def.SetSideParam(True,api.c('etThroughAll'),0.,0.,False),'Pocket forward')
                require(feature_def.SetSideParam(False,api.c('etThroughAll'),0.,0.,False),'Pocket reverse')
            require(feature.Create(),'Extrusion.Create')
            operations.append(dict(name=feature.name,kind=stage['kind']))
        # Recheck after ALL operations, rather than trusting the initial sketch status.
        for stage_report,entity in zip(sketches,sketch_entities):
            state=get_sketch_state(api,entity)
            stage_report['state_after_operations']=state
            if not state['fully_constrained']:
                raise RuntimeError('Sketch became underconstrained after operations: '+stage_report['name'])
            entity.hidden=True
        # Construction sketches remain editable in the feature tree. Hide them
        # in the 3D view so the finished panel is immediately visible.
        require(doc.SetActive(),'Activate new part')
        require(doc.ZoomPrevNextOrAll(2),'Fit finished panel in view')
        destination=output/(part_plan['name']+'.m3d')
        require(doc.SaveAs(str(destination)),'SaveAs(.m3d)')
        require(destination.is_file() and destination.stat().st_size>0,'Native file exists')
        return dict(name=part_plan['name'],file=destination.name,sketches=sketches,
                    operations=operations,native_file_created=True,
                    all_sketches_fully_constrained=all(s['state']['fully_constrained'] for s in sketches))
    except Exception:
        # Keep the NEW document open for diagnosis; never close or overwrite user documents.
        try:
            doc.SaveAs(str(output/('DIAGNOSTIC_'+part_plan['name']+'.m3d')))
        except Exception:
            pass
        raise


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run',action='store_true',help='Write the geometric plan only; no native creation')
    parser.add_argument('--parameters',type=Path,default=HERE/'dimensions.json')
    parser.add_argument('--output',type=Path,help='New empty directory for generated native parts')
    args=parser.parse_args(argv)
    plan=operation_plan(json.loads(args.parameters.read_text(encoding='utf-8')))
    if args.dry_run:
        target=HERE/'native-operation-plan.json'
        target.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
        print('Operation plan only; KOMPAS was NOT run: '+str(target))
        return 0
    output=args.output or HERE/'output'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    if output.exists():
        raise RuntimeError('Choose a NEW output directory; existing files are never overwritten')
    output.mkdir(parents=True)
    report=dict(status='INCOMPLETE',native_execution='STARTING',parts=[],
                units='mm',parameters=plan['parameters'])
    destination=output/'build-report.json'
    try:
        api=Kompas()
        report['environment']=api.environment
        report['native_execution']='RUNNING'
        opened_documents=[]
        for part_plan in plan['parts']:
            report['parts'].append(create_part(api,part_plan,output,opened_documents))
            destination.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        if opened_documents:
            require(opened_documents[0].SetActive(),'Show finished Bottom part')
            require(opened_documents[0].ZoomPrevNextOrAll(2),'Fit finished Bottom part')
        report.update(status='SUCCESS',native_execution='COMPLETED',
                      native_parts_generated=5,all_sketches_fully_constrained=True)
        print('Created five native .m3d parts with checked sketches: '+str(output))
        return 0
    except Exception as exc:
        report.update(status='FAILED',error=str(exc),traceback=traceback.format_exc(),
                      native_parts_generated=len(report['parts']))
        print('Build was NOT completed. Send build-report.json for diagnosis: '+str(destination),file=sys.stderr)
        traceback.print_exc()
        return 1
    finally:
        destination.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    raise SystemExit(main())

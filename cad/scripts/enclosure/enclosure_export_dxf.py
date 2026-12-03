"""Standards-complete, ungrouped DXF export and independent GEOS verification.

Dependencies: ezdxf and shapely. Run with --deps to use an isolated directory.
The writer is shared with the native FreeCAD builders when ezdxf is available.
"""
from pathlib import Path
from collections import Counter
import argparse
import importlib
import itertools
import json
import math
import os
import sys

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'enclosure/laser-ready'


def activate_deps(directory=None):
    directory=directory or os.environ.get('CAD_DXF_DEPS')
    if directory:sys.path.insert(0,str(directory))
    importlib.import_module('ezdxf')


def clean_points(points):
    result=[]
    for x,y in points:
        p=(round(float(x),9),round(float(y),9))
        if not result or p!=result[-1]:result.append(p)
    if result[0]==result[-1]:result.pop()
    while True:
        filtered=[]
        for i,b in enumerate(result):
            a=result[i-1];c=result[(i+1)%len(result)]
            cross=(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
            if abs(cross)<1e-10 and (b[0]-a[0])*(c[0]-b[0])+(b[1]-a[1])*(c[1]-b[1])>=0:continue
            filtered.append(b)
        if len(filtered)==len(result):return result
        result=filtered


def positioned(panel):
    ox,oy=panel['offset_mm']
    for contour in panel['contours']:
        yield contour['role'],clean_points([(x+ox,y+oy) for x,y in contour['points']])


def write_dxf(path,panels):
    import ezdxf
    drawing=ezdxf.new('R2000',setup=False,units=4)
    drawing.header['$MEASUREMENT']=1
    drawing.header['$INSBASE']=(0,0,0)
    drawing.header['$LUNITS']=2;drawing.header['$LUPREC']=6
    drawing.layers.get('0').dxf.color=7
    layout=drawing.modelspace()
    all_points=[]
    for wanted in ['inner','outer']:
        for panel in panels:
            for role,points in positioned(panel):
                if role!=wanted:continue
                layout.add_lwpolyline(points,format='xy',close=True,
                    dxfattribs={'layer':'0','color':7,'lineweight':0,'const_width':0})
                all_points.extend(points)
    bounds=[min(x for x,y in all_points),min(y for x,y in all_points),
            max(x for x,y in all_points),max(y for x,y in all_points)]
    drawing.header['$EXTMIN']=(bounds[0],bounds[1],0)
    drawing.header['$EXTMAX']=(bounds[2],bounds[3],0)
    drawing.set_modelspace_vport(height=(bounds[3]-bounds[1])*1.1,
        center=((bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2))
    audit=drawing.audit()
    if audit.errors or audit.fixes:raise RuntimeError('Writer produced invalid DXF')
    drawing.saveas(str(path))


def canonical(points):
    points=[(round(x,7),round(y,7)) for x,y in points]
    variants=[]
    for sequence in [points,list(reversed(points))]:
        i=min(range(len(sequence)),key=sequence.__getitem__)
        variants.append(tuple(sequence[i:]+sequence[:i]))
    return min(variants)


def verify(path,panels):
    import ezdxf
    from shapely.geometry import LinearRing,Polygon
    from shapely.validation import explain_validity
    drawing=ezdxf.readfile(str(path));audit=drawing.audit()
    if audit.errors or audit.fixes:raise RuntimeError('Saved DXF requires repairs: '+str(path))
    entities=list(drawing.modelspace())
    if any(e.dxftype()!='LWPOLYLINE' for e in entities):raise RuntimeError('Unexpected drawing entities')
    if len(drawing.groups):raise RuntimeError('DXF contains groups')
    blocks=[b.name for b in drawing.blocks if not b.name.startswith('*')]
    if blocks:raise RuntimeError('DXF contains user blocks')
    expected=[];records=[]
    for panel in panels:
        for role,points in positioned(panel):expected.append((panel['label'],role,points))
    reference={canonical(points):(name,role) for name,role,points in expected}
    if len(reference)!=len(expected):raise RuntimeError('Duplicate source contour')
    rings=[]
    for entity in entities:
        if not entity.closed or entity.dxf.layer!='0' or not entity.dxf.handle or not entity.dxf.owner:
            raise RuntimeError('Open contour, wrong layer, or missing owner/handle')
        points=[(float(x),float(y)) for x,y in entity.get_points('xy')]
        if len(points)<3 or any(math.dist(a,b)<1e-8 for a,b in zip(points,points[1:]+points[:1])):
            raise RuntimeError('Degenerate contour')
        ring=LinearRing(points)
        if not ring.is_simple or not ring.is_valid:raise RuntimeError('Invalid boundary: '+explain_validity(ring))
        key=canonical(points)
        if key not in reference:raise RuntimeError('DXF contour differs from source CAD')
        label,role=reference[key]
        records.append(dict(label=label,role=role,points=points));rings.append(ring)
    if Counter(canonical(r['points']) for r in records)!=Counter(canonical(p) for _,_,p in expected):
        raise RuntimeError('Duplicated or missing final boundaries')
    for i,j in itertools.combinations(range(len(rings)),2):
        intersection=rings[i].intersection(rings[j])
        if not intersection.is_empty:raise RuntimeError('Boundaries intersect or overlap: '+str((i,j)))
    area_checks=[]
    for panel in panels:
        contours=[r for r in records if r['label']==panel['label']]
        outer=next(r['points'] for r in contours if r['role']=='outer')
        holes=[r['points'] for r in contours if r['role']=='inner']
        polygon=Polygon(outer,holes)
        if not polygon.is_valid:raise RuntimeError(explain_validity(polygon))
        error=abs(polygon.area*3-panel['volume_mm3'])
        if error>1e-4:raise RuntimeError('DXF and final CAD volume differ')
        area_checks.append(dict(panel=panel['label'],holes=len(holes),area_mm2=polygon.area,
                               equivalent_volume_error_mm3=error))
    check=dict(file=path.name,units_mm=drawing.units==4,closed_polylines=len(records),
        edges=sum(len(r['points']) for r in records),groups=0,user_blocks=0,insert_entities=0,
        layers=['0'],audit_errors=0,audit_repairs=0,intersection_pairs=0,
        self_intersections=0,duplicate_contours=0,area_checks=area_checks)
    return check,records


def svg(path,records):
    points=[p for r in records for p in r['points']]
    xmin=min(x for x,y in points);xmax=max(x for x,y in points)
    ymin=min(y for x,y in points);ymax=max(y for x,y in points)
    rows=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{xmax-xmin:.9f}mm" height="{ymax-ymin:.9f}mm" viewBox="0 0 {xmax-xmin:.9f} {ymax-ymin:.9f}">']
    # SVG supports a compound curve: one selectable part with all its holes,
    # without group containers or blocks. Titles are metadata, not cut text.
    for label in dict.fromkeys(r['label'] for r in records):
        commands=[]
        for record in records:
            if record['label']!=label:continue
            commands.append('M '+' L '.join(f'{x-xmin:.9f},{ymax-y:.9f}' for x,y in record['points'])+' Z')
        rows.append(f'<path id="{label.replace(" ","_")}" d="{" ".join(commands)}" fill="none" stroke="#000000" stroke-width="0.05"><title>{label}</title></path>')
    rows.append('</svg>');path.write_text('\n'.join(rows),encoding='utf-8')


def main():
    panels=json.loads((OUT/'panels.json').read_text())
    checks=[]
    path=OUT/'enclosure-cut.dxf';write_dxf(path,panels)
    check,records=verify(path,panels);checks.append(check)
    svg(OUT/'enclosure-cut.svg',records)
    for panel in panels:
        local=dict(panel,offset_mm=[0,0])
        path=OUT/'panels'/(panel['stem']+'.dxf');write_dxf(path,[local])
        check,_=verify(path,[local]);checks.append(check)
    (OUT/'dxf-validation.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
    (OUT/'preview-data.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
    import ezdxf,shapely
    print(json.dumps(dict(files=6,combined=checks[0],ezdxf=ezdxf.__version__,shapely=shapely.__version__),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--deps');parser.add_argument('--write-only')
    args=parser.parse_args();activate_deps(args.deps)
    if args.write_only:write_dxf(Path(args.write_only),json.load(sys.stdin))
    else:main()

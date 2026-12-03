"""Build an independent, printable roller mechanism prototype in FreeCAD.

No source documents are modified. The JSON parameters reproduce the geometry;
finished parts are native solids, plus individual STEP and watertight STL files.
"""
import hashlib
import json
import math
from pathlib import Path

import FreeCAD as App
import Part
import Mesh
import MeshPart

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'roller/mechanism-rails'
PART_FILENAMES = {
    'Axle': 'axle-roller',
    'AxleCap': 'cap-axle',
    'CarriageFork': 'fork-carriage',
    'Rail': 'rail-guide',
    'RailStop': 'stop-rail',
    'Roller': 'roller-smooth',
    'SensorClamp': 'clamp-sensor',
    'SensorShelf': 'shelf-sensor',
    'SensorStand': 'stand-sensor',
    'SupportFront': 'support-front',
    'SupportRear': 'support-rear',
}
V = App.Vector

DEFAULTS = dict(RailLength=190, RailSpacing=132, RailFrontY=-6, RailBaseHeight=30,
                Travel=100, StartCenter=36.5, SlidingClearance=0.35,
                RollerDiameter=20, RollerLength=100, RollerAxisHeight=25,
                AxleDiameter=4, RollerBoreDiameter=4.7, ForkBoreDiameter=4.5,
                SupportLength=24, SupportHeight=30, WallHeight=13,
                PlywoodThickness=3, WallClearance=0.3, UpperWidth=115,
                UpperLength=348, ActuatorPinBore=6.5, PCBThickness=1.6,
                SensorShelfHeight=9)


def box(x,y,z,l,w,h):
    return Part.makeBox(l,w,h,V(x,y,z))


def cyl(r,h,p,axis=(0,0,1)):
    return Part.makeCylinder(r,h,V(*p),V(*axis))


def prism(points, vector):
    points = [V(*p) for p in points]
    return Part.Face(Part.makePolygon(points+[points[0]])).extrude(V(*vector))


def joined(items):
    return items[0].multiFuse(items[1:]).removeSplitter()


def cut(shape, tools):
    return shape.cut(Part.makeCompound(tools)).removeSplitter()


def slot_xy(x1,y1,x2,y2,r,z,h):
    parts=[cyl(r,h,(x1,y1,z)),cyl(r,h,(x2,y2,z))]
    if abs(y1-y2)<1e-8:
        parts.append(box(min(x1,x2),y1-r,z,abs(x2-x1),2*r,h))
    else:
        parts.append(box(x1-r,min(y1,y2),z,2*r,abs(y2-y1),h))
    return joined(parts)


def shape_at(shape, xyz=(0,0,0), rotation=None):
    s=shape.copy()
    s.Placement=App.Placement(V(*xyz),rotation or App.Rotation()).multiply(s.Placement)
    return s


def print_shape(shape, rotation=None):
    s=shape_at(shape,rotation=rotation)
    b=s.BoundBox
    s.translate(V(-b.XMin,-b.YMin,-b.ZMin))
    return s


def make_parts(p):
    length=p['RailLength']; front=p['RailFrontY']; rear=front+p['RailSpacing']; c=p['SlidingClearance']
    h=p['RailBaseHeight']; axis=p['RollerAxisHeight']
    head=[(-8,0),(8,0),(8,3),(4,3),(6,7),(-6,7),(-4,3),(-8,3)]
    rail=joined([prism([(0,y,z) for y,z in head],(length,0,0)),
                 box(0,-8,0,24,16,12)])
    tools=[]
    for x,z in [(12,9),(length-12,4)]:
        tools += [cyl(1.7,16,(x,0,-1)),cyl(3.4,5,(x,0,z))]
    rail=cut(rail,tools)

    def support(relief_y):
        s=joined([box(0,-8,0,24,34,4),box(0,-8,4,24,26,h-4),
                  prism([(0,18,4),(0,26,4),(0,18,h-2)],(4,0,0)),
                  prism([(20,18,4),(20,26,4),(20,18,h-2)],(4,0,0))])
        r=5.7/(2*math.cos(math.pi/6))
        hexagon=[(12+r*math.cos(k*math.pi/3),r*math.sin(k*math.pi/3),h-8) for k in range(6)]
        return cut(s,[box(-1,relief_y,-1,26,p['PlywoodThickness']+p['WallClearance'],
                          p['WallHeight']+p['WallClearance']+1),
                      cyl(1.7,h+2,(12,0,-1)),prism(hexagon,(0,0,2.8)),
                      box(8.6,-9,h-8,6.8,9,2.8),
                      slot_xy(6,17,6,22,1.7,-1,6),slot_xy(18,17,18,22,1.7,-1,6)])

    stop=cut(box(0,-8,7,24,22,4),[cyl(1.7,6,(12,0,6))])
    # Captured dovetail channels: slope offset is normal to the rail flank.
    bottom=3+c+0.05
    channel_z0=2.7
    flank_offset=c*math.sqrt(1.25)
    y0=.5*channel_z0+2.5+flank_offset
    y1=.5*(7+c)+2.5+flank_offset
    cavity=[(-y0,-2),(y0,-2),(y0,channel_z0),(y1,7+c),(-y1,7+c),(-y0,channel_z0)]
    fork=joined([box(-12,front-9,h+bottom,24,18,11-bottom),
                 box(-12,rear-9,h+bottom,24,18,11-bottom),
                 box(-7,3.5,axis-6,29,6,h+13-(axis-6)),
                 box(-7,110.5,axis-6,29,6,h+13-(axis-6)),
                 box(-7,1,h+8,19,8.5,5),box(-7,110.5,h+8,19,8.5,5),
                 box(16,3.5,h+5,7,113,8),
                 box(20,54,axis,7,12,h+13-axis),
                 cyl(9,8,(26,60,axis-4))])
    tools=[]
    for y in (front,rear):
        tools.append(prism([(-14,y+dy,h+z) for dy,z in cavity],(42,0,0)))
    for y in (2.5,109.5):
        tools.append(cyl(p['ForkBoreDiameter']/2,8,(0,y,axis),(0,1,0)))
    tools.append(cyl(p['ActuatorPinBore']/2,12,(26,60,axis-5)))
    fork=cut(fork,tools)

    wheel=cut(cyl(p['RollerDiameter']/2,p['RollerLength'],(0,10,axis),(0,1,0)),
              [cyl(p['RollerBoreDiameter']/2,p['RollerLength']+2,(0,9,axis),(0,1,0))])
    edges=[e for e in wheel.Edges if type(e.Curve).__name__=='Circle'
           and abs(e.Curve.Radius-p['RollerDiameter']/2)<1e-6]
    wheel=wheel.makeChamfer(.5,edges)
    axle=joined([cyl(p['AxleDiameter']/2,118,(0,3.2,axis),(0,1,0)),
                 cyl(4,2,(0,1.2,axis),(0,1,0))])
    cap=cut(cyl(4,8,(0,116.8,axis),(0,1,0)),
            [cyl((p['AxleDiameter']-.1)/2,6.1,(0,116.7,axis),(0,1,0))])

    stand=joined([box(0,-12,0,45,32,4),box(0,0,4,45,4,30),
                  prism([(0,-10,4),(0,0,4),(0,0,24)],(4,0,0)),
                  prism([(41,-10,4),(41,0,4),(41,0,24)],(4,0,0))])
    cuts=[]
    for x in (10,35):
        cuts += [joined([cyl(1.7,6,(x,-1,12),(0,1,0)),cyl(1.7,6,(x,-1,26),(0,1,0)),
                         box(x-1.7,-1,12,3.4,6,14)]),
                 slot_xy(x,12,x,17,1.7,-1,6)]
    stand=cut(stand,cuts)
    shelf=joined([box(0,0,0,45,35,3),box(0,0,3,45,4,15)])
    shelf=cut(shelf,[cyl(1.7,6,(10,-1,10),(0,1,0)),cyl(1.7,6,(35,-1,10),(0,1,0)),
                     slot_xy(7,12,38,12,1.7,-1,5),slot_xy(7,27,38,27,1.7,-1,5)])
    clamp=cut(box(0,0,0,12,8,4),[cyl(1.7,6,(4,4,-1)),
               box(8,-1,-1,5,10,p['PCBThickness']-.1+1)])

    return {
        'Rail':(rail,2,'Направляющая 190 мм',None),
        'SupportFront':(support(-front),2,'Передняя опора направляющей',None),
        'SupportRear':(support(rear-p['UpperWidth']),2,'Задняя опора направляющей',None),
        'RailStop':(stop,2,'Съёмный ограничитель рельса',None),
        'CarriageFork':(fork,1,'Каретка с вилкой и проушиной',App.Rotation(V(0,1,0),-90)),
        'Roller':(wheel,1,'Валик Ø20 × 100, отверстие Ø4,7',App.Rotation(V(1,0,0),90)),
        'Axle':(axle,1,'Печатная ось Ø4 — опытная',App.Rotation(V(1,0,0),90)),
        'AxleCap':(cap,1,'Колпачок оси — фрикционная посадка',App.Rotation(V(1,0,0),90)),
        'SensorStand':(stand,2,'Основание держателя датчика',None),
        'SensorShelf':(shelf,2,'Полка датчика с регулировкой высоты',None),
        'SensorClamp':(clamp,4,'Прижим платы датчика',None),
    }


def instances(parts,p,center):
    output=[]
    def add(key,xyz=(0,0,0),rotation=None,label=None):
        output.append((label or key,shape_at(parts[key][0],xyz,rotation),key))
    front=p['RailFrontY']; rear=front+p['RailSpacing']
    for y in (front,rear):
        add('Rail',(0,y,p['RailBaseHeight']))
    add('RailStop',(p['RailLength']-24,front,p['RailBaseHeight']))
    add('RailStop',(p['RailLength'],rear,p['RailBaseHeight']),App.Rotation(V(0,0,1),180))
    for x in (0,p['RailLength']-24):
        add('SupportFront',(x,front,0))
        add('SupportRear',(x+24,rear,0),App.Rotation(V(0,0,1),180))
    for key in ('CarriageFork','Roller','Axle','AxleCap'):
        add(key,(center,0,0))
    for x in (220,280):
        add('SensorStand',(x,18,0))
        sy=18+4.4; sz=p['SensorShelfHeight']
        add('SensorShelf',(x,sy,sz))
        add('SensorClamp',(x+3.5,sy+8,sz+3))
        add('SensorClamp',(x+41.5,sy+31,sz+3),App.Rotation(V(0,0,1),180))
    return output


def validate(parts,p):
    errors=[]
    for key,(s,_,_,_) in parts.items():
        if not s.isValid() or len(s.Solids)!=1:
            errors.append(['invalid_solid',key,len(s.Solids)])
    static=[(n,s) for n,s,key in instances(parts,p,0) if key in
            ('Rail','RailStop','SupportFront','SupportRear','SensorStand','SensorShelf','SensorClamp')]
    plate=box(-10,0,-3,p['UpperLength'],p['UpperWidth'],3)
    walls=[box(-10,0,0,p['UpperLength'],3,p['WallHeight']),
           box(-10,p['UpperWidth']-3,0,p['UpperLength'],3,p['WallHeight']),
           box(-10,0,0,3,p['UpperWidth'],p['WallHeight'])]
    references=[('ReferencePlate',plate)]+[('ReferenceWall'+str(i),s) for i,s in enumerate(walls)]
    def overlap(a,b):
        if not a.BoundBox.intersect(b.BoundBox): return 0
        return a.common(b).Volume
    for i,(na,a) in enumerate(static):
        for nb,b in static[i+1:]+references:
            if overlap(a,b)>1e-4:
                errors.append(['fixed_overlap',na,nb])
    positions=[]
    for index in range(11):
        x=p['StartCenter']+index*p['Travel']/10
        moving=[(key,shape_at(parts[key][0],(x,0,0))) for key in ('CarriageFork','Roller','Axle','AxleCap')]
        for name,a in moving:
            for nb,b in static+references:
                volume=overlap(a,b)
                if volume>1e-4:
                    errors.append(['motion_overlap',x,name,nb,round(volume,6)])
        # Axle/cap intentionally overlap by 0.1 mm in diameter (press fit).
        for i,(name,a) in enumerate(moving):
            for nb,b in moving[i+1:]:
                if {name,nb}=={'Axle','AxleCap'}: continue
                if overlap(a,b)>1e-4:
                    errors.append(['moving_overlap',x,name,nb])
        positions.append(x)
    report={'errors':errors,'sampled_center_x_mm':positions,
            'actual_travel_mm':positions[-1]-positions[0],
            'front_hard_stop_center_mm':36,'rear_hard_stop_center_mm':143,
            'intentional_axle_cap_diametral_interference_mm':.1,
            'limits':'Nominal prototype geometry only; not actuator force, thermal, wear or actual board fit validation.'}
    return report,references


def fit_preview(view, objects, width=1600, height=1100):
    from pivy import coin
    view.viewAxonometric()
    bounds=App.BoundBox()
    for o in objects:
        bounds.add(o.Shape.BoundBox)
    rotation=view.getCameraOrientation()
    right=rotation.multVec(V(1,0,0)); up=rotation.multVec(V(0,1,0))
    back=rotation.multVec(V(0,0,1))
    corners=[V(x,y,z) for x in (bounds.XMin,bounds.XMax)
             for y in (bounds.YMin,bounds.YMax) for z in (bounds.ZMin,bounds.ZMax)]
    xs=[v.dot(right) for v in corners]; ys=[v.dot(up) for v in corners]
    camera=view.getCameraNode()
    position=bounds.Center+back*1000
    camera.position.setValue(position.x,position.y,position.z)
    camera.focalDistance.setValue(1000)
    camera.nearDistance.setValue(1)
    camera.farDistance.setValue(3000)
    camera.height.setValue(1.18*max(max(ys)-min(ys),(max(xs)-min(xs))/(width/height)))
    view.redraw()


def main():
    if 'PrintedRollerMechanics' in App.listDocuments():
        raise RuntimeError('PrintedRollerMechanics already exists; inspect before rebuilding')
    OUT.mkdir(exist_ok=True)
    (OUT/'stl').mkdir(exist_ok=True); (OUT/'step').mkdir(exist_ok=True)
    config=OUT/'parameters.json'
    p=DEFAULTS.copy()
    if config.exists(): p.update(json.loads(config.read_text()))
    config.write_text(json.dumps(p,indent=2))
    source=ROOT/'assembly/draft/assembly-draft.FCStd'
    source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    parts=make_parts(p)
    report,references=validate(parts,p)
    (OUT/'validation.json').write_text(json.dumps(report,indent=2))
    if report['errors']:
        raise RuntimeError('Geometry validation failed: '+str(report['errors'][:8]))

    doc=App.newDocument('PrintedRollerMechanics')
    doc.Label='Валик, направляющие и датчики — печатный прототип'
    params=doc.addObject('App::FeaturePython','DesignParameters')
    params.Label='Размеры опытного комплекта'
    for name,value in p.items():
        params.addProperty('App::PropertyDistance' if name=='RailFrontY' else 'App::PropertyLength',name,'Геометрия')
        setattr(params,name,value)
    params.addProperty('App::PropertyString','Rebuild','Геометрия')
    params.Rebuild='Изменения геометрии: parameters.json + roller_build_rails.py. Тела сохранены независимо от скрипта.'
    printing=doc.addObject('App::Part','PrintParts'); printing.Label='01 Отдельные детали для печати'
    assembly=doc.addObject('App::Part','AssemblyPreview'); assembly.Label='02 Сборка — показать отдельно от деталей'
    reference=doc.addObject('App::Part','References'); reference.Label='03 Фанера 348 × 115 × 3 — справочно, не печатать'

    def obj(name,label,shape,parent,color):
        o=doc.addObject('Part::Feature',name); o.Label=label; o.Shape=shape
        parent.addObject(o)
        if App.GuiUp:
            o.ViewObject.ShapeColor=color; o.ViewObject.LineColor=(.15,.18,.20)
        return o
    manifest=[]
    px=py=row=0
    for key,(shape,quantity,label,rotation) in parts.items():
        stem = PART_FILENAMES[key]
        printable=print_shape(shape,rotation)
        bounds=printable.BoundBox
        if px+bounds.XLength>260:
            px=0; py+=row+20; row=0
        shown=shape_at(printable,(px,py,0))
        o=obj('Print'+key,label+' — '+str(quantity)+' шт.',shown,printing,(.24,.53,.70))
        o.addProperty('App::PropertyInteger','PrintQuantity','Печать'); o.PrintQuantity=quantity
        o.addProperty('App::PropertyString','STLFile','Печать'); o.STLFile='stl/'+stem+'.stl'
        mesh=MeshPart.meshFromShape(Shape=printable,LinearDeflection=.05,AngularDeflection=.12,Relative=False)
        mesh.write(str(OUT/'stl'/(stem+'.stl')))
        checked=Mesh.Mesh(str(OUT/'stl'/(stem+'.stl')))
        if not checked.isSolid() or checked.hasNonManifolds() or checked.countComponents()!=1:
            raise RuntimeError('STL is not one closed manifold: '+key)
        printable.exportStep(str(OUT/'step'/(stem+'.step')))
        back=Part.read(str(OUT/'step'/(stem+'.step')))
        if not back.isValid() or len(back.Solids)!=1 or abs(back.Volume-printable.Volume)>1e-4:
            raise RuntimeError('STEP round trip failed: '+key)
        manifest.append({'part':key,'label':label,'quantity':quantity,
                         'print_bounds_mm':[bounds.XLength,bounds.YLength,bounds.ZLength],
                         'solid_volume_mm3':shape.Volume,'stl_facets':checked.CountFacets,
                         'stl_closed':checked.isSolid(),'stl_components':checked.countComponents(),
                         'stl_volume_mm3':abs(checked.Volume)})
        px+=bounds.XLength+20; row=max(row,bounds.YLength)
    mid=p['StartCenter']+p['Travel']/2
    for i,(name,shape,key) in enumerate(instances(parts,p,mid)):
        color=(.33,.44,.51) if key=='Rail' else (.87,.78,.54) if key=='Roller' else (.24,.53,.70)
        obj('Assembly'+key+str(i),parts[key][2],shape,assembly,color)
    for name,shape in references:
        o=obj(name,'Фанера — справочный габарит',shape,reference,(.70,.54,.34))
        if App.GuiUp: o.ViewObject.Transparency=80
    doc.recompute()
    if App.GuiUp:
        import FreeCADGui as Gui
        reference.ViewObject.Visibility=False
        assembly.ViewObject.Visibility=False
        Gui.Selection.clearSelection()
        view=Gui.activeDocument().activeView()
        fit_preview(view,printing.Group)
        view.saveImage(str(OUT/'parts-preview.png'),1600,1100,'White')
        printing.ViewObject.Visibility=False; assembly.ViewObject.Visibility=True
        fit_preview(view,assembly.Group)
        view.saveImage(str(OUT/'assembly-preview.png'),1600,1100,'White')
        assembly.ViewObject.Visibility=False; printing.ViewObject.Visibility=True
        fit_preview(view,printing.Group)
    dest=OUT/'roller-mechanism.FCStd'
    doc.saveAs(str(dest))
    assert source_hash==hashlib.sha256(source.read_bytes()).hexdigest()
    (OUT/'parts-manifest.json').write_text(json.dumps({'units':'mm','parts':manifest,
        'source_sha256':source_hash,'configuration':p,'prototype_only':True},ensure_ascii=False,indent=2))
    print(json.dumps({'file':str(dest),'unique_parts':len(manifest),
                      'print_count':sum(r['quantity'] for r in manifest),'validation_errors':report['errors']},ensure_ascii=False))


if __name__=='__main__':
    main()

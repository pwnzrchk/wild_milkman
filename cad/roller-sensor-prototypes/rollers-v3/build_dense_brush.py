"""Export a checkerboard brush in FreeCAD."""
from pathlib import Path
import runpy

import FreeCAD as App
import Part

OUT = Path(__file__).resolve().parent
V3 = runpy.run_path(str(OUT / 'build.py'))
BASE = V3['BASE']


def main(stem='roller-dense-brush', rows=62):
    src = BASE['ASSEMBLY_PATH']
    doc = next((d for d in App.listDocuments().values() if d.FileName == str(src)), None)
    opened_here = doc is None
    if opened_here:
        doc = App.openDocument(str(src))
    try:
        blank = V3['round_brush'](tooth_diameter=1.3, rows=rows, lanes=14, end_margin=4)
        finished = blank.cut(Part.makeCylinder(BASE['BORE'], BASE['LENGTH']))
        V3['V2']['verify_fit'](doc, finished)
        BASE['export'](stem, f'Метёлка: {rows * 7} зубцов Ø1,3 мм',
                       blank, BASE['GOLD'], bore=BASE['BORE'],
                       angular_deflection=0.23)
    finally:
        if opened_here:
            App.closeDocument(doc.Name)


if __name__ == '__main__':
    main()

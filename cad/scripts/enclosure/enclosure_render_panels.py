"""Preview the independently re-read DXF boundaries, not CAD tool sketches."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

ROOT=Path(__file__).resolve().parents[2]/'enclosure/laser-ready'
records=json.loads((ROOT/'preview-data.json').read_text())
panels=json.loads((ROOT/'panels.json').read_text())
plt.rcParams['font.family']='DejaVu Sans'
fig,ax=plt.subplots(figsize=(15,10))
for panel in panels:
    contours=[r for r in records if r['label']==panel['label']]
    for r in sorted(contours,key=lambda c:c['role']=='inner'):
        ax.add_patch(Polygon(r['points'],closed=True,
            facecolor='#d9bd91' if r['role']=='outer' else 'white',
            edgecolor='#1c242a',linewidth=.65))
    x,y=panel['offset_mm'];w,h=panel['dimensions_mm']
    ax.text(x+w/2,y+h/2,f"{panel['label']}\n{w:g} × {h:g} мм",ha='center',va='center',fontsize=12,
            bbox=dict(facecolor='white',alpha=.85,edgecolor='none',pad=3))
ax.set_aspect('equal');ax.set_xlim(-8,521);ax.set_ylim(-8,314)
ax.set_xlabel('мм');ax.set_ylabel('мм')
ax.set_title('Нижний корпус — контуры из нового DXF\n5 панелей · фанера 3 мм · масштаб файла 1:1',fontsize=15,pad=14)
fig.tight_layout();fig.savefig(ROOT/'panels-layout.png',dpi=160);plt.close(fig)

fig,axes=plt.subplots(1,2,figsize=(13,5))
for ax,label,limits in [(axes[0],'Основание',(0,30,0,90)),
                        (axes[1],'Передняя стенка',(0,95,157,185))]:
    for r in sorted([r for r in records if r['label']==label],key=lambda c:c['role']=='inner'):
        ax.add_patch(Polygon(r['points'],closed=True,
            facecolor='#d9bd91' if r['role']=='outer' else 'white',
            edgecolor='#111111',linewidth=1.1))
    ax.set_xlim(limits[0],limits[1]);ax.set_ylim(limits[2],limits[3]);ax.set_aspect('equal')
    ax.set_title(label+' — фрагмент');ax.set_xlabel('мм');ax.set_ylabel('мм')
fig.suptitle('Пазы — отдельные замкнутые вырезы; через них не проходят линии контура',fontsize=13)
fig.tight_layout();fig.savefig(ROOT/'slots-check.png',dpi=170);plt.close(fig)

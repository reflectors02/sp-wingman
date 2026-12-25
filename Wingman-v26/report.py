"""Build an offline, interactive view from the exact frames saved to CSV."""
from html import escape
from math import cos,sin,degrees
from pathlib import Path
import json

def save_report(path,route,rows,lines,*,phases,demo=False):
    a=route.a
    def local(x,z):
        dx,dz=x-route.x0,z-route.z0
        return dx*sin(a)+dz*cos(a), dx*cos(a)-dz*sin(a)
    data=[]
    for row,n,phase in zip(rows,route.history,phases,strict=True):
        phase+=f" / {n.formation.title()} {n.spacing_m} m / {n.maneuver.title()} / {n.response}"
        if n.turn_trail_m>=5 and not phase.startswith(('MANUAL','RECOVERING','WAITING FOR MAC')):
            phase+=f" / Allowing {n.turn_trail_m:.0f} m aft"
        values=(n.leader_time_s,*local(row[3],row[5]),*local(n.leader_x,n.leader_z),
                *local(n.slot_x,n.slot_z),n.slot_error_m,n.separation_m,n.along_error_m,
                n.lateral_error_m,row[9]-n.slot_altitude_m,row[-6]*3.6,n.leader_course_deg-degrees(a),
                row[12]-degrees(a),n.leader_kmh,n.commanded_kmh,100*row[13],row[9],n.leader_altitude_m,n.slot_altitude_m,n.slot_age_s)
        data.append([round(x,4) for x in values]+[phase])
    mode='SIMULATED EXAMPLE' if demo else 'MANUAL PREVIEW' if 'preview' in lines[0] else 'LIVE FLIGHT'
    label='Offline simulation only. No in-game results.' if demo else lines[1]
    template=Path(__file__).with_name('replay_template.txt').read_text(encoding='utf-8')
    page=(template.replace('@MODE@',mode).replace('@LABEL@',escape(label))
          .replace('@SCENE@',f'Last selection {route.form.label} · '+escape(next((v for v in lines if v.startswith('Windows track ')),'')))
          .replace('@MEAN@',f'{sum(row[7] for row in data)/len(data):.2f}')
          .replace('@PEAK@',f'{max(row[7] for row in data):.2f}')
          .replace('@SUMMARY@',escape('\n'.join(lines))).replace('@DATA@',json.dumps(data,separators=(',',':'),allow_nan=False)))
    path.write_text(page,encoding='utf-8')

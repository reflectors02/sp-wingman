"""Local, standalone game track review. No libraries, network or remote assets."""
from html import escape
from math import cos,sin,radians
import json

def save_report(path,route,rows,lines):
    h=radians(route.initial_heading)
    def local(x,z):
        dx,dz=x-route.x0,z-route.z0
        return (dx*sin(h)+dz*cos(h), dx*cos(h)-dz*sin(h))
    tx,ty=local(route.x,route.z)
    data=[]
    for row,n in zip(rows,route.history,strict=True):
        x,y=local(row[3],row[5])
        data.append([round(v,3) for v in (row[0],x,y,n[3],row[12]%360,row[9],row[-6]*3.6,n[7])])
    status='Reached' if route.entered is not None else 'Missed' if route.done else 'Incomplete'
    mode='Preview' if 'preview' in lines[0] else 'Live'
    summary=escape('\n'.join(lines))
    obj=json.dumps([tx,ty,route.radius,data],separators=(',',':'),allow_nan=False)
    page="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wingman · Waypoint review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0a151f;color:#ebf4fc;font:16px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}main{max-width:1000px;margin:auto;padding:30px 20px}
header,.spread{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{font-size:13px;letter-spacing:1.7px;color:#a6c2da;font-weight:650}
h1{letter-spacing:-.04em;font-size:clamp(27px,5vw,43px);line-height:1.13;margin:18px 0 8px}
p{margin:4px 0 14px;color:#b0c9dd}article{background:#102433;border-radius:16px;padding:18px;margin:18px 0}
canvas{display:block;width:100%;height:clamp(210px,32vw,330px)}b{color:#6fe1e2}.gold{color:#ffcb77}
label{display:flex;gap:16px;align-items:center}input{flex:1;min-width:64px;accent-color:#65d5df}output{min-width:68px;text-align:right}
small,summary{color:#b2cad9}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px;color:#bfd5e9}
section{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:15px 0 18px}strong{display:block;font-size:22px}
@media(max-width:640px){section{grid-template-columns:1fr 1fr}article{padding:12px}main{padding:20px 12px}}
</style><main>
<header><span>WINGMAN / 0.5</span><span>SIMPLEPLANES 2 · @MODE@</span></header>
<h1>@STATUS@ · @CLOSE@ m closest</h1><p>@STOP@ · Horizontal arrival radius @R@ m</p>
<article><div class="spread"><b>Recorded path</b><span class="gold">Waypoint circle</span></div>
<canvas id="map" aria-label="Horizontal flight path from F8 to the waypoint"></canvas>
<p>F8 starts at the dot. Forward runs across the map from left to right. A right turn bends downward.</p>
<label>Flight time<input id="scrub" type="range" min="0" value="0" step="1"><output id="time"></output></label>
<section><div><small>Distance left</small><strong id="range"></strong></div><div><small>Heading</small><strong id="head"></strong></div><div><small>Altitude</small><strong id="alt"></strong></div><div><small>Speed</small><strong id="speed"></strong></div></section>
<small id="steer"></small></article>
<details open><summary>Run details</summary><pre>@SUMMARY@</pre></details></main>
<script>
const [tx,ty,r,rows]=@DATA@,el=k=>document.getElementById(k),bar=el('scrub'),c=el('map');
bar.max=rows.length-1;bar.value=bar.max;
let minX=Math.min(0,tx-r),maxX=Math.max(0,tx+r),minY=Math.min(0,ty-r),maxY=Math.max(0,ty+r);
for(const [,x,y] of rows){minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y)}
function draw(){
 const W=c.clientWidth,H=c.clientHeight,q=devicePixelRatio||1;c.width=W*q;c.height=H*q;
 const g=c.getContext('2d');g.scale(q,q);
 const s=Math.min((W-38)/(maxX-minX),(H-40)/(maxY-minY)),X=x=>W/2+(x-(maxX+minX)/2)*s,Y=y=>H/2+(y-(maxY+minY)/2)*s;
 function dot(x,y,size,fill,edge){g.fillStyle=fill;g.strokeStyle=edge;g.lineWidth=1.5;g.beginPath();g.arc(X(x),Y(y),size,0,Math.PI*2);g.fill();g.stroke()}
 g.setLineDash([4,5]);g.strokeStyle='#537285';g.beginPath();g.moveTo(X(0),Y(0));g.lineTo(X(tx),Y(ty));g.stroke();g.setLineDash([]);
 dot(tx,ty,r*s,'#ffca7128','#ffcb77');dot(tx,ty,2,'#ffcb77','#ffcb77');
 function trail(end,color){g.strokeStyle=color;g.lineWidth=2.8;g.beginPath();g.moveTo(X(0),Y(0));for(let i=0;i<=end;i++)g.lineTo(X(rows[i][1]),Y(rows[i][2]));g.stroke()}
 trail(rows.length-1,'#35586a');trail(+bar.value,'#6fe1e2');dot(0,0,4,'#6fe1e2','#6fe1e2');
 const [t,x,y,d,h,a,v,b]=rows[+bar.value];dot(x,y,5,'#fff','#0a151f');
 const fmt=h=>((h+360)%360).toFixed(1)+'°';
 el('time').textContent=t.toFixed(2)+' s';el('range').textContent=d.toFixed(1)+' m';el('head').textContent=fmt(h);
 el('alt').textContent=a.toFixed(1)+' m';el('speed').textContent=v.toFixed(1)+' km/h';el('steer').textContent='Requested heading '+fmt(b)+' · '+x.toFixed(0)+' m forward · '+Math.abs(y).toFixed(0)+' m '+(y>=0?'right':'left');
}
bar.oninput=window.onresize=draw;draw();
</script></html>"""
    path.write_text(page.replace('@MODE@',mode.upper()).replace('@STATUS@',status)
                    .replace('@STOP@',escape(lines[1])).replace('@CLOSE@',f'{route.closest:.2f}')
                    .replace('@R@',f'{route.radius:g}').replace('@DATA@',obj)
                    .replace('@SUMMARY@',summary),encoding='utf-8')

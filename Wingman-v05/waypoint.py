"""Single horizontal game waypoint. Uses SP2 Probe global X/Z, in metres."""
from dataclasses import dataclass
import math
import json
from pathlib import Path
from hold import wrap, clamp

FIELDS=['target_x','target_z','target_radius_m','range_m','along_remaining_m',
        'cross_track_m','course_deg','steer_heading_deg','closest_m','reached']

def angle(dx,dz):
    return math.degrees(math.atan2(dx,dz))

@dataclass(frozen=True)
class Target:
    mode: str
    a: float
    b: float
    radius: float

    @classmethod
    def load(cls,path=Path(__file__).with_name('waypoint.json')):
        raw=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(raw,dict) or raw.get('mode') not in ('relative','world'):
            raise ValueError('waypoint.json needs mode relative or world')
        mode=raw['mode']
        keys=('forward_m','right_m') if mode=='relative' else ('x','z')
        if set(raw)!={'mode',*keys,'radius_m'}:
            raise ValueError('waypoint.json requires mode, '+', '.join(keys)+' and radius_m')
        a,b,r=(raw[k] for k in (*keys,'radius_m'))
        if not all(type(v) in (int,float) and abs(v)<1e10 for v in (a,b,r)):
            raise ValueError('Use finite numeric game coordinates in metres')
        if not 5<=r<=500:raise ValueError('Use a radius of 5 to 500 m')
        if mode=='relative' and (a<=0 or abs(angle(b,a))>12 or math.hypot(a,b)<=r):
            raise ValueError('Pick a point ahead, within 12 degrees and beyond its arrival circle')
        return cls(mode,a,b,r)

    def describe(self):
        if self.mode=='relative':
            side='right' if self.b>=0 else 'left'
            return f'{self.a:g} m ahead, {abs(self.b):g} m {side} from F8'
        return f'Global X {self.a:g}, Z {self.b:g}'

class Route:
    def __init__(self,target,s):
        self.x0,self.z0=s.x,s.z
        self.initial_heading=s.heading
        self.radius=target.radius
        if target.mode=='relative':
            a=math.radians(s.heading)
            self.x=s.x+target.a*math.sin(a)+target.b*math.cos(a)
            self.z=s.z+target.a*math.cos(a)-target.b*math.sin(a)
        else:
            self.x,self.z=target.a,target.b
        dx,dz=self.x-s.x,self.z-s.z
        self.length=math.hypot(dx,dz)
        if self.length<=self.radius:raise ValueError('Already inside the waypoint circle')
        self.bearing=angle(dx,dz)
        turn=wrap(self.bearing-s.heading)
        if abs(turn)>12.00001:
            raise ValueError(f'Point toward {self.bearing%360:.1f} deg before F8 (within 12 deg)')
        self.ux,self.uz=dx/self.length,dz/self.length
        self.px,self.pz=s.x,s.z
        self.last=s.game
        self.bias=clamp(wrap(angle(s.vx,s.vz)-s.heading),3)
        self.closest=self.length
        self.entered=None
        self.done=''
        self.history=[]
        self.steer=wrap(self.bearing-self.bias)

    def step(self,s,t):
        # Segment distance catches a circle crossed between telemetry frames.
        dx,dz=s.x-self.px,s.z-self.pz
        dd=dx*dx+dz*dz
        u=0 if dd==0 else max(0,min(1,((self.x-self.px)*dx+(self.z-self.pz)*dz)/dd))
        d=math.hypot(self.px+u*dx-self.x,self.pz+u*dz-self.z)
        self.closest=min(self.closest,d)
        self.px,self.pz=s.x,s.z
        if self.entered is None and self.closest<=self.radius:self.entered=t
        rx,rz=self.x-s.x,self.z-s.z
        remaining=rx*self.ux+rz*self.uz
        cross=rz*self.ux-rx*self.uz
        distance=math.hypot(rx,rz)
        # A fixed final approach prevents a reversal near or beyond the point.
        dt=max(0,s.game-self.last)
        self.last=s.game
        drift=clamp(wrap(angle(s.vx,s.vz)-s.heading),3)
        self.bias+=(1-math.exp(-dt/.9))*(drift-self.bias)
        look=max(remaining,4.5*math.hypot(s.vx,s.vz),250.)
        course=wrap(self.bearing-clamp(math.degrees(math.atan2(cross,look)),6))
        self.steer=wrap(course-self.bias)
        if remaining<=0:
            self.done='Waypoint reached' if self.entered is not None else 'Waypoint missed'
        return [self.x,self.z,self.radius,distance,remaining,cross,course%360,
                self.steer%360,self.closest,int(self.entered is not None)]

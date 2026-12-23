"""A virtual SimplePlanes 2 leader on a fixed game-clock path."""
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
from hold import clamp,wrap

@dataclass(frozen=True)
class Scenario:
    turn:str='right'
    trail_m:float=250.

    @classmethod
    def load(cls,path=Path(__file__).with_name('leader.json')):
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict) or set(data)!={'turn','trail_m'}:
            raise ValueError('leader.json needs turn and trail_m')
        if data['turn'] not in ('left','right','straight'):
            raise ValueError('Choose left, right or straight in leader.json')
        v=data['trail_m']
        if type(v) not in (float,int) or not 100<=v<=500:
            raise ValueError('Use a numeric trail_m between 100 and 500')
        return cls(**data)

    def describe(self):
        course='straight' if self.turn=='straight' else '8 degrees '+self.turn+' from 4 to 16 s'
        return f'{self.trail_m:g} m behind, leader flies {course}'

class Sample(NamedTuple):
    leader_time_s:float
    leader_x:float
    leader_z:float
    leader_course_deg:float
    leader_kmh:float
    leader_altitude_m:float
    slot_x:float
    slot_z:float
    slot_course_deg:float
    separation_m:float
    along_error_m:float
    lateral_error_m:float
    slot_error_m:float
    steer_heading_deg:float
    commanded_kmh:float

class Track:
    """Positions along a straight, constant-radius turn and exit straight."""
    def __init__(self,scenario,s,flight):
        self.scenario=scenario
        self.flight=flight
        self.x0,self.z0,self.alt=s.x,s.z,s.altitude
        self.game0=self.last=s.game
        self.speed=math.hypot(s.vx,s.vz)
        if self.speed<1:raise ValueError('No horizontal game motion')
        self.a=math.atan2(s.vx,s.vz)
        self.bias=clamp(wrap(math.degrees(self.a)-s.heading),3)
        self.w=math.radians({'left':-8,'right':8,'straight':0}[scenario.turn])/12
        self.delay=scenario.trail_m/self.speed
        self.history=[]

    def point(self,t):
        # The leader starts trail_m ahead of the F8 point. At t=-delay
        # it was exactly at F8. Position never depends on subsequent player inputs.
        before=self.scenario.trail_m+self.speed*min(t,4.)
        x=self.x0+before*math.sin(self.a)
        z=self.z0+before*math.cos(self.a)
        arc=max(0.,min(t-4.,12.))
        a=self.a+self.w*arc
        if self.w:
            x+=self.speed*(math.cos(self.a)-math.cos(a))/self.w
            z+=self.speed*(math.sin(a)-math.sin(self.a))/self.w
        else:
            x+=self.speed*arc*math.sin(a)
            z+=self.speed*arc*math.cos(a)
        after=self.speed*max(0.,t-16.)
        return x+after*math.sin(a),z+after*math.cos(a),a

    def step(self,s):
        t=s.game-self.game0
        lx,lz,la=self.point(t)
        u=t-self.delay
        x,z,a=self.point(u)
        dx,dz=s.x-x,s.z-z
        along=dx*math.sin(a)+dz*math.cos(a)
        side=dx*math.cos(a)-dz*math.sin(a)
        dt=max(0.,s.game-self.last)
        self.last=s.game
        drift=clamp(wrap(math.degrees(math.atan2(s.vx,s.vz))-s.heading),3)
        self.bias+=(1-math.exp(-dt/.9))*(drift-self.bias)
        # Lead the turn slightly to account for the keyboard bank response.
        lead=min(3.5,self.speed/34)
        ahead=self.point(u+lead)[2]
        correction=clamp(math.degrees(math.atan2(side,6*self.speed)),6.)
        steer=wrap(math.degrees(ahead)-correction-self.bias)
        # Positive along means ahead of the moving slot, so ease off.
        cmd=self.speed-clamp(along/8,6)
        cmd=max(self.flight.arm_low/3.6,min(self.flight.arm_high/3.6,cmd))
        return Sample(t,lx,lz,math.degrees(la)%360,self.speed*3.6,self.alt,
                      x,z,math.degrees(a)%360,math.hypot(s.x-lx,s.z-lz),
                      along,side,math.hypot(dx,dz,s.altitude-self.alt),steer%360,cmd*3.6)

    def summary(self):
        h=self.history
        lines=['Virtual leader | '+self.scenario.describe(),
               f'Leader speed {self.speed*3.6:.1f} km/h | path delay {self.delay:.2f} s']
        if not h:return lines
        errors=[a.slot_error_m for a in h]
        lines.extend([f'3D slot error: mean {sum(errors)/len(h):.2f} m | max {max(errors):.2f} m | final {errors[-1]:.2f} m',
                      f'Final horizontal separation {h[-1].separation_m:.2f} m | along {h[-1].along_error_m:+.2f} m | lateral {h[-1].lateral_error_m:+.2f} m',
                      f'Mean absolute lateral error {sum(abs(a.lateral_error_m) for a in h)/len(h):.2f} m'])
        later=[a.slot_error_m for a in h if a.leader_time_s>=5]
        if later:
            lines.append(f'After 5 s: mean slot error {sum(later)/len(later):.2f} m | {100*sum(e<=25 for e in later)/len(later):.1f}% of samples within 25 m')
        return lines

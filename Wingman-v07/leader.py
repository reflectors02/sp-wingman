"""Independent game-clock leader and distance-based slot for SimplePlanes 2."""
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
from hold import clamp,wrap

@dataclass(frozen=True)
class Scenario:
    turn:str='right'
    trail_m:float=150.
    speed_drop_kmh:float=12.

    @classmethod
    def load(cls,path=Path(__file__).with_name('leader.json')):
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict) or set(data) not in ({'turn','trail_m'},{'turn','trail_m','speed_drop_kmh'}):
            raise ValueError('leader.json needs turn, trail_m and optional speed_drop_kmh')
        if data['turn'] not in ('left','right','straight'):
            raise ValueError('Choose left, right or straight in leader.json')
        v=data['trail_m']
        if type(v) not in (float,int) or not 100<=v<=500:
            raise ValueError('Use a numeric trail_m between 100 and 500')
        delta=data.get('speed_drop_kmh',12)
        if type(delta) not in (float,int) or not 0<=delta<=25:
            raise ValueError('Use a numeric speed_drop_kmh between 0 and 25')
        return cls(**data)

    def describe(self):
        course={'right':'right / left / right','left':'left / right / left','straight':'straight'}[self.turn]
        return f'{self.trail_m:g} m behind | {course} | speed dip {self.speed_drop_kmh:g} km/h'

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
    path_distance_m:float
    slot_distance_m:float
    leader_phase:str

def ramp(t):
    return min(1.,max(0.,t/12))

def integrated_ramp(t):
    return 0. if t<=0 else t*t/24 if t<12 else t-6

def phase(t):
    if t<6:return 'initial'
    if t<18:return 'slowdown'
    if t<28:return 'slower cruise'
    if t<40:return 'speed recovery'
    return 'final cruise'

def advance(x,z,a,k,d):
    # Integral of the direction vector over an arc of length d and curvature k.
    half=.5*k*d
    chord=d if not half else d*math.sin(half)/half
    return x+chord*math.sin(a+half),z+chord*math.cos(a+half),a+2*half

class Track:
    def __init__(self,scenario,s,flight):
        self.scenario=scenario
        self.flight=flight
        self.x0,self.z0,self.alt=s.x,s.z,s.altitude
        self.game0=self.last=s.game
        self.speed=math.hypot(s.vx,s.vz)
        if self.speed<1:raise ValueError('No horizontal game motion')
        self.a=math.atan2(s.vx,s.vz)
        self.bias=clamp(wrap(math.degrees(self.a)-s.heading),3)
        self.drop=min(scenario.speed_drop_kmh/3.6,max(0,self.speed-flight.arm_low/3.6))
        sign={'left':-1,'right':1,'straight':0}[scenario.turn]
        # Keep the fast end of the editable game speed range usable.
        self.turn_scale=min(1.,(135/self.speed)**2)
        self.sections=[]
        pose=advance(s.x,s.z,self.a,0,scenario.trail_m)
        start=0.
        for end,turn in [(4,0),(17,8),(20,0),(40,-12),(44,0),(52,4)]:
            finish=self.distance(end)
            k=math.radians(turn*sign*self.turn_scale)/(finish-start)
            self.sections.append((start,pose,k))
            pose=advance(*pose,k,finish-start)
            start=finish
        self.sections.append((start,pose,0.))
        self.history=[]
        self.filtered_along=0.

    def speed_at(self,t):
        return self.speed-self.drop*(ramp(t-6)-ramp(t-28))

    def distance(self,t):
        return self.speed*t-self.drop*(integrated_ramp(t-6)-integrated_ramp(t-28))

    def at_distance(self,d):
        if d<=0:return advance(self.x0,self.z0,self.a,0,d+self.scenario.trail_m)
        for start,pose,k in reversed(self.sections):
            if d>=start:return advance(*pose,k,d-start)

    def point(self,t):
        return self.at_distance(self.distance(t))

    def slot(self,t):
        return self.at_distance(self.distance(t)-self.scenario.trail_m)

    def step(self,s):
        t=s.game-self.game0
        d=self.distance(t)
        v=self.speed_at(t)
        lx,lz,la=self.at_distance(d)
        x,z,a=self.at_distance(d-self.scenario.trail_m)
        dx,dz=s.x-x,s.z-z
        along=dx*math.sin(a)+dz*math.cos(a)
        side=dx*math.cos(a)-dz*math.sin(a)
        dt=max(0.,s.game-self.last)
        self.last=s.game
        drift=clamp(wrap(math.degrees(math.atan2(s.vx,s.vz))-s.heading),3)
        self.bias+=(1-math.exp(-dt/.9))*(drift-self.bias)
        lead=min(3.5,v/34)
        ahead=self.slot(t+lead)[2]
        correction=clamp(math.degrees(math.atan2(side,6*v)),6.)
        steer=wrap(math.degrees(ahead)-correction-self.bias)
        # The leader follows a known schedule. Look ahead to compensate for
        # the time between a throttle change and its effect on game speed.
        self.filtered_along+=(1-math.exp(-dt/.32))*(along-self.filtered_along)
        cmd=self.speed_at(t+4.0)-clamp(self.filtered_along/7,6)
        cmd=max(self.flight.arm_low/3.6,min(self.flight.arm_high/3.6,cmd))
        return Sample(t,lx,lz,math.degrees(la)%360,v*3.6,self.alt,
                      x,z,math.degrees(a)%360,math.hypot(s.x-lx,s.z-lz),
                      along,side,math.hypot(dx,dz,s.altitude-self.alt),steer%360,cmd*3.6,
                      d,d-self.scenario.trail_m,phase(t))

    def summary(self):
        h=self.history
        lines=['Virtual leader | '+self.scenario.describe(),
               f'Planned leader speed {self.speed*3.6:.1f} to {(self.speed-self.drop)*3.6:.1f} and back (km/h)']
        if self.scenario.turn!='straight':
            lines.append('Turn sizes (deg): '+', '.join(f'{self.turn_scale*v:.2f}' for v in (8,12,4)))
        if not h:return lines
        errors=[a.slot_error_m for a in h]
        lines.extend([f'3D slot error: mean {sum(errors)/len(h):.2f} m | max {max(errors):.2f} m | final {errors[-1]:.2f} m',
                      f'Final horizontal separation {h[-1].separation_m:.2f} m | along {h[-1].along_error_m:+.2f} m | lateral {h[-1].lateral_error_m:+.2f} m',
                      f'Mean absolute along error {sum(abs(a.along_error_m) for a in h)/len(h):.2f} m | lateral error {sum(abs(a.lateral_error_m) for a in h)/len(h):.2f} m',
                      f'Horizontal gap range {min(a.separation_m for a in h):.2f} to {max(a.separation_m for a in h):.2f} m'])
        later=[a.slot_error_m for a in h if a.leader_time_s>=5]
        if later:lines.append(f'After 5 s: mean slot error {sum(later)/len(later):.2f} m | {100*sum(e<=25 for e in later)/len(later):.1f}% of samples within 25 m')
        for name in dict.fromkeys(a.leader_phase for a in h):
            seg=[a.slot_error_m for a in h if a.leader_phase==name]
            lines.append(f'{name.capitalize()} | mean {sum(seg)/len(seg):.2f} m | peak {max(seg):.2f} m')
        return lines

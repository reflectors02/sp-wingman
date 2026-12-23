"""Virtual SimplePlanes 2 aircraft. Only the current observation goes to the follower."""
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from follower import Observation

@dataclass(frozen=True)
class Scenario:
    trail_m: float=100.
    seed: int|None=None

    @classmethod
    def load(cls,path=Path(__file__).with_name('leader.json')):
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict) or set(data)!={'seed','trail_m'}:
            raise ValueError('leader.json needs seed and trail_m')
        v=data['trail_m']
        if type(v) not in (float,int) or not 100<=v<=500:
            raise ValueError('Use a numeric trail_m between 100 and 500')
        seed=data['seed']
        if seed is not None and (type(seed)!=int or not 0<=seed<=4294967295):
            raise ValueError('Use null or a whole number from 0 to 4294967295 for seed')
        return cls(**data)

    def describe(self):
        return f'{self.trail_m:g} m behind | random turns, altitude and speed changes'

class VirtualLeader:
    """Select each leg as it begins. Integrate on a fixed clock for repeatable routes."""
    def __init__(self,scenario,s,flight):
        self.seed=random.SystemRandom().getrandbits(32) if scenario.seed is None else scenario.seed
        self.rng=random.Random(self.seed)
        self.base=math.hypot(s.vx,s.vz)
        if self.base<1:raise ValueError('No horizontal game motion')
        self.start_alt=s.altitude
        self.bearing=math.atan2(s.vx,s.vz)
        self.x=s.x+scenario.trail_m*math.sin(self.bearing)
        self.z=s.z+scenario.trail_m*math.cos(self.bearing)
        self.scale=min(1.,(135/self.base)**2)
        self.floor=min(self.base,flight.arm_low/3.6)
        self.ceiling=max(self.base,flight.arm_high/3.6)
        self.begin=0.
        self.end=4.
        self.from_state=self.to_state=(0.,self.base,0.)
        self.leg=0
        self.tick=0
        self.last=0.

    def _change(self):
        self.leg+=1
        self.begin=self.end
        self.from_state=self.to_state
        if self.leg>5:
            self.end=1000.
            return
        r=self.rng
        self.end=self.begin+r.randint(14,16)
        if self.leg==5:
            self.to_state=(0.,self.base,0.)
            return
        angle,v,alt=self.from_state
        # Random changes stay within a modest range of the starting track.
        options=[n for n in range(-8,9) if 4<=abs(n-angle)<=8]
        new_angle=r.choice(options)
        next_alt=r.choice([n for n in range(-24,25,2) if 12<=abs(n-alt)<=26])
        # Vary around the initial pace, with room for slower flight near either speed limit.
        lo=max(self.floor,self.base-3.5)
        hi=min(self.ceiling,self.base+1.15)
        if self.base-self.floor<1.5:hi=min(self.ceiling,self.base+3.5)
        choices=[lo+(hi-lo)*n/16 for n in range(17)]
        valid=[a for a in choices if 1.35<=abs(a-v)<=3.45]
        new_v=r.choice(valid) if valid else max(choices,key=lambda a:abs(a-v))
        self.to_state=(new_angle,new_v,next_alt)

    def _state(self,t):
        u=min(1.,max(0.,(t-self.begin)/(self.end-self.begin)))
        # Smooth changes with zero slope at each end and a near-linear middle.
        m=.16
        fraction=(u*u/(2*m) if u<m else (1-m)-(1-u)**2/(2*m) if u>1-m else u-m/2)/(1-m)
        a,v,y=(old+(new-old)*fraction for old,new in zip(self.from_state,self.to_state))
        return self.bearing+math.radians(self.scale*a),v,self.start_alt+y

    def _advance(self,t,dt):
        a,v,_=self._state(t+dt*.5)
        return self.x+dt*v*math.sin(a),self.z+dt*v*math.cos(a)

    def observe(self,t):
        if not math.isfinite(t) or t<self.last or t>91:
            raise ValueError('Unexpected game time for virtual leader')
        self.last=t
        # Half steps never look beyond t. A partial interval is not accumulated.
        while (self.tick+1)/20<=t:
            self.x,self.z=self._advance(self.tick/20,.05)
            self.tick+=1
            if self.tick/20>=self.end:self._change()
        x,z=self._advance(self.tick/20,t-self.tick/20)
        a,v,y=self._state(t)
        return Observation(t,x,z,y,math.degrees(a)%360,v)

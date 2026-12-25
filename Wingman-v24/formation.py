"""Leader-relative slots for the two-player SimplePlanes 2 controller."""
from dataclasses import dataclass
from math import radians,sin,cos,copysign
from hold import wrap

MODES=('left','trail','right')

@dataclass(frozen=True)
class Formation:
    mode:str='trail'
    spacing:int=200

    def __post_init__(self):
        if self.mode not in MODES or type(self.spacing)!=int or not (60<=self.spacing<=300 and self.spacing%10==0):
            raise ValueError('Choose left, trail or right and 60 to 300 m in 10 m increments.')

    @property
    def offset(self):
        return {'left':-1,'trail':0,'right':1}[self.mode]*self.spacing

    @property
    def label(self):
        return f'{self.mode.title()} {self.spacing} m'

def relative(s,o):
    a=radians(o.course)
    dx,dz=s.x-o.x,s.z-o.z
    return dx*sin(a)+dz*cos(a),dx*cos(a)-dz*sin(a)

class Join:
    """Stage lateral crossings aft of the leader. Re-evaluate from measured positions."""
    def __init__(self):
        self.stage='PLAN'
        self.side=0.

    def resume_side(self,form,s,o):
        # A brief loss of telemetry is not a side change. If we are still
        # alongside, let normal speed matching remove a modest overshoot.
        # Check two seconds of lateral motion to reject an imminent crossing.
        lane=form.offset
        front,right=relative(s,o)
        a=radians(o.course)
        lateral=s.vx*cos(a)-s.vz*sin(a)
        closing=s.vx*sin(a)+s.vz*cos(a)-o.speed
        if (lane and right*lane>0 and abs(right-lane)<=.5*abs(lane)
                and (right+2.*lateral)*lane>.25*lane*lane
                and abs(wrap(s.heading-o.course))<20.
                and front+4.*max(0.,closing)<200.):
            self.stage='FINAL'

    def aim(self,form,s,o):
        front,right=relative(s,o)
        a=radians(o.course)
        closing=s.vx*sin(a)+s.vz*cos(a)-o.speed
        predicted=front+max(0.,closing)*4.
        lane=form.offset
        # A side change begins with a retreat on the current side.
        if self.stage=='PLAN':
            if not lane and front < -60 and predicted < -42:
                self.stage='FINAL'
            elif lane and right*lane>0 and abs(right)>=min(.75*abs(lane),70.) and front<100:
                self.stage='FINAL'
            elif predicted < -135:
                self.stage='ALIGN' if lane else 'FINAL'
            else:
                self.stage='DROP BACK'
                self.side=copysign(max(105.,min(210.,abs(right))),right if abs(right)>4 else lane or 1.)
        if self.stage=='DROP BACK' and predicted < -135:
            self.stage='ALIGN' if lane else 'FINAL'
        if self.stage=='ALIGN':
            if predicted>-88 and (right*lane<=0 or abs(right)<50):
                self.stage='DROP BACK'
                self.side=copysign(115.,right if abs(right)>4 else lane)
            elif (abs(right-lane)<min(36.,abs(lane)*.22) and abs(wrap(s.heading-o.course))<9
                  and abs(closing)<14):
                self.stage='FINAL'
        if self.stage=='FINAL' and lane and right*lane<=0 and predicted>-100:
            self.stage='DROP BACK'
            # The Mac has just turned through our side. Even a one-frame
            # crossing puts us on the opposite side. Keep that side until
            # we are aft instead of aiming back through the leader.
            self.side=copysign(115.,-lane)
        if self.stage=='DROP BACK':
            return 200.,self.side
        if self.stage=='ALIGN':
            return 200.,lane
        return (0.,lane) if lane else (form.spacing,0.)

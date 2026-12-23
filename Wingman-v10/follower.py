"""SimplePlanes 2 trailing position using only observed telemetry."""
from collections import deque
from typing import NamedTuple
import math
from hold import clamp,wrap

class Observation(NamedTuple):
    t:float
    x:float
    z:float
    altitude:float
    course:float
    speed:float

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
    slot_altitude_m:float
    slot_vy_mps:float
    observed_turn_dps:float
    observed_accel_mps2:float
    slot_age_s:float

class Follower:
    def __init__(self,trail,s,flight,first):
        self.trail=trail
        self.flight=flight
        self.x0,self.z0,self.alt=s.x,s.z,s.altitude
        self.a=math.radians(first.course)
        self.game0=s.game
        self.bias=clamp(wrap(math.degrees(math.atan2(s.vx,s.vz))-s.heading),3)
        self.history=[]
        self.along=self.accel=self.rate=self.vy=self.distance=0.
        self.prev_alt=s.altitude
        # Replaced by actual pre-join history in from_track before any command.
        self.path=deque([(-trail,first._replace(t=first.t-trail/first.speed,x=s.x,z=s.z)),(0.,first)])

    @classmethod
    def from_track(cls,trail,s,flight,track):
        # Each distance is cumulative in the current continuous moving segment.
        end,first=track[-1]
        t0=first.t
        result=cls(trail,s,flight,first._replace(t=0.))
        result.path=deque((d-end,o._replace(t=o.t-t0)) for d,o in track)
        if len(result.path)<2 or result.path[0][0]>-trail:
            raise ValueError('Need more leader path before joining')
        result.prev_alt=s.altitude
        return result

    def step(self,s,obs):
        prev=self.path[-1][1]
        dt=obs.t-prev.t
        if not all(math.isfinite(x) for x in obs) or not 0<dt<=.21 or abs(s.game-self.game0-obs.t)>.0001:
            raise ValueError('Leader and game samples are out of sync')
        ds=math.hypot(obs.x-prev.x,obs.z-prev.z)
        if ds<=0 or ds>max(obs.speed,prev.speed)*dt*1.1+.1:
            raise ValueError('Unexpected leader position change')
        self.distance+=ds
        self.path.append((self.distance,obs))
        target=self.distance-self.trail
        while len(self.path)>2 and self.path[1][0]<=target:
            self.path.popleft()
        d0,left=self.path[0]
        d1,right=self.path[1]
        u=(target-d0)/(d1-d0)
        def between(a,b):return a+(b-a)*u
        x,z,y=between(left.x,right.x),between(left.z,right.z),between(left.altitude,right.altitude)
        course=wrap(left.course+u*wrap(right.course-left.course))
        age=obs.t-between(left.t,right.t)
        a=math.radians(course)
        dx,dz=s.x-x,s.z-z
        along=dx*math.sin(a)+dz*math.cos(a)
        side=dx*math.cos(a)-dz*math.sin(a)
        def smooth(old,new,tau):return old+(1-math.exp(-dt/tau))*(new-old)
        drift=clamp(wrap(math.degrees(math.atan2(s.vx,s.vz))-s.heading),3)
        self.bias=smooth(self.bias,drift,.9)
        self.along=smooth(self.along,along,.32)
        self.rate=smooth(self.rate,clamp(wrap(obs.course-prev.course)/dt,1.2),.45)
        self.accel=smooth(self.accel,clamp((obs.speed-prev.speed)/dt,.45),.5)
        self.vy=smooth(self.vy,clamp((y-self.prev_alt)/dt,4) if self.history else 0.,.22)
        self.prev_alt=y
        # Estimate the direction change from observed motion. The slot already
        # lags the leader by age seconds, so compensate only for the remainder.
        lead=min(3.5,obs.speed/34)
        if age>=lead:
            ahead=course+wrap(obs.course-course)*lead/age
        else:
            ahead=obs.course+self.rate*(lead-age)
        correction=clamp(math.degrees(math.atan2(side,6*obs.speed)),6.)
        steer=wrap(ahead-correction-self.bias)
        cmd=obs.speed+4.3*self.accel-clamp(self.along/9,2.0)
        cmd=max(self.flight.arm_low/3.6,min(self.flight.arm_high/3.6,cmd))
        return Sample(obs.t,obs.x,obs.z,obs.course,obs.speed*3.6,obs.altitude,
                      x,z,course%360,math.hypot(s.x-obs.x,s.z-obs.z),
                      along,side,math.hypot(dx,dz,s.altitude-y),steer%360,cmd*3.6,
                      self.distance,target,y,self.vy,self.rate,self.accel,age)

    def summary(self):
        h=self.history
        lines=[f'Multiplayer leader | trail {self.trail:g} m | observed motion only']
        if not h:return lines
        errors=[a.slot_error_m for a in h]
        lines.extend([f'3D slot error: mean {sum(errors)/len(h):.2f} m | max {max(errors):.2f} m | final {errors[-1]:.2f} m',
                      f'Final horizontal separation {h[-1].separation_m:.2f} m | along {h[-1].along_error_m:+.2f} m | lateral {h[-1].lateral_error_m:+.2f} m',
                      f'Mean absolute along error {sum(abs(a.along_error_m) for a in h)/len(h):.2f} m | lateral error {sum(abs(a.lateral_error_m) for a in h)/len(h):.2f} m',
                      f'Horizontal gap range {min(a.separation_m for a in h):.2f} to {max(a.separation_m for a in h):.2f} m',
                      f'Leader altitude range {min(a.leader_altitude_m for a in h):.1f} to {max(a.leader_altitude_m for a in h):.1f} m',
                      f'Leader speed range {min(a.leader_kmh for a in h):.1f} to {max(a.leader_kmh for a in h):.1f} km/h'])
        later=[a.slot_error_m for a in h if a.leader_time_s>=5]
        if later:lines.append(f'After 5 s: mean slot error {sum(later)/len(later):.2f} m | {100*sum(e<=25 for e in later)/len(later):.1f}% of samples within 25 m')
        return lines

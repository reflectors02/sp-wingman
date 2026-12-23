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
        self.path=deque()
        self.turn_sign=0
        self.bypass=0
        self.settled=None
        self.first_join=None
        self.phase='JOINING'

    @classmethod
    def from_track(cls,trail,s,flight,track):
        end,first=track[-1]
        result=cls(trail,s,flight,first._replace(t=0.))
        result.path=deque((d-end,o._replace(t=o.t-first.t)) for d,o in track)
        d,o=result.path[0]
        # Start steering immediately, even before the first full trail length.
        # Replace the short straight extension as soon as real samples arrive.
        if d>-trail:
            a=math.radians(o.course)
            extra=d+trail
            result.path.appendleft((-trail,o._replace(t=o.t-extra/max(1.,o.speed),
                x=o.x-extra*math.sin(a),z=o.z-extra*math.cos(a))))
        result.prev_alt=s.altitude
        return result

    def step(self,s,obs):
        prev=self.path[-1][1]
        dt=obs.t-prev.t
        if not all(math.isfinite(x) for x in obs) or not 0<dt<=.21 or abs(s.game-self.game0-obs.t)>.0001:
            raise ValueError('Leader and game samples are out of sync')
        ds=math.hypot(obs.x-prev.x,obs.z-prev.z)
        if ds<=0 or ds>max(obs.speed,prev.speed)*dt*1.32+.4:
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
        self.along=smooth(self.along,along,.32) if self.history else along
        self.rate=smooth(self.rate,clamp(wrap(obs.course-prev.course)/dt,3.0),.45)
        self.accel=smooth(self.accel,clamp((obs.speed-prev.speed)/dt,1.5),.75)
        self.vy=smooth(self.vy,clamp((y-self.prev_alt)/dt,9) if self.history else 0.,.22)
        self.prev_alt=y
        # Close on the moving trail point. Sign conventions are with respect
        # to the leader path, even when the Windows plane faces the other way.
        fwd_error=self.along
        course_error=wrap(s.heading+self.bias-course)
        actual_speed=math.hypot(s.vx,s.vz)
        delta=actual_speed*math.cos(math.radians(course_error))-obs.speed
        # Preserve a passing offset until the wingman falls behind the leader.
        projected=fwd_error+max(0.,delta)*5
        if projected>self.trail*.75 and not self.bypass:
            self.bypass=(1 if side>=0 else -1)
        elif projected<self.trail*.4:
            self.bypass=0
        margin=min(1.,max(0.,(projected-self.trail*.4)/(.45*self.trail))) if self.bypass else 0.
        offset=self.bypass*margin*170.
        # When far in front, give up forward progress with a wide turn.
        if self.bypass and fwd_error>450:
            offset+=self.bypass*min(1650.,(fwd_error-450)*1.15)
        cross=side-offset
        turn=math.degrees(math.atan2(-cross,max(470.,obs.speed*7.8)+max(0.,-fwd_error)*.58))
        turn=clamp(turn,62.)*min(1.,max(0.,(145.-abs(course_error))/60.))
        look=min(3.5,obs.speed/34)
        tangent=wrap(course+wrap(obs.course-course)*min(1.,look/max(.01,age))
                     +self.rate*max(0.,look-age))
        required=wrap(tangent+turn-self.bias-s.heading)
        if abs(required)>165 and self.turn_sign:required=self.turn_sign*165.
        if abs(required)>12:self.turn_sign=1 if required>0 else -1
        steer=wrap(s.heading+required)

        # Slow down early when approaching the trail from far behind.
        # Compensate for motion spent correcting the lateral offset.
        base=obs.speed+3.7*self.accel
        closing=clamp(-fwd_error/14.,36.)
        if closing<0:closing=max(-28.,closing)
        lateral=min(19.,abs(cross)/40.) if fwd_error<70 else 0.
        cmd=base+closing+lateral
        if abs(course_error)>55:
            cmd=min(cmd,max(76.,min(obs.speed,84.)))
        cmd=max(max(69.,self.flight.arm_low/3.6),min(self.flight.arm_high/3.6,cmd))
        error=math.hypot(dx,dz,s.altitude-y)
        if self.phase=='IN FORMATION':
            if error>110 or abs(course_error)>18:
                self.phase='REJOINING'
                self.settled=None
        elif error<55 and abs(course_error)<10 and abs(delta)<8:
            if self.settled is None:self.settled=obs.t
            if obs.t-self.settled>=1.:
                self.phase='IN FORMATION'
                if self.first_join is None:self.first_join=obs.t
        else:self.settled=None
        self.height_offset=margin*85.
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

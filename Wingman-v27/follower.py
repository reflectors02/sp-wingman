"""SimplePlanes 2 formation positions using only observed telemetry."""
from collections import deque
from typing import NamedTuple
import math
from hold import clamp,wrap
from formation import Formation,Join
from sport import TurnPlan
from braking import capture_speed
from recovery import Rollout

class Observation(NamedTuple):
    t:float
    x:float
    z:float
    altitude:float
    course:float
    speed:float
    # Live roster velocity. Historical observations and tests can omit it.
    vertical:float=0.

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
    formation:str
    spacing_m:int
    maneuver:str
    response:str
    slot_turn_dps:float
    preview_vy_mps:float
    turn_lead_dps:float
    turn_trail_m:float
    capture_correction_kmh:float

class Follower:
    def __init__(self,trail,s,flight,first):
        self.fast=False
        self.turn_plan=TurnPlan()
        self.rollout=Rollout()
        self.slot_rate=0.
        self.preview_vy=0.
        self.courses=deque()
        self.local_rate=0.
        self.slot_heights=deque(maxlen=32)
        self.trail=trail
        self.form=Formation('trail',int(trail))
        self.join=Join()
        self.join.stage='FINAL'
        self.last_aim=None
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
        if d>-300:
            a=math.radians(o.course)
            extra=d+300
            result.path.appendleft((-300,o._replace(t=o.t-extra/max(1.,o.speed),
                x=o.x-extra*math.sin(a),z=o.z-extra*math.cos(a))))
        result.prev_alt=s.altitude
        return result

    def select(self,form,reset=False):
        if form==self.form and not reset:return
        self.form=form
        self.turn_plan.reset()
        self.rollout.reset()
        self.join=Join()
        self.last_aim=None
        self.bypass=self.turn_sign=0
        self.settled=None
        self.phase='REJOINING' if self.history else 'JOINING'

    def reacquire(self,s,track,*,same_leader=False):
        # Rebase the fresh path onto the replay clock. Rebuild all filters
        # and control targets even when the approach can stay on this side.
        fresh=type(self).from_track(self.trail,s,self.flight,track)
        offset=s.game-self.game0
        fresh.path=deque((d,o._replace(t=o.t+offset)) for d,o in fresh.path)
        for key in ('game0','history','first_join','x0','z0','alt','a'):
            setattr(fresh,key,getattr(self,key))
        fresh.fast=self.fast
        fresh.select(self.form,reset=True)
        if (same_leader and self.history and self.join.stage=='FINAL' and
                self.phase in ('JOINING','REJOINING','IN FORMATION')):
            prev=self.history[-1]
            if (0.<offset-prev.leader_time_s<=6. and prev.maneuver=='FINAL' and
                    (prev.formation,prev.spacing_m)==(self.form.mode,self.form.spacing) and
                    (prev.lateral_error_m+self.form.offset)*self.form.offset>0):
                fresh.join.resume_side(self.form,s,fresh.path[-1][1])
        fresh.phase='REJOINING'
        return fresh

    def step(self,s,obs,*,max_step=.21):
        prev=self.path[-1][1]
        dt=obs.t-prev.t
        if not all(math.isfinite(x) for x in obs) or not 0<dt<=max_step or abs(s.game-self.game0-obs.t)>.0001:
            raise ValueError('Leader and game samples are out of sync')
        ds=math.hypot(obs.x-prev.x,obs.z-prev.z)
        if ds>max(obs.speed,prev.speed)*dt*1.32+.4:
            raise ValueError('Unexpected leader position change')
        self.distance+=ds
        if ds==0:
            self.path[-1]=(self.distance,obs)
        else:self.path.append((self.distance,obs))
        # Keep enough trail to support changing spacing in flight.
        while len(self.path)>2 and self.path[1][0]<=self.distance-300:
            self.path.popleft()
        def point(back,lane):
            if not back:
                x,z,y=obs.x,obs.z,obs.altitude
                course,age=obs.course,0.
            else:
                target=self.distance-back
                it=iter(self.path)
                d0,left=next(it)
                for d1,right in it:
                    if d1>=target:break
                    d0,left=d1,right
                u=(target-d0)/(d1-d0) if d1>d0 else 0.
                def between(a,b):return a+(b-a)*u
                x,z,y=between(left.x,right.x),between(left.z,right.z),between(left.altitude,right.altitude)
                course=wrap(left.course+u*wrap(right.course-left.course))
                age=obs.t-between(left.t,right.t)
            a=math.radians(course)
            x+=lane*math.cos(a)
            z-=lane*math.sin(a)
            dx,dz=s.x-x,s.z-z
            return x,z,y,course,age,dx*math.sin(a)+dz*math.cos(a),dx*math.cos(a)-dz*math.sin(a)
        lane=self.form.offset
        back=0. if lane else self.form.spacing
        target=self.distance-back
        x,z,y,course,age,along,side=point(back,lane)
        gb,gl=self.join.aim(self.form,s,obs)
        _,_,gy,gcourse,gage,ga,gs=point(gb,gl)
        changed=self.last_aim!=(gb,gl)
        if changed:
            self.bypass=0
            self.last_aim=(gb,gl)
        def smooth(old,new,tau):return old+(1-math.exp(-dt/tau))*(new-old)
        drift=clamp(wrap(math.degrees(math.atan2(s.vx,s.vz))-s.heading),3)
        self.bias=smooth(self.bias,drift,.9)
        self.along=smooth(self.along,ga,.32) if self.history and not changed else ga
        # Filter course changes over several SP2 frames. Never differentiate
        # a slot jump caused by the player changing position or spacing.
        if changed:
            self.courses.clear()
            self.local_rate=0.
            self.slot_heights.clear()
            self.slot_rate=0.
            self.turn_plan.rate_mean=0.
            self.turn_plan.trail=0.
        tracking=self.fast and self.phase not in ('MANUAL','RECOVERING','WAITING FOR MAC')
        if not tracking:self.turn_plan.reset()
        if changed or dt>.21 or not tracking:self.rollout.reset()
        if tracking:self.rollout.observe(s,dt)
        preview=gcourse
        if self.fast and gb>0:
            preview=point(max(0.,gb-.85*obs.speed),0.)[3]
        local_course=math.degrees(math.atan2(s.vx,s.vz))
        if dt>.21:
            self.courses.clear()
            if self.fast:self.rate=self.slot_rate=0.
        self.courses.append((obs.t,obs.course,preview,local_course))
        while len(self.courses)>2 and self.courses[1][0]<obs.t-.24:
            self.courses.popleft()
        if self.fast and obs.speed>1:
            then,first,aim,prior_heading=self.courses[0]
            span=obs.t-then
            if span>=.075:
                self.rate=smooth(self.rate,wrap(obs.course-first)/span,.14)
                self.slot_rate=smooth(self.slot_rate,wrap(preview-aim)/span,.14)
                self.local_rate=smooth(self.local_rate,wrap(local_course-prior_heading)/span,.14)
            else:self.local_rate=0.
        else:
            self.slot_rate=0.
            self.rate=smooth(self.rate,clamp(wrap(obs.course-prev.course)/dt,3.0),.45)
        self.accel=smooth(self.accel,clamp((obs.speed-prev.speed)/dt,1.5),.75)
        # In Sport, preserve rapid changes in slot height. Reset the
        # derivative when the user selects a new formation.
        # Only compare heights from the same slot and continuous game time.
        # The Mac reports instantaneous vy. Check its sign and consistency
        # against the recent slope. Trail follows the delayed path instead.
        if self.fast:
            if changed or dt>.21:
                self.slot_heights.clear()
                self.vy=0.
            self.slot_heights.append((obs.t,y))
            while len(self.slot_heights)>2 and self.slot_heights[1][0]<=obs.t-.18:
                self.slot_heights.popleft()
            then,old_y=self.slot_heights[0]
            span=obs.t-then
            if span>0.:
                slope=(y-old_y)/span
                direct=(not back and obs.vertical*slope>0. and
                        abs(obs.vertical-slope)<.30*abs(slope)+3.)
                self.vy=smooth(self.vy,obs.vertical if direct else slope,.13)
        else:
            self.slot_heights.clear()
            climb=clamp((y-self.prev_alt)/dt,9.) if self.history else 0.
            self.vy=smooth(self.vy,climb,.22)
        self.prev_alt=y
        # A Trail slot is behind the Mac. Read a short segment near the
        # front of that recorded stretch to see dives AND pullouts early.
        # Use a slope in game time, never a difference across a slot switch.
        ahead=self.vy
        if self.fast and back and not changed and obs.speed>1.:
            near=max(0.,back-1.35*obs.speed)
            far=min(back,near+.38*obs.speed)
            _,_,yn,_,an,_,_=point(near,0.)
            _,_,yf,_,af,_,_=point(far,0.)
            if af-an>=.14:
                ahead=(yn-yf)/(af-an)
        self.preview_vy=(smooth(self.preview_vy,ahead,.12)
                         if self.fast and back and not changed else self.vy)
        # Close on the moving trail point. Sign conventions are with respect
        # to the leader path, even when the Windows plane faces the other way.
        fwd_error=self.along
        course_error=wrap(s.heading+self.bias-gcourse)
        actual_speed=math.hypot(s.vx,s.vz)
        # On a right turn the inside (right) aircraft travels a shorter arc.
        pace=(obs.speed-math.radians(self.rate)*gl if self.fast else
              obs.speed-clamp(math.radians(self.rate)*gl,.18*obs.speed))
        delta=actual_speed*math.cos(math.radians(course_error))-pace
        # Preserve a passing offset until the wingman falls behind the leader.
        projected=fwd_error+max(0.,delta)*5
        if not gl and projected>gb*.75 and not self.bypass:
            self.bypass=(1 if side>=0 else -1)
        elif projected<gb*.4:
            self.bypass=0
        margin=min(1.,max(0.,(projected-gb*.4)/(.45*gb))) if self.bypass else 0.
        offset=self.bypass*margin*170.
        # When far in front, give up forward progress with a wide turn.
        if self.bypass and fwd_error>450:
            offset+=self.bypass*min(1650.,(fwd_error-450)*1.15)
        cross=gs-offset
        # The steering target moves while the game aircraft rolls back
        # toward level. Allow for sideways motion during that delay in
        # ALIGN and DROP BACK as well as during final formation capture.
        span=max(470.,obs.speed*(6. if self.fast else 7.8))+max(0.,-fwd_error)*.58
        aim_cross=cross
        if self.fast:
            sideways=actual_speed*math.sin(math.radians(course_error))
            approach=max(0.,min(1.,(abs(cross)-35.)/75.,(95.-abs(course_error))/40.,
                                (abs(sideways)-10.)/20.))
            # Dampen the incoming correction before crossing the slot.
            # Never turn away when already moving away from it.
            if sideways*cross<0:
                aim_cross+=clamp(sideways*2.8*approach,abs(cross))
        turn=math.degrees(math.atan2(-aim_cross,span))
        turn=clamp(turn,62.)*min(1.,max(0.,(145.-abs(course_error))/60.))
        look=min(3.5,obs.speed/34)
        tangent=wrap(gcourse+wrap(obs.course-gcourse)*min(1.,look/max(.01,gage))
                     +self.rate*max(0.,look-gage))
        if self.fast:
            # Existing trail history previews the upcoming bend. A side slot
            # turns now, while a trailing slot reaches that bend later.
            tangent=wrap(gcourse+wrap(obs.course-gcourse)*min(1.,.22/max(.01,gage)))
        steer_rate=self.slot_rate
        if self.fast and lane and self.join.stage=='DROP BACK':
            # When the leader changes direction quickly, the 200 m aft
            # aim point can still be on the old bend. Keep the drop-back
            # speed goal but avoid chasing that bend through a reversal.
            blend=max(0.,min(1.,(abs(self.rate)-5.)/5.))
            tangent=wrap(tangent+blend*wrap(obs.course-tangent))
            steer_rate+=blend*(self.rate-steer_rate)
            if turn*self.rate<0:turn+=blend*(clamp(turn,6.)-turn)
        if self.fast:
            # Estimate the heading still to come while rolling from the
            # observed bank to the bank needed for the moving target.
            # In this game right bank is negative. Keep normal matching
            # on a steady bend and ease off before heading overshoots.
            speed=max(45.,actual_speed)
            desired=math.degrees(math.atan(speed*math.radians(steer_rate)/9.81))
            turning=self.local_rate
            bank_change=abs(s.bank+desired)
            horizon=min(2.1,.24+bank_change/35.)
            fade=max(0.,min(1.,(abs(s.bank)-12.)/25.))
            tangent=wrap(tangent+clamp((steer_rate-turning)*horizon,16.)*fade)
            if lane and self.join.stage=='FINAL':
                # In the rotating side formation, being behind the slot
                # creates sideways drift even at matching headings. Allow
                # for some of it before the leader reverses or rolls out.
                drift=math.degrees(math.atan2(math.radians(self.rate)*fwd_error,speed))
                tangent=wrap(tangent+clamp(.65*drift,10.))
        required=wrap(tangent+turn-self.bias-s.heading)
        if abs(required)>165 and self.turn_sign:required=self.turn_sign*165.
        if abs(required)>12:self.turn_sign=1 if required>0 else -1
        steer=wrap(s.heading+required)

        lead=trail=0.
        if self.fast and self.join.stage=='FINAL':
            lead=self.turn_plan.lead(dt,steer_rate,required,s.bank)
            steer_rate+=lead
            if lane:
                trail=self.turn_plan.give_room(dt,lane,self.rate,course_error,
                                              obs.speed,along,side)
                # Keep power available when the slot is already climbing
                # away. Otherwise allow a trailing margin without braking
                # just to create distance. Metrics use the original slot.
                climb=max(0.,min(1.,self.vy/3.,(y-s.altitude)/8.))
                trail*=1.-climb
                fwd_error+=min(trail,max(0.,-fwd_error))

        # The course at the live Mac is the end of known Trail history.
        # Estimate remaining rotation from that course, independently of
        # the temporary lateral passing offset. Preserve the offset itself.
        if (tracking and back and self.join.stage=='FINAL' and abs(ga)<.50*gb
                and not changed and dt<=.21 and obs.speed>1. and len(self.courses)>=3
                and obs.t-self.courses[0][0]>=.12):
            steer_rate=self.rollout.anticipate(s.bank,self.local_rate,steer_rate,
                self.rate,wrap(obs.course-local_course),wrap(gcourse-local_course),gage,gs)

        # Slow down early when approaching the trail from far behind.
        # Compensate for motion spent correcting the lateral offset.
        base=pace+3.7*self.accel
        closing=clamp(-fwd_error/14.,36.)
        if closing<0:closing=max(-28.,closing)
        lateral=min(19.,abs(cross)/40.) if fwd_error<70 else 0.
        if self.fast:
            if lane and self.join.stage in ('ALIGN','DROP BACK'):
                # Keep steering for the aft point while crossing. Once
                # behind and well onto the chosen side, start bringing
                # the throttle back up before switching to FINAL.
                right=side+lane
                if right*lane>0 and abs(right)>min(70.,abs(lane)*.75) and along<-85.:
                    blend=max(0.,min(1.,(abs(right)-40.)/35.,(-along-80.)/55.))
                    closing+=blend*(min(10.,-along/14.)-closing)
            elif fwd_error<0.:
                # Catch up faster at medium range but leave room to slow
                # down. Avoid accelerating for distance already covered.
                closing=min(-fwd_error/10.,36.,math.sqrt(-1.9*fwd_error))
            lateral=min(lateral,abs(aim_cross)/40.,max(0.,-fwd_error/18.))
        cmd=base+closing+lateral
        correction=0.
        if self.fast:
            if self.join.stage=='FINAL' and not self.bypass:
                before=cmd
                cmd=capture_speed(cmd,s,obs.speed,gcourse,along,side,self.rate,y-s.altitude,self.vy,lane=lane)
                correction=(before-cmd)*3.6
            cmd=self.turn_plan.pace(dt,cmd,obs.speed,course_error,fwd_error)
        else:
            if abs(course_error)>55:
                cmd=min(cmd,max(76.,min(obs.speed,84.)))
            cmd=max(.72*obs.speed,cmd)
        error=math.hypot(along,side,s.altitude-y)
        tight=bool(lane) or back<140
        band=min(30.,self.form.spacing*.35) if tight else 55.
        if self.join.stage!='FINAL':
            self.phase='REPOSITIONING'
            self.settled=None
        elif self.phase=='IN FORMATION':
            if error>2*band or abs(course_error)>18:
                self.phase='REJOINING'
                self.settled=None
        elif self.phase in ('MANUAL','RECOVERING','WAITING FOR MAC'):
            self.settled=None
        elif error<band and abs(course_error)<10 and abs(delta)<8:
            if self.settled is None:self.settled=obs.t
            if obs.t-self.settled>=1.:
                self.phase='IN FORMATION'
                if self.first_join is None:self.first_join=obs.t
        else:self.settled=None
        self.height_offset=margin*85.
        if self.phase=='REPOSITIONING' and self.join.stage=='FINAL':self.phase='JOINING'
        return Sample(obs.t,obs.x,obs.z,obs.course,obs.speed*3.6,obs.altitude,
                      x,z,course%360,math.hypot(s.x-obs.x,s.z-obs.z),
                      along,side,error,steer%360,cmd*3.6,
                      self.distance,target,y,self.vy,self.rate,self.accel,age,self.form.mode,self.form.spacing,self.join.stage,
                      "Sport" if self.fast else "Classic",steer_rate,self.preview_vy,lead,trail,correction)

    def summary(self):
        h=self.history
        lines=[f'Multiplayer leader | final request {self.form.label} | observed motion only']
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

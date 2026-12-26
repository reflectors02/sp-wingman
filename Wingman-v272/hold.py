"""Flight hold and Wingman Probe v0.3 packet decoding. No OS input here."""
import math
from collections import deque
from altitude import PitchTrim,fraction
from recovery import DivePower
from sport_pitch import VerticalResponse,bank_for_motion,turn_priority,descending_turn,TurnCompletion
from dataclasses import dataclass

@dataclass(frozen=True)
class Frame:
    seq:int
    game:float
    x:float
    y:float
    z:float
    vx:float
    vy:float
    vz:float
    altitude:float
    pitch:float
    bank:float
    heading:float
    throttle:float
    pitch_input:float
    roll_input:float
    yaw_input:float

    @property
    def speed(self):
        return math.hypot(self.vx,self.vy,self.vz)

    @classmethod
    def parse(cls,raw):
        v=raw.decode('ascii').strip().split('|')
        if len(v)!=17 or v[0]!='WM3':
            raise ValueError('No active v0.3 flight, paused or wrong packet format')
        result=cls(int(v[1]),*map(float,v[2:]))
        if not all(math.isfinite(f) and abs(f)<1e10 for f in vars(result).values()):
            raise ValueError('Invalid numeric data')
        if (abs(result.bank)>180.1 or abs(result.pitch)>90.1 or abs(result.heading)>360.1
            or not -.001<=result.throttle<=1.001 or abs(result.y-result.altitude)>2
            or max(abs(result.pitch_input),abs(result.roll_input),abs(result.yaw_input))>1.01):
            raise ValueError('Unexpected game axes or coordinates')
        return result

    @classmethod
    def csv(cls,r):
        return cls(int(r['sequence']),float(r['game_s']),*[float(r[k]) for k in list(cls.__annotations__)[2:]])

def wrap(angle):
    return (angle+180)%360-180

def clamp(x,limit):
    return max(-limit,min(x,limit))

@dataclass(frozen=True)
class FlightProfile:
    name: str

HELLCAT=FlightProfile("F6F Hellcat")

def discontinuity(a,b,*,max_step=.20,max_seq=6):
    dt=b.game-a.game
    seq=b.seq-a.seq
    if not 1<=seq<=max_seq:return f'Packet sequence change {seq:+d} (expected 1 to {max_seq})'
    if not 0<dt<=max_step:return f'Game clock step {dt*1000:.1f} ms (expected >0 and <={max_step*1000:.0f})'
    dist=math.dist((a.x,a.y,a.z),(b.x,b.y,b.z))
    limit=b.speed*dt*1.65+12
    if dist>limit:return f'Position jump {dist:.2f} m (limit {limit:.2f} m)'
    if abs(b.speed-a.speed)>=12:return f'Speed jump {b.speed-a.speed:+.2f} m/s'
    return ''

def continuous(a,b):
    return not discontinuity(a,b)

@dataclass(frozen=True)
class Tap:
    axis:str
    direction:int
    seconds:float


class RollResponse:
    """Estimate SP2 bank motion per second of measured roll input.

    The game ramps the axis on press and release. Integrate the actual
    reading across a tap, including its tail. A dropped key or an opposing
    input must never count as evidence that longer presses are needed.
    """
    def __init__(self):
        self.samples=deque(maxlen=5)
        self.gain=163.
        self.direction=0

    def start(self,s,rate,direction,duration):
        self.direction=direction
        self.start_game=s.game
        self.start_bank=s.bank
        self.start_rate=rate
        self.wait=duration+.15
        self.area=0.

    def observe(self,prev,s,rate):
        if not self.direction:return
        dt=s.game-prev.game
        age=s.game-self.start_game
        if (not 0.<dt<=.18 or age>self.wait+.60 or self.direction*s.roll_input<-.08):
            self.direction=0
            return
        self.area+=self.direction*.5*(prev.roll_input+s.roll_input)*dt
        if age<self.wait or abs(s.roll_input)>.055:return
        direction,self.direction=self.direction,0
        if self.area<.05:return
        # Allow for motion still settling at either end of the interval.
        travel=direction*(wrap(self.start_bank-s.bank)+.12*(rate-self.start_rate))
        observed=travel/self.area
        if not 14.<=observed<=260.:return
        self.samples.append(observed)
        if len(self.samples)>=2:
            # Every recent sample must support the slower response. A
            # faster observation immediately scales the next press back.
            self.gain=max(28.,min(163.,max(self.samples)*1.12))


class Hold:
    """A bounded pulse controller. Timestamped targets are captured once per test."""
    def __init__(self,s,flight=HELLCAT,turn=0):
        self.flight=flight
        self.alt=s.altitude
        if turn not in (-8,0,8):raise ValueError("Choose -8, 0 or +8 degrees")
        self.initial_heading=s.heading
        self.turn=turn
        self.hdg=wrap(s.heading+turn)
        self.filtered_vy=s.vy
        self.spd=s.speed
        self.prev=s
        self.roll_rate=self.pitch_rate=self.accel=0.
        self.due={'roll':0.,'pitch':0.,'throttle':0.}
        self.free=0.
        self.fast=False
        self.turn_rate=0.
        self.slot_course_deg=None
        self.course_error=0.
        self.mac_rate=0.
        self.completion=TurnCompletion()
        self.track_rate=self.track_span=0.
        self.turn_guard=self.turn_pull=0.
        self.crest_guard=self.crest_pull=self.turn_focus=self.dive_push=0.
        self.support=0.
        self.request_bank=s.bank
        self.request_vy=s.vy
        self.climb_assist=0.
        self.slot_alt=None
        self.climb_power=0.
        self.recovering_height=False
        self.following=False
        self.link_hold=False
        self.slot_vy=0.
        self.preview_vy=None
        self.trim=PitchTrim()
        self.vertical=VerticalResponse()
        self.roll_response=RollResponse()
        self.power=DivePower()
        self.unwind=0.
        self.horizontal_accel=0.
        self.pitch_demand=0.
        self.roll_demand=0.
        self.next_power=0.

    def vertical_target(self,s,alt):
        """SP2 vertical speed request. Positive alt means we are below the slot."""
        if self.fast and self.following and not self.link_hold:
            ahead=self.slot_vy if self.preview_vy is None else self.preview_vy
            return self.vertical.target(s,alt,self.slot_vy,ahead,self.filtered_vy)
        normal=clamp(.24*alt+self.slot_vy,11. if self.following else 9.)
        if self.following and normal>0:
            normal=min(normal,.12*s.speed)
            # A long vertical rejoin can outlast the horizontal join.
            # Blend in extra climb only when well below a steady or
            # rising slot. Ease back into the old trim close to the slot.
            deficit=max(0.,min(1.,(alt-60.)/140.))
            steady=max(0.,min(1.,1.+self.slot_vy/8.))
            normal+=deficit*steady*max(0.,.18*s.speed-normal)
        return normal

    def errors(self,s):
        return self.alt-s.altitude,wrap(self.hdg-s.heading),self.spd-s.speed

    def climb_throttle(self,s,vy,demand):
        """Adjust the signed speed-loop demand during an uphill rejoin."""
        self.climb_power=0.
        if not self.following or vy<=0. or self.spd<=0.:
            return demand
        # Ignore the temporary passing offset. Taper back to ordinary
        # spacing control as the real slot comes within reach.
        below=(self.alt if self.slot_alt is None else self.slot_alt)-s.altitude
        need=max(0.,min(1.,(below-60.)/160.,vy/8.))
        # A slow or failed pullout can leave us low and at idle when
        # the horizontal speed loop is trying to brake. Keep some power
        # in reserve while measured climb still falls short. Ignore the
        # bypass offset and never use this during a requested descent.
        reserve=.55*max(0.,min(1.,(below-20.)/60.,vy/6.,
                              (self.trim.shortfall-3.)/7.,(vy-self.filtered_vy)/6.))
        if not need and not reserve:return demand
        # Navigation sets a horizontal pace. Do not count upward motion
        # as excess closing speed. Keep the option to slow a large overrun.
        excess=math.hypot(s.vx,s.vz)/self.spd-1.
        boost=max(0.,min(1.,(vy-self.filtered_vy)/8.))
        taper=max(0.,min(1.,(.40-excess)/.32))
        self.climb_power=max(reserve,need*(.60+.32*boost)*taper)
        short=self.climb_power-s.throttle
        if short>.025:
            return max(demand,min(9.,short*32.))
        if demand<0. and ((self.climb_power>0. and short>-.06) or excess<(.02+.23*boost)*need):
            return 0.
        return demand

    def update(self,s,t):
        """Single-key scheduling for solo hold and single-axis simulations."""
        taps=self._plan(s,t,(),False)
        return taps[0] if taps else None

    def commands(self,s,t,blocked=()):
        """Plan independent taps. Blocked axes are held or awaiting feedback."""
        return self._plan(s,t,set(blocked),True)

    def keep_pitch(self,direction):
        """Check an ongoing press against the newest measured SP2 motion."""
        if direction*self.pitch_demand<=0.:return False
        if direction>0 and (self.turn_focus or self.turn_pull or self.support):return True
        # Account for movement that continues while the axis recenters.
        approaching=max(0.,direction*self.vertical.acceleration)
        return direction*self.pitch_demand>.22*approaching

    def _track_motion(self,s,dt):
        """Signed local course rate in game time. Positive means turning right."""
        a=self.prev
        if not (0.<dt<=.21 and min(math.hypot(s.vx,s.vz),math.hypot(a.vx,a.vz))>1.):
            self.track_rate=self.track_span=0.
            return
        # Look at where the game plane is moving, even when its nose
        # points elsewhere. Use a signed angle across the 359/0 boundary.
        delta=math.degrees(math.atan2(a.vz*s.vx-a.vx*s.vz,a.vz*s.vz+a.vx*s.vx))
        self.track_span+=dt
        # Normalize the initial filter weights. A fresh handback can
        # arrive halfway through a turn that is already matching well.
        weight=math.expm1(-dt/.18)/math.expm1(-self.track_span/.18)
        self.track_rate+=weight*(delta/dt-self.track_rate)

    def _turn_pitch(self,s,desired_bank,hdg,alt,pitch):
        """Share pitch between a requested descent and an underperforming turn."""
        if self.turn_focus>0.:
            # Removing climb with W unloads this steep turn. Blend toward
            # an S pulse without weakening a stronger climb command.
            self.turn_guard=self.turn_focus
            self.turn_pull=self.turn_focus
            rate=max(abs(self.turn_rate),self.completion.rate)
            lag=max(0.,rate-math.copysign(1.,desired_bank)*self.track_rate)
            pull=6.+math.hypot(s.vx,s.vz)*math.radians(lag)*.62
            return max(pitch,min(0.,pitch)*(1.-self.turn_focus)+pull*self.turn_focus)
        if (self.track_span<.12 or self.request_vy>=0. or pitch>0.
            or self.recovering_height or self.link_hold):
            return pitch
        # Require a steep, aligned bank. A turn reversal or a roll
        # back to level releases the correction even before the wings move.
        direction=math.copysign(1.,desired_bank)
        bank=-direction*s.bank
        demand=direction*self.turn_rate
        if demand<=0.:demand=direction*hdg/(2.7+abs(hdg)/70.)
        lag=demand-direction*self.track_rate
        strength=fraction(min((bank-40.)/14.,(87.-bank)/10.,
                              (abs(desired_bank)-42.)/13.,(demand-3.)/4.,
                              (lag-1.5)/(.40*max(1.,demand))))
        if not strength:return pitch
        # In a hard bank a long W tap can actually reverse the turn.
        # Fade it even when the requested descent is much faster than
        # measured. Keep the original altitude target for the rollout.
        self.turn_guard=strength
        pitch*=1.-strength
        # A small S tap is allowed only once the dive is established.
        # Ease off if we're getting too high or the turn catches up.
        sinking=fraction((-self.filtered_vy-max(3.,-.20*self.request_vy))/8.)
        self.turn_pull=strength*sinking*fraction((120.+alt)/80.)
        return pitch+8.*self.turn_pull

    def _plan(self,s,t,blocked,parallel):
        dt=s.game-self.prev.game
        self.turn_guard=self.turn_pull=0.
        self.crest_guard=self.crest_pull=self.turn_focus=self.dive_push=self.pitch_demand=0.
        self.unwind=self.power.adjustment=0.
        self._track_motion(s,dt)
        if dt>0:
            # Positive commanded right roll reduces the bank field in this SP2 capture.
            k=1-math.exp(-dt/.085)
            self.roll_rate+=k*(-wrap(s.bank-self.prev.bank)/dt-self.roll_rate)
            self.pitch_rate+=k*((s.pitch-self.prev.pitch)/dt-self.pitch_rate)
            self.filtered_vy+=(1-math.exp(-dt/.065))*(s.vy-self.filtered_vy)
            self.accel+=(1-math.exp(-dt/.45))*((s.speed-self.prev.speed)/dt-self.accel)
        else:self.filtered_vy=s.vy
        sport=self.fast and self.following and not self.link_hold
        if sport:
            self.vertical.observe(self.prev,s,dt)
            if 0.<dt<=.21:
                delta=math.hypot(s.vx,s.vz)-math.hypot(self.prev.vx,self.prev.vz)
                self.horizontal_accel+=(1.-math.exp(-dt/.45))*(delta/dt-self.horizontal_accel)
            else:self.horizontal_accel=0.
        else:
            self.vertical.clear()
            self.power.reset()
            self.horizontal_accel=0.
        if parallel and sport:
            self.roll_response.observe(self.prev,s,self.roll_rate)
        elif self.roll_response.direction:
            self.roll_response.direction=0
        self.prev=s
        alt,hdg,spd=self.errors(s)
        target_vy=self.vertical_target(s,alt)
        self.request_vy=target_vy
        if self.following:
            self.trim.update(dt,target_vy,self.filtered_vy,s.bank,alt,self.fast)
        if not parallel and t<self.free:return []
        sink=self.slot_vy-self.filtered_vy
        if sport:
            # Use the measured change in direction of travel and the full
            # slot rate. The correction is applied before converting to bank.
            if alt<5. or sink<3.:self.recovering_height=False
            elif alt>25. and sink>11. and abs(s.bank)>30.:self.recovering_height=True
            brake=fraction(min((sink-9.)/15.,(alt+sink*3.6)/55.,
                               (target_vy-self.filtered_vy-7.)/12.))
            recovery=max(float(self.recovering_height),brake,fraction(self.vertical.recovery/9.))
            desired_bank=bank_for_motion(math.hypot(s.vx,s.vz),self.turn_rate,
                       hdg,self.track_rate,target_vy-self.filtered_vy,recovery)
        else:
            self.recovering_height=False
            desired_bank=clamp(3.6*hdg,30 if self.following else 12)
        if (sport and not self.recovering_height and not self.link_hold and
                self.track_span>=.12 and self.request_vy> -7. and
                (self.preview_vy is None or self.preview_vy>=-1.)):
            side=math.copysign(1.,desired_bank)
            self.turn_focus=turn_priority(-side*s.bank,abs(desired_bank),side*hdg,
                    side*self.turn_rate,side*self.track_rate,-alt,self.filtered_vy,self.slot_vy)
        if (sport and not self.recovering_height and self.track_span>=.12
                and self.vertical.recovery<=0. and (self.slot_vy<0. or
                (self.preview_vy is not None and self.preview_vy< -1.))):
            # The stick still needs to pull through a steep bank when
            # the upcoming vertical path switches from climb to descent.
            side=math.copysign(1.,desired_bank)
            above=s.altitude-(self.slot_alt if self.slot_alt is not None else self.alt)
            self.crest_pull,self.crest_guard=descending_turn(-side*s.bank,abs(desired_bank),side*hdg,
                    side*self.turn_rate,side*self.track_rate,above,self.filtered_vy,
                    self.slot_vy,target_vy)
            self.turn_focus=max(self.turn_focus,self.crest_pull)
        self.course_error=0.
        if self.slot_course_deg is not None:
            self.course_error=wrap(self.slot_course_deg-math.degrees(math.atan2(s.vx,s.vz)))
        if (sport and self.slot_course_deg is not None and self.track_span>=.12
                and not self.recovering_height and self.vertical.recovery<=0.):
            above=s.altitude-(self.slot_alt if self.slot_alt is not None else self.alt)
            self.completion.update(dt,s.bank,desired_bank,hdg,self.course_error,
                                   self.turn_rate,self.mac_rate,self.track_rate,above,
                                   self.filtered_vy,self.slot_vy,target_vy)
            self.turn_focus=max(self.turn_focus,self.completion.pull)
        else:self.completion.reset()
        roll=desired_bank+s.bank-.20*self.roll_rate
        self.roll_demand=roll
        # The Hellcat's nose swings through level before its vertical speed settles.
        # Its recorded 153 ms taps often changed vy by 10-14 m/s. Use the
        # observed motion to avoid pulling up again during an established climb.
        self.request_bank=-desired_bank
        pitch=target_vy-self.filtered_vy
        # Suppress extra lift requests on roll-out or while already
        # climbing above the target.
        projected=abs(s.bank-.24*self.roll_rate)
        steep=max(0.,min(1.,(projected-22.)/35.)) if sport else 0.
        # In a rapid descending turn let the bank supply the initial
        # descent. Avoid a large opposite tap that would unwind the turn.
        avoid_push=sport and steep>.45 and -10.<pitch<0 and target_vy< -8 and self.filtered_vy<0
        if avoid_push:pitch=max(pitch,-1.)
        self.support=0. if avoid_push else steep*max(0.,min(1.,(pitch+3.)/6.))
        if self.support>0:
            pitch+=self.support*4.5
        dive=sport and target_vy< -12. and pitch< -5.
        pull=sport and pitch>5. and (self.filtered_vy< -12. or target_vy>12.)
        # SP2 can confirm every S input while the plane keeps losing
        # height. Measure progress from vy, independent of key receipt.
        # This climb assist is separate from braking an excessive descent.
        self.climb_assist=0.
        if self.following and alt>0. and target_vy>0.:
            lag=target_vy-self.filtered_vy
            self.climb_assist=max(0.,min(1.,(lag-4.)/16.,target_vy/5.,
                                         (alt+max(0.,-self.filtered_vy))/25.))
        # The F6F responds gradually to short throttle taps. Avoid waiting
        # for a large speed error, but ease off as speed starts converging.
        tracking=self.following
        if sport:
            spd=self.spd-math.hypot(s.vx,s.vz)
            speed=self.power.update(dt,self.spd,spd,self.horizontal_accel,self.filtered_vy)
        else:speed=spd-(4.7 if tracking else 2.3)*self.accel
        speed=self.climb_throttle(s,target_vy,speed)
        threshold=.90 if tracking else 2.2
        candidates=[]
        # For short taps the game ramps the axis up then down. The resulting
        # angle scales roughly with the square of the tap length.
        if (t>=self.due['roll'] and abs(roll)>1.85 and 'roll' not in blocked
                and (not parallel or abs(s.roll_input)<=.055)):
            cap=.165 if sport else .105
            scale=816.
            if sport and parallel:
                gain=self.roll_response.gain
                scale=5.*gain
                cap=.210+.055*max(0.,min(1.,(88.-gain)/45.))
                if len(self.roll_response.samples)>=2 and abs(self.turn_rate)>1.:
                    # Keep rolling into large turns on slow game aircraft.
                    # Recheck remaining travel on every fresh report.
                    cap=max(cap,.50*abs(roll)/gain)
            duration=min(cap,max(.042,math.sqrt(abs(roll)/scale)*.81))
            if (sport and parallel and len(self.roll_response.samples)>=2
                    and 28.<abs(s.bank)<88. and s.bank*roll>0.
                    and abs(self.track_rate)>4.
                    and abs(roll)>.45*abs(s.bank)):
                # Stay on the opposite roll key through a big bank change.
                # Limit the extension to the travel toward wings-level.
                # pilot.review_inputs renews it from fresh feedback only.
                travel=min(abs(s.bank),abs(roll))
                self.unwind=max(0.,.86*travel/gain-duration)
                duration+=self.unwind
            candidates.append((abs(roll)/4,'roll',roll,duration))
        if self.following:
            pitch+=self.trim.applied
        if sport:
            pitch=self._turn_pitch(s,desired_bank,hdg,alt,pitch)
            guard=max(self.crest_guard,self.completion.guard)
            if guard and pitch<0.:
                pitch*=1.-guard
                self.turn_guard=max(self.turn_guard,guard)
            if self.turn_guard:dive=dive and pitch< -5.
        self.pitch_demand=pitch
        if (t>=self.due['pitch'] and abs(pitch)>1.35 and 'pitch' not in blocked
                and (not parallel or abs(s.pitch_input)<=.055)):
            scale=150/max(105,min(180,s.speed))
            pulse=.82*scale*math.sqrt(abs(pitch)/500)
            cap=.100+.025*self.turn_pull*fraction((abs(s.bank)-60.)/10.)
            if self.link_hold and pitch>0 and self.filtered_vy<0:
                cap+=.080*max(0.,min(1.,(pitch-4.)/16.))
            cap+=.080*self.climb_assist
            if dive:cap+=.035*min(1.,(-pitch-5.)/15.)
            if self.turn_focus and pitch>0.:
                # A deep bank needs continued pull even after the climb
                # has slowed. Estimate pressure from horizontal curvature.
                side=math.copysign(1.,desired_bank)
                rate=max(abs(self.turn_rate),self.completion.rate)
                rate+=.30*max(0.,rate-side*self.track_rate)
                lateral=math.hypot(s.vx,s.vz)*math.radians(rate)
                turn_time=self.turn_focus*math.sqrt(max(0.,lateral-6.)*.007)
                if self.crest_pull or self.completion.pull:
                    # Sustain the pull as the course changes. The live
                    # session rechecks this demand on every matched frame.
                    turn_time*=1.+max(self.crest_pull,self.completion.pull)*1.35
                cap=max(cap,turn_time)
                pulse=max(pulse,turn_time)
            if pull:cap=max(cap,.100+.080*min(1.,(pitch-5.)/16.))
            if pitch>0 and self.support:
                cap=max(cap,.100+.080*self.support)
                pulse=max(pulse,cap*.85)
            if self.following and pitch>0:
                cap=max(cap,.100+min(.080,.012*self.trim.applied))
                if self.trim.extra>0.:
                    cap=max(cap,.180+.085*self.trim.extra)
            duration=min(cap,max(.045,pulse))
            if sport and not self.turn_guard and (pull or dive or self.climb_assist):
                sign=1 if pitch>0 else -1
                adaptive=self.vertical.pressure(target_vy-self.filtered_vy,s.bank,sign)
                if adaptive>duration:
                    if sign<0:self.dive_push=1.-duration/adaptive
                    duration=adaptive
            candidates.append((abs(pitch)/3+2*self.support,'pitch',pitch,duration))
        # During a turn, roll and pitch no longer veto catch-up throttle.
        # Retain the dive check and the legacy single-key priority policy.
        delay_up=sport and not parallel and speed>0 and self.climb_power<=s.throttle and (
                  self.recovering_height or (abs(desired_bank)>38 and (abs(roll)>13 or sink>5.)))
        # While recovering, avoid cutting power merely because an
        # accelerating plane is projected to overshoot. Retain braking
        # when the measured speed is already well above the command.
        delay_cut=self.climb_assist>.25 and speed<0. and spd>=-4.
        if 'throttle' not in blocked and not delay_up and not delay_cut and t>=self.due['throttle'] and abs(speed)>threshold and not (
                (speed>0 and s.throttle>=.99) or (speed<0 and s.throttle<=.01)):
            duration=min(.16,max(.072,.048+.014*abs(speed))) if tracking else min(.128,.054+.005*abs(speed))
            priority=min(2.4,abs(speed)/(4 if tracking else 6))
            # Give a low-power climb occasional access to the single
            # key between pitch taps, even if roll is also demanding it.
            if (not parallel and speed>0. and self.climb_power-s.throttle>.12 and t>=self.next_power
                    and t<self.due['pitch'] and abs(roll)<40.):
                priority=max(priority,abs(roll)/4+.1)
            candidates.append((priority,'throttle',speed,duration))
        if not candidates:return []
        if not parallel:candidates=[max(candidates)]
        taps=[]
        for _,axis,val,duration in candidates:
            direction=1 if val>0 else -1
            if not parallel:
                rest=.115
                if axis=='pitch' and tracking and val>0:
                    rest-=.060*self.trim.extra
                self.free=t+duration+rest
            if axis=='roll':
                # The measured axis guard also waits for the game to
                # recenter after a longer press before changing direction.
                rest=(.16 if parallel else .175) if sport else .36
                self.due[axis]=t+duration+rest
                if parallel and sport:
                    self.roll_response.start(s,self.roll_rate,direction,duration)
            elif axis=='pitch':
                interval=.52-.10*max(self.support,self.climb_assist)
                if dive or pull or (self.link_hold and pitch>8. and self.filtered_vy<0.):interval=.42
                if self.turn_focus and val>0.:interval=min(interval,.52-.12*self.turn_focus)
                if pull and pitch>15.:interval=.38
                self.due[axis]=t+max(interval,duration+.20)
            else:
                self.due[axis]=t+duration+(.22 if tracking else .74)
                if val>0:self.next_power=t+.95
            taps.append(Tap(axis,direction,duration))
        return taps

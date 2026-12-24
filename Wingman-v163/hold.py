"""Flight hold and Wingman Probe v0.3 packet decoding. No OS input here."""
import math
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

def discontinuity(a,b):
    dt=b.game-a.game
    seq=b.seq-a.seq
    if not 1<=seq<=6:return f'Packet sequence change {seq:+d} (expected 1 to 6)'
    if not 0<dt<=.20:return f'Game clock step {dt*1000:.1f} ms (expected >0 and <=200)'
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
        self.support=0.
        self.climb_assist=0.
        self.slot_alt=None
        self.climb_power=0.
        self.recovering_height=False
        self.following=False
        self.slot_vy=0.
        self.preview_vy=None

    def vertical_target(self,s,alt):
        """SP2 vertical speed request. Positive alt means we are below the slot."""
        normal=clamp(.24*alt+self.slot_vy,11. if self.following else 9.)
        if self.following and normal>0:
            normal=min(normal,.12*s.speed)
            # A long vertical rejoin can outlast the horizontal join.
            # Blend in extra climb only when well below a steady or
            # rising slot. Ease back into the old trim close to the slot.
            deficit=max(0.,min(1.,(alt-60.)/140.))
            steady=max(0.,min(1.,1.+self.slot_vy/8.))
            normal+=deficit*steady*max(0.,.18*s.speed-normal)
        if not (self.fast and self.following):
            return normal
        ahead=self.slot_vy if self.preview_vy is None else self.preview_vy
        # Keep the steady-flight trim. Blend in the upcoming path as it
        # steepens. A large accumulated height error must not overpower
        # a reversal in the recorded path.
        mix=max(0.,min(1.,(max(abs(self.slot_vy),abs(ahead))-5.)/9.))
        path=.2*self.slot_vy+.8*ahead
        correction=clamp(.27*alt,12.)
        if ahead-self.slot_vy>12. and ahead>=-5. and self.filtered_vy< -10.:
            path=max(path,ahead)
            correction=max(0.,correction)
        # Taper the extra dive authority near game sea level. No terrain
        # information is available and this never gates activation.
        reserve=max(11.,math.sqrt(6.*max(0.,s.altitude-55.)))
        down=min(55.,.48*s.speed,reserve)
        up=min(32.,.30*s.speed)
        request=normal+mix*(max(-down,min(up,path+correction))-normal)
        # Start braking if the Windows plane is already sinking faster
        # than the taper allows, including after the slot levels off.
        excess=-self.filtered_vy-reserve
        if excess>0.:
            request=max(request,min(0.,-reserve+2.5*excess))
        return request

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
        if not need:return demand
        # Navigation sets a horizontal pace. Do not count upward motion
        # as excess closing speed. Keep the option to slow a large overrun.
        excess=math.hypot(s.vx,s.vz)/self.spd-1.
        boost=max(0.,min(1.,(vy-self.filtered_vy)/8.))
        taper=max(0.,min(1.,(.40-excess)/.32))
        self.climb_power=need*(.60+.32*boost)*taper
        short=self.climb_power-s.throttle
        if short>.025:
            return max(demand,min(9.,short*32.))
        if demand<0. and ((self.climb_power>0. and short>-.06) or excess<(.02+.23*boost)*need):
            return 0.
        return demand

    def update(self,s,t):
        dt=s.game-self.prev.game
        if dt>0:
            # Positive commanded right roll reduces the bank field in this SP2 capture.
            k=1-math.exp(-dt/.085)
            self.roll_rate+=k*(-wrap(s.bank-self.prev.bank)/dt-self.roll_rate)
            self.pitch_rate+=k*((s.pitch-self.prev.pitch)/dt-self.pitch_rate)
            self.filtered_vy+=(1-math.exp(-dt/.065))*(s.vy-self.filtered_vy)
            self.accel+=(1-math.exp(-dt/.45))*((s.speed-self.prev.speed)/dt-self.accel)
        else:self.filtered_vy=s.vy
        self.prev=s
        if t<self.free: return None
        alt,hdg,spd=self.errors(s)
        desired_bank=clamp(3.6*hdg,30 if self.following else 12)
        sport=self.fast and self.following
        if sport:
            # Match the game simulator's turn response directly, then
            # correct residual heading error. SP2 reports right bank negative.
            rate=math.radians(self.turn_rate)
            bank=math.degrees(math.atan(math.hypot(s.vx,s.vz)*rate/9.81))
            desired_bank=clamp(bank+3.8*hdg,60.)
        # The Hellcat lost height in sustained banks while v1.4 ran out
        # of pitch authority. Use actual vertical motion relative to the
        # moving slot so a deliberate descent is not treated as a climb.
        sink=clamp(self.slot_vy,32.)-self.filtered_vy
        if not sport or alt<5. or sink<3.:
            self.recovering_height=False
        elif alt>25. and sink>11. and abs(s.bank)>30:
            self.recovering_height=True
        if self.recovering_height:
            desired_bank=clamp(desired_bank,40.)
        roll=desired_bank+s.bank-.20*self.roll_rate
        # The Hellcat's nose swings through level before its vertical speed settles.
        # Its recorded 153 ms taps often changed vy by 10-14 m/s. Use the
        # observed motion to avoid pulling up again during an established climb.
        target_vy=self.vertical_target(s,alt)
        self.request_bank=-desired_bank
        self.request_vy=target_vy
        pitch=target_vy-self.filtered_vy
        # Suppress extra lift requests on roll-out or while already
        # climbing above the target.
        projected=abs(s.bank-.24*clamp(self.roll_rate,70.))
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
        # Do not add lift while the requested path is descending.
        self.climb_assist=0.
        if self.following and alt>0. and target_vy>0.:
            lag=target_vy-self.filtered_vy
            self.climb_assist=max(0.,min(1.,(lag-4.)/16.,target_vy/5.,
                                         (alt+max(0.,-self.filtered_vy))/25.))
        # The F6F responds gradually to short throttle taps. Avoid waiting
        # for a large speed error, but ease off as speed starts converging.
        tracking=self.following
        speed=spd-(4.7 if tracking else 2.3)*self.accel
        speed=self.climb_throttle(s,target_vy,speed)
        threshold=.90 if tracking else 2.2
        candidates=[]
        # For short taps the game ramps the axis up then down. The resulting
        # angle scales roughly with the square of the tap length.
        if t>=self.due['roll'] and abs(roll)>1.85:
            candidates.append((abs(roll)/4,'roll',roll,min(.165 if sport else .105,max(.042,math.sqrt(abs(roll)/816)*.81))))
        if t>=self.due['pitch'] and abs(pitch)>1.35:
            scale=150/max(105,min(180,s.speed))
            pulse=.82*scale*math.sqrt(abs(pitch)/500)
            cap=.100
            cap+=.080*self.climb_assist
            if dive:cap+=.035*min(1.,(-pitch-5.)/15.)
            if pull:cap=max(cap,.100+.080*min(1.,(pitch-5.)/16.))
            if pitch>0 and self.support:
                cap=max(cap,.100+.080*self.support)
                pulse=max(pulse,cap*.85)
            candidates.append((abs(pitch)/3+2*self.support,'pitch',pitch,min(cap,max(.045,pulse))))
        # Avoid competing Shift taps while rolling hard or recovering
        # from excess sink. A late throttle increase cannot fix the turn.
        delay_up=sport and speed>0 and self.climb_power<=s.throttle and (self.recovering_height or
                 (target_vy< -18. and spd<5.) or
                 (abs(desired_bank)>38 and (abs(roll)>13 or sink>5.)))
        # While recovering, avoid cutting power merely because an
        # accelerating plane is projected to overshoot. Retain braking
        # when the measured speed is already well above the command.
        delay_cut=self.climb_assist>.25 and speed<0. and spd>=-4.
        if not delay_up and not delay_cut and t>=self.due['throttle'] and abs(speed)>threshold and not (
                (speed>0 and s.throttle>=.99) or (speed<0 and s.throttle<=.01)):
            duration=min(.16,max(.072,.048+.014*abs(speed))) if tracking else min(.128,.054+.005*abs(speed))
            candidates.append((min(2.4,abs(speed)/(4 if tracking else 6)),'throttle',speed,duration))
        if not candidates: return None
        _,axis,val,duration=max(candidates)
        self.free=t+duration+.115
        self.due[axis]=t+duration+{'roll':.36,'pitch':.39,'throttle':.74}[axis]
        if sport and axis=='roll':self.due[axis]=t+duration+.175
        if axis=='pitch':
            interval=.52-.10*max(self.support,self.climb_assist)
            if dive or pull:interval=.42
            if pull and pitch>15.:interval=.38
            self.due[axis]=t+interval
        if tracking and axis=='throttle':self.due[axis]=t+duration+.22
        return Tap(axis,1 if val>0 else -1,duration)

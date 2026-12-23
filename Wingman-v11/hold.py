"""Flight hold and Wingman Probe v0.3 packet decoding. No OS input here."""
import math,json
from pathlib import Path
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
    arm_low: float
    arm_high: float
    stop_low: float
    stop_high: float
    drift: float | None = None

    @property
    def band(self):
        return f'{self.arm_low:g}-{self.arm_high:g} km/h'

# Display limits in km/h, keep telemetry and all controller math in SI.
def read_speed(path=Path(__file__).with_name("speed.json")):
    raw=json.loads(path.read_text(encoding="utf-8-sig"))
    names=("minimum_kmh","maximum_kmh","extra_margin_after_F8_kmh")
    if not isinstance(raw,dict) or set(raw)!=set(names):
        raise ValueError("Check the three field names in speed.json")
    low,high,margin=[raw[k] for k in names]
    if not all(type(x) in (float,int) and math.isfinite(x) for x in (low,high,margin)):
        raise ValueError("Use finite numeric speeds in speed.json")
    if not 0 < low < high or margin<0:
        raise ValueError("Need 0 < minimum < maximum and nonnegative margin in speed.json")
    return FlightProfile("F6F Hellcat",low,high,max(0,low-margin),high+margin)

try:
    HELLCAT=read_speed()
except (ValueError,OSError,OverflowError) as exc:
    raise SystemExit(f"Cannot load speed.json. {exc}") from exc
ORIGINAL = FlightProfile("Original v0.4",810,1314,720,1404,126)
PROFILES = {"hellcat":HELLCAT, "original":ORIGINAL}

def readiness(s,flight=HELLCAT):
    kph=3.6*s.speed
    if not flight.arm_low-1e-6<=kph<=flight.arm_high+1e-6:
        return ('Accelerate to ' if kph<flight.arm_low else 'Slow to ')+flight.band
    if abs(s.bank)>24: return f'Level off: bank {s.bank:+.1f} deg exceeds +/-24'
    if abs(s.pitch)>14: return f'Level off: pitch {s.pitch:+.1f} deg exceeds +/-14'
    active=[f'{axis} {val:+.3f}' for axis,val in
            [('pitch',s.pitch_input),('roll',s.roll_input),('yaw',s.yaw_input)] if abs(val)>.05]
    if active:return 'Center controls: '+', '.join(active)+' (limit +/-0.05)'
    return ''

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
        self.following=False
        self.slot_vy=0.

    def errors(self,s):
        return self.alt-s.altitude,wrap(self.hdg-s.heading),self.spd-s.speed

    def limits(self,s):
        _,h,v=self.errors(s)
        if abs(s.bank)>(43 if self.following else 32) or abs(s.pitch)>19: return 'Attitude outside test range'
        kph=s.speed*3.6
        if not self.flight.stop_low-1e-6 <= kph <= self.flight.stop_high+1e-6:
            return f'Speed {kph:.1f} km/h outside {self.flight.stop_low:g}-{self.flight.stop_high:g} km/h'
        if self.flight.drift is not None and abs(v)*3.6>self.flight.drift+1e-6:
            return f'Speed drift exceeds {self.flight.drift:g} km/h'
        if not self.following and abs(h)>15: return f'Heading drift {h:+.1f} deg exceeds +/-15'
        return ''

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
        roll=desired_bank+s.bank-.20*self.roll_rate
        # The Hellcat's nose swings through level before its vertical speed settles.
        # Its recorded 153 ms taps often changed vy by 10-14 m/s. Use the
        # observed motion to avoid pulling up again during an established climb.
        if self.flight!=ORIGINAL:
            target_vy=clamp(.24*alt+self.slot_vy,11. if self.following else 9.)
            if self.following and target_vy>0:
                target_vy=min(target_vy,max(0.,(s.speed-67)*.42))
            pitch=target_vy-self.filtered_vy
        else:
            # Flight path comes from motion. Pitch can move before vertical velocity does.
            path=math.degrees(math.atan2(s.vy,math.hypot(s.vx,s.vz)))
            goal=math.degrees(math.atan2(clamp(.23*alt,21),s.speed))
            pitch=goal-path-.82*(s.pitch-path-.42)-.18*self.pitch_rate
        # The F6F responds gradually to short throttle taps. Avoid waiting
        # for a large speed error, but ease off as speed starts converging.
        tracking=self.following and self.flight!=ORIGINAL
        speed=spd-(4.7 if tracking else 2.3)*self.accel
        threshold=.90 if tracking else 2.2
        candidates=[]
        # For short taps the game ramps the axis up then down. The resulting
        # angle scales roughly with the square of the tap length.
        if t>=self.due['roll'] and abs(roll)>1.85:
            candidates.append((abs(roll)/4,'roll',roll,min(.105,max(.042,math.sqrt(abs(roll)/816)*.81))))
        if self.flight!=ORIGINAL:
            if t>=self.due['pitch'] and abs(pitch)>1.35:
                scale=150/max(105,min(180,s.speed))
                pulse=.82*scale*math.sqrt(abs(pitch)/500)
                candidates.append((abs(pitch)/3,'pitch',pitch,min(.100,max(.045,pulse))))
        elif t>=self.due['pitch'] and abs(pitch)>.40:
            candidates.append((abs(pitch),'pitch',pitch,min(.153,max(.049,math.sqrt(abs(pitch)/109)*.84))))
        if t>=self.due['throttle'] and abs(speed)>threshold and not (
                (speed>0 and s.throttle>=.99) or (speed<0 and s.throttle<=.01)):
            duration=min(.16,max(.072,.048+.014*abs(speed))) if tracking else min(.128,.054+.005*abs(speed))
            candidates.append((min(2.4,abs(speed)/(4 if tracking else 6)),'throttle',speed,duration))
        if not candidates: return None
        _,axis,val,duration=max(candidates)
        self.free=t+duration+.115
        self.due[axis]=t+duration+{'roll':.36,'pitch':.39,'throttle':.74}[axis]
        if axis=='pitch' and self.flight!=ORIGINAL:
            self.due[axis]=t+.52
        if tracking and axis=='throttle':self.due[axis]=t+duration+.22
        return Tap(axis,1 if val>0 else -1,duration)

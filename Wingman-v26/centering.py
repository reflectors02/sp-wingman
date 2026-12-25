"""Learn a repeatable keyboard resting position from the Windows game."""
from dataclasses import replace

AXES=('pitch','roll','yaw')
LIMIT=.12
PITCH_LIMIT=.35
SPAN=.01
SECONDS=2.
PITCH_SPAN=.005
PITCH_SECONDS=4.


def readings(s):
    return s.pitch_input,s.roll_input,s.yaw_input


def describe(values,threshold=0.):
    return ', '.join(f'{axis} {value:+.2%}' for axis,value in zip(AXES,values)
                     if abs(value)>threshold)


def outside(values):
    pitch,roll,yaw=map(abs,values)
    if pitch>PITCH_LIMIT:return 'center pitch (above 35%)'
    if max(roll,yaw)>LIMIT:return 'center roll and yaw (above 12%)'
    if pitch>LIMIT and max(roll,yaw)>.05:
        return 'center roll and yaw for pitch calibration'
    return ''


class Centering:
    def __init__(self):
        self.zero=(0.,0.,0.)
        self.extended_center=False
        self.events=[]
        self.cancel()

    def cancel(self):
        self.start=None
        self.last=None
        self.elapsed=0.
        self.extended=False
        self.count=0

    def corrected(self,s):
        # A larger pitch offset earns a narrow, local neutral band only.
        # Never turn the entire range between the offset and zero into a dead zone.
        if not any(self.zero):return s
        values=readings(s)
        def centered(v,z,extended):
            if not z:return v
            if abs(v)>(PITCH_LIMIT if extended else LIMIT):return v
            return 0. if abs(v-z)<=(.01 if extended else .02) else v
        fixed=tuple(centered(v,z,i==0 and self.extended_center)
                    for i,(v,z) in enumerate(zip(values,self.zero)))
        if fixed==values:return s
        return replace(s,pitch_input=fixed[0],roll_input=fixed[1],yaw_input=fixed[2])

    def sample(self,m,now):
        # Session verifies the local player, focus, keys, active flight
        # and fresh telemetry first. Calibration itself never presses a key.
        s=m.frame
        values=readings(s)
        floor=.04 if self.start else .05
        if outside(values) or max(map(abs,readings(self.corrected(s))))<=floor:
            self.cancel()
            return
        g=s.game-m.skew
        if self.last:
            wall,game,seq,key=self.last
            # Two roster packets can refer to the same nearest Probe sample.
            # Count it only once. It cannot keep the freshness timer alive.
            if (m.flight_key==key and m.probe_seq==seq and abs(g-game)<1e-5 and
                    0<=now-wall<=.14):
                return
            if (m.flight_key!=key or not 0<now-wall<=.14 or not 0<g-game<=.14 or
                    m.probe_seq<=seq):
                self.cancel()
        large=abs(values[0])>LIMIT
        if self.start:
            low=tuple(map(min,self.low,values))
            high=tuple(map(max,self.high,values))
            extended=large or self.extended
            span=PITCH_SPAN if extended else SPAN
            # Once pitch crosses 12%, apply the longer check to the whole
            # window. A brief dip below 12% cannot shorten it.
            if (any(b-a>span+1e-10 for a,b in zip(low,high)) or
                    (extended and max(map(abs,low[1:]+high[1:]))>.05)):
                self.cancel()
            else:
                self.low,self.high=low,high
                self.extended=extended
        if self.start is None:
            self.start=now,g
            self.low=self.high=values
            self.extended=large
        self.count+=1
        self.last=now,g,m.probe_seq,m.flight_key
        wall,game=now-self.start[0],g-self.start[1]
        self.elapsed=min(wall,game)
        if abs(wall-game)>.12:
            self.cancel()
        elif self.elapsed>=self.duration and self.count>=12*self.duration:
            self.extended_center=self.extended
            self.zero=tuple((a+b)/2 if max(abs(a),abs(b))>.05 else 0.
                            for a,b in zip(self.low,self.high))
            self.events.append(f'Game {s.game:.2f} s | keyboard center | '+describe(self.zero)+
                               f' | {self.count} samples in {self.elapsed:.2f} s')
            self.events=self.events[-8:]
            self.cancel()

    @property
    def duration(self):
        return PITCH_SECONDS if self.extended else SECONDS

    def reason(self,s,threshold=.05):
        values=readings(self.corrected(s))
        active=describe(values,threshold)
        if not active:return ''
        why=outside(readings(s))
        if why:return 'Game input '+active+' | '+why
        if self.start:
            kind='steady pitch' if self.extended else 'steady offset'
            return f'Game input {active} | checking {kind} {self.elapsed:.1f}/{self.duration:.1f}s'
        return 'Game input '+active+' | waiting for center'

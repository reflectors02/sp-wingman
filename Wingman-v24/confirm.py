"""Use normal game controls to identify a Probe without a reliable local marker."""
from windows_keys import VK


class Confirm:
    # Axis values use the signs reported by the installed SimplePlanes 2 Probe.
    controls=(('KeyA','KeyD'),('KeyS','KeyW'),('Control','Shift'))

    def __init__(self):
        self.reset()

    def reset(self):
        self.key=self.last=self.previous=None
        self.active={}
        self.evidence={}
        self.ok=False
        self.message='Focus Windows and fly normally'

    def valid(self,m):
        return self.ok and self.key==m.key

    def observe(self,m,kb):
        s=m.frame
        t=s.game
        if self.key!=m.key or self.last is not None and not 0<t-self.last<=.2:
            self.reset()
        if self.valid(m):
            self.last=t
            return False
        if not kb.focused() and not kb.select_game():
            self.reset()
            return False
        self.key,self.last=m.key,t
        self.evidence={k:v for k,v in self.evidence.items() if t-v<45}
        inputs=(s.roll_input,s.pitch_input,s.throttle)
        for i,(neg,pos) in enumerate(self.controls):
            down,up=kb.down(VK[neg]),kb.down(VK[pos])
            sign=int(up)-int(down)
            if down and up:
                self.active.pop(i,None)
                continue
            if not sign:
                self.active.pop(i,None)
                continue
            if self.previous is None:continue
            if i not in self.active or self.active[i][0]!=sign:
                self.active[i]=(sign,t,self.previous[i])
            direction,started,initial=self.active[i]
            change=direction*(inputs[i]-initial)
            if change<(-.01 if i==2 else -.15):
                self.reset()
                self.message='Control mismatch. Check the Windows Probe.'
                return False
            if .10<=t-started<=1.0:
                if i==2 and change>.01 or i!=2 and abs(initial)<.06 and direction*inputs[i]>.08:
                    self.evidence[i,direction]=t
        self.previous=inputs
        self.message=f'Checking normal flight controls ({len(self.evidence)}/2)'
        # Require two distinct control directions plus a return to neutral.
        if len(self.evidence)>=2 and not self.active and max(abs(v) for v in inputs[:2])<.05:
            self.ok=True
            self.message='Controls verified'
            return True
        return False

"""SimplePlanes 2 Sport response during a bend exit and a diving rejoin."""
import math
from altitude import fraction


class Rollout:
    """Estimate how much more the PC will turn while it rolls through level.

    Inputs use SP2's bank sign (positive left) and course sign (positive
    right). Angles passed as differences are wrapped upstream. No samples
    beyond the current Mac observation are needed.
    """
    def __init__(self):
        self.reset()

    def reset(self):
        self.gain=30.
        self.previous=None
        self.adjustment=0.
        self.seconds=0.

    def observe(self,s,dt):
        prev=self.previous
        self.previous=s
        self.adjustment=self.seconds=0.
        if prev is None or not 0.<dt<=.21:return
        # Estimate full-input roll speed from sustained, aligned motion.
        # Ignore the start and tail of a keypress and wraps through inverted.
        if prev.roll_input*s.roll_input<=.36 or abs(s.bank)>89.:return
        axis=.5*(prev.roll_input+s.roll_input)
        gain=(prev.bank-s.bank)/(dt*axis)
        if 10.<gain<260.:
            self.gain+=(1.-math.exp(-dt/.45))*(gain-self.gain)

    def anticipate(self,bank,turning,rate,leader,remaining,error,age,lateral):
        """Unwind the upcoming Trail bend only when the PC can finish it."""
        self.adjustment=self.seconds=0.
        side=-math.copysign(1.,bank)
        progress=side*turning
        demand=side*rate
        newest=side*leader
        # A steady bend or an aircraft still trying to catch up with the
        # slot must keep its bank. Avoid predicting across a heading wrap.
        if (age<.20 or not 25.<abs(bank)<88. or progress<5. or demand<=0.
                or abs(remaining)>70. or side*error>5.):return rate
        # Account for the ramp, pauses and recentering of the game axis.
        # A bend can still build after we start to unwind the bank.
        self.seconds=.16+abs(bank)/(.62*self.gain)
        peak=max(demand,progress)
        travel=.52*peak*self.seconds
        easing=fraction((peak-newest-1.5)/4.)
        budget=fraction((travel-side*remaining)/4.)
        fit=fraction(min((progress-5.)/3.,(45.-abs(lateral))/30.,
                         (5.-side*error)/4.,(abs(bank)-25.)/10.))
        # Briefly counter the residual rotation. Fade with the difference
        # between local and leader rate, never amplify a turn reversal.
        weight=easing*budget*fit
        self.adjustment=-side*(demand+min(4.,.4*progress))*weight
        return rate+self.adjustment


class DivePower:
    """Predict horizontal speed relative to a moving target during descent."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.last=None
        self.trend=self.adjustment=0.

    def update(self,dt,target,error,acceleration,vy):
        normal=error-4.7*acceleration
        if self.last is None or not 0.<dt<=.21:
            self.trend=0.
        else:
            # Sport pace is slew-limited to 12 m/s per game second.
            delta=(target-self.last)/dt
            if abs(delta)>12.01:self.trend=0.
            else:self.trend+=(1.-math.exp(-dt/.45))*(delta-self.trend)
        self.last=target
        self.adjustment=0.
        if acceleration<=0. or error<=0. or vy>=-8.:return normal
        # During the pullout the horizontal component grows rapidly even
        # at constant total speed. The old long forecast could cut power
        # all the way to idle while falling behind an accelerating target.
        # Use a shorter forecast of actual convergence. Restore the full
        # braking forecast as the speed deficit closes or the target slows.
        weight=fraction(min((-vy-8.)/12.,(error-1.)/6.,(self.trend+4.)/4.))
        closing=max(0.,acceleration-max(0.,self.trend))
        revised=error-1.35*closing
        self.adjustment=weight*(revised-normal)
        return normal+self.adjustment

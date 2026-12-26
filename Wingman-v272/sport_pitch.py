"""Motion matching for the SP2 Sport controller. Time is measured in game seconds."""
import math
from altitude import fraction


def turn_priority(bank, requested, error, rate, progress, above, vy, path):
    """Share pitch with a level or climbing turn that still needs more pull."""
    projected=above+1.25*max(0.,vy-path)
    return fraction(min((bank-38.)/15.,(90.-bank)/5.,
                        (requested-43.)/14.,(error-2.)/8.,
                        (rate-4.)/4.,(rate-progress)/3.,
                        path+1.,(46.-projected)/24.))


def bank_for_motion(speed, rate, hdg, progress, vy_error, recovery):
    """Aim lift into the requested course change, using the SP2 sign convention.

    Rate combines slot motion, alignment and a small measured response term.
    atan2 chooses an upright bank continuously, even for very large errors.
    Reduce the lateral share when a pullout needs more vertical response.
    """
    align=hdg/(2.7+abs(hdg)/70.)
    follow=rate+align
    if follow*rate>0.:
        follow+=.18*(rate-progress)
    lateral=speed*math.radians(follow)
    support=9.81
    if vy_error>0.:
        support+=vy_error*(.4+.48*recovery)
    elif rate*follow>0.:
        support/=1.+(-vy_error)*.009
    return math.degrees(math.atan2(lateral,support))


class VerticalResponse:
    """Estimate SP2 pitch response from sustained input on each axis sign.

    Baselines cover the period before seeing a usable W or S response.
    Reject transients, stale samples, inverted flight and unconfirmed inputs.
    The learned gains affect response timing and stopping distance, never
    the magnitude of the measured slot motion.
    """
    def __init__(self):
        self.gain={-1:30.,1:40.}
        self.samples={-1:0,1:0}
        self.clear()
        self.raw=0.
        self.recovery=0.
        self.closing=0.

    def clear(self):
        self.sign=0
        self.start=None
        self.acceleration=0.

    def observe(self,prev,s,dt):
        if not 0.<dt<=.21:
            self.clear()
            return
        self.acceleration+=(1.-math.exp(-dt/.13))*((s.vy-prev.vy)/dt-self.acceleration)
        effort=-s.pitch_input
        if abs(effort)<.60 or abs(s.bank)>30.:
            self.start=None
            self.sign=0
            return
        sign=1 if effort>0. else -1
        if self.sign!=sign or self.start is None:
            self.start=s
            self.sign=sign
            return
        # A short tap can still be moving the nose after release. Wait
        # through the onset transient and accept only a change of this sign.
        if s.game-self.start.game<.16:return
        observed=sign*self.acceleration/(abs(effort)*math.cos(math.radians(s.bank)))
        value=self.gain[sign]
        if .25*value<observed<2.5*value:
            self.gain[sign]+=(1.-math.exp(-dt/.8))*(observed-value)
            self.samples[sign]+=1

    def target(self,s,alt,slot,ahead,vy):
        # Side slots follow live motion. Trail anticipates the recorded
        # slope at the next point. Pull out on a reversal in that path.
        path=slot+.80*(ahead-slot)
        pullout=ahead-slot>12. and ahead>=-5. and vy< -10.
        if pullout:path=max(path,ahead)
        # Close vertical separation in addition to matching the slot's vy.
        # Soften the catch-up term on long joins and while closing rapidly.
        # This correction never scales down the leader's rate at zero error.
        closing=max(0.,math.copysign(1.,alt)*(vy-path))
        debt=abs(alt)
        catch=.25*debt
        budget=math.sqrt(max(0.,2.*self.gain[-1 if alt>0. else 1]*.18*debt))
        extra=catch*budget/math.hypot(catch,budget) if debt else 0.
        extra/=1.+.85*closing/(debt+5.)
        # A departure from far above or below a level flight should still
        # leave the game plane enough forward motion to join the formation.
        if s.speed>0.:extra/=math.hypot(1.,extra/(s.speed*.42))
        self.closing=math.copysign(extra,alt)
        if pullout:self.closing=max(0.,self.closing)
        self.raw=path+self.closing
        # Estimate how much altitude remains for arresting descent. This
        # uses the game's sea-level reference, not a terrain measurement.
        # Reserve input-release and roll-out time, then use the observed
        # upward gain with a duty allowance for the keyboard.
        response=self.gain[1]*.27
        lag=.85+abs(math.sin(math.radians(s.bank)))*.65
        # Space for delayed game inputs during a fast descent. Goes to
        # zero as the dive ends so this never imposes a minimum altitude.
        buffer=.60*s.speed*math.tanh(max(0.,-vy)/16.)
        room=math.sqrt((response*lag)**2+2.*response*max(0.,s.altitude-buffer))-response*lag
        excess=max(0.,-vy-room)
        target=max(self.raw,min(0.,-room+1.5*excess))
        self.recovery=target-self.raw
        return target

    def pressure(self,error,bank,sign):
        """Return a feedback-scaled press length for a strong maneuver."""
        gain=self.gain[sign]
        inertia=max(0.,sign*self.acceleration)*.23
        remainder=max(0.,sign*error-inertia)
        # The SP2 ramp has a triangular response on short presses.
        # Scale the commitment by remaining response time. Longer presses
        # must be continuously renewed with fresh, confirmed telemetry.
        duration=math.sqrt(.105*remainder/gain)
        return duration*math.cos(math.radians(bank))**2


def descending_turn(bank, requested, error, demand, progress, above, vy, slot, target):
    """Share pitch while a steep game turn continues over the crest.

    All lateral inputs are signed toward the requested turn. Require both
    a real course deficit and a bend still turning the same way. Do not
    replace a stronger pullout or chase a reversal. Estimate height excess
    against the moving slot, including the earlier preview of its descent.
    """
    if target-vy>9. or progress< -2.:return 0.,0.
    projected=above+1.2*max(0.,vy-min(slot,target))
    # Leave a little pull available as rates converge while the PC
    # still needs to make up heading. Taper as the steering error clears.
    allowance=2.*fraction((error-6.)/12.)
    share=fraction(min((bank-52.)/10., (87.-bank)/5., (requested-51.)/12.,
                        (error-4.)/8., (demand-7.)/4.,
                        (40.-projected)/17.))
    # When the heading still lags, let the axis recenter instead of
    # immediately issuing an opposite push at the end of each pull.
    margin=demand+allowance-progress
    return min(share,fraction(margin/3.)),min(share,fraction((margin+3.)/2.))


class TurnCompletion:
    """Keep a confirmed Sport turn through the end of a bend in the SP2 path.

    Measure remaining rotation against the actual slot tangent. The steering
    heading also contains position corrections that can persist after the
    turn is finished. Never change the roll, throttle or altitude targets.
    """
    def __init__(self):
        self.reset()

    def reset(self):
        self.side=0
        self.confirmed=self.age=self.peak=0.
        self.guard=self.pull=self.rate=0.

    def update(self,dt,bank,request,heading,course,slot_rate,mac_rate,local_rate,
               above,vy,slot_vy,target_vy):
        self.guard=self.pull=self.rate=0.
        # Game bank is positive to the left. Sign all rates and angular
        # differences into the bank, positive for rotation toward the slot.
        side=-1 if bank>0. else 1
        lag=side*course
        demand=side*slot_rate
        progress=side*local_rate
        if (not 0.<dt<=.21 or not 45.<abs(bank)<89. or side*request<35.
                or side*heading<=2. or not 4.<lag<100. or demand< -3.
                or side*mac_rate< -3. or target_vy-vy>10.):
            self.reset()
            return
        if side!=self.side:self.reset()
        if demand>=10. and lag>=9. and abs(bank)>=52.:
            self.side=side
            self.confirmed+=dt
            self.peak=max(self.peak,demand)
            self.age=0.
        elif self.confirmed<.16:
            self.reset()
            return
        else:
            self.age+=dt
        # Expire the direction if this is no longer the same short exit.
        if self.age>=5.:
            self.reset()
            return
        if self.confirmed<.16:return
        # The game keeps rotating while S releases. Stop asking for extra
        # pull early, yet avoid unloading the bank with W while still short.
        remaining=lag-.55*max(0.,progress-max(0.,demand))
        projected=above+1.2*max(0.,vy-min(slot_vy,target_vy))
        weight=fraction(min((min(18.,.85*self.peak)-demand)/4.,
                            (abs(bank)-48.)/12.,(89.-abs(bank))/4.,
                            (side*request-38.)/18.,(side*heading-3.)/10.,
                            (lag-5.)/10.,(5.-self.age)/.8))
        self.guard=weight*fraction(min((remaining-1.)/6.,(55.-projected)/13.))
        target=min(self.peak,22.,.80*lag)
        self.pull=self.guard*fraction(min((target-progress)/3.,
                                           (remaining-4.)/8.,(46.-projected)/12.))
        if self.pull:self.rate=target

"""Sport turn coordination for the SimplePlanes 2 keyboard game controller.

The controller consumes the per-frame plan and returns game key requests.
The pilot remains responsible for ownership, timing, confirmation and release.
"""
from math import copysign, exp, hypot, sqrt


def unit(x):
    return min(1.,max(0.,x))


def wrap(x):
    return (x+180.)%360.-180.


class Coordinator:
    def __init__(self):
        self.reset()

    def reset(self):
        self.side=0
        self.span=self.rate=self.previous=0.
        self.peak=self.trend=0.
        self.last_vy=None
        self.rise=0.
        self.own=0
        self.keep=False
        self.target=self.bank_delta=self.share=self.roll_in=0.
        self.mode='base'

    def measure(self,h,s,dt):
        self.mode='base'
        self.keep=False
        self.target=self.share=self.bank_delta=self.roll_in=0.
        if (not h.fast or not h.following or h.link_hold or h.slot_course_deg is None
                or not 0.<dt<=.21 or h.track_span<.12
                or h.vertical.recovery>0. or hypot(s.vx,s.vz)<20. or abs(s.bank)>=89.):
            self.reset()
            return None
        side=copysign(1.,h.turn_rate)
        if self.side!=side:
            self.reset()
            self.side=side
        bank=-side*s.bank
        request=-side*h.request_bank
        lag=side*h.course_error
        heading=side*wrap(h.hdg-s.heading)
        local=side*h.track_rate
        rate=side*h.turn_rate
        remote=side*h.mac_rate
        if (min(remote,rate)<2. or bank<12. or request<30. or heading<1.
                or not 0.<lag<90. or local< -5.):
            self.reset()
            return None
        k=1.-exp(-dt/.16)
        if self.span==0.:
            self.rate=rate
            self.previous=local
        self.span+=dt
        self.rate+=k*(rate-self.rate)
        self.trend+=k*((local-self.previous)/dt-self.trend)
        self.previous=local
        self.peak=max(self.peak*exp(-dt/1.1),self.rate)
        if self.last_vy is not None:
            self.rise+=k*((h.slot_vy-self.last_vy)/dt-self.rise)
        self.last_vy=h.slot_vy
        above=s.altitude-(h.alt if h.slot_alt is None else h.slot_alt)
        climb=h.filtered_vy-h.slot_vy
        recovery=h.request_vy-h.filtered_vy
        # In a climbing turn both tasks need S. Keep the recovery bank
        # chosen by the base controller. Extend only its existing pull,
        # and ease off before the measured vertical response catches up.
        if (recovery>12. and climb< -4. and above<24. and 14.<bank<75.
                and min(remote,self.rate)>4. and lag>3. and heading>2.
                and (self.rise>3. or h.slot_vy>0. or h.recovering_height)):
            reserve=recovery-.28*max(0.,h.vertical.acceleration)
            self.target=min(self.rate,remote)+min(4.,.20*lag)
            # If the PC is slow to bank, a long pull mostly adds height.
            # Taper this extra pressure both at key-down and during renewal.
            tracking=unit((14.-request+bank)/8.)
            self.share=tracking*unit(min((reserve-5.)/19.,(self.target-local+1.)/5.,
                               (lag-2.)/5.,(76.-bank)/12.,(remote-3.)/4.))
            if self.share>.12:
                self.mode='pullout'
                self.keep=True
                return .25+.40*self.share
        # The Mac and the active slot must still be turning the same way.
        # Require a real lag and an established dive before sharing S.
        if (h.recovering_height or min(self.rate,remote)<3.
                or request<40. or lag<2. or heading<2.):
            return None
        projected=above+1.05*max(0.,climb)
        if projected>=105. or above< -55. or h.request_vy-h.filtered_vy>12.:
            return None
        # Falling rate, a closing course error and a rolling-out Mac all
        # shrink the remaining turn. Account for pitch still in the game.
        falling=max(0.,self.peak-min(self.rate,remote))
        ease=unit((falling-1.5)/5.)*unit((10.-min(rate,remote))/5.)
        closing=max(0.,local-min(self.rate,remote))
        future=lag-.48*closing
        weight=unit(min((self.rate-3.)/3.,(remote-2.5)/3.,(request-40.)/16.,
                        (heading-2.)/8.,(future-1.)/9.,(90.-lag)/15.,
                        (105.-projected)/37.,(55.+above)/25.))
        if weight<=0.:
            return None
        self.target=min(self.rate+.23*min(24.,lag),rate+5.,remote+6.)-ease*min(4.,closing+.6)
        self.roll_in=weight*unit((self.target-local-3.)/6.)*(1.-ease)
        # Accelerating out of a bend can otherwise hold S well past alignment.
        look=local+.19*min(26.,max(0.,self.trend))
        missing=self.target-look
        diving=min(h.slot_vy,h.request_vy)< -4.
        # More bank directs the pull into the turn when the slot is dropping
        # away. Flatten the bank as the Mac starts pulling out. Do not alter
        # the altitude target or suppress the base height recovery.
        self.bank_delta=0.
        if diving and bank>30.:
            down=unit((climb+.45*above-2.)/12.)
            exit_weight=unit((self.rise-2.)/6.)*unit((-h.filtered_vy-6.)/15.)
            self.bank_delta=weight*unit((bank-30.)/20.)*(
                min(10.,max(0.,86.-request))*down*(1.-ease)*(1.-exit_weight)
                -min(9.,max(0.,request-42.))*exit_weight)
        if future<3. or bank<38. or bank>=87. or request<47.:
            return None
        descent=1.
        aligned=(bank-38.)/22.
        if diving:
            # At a shallow bank a long S press can cancel the initial dive.
            # Give roll time to develop and verify actual descent first.
            aligned=(bank-50.)/14.
            descent=unit((-h.filtered_vy-1.)/max(4.,-.6*h.slot_vy))
        share=weight*unit(min(aligned,(87.-bank)/5.,descent))
        if not share:
            return None
        self.share=share
        # A short rate spike is common while the virtual stick recentres.
        # Relax to neutral instead of immediately reversing a large pull.
        self.keep=(missing>-.45 and future>3. and share>.12 and
                   (not ease or local<self.target+1.))
        if (missing>.9 and local<self.target and share>.12):
            self.mode='pull'
            strength=unit((missing-.9)/6.)
            duration=.105+share*(.13+.42*strength)*(1.-.55*ease)
            return duration
        if (share>.38 and future>7. and heading>6. and not ease and
                local<self.target+3. and projected<80. and recovery<2.):
            self.mode='coast'
            return 0.
        return None

    def roll(self,h,s,t,blocked,taps,old_due,Tap):
        change=self.side*self.bank_delta
        remaining=self.side*(h.roll_demand+change)
        extend=(self.roll_in>.25 and remaining>16. and len(h.roll_response.samples)>=2
                and h.roll_response.gain<85. and abs(s.bank)<65.)
        if abs(self.bank_delta)<.1 and not extend:
            return
        h.request_bank-=change
        h.roll_demand+=change
        if t<old_due or 'roll' in blocked or abs(s.roll_input)>.055:
            return
        prior=next((x for x in taps if x.axis=='roll'),None)
        if prior:
            taps.remove(prior)
            h.roll_response.direction=0
            h.due['roll']=old_due
        roll=h.roll_demand
        if abs(roll)<=1.85:
            return
        sign=1 if roll>0. else -1
        gain=h.roll_response.gain
        cap=.210+.055*unit((88.-gain)/45.)
        if len(h.roll_response.samples)>=2:
            cap=max(cap,.50*abs(roll)/gain)
        length=min(cap,max(.042,sqrt(abs(roll)/(5.*gain))*.81))
        if extend:
            # A slow in-game roll can otherwise keep pausing far short of
            # the target. Pilot checks roll direction on each paired frame.
            length+=self.roll_in*max(0.,min(.62,.65*remaining/gain)-length)
        if prior and prior.direction==sign and h.unwind>0.:
            length=max(length,prior.seconds)
        h.roll_response.start(s,h.roll_rate,sign,length)
        h.due['roll']=t+length+.16
        taps.insert(0,Tap('roll',sign,length))

    def plan(self,h,s,t,dt,blocked,old_due,taps,Tap):
        previous=self.own
        request=self.measure(h,s,dt)
        self.roll(h,s,t,blocked,taps,old_due['roll'],Tap)
        if 'pitch' in blocked:
            # Long presses are rechecked by the normal pilot on each fresh
            # sample. A lost turn or a pitch reversal must end our hold.
            self.own=previous
            return taps
        self.own=0
        if request is None:
            return taps
        h.turn_guard=max(h.turn_guard,self.share)
        if t<old_due['pitch'] or abs(s.pitch_input)>.055:
            return taps
        prior=next((x for x in taps if x.axis=='pitch'),None)
        # Leave a larger vertical correction in place when gaining height
        # or arresting a descent. Sport's long pulls for climbing still work.
        if self.mode=='pullout' and (prior is None or prior.direction!=1):
            return taps
        if prior and prior.direction==1 and (prior.seconds>=request or
                (self.mode!='pullout' and h.request_vy>h.filtered_vy+5.)):
            return taps
        if prior:
            taps.remove(prior)
        if request==0.:
            h.due['pitch']=old_due['pitch']
            return taps
        self.own=1
        h.pitch_demand=max(h.pitch_demand,1.)
        h.turn_pull=max(h.turn_pull,self.share)
        h.due['pitch']=t+request+.205
        taps.append(Tap('pitch',1,request))
        return taps

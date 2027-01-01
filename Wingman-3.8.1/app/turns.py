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
        self.entry=0
        self.extra_roll=self.proposed=self.base_pitch=0.
        self.joint=0.
        self.relief_count=0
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

    def roll_entry(self,h,s,t,dt,blocked,taps,Tap):
        """Use a measured slow roll before the separate pitch gates open."""
        self.extra_roll=0.
        valid=(h.fast and h.following and not h.link_hold and h.slot_course_deg is not None
               and h.slot_alt==h.alt and 0.<dt<=.21 and h.track_span>=.12
               and h.vertical.recovery<=0. and not h.recovering_height
               and hypot(s.vx,s.vz)>20. and abs(s.bank)<86.)
        if 'roll' in blocked:
            direction=self.entry
            if direction and (not valid or direction*h.mac_rate<.5 or
                              direction*h.turn_rate<=0. or abs(s.bank)>78.):
                # The pilot reads roll_demand after this frame. Never
                # renew our additional roll after a reversal or reset.
                h.roll_demand=0.
            return
        self.entry=0
        if not valid or len(h.roll_response.samples)<2 or h.roll_response.gain>=85.:
            return
        for i,k in enumerate(taps):
            if k.axis!='roll':continue
            direction=k.direction
            remaining=direction*h.roll_demand
            if (direction*h.mac_rate<=2. or direction*h.turn_rate<=2. or
                    -direction*h.request_bank<32. or not -12.<=-direction*s.bank<61. or
                    remaining<=13. or not -8.<direction*h.course_error<65.):
                return
            # roll_demand already allows for stick return and roll inertia.
            length=min(1.20,.84*remaining/h.roll_response.gain)
            if length>k.seconds:
                self.entry=direction
                self.extra_roll=length-k.seconds
                h.roll_response.start(s,h.roll_rate,direction,length)
                h.due['roll']=t+length+.16
                taps[i]=Tap('roll',direction,length)
            return

    def lift_in_turn(self,h,s,dt):
        """Share an existing S request while both errors need the same key."""
        if (not h.fast or not h.following or h.link_hold or h.slot_course_deg is None or
                h.slot_alt is None or h.alt!=h.slot_alt or not 0.<dt<=.21 or
                h.vertical.recovery>0. or h.track_span<.12 or hypot(s.vx,s.vz)<20.):
            return 0.
        side=-copysign(1.,s.bank)
        bank=abs(s.bank)
        error=side*wrap(h.hdg-s.heading)
        lag=side*h.course_error
        rising=h.filtered_vy-h.slot_vy
        deficit=h.request_vy-h.filtered_vy-.34*max(0.,h.vertical.acceleration)
        below=h.slot_alt-s.altitude
        # Keep 3.3's dedicated pullout timing and its bank progress check.
        # A large pull during a slow roll can turn a climb into an overshoot.
        if self.mode=='pullout' or (h.slot_vy>0. and -side*h.request_bank>bank+12.):
            return 0.
        # Aligned bank, heading and slot tangent must all agree. Allow
        # finishing the bend while the Mac straightens, never a reversal.
        if (not 20.<bank<78. or not 0.<lag<65. or error<1. or
                min(h.turn_rate*side,h.mac_rate*side)< -1. or h.track_rate*side<0. or
                below<0. or rising>2. or deficit<4.):return 0.
        weight=unit(min((bank-20.)/16.,(78.-bank)/8.,(lag-1.)/6.,(error-1.)/6.,
                        (below+3.)/12.,(deficit-4.)/8.,(3.-rising)/4.))
        if weight<=0.:return 0.
        return min(1.,.23+.8*weight)

    def descending_arc(self,h,s):
        # A slow roll can leave us still catching up when a dive is fully
        # established. Bridge the stick's return to neutral only if there
        # is already an S tap to extend. Recheck the rate and height margin
        # on every paired sample, including frames with a busy pitch axis.
        if (self.share<=.12 or self.mode in ('joint','pullout') or
                h.slot_alt is None or h.alt!=h.slot_alt):
            return 0.
        rate=min(self.side*h.turn_rate,self.side*h.mac_rate)
        gap=self.side*h.course_error
        high=s.altitude-h.slot_alt+max(0.,h.filtered_vy-h.slot_vy)
        if (min(h.slot_vy,h.request_vy)<-4. and h.filtered_vy<min(-3.,.35*h.slot_vy)
                and -s.bank*self.side>64. and rate>9. and gap>7.
                and high<22. and self.side*h.track_rate<rate+4.):
            return min(1.4,.24+gap/rate)
        return 0.

    def descent_entry(self,h,s):
        """Let bank start the descent while the stick still needs to turn.

        The normal descending-arc pull needs measured sink. At the crest
        of a steep bend the game aircraft may still be rising. A push at
        that instant can reverse its turn before there is any sink to see.
        """
        side=self.side
        if (self.span<.12 or not side or h.recovering_height or h.slot_alt is None
                or h.alt!=h.slot_alt or h.slot_vy>=-1. or h.request_vy>=-3.
                or h.filtered_vy-h.request_vy<1.):
            return None
        bank=-side*s.bank
        rate=min(side*h.turn_rate,side*h.mac_rate)
        lag=side*h.course_error
        local=side*h.track_rate
        ahead=lag-.65*max(0.,local-rate)
        high=s.altitude-h.slot_alt
        projected=high+1.05*max(0.,h.filtered_vy-h.slot_vy)
        # Once Windows is sinking, allow a little more time for the
        # descent to catch up. Use predicted remaining course error so a
        # brief burst of turn rate doesn't immediately trigger a push.
        room=68.+10.*unit((-h.filtered_vy-3.)/6.)
        if (not 55.<bank<87. or -side*h.request_bank<51. or rate<4.5
                or not 7.<lag<70. or ahead<5. or side*wrap(h.hdg-s.heading)<5.
                or projected>=room or high< -20.):
            return None
        # Ease off W first. Only add a small S pulse if rotation really
        # collapsed, the bank is established and there's still height room.
        # Do not extend this pulse using open-loop time.
        shortfall=rate-local-.18*max(0.,self.trend)
        strength=unit(min((bank-70.)/8.,(86.-bank)/3.,(shortfall-4.)/5.,
                          (lag-9.)/6.,(60.-projected)/12.,(12.-h.filtered_vy)/6.))
        self.target=rate
        self.keep=False
        if strength>.20:
            self.mode='entry pull'
            self.share=strength
            return .070+.040*strength
        self.mode='glide'
        return 0.

    def plan(self,h,s,t,dt,blocked,old_due,taps,Tap):
        previous=self.own
        request=self.measure(h,s,dt)
        self.joint=self.lift_in_turn(h,s,dt)
        if self.joint and (self.joint>(request or 0.) or previous==2):
            self.mode='joint'
            request=self.joint
            self.keep=True
        arc=self.descending_arc(h,s)
        if arc:
            self.mode='arc'
            request=max(request or 0.,arc)
            self.keep=True
        if request is None:
            request=self.descent_entry(h,s)
        self.proposed=request or 0.
        self.base_pitch=next((x.seconds*x.direction for x in taps if x.axis=='pitch'),0.)
        self.roll(h,s,t,blocked,taps,old_due['roll'],Tap)
        self.roll_entry(h,s,t,dt,blocked,taps,Tap)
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
        if self.mode in ('glide','entry pull'):
            if prior and prior.direction>0:
                return taps
            if prior:
                self.relief_count+=1
        # Leave a larger vertical correction in place when gaining height
        # or arresting a descent. Sport's long pulls for climbing still work.
        if self.mode in ('joint','pullout','arc') and (prior is None or prior.direction!=1):
            return taps
        if prior and prior.direction==1:
            if prior.seconds>=request:return taps
            if self.mode!='pullout' and h.request_vy>h.filtered_vy+5.:
                # A low wingman short of both vertical speed and turn rate
                # can use the same S press for both. Keep the larger demand.
                if h.slot_alt is None or s.altitude>h.slot_alt+1. or h.slot_alt!=h.alt:
                    return taps
        if prior:
            taps.remove(prior)
        if request==0.:
            h.due['pitch']=old_due['pitch']
            return taps
        self.own=2 if self.mode=='joint' else 1
        h.pitch_demand=max(h.pitch_demand,1.)
        h.turn_pull=max(h.turn_pull,self.share)
        h.due['pitch']=t+request+.205
        taps.append(Tap('pitch',1,request))
        return taps

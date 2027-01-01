"""Wingman 3.8.1. Sport formation guidance in SimplePlanes 2.

All inputs are game telemetry. The existing game-key scheduler, response checks,
manual priority, link handling and target position remain authoritative.
"""
from dataclasses import dataclass, replace
import math
from turns import Coordinator
from formation_core import Director, Motion, Slot, clamp as clamp_change
from servo import SportServo
from rejoin_turns import Rejoin
from anticipation import Anticipation
from turn_forecast import load_model

FORECAST = load_model()
REJOIN_PHASES = ('JOINING','IN FORMATION','REJOINING','REPOSITIONING')


def unit(x):
    return min(1., max(0., x))


def wrap(deg):
    return (deg+180.)%360.-180.


@dataclass(frozen=True)
class OutsidePower:
    """One frame of evidence that an outside slot is moving away."""
    game:float
    path_speed:float
    strength:float

    def apply(self,h,s,t,taps,Tap):
        # Only lengthen a Shift already selected by the normal speed loop.
        # Respect its anticipation of acceleration and the keyboard cap.
        short=h.spd-math.hypot(s.vx,s.vz)-2.0*max(0.,h.horizontal_accel)
        gain=self.strength*unit((short-.35)/2.5)*unit((.99-s.throttle)/.10)
        if gain<=.01:return
        for i,key in enumerate(taps):
            if key.axis=='throttle' and key.direction==1:
                if key.seconds>.16:return
                duration=key.seconds+gain*(.16-key.seconds)
                taps[i]=Tap('throttle',1,duration)
                # Keep the key release and positive response checks intact.
                h.due['throttle']=t+duration+.22-.11*gain
                h.outside_gain=gain
                h.outside_extra=duration-key.seconds
                return


def guide(s, nav, *, route=None):
    """Project a rigid slot's direction of travel and outside speed.

    Leader coordinates are right, forward. During a right turn the leader's
    right axis rotates aft. A point L metres right and B metres aft moves
    forward at v - w*L and right at -w*B. The previous planner already uses
    the forward component, so compare speeds rather than adding it twice.
    Delayed Trail uses recorded path history and keeps its own forecast.
    """
    if (nav.response!='Sport' or nav.maneuver!='FINAL' or
            nav.formation not in ('left','right','custom') or abs(nav.slot_age_s)>.001):
        return nav
    rate=nav.observed_turn_dps
    speed=nav.leader_kmh/3.6
    actual=math.hypot(s.vx,s.vz)
    if (abs(rate)<1.5 or min(speed,actual)<20. or rate*nav.slot_turn_dps<=0.
            or abs(s.bank)>88. or abs(nav.along_error_m)>360. or abs(nav.lateral_error_m)>210.):
        return nav
    a=math.radians(nav.leader_course_deg)
    dx,dz=nav.slot_x-nav.leader_x,nav.slot_z-nav.leader_z
    lane=dx*math.cos(a)-dz*math.sin(a)
    aft=-dx*math.sin(a)-dz*math.cos(a)
    if abs(lane)<1. or math.hypot(lane,aft)>301.:
        return nav
    sign=math.copysign(1.,rate)
    into=-sign*s.bank
    course=math.degrees(math.atan2(s.vx,s.vz))
    lag=sign*wrap(nav.leader_course_deg-course)
    steering=sign*wrap(nav.steer_heading_deg-s.heading)
    # Do not chase the long way around, fight an opposite bank or undo
    # a substantial correction away from the turn.
    if lag< -5. or lag>75. or into< -12. or steering< -6. or steering>90.:
        return nav
    w=math.radians(rate)
    forward=speed-w*lane
    sideways=-w*aft
    if forward<.5*speed:
        return nav
    angular=unit((abs(rate)-1.5)/3.)
    proximity=unit(min((360.-abs(nav.along_error_m))/140.,(210.-abs(nav.lateral_error_m))/90.))
    weight=angular*proximity*unit((75.-lag)/25.)*unit((into+12.)/10.)
    # Look ahead while the keyboard rolls in. As the bank catches up,
    # only add steering if behind the changing direction of the slot.
    tangent=math.degrees(math.atan2(sideways,forward))
    horizon=1.55-.45*unit((into-22.)/45.)
    predicted=nav.leader_course_deg+tangent+rate*horizon
    missing=sign*wrap(predicted-nav.steer_heading_deg)
    onset=unit((lag+1.)/6.)*unit((steering+6.)/5.)
    correction=sign*weight*onset*min(7.,max(0.,missing)*.70)
    new_speed=nav.commanded_kmh/3.6
    if w*lane<0. and nav.capture_correction_kmh<=.1:
        # Establish outside-turn power while still near the slot. Do not
        # add speed on an inside turn, during braking or when rushing past.
        path_speed=math.hypot(forward,sideways)
        closing=actual*math.cos(math.radians(lag))-forward
        space=unit(min((14.-nav.along_error_m)/12.,(8.-closing)/6.,(48.-lag)/18.))
        reserve=min(5.,.55*abs(rate),.9*abs(w*lane))
        extra=max(0.,min(6.,path_speed+reserve-new_speed))
        new_speed+=weight*space*extra
        if route is not None:
            # A late wingman may still be slightly faster than the arc.
            # Allow a little catch-up speed only while well behind. Fade
            # as the bend opens, the gap closes or aircraft get ahead.
            mean=sign*getattr(route.turn_plan,'rate_mean',rate)
            opening=unit((abs(rate)-mean+1.8)/1.5)
            catchup=4.*unit((-nav.along_error_m-12.)/28.)
            deficit=path_speed-actual+catchup
            strength=proximity*opening*unit(min((abs(rate)-1.5)/1.75,
                (8.-nav.along_error_m)/9.,(4.-closing)/2.,(42.-lag)/16.,
                (into+9.)/8.,(deficit-.25)/2.5,abs(w*lane)/4.))
            if strength>0.:
                route.outside=OutsidePower(s.game,path_speed,strength)
    if not correction and abs(new_speed*3.6-nav.commanded_kmh)<1e-8:
        return nav
    return nav._replace(steer_heading_deg=(nav.steer_heading_deg+correction)%360.,
                        commanded_kmh=new_speed*3.6)


def PrecisionHold(base, *, precision=True):
    from hold import Tap

    class TurnHold(base):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.coord=Coordinator()
            self.cancel_turn=False
            self.cancel_entry=False
            self.turn_route=None
            self.outside_gain=self.outside_extra=0.
            self.arc_speed=None
            self.servo=SportServo()

        def clear_turn(self):
            self.cancel_turn=self.cancel_turn or bool(self.coord.own or self.servo.pitch)
            self.cancel_entry=self.cancel_entry or bool(self.coord.entry or self.servo.roll_sign)
            self.servo.reset()
            self.coord.reset()
            self.coord.entry=0
            self.turn_route=None

        def commands(self,s,t,blocked=()):
            dt=s.game-self.prev.game
            old_due=self.due.copy()
            blocked=set(blocked)
            if 'pitch' not in blocked:
                self.cancel_turn=False
            if 'roll' not in blocked:
                self.cancel_entry=False
            taps=super().commands(s,t,blocked)
            taps=self.coord.plan(self,s,t,dt,blocked,old_due,list(taps),Tap)
            self.outside_gain=self.outside_extra=0.
            self.arc_speed=None
            hint=getattr(self.turn_route,'outside',None)
            if (hint and hint.game==s.game and self.fast and self.following and not self.link_hold
                    and self.slot_course_deg is not None and self.slot_alt==self.alt
                    and 0.<dt<=.21 and self.track_span>=.12 and 'throttle' not in blocked
                    and t>=old_due['throttle'] and s.throttle<.99):
                self.arc_speed=hint.path_speed
                hint.apply(self,s,t,taps,Tap)
            if precision:
                demand=getattr(self.turn_route,'guidance',None)
                self.servo.apply(self,s,t,dt,demand,old_due,blocked,taps,Tap)
                assist=getattr(self.turn_route,'assist',None)
                if (assist and 'pitch' not in blocked and 0.<dt<=.21
                        and t>=old_due['pitch'] and not self.cancel_turn):
                    assist.support_exit(self,s,t,taps,Tap)
            if self.cancel_entry:self.roll_demand=0.
            return taps

        def keep_pitch(self,direction):
            if self.cancel_turn:
                return False
            if self.servo.pitch:
                return self.servo.keep==direction and self.fast and self.following and not self.link_hold
            if self.coord.own:
                return direction==1 and self.coord.keep and self.fast and self.following and not self.link_hold
            if direction<0 and self.coord.mode in ('pull','coast','glide','entry pull'):
                return False
            return super().keep_pitch(direction)

    return TurnHold


def trail_bend(s,nav,roll_gain,local_rate):
    """Adjust only the rate cue. The requested path and altitude stay fixed."""
    if (nav.response!='Sport' or nav.maneuver!='FINAL' or nav.formation!='trail'
            or nav.slot_age_s<.2 or abs(s.bank)>87. or nav.leader_kmh<72.):
        return 0.
    rate=nav.slot_turn_dps
    leader=nav.observed_turn_dps
    gain=max(18.,min(150.,roll_gain))
    side=math.copysign(1.,leader)
    into=-s.bank*side
    # The existing planner already samples 0.85 s ahead on the recorded
    # path. Use only the additional bend visible between that and the Mac.
    if (nav.slot_age_s>.85 and abs(leader)>2. and side*rate>=-.25
            and -10.<into<50. and abs(nav.along_error_m)<80.
            and abs(nav.lateral_error_m)<65. and abs(nav.slot_altitude_m-s.altitude)<50.
            and side*wrap(nav.leader_course_deg-nav.slot_course_deg)>.3
            and side*wrap(nav.steer_heading_deg-s.heading)>-5.):
        needed=.2+(50.-into)/gain
        available=nav.slot_age_s-.85
        weight=unit(min((needed-.85)/.45,(2.4-available)/.8)) * unit((needed-.85)/available)
        return side*min(5.,max(0.,abs(leader)-side*rate))*weight
    # Estimate rotation through wings-level. Respect deliberate return
    # steering from a lateral offset before easing off the bank.
    side=-math.copysign(1.,s.bank)
    motion=side*local_rate
    left=side*wrap(nav.steer_heading_deg-s.heading)
    if (abs(s.bank)<20. or motion<2. or abs(leader)>2.
            or abs(rate)>2. or left<=0. or left>=35.):return 0.
    travel=.55*motion*(.20+abs(s.bank)/(.72*gain))
    return -side*unit((travel+2.-left)/5.)*min(2.,max(0.,side*rate+left/3.5))


def sport_report(history, diagnostics, rows):
    """Count misses after joining, even when the pilot drops out of formation."""
    joined=False
    samples=[]
    for nav, diag, row in zip(history,diagnostics,rows):
        if nav.response!='Sport':
            continue
        phase=diag[7]
        if phase=='IN FORMATION':
            joined=True
        if joined and phase in ('IN FORMATION','JOINING','REJOINING','REPOSITIONING'):
            samples.append((nav.slot_error_m,row[0]))
    if not samples:
        return ()
    errors=sorted(error for error,_ in samples)
    n=len(errors)
    peak,elapsed=max(samples,key=lambda item:item[0])
    p95=errors[math.ceil(.95*n)-1]
    return (
        f'Sport after first join | {n} automatic samples including rejoins and position changes',
        f'Sport slot error | mean {sum(errors)/n:.1f} m | 95th percentile {p95:.1f} m | '
        f'peak {peak:.1f} m at {elapsed:.1f} s',
        f'Sport on target | within 10 m {sum(e<=10 for e in errors)/n:.1%} | '
        f'within 25 m {sum(e<=25 for e in errors)/n:.1%}',
    )


def PrecisionFollower(base, *, precision=True, predictor=FORECAST):
    class TightFollower(base):
        tight_heading=tight_speed=trail_adjustment=0.
        _emitted=None
        outside=None
        guidance=None
        director=None
        rejoin=None
        assist=None
        report=()

        def reacquire(self,*args,**kwargs):
            fresh=super().reacquire(*args,**kwargs)
            # The flight report spans signal holds. Only carry the counts,
            # never the steering correction or the previous aircraft frame.
            if self.rejoin is not None:
                fresh.rejoin=Rejoin()
                fresh.rejoin.drop_frames=self.rejoin.drop_frames
                fresh.rejoin.align_frames=self.rejoin.align_frames
            if self.assist is not None:
                fresh.assist=Anticipation()
                fresh.assist.cross_frames=self.assist.cross_frames
                fresh.assist.power_frames=self.assist.power_frames
                fresh.assist.exit_frames=self.assist.exit_frames
                fresh.assist.inside_frames=self.assist.inside_frames
                fresh.assist.entry_frames=self.assist.entry_frames
                fresh.assist.reserve_frames=self.assist.reserve_frames
            return fresh

        def update_guidance(self,s,obs,nav):
            if self.director is None:
                self.director=Director(predictor=predictor)
            lane=self.form.offset
            aft=getattr(self.form,'aft',0) if nav.formation=='custom' else 0.
            trail=nav.formation=='trail'
            angle=math.radians(obs.course)
            own=Motion(s.x,s.z,s.altitude,s.vx,s.vz,s.vy)
            leader=Motion(obs.x,obs.z,obs.altitude,obs.speed*math.sin(angle),
                          obs.speed*math.cos(angle),obs.vertical)
            slot=Slot(nav.slot_x,nav.slot_z,nav.slot_altitude_m,nav.slot_course_deg,
                      obs.speed,nav.preview_vy_mps if trail else nav.slot_vy_mps,
                      nav.slot_turn_dps if trail else nav.observed_turn_dps,lane,aft,trail)
            self.guidance=self.director.update(s.game,own,leader,slot)
            g=self.guidance
            if not g or abs(nav.capture_correction_kmh)>.01:
                return nav
            weight=g.weight*unit((5.-abs(nav.observed_turn_dps))/3.)*unit((22.-abs(s.vy))/12.)
            original=nav.commanded_kmh/3.6
            pace=original+weight*clamp_change(g.speed-original,5.)
            return nav._replace(commanded_kmh=pace*3.6)

        def step(self,s,obs,*,max_step=.21,**options):
            dt=obs.t-self.path[-1][1].t
            tracking=self.phase in REJOIN_PHASES
            previous=self._emitted if self.turn_plan.last_speed is not None else None
            self.guidance=None
            if self.turn_plan.last_speed is None:
                self.director=None
                if self.rejoin is not None:self.rejoin.reset()
                if self.assist is not None:self.assist.reset()
            self._emitted=None
            self.outside=None
            self.tight_heading=self.tight_speed=self.trail_adjustment=0.
            # The base planner owns relative altitude. Preserve explicit zero
            # and signed lift_m values. Older callers omit this keyword.
            nav=super().step(s,obs,max_step=max_step,**options)
            nav=self._formation_guidance(s,obs,nav,dt,previous)
            if precision and hasattr(self,'form'):
                # Remember the heading actually emitted in FINAL. Join still
                # owns the path, height, throttle and passing side.
                if self.rejoin is None:self.rejoin=Rejoin()
                automatic=(tracking and self.fast and not self.bypass and bool(self.history)
                           and 0.<dt<=.21 and self.phase in REJOIN_PHASES)
                nav=self.rejoin.apply_formation(s,nav,self.form,automatic=automatic,
                    local_rate=self.local_rate,retreat_side=getattr(getattr(self,'join',None),'side',0.))
                if self.assist is None:self.assist=Anticipation()
                nav,self.guidance=self.assist.apply(s,nav,self.guidance,self.form,automatic)
            return nav

        def _formation_guidance(self,s,obs,nav,dt,previous):
            if (not self.fast or self.bypass or not 0.<dt<=.21 or not self.history or
                    nav.maneuver!='FINAL' or nav.response!='Sport' or
                    self.phase in ('MANUAL','WAITING FOR MAC','RECOVERING')):
                self.director=None
                return nav
            if precision and hasattr(self,'form'):
                nav=self.update_guidance(s,obs,nav)
            if nav.formation=='trail':
                if (len(self.courses)>=3 and self.courses[-1][0]-self.courses[0][0]>=.12
                        and not self.rollout.adjustment):
                    self.trail_adjustment=trail_bend(s,nav,self.rollout.gain,self.local_rate)
                    if self.trail_adjustment:
                        return nav._replace(slot_turn_dps=nav.slot_turn_dps+self.trail_adjustment)
                return nav
            if nav.formation not in ('left','right','custom') or abs(nav.slot_age_s)>.001:
                return nav
            original=nav.commanded_kmh/3.6
            self._emitted=original
            if previous is None:
                return nav
            adjusted=guide(s,nav,route=self)
            # Keep our output separate from TurnPlan's memory. Applying the
            # forecast to the next frame's starting speed would compound it.
            # Never carry a previous outside bonus into capture braking
            # or an inside turn. On rollout keep the ordinary smooth decay.
            a=math.radians(nav.leader_course_deg)
            lane=(nav.slot_x-nav.leader_x)*math.cos(a)-(nav.slot_z-nav.leader_z)*math.sin(a)
            if (nav.capture_correction_kmh>.1 or nav.along_error_m>=14. or
                    nav.observed_turn_dps*lane>0. or nav.slot_turn_dps*nav.observed_turn_dps<0.):
                previous=original
            pace=min(original+6.,max(original,previous-12.*dt,
                     min(adjusted.commanded_kmh/3.6,previous+12.*dt)))
            self._emitted=pace
            if adjusted is nav and pace==original:
                return nav
            self.tight_heading=wrap(adjusted.steer_heading_deg-nav.steer_heading_deg)
            self.tight_speed=pace*3.6-nav.commanded_kmh
            return adjusted._replace(commanded_kmh=pace*3.6)

        def summary(self):
            forecast=getattr(predictor,'__name__','observed')
            recovery=[]
            if self.assist:
                a=self.assist
                recovery.append(f'Sport lookahead | spacing {a.cross_frames} frames | '
                                f'power {a.power_frames} frames | pullout {a.exit_frames} frames | '
                                f'inside speed {a.inside_frames} frames')
                recovery.append(f'Sport outside entry | roll or lift {a.entry_frames} frames | '
                                f'power reserve {a.reserve_frames} frames')
            if self.rejoin:
                recovery.append(f'Sport recovery | DROP BACK blend {self.rejoin.drop_frames} frames | '
                                f'ALIGN preview {self.rejoin.align_frames} frames')
            return [*super().summary(),f'Wingman 3.8.1 | Sport formation guidance | Turn forecast: {forecast}',
                    *recovery,*self.report]

    return TightFollower


def session_with_diagnostics(base):
    class TurnSession(base):
        def save(self,folder,**kwargs):
            if self.live and self.route:
                self.route.report=sport_report(self.route.history,self.diag,self.rows)
            return super().save(folder,**kwargs)

        def packet(self,*args,**kwargs):
            # The pilot calls route.step and then hold.commands in the
            # same packet. Rebuilt holds safely skip one frame of assist.
            if hasattr(self.hold,'turn_route'):
                self.hold.turn_route=self.route
            return super().packet(*args,**kwargs)

        def begin_tap(self,m,tap,key,now):
            super().begin_tap(m,tap,key,now)
            # Leave the main flight table and replay schema alone. Record
            # why a command was requested next to its actual release time.
            h=self.hold
            c=getattr(h,'coord',None)
            active=bool(c and h.fast and h.following and not h.link_hold and not self.link)
            guidance=getattr(self.route,'guidance',None) if active else None
            if guidance and guidance.time!=m.frame.game:
                guidance=None
            servo=h.servo if guidance and h.servo.active else None
            recovery=getattr(self.route,'rejoin',None) if active else None
            if recovery and recovery.frame!=m.frame.game:
                recovery=None
            assist=getattr(self.route,'assist',None) if active else None
            if assist and assist.frame!=m.frame.game:
                assist=None
            self.pending[tap.axis].update(
                controller_version='3.8.1',
                precision_active=int(bool(servo)),
                precision_axis=int(bool(servo and ((tap.axis=='pitch' and servo.pitch) or
                                                   (tap.axis=='roll' and servo.roll_sign)))),
                guidance_weight=round(guidance.weight,3) if guidance else '',
                forecast_dps=round(guidance.forecast,3) if guidance else '',
                guidance_turn_dps=round(guidance.turn,3) if guidance else '',
                guidance_climb_mps=round(guidance.climb,3) if guidance else '',
                guidance_speed_mps=round(guidance.speed,3) if guidance else '',
                descent_veto_frames=c.relief_count if active else '',
                outside_arc_kmh=round(h.arc_speed*3.6,1) if active and h.arc_speed is not None else '',
                outside_gain=round(h.outside_gain,3) if active and tap.axis=='throttle' else '',
                extra_shift_ms=round(1000.*h.outside_extra,2) if active and tap.axis=='throttle' else '',
                turn_mode=c.mode if active else 'base',
                turn_share=round(c.share,3) if active else '',
                coordinated_press=int(bool(active and c.own and tap.axis=='pitch')),
                turn_goal_dps=round(c.side*c.target,2) if active and c.target else '',
                measured_turn_dps=round(h.track_rate,2) if active else '',
                leader_turn_dps=round(h.mac_rate,2) if active else '',
                bank_change_deg=round(-c.side*c.bank_delta,2) if active else '',
                trail_adjust_dps=round(getattr(self.route,'trail_adjustment',0.),3) if active else '',
                measured_bank_deg=round(m.frame.bank,2) if active else '',
                requested_bank_deg=round(h.request_bank,2) if active else '',
                base_pitch_ms=round(1000.*c.base_pitch,2) if active and tap.axis=='pitch' else '',
                proposed_pull_ms=round(1000.*c.proposed,2) if active and tap.axis=='pitch' else '',
                entry_extra_ms=round(1000.*c.extra_roll,2) if active and tap.axis=='roll' else '',
                drop_blend_deg=round(recovery.heading_delta,3) if recovery else '',
                align_preview_dps=round(recovery.rate_delta,3) if recovery else '',
                outside_entry_deg=round(assist.entry_bank,3) if assist else '',
                outside_lift_fraction=round(assist.entry_lift,3) if assist else '',
                reserve_kmh=round(3.6*assist.reserve,3) if assist else '',
                capture_trim_kmh=round(3.6*assist.capture,3) if assist else '',
                settling_fraction=round(assist.settle,3) if assist else '',
                projected_spacing_m=round(assist.projected,2) if assist and assist.projected is not None else '',
                spacing_pressure=round(assist.pressure,3) if assist else '',
                power_advance_kmh=round(3.6*assist.boost,2) if assist else '',
                inside_reserve_kmh=round(3.6*assist.inside,2) if assist else '',
                pullout_advance_mps=round(assist.pullout,2) if assist else '')

        def set_response(self,fast):
            if fast!=self.fast and getattr(self.hold,'coord',None):
                self.hold.clear_turn()
            return super().set_response(fast)

        def select(self,form):
            if form!=self.form and getattr(self.hold,'coord',None):
                self.hold.clear_turn()
            return super().select(form)

    return TurnSession


def _step_options(pilot,base,wrapped):
    """Check the selected pilot and planner before the first live packet."""
    import ast
    import inspect
    from pathlib import Path
    source=Path(pilot.__file__).read_text(encoding='utf-8-sig')
    sends_lift=any(isinstance(node,ast.Call)
                   and isinstance(node.func,ast.Attribute) and node.func.attr=='step'
                   and getattr(node.func.value,'attr',None)=='route'
                   and any(k.arg=='lift_m' for k in node.keywords)
                   for node in ast.walk(ast.parse(source)))
    options={'max_step':.21}
    sig=inspect.signature(base.step)
    if sends_lift or 'lift_m' in sig.parameters:
        options['lift_m']=0
    try:
        sig.bind(None,None,None,**options)
        inspect.signature(wrapped.step).bind(None,None,None,**options)
    except TypeError as error:
        raise ValueError(
            f'Incompatible pilot.py and follower.py in {pilot.CONTROLLER_ROOT} ({error}). '
            'Check that all controller files belong to the same build.'
        ) from error
    return options


def install(pilot):
    """Attach only to this launcher process. Probe the local game planner before Live."""
    import hold
    import follower
    import linkhold
    import inspect

    if (pilot.Hold is not hold.Hold or pilot.Follower is not follower.Follower
            or linkhold.Hold is not pilot.Hold):
        raise ValueError('The installed controller uses different hold or navigation classes.')
    required=set(('response maneuver formation spacing_m slot_altitude_m slot_age_s observed_turn_dps leader_kmh '
                  'slot_turn_dps along_error_m lateral_error_m leader_course_deg '
                  'slot_x slot_z leader_x leader_z steer_heading_deg commanded_kmh '
                  'capture_correction_kmh').split())
    missing=required-set(follower.Sample._fields)
    if missing:
        raise ValueError('Missing formation fields in this controller: '+', '.join(sorted(missing)))

    H=PrecisionHold(pilot.Hold)
    F=PrecisionFollower(pilot.Follower)
    inspect.signature(pilot.Session.begin_tap).bind(None,None,None,None,0.)
    options=_step_options(pilot,pilot.Follower,F)
    # Offline object probes only. No keyboard or telemetry connection is opened.
    s=hold.Frame(seq=1,game=1.,x=0.,y=800.,z=0.,vx=0.,vy=-27.,vz=100.,
                 altitude=800.,pitch=-12.,bank=-73.,heading=0.,throttle=.7,
                 pitch_input=0.,roll_input=0.,yaw_input=0.)
    h=H(s)
    h.fast=h.following=True
    h.slot_alt=h.alt=770.
    h.slot_vy=h.preview_vy=-33.
    h.slot_course_deg=h.hdg=32.
    h.turn_rate=h.mac_rate=10.
    h.track_span=1.
    h.track_rate=3.5
    h.commands(replace(s,game=1.04,seq=2),1.,('roll','throttle'))
    o=follower.Observation(1.,0.,200.,800.,0.,100.,0.)
    f=F.from_track(200.,s,hold.HELLCAT,[(0.,o)])
    if not isinstance(f,F) or not hasattr(f.turn_plan,'last_speed'):
        raise ValueError('This Sport controller has a different speed planner.')
    f.fast=True
    n=f.step(replace(s,game=1.04,seq=2),o._replace(t=.04,z=204.),**options)
    if not hasattr(n,'_replace') or n.response!='Sport':
        raise ValueError('Missing Sport navigation output.')
    print('Planner check passed with '+('lift_m.' if 'lift_m' in options else 'legacy spacing controls.'))
    pilot.Hold=linkhold.Hold=H
    pilot.Follower=F
    pilot.Session=session_with_diagnostics(pilot.Session)

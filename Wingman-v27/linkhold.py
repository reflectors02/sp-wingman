"""SP2 local flight hold, independent of the network leader feed."""
import math
from types import SimpleNamespace
from hold import Hold, discontinuity
from track import Track, FlightMotion

STALE=.18
FRESH=.10
VERIFY=.55
FRAMES=12

def local_id(m):
    return m.key[0 if m.key[-1]=='a' else 1]

class LinkHold:
    def __init__(self,a,now,reason):
        # Capture once, even through repeated outages. A Probe frame can
        # be newer than the last complete pair by several game ticks.
        actual=a.raw_frame
        if actual is None or now-a.raw_at>FRESH or actual.game<a.latest.game-.06:
            actual=a.latest
        self.heading=actual.heading%360.
        self.altitude=actual.altitude
        self.speed=actual.speed
        self.reason=reason
        self.last_remote=a.arrival
        self.started=now
        self.owner=local_id(a.matched)
        self.epoch=a.roster.epoch if a.roster else None
        self.key=a.matched.flight_key
        self.leader_id=a.matched.leader_id
        self.preferred=a.roster.selected if a.roster else None
        self.frame=a.raw_frame
        self.at=a.raw_at
        self.local_ok=bool(self.frame and now-self.at<=FRESH and a.local_motion.air)
        self.motion=a.local_motion if self.local_ok else FlightMotion()
        self.restart=None
        self.since=self.at
        self.count=0
        self.last_log=-1e9
        self.reset_remote()
        self.reset_hold(a,actual)
        self.show(a,now)

    def reset_hold(self,a,s):
        a.hold=Hold(s,a.flight)
        a.hold.link_hold=True
        a.hold.hdg=self.heading
        a.hold.alt=self.altitude
        a.hold.spd=self.speed
        a.hold.initial_heading=a.original_heading

    def reset_remote(self):
        self.track=Track()
        self.match=None
        self.remote_at=-1e10
        self.frames=0
        self.stable=False

    def suspend(self,a):
        a.drop_tap()
        self.local_ok=False
        self.motion=FlightMotion()
        self.restart=None
        self.reset_remote()

    def ready(self,a,now):
        return (self.local_ok and self.stable and self.track.ready and
                not a.game_paused and not a.pause and
                0<=now-self.at<=FRESH and 0<=now-self.remote_at<=FRESH and
                abs(self.frame.game-self.match.frame.game)<=.12 and
                (not a.roster or a.roster.selected==self.match.leader_id))

    def show(self,a,now):
        if a.stop:return
        if a.game_paused:state='Game paused'
        elif a.pause:state='Paused | F8 to resume hold'
        elif not self.local_ok:state='Windows data unavailable or checking | keys released'
        elif a.handback is not None:state='Manual | waiting for hands off'
        else:state='Holding'
        if a.roster and a.roster.selected is None:
            tip=(f'Waiting for #{self.preferred} or choose a new leader'
                 if self.preferred is not None else 'Choose a leader')
        elif self.ready(a,now):tip='Leader verified | automatic rejoin'
        else:tip='Auto-rejoin when flight data is stable'
        a.status=f'{state} | {self.heading:.1f} deg | {self.altitude:.0f} m | {tip}'

    def tick(self,a,now):
        if self.match and now-self.remote_at>STALE:self.reset_remote()
        if self.local_ok and now-self.at>STALE:self.suspend(a)
        if not self.stable:
            event=a.gaps[-1]
            event['gap']=max(event['gap'],now-self.last_remote)
        if not a.game_paused:
            a.control_state(now)
            if a.stop:return
            # Retry only the same aircraft within the original Windows session.
            r=a.roster
            if r and r.selected is None and self.preferred is not None and r.local==self.owner:
                r.choose(self.epoch,self.preferred,now)
            if (a.handback is None and not a.pending and not a.releases
                    and self.ready(a,now)):
                self.rejoin(a,now)
                return
        self.show(a,now)

    def remote(self,a,m,at,now):
        if local_id(m)!=self.owner:return a.finish('Windows aircraft changed. Take over.')
        if a.roster:
            if a.roster.epoch!=self.epoch or a.roster.local!=self.owner:
                return a.finish('Windows flight changed. Take over.')
            if a.roster.selected!=m.leader_id:return self.reset_remote()
        elif m.flight_key!=self.key:
            return self.reset_remote()
        if now-at>FRESH or at>now:return self.reset_remote()
        if self.track.repeated(m):return
        if self.match and (at-self.remote_at>STALE or self.match.flight_key!=m.flight_key or
                           discontinuity(self.match.frame,m.frame)):
            self.reset_remote()
        if not self.match:
            self.remote_start=at
            self.game_start=m.frame.game
        try:self.track.push(m,True)
        except ValueError:
            self.reset_remote()
            return
        self.match,self.remote_at=m,at
        self.last_remote=at
        a.record_spacing(m.separation)
        self.frames+=1
        elapsed=at-self.remote_start
        if abs(m.frame.game-self.game_start-elapsed)>.12:return self.reset_remote()
        self.stable=self.frames>=FRAMES and elapsed>=VERIFY

    def local(self,a,s,now):
        if a.stop or a.game_paused:return
        old=self.frame
        if old is not None:
            if s.seq<old.seq or s.game<old.game:
                return a.finish('Windows game clock or aircraft reset. Take over.')
            if s.game==old.game or s.seq==old.seq:return
            dt=s.game-old.game
            if dt>now-self.at+.24 or math.dist((s.x,s.y,s.z),(old.x,old.y,old.z))>12.+1.65*max(s.speed,old.speed)*dt:
                return a.finish('Windows position or game time jumped. Take over.')
            if now-self.at>STALE or discontinuity(old,s):self.suspend(a)
        self.frame,self.at=s,now
        if self.restart is None:
            self.restart=s.game
            self.since=now
            self.count=0
        self.count+=1
        if abs((s.game-self.restart)-(now-self.since))>.16:
            self.suspend(a)
            return
        self.motion.sample(s.game,(s.x,s.y,s.z))
        if not self.motion.air and self.local_ok:
            self.suspend(a)
            return
        if not self.local_ok:
            if self.count<FRAMES or now-self.since<VERIFY or not self.motion.air:return
            self.reset_hold(a,s)
            self.local_ok=True
        if a.live:
            a.observe_probe(s,now)
            if a.stop:return
            a.check_response(now)
            if a.stop:return
        if (a.pause or not a.kb.focused() or a.kb.override() or
                a.manual_motion(s,now)):
            a.yield_controls(now)
        elif a.handback is not None and now>=a.handback:
            a.handback=None
            self.reset_hold(a,s)
        self.show(a,now)
        key=''
        if a.handback is None and not a.pending and not a.releases and now>=self.started+.15 and not self.ready(a,now):
            tap=a.hold.update(a.center.corrected(s),now-a.at)
            if tap:
                local=SimpleNamespace(frame=s,probe_seq=s.seq,skew=0.)
                key=a.issue(tap,local,now)
        if key or now-self.last_log>=.2:
            a.hold_rows.append((s.game-a.start_game,self.match.separation if self.match else '',
                                '','',a.status+' | '+key))
            a.record_link_sample(s,now,'HOLD',key,self.ready(a,now))
            self.last_log=now

    def rejoin(self,a,now):
        # All hold taps have finished. Preserve their axis settling window.
        m=self.match
        s=m.frame
        a.track=self.track
        a.local_motion=self.motion
        a.latest,a.matched,a.arrival=s,m,self.remote_at
        a.clock_offset=(s.game-a.start_game)-(self.remote_at-a.at)
        a.hold=Hold(s,a.flight)
        a.hold.initial_heading=a.original_heading
        if a.route:
            same=(m.flight_key==self.key and m.leader_id==self.leader_id)
            a.route=a.route.reacquire(s,self.track.path,same_leader=same)
            if same and a.route.join.stage=='FINAL' and a.route.form.offset:
                a.gaps[-1]['side_kept']=True
            a.hold.following=True
        a.leader_wait=False
        a.recovering=a.restoring=False
        a.gaps[-1]['resumed']=now-a.at
        a.gaps[-1]['leader']=m.label
        a.status='Signal restored | automatically rejoining'
        a.link=None
        a.notice='restored'

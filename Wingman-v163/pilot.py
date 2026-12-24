"""Wingman 1.6.3. Private SimplePlanes 2 hold and follow test."""
from track import Track,Sync,DEST,FlightMotion,DIRECT,direct,GamePaused
import select,math
from dataclasses import replace
from follower import Follower,Sample
from formation import Formation
import argparse,csv,datetime,socket,sys,time
from pathlib import Path
from bindings import Bindings
from hold import Frame,Hold,discontinuity,HELLCAT
from windows_keys import Windows,F8,F9
from confirm import Confirm

ROOT=Path(__file__).resolve().parent
RELEASE_DELAY=1.5
TRAIL=200.
STAMP=.18
MAX_GAP=3.0
MAX_RECOVERY=6.0
MIN_FRAMES=12

def profile(path=None):
    if path is None:
        options=[p/'Wingman-Controls'/'profiles.json' for p in (ROOT.parent,ROOT.parent.parent)]
        path=next((p for p in options if p.is_file()),ROOT/'profiles.json')
    b=Bindings(path,'SimplePlanes 2')
    expected={'roll_right':'KeyD','roll_left':'KeyA','pitch_down':'KeyW','pitch_up':'KeyS',
              'throttle_up':'Shift','throttle_down':'Control'}
    if any(b.codes.get(k)!=v for k,v in expected.items()):
        # Old control pack may have the pre-confirmation arrow placeholders.
        if (b.codes.get('pitch_up')=='ArrowDown' and b.codes.get('pitch_down')=='ArrowUp'
            and all(b.codes.get(k)==v for k,v in expected.items() if not k.startswith('pitch'))):
            path=ROOT/'profiles.json'
            b=Bindings(path,'SimplePlanes 2')
        if any(b.codes.get(k)!=v for k,v in expected.items()):
            raise ValueError('SP2 test expects W down, S up, A left, D right, Shift up and Ctrl down. Check '+str(path))
    return b,path

class Session:
    def __init__(self,kb,binding,live,flight=HELLCAT,turn=0):
        self.flight=flight
        self.turn=turn
        self.route=self.matched=self.joined=None
        self.track=Track()
        self.join_time=None
        self.diag=[]
        self.hold_rows=[]
        self.closest=None
        self.notice=False
        self.kb,self.b,self.live=kb,binding,live
        self.hold=None
        self.at=0
        self.latest=None
        self.arrival=None
        self.start_game=None
        self.release_at=None
        self.stable=0
        self.last_reset='startup'
        self.attempts=[]
        self.rows=[]
        self.preview_limits=[]
        self.release_log=[]
        self.stop=''
        self.pending=None
        self.taps=0
        self.status='Waiting for v0.3 telemetry'
        self.successes=0
        self.misses=0
        self.streak={axis:0 for axis in ('roll','pitch','throttle')}
        self.timed_out=self.streak.copy()
        self.responses=[]
        self.last_probe_seq=-1
        self.last_probe_game=-1.
        self.idcheck=Confirm()
        self.last_id="No matched pair yet"
        self.local_motion=FlightMotion()
        self.handback=None
        self.manual_count=0
        self.idle_since=None
        self.input_until=-1.
        self.pause=False
        self.game_paused=False
        self.menu_at=None
        self.ignore_menu=False
        self.leader_wait=False
        self.recovering=False
        self.gaps=[]
        self.restoring=False
        self.clock_offset=0.
        self.source='Connecting'
        self.fast=False
        self.form=Formation()

    @property
    def response(self):
        return 'Sport' if self.fast else 'Classic'

    def set_response(self,fast):
        if self.fast==fast:return
        self.fast=fast
        if self.route:
            self.route.courses.clear()
            self.route.slot_rate=0.
            self.route.rate=0.
        self.notice='sport' if fast else 'classic'

    def select(self,form):
        if self.form==form:return
        self.form=form
        if self.route:self.route.select(form)
        self.notice='selected'

    def set_pause(self,paused,now):
        # Explicit F8 or panel decisions survive every game pause.
        self.pause=paused
        self.menu_at=None
        self.idle_since=None
        if self.hold and not self.recovering:self.yield_controls(now)

    def menu_pause(self,now):
        if not self.pause and not self.ignore_menu:
            self.menu_at=now
            self.pause=True

    def wait_for_game(self,now,confirmed=True):
        if self.stop:return
        # Esc often arrives just before the pause message. Only clear
        # that recent menu latch, never a deliberate F8 or panel pause.
        if confirmed and self.menu_at is not None and now-self.menu_at<1.:
            self.pause=False
            self.menu_at=None
        if not self.game_paused:
            self.idle_since=None
            if self.hold:
                self.gap(now,'Game paused')
                self.handback=now+RELEASE_DELAY
            else:
                self.invalid('Game paused')
            self.game_paused=True
        if self.hold and confirmed:self.gaps[-1]['reason']='Game paused'
        self.status='GAME PAUSED | keys released | waiting for play'

    def gap(self,now,reason):
        if self.stop or not self.hold or self.game_paused:return
        if self.live:self.kb.release()
        self.release_at=None
        if self.pending is not None:
            self.pending['result']='telemetry interrupted'
            self.pending=None
        if not self.recovering:
            self.recovering=True
            self.recovery_since=self.arrival
            self.gaps.append(dict(start=self.arrival-self.at,reason=reason,gap=0.,resumed=None))
            self.notice='gap'
        self.fresh=0
        self.input_until=-1.
        self.track=Track()
        self.local_motion=FlightMotion()
        self.status='SIGNAL LOST | keys released | waiting for fresh game data'
        self.gap_deadline=self.arrival+MAX_GAP

    def gap_limits(self,now):
        entry=self.gaps[-1]
        entry['gap']=max(entry['gap'],now-self.arrival)
        if self.game_paused:return
        if now>=self.gap_deadline:
            self.finish('Telemetry missing for 3 seconds. Take over.')
        elif now-self.recovery_since>=MAX_RECOVERY:
            self.finish('No stable telemetry within 6 seconds. Take over.')

    def reconnect(self,m,at,now):
        self.gap_limits(now)
        if self.stop:return
        if m.key!=self.matched.key:return self.finish('Aircraft identity changed during reconnect')
        if m.separation<40:return self.finish('Planes closer than 40 m. Take over.')
        if now-at>.10:return
        if at-self.arrival>STAMP and self.fresh:self.gap(now,'Repeated gap')
        s,old=m.frame,self.latest
        dt=s.game-old.game
        if self.game_paused:
            # Some builds repeat the frozen frame before physics advances.
            if dt==0 and s.seq>=old.seq:return
            self.game_paused=False
            self.recovery_since=now
            self.gap_deadline=now+MAX_GAP
        if dt<=0 or s.seq<=old.seq or m.probe_seq<self.matched.probe_seq:
            return self.finish('Game time or sequence reset during reconnect')
        if not self.fresh:
            if dt>at-self.arrival+.25:return self.finish('Game time jumped during reconnect')
            # Bound the displacement of both aircraft across the missing interval.
            for a,b,va,vb in [((old.x,old.y,old.z),(s.x,s.y,s.z),old.speed,s.speed),
                              (self.matched.other,m.other,math.hypot(*self.matched.velocity),math.hypot(*m.velocity))]:
                if math.dist(a,b)>12+1.65*max(va,vb)*dt:
                    return self.finish('Position jump during reconnect')
            self.fresh_at=at
            self.fresh_game=s.game
            self.handback=now+RELEASE_DELAY
        else:
            bad=discontinuity(old,s)
            if bad:return self.finish(bad+' during reconnect')
        try:self.track.push(m)
        except ValueError as exc:return self.finish(str(exc))
        self.local_motion.sample(s.game,(s.x,s.y,s.z))
        self.latest,self.matched,self.arrival=s,m,at
        self.closest=min(self.closest or m.separation,m.separation)
        self.gap_deadline=at+MAX_GAP
        self.fresh+=1
        if self.pause or not self.kb.focused() or self.kb.override() or max(
                abs(s.pitch_input),abs(s.roll_input),abs(s.yaw_input))>.05:
            self.handback=now+RELEASE_DELAY
        self.status='RECOVERING | same planes | checking fresh telemetry'
        wall=at-self.fresh_at
        if self.fresh<MIN_FRAMES or wall<.55:return
        # Require a live game clock. Queued packets cannot authorize key output.
        if abs((s.game-self.fresh_game)-wall)>.12:
            self.gap(now,'Clock resync')
            return
        self.clock_offset=(s.game-self.start_game)-(now-self.at)
        self.hold=Hold(s,self.flight)
        self.hold.initial_heading=self.original_heading
        if self.route:
            self.route=self.route.reacquire(s,self.track.path)
            self.leader_wait=not self.track.ready
            self.hold.following=not self.leader_wait
        self.recovering=False
        self.restoring=True
        self.gaps[-1]['resumed']=now-self.at
        self.status='Signal restored | waiting for hands off'
        self.notice='restored'

    def yield_controls(self,now):
        if self.live:self.kb.release()
        if self.pending is not None:
            self.pending['result']='manual takeover'
            self.pending=None
        self.release_at=None
        if self.handback is None:
            self.manual_count+=1
            self.notice='manual'
        self.handback=now+RELEASE_DELAY
        self.status='MANUAL | release controls to rejoin'

    def control_state(self,now):
        if not self.kb.focused():
            # Never send keys to a different window.
            self.yield_controls(now)
            self.status='MANUAL | waiting for Windows game focus'
        elif self.kb.menu():
            self.menu_pause(now)
            self.yield_controls(now)
        elif self.pause or self.kb.override():
            self.yield_controls(now)
        elif self.release_at is not None and now>=self.release_at:
            if self.live:
                self.kb.release()
                self.release_log.append(now-self.release_at)
            gap=now-self.release_at
            self.release_at=None
            if self.live and gap>.045:self.finish('Late key release')

    def autostart(self,now):
        if self.hold or self.stop or not self.latest:return
        if self.kb.focused() and self.kb.menu():self.menu_pause(now)
        if self.pause or not self.local_motion.air or self.waiting(now):
            self.idle_since=None
            return
        if not (self.kb.focused() or self.kb.select_game()) or self.kb.override():
            self.idle_since=None
            return
        if self.idle_since is None:self.idle_since=now
        left=RELEASE_DELAY-(now-self.idle_since)
        if left>0:
            self.status=f'ID OK | hands off to start in {left:.1f}s'
        elif self.arm(now):
            self.notice='armed'
        else:self.idle_since=None

    def finish(self,why):
        self.stop=why
        if self.live:self.kb.release()
        self.release_at=None

    def tick(self,now):
        if self.stop:return
        if self.kb.down(F9): return self.finish('F9 stop')
        if not self.kb.menu():self.ignore_menu=False
        if self.game_paused:
            self.ignore_menu=self.kb.focused() and self.kb.menu()
            if self.hold:self.gap_limits(now)
            self.status=('GAME PAUSED | Wingman paused too | F8 to re-enable'
                         if self.pause else 'GAME PAUSED | keys released | waiting for play')
            return
        if self.hold is None:
            if self.idle_since is not None and (not self.kb.focused() or self.kb.override()):
                self.idle_since=None
            if self.latest is not None and now-self.arrival>STAMP:
                self.latest=self.matched=None
                self.idcheck.reset()
                self.local_motion=FlightMotion()
                self.idle_since=None
                self.stable=0
                self.last_reset=f'No telemetry for {1000*(now-self.arrival):.0f} ms'
                self.status=self.last_reset
            return
        if now-self.arrival>STAMP and (not self.recovering or self.fresh):
            self.gap(now,'No matched flight data for 180 ms')
        if self.recovering:
            if self.kb.focused() and self.kb.menu():self.menu_pause(now)
            if self.pause and now-self.arrival>STAMP:
                # A menu may freeze the stream before a pause packet.
                # Without confirmation keep manual pause latched.
                return self.wait_for_game(now,confirmed=False)
            if self.pause or not self.kb.focused() or self.kb.override():
                self.handback=now+RELEASE_DELAY
            self.gap_limits(now)
            return
        self.control_state(now)

    def waiting(self,now):
        if self.latest is None:return self.status
        age=now-self.arrival
        if age>.10:return f'Last packet {age*1000:.0f} ms old (limit 100 ms)'
        if not self.matched.marked and not self.idcheck.valid(self.matched):
            return 'ID CHECK | '+self.matched.flags+' | '+self.idcheck.message
        blockers=[]
        if self.stable<MIN_FRAMES:
            blockers.append(f'Stream {self.stable}/{MIN_FRAMES}, last reset: {self.last_reset}')
        if self.matched.separation<45:blockers.append('Waiting for 45 m separation')
        if max(abs(self.latest.pitch_input),abs(self.latest.roll_input),abs(self.latest.yaw_input))>.05:
            blockers.append('You have control')
        return ('ID OK | '+self.matched.label+' | '+' | '.join(blockers)) if blockers else ''

    def arm(self,now):
        if self.hold or self.stop or self.pause:return False
        reason=self.waiting(now)
        if reason or self.kb.override() or not self.kb.select_game():return False
        self.hold=Hold(self.latest,self.flight,self.turn)
        self.local_motion.air=True
        self.original_heading=self.latest.heading
        self.start_alt=self.latest.altitude
        self.joined=self.matched.label+(' (marker)' if self.matched.marked else ' (controls verified)')
        self.start_game=self.latest.game
        self.at=now
        self.status='ACTIVE' if self.live else 'PREVIEW'
        return True

    def invalid(self,reason):
        if self.hold and reason in ('Late Probe stream','Telemetry backlog','Probe and Pair timestamps differ by over 60 ms'):
            return self.gap(time.monotonic(),reason)
        if self.hold:return self.finish(reason)
        self.stable=0
        self.latest=self.matched=None
        self.track=Track()
        self.local_motion=FlightMotion()
        self.idle_since=None
        self.idcheck.reset()
        self.last_reset=self.status=reason
        if reason.startswith('ID CONFLICT'):self.last_id=reason

    def begin_tap(self,m,tap,key,now):
        s=m.frame
        self.pending=dict(tap_number=self.taps+1,elapsed_s=round(now-self.at,4),
            key=key,axis=tap.axis,direction=tap.direction,
            requested_ms=round(tap.seconds*1000,2),start_throttle=s.throttle,
            after_seq=max(self.last_probe_seq,m.probe_seq),
            after_game=max(self.last_probe_game,s.game-m.skew),
            samples=0,best_signed_input=0.,result='interrupted',response_ms=None)
        self.responses.append(self.pending)

    def observe_probe(self,frame,now):
        # A paired frame can reuse an earlier Probe reading. Count each fresh
        # local reading once, including readings skipped by nearest-time pairing.
        if not self.hold or not self.live or self.stop:return
        if frame.seq<=self.last_probe_seq or frame.game<=self.last_probe_game:return
        self.last_probe_seq,self.last_probe_game=frame.seq,frame.game
        q=self.pending
        if q is None or frame.seq<=q['after_seq'] or frame.game<=q['after_game']:return
        axis=q['axis']
        reading={'pitch':-frame.pitch_input,'roll':frame.roll_input,
                 'throttle':frame.throttle-q['start_throttle']}[axis]*q['direction']
        q['samples']+=1
        q['best_signed_input']=max(q['best_signed_input'],reading)
        threshold=.003 if axis=='throttle' else .04
        if reading>=threshold or reading< -2*threshold:
            q['response_ms']=round(1000*(now-self.at-q['elapsed_s']),2)
            self.pending=None
            if reading< -2*threshold:
                q['result']='opposite'
                self.finish('Unexpected '+axis+' input direction')
                return
            q['result']='confirmed'
            self.successes+=1
            self.streak[axis]=0

    def check_response(self,now):
        q=self.pending
        if q is None:return
        axis=q['axis']
        if now-self.at-q['elapsed_s']<=(.48 if axis=='throttle' else .32):return
        self.pending=None
        self.misses+=1
        self.timed_out[axis]+=1
        self.streak[axis]+=1
        q['result']='timeout'
        if self.streak[axis]>=3:
            self.finish('Three unconfirmed '+axis+' taps')
        else:
            # A timeout is not an instruction to repeat a tap. Return to the
            # controller with current state on the next matched sample.
            self.hold.free=max(self.hold.free,now-self.at+.025)

    def packet(self,m,at,now):
        if self.stop:return
        if self.game_paused and not self.hold:
            if now-at>.10:return
            self.game_paused=False
        s=m.frame
        if self.hold and not self.recovering and at-self.arrival>STAMP:
            self.gap(now,'Pair gap')
        if self.recovering:return self.reconnect(m,at,now)
        if self.latest is not None:
            bad=discontinuity(self.latest,s)
            if self.matched.key!=m.key:bad='Aircraft identity changed'
            if at-self.arrival>STAMP:bad='Pair gap'
            if bad:return self.invalid(bad)
        else:
            self.track=Track()
        try:self.track.push(m,self.route is not None)
        except ValueError as exc:return self.invalid(str(exc))
        self.local_motion.sample(s.game,(s.x,s.y,s.z))
        self.latest=s
        self.matched=m
        self.arrival=at
        if not self.hold:
            if not m.marked:
                if self.idcheck.observe(m,self.kb):self.notice='verified'
            else:
                self.idcheck.reset()
            status='marker OK' if m.marked else 'controls verified' if self.idcheck.valid(m) else self.idcheck.message
            self.last_id=f'{m.flags} | {status} | match {m.error:.3f} m | skew {1000*m.skew:.1f} ms'
            self.stable=min(MIN_FRAMES,self.stable+1)
            self.status=self.waiting(now) or 'ID OK | '+m.label+' | waiting for Windows flight'
            if self.pause:self.status='PAUSED | F8 to resume'
            if self.waiting(now):self.idle_since=None
            return
        if m.separation<40:return self.finish('Planes closer than 40 m. Take over.')
        self.closest=min(self.closest or m.separation,m.separation)
        t=now-self.at
        if abs((s.game-self.start_game)-t-self.clock_offset)>.25:return self.finish('Game clock and wall clock diverged')
        if self.live:
            # Detect manual control while an AI pulse is not responsible for axis motion.
            moving=max(abs(s.pitch_input),abs(s.roll_input),abs(s.yaw_input))>.055
            if moving and (self.handback is not None or now>self.input_until):
                self.yield_controls(now)
        if not self.local_motion.air and not self.restoring:self.yield_controls(now)
        if self.local_motion.air and self.handback is not None and now>=self.handback and self.kb.focused() and not self.kb.override() and not self.pause:
            self.handback=None
            self.restoring=False
            self.hold=Hold(s,self.flight)
            self.hold.following=self.route is not None and not self.leader_wait
            if self.route:
                self.route.phase='REJOINING'
                self.route.settled=None
                self.route.along=0.
                self.route.bypass=0
                self.route.turn_sign=0
                if self.form!=Formation():self.route.select(self.form,reset=True)
            self.notice='resume'
        if self.live:
            self.observe_probe(replace(s,seq=m.probe_seq,game=s.game-m.skew),now)
            if self.stop:return
            self.check_response(now)
            if self.stop:return
        if self.route is None:
            self.status=('HOLD' if self.live else 'PREVIEW HOLD')+' | '+(self.track.reason or 'Confirming flight')+f' | gap {m.separation:.0f} m'
            if self.track.ready and t>=.12 and self.handback is None:
                self.route=Follower.from_track(TRAIL,s,self.flight,self.track.path)
                self.route.select(self.form)
                self.hold.following=True
                self.join_time=now
                self.notice='approach'
                self.status=f'Auto-join started | {self.form.label}'
                self.hold_rows.append((s.game-self.start_game,m.separation,m.error,m.skew*1000,self.status))
                return
        if self.route:
            if not self.track.ready:
                if not self.leader_wait:
                    self.hold=Hold(s,self.flight)
                    self.leader_wait=True
            elif self.leader_wait:
                self.leader_wait=False
                self.hold=Hold(s,self.flight)
                self.hold.following=True
                self.route.phase='REJOINING'
                self.route.settled=None
            try:
                current=self.track.last._replace(t=s.game-self.route.game0)
                prior=self.route.phase
                self.route.fast=self.fast
                nav=self.route.step(s,current)
                if self.handback is not None:
                    self.route.phase='RECOVERING' if self.restoring else 'MANUAL'
                    self.route.settled=None
                elif self.leader_wait:
                    self.route.phase='WAITING FOR MAC'
                    self.route.settled=None
                elif prior!=self.route.phase and self.route.phase=='IN FORMATION':
                    self.notice='join' 
            except ValueError as exc:
                return self.finish(str(exc))
            if not self.leader_wait:
                self.hold.alt=nav.slot_altitude_m+self.route.height_offset
                self.hold.slot_alt=nav.slot_altitude_m
                self.hold.slot_vy=nav.slot_vy_mps
                self.hold.preview_vy=nav.preview_vy_mps
                self.hold.hdg=nav.steer_heading_deg
                self.hold.fast=self.fast
                self.hold.turn_rate=nav.slot_turn_dps
                self.hold.spd=nav.commanded_kmh/3.6
            self.status=('LIVE' if self.live else 'PREVIEW')+f' | {self.response} | {self.form.label} | {self.route.phase} | {nav.leader_time_s:.1f}s | gap {nav.separation_m:.0f} m | slot {nav.slot_error_m:.1f} m | unconfirmed {self.misses}'
        problem=''
        tap=None
        if self.handback is not None:
            problem='RECOVERING' if self.restoring else 'MANUAL'
            detail=('F8 to resume' if self.pause else 'focus the Windows game' if not self.kb.focused()
                    else 'release controls to rejoin' if self.kb.override() else
                    'confirming Windows flight' if not self.local_motion.air else
                    f'return in {max(0.,self.handback-now):.1f}s')
            self.status=problem+' | '+detail
        elif self.pending is None and self.release_at is None and t>.15:
            tap=self.hold.update(s,t)
        key=''
        if tap:
            key=next(iter(self.b.keys(**{tap.axis:tap.direction})))
            if self.live:
                if self.kb.down(F9):return self.finish('F9 stop')
                if self.kb.menu():self.menu_pause(now)
                if self.pause or self.kb.override() or not self.kb.focused() or self.kb.press(key) is False:
                    self.yield_controls(now)
                    key=''
                    tap=None
                else:
                    self.begin_tap(m,tap,key,now)
                    if tap.axis!='throttle':self.input_until=now+tap.seconds+.28
            if tap:
                self.release_at=now+tap.seconds
                self.taps+=1
        a,h,v=self.hold.errors(s)
        if self.route:
            self.route.history.append(nav)
            self.preview_limits.append(problem if not self.live else '')
            self.rows.append([round(now-self.join_time,5),*vars(s).values(),s.speed,a,h,v,key,round(tap.seconds*1000,1) if tap else ''])
            self.diag.append([m.error,1000*m.skew,self.track.adjust,m.probe_seq,m.key[0],m.key[1],m.key[-1].upper(),self.route.phase,self.hold.alt,self.misses,
                 *([self.hold.request_bank,self.hold.request_vy,self.hold.support,int(self.hold.recovering_height),self.hold.climb_assist,self.hold.climb_power]
                   if self.handback is None and self.hold.following else ['']*6)])
        else:
            self.hold_rows.append((s.game-self.start_game,m.separation,m.error,m.skew*1000,self.status))

    def save(self,folder,*,demo=False):
        if not self.hold:
            self.attempts.extend(['Last identity: '+self.last_id,'Status: '+self.status,'Last reset: '+self.last_reset])
        folder.mkdir(exist_ok=True,parents=True)
        mode='simulation' if demo else 'live' if self.live else 'preview'
        path=folder/(mode+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        if self.attempts:
            log=folder/('activation-'+path.name+'.txt')
            log.write_text('Wingman 1.6.3 / '+self.flight.name+' / '+mode+'\n'+'\n'.join(self.attempts)+'\nEnd: '+self.stop+'\n',encoding='utf-8')
            print('Activation diagnostics:',log)
        if not self.hold:return
        if self.responses:
            with (folder/(path.name+'-inputs.csv')).open('x',newline='',encoding='utf8') as fp:
                writer=csv.DictWriter(fp,fieldnames=list(self.responses[0]))
                writer.writeheader()
                writer.writerows(self.responses)
        if self.hold_rows:
            with (folder/(path.name+'-hold.csv')).open('x',newline='',encoding='utf8') as f:
                w=csv.writer(f)
                w.writerow(['hold_s','separation_m','match_error_m','probe_skew_ms','status'])
                w.writerows(self.hold_rows)
        with path.with_suffix('.csv').open('x',newline='',encoding='utf8') as fp:
            writer=csv.writer(fp)
            writer.writerow(['elapsed_s',*Frame.__annotations__,'speed','alt_error','heading_error','speed_error','tap','requested_ms','speed_kmh','target_kmh','speed_error_kmh','preview_limit']+(list(Sample._fields) if self.route else [])+["match_error_m","probe_skew_ms","horizontal_filter_m","probe_seq","a_id","b_id","windows_track","phase","target_altitude_m","missed_responses","requested_game_bank_deg","requested_vy_mps","bank_pitch_support","height_recovery","climb_assist","climb_power_floor"])
            writer.writerows(row+[3.6*row[-6],3.6*(row[-6]+row[-3]),3.6*row[-3],why]
                             +(list(self.route.history[i]) if self.route else [])+self.diag[i]
                             for i,(row,why) in enumerate(zip(self.rows,self.preview_limits,strict=True)))
        lines=['Wingman 1.6.3 / '+mode+' / '+self.flight.name,self.stop,
               f'Start heading {self.original_heading%360:.2f} deg | start altitude {self.start_alt:.1f} m',
               f'{self.taps} '+('requested taps' if self.live else 'proposed taps only')]
        lines.extend([self.joined,f'Hold samples {len(self.hold_rows)} | taps include hold and follow'])
        lines.append(f'Manual takeovers {self.manual_count} | automatic return after {RELEASE_DELAY:.1f} seconds')
        lines.append(f'{self.source} | telemetry interruptions {len(self.gaps)}')
        for event in self.gaps:
            restored=event['resumed']
            outcome=f"stable at {restored:.2f} s" if restored is not None else 'not restored'
            lines.append(f"At {event['start']:.2f} s | {event['reason']} | longest gap {event['gap']:.3f} s | {outcome}")
        if self.closest is not None:lines.append(f'Closest sampled 3D gap {self.closest:.2f} m')
        if self.diag:lines.append(f'Peak local match error {max(v[0] for v in self.diag):.3f} m | peak horizontal filter adjustment {max(v[2] for v in self.diag):.3f} m')
        if self.route:
            lines.append(f'Auto-join steering after {self.join_time-self.at:.2f} s | {len(self.rows)} approach + follow samples')
            lines.extend(self.route.summary())
            for mode in ('Classic','Sport'):
                used=[(n,r) for n,r,d in zip(self.route.history,self.rows,self.diag)
                      if n.response==mode and d[7] not in ('MANUAL','RECOVERING','WAITING FOR MAC')]
                if not used:continue
                lines.append(f'{mode} | {len(used)} tracking samples | peak bank {max(abs(r[11]) for n,r in used):.1f} deg')

            locked=[r.slot_error_m for r,d in zip(self.route.history,self.diag) if d[7]=='IN FORMATION']
            if locked:
                lines.append(f'First formation after {self.route.first_join:.2f} s of steering | in-formation mean error {sum(locked)/len(locked):.1f} m')
            else:lines.append('Formation not yet reached.')
            if self.diag:lines.append('Final phase: '+self.diag[-1][7])
            first=next((r for r in self.rows if r[-2] in ('Shift','Control')),None)
            if first:lines.append(f'First follow throttle command {first[-2]} at {first[0]:.2f} s')
        else:lines.append('No automatic approach. See the hold log for flight detection.')
        if self.live:
            lines.append(f'{self.successes} taps with corresponding telemetry changes | {self.misses} timed out')
            lines.append('Timeouts by axis: '+', '.join(f'{k} {v}' for k,v in self.timed_out.items()))
            if self.release_log:lines.append(f'Max scheduled release overrun: {1000*max(self.release_log):.1f} ms')
        if self.rows:
            lines.append(f'Approach + follow time recorded: {self.rows[-1][0]:.2f} seconds')
            lines.append(f'Final heading {self.rows[-1][12]%360:.2f} deg | remaining heading error {self.rows[-1][-4]:+.2f} deg')
            lines.append('Approach + follow taps by key: '+', '.join(f'{k} {sum(row[-2]==k for row in self.rows)}' for k in ('KeyW','KeyS','KeyA','KeyD','Shift','Control')))
            lines.append(f'Final speed {3.6*self.rows[-1][-6]:.1f} km/h | final throttle {self.rows[-1][13]:.0%}')
            for j,label in [(-5,'Altitude target (m)'),(-4,'Steering heading (deg)'),(-3,'Speed (m/s)')]:
                e=[abs(row[j]) for row in self.rows]
                lines.append(f'{label}: mean absolute error {sum(e)/len(e):.2f}, max {max(e):.2f}')
            speeds=[abs(row[-3])*3.6 for row in self.rows]
            lines.append(f'Commanded speed (km/h): mean absolute error {sum(speeds)/len(speeds):.2f}, max {max(speeds):.2f}')
        if not self.live:
            lines.append('Preview recorded manual flight only. Wingman sent no keys.')
            lines.append(f'Manual preview samples: {len(self.rows)}')
        path.with_suffix('.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
        print('\n'.join(lines),'\nLog:',path)
        if self.route and self.rows:
            from report import save_report
            save_report(path.with_suffix('.html'),self.route,self.rows,lines,phases=[q[7] for q in self.diag],demo=demo)

def detect_direct(pair,kb):
    # Choose exactly one source before flight. Never change data sources in flight.
    for _ in range(4):
        if kb.down(F9):return False
        try:
            pair.sendto(b'WMD-READ',DIRECT)
            if select.select([pair],[],[],.33)[0]:
                raw,src=pair.recvfrom(4096)
                if src==DIRECT and raw.startswith((b'WAITD|',b'WMD|')):return True
        except (ConnectionRefusedError,ConnectionResetError):pass
    return False

def run(session,kb,sound,dest=DEST,port=5563,ui=None):
    sync=Sync()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as local, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as pair:
        pair.bind(('127.0.0.1',0))
        use_direct=detect_direct(pair,kb)
        if use_direct:
            dest=DIRECT
            watches=[pair]
            session.source='Wingman Direct'
        else:
            local.bind(('127.0.0.1',port))
            watches=[local,pair]
            session.source='Probe + Pair'
        print('Telemetry source',session.source)
        session.status='Waiting for '+session.source
        was_recovering=False
        old=kb.down(F8)
        report=ping=0
        while not session.stop:
            now=time.monotonic()
            session.tick(now)
            if ui and not session.stop:ui.poll(session,now)
            if session.stop:break
            if now>=ping:
                pair.sendto(b'WMD-READ' if use_direct else b'WM9-READ',dest)
                ping=now+.45
            f8=kb.down(F8)
            if f8 and not old and (session.kb.focused() or session.kb.select_game()):
                session.set_pause(not session.pause,now)
                print('PAUSED' if session.pause else 'Automatic return enabled')
            old=f8
            if session.notice and session.release_at is None:
                sound(session.notice)
                session.notice=False
            if now>=report and session.release_at is None:
                s=None if session.recovering else session.latest
                print(session.status, f'{s.altitude:.0f} m | {s.heading%360:.0f} deg | {s.speed*3.6:.0f} km/h' if s else '', 'taps',session.taps)
                report=now+1.5
            if session.recovering and not was_recovering:
                sync.probes.clear()
                sync.pairs.clear()
                report=0
            was_recovering=session.recovering
            for sock in select.select(watches,[],[],.004)[0]:
                try:
                    raw,src=sock.recvfrom(4096)
                except (ConnectionResetError,ConnectionRefusedError):
                    session.invalid(session.source+' did not reply')
                    sync=Sync()
                    continue
                now=time.monotonic()
                session.tick(now)
                if session.stop:break
                try:
                    if use_direct:
                        if src!=DIRECT:continue
                        samples=[(direct(raw),now)]
                    else:
                        samples=list(sync.feed(sock is pair,raw,src,now))
                except GamePaused:
                    session.wait_for_game(now)
                    sync.probes.clear()
                    sync.pairs.clear()
                    continue
                except ValueError as exc:
                    session.invalid(str(exc))
                    sync.probes.clear()
                    sync.pairs.clear()
                    continue
                if sock is local and sync.probes:
                    session.observe_probe(sync.probes[-1][0],now)
                    if session.stop:break
                for m,at in samples:
                    session.packet(m,at,now)
                    session.autostart(now)
                    if session.stop:break
                if session.stop:break


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    b,path=profile()
    print('Wingman 1.6.3 | F6F Hellcat | private two-player SimplePlanes 2')
    print('Profile',path)
    print('Fly Windows and let go. Automatic hold and join after 1.5 seconds hands off.')
    print('Your flight keys take priority. F8 pauses/resumes, F9 ends the session.')
    print('A brief telemetry gap releases keys. Stable data allows automatic rejoin. F9 stops.')
    if args.live:
        print('LIVE. Automatic Windows taps in the foreground game. Stay near F9.')
        print('No terrain or collision avoidance. Stop before landing or opening chat.')
    else:print('PREVIEW only. You fly Windows manually. No keys sent.')
    import winsound,threading
    def sound(which):
        def play():
            try:
                for pitch in {'sport':[800,1100],'classic':[1100,800],'selected':[830],'gap':[330,220],'restored':[650,750],'manual':[540],'resume':[800,950],'verified':[670,670],'armed':[960],'refused':[360],'approach':[750,960],'join':[1200,1400,1600],
                              'stop':[330,280],'done':[980,980,980]}[which]:
                    winsound.Beep(pitch,90)
                    time.sleep(.06)
            except RuntimeError:pass
        threading.Thread(target=play,daemon=True).start()
    kb=Windows()
    session=Session(kb,b,args.live)
    from panel import Panel
    ui=Panel()
    print('Game pause releases keys. Resume the same flight to rejoin automatically.')
    print('F4 Classic/Sport, F5 left, F6 trail, F7 right. F8 pause/resume. F9 stop.')
    try:
        try:ui.open(session)
        except OSError as exc:print('Panel unavailable. Game shortcuts still work.',exc)
        run(session,kb,sound,ui=ui)
    except KeyboardInterrupt:session.stop='Cancelled'
    except Exception as exc:
        session.stop=str(exc)
        raise
    finally:
        try:kb.release()
        finally:
            print('Stopped.',session.stop)
            sound('stop')
            ui.publish(session)
            try:
                session.save(ROOT/'run_v163')
                time.sleep(.65)
            finally:ui.close()

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,OverflowError) as exc:sys.exit('Stopped: '+str(exc))

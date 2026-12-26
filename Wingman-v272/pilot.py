"""Wingman 2.7.2. SimplePlanes 2 hold and follow test."""
from track import Track,Sync,DEST,FlightMotion,DIRECT,direct,GamePaused
import select,math
from dataclasses import replace
from follower import Follower,Sample
from formation import Formation
import argparse,csv,datetime,socket,sys,time
from pathlib import Path
from bindings import Bindings
from hold import Frame,Hold,discontinuity,HELLCAT
from windows_keys import Windows,F8,F9,VK
from confirm import Confirm
from centering import Centering,describe
from linkhold import LinkHold
from continuity import ResumeCheck,WINDOW as ROSTER_WINDOW
from roster import RosterSync,LeaderLost,MissingLeader,MissingLocal,ROSTER
from flight_roster import FlightRoster

ROOT=Path(__file__).resolve().parent
RELEASE_DELAY=1.5
TRAIL=200.
STAMP=.18
MAX_GAP=3.0
MAX_RECOVERY=6.0
MIN_FRAMES=12

# Insert the Sport recovery readings just before the six existing turn
# diagnostics. Keep the indices for the older summary and replay fields.
RECOVERY_FIELDS=('rollout_delta_dps','rollout_time_s','rollout_gain_dps',
                 'roll_extension_ms','horizontal_accel_mps2',
                 'target_accel_mps2','dive_power_adjustment_mps','tight_turn_pull_fraction',
                 'slot_course_error_deg','completion_guard_fraction','completion_pull_fraction')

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
        self.releases={}
        self.long_inputs={}
        self.stable=0
        self.last_reset='startup'
        self.attempts=[]
        self.rows=[]
        self.preview_limits=[]
        self.release_log=[]
        # A flight may end without shutting down the application.
        self.stop=''
        self.exit_requested=False
        self.archiver=None
        self.standby=''
        self.can_wake=False
        self.neutral_seen=False
        self.pending={}
        self.taps=0
        self.overlap=0
        self.status='Waiting for v0.3 telemetry'
        self.successes=0
        self.misses=0
        self.streak={axis:0 for axis in ('roll','pitch','throttle')}
        self.timed_out=self.streak.copy()
        self.responses=[]
        self.last_probe_seq=-1
        self.last_probe_game=-1.
        self.idcheck=Confirm()
        self.center=Centering()
        self.input_blocker=''
        self.last_input_wait=''
        self.last_id="No matched pair yet"
        self.local_motion=FlightMotion()
        self.handback=None
        self.manual_count=0
        self.idle_since=None
        self.input_until={}
        self.pause=False
        self.manual_pause=False
        self.game_paused=False
        self.menu_at=None
        self.ignore_menu=False
        self.leader_wait=False
        self.recovering=False
        self.gaps=[]
        self.buffering=''
        self.resume_check=None
        self.brief_gaps=[]
        self.partial_frames=self.roster_frames=self.peak_missing=0
        self.duplicates=0
        self.wire=0
        self.restoring=False
        self.clock_offset=0.
        self.source='Connecting'
        self.roster=None
        self.link=None
        self.link_rows=[]
        self.raw_frame=None
        self.raw_at=-1e10
        self.separate_probe=False
        self.fast=False
        self.form=Formation()

    @property
    def response(self):
        return 'Sport' if self.fast else 'Classic'

    def set_response(self,fast):
        if self.fast==fast:return
        self.fast=fast
        if self.hold:
            self.hold.power.reset()
            self.hold.completion.reset()
        if self.route:
            self.route.rollout.reset()
            self.route.courses.clear()
            self.route.slot_heights.clear()
            self.route.turn_plan.reset()
            self.route.slot_rate=0.
            self.route.rate=0.
            self.route.local_rate=0.
            self.route.vy=self.route.preview_vy=0.
        self.notice='sport' if fast else 'classic'

    def select(self,form):
        if self.form==form:return
        self.form=form
        if self.hold:
            self.hold.power.reset()
            self.hold.completion.reset()
        if self.route:self.route.select(form)
        self.notice='selected'

    def drop_tap(self,result='telemetry interrupted'):
        if self.hold:self.hold.completion.reset()
        if self.live:self.kb.release()
        self.releases.clear()
        for _,_,q,_ in self.long_inputs.values():
            if q is not None:q['release_reason']=result
        self.long_inputs.clear()
        for q in self.pending.values():q['result']=result
        self.pending.clear()
        self.input_until.clear()

    def manual_motion(self,s,now):
        # A recent pitch press cannot hide an unrelated manual roll.
        s=self.center.corrected(s)
        return any(abs(value)>.055 and (self.handback is not None or
                   now>self.input_until.get(axis,-1.)) for axis,value in (
                   ('pitch',s.pitch_input),('roll',s.roll_input),('yaw',s.yaw_input)))

    def keyboard_reason(self):
        if not self.kb.focused():return 'Focus the Windows game'
        if not self.kb.override():return ''
        # Only report the monitored game keys. Exclude Wingman's own taps.
        names=[name.replace('Key','') for name,v in VK.items()
               if name not in self.kb.held_keys and self.kb.down(v)]
        names.extend(name for v,name in ((81,'Q'),(69,'E'),(18,'Alt'),(9,'Tab'),
                     (27,'Esc'),(13,'Enter'),(91,'Win'),(92,'Win')) if self.kb.down(v))
        return 'Release '+('+'.join(names) if names else 'manual controls')

    def check_center(self,m,at,now):
        # A Windows target may not yet exist if the user just clicked
        # Follow in the browser. Acquire focus before checking game axes.
        if not self.hold and not self.kb.focused():self.kb.select_game()
        self.input_blocker=self.keyboard_reason()
        if (self.roster and self.roster.verifies(m) and self.local_motion.air and
                not self.input_blocker and not self.pause and not self.standby and
                not self.recovering and not self.link and not self.game_paused and
                not self.pending and not self.releases and not self.kb.held_keys and
                self.stable>=MIN_FRAMES and 0<=now-at<=.10 and
                (not self.hold or self.handback is not None)):
            self.center.sample(m,now)
        else:self.center.cancel()
        why=self.center.reason(m.frame)
        if why and not self.pause:
            self.last_input_wait=f'Game {m.frame.game:.2f} s | {why} | '+(
                self.input_blocker or 'no override key detected')

    def record_link_sample(self,s,now,phase,key='',verified=False):
        # Log only measured local samples. A silent Probe leaves a gap.
        # A verifying sample is diagnostic only, never a command source.
        h=self.link
        self.link_rows.append((round(now-self.at,4),s.seq,h.heading if h else '',
                               h.altitude if h else '',s.heading%360.,s.altitude,
                               s.vy,s.speed,verified,key,self.status,s.game,s.bank,
                               s.pitch,s.roll_input,s.pitch_input,s.yaw_input,s.throttle,phase))

    def probe(self,frame,now):
        if self.stop:return
        if self.game_paused:
            if not self.link or now-self.paused_at<.65:return
            if frame.game<self.latest.game-.10:
                return self.finish('Windows game clock reset during pause')
            if frame.game<=self.latest.game:return
            self.game_paused=False
        if self.link:
            self.link.local(self,frame,now)
            if not self.stop and not self.link.local_ok and self.link.at==now:
                self.record_link_sample(frame,now,'VERIFYING')
        else:
            if self.buffering:
                self.record_link_sample(frame,now,'CHECKING')
            self.observe_probe(frame,now)
        self.raw_frame,self.raw_at=frame,now

    def lost_leader(self,reason,now):
        if self.stop:return
        if not self.hold:return self.release_leader(reason)
        self.game_paused=False
        self.gap(now,reason)
        if self.roster:
            if self.roster.selected is not None:self.link.preferred=self.roster.selected
            self.roster.selected=None
            self.roster.seen=None
            self.roster.message='Leader lost | waiting for the same aircraft'
            self.roster.pairs.clear()

    def release_leader(self,reason):
        if self.roster is None or self.stop:return
        if self.link:
            self.link.reset_remote()
            self.link.preferred=None
            self.roster.selected=None
            self.roster.pairs.clear()
            self.status='Choose a leader to resume automatically'
            return
        if isinstance(self.roster,FlightRoster):self.roster.clear_leader()
        else:self.roster.clear()
        if self.hold:
            self.finish(reason)
        self.new_segment()
        self.status=reason+' | Select a leader in the panel'

    def reset_aircraft(self):
        if not isinstance(self.roster,FlightRoster) or self.stop:return
        self.drop_tap('aircraft reset')
        if self.hold:self.finish('Reset aircraft in panel')
        self.roster.clear()
        self.new_segment()
        self.status='Aircraft reset | Fly Windows normally and choose the Mac'

    def save_segment(self):
        try:self.save(ROOT/'run_v272')
        except Exception as exc:
            # A report failure must never take down the panel or key polling.
            print('Could not write the complete flight log.',exc)

    def new_segment(self):
        archiver=self.archiver
        if self.hold:
            if archiver:
                # All mutable flight buffers are replaced by __init__ below.
                # Save the completed segment without delaying F9 or fresh packets.
                from copy import copy
                archiver.submit(copy(self).save_segment)
            else:self.save_segment()
        roster,form,fast,source,paused,separate=(self.roster,self.form,self.fast,
            self.source,self.manual_pause or (self.pause and not self.standby),self.separate_probe)
        self.__init__(self.kb,self.b,self.live,self.flight,self.turn)
        self.roster,self.form,self.fast,self.source=roster,form,fast,source
        self.pause=self.manual_pause=paused
        self.separate_probe=separate
        self.archiver=archiver

    def recover_segment(self,sync):
        """Reset flight state, never implicitly choose a different aircraft."""
        if self.exit_requested or not self.stop:return
        reason=self.stop
        self.drop_tap('interrupted')
        sync.probes.clear()
        sync.pairs.clear()
        sync.sender=None
        no_response=reason.startswith('Three unconfirmed ')
        controls=no_response or reason.startswith(('Unexpected ','Late key release',
            'Controller unavailable'))
        if self.roster:
            if not controls:self.roster.clear()
            else:
                if (self.link and self.roster.selected is None and
                        self.roster.epoch==self.link.epoch and self.roster.local==self.link.owner):
                    self.roster.selected=self.link.preferred
                self.roster.seen=None
        self.new_segment()
        if self.roster and self.roster.selected is None and not controls:
            self.status=reason+' | Select a leader in the panel'
        else:
            self.can_wake=no_response and not self.pause and self.live
            self.standby=reason
            self.pause=True
        print('Flight interrupted.',self.display_status)

    @property
    def display_status(self):
        if not self.standby:return self.status
        action=('Check Windows gauges in the panel. Move W/S/A/D to resume or use Reset aircraft'
                if self.can_wake else 'F8 or Resume to retry')
        return 'STANDBY | '+self.standby+' | '+action

    def identity_method(self,m):
        if self.roster:
            if isinstance(self.roster,FlightRoster):
                if not self.roster.verifies(m):return ''
                return f'Windows #{self.roster.local} via {self.roster.method}'
            return 'roster + Probe' if self.roster.verifies(m) else ''
        if m.marked:return 'marker'
        return 'controls verified' if self.idcheck.valid(m) else ''

    def watch_handback(self,m,at,now):
        # The game feed has no autopilot flag. Do not periodically send test
        # taps. Look for a fresh manual input that also moves the game axis.
        if not (self.pause and self.can_wake):return
        if (self.stable<MIN_FRAMES or not 0<=now-at<=.10 or self.kb.menu() or
                not self.kb.focused() or not self.identity_method(m)):
            self.neutral_seen=False
            return
        s=m.frame
        axes=(('KeyW',s.pitch_input),('KeyS',-s.pitch_input),
              ('KeyA',-s.roll_input),('KeyD',s.roll_input))
        pressed=[value for key,value in axes if self.kb.down(VK[key])]
        if not pressed:
            self.neutral_seen=max(abs(s.pitch_input),abs(s.roll_input))<=.05
        elif len(pressed)!=1 or pressed[0]<-.05:
            self.neutral_seen=False
        elif self.neutral_seen and pressed[0]>.07:
            self.set_pause(False,now)

    def set_pause(self,paused,now):
        # Explicit F8 or panel decisions survive every game pause.
        self.pause=self.manual_pause=paused
        self.standby=''
        self.can_wake=self.neutral_seen=False
        self.menu_at=None
        self.idle_since=None
        self.center.cancel()
        if self.hold and not self.recovering:self.yield_controls(now)

    def menu_pause(self,now):
        if not self.pause and not self.ignore_menu:
            self.menu_at=now
            self.pause=True

    def wait_for_game(self,now,confirmed=True):
        if self.stop:return
        self.center.cancel()
        self.paused_at=now
        if self.roster:self.roster.seen=None
        # Esc often arrives just before the pause message. Only clear
        # that recent menu latch, never a deliberate F8 or panel pause.
        if confirmed and self.menu_at is not None and now-self.menu_at<1.:
            self.pause=False
            self.menu_at=None
        if self.link:
            if not self.game_paused:self.link.suspend(self)
            self.game_paused=True
            self.link.show(self,now)
            return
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

    def buffer_roster(self,now,reason):
        # Retain navigation history, never drive from a stale leader. A
        # silent local Probe must also prove continuity before resuming.
        if (not self.roster or not self.hold or self.stop or self.game_paused or
                self.link or self.recovering or not self.raw_frame or
                now-self.arrival>ROSTER_WINDOW or self.roster.selected is None):
            return False
        if not self.buffering:
            self.center.cancel()
            self.buffering=reason
            self.resume_check=ResumeCheck(self.roster.epoch)
            self.hold.roll_response.direction=0
            # The virtual stick can still be centering after early keyup.
            # Keep the existing per-axis settling window. Physical keys,
            # focus changes and F8 still take priority on every tick.
            tails={k:min(end,now+.28) for k,end in self.input_until.items() if end>now}
            self.drop_tap('waiting for roster')
            self.input_until.update(tails)
        self.status='Checking leader data | keys released | '+self.buffering
        return True

    def gap(self,now,reason):
        if self.stop or not self.hold or self.game_paused:return
        self.center.cancel()
        if self.link:
            self.link.reset_remote()
            return
        if self.buffering:
            if reason!='Game paused' and not reason.startswith('Roster delayed'):
                if reason!=self.buffering:reason=self.buffering+' / '+reason
            elif reason!='Game paused':reason=self.buffering
            if self.resume_check and self.resume_check.detail and reason!='Game paused':
                reason+=' / '+self.resume_check.detail
            self.resume_check=None
            self.buffering=''
        if reason!='Game paused':
            self.drop_tap()
            self.recovering=self.restoring=False
            self.gaps.append(dict(start=self.arrival-self.at,reason=reason,gap=max(0.,now-self.arrival),resumed=None))
            self.link=LinkHold(self,now,reason)
            self.notice='gap'
            return
        self.drop_tap()
        if not self.recovering:
            self.recovering=True
            self.recovery_since=self.arrival
            self.gaps.append(dict(start=self.arrival-self.at,reason=reason,gap=0.,resumed=None))
            self.notice='gap'
        self.fresh=0
        self.track=Track()
        self.local_motion=FlightMotion()
        self.status='SIGNAL LOST | keys released | waiting for fresh game data'
        self.gap_deadline=self.arrival+MAX_GAP

    def gap_limits(self,now):
        entry=self.gaps[-1]
        entry['gap']=max(entry['gap'],now-self.arrival)
        if self.game_paused:return
        if now>=self.gap_deadline:
            self.gap(now,'Telemetry missing after game pause')
        elif now-self.recovery_since>=MAX_RECOVERY:
            self.gap(now,'Unstable telemetry after game pause')

    def reconnect(self,m,at,now):
        self.gap_limits(now)
        if self.stop or self.link:return
        if m.flight_key!=self.matched.flight_key:return self.finish('Aircraft identity changed during reconnect')
        if now-at>.10:return
        if at-self.arrival>STAMP and self.fresh:return self.gap(now,'Repeated gap')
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
        self.gap_deadline=at+MAX_GAP
        self.fresh+=1
        if self.pause or not self.kb.focused() or self.kb.override() or self.center.reason(s):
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
        self.drop_tap('manual takeover')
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
        else:
            for axis,(due,key) in tuple(self.releases.items()):
                if now<due:continue
                if self.live:
                    self.kb.release(key)
                    self.release_log.append(now-due)
                del self.releases[axis]
                if axis in self.long_inputs:
                    start,end,q,_=self.long_inputs.pop(axis)
                    if q is not None:
                        q['held_ms']=round((now-start)*1000.,2)
                        q['release_reason']='completed' if now>=end else 'feedback expired'
                    self.input_until[axis]=now+.28
                    if now<end and self.hold:
                        self.hold.due[axis]=min(self.hold.due[axis],now-self.at+.20)
                if self.live and now-due>.045:
                    return self.finish('Late key release')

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
            if any(self.center.zero):self.status+=' | center '+describe(self.center.zero)
        elif self.arm(now):
            self.notice='armed'
        else:self.idle_since=None

    def quit(self,why):
        self.exit_requested=True
        self.finish(why)

    def finish(self,why):
        self.stop=why
        self.drop_tap('interrupted')

    def tick(self,now):
        if self.stop:return
        if self.kb.down(F9): return self.quit('F9 stop')
        if self.center.start and (not self.kb.focused() or self.kb.override()):
            self.center.cancel()
        if not self.kb.menu():self.ignore_menu=False
        if self.link:
            if self.game_paused:self.ignore_menu=self.kb.focused() and self.kb.menu()
            self.link.tick(self,now)
            return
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
                self.center.cancel()
                self.latest=self.matched=None
                self.idcheck.reset()
                self.local_motion=FlightMotion()
                self.idle_since=None
                self.stable=0
                self.last_reset=f'No telemetry for {1000*(now-self.arrival):.0f} ms'
                self.status=self.last_reset
            return
        if now-self.arrival>STAMP and (not self.recovering or self.fresh):
            reason=('Roster delayed beyond 180 ms' if self.roster and (isinstance(self.roster,FlightRoster) or now-self.raw_at<=STAMP)
                    else 'Windows Probe delayed' if self.roster else 'No matched flight data for 180 ms')
            if not self.buffer_roster(now,reason):
                self.gap(now,reason)
                return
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
        if not 0<=age<=.10:return f'Last packet {age*1000:.0f} ms old (limit 100 ms)'
        if not self.identity_method(self.matched):
            if self.roster:return 'Waiting for a fresh Windows match and the selected leader'
            return 'ID CHECK | '+self.matched.flags+' | '+self.idcheck.message
        blockers=[]
        if self.stable<MIN_FRAMES:
            blockers.append(f'Stream {self.stable}/{MIN_FRAMES}, last reset: {self.last_reset}')
        if self.matched.separation<45:blockers.append('Waiting for 45 m separation from all planes' if self.roster else 'Waiting for 45 m separation')
        if self.input_blocker:blockers.append(self.input_blocker)
        axis=self.center.reason(self.latest)
        if axis:blockers.append(axis)
        return ('ID OK | '+self.matched.label+' | '+' | '.join(blockers)) if blockers else ''

    def arm(self,now):
        if self.hold or self.stop or self.pause:return False
        reason=self.waiting(now)
        if reason or self.kb.override() or not self.kb.select_game():return False
        self.hold=Hold(self.center.corrected(self.latest),self.flight,self.turn)
        self.local_motion.air=True
        self.original_heading=self.latest.heading
        self.start_alt=self.latest.altitude
        self.joined=self.matched.label+' ('+self.identity_method(self.matched)+')'
        self.start_game=self.latest.game
        self.at=now
        self.status='ACTIVE' if self.live else 'PREVIEW'
        return True

    def invalid(self,reason,now=None):
        self.center.cancel()
        if now is None:now=time.monotonic()
        if self.hold and (reason.startswith(('Remote ','Unstable remote','Need exactly','Need two linked','GlobalPosition','Game scan','Waiting for Direct','Roster updating')) or
                reason in ('Late Probe stream','Telemetry backlog','Probe and Pair timestamps differ by over 60 ms',
                           'Missing or inconsistent velocity','uncertain pair','Windows controls unavailable',
                           'No active v0.3 flight, paused or wrong packet format')):
            return self.gap(now,reason)
        if self.hold:return self.finish(reason)
        self.stable=0
        self.neutral_seen=False
        self.latest=self.matched=None
        self.track=Track()
        self.local_motion=FlightMotion()
        self.idle_since=None
        self.idcheck.reset()
        self.last_reset=self.status=reason
        if reason.startswith('ID CONFLICT'):self.last_id=reason

    def begin_tap(self,m,tap,key,now):
        s=m.frame
        event=dict(tap_number=self.taps+1,elapsed_s=round(now-self.at,4),
            key=key,axis=tap.axis,direction=tap.direction,
            requested_ms=round(tap.seconds*1000,2),start_throttle=s.throttle,
            start_axis={'pitch':-s.pitch_input,'roll':s.roll_input,'throttle':s.throttle}[tap.axis],
            after_seq=max(self.last_probe_seq,m.probe_seq),
            after_game=max(self.last_probe_game,s.game-m.skew),
            samples=0,best_signed_input=0.,result='interrupted',response_ms=None,
            held_ms=None,release_reason='')
        self.pending[tap.axis]=event
        self.responses.append(event)

    def observe_probe(self,frame,now):
        # A paired frame can reuse an earlier Probe reading. Count each fresh
        # local reading once, including readings skipped by nearest-time pairing.
        if not self.hold or not self.live or self.stop:return
        if frame.seq<=self.last_probe_seq or frame.game<=self.last_probe_game:return
        self.last_probe_seq,self.last_probe_game=frame.seq,frame.game
        for axis,q in tuple(self.pending.items()):
            if frame.seq<=q['after_seq'] or frame.game<=q['after_game']:continue
            reading={'pitch':-frame.pitch_input,'roll':frame.roll_input,
                     'throttle':frame.throttle-q['start_throttle']}[axis]*q['direction']
            if axis!='throttle' and (isinstance(self.roster,FlightRoster) or
                                     self.center.zero[0 if axis=='pitch' else 1]):
                # The resting value by itself cannot confirm a key or
                # reverse its direction as a slow response crosses zero.
                reading-=q['start_axis']*q['direction']
            q['samples']+=1
            q['best_signed_input']=max(q['best_signed_input'],reading)
            threshold=.003 if axis=='throttle' else .04
            if reading>=threshold or reading< -2*threshold:
                q['response_ms']=round(1000*(now-self.at-q['elapsed_s']),2)
                del self.pending[axis]
                if reading< -2*threshold:
                    q['result']='opposite'
                    return self.finish('Unexpected '+axis+' input direction')
                q['result']='confirmed'
                self.successes+=1
                self.streak[axis]=0

    def check_response(self,now):
        for axis,q in tuple(self.pending.items()):
            if now-self.at-q['elapsed_s']<=(.48 if axis=='throttle' else .32):continue
            del self.pending[axis]
            self.misses+=1
            self.timed_out[axis]+=1
            self.streak[axis]+=1
            q['result']='timeout'
            if isinstance(self.roster,FlightRoster) and self.successes==0 and self.misses>=3:
                return self.finish('Three unconfirmed commands | no Windows input response')
            if self.streak[axis]>=3:
                return self.finish('Three unconfirmed '+axis+' taps')
            self.hold.due[axis]=max(self.hold.due[axis],now-self.at+.025)

    def issue(self,tap,m,now):
        if self.stop or self.handback is not None or tap.axis in self.releases or tap.axis in self.pending:return ''
        if self.live and isinstance(self.roster,FlightRoster) and not self.successes and (
                self.releases or self.pending):return ''
        key=next(iter(self.b.keys(**{tap.axis:tap.direction})))
        if self.live:
            if self.kb.down(F9):
                self.quit('F9 stop')
                return ''
            if self.kb.menu():self.menu_pause(now)
            if self.pause or self.kb.override() or not self.kb.focused() or self.kb.press(key) is False:
                self.yield_controls(now)
                return ''
            self.begin_tap(m,tap,key,now)
            if tap.axis!='throttle':self.input_until[tap.axis]=now+tap.seconds+.28
        if self.releases:self.overlap+=1
        end=now+tap.seconds
        if (self.fast and self.hold and self.hold.following and not self.link and
                tap.axis in ('pitch','roll') and tap.seconds>STAMP):
            # A longer maneuver is a plan. Only current paired feedback
            # can keep its key down beyond the next freshness window.
            self.long_inputs[tap.axis]=(now,end,self.pending.get(tap.axis),tap.direction)
            end=now+STAMP
        self.releases[tap.axis]=(end,key)
        self.taps+=1
        return key

    def review_inputs(self,now):
        """Called only after a fresh matched frame updated the steering plan."""
        for axis,(start,end,q,direction) in tuple(self.long_inputs.items()):
            if axis not in self.releases:
                self.long_inputs.pop(axis)
                continue
            due,key=self.releases[axis]
            if now>=due:continue
            if q is not None and q['result']!='confirmed':continue
            keep=self.fast and self.hold.following and not self.leader_wait
            if axis=='pitch':keep=keep and self.hold.keep_pitch(direction)
            else:keep=keep and direction*self.hold.roll_demand>0.
            if keep:
                self.releases[axis]=(min(end,now+STAMP),key)
                continue
            if self.live:self.kb.release(key)
            if q is not None:
                q['held_ms']=round((now-start)*1000.,2)
                q['release_reason']='motion changed'
            del self.long_inputs[axis],self.releases[axis]
            if axis=='roll':self.hold.roll_response.direction=0
            self.input_until[axis]=now+.28
            rest=.20 if axis=='pitch' else .16
            self.hold.due[axis]=min(self.hold.due[axis],now-self.at+rest)

    def record_spacing(self,distance):
        # Distance is a measurement only during an active flight, including
        # recovery. Zero is a valid sample and must survive later updates.
        if self.hold and math.isfinite(distance):
            self.closest=distance if self.closest is None else min(self.closest,distance)

    def packet(self,m,at,now):
        if self.stop:return
        if self.game_paused and not self.hold:
            if now-at>.10:return
            self.game_paused=False
        s=m.frame
        if self.hold and 0<=now-at<=.10:self.record_spacing(m.separation)
        if self.hold and not self.link and not self.recovering:
            if self.roster and not 0<=now-at<=.10:
                if not self.buffer_roster(now,'Late paired roster sample'):
                    self.gap(now,'Late paired roster sample')
                return
            if at-self.arrival>STAMP and not self.buffer_roster(now,'Pair gap'):
                self.gap(now,'Pair gap')
        if self.link:
            if self.game_paused:
                if now-at>.10:return
                if s.game<self.latest.game-.10:
                    return self.finish('Windows game clock reset during pause')
                if s.game<=self.latest.game:return
                self.game_paused=False
            self.link.remote(self,m,at,now)
            if not self.separate_probe and now-at<=.10:
                self.probe(replace(s,seq=m.probe_seq,game=s.game-m.skew),now)
            return
        if not self.separate_probe and now-at<=.10:
            self.raw_frame,self.raw_at=replace(s,seq=m.probe_seq,game=s.game-m.skew),now
        if self.recovering:return self.reconnect(m,at,now)
        extended=False
        if self.latest is not None:
            same=self.matched.flight_key==m.flight_key
            if self.roster and same and self.track.repeated(m):
                self.duplicates+=1
                if not self.hold and m.separation<45:
                    self.idle_since=None
                    self.matched.separation=m.separation
                return
            if self.roster and self.hold and same and (self.buffering or at-self.arrival>STAMP):
                try:
                    if not self.resume_check.ready(self,m,at,now):
                        self.status='Checking signal | keys released | '+self.resume_check.detail
                        return
                except ValueError as exc:
                    return self.gap(now,str(exc))
                extended=True
            bad=None if extended else discontinuity(self.latest,s)
            if not same:bad='Aircraft identity changed'
            elif not extended and at-self.arrival>STAMP:bad='Pair gap'
            if bad and self.hold and bad.startswith(('Packet sequence','Game clock step')) and s.game>self.latest.game:
                return self.gap(now,bad)
            if bad:return self.invalid(bad,now)
        else:
            self.track=Track()
        try:self.track.push(m,self.route is not None,max_step=ROSTER_WINDOW if extended else .20)
        except ValueError as exc:
            if self.buffer_roster(now,str(exc)):return
            return self.invalid(str(exc),now)
        if self.buffering:
            self.brief_gaps.append((self.arrival-self.at,now-self.arrival,self.buffering,
                                    self.resume_check.worst_skew))
            self.resume_check=None
            self.buffering=''
        self.local_motion.sample(s.game,(s.x,s.y,s.z))
        self.latest=s
        self.matched=m
        self.arrival=at
        if not self.hold:
            if not self.roster and not m.marked:
                if self.idcheck.observe(m,self.kb):self.notice='verified'
            else:
                self.idcheck.reset()
            status=self.identity_method(m) or ('waiting for roster match' if self.roster else self.idcheck.message)
            self.last_id=f'{m.flags} | {status} | match {m.error:.3f} m | skew {1000*m.skew:.1f} ms'
            self.stable=min(MIN_FRAMES,self.stable+1)
            self.watch_handback(m,at,now)
            self.check_center(m,at,now)
            reason=self.waiting(now)
            self.status=reason or 'ID OK | '+m.label+' | waiting for Windows flight'
            if self.pause:self.status='PAUSED | F8 to resume'
            if reason:self.idle_since=None
            return
        t=now-self.at
        if abs((s.game-self.start_game)-t-self.clock_offset)>.25:return self.gap(now,'Game clock and wall clock diverged')
        if self.live:
            if self.handback is not None:self.check_center(m,at,now)
            if self.manual_motion(s,now):self.yield_controls(now)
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
                self.route.turn_plan.reset()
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
                    return self.gap(now,'Leader stopped moving')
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
                nav=self.route.step(s,current,max_step=ROSTER_WINDOW if extended else .21)
                if self.handback is not None:
                    self.route.phase='RECOVERING' if self.restoring else 'MANUAL'
                    self.route.settled=None
                elif self.leader_wait:
                    self.route.phase='WAITING FOR MAC'
                    self.route.settled=None
                elif prior!=self.route.phase and self.route.phase=='IN FORMATION':
                    self.notice='join' 
            except ValueError as exc:
                return self.gap(now,str(exc))
            if not self.leader_wait:
                self.hold.alt=nav.slot_altitude_m+self.route.height_offset
                self.hold.slot_alt=nav.slot_altitude_m
                self.hold.slot_vy=nav.slot_vy_mps
                self.hold.preview_vy=nav.preview_vy_mps
                self.hold.hdg=nav.steer_heading_deg
                self.hold.fast=self.fast
                self.hold.turn_rate=nav.slot_turn_dps
                self.hold.slot_course_deg=nav.slot_course_deg if nav.maneuver=='FINAL' else None
                self.hold.mac_rate=nav.observed_turn_dps
                self.hold.spd=nav.commanded_kmh/3.6
            self.status=('LIVE' if self.live else 'PREVIEW')+f' | {self.response} | {self.form.label} | {self.route.phase} | {nav.leader_time_s:.1f}s | gap {nav.separation_m:.0f} m | slot {nav.slot_error_m:.1f} m | unconfirmed {self.misses}'
        problem=''
        taps=[]
        if self.handback is not None:
            problem='RECOVERING' if self.restoring else 'MANUAL'
            detail=('F8 to resume' if self.pause else self.keyboard_reason() or
                    self.center.reason(s,.055) or ('confirming Windows flight' if not self.local_motion.air
                    else f'return in {max(0.,self.handback-now):.1f}s'))
            self.status=problem+' | '+detail
        elif t>.15:
            blocked=self.pending.keys() | self.releases.keys()
            if self.live and isinstance(self.roster,FlightRoster) and not self.successes:
                # Use only real navigation demands. Wait for a response to
                # the first command before permitting simultaneous axes.
                if not blocked:
                    single=self.hold.update(self.center.corrected(s),t)
                    if single:taps=[single]
            elif self.hold.following:
                taps=self.hold.commands(self.center.corrected(s),t,blocked)
                if self.long_inputs:self.review_inputs(now)
            elif not blocked:
                single=self.hold.update(self.center.corrected(s),t)
                if single:taps=[single]
        issued=[]
        for tap in taps:
            code=self.issue(tap,m,now)
            if self.stop:return
            if not code:break
            issued.append((code,str(round(tap.seconds*1000,1))))
        key='+'.join(name for name,_ in issued)
        durations='+'.join(ms for _,ms in issued)
        a,h,v=self.hold.errors(s)
        if self.route:
            self.route.history.append(nav)
            self.preview_limits.append(problem if not self.live else '')
            self.rows.append([round(now-self.join_time,5),*vars(s).values(),s.speed,a,h,v,key,durations])
            self.diag.append([m.error,1000*m.skew,self.track.adjust,m.probe_seq,m.key[0],m.key[1],m.key[-1].upper(),self.route.phase,self.hold.alt,self.misses,m.unity_s,
                 *([self.hold.request_bank,self.hold.request_vy,self.hold.support,int(self.hold.recovering_height),self.hold.climb_assist,self.hold.climb_power,
                    self.hold.trim.bias,self.hold.trim.applied,self.hold.trim.shortfall,self.hold.trim.extra,
                    self.hold.vertical.raw if self.fast else self.hold.request_vy,
                    self.hold.vertical.recovery if self.fast else 0.,
                    self.hold.vertical.gain[1],self.hold.vertical.gain[-1],
                    math.hypot(s.vx,s.vz),nav.commanded_kmh/3.6-math.hypot(s.vx,s.vz),
                    self.route.rollout.adjustment,self.route.rollout.seconds,
                    self.route.rollout.gain if self.fast else '',
                    1000.*self.hold.unwind,self.hold.horizontal_accel,
                    self.hold.power.trend,self.hold.power.adjustment,self.hold.crest_pull,
                    self.hold.course_error if self.hold.slot_course_deg is not None else '',
                    self.hold.completion.guard,self.hold.completion.pull,
                    self.hold.track_rate,self.hold.turn_focus,self.hold.dive_push,m.velocity[1],
                    self.hold.turn_guard,self.hold.turn_pull]
                   if self.handback is None and self.hold.following else ['']*(22+len(RECOVERY_FIELDS)))])
        else:
            self.hold_rows.append((s.game-self.start_game,m.separation,m.error,m.skew*1000,self.status))

    def save(self,folder,*,demo=False):
        if not self.hold:
            self.attempts.extend(['Last identity: '+self.last_id,'Status: '+self.status,'Last reset: '+self.last_reset])
            if self.last_input_wait:self.attempts.append('Last blocked input | '+self.last_input_wait)
            self.attempts.extend(self.center.events)
        folder.mkdir(exist_ok=True,parents=True)
        mode='simulation' if demo else 'live' if self.live else 'preview'
        path=folder/(mode+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        if self.attempts:
            log=folder/('activation-'+path.name+'.txt')
            log.write_text('Wingman 2.7.2 / '+self.flight.name+' / '+mode+'\n'+'\n'.join(self.attempts)+'\nEnd: '+self.stop+'\n',encoding='utf-8')
            print('Activation diagnostics:',log)
        if not self.hold:return
        if self.link_rows:
            with (folder/(path.name+'-link-hold.csv')).open('x',newline='',encoding='utf8') as fp:
                writer=csv.writer(fp)
                writer.writerow(['elapsed_s','probe_seq','hold_heading_deg','hold_altitude_m','heading_deg','altitude_m','vy','speed','link_verified','tap','status','game_s','bank_deg','pitch_deg','roll_input','pitch_input','yaw_input','throttle','phase'])
                writer.writerows(self.link_rows)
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
            writer.writerow(['elapsed_s',*Frame.__annotations__,'speed','alt_error','heading_error','speed_error','tap','requested_ms','speed_kmh','target_kmh','speed_error_kmh','preview_limit']+(list(Sample._fields) if self.route else [])+["match_error_m","probe_skew_ms","horizontal_filter_m","probe_seq","a_id","b_id","windows_track","phase","target_altitude_m","missed_responses","unity_s","requested_game_bank_deg","requested_vy_mps","bank_pitch_support","height_recovery","climb_assist","climb_power_floor","trim_bias_mps","trim_applied_mps","filtered_vy_error_mps","extra_pitch_fraction",
                "raw_vy_mps","pullout_adjustment_mps","up_response_mps2","down_response_mps2",
                "horizontal_mps","horizontal_error_mps",*RECOVERY_FIELDS,
                "local_turn_dps","turn_focus_fraction","dive_push_fraction","mac_vy_mps","turn_guard_fraction","turn_pull_fraction"])
            writer.writerows(row+[3.6*row[-6],3.6*(row[-6]+row[-3]),3.6*row[-3],why]
                             +(list(self.route.history[i]) if self.route else [])+self.diag[i]
                             for i,(row,why) in enumerate(zip(self.rows,self.preview_limits,strict=True)))
        lines=['Wingman 2.7.2 / '+mode+' / '+self.flight.name,self.stop,
               f'Start heading {self.original_heading%360:.2f} deg | start altitude {self.start_alt:.1f} m',
               f'{self.taps} '+('requested taps' if self.live else 'proposed taps only')]
        lines.extend([self.joined,f'Hold samples {len(self.hold_rows)} | taps include hold and follow'])
        lines.extend(self.center.events)
        if self.last_input_wait:lines.append('Last blocked input | '+self.last_input_wait)
        lines.append(f'Manual takeovers {self.manual_count} | automatic return after {RELEASE_DELAY:.1f} seconds')
        lines.append(f'{self.source} | telemetry interruptions {len(self.gaps)}')
        if self.roster:
            lines.append(f'Roster WMR{self.wire} | {self.roster_frames} matched lists | {self.partial_frames} partial lists | peak incomplete entries {self.peak_missing}')
            lines.append(f'Brief gaps recovered without rejoin {len(self.brief_gaps)} | repeated moving leader samples ignored {self.duplicates}')
            holds=[g for g in self.gaps if g['reason']!='Game paused']
            recovered=[g for g in holds if g['resumed'] is not None]
            elapsed=sum(g['resumed']-g['start'] for g in recovered)
            kept=sum(bool(g.get('side_kept')) for g in recovered)
            lines.append(f'Signal holds resumed {len(recovered)}/{len(holds)} | total time in completed holds {elapsed:.2f} s | kept side approach {kept}')
            for start,delay,why,skew in self.brief_gaps:
                lines.append(f'At {start:.2f} s | {why} | verified after {1000*delay:.0f} ms | peak clock difference {1000*skew:.0f} ms')
        for event in self.gaps:
            restored=event['resumed']
            outcome=f"stable at {restored:.2f} s" if restored is not None else 'not restored'
            if event.get('leader'):outcome=f"auto-rejoin at {restored:.2f} s | "+event['leader']
            if event.get('side_kept'):outcome+=' | kept side approach'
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

            sport=[(n,d) for n,d in zip(self.route.history,self.diag)
                   if n.response=='Sport' and d[-2]!='']
            if sport:
                lines.append(f'Sport targets | peak bank {max(abs(d[11]) for n,d in sport):.1f} deg | vertical speed {min(d[12] for n,d in sport):+.1f} to {max(d[12] for n,d in sport):+.1f} m/s')
                guarded=sum(d[-2]>.01 for n,d in sport)
                assist=sum(d[-1]>.01 for n,d in sport)
                aft=max(n.turn_trail_m for n,d in sport)
                lines.append(f'Sport turns | pitch guard {guarded} samples | pull assist {assist} samples | peak temporary setback {aft:.1f} m')
                focused=sum(d[-5]>.01 for n,d in sport)
                pushes=sum(d[-4]>.01 for n,d in sport)
                lines.append(f'Sport pitch | banked turn support {focused} samples | extended nose-down commands planned {pushes}')
                forecast=-6-len(RECOVERY_FIELDS)
                early=sum(abs(d[forecast])>.1 for n,d in sport)
                power=sum(d[forecast+RECOVERY_FIELDS.index('dive_power_adjustment_mps')]>.9 for n,d in sport)
                tight=sum(d[forecast+RECOVERY_FIELDS.index('tight_turn_pull_fraction')]>.05 for n,d in sport)
                lines.append(f'Sport recovery | early rollout {early} samples | dive power adjustment {power} samples | tight turn pull {tight} samples')
                completing=sum(d[forecast+RECOVERY_FIELDS.index('completion_guard_fraction')]>.05 for n,d in sport)
                pulling=sum(d[forecast+RECOVERY_FIELDS.index('completion_pull_fraction')]>.05 for n,d in sport)
                lines.append(f'Turn completion | active {completing} samples | extra pull {pulling} samples')
                limits=[n.capture_correction_kmh for n,d in sport]
                lines.append(f'Sport speed matching | lower target {sum(v>.1 for v in limits)} samples | higher target {sum(v<-.1 for v in limits)} samples')
            # Report signed geometry separately from the temporary passing
            # target. Exclude takeovers and stopped telemetry from this metric.
            tracked=[r[9]-n.slot_altitude_m for n,r,d in zip(self.route.history,self.rows,self.diag)
                     if d[7] not in ('MANUAL','RECOVERING','WAITING FOR MAC') and r[0]>=15.]
            if tracked:
                mean=sum(map(abs,tracked))/len(tracked)
                close=sum(abs(x)<=10 for x in tracked)/len(tracked)
                lines.append(f'Slot altitude after 15 s | mean absolute error {mean:.1f} m | within 10 m {close:.1%} | {len(tracked)} samples')
            locked=[r.slot_error_m for r,d in zip(self.route.history,self.diag) if d[7]=='IN FORMATION']
            if locked:
                lines.append(f'First formation after {self.route.first_join:.2f} s of steering | in-formation mean error {sum(locked)/len(locked):.1f} m')
            else:lines.append('Formation not yet reached.')
            if self.diag:lines.append('Final phase: '+self.diag[-1][7])
            first=next((r for r in self.rows if {'Shift','Control'}.intersection(r[-2].split('+'))),None)
            if first:lines.append(f"First follow throttle command {next(k for k in first[-2].split('+') if k in ('Shift','Control'))} at {first[0]:.2f} s")
        else:lines.append('No automatic approach. See the hold log for flight detection.')
        if self.live:
            lines.append(f'{self.overlap} taps started while another key was down')
            lines.append(f'{self.successes} taps with corresponding telemetry changes | {self.misses} timed out')
            lines.append('Timeouts by axis: '+', '.join(f'{k} {v}' for k,v in self.timed_out.items()))
            if self.release_log:lines.append(f'Max scheduled release overrun: {1000*max(self.release_log):.1f} ms')
        if self.rows:
            lines.append(f'Approach + follow time recorded: {self.rows[-1][0]:.2f} seconds')
            lines.append(f'Last paired heading {self.rows[-1][12]%360:.2f} deg | remaining heading error {self.rows[-1][-4]:+.2f} deg')
            lines.append('Approach + follow taps by key: '+', '.join(f"{k} {sum(k in row[-2].split('+') for row in self.rows)}" for k in ('KeyW','KeyS','KeyA','KeyD','Shift','Control')))
            lines.append(f'Last paired speed {3.6*self.rows[-1][-6]:.1f} km/h | final throttle {self.rows[-1][13]:.0%}')
            for j,label in [(-5,'Altitude target (m)'),(-4,'Steering heading (deg)'),(-3,'Speed (m/s)')]:
                e=[abs(row[j]) for row in self.rows]
                lines.append(f'{label}: mean absolute error {sum(e)/len(e):.2f}, max {max(e):.2f}')
            speeds=[abs(row[-3])*3.6 for row in self.rows]
            lines.append(f'Commanded speed (km/h): mean absolute error {sum(speeds)/len(speeds):.2f}, max {max(speeds):.2f}')
        if self.link:
            lines.append(f'Hold target at end | {self.link.heading:.1f} deg | {self.link.altitude:.1f} m | waiting to rejoin')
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
    # Ordinary changes end only the current segment inside _connected.
    # Re-open sockets after a system error, with all control output disabled.
    while not session.exit_requested:
        try:
            _connected(session,kb,sound,dest,port,ui)
        except Exception as exc:
            if not isinstance(exc,(OSError,RuntimeError,ValueError,ArithmeticError)):
                # Unexpected failures also disable output. Keep diagnostics
                # available rather than silently restarting a broken controller.
                import traceback
                traceback.print_exc()
            if session.exit_requested:break
            reason='Controller unavailable | '+type(exc).__name__+' '+str(exc)[:160]
            session.stop=reason
            while not session.exit_requested:
                try:
                    session.drop_tap('interrupted')
                    break
                except (OSError,RuntimeError) as error:
                    print('Key release failed, retrying.',error)
                    session.status='Key release failed. Check the Windows game. Retrying.'
                    if kb.down(F9):session.exit_requested=True
                    if ui:
                        ui.publish(session)
                        try:ui.poll(session,time.monotonic())
                        except (OSError,RuntimeError):pass
                    time.sleep(.2)
            if session.exit_requested:break
            session.recover_segment(session.roster or Sync())
            # Keep exit controls available even if a port is still occupied.
            for _ in range(10):
                if kb.down(F9):session.quit('F9 stop')
                if ui and not session.exit_requested:ui.poll(session,time.monotonic())
                if session.exit_requested:break
                time.sleep(.1)

def _connected(session,kb,sound,dest,port,ui):
    sync=session.roster or Sync()
    unified=isinstance(sync,FlightRoster)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as local, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as pair:
        pair.bind(('127.0.0.1',0))
        use_direct=not session.roster and detect_direct(pair,kb)
        if kb.down(F9):return session.quit('F9 stop')
        if unified:
            dest=ROSTER
            watches=[pair]
            session.source='Roster 2.4 | same-frame controls'
        elif use_direct:
            dest=DIRECT
            watches=[pair]
            session.source='Wingman Direct'
        else:
            local.bind(('127.0.0.1',port))
            watches=[local,pair]
            session.source='Probe + Pair'
            if session.roster:
                dest=ROSTER
                session.source='Probe + Roster'
        session.separate_probe=not use_direct
        print('Telemetry source',session.source)
        session.status=sync.message if unified else 'Waiting for '+session.source
        was_recovering=False
        old=kb.down(F8)
        report=ping=0
        while not session.exit_requested:
            if session.stop:
                session.recover_segment(sync)
                was_recovering=False
                if ui:ui.due=0
                report=ping=0
            now=time.monotonic()
            session.tick(now)
            if ui and not session.stop:ui.poll(session,now)
            if session.stop:continue
            if now>=ping:
                try:
                    if session.roster:sync.request(pair)
                    else:pair.sendto(b'WMD-READ' if use_direct else b'WM9-READ',dest)
                except (ConnectionResetError,ConnectionRefusedError):
                    if session.hold:session.gap(now,'Leader connection interrupted')
                ping=now+.45
            f8=kb.down(F8)
            if f8 and not old and (session.kb.focused() or session.kb.select_game()):
                session.set_pause(not session.pause,now)
                print('PAUSED' if session.pause else 'Automatic return enabled')
            old=f8
            if session.notice and not session.releases:
                sound(session.notice)
                session.notice=False
            if now>=report and not session.releases:
                s=None if session.recovering or session.link else session.latest
                print(session.display_status, f'{s.altitude:.0f} m | {s.heading%360:.0f} deg | {s.speed*3.6:.0f} km/h' if s else '', 'taps',session.taps)
                report=now+1.5
            if session.recovering and not was_recovering:
                sync.probes.clear()
                sync.pairs.clear()
                report=0
            was_recovering=session.recovering
            for sock in select.select(watches,[],[],.004)[0]:
                try:
                    raw,src=sock.recvfrom(65535 if session.roster else 4096)
                except (ConnectionResetError,ConnectionRefusedError):
                    if session.roster:
                        if session.hold:
                            if not session.recovering:session.gap(time.monotonic(),'Roster connection lost')
                        else:session.invalid('Waiting for WingmanRoster. Run SETUP_ROSTER.cmd once.')
                        sync.probes.clear()
                        sync.pairs.clear()
                    else:
                        if session.hold:session.gap(time.monotonic(),session.source+' did not reply')
                        else:session.invalid(session.source+' did not reply')
                        sync.pairs.clear()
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
                except MissingLeader as exc:
                    session.record_spacing(sync.nearest)
                    if (sock is local or unified) and sync.probes and sync.probes[-1][1]==now:
                        session.probe(sync.probes[-1][0],now)
                    if not session.hold:
                        session.invalid(str(exc),now)
                    elif not session.buffer_roster(now,str(exc)):
                        session.lost_leader(str(exc),now)
                    continue
                except MissingLocal as exc:
                    if session.hold:
                        if not session.buffer_roster(now,str(exc)):
                            session.gap(now,str(exc))
                            if session.link:session.link.suspend(session)
                    else:session.invalid(str(exc),now)
                    continue
                except LeaderLost as exc:
                    session.finish(str(exc)+'. Verify the Windows plane.')
                    break
                except GamePaused:
                    session.wait_for_game(now)
                    sync.probes.clear()
                    sync.pairs.clear()
                    continue
                except ValueError as exc:
                    if (session.roster and session.hold and str(exc).startswith((
                        'Roster updating','Late Probe stream','Telemetry backlog','Probe and Pair timestamps')) and
                        session.buffer_roster(now,str(exc))):
                        sync.pairs.clear()
                        if sock is local and sync.probes and sync.probes[-1][1]==now:
                            session.probe(sync.probes[-1][0],now)
                        continue
                    if session.hold and not str(exc).startswith(('Probe sender changed','ID CONFLICT','No unique match','Conflicting aircraft')):
                        session.gap(now,str(exc))
                        if sock is local:
                            if sync.probes and sync.probes[-1][1]==now:
                                session.probe(sync.probes[-1][0],now)
                            elif session.link:session.link.suspend(session)
                    else:
                        if not session.hold and str(exc).startswith('Probe sender changed'):
                            sync.sender=None
                            if session.roster:session.release_leader('Windows Probe restarted')
                        session.invalid(str(exc),now)
                    sync.probes.clear()
                    sync.pairs.clear()
                    continue
                # No Match is emitted before Follow. A new synchronized roster
                # is enough to show the picker again after a startup pause.
                if (session.roster and session.game_paused and not session.hold and
                        session.roster.selected is None and session.roster.seen is not None and
                        0<=now-session.roster.seen<=.10):
                    session.game_paused=False
                if session.roster and session.link and session.roster.seen is not None and now-session.roster.seen<=.10:
                    if session.roster.epoch!=session.link.epoch or session.roster.local not in (session.link.owner,None):
                        session.finish('Windows flight identity changed')
                        break
                    if session.roster.local is None:
                        # The roster is live but Windows cannot be identified.
                        # Do not use this packet to authorize local hold output.
                        session.link.suspend(session)
                        continue
                    session.record_spacing(session.roster.nearest)
                if session.roster and (session.roster.selected is None or session.roster.local is None) and not session.game_paused and not session.link:
                    session.status=session.roster.snapshot(now)['message']
                if (sock is local or unified) and sync.probes and sync.probes[-1][1]==now:
                    session.probe(sync.probes[-1][0],now)
                    if session.stop:break
                for m,at in samples:
                    if session.roster:
                        session.wire=sync.version
                        session.roster_frames+=1
                        missing=sync.partial+sync.skipped
                        if missing:
                            session.partial_frames+=1
                            session.peak_missing=max(session.peak_missing,missing)
                    session.packet(m,at,now)
                    session.autostart(now)
                    if session.stop:break
                if session.stop:break


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--roster',action='store_true')
    args=parser.parse_args()
    b,path=profile()
    print('Wingman 2.7.2 | F6F Hellcat | SimplePlanes 2 flight')
    print('Profile',path)
    print('Fly Windows and let go. Automatic hold and join after 1.5 seconds hands off.')
    print('Your flight keys take priority. F8 pauses/resumes, F9 ends the session.')
    print('Link loss holds heading and altitude with fresh Windows data. Rejoin is automatic. F9 stops.')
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
    if args.roster:
        session.fast=True
        session.roster=FlightRoster(kb)
        print('Roster 2.4 required. Check Windows against your gauges, then Follow the Mac.')
    from panel import Panel
    ui=Panel()
    print('Game pause releases keys. Resume the same flight to rejoin automatically.')
    print('Ignored inputs put Wingman in standby. Check the Windows aircraft and controls before resuming.')
    print('F4 Classic/Sport, F5 left, F6 trail, F7 right. F8 pause/resume. F9 stop.')
    try:
        try:ui.open(session)
        except OSError as exc:
            if session.roster:raise
            print('Panel unavailable. Game shortcuts still work.',exc)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='FlightLog') as archive:
            session.archiver=archive
            try:run(session,kb,sound,ui=ui)
            finally:
                kb.release()
                if session.exit_requested:ui.publish(session)
    except KeyboardInterrupt:session.quit('Ctrl+C stop')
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
                if session.hold or not session.standby:session.save_segment()
                time.sleep(.65)
            finally:ui.close()

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,OverflowError) as exc:sys.exit('Stopped: '+str(exc))

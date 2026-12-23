"""Wingman 0.8, solo SP2 game test. Default mode only previews the proposed taps."""
from leader import Scenario,VirtualLeader
from follower import Follower,Sample
import argparse,csv,datetime,socket,sys,time
from pathlib import Path
from bindings import Bindings
from hold import Frame,Hold,discontinuity,readiness,PROFILES,HELLCAT
from windows_keys import Windows,F8,F9

ROOT=Path(__file__).resolve().parent
LIMIT=90.
STAMP=.18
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
    def __init__(self,kb,binding,live,flight=HELLCAT,turn=0,target=None):
        self.flight=flight
        self.turn=turn
        self.target=target
        self.route=None
        self.virtual=None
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
        self.source=None

    def finish(self,why):
        self.stop=why
        if self.live:self.kb.release()
        self.release_at=None

    def tick(self,now):
        if self.stop:return
        if self.kb.down(F9): return self.finish('F9 stop')
        if self.hold is None:
            if self.latest is not None and now-self.arrival>STAMP:
                self.latest=None
                self.stable=0
                self.last_reset=f'No telemetry for {1000*(now-self.arrival):.0f} ms'
                self.status=self.last_reset
            return
        if not self.kb.focused():return self.finish('Game lost focus')
        if self.live:
            if self.kb.override():return self.finish('Manual control or stop key')
        elif any(self.kb.down(key) for key in (27,18,91,92,9,13)):
            return self.finish('Menu or stop key')
        if now-self.arrival>STAMP:return self.finish('Telemetry timeout')
        if now-self.at>=LIMIT:return self.finish('90-second test complete')
        if self.release_at is not None and now>=self.release_at:
            if self.live:
                self.kb.release()
                self.release_log.append(now-self.release_at)
            gap=now-self.release_at
            self.release_at=None
            if gap>.045:return self.finish('Late key release')

    def waiting(self,now):
        if self.latest is None:return self.status
        age=now-self.arrival
        if age>.10:return f'Last packet {age*1000:.0f} ms old (limit 100 ms)'
        blockers=[]
        if self.stable<MIN_FRAMES:
            blockers.append(f'Stream {self.stable}/{MIN_FRAMES}, last reset: {self.last_reset}')
        reason=readiness(self.latest,self.flight)
        if reason: blockers.append(reason)
        return ' | '.join(blockers)

    def arm(self,now):
        if self.hold or self.stop:return False
        reason=self.waiting(now)
        if not reason and self.kb.override():
            reason='Release keyboard controls and modifiers'
        if not reason and not self.kb.select_game():
            reason='Focus SimplePlanes 2.exe before pressing F8'
        if not reason and self.target is not None:
            try:
                self.virtual=VirtualLeader(self.target,self.latest,self.flight)
                self.route=Follower(self.target.trail_m,self.latest,self.flight,self.virtual.observe(0.))
            except ValueError as exc:reason=str(exc)
        if reason:
            self.status=reason
            detail=f'F8 refused: {reason} | stream {self.stable}/{MIN_FRAMES} | previous reset: {self.last_reset}'
            r=self.latest
            if r:
                detail+=f' | seq {r.seq}, {r.speed*3.6:.2f} km/h, bank {r.bank:.2f}, pitch {r.pitch:.2f}, vy {r.vy:.2f}, pitch/roll/yaw inputs {r.pitch_input:.3f}/{r.roll_input:.3f}/{r.yaw_input:.3f}'
            self.attempts.append(detail)
            return False
        self.hold=Hold(self.latest,self.flight,self.turn)
        self.hold.following=self.route is not None
        self.start_game=self.latest.game
        self.at=now
        self.status='ACTIVE' if self.live else 'PREVIEW'
        return True

    def packet(self,data,src,now):
        if self.stop:return
        try: s=Frame.parse(data)
        except ValueError as exc:
            if self.hold:return self.finish(str(exc))
            self.latest=None
            self.stable=0
            self.last_reset=self.status=str(exc)
            return
        bad=''
        if self.latest is not None:
            if src!=self.source:bad='UDP sender changed'
            elif now-self.arrival>STAMP:bad=f'Packet gap {(now-self.arrival)*1000:.0f} ms'
            else:bad=discontinuity(self.latest,s)
        if bad and self.hold:return self.finish(bad)
        self.latest=s
        self.arrival=now
        self.source=src
        if not self.hold:
            # A maneuver cannot invalidate otherwise continuous telemetry.
            if bad:
                self.last_reset=bad
                self.stable=0
            self.stable=min(MIN_FRAMES,self.stable+1)
            self.status=self.waiting(now) or 'READY 12/12 - focus SP2 and press F8'
            return
        t=now-self.at
        if abs((s.game-self.start_game)-t)>.25:return self.finish('Game clock and wall clock diverged')
        fault=''
        if self.live and self.pending:
            axis,direction,initial,when=self.pending
            delta={'pitch':-s.pitch_input,'roll':s.roll_input,'throttle':s.throttle-initial}[axis]*direction
            threshold=.003 if axis=='throttle' else .04
            if delta>=threshold:
                self.pending=None
                self.successes+=1
            elif delta< -threshold*2:
                fault='Unexpected '+axis+' input direction'
            elif t-when>.32:
                self.misses+=1
                self.pending=None
                fault='No visible '+axis+' response to tap'
        if self.route:
            try:
                current=self.virtual.observe(s.game-self.start_game)
                nav=self.route.step(s,current)
            except ValueError as exc:
                return self.finish(str(exc))
            self.hold.alt=nav.slot_altitude_m
            self.hold.slot_vy=nav.slot_vy_mps
            self.hold.hdg=nav.steer_heading_deg
            self.hold.spd=nav.commanded_kmh/3.6
            self.status=('LIVE' if self.live else 'PREVIEW')+f' | {nav.leader_time_s:.1f}s altitude target {nav.slot_altitude_m:.0f} m | gap {nav.separation_m:.0f} m, slot error {nav.slot_error_m:.1f} m'
        problem=self.hold.limits(s)
        if problem and self.live:fault=fault or problem
        if not self.live and (problem or not self.route):
            self.status='PREVIEW - recording only: '+problem if problem else 'PREVIEW'
        tap=None
        if fault:
            pass
        elif problem:
            # Keep recording manual flight, but do not suggest commands outside hold limits.
            self.hold.prev=s
            self.hold.filtered_vy=s.vy
            self.hold.roll_rate=self.hold.pitch_rate=self.hold.accel=0.
        elif self.pending is None and self.release_at is None and t>.15:
            tap=self.hold.update(s,t)
        key=''
        if tap:
            key=next(iter(self.b.keys(**{tap.axis:tap.direction})))
            if self.live:
                if self.kb.down(F9) or self.kb.override() or not self.kb.focused():
                    fault='Focus or input changed'
                    key=''
                    tap=None
                else:
                    self.kb.press(key)
                    self.pending=tap.axis,tap.direction,s.throttle,t
            if tap:
                self.release_at=now+tap.seconds
                self.taps+=1
        a,h,v=self.hold.errors(s)
        if self.route:self.route.history.append(nav)
        self.preview_limits.append(problem if not self.live else '')
        self.rows.append([round(t,5),*vars(s).values(),s.speed,a,h,v,key,round(tap.seconds*1000,1) if tap else ''])

        if fault:self.finish(fault)

    def save(self,folder):
        if not self.hold and not self.attempts:return
        folder.mkdir(exist_ok=True,parents=True)
        mode='live' if self.live else 'preview'
        path=folder/(mode+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        if self.attempts:
            log=folder/('activation-'+path.name+'.txt')
            log.write_text('Wingman 0.8 / '+self.flight.name+' / '+mode+'\n'+'\n'.join(self.attempts)+'\nEnd: '+self.stop+'\n',encoding='utf-8')
            print('Activation diagnostics:',log)
        if not self.hold:return
        with path.with_suffix('.csv').open('x',newline='',encoding='utf8') as fp:
            writer=csv.writer(fp)
            writer.writerow(['elapsed_s',*Frame.__annotations__,'speed','alt_error','heading_error','speed_error','tap','requested_ms','speed_kmh','target_kmh','speed_error_kmh','preview_limit']+(list(Sample._fields) if self.route else []))
            writer.writerows(row+[3.6*row[-6],3.6*(row[-6]+row[-3]),3.6*row[-3],why]
                             +(list(self.route.history[i]) if self.route else [])
                             for i,(row,why) in enumerate(zip(self.rows,self.preview_limits,strict=True)))
        lines=['Wingman 0.8 / '+mode+' / '+self.flight.name,self.stop,
               f'Start heading {self.hold.initial_heading%360:.2f} deg | start altitude {self.route.alt if self.route else self.hold.alt:.1f} m',
               f'{len(self.rows)} samples, {self.taps} '+('requested taps' if self.live else 'proposed taps only')]
        if self.route:
            lines.append(f'Route seed {self.virtual.seed}')
            lines.extend(self.route.summary())
            first=next((r for r in self.rows if r[-2] in ('Shift','Control')),None)
            if first:lines.append(f'First throttle command {first[-2]} at {first[0]:.2f} s')
        else:lines.append(f'Heading target {self.hold.hdg%360:.2f} deg')
        if self.live:
            lines.append(f'{self.successes} taps with corresponding telemetry changes')
            if self.release_log:lines.append(f'Max scheduled release overrun: {1000*max(self.release_log):.1f} ms')
        if self.rows:
            lines.append(f'Time recorded: {self.rows[-1][0]:.2f} seconds')
            lines.append(f'Final heading {self.rows[-1][12]%360:.2f} deg | remaining heading error {self.rows[-1][-4]:+.2f} deg')
            lines.append('Taps by key: '+', '.join(f'{k} {sum(row[-2]==k for row in self.rows)}' for k in ('KeyW','KeyS','KeyA','KeyD','Shift','Control')))
            lines.append(f'Final speed {3.6*self.rows[-1][-6]:.1f} km/h | final throttle {self.rows[-1][13]:.0%}')
            for j,label in [(-5,'Altitude relative to slot (m)'),(-4,'Steering heading (deg)'),(-3,'Speed (m/s)')]:
                e=[abs(row[j]) for row in self.rows]
                lines.append(f'{label}: mean absolute error {sum(e)/len(e):.2f}, max {max(e):.2f}')
            speeds=[abs(row[-3])*3.6 for row in self.rows]
            lines.append(f'Commanded speed (km/h): mean absolute error {sum(speeds)/len(speeds):.2f}, max {max(speeds):.2f}')
        if not self.live:
            lines.append('Preview recorded manual flight only. Wingman sent no keys.')
            lines.append(f'Samples beyond live limits with suggestions suspended: {sum(bool(x) for x in self.preview_limits)}')
        path.with_suffix('.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
        print('\n'.join(lines),'\nLog:',path)
        if self.route and self.rows:
            from report import save_report
            save_report(path.with_suffix('.html'),self.route,self.rows,lines)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--profile',choices=PROFILES,default='hellcat')
    args=parser.parse_args()
    target=Scenario.load()
    flight=PROFILES[args.profile]
    print('Wingman 0.8 |',flight.name,'| F8 activation:',flight.band)
    print(f'After F8: {flight.stop_low:g}-{flight.stop_high:g} km/h | Altitude drift and vertical speed unrestricted')
    print('Virtual leader:',target.describe())
    print('F8 starts a 90-second trial. Leader is virtual and only visible in the saved report. F9 exits.')
    b,path=profile()
    print('SP2 profile:',path,'\nW down, S up, A left, D right, Shift more power, Ctrl less.')
    print('Solo game only. Close the v0.3 receiver, leave the Probe installed.')
    if args.live:
        print('LIVE: up to 90 seconds of Windows key taps. Only use in an open solo flight, no chat or menus.')
        print('F9 stops. Disarm before switching windows. Lost focus, pauses or stale telemetry end this run.')
        if input('Type LIVE to enable F8 for one trial: ').strip()!='LIVE':return
    else:print('PREVIEW only. No keys sent. Center controls for F8, then fly manually. F9 ends the recording.')
    kb=Windows()
    session=Session(kb,b,args.live,flight,target=target)
    print(f'Fly nearly level at {flight.band}. Release flight keys. Press F8 in the game to capture targets.')
    print('The stream warms up while you fly. Release flight keys and tap F8 once near level. Failed attempts are never queued.')
    print('One high tone starts. Two high tones end a full trial. Low means refused or stopped. F9 exits.')
    import winsound
    def tone(ok):
        try:winsound.Beep(970 if ok else 370,65)
        except RuntimeError:pass
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',5563))
            sock.settimeout(.006)
            old=kb.down(F8); report=0; started=time.monotonic()
            while not session.stop:
                now=time.monotonic()
                session.tick(now)
                if session.stop:break
                if not session.hold and now-started>300:session.finish('No activation after five minutes');break
                f8=kb.down(F8)
                if f8 and not old and not session.hold:
                    ok=session.arm(now)
                    tone(ok)
                    if ok:print(f'Seed {session.virtual.seed} | Leader {target.trail_m:g} m ahead | Captured {session.hold.spd*3.6:.1f} km/h at {session.hold.alt:.0f} m | target heading {session.hold.hdg%360:.1f} deg')
                    if not ok:print(session.attempts[-1])
                old=f8
                try: data,src=sock.recvfrom(2048)
                except socket.timeout:
                    if session.latest is None and time.monotonic()>=report:
                        print('Waiting for Probe packets on 127.0.0.1:5563. Start solo flight and unpause.')
                        report=time.monotonic()+5
                    continue
                now=time.monotonic()
                session.tick(now)
                if session.stop:break
                session.packet(data,src,now)
                if now>=report and session.release_at is None:
                    r=session.latest
                    msg=f'{r.altitude:.0f} m / {r.heading%360:.1f} deg / {r.speed*3.6:.1f} km/h ({r.speed:.1f} m/s)' if r else ''
                    last=next((row[-2] for row in reversed(session.rows) if row[-2]),'-')
                    print(session.status,msg, 'taps',session.taps,'last',last)
                    report=now+1
    except KeyboardInterrupt:session.stop='Cancelled'
    except Exception as exc:
        session.stop=str(exc)
        raise
    finally:
        try:
            kb.release()
        finally:
            print('Stopped.',session.stop)
            if session.stop=='90-second test complete':
                tone(True)
                tone(True)
            else:tone(False)
            session.save(ROOT/'run_v8')

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,OverflowError) as exc:sys.exit('Stopped: '+str(exc))

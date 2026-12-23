"""Wingman 1.1. Private SimplePlanes 2 hold and follow test."""
from track import Track,Sync,DEST
import select
from follower import Follower,Sample
import argparse,csv,datetime,socket,sys,time
from pathlib import Path
from bindings import Bindings
from hold import Frame,Hold,discontinuity,readiness,HELLCAT
from windows_keys import Windows,F8,F9

ROOT=Path(__file__).resolve().parent
LIMIT=600.
TRAIL=200.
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
        self.throttle_misses=0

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
        if now-self.at>=LIMIT:return self.finish('Ten-minute test complete')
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
        if not reason and self.matched.separation<45:
            reason='Separate the planes by at least 45 m before F8'
        if reason:
            self.status=reason
            detail=f'F8 refused: {reason} | stream {self.stable}/{MIN_FRAMES} | previous reset: {self.last_reset}'
            r=self.latest
            if r:
                detail+=f' | seq {r.seq}, {r.speed*3.6:.2f} km/h, bank {r.bank:.2f}, pitch {r.pitch:.2f}, vy {r.vy:.2f}, pitch/roll/yaw inputs {r.pitch_input:.3f}/{r.roll_input:.3f}/{r.yaw_input:.3f}'
            self.attempts.append(detail)
            return False
        self.hold=Hold(self.latest,self.flight,self.turn)
        self.start_alt=self.latest.altitude
        self.hold.spd=max(76.,self.hold.spd)
        self.joined=self.matched.label
        self.start_game=self.latest.game
        self.at=now
        self.status='ACTIVE' if self.live else 'PREVIEW'
        return True

    def invalid(self,reason):
        if self.hold:return self.finish(reason)
        self.stable=0
        self.latest=self.matched=None
        self.track=Track()
        self.last_reset=self.status=reason

    def packet(self,m,at,now):
        if self.stop:return
        s=m.frame
        if self.latest is not None:
            bad=discontinuity(self.latest,s)
            if self.matched.key!=m.key:bad='Aircraft identity changed'
            if at-self.arrival>STAMP:bad='Pair gap'
            if bad:return self.invalid(bad)
        else:
            self.track=Track()
        try:self.track.push(m,self.route is not None)
        except ValueError as exc:return self.invalid(str(exc))
        self.latest=s
        self.matched=m
        self.arrival=at
        if not self.hold:
            self.stable=min(MIN_FRAMES,self.stable+1)
            self.status=self.waiting(now) or 'READY | '+m.label+' | F8 to arm auto-join'
            return
        if m.separation<40:return self.finish('Planes closer than 40 m. Take over.')
        self.closest=min(self.closest or m.separation,m.separation)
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
                if axis=='throttle':self.throttle_misses=0
            elif delta< -threshold*2:
                fault='Unexpected '+axis+' input direction'
            elif t-when>(.48 if axis=='throttle' else .32):
                self.misses+=1
                self.pending=None
                if axis=='throttle':
                    self.throttle_misses+=1
                    # Recompute using the current game state. Never blindly send
                    # another input when the desired speed may have changed.
                    if self.throttle_misses>=3:fault='Three unconfirmed throttle taps'
                else:fault='No visible '+axis+' response to tap' 
        if self.route is None:
            self.status=('HOLD' if self.live else 'PREVIEW HOLD')+' | '+(self.track.reason or 'Confirming flight')+f' | gap {m.separation:.0f} m'
            if self.track.ready and t>=.12:
                self.route=Follower.from_track(TRAIL,s,self.flight,self.track.path)
                self.hold.following=True
                self.join_time=now
                self.notice='approach'
                self.status=f'Auto-join started | {self.route.trail:.0f} m trail'
                self.hold_rows.append((s.game-self.start_game,m.separation,m.error,m.skew*1000,self.status))
                if fault:self.finish(fault)
                return
        if self.route:
            try:
                current=self.track.last._replace(t=s.game-self.route.game0)
                prior=self.route.phase
                nav=self.route.step(s,current)
                if prior!=self.route.phase and self.route.phase=='IN FORMATION':
                    self.notice='join' 
            except ValueError as exc:
                return self.finish(str(exc))
            self.hold.alt=nav.slot_altitude_m+self.route.height_offset
            self.hold.slot_vy=nav.slot_vy_mps
            self.hold.hdg=nav.steer_heading_deg
            self.hold.spd=nav.commanded_kmh/3.6
            self.status=('LIVE' if self.live else 'PREVIEW')+f' | {self.route.phase} | {nav.leader_time_s:.1f}s | gap {nav.separation_m:.0f} m | slot {nav.slot_error_m:.1f} m | throttle misses {self.misses}'
        problem=self.hold.limits(s)
        if problem and self.live:fault=fault or problem
        if not self.live and problem:
            self.status='PREVIEW - recording only: '+problem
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
        if self.route:
            self.route.history.append(nav)
            self.preview_limits.append(problem if not self.live else '')
            self.rows.append([round(now-self.join_time,5),*vars(s).values(),s.speed,a,h,v,key,round(tap.seconds*1000,1) if tap else ''])
            self.diag.append([m.error,1000*m.skew,self.track.adjust,m.probe_seq,m.key[0],m.key[1],m.key[-1].upper(),self.route.phase,self.hold.alt,self.misses])
        else:
            self.hold_rows.append((s.game-self.start_game,m.separation,m.error,m.skew*1000,self.status))
        if fault:self.finish(fault)

    def save(self,folder,*,demo=False):
        if not self.hold and not self.attempts:return
        folder.mkdir(exist_ok=True,parents=True)
        mode='simulation' if demo else 'live' if self.live else 'preview'
        path=folder/(mode+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        if self.attempts:
            log=folder/('activation-'+path.name+'.txt')
            log.write_text('Wingman 1.1 / '+self.flight.name+' / '+mode+'\n'+'\n'.join(self.attempts)+'\nEnd: '+self.stop+'\n',encoding='utf-8')
            print('Activation diagnostics:',log)
        if not self.hold:return
        if self.hold_rows:
            with (folder/(path.name+'-hold.csv')).open('x',newline='',encoding='utf8') as f:
                w=csv.writer(f)
                w.writerow(['hold_s','separation_m','match_error_m','probe_skew_ms','status'])
                w.writerows(self.hold_rows)
        with path.with_suffix('.csv').open('x',newline='',encoding='utf8') as fp:
            writer=csv.writer(fp)
            writer.writerow(['elapsed_s',*Frame.__annotations__,'speed','alt_error','heading_error','speed_error','tap','requested_ms','speed_kmh','target_kmh','speed_error_kmh','preview_limit']+(list(Sample._fields) if self.route else [])+["match_error_m","probe_skew_ms","horizontal_filter_m","probe_seq","a_id","b_id","windows_track","phase","target_altitude_m","missed_responses"])
            writer.writerows(row+[3.6*row[-6],3.6*(row[-6]+row[-3]),3.6*row[-3],why]
                             +(list(self.route.history[i]) if self.route else [])+self.diag[i]
                             for i,(row,why) in enumerate(zip(self.rows,self.preview_limits,strict=True)))
        lines=['Wingman 1.1 / '+mode+' / '+self.flight.name,self.stop,
               f'Start heading {self.hold.initial_heading%360:.2f} deg | start altitude {self.start_alt:.1f} m',
               f'{self.taps} '+('requested taps' if self.live else 'proposed taps only')]
        lines.extend([self.joined,f'Hold samples {len(self.hold_rows)} | taps include hold and follow'])
        if self.closest is not None:lines.append(f'Closest sampled 3D gap {self.closest:.2f} m')
        if self.diag:lines.append(f'Peak local match error {max(v[0] for v in self.diag):.3f} m | peak horizontal filter adjustment {max(v[2] for v in self.diag):.3f} m')
        if self.route:
            lines.append(f'Auto-join steering after {self.join_time-self.at:.2f} s | {len(self.rows)} approach + follow samples')
            lines.extend(self.route.summary())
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
            lines.append(f'Samples beyond live limits with suggestions suspended: {sum(bool(x) for x in self.preview_limits)}')
        path.with_suffix('.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
        print('\n'.join(lines),'\nLog:',path)
        if self.route and self.rows:
            from report import save_report
            save_report(path.with_suffix('.html'),self.route,self.rows,lines,phases=[q[7] for q in self.diag],demo=demo)

def run(session,kb,sound,dest=DEST,port=5563):
    sync=Sync()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as local, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as pair:
        local.bind(('127.0.0.1',port))
        pair.bind(('127.0.0.1',0))
        old=kb.down(F8)
        report=ping=0
        started=time.monotonic()
        while not session.stop:
            now=time.monotonic()
            session.tick(now)
            if session.stop:break
            if not session.hold and now-started>600:
                session.finish('No activation in ten minutes')
                break
            if now>=ping:
                pair.sendto(b'WM9-READ',dest)
                ping=now+.45
            f8=kb.down(F8)
            if f8 and not old and not session.hold:
                ok=session.arm(now)
                sound('armed' if ok else 'refused')
                if not ok:print(session.attempts[-1])
                else:print(session.joined,'| Armed. Fly the Mac. Auto-join will start when moving.')
            old=f8
            if session.notice and session.release_at is None:
                sound(session.notice)
                session.notice=False
            if now>=report and session.release_at is None:
                s=session.latest
                print(session.status, f'{s.altitude:.0f} m | {s.heading%360:.0f} deg | {s.speed*3.6:.0f} km/h' if s else '', 'taps',session.taps)
                report=now+1.5
            for sock in select.select([local,pair],[],[],.004)[0]:
                try:
                    raw,src=sock.recvfrom(4096)
                except (ConnectionResetError,ConnectionRefusedError):
                    session.invalid('Pair plugin did not reply')
                    sync=Sync()
                    continue
                now=time.monotonic()
                session.tick(now)
                if session.stop:break
                try:
                    samples=list(sync.feed(sock is pair,raw,src,now))
                except ValueError as exc:
                    session.invalid(str(exc))
                    sync=Sync()
                    continue
                for m,at in samples:
                    session.packet(m,at,now)
                    if session.stop:break
                if session.stop:break


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    b,path=profile()
    print('Wingman 1.1 | F6F Hellcat | private two-player SimplePlanes 2')
    print('Profile',path,'| F8 arms auto-join at',HELLCAT.band)
    print('F9 stops. Up to 10 minutes total. Take over Windows when the test stops.')
    print('Fly the Mac normally. Windows will attempt to join 200 m behind you.')
    if args.live:
        print('Live taps on Windows. Stay near F9. No terrain or collision avoidance.')
        print('No chat or menus. Stop before switching Windows applications.')
        if input('Type LIVE to enable F8 for one trial: ').strip()!='LIVE':return
    else:print('PREVIEW only. You must fly Windows manually. No keys sent.')
    import winsound,threading
    def sound(which):
        def play():
            try:
                for pitch in {'armed':[960],'refused':[360],'approach':[750,960],'join':[1200,1400,1600],
                              'stop':[330,280],'done':[980,980,980]}[which]:
                    winsound.Beep(pitch,90)
                    time.sleep(.06)
            except RuntimeError:pass
        threading.Thread(target=play,daemon=True).start()
    kb=Windows()
    session=Session(kb,b,args.live)
    try:
        run(session,kb,sound)
    except KeyboardInterrupt:session.stop='Cancelled'
    except Exception as exc:
        session.stop=str(exc)
        raise
    finally:
        try:kb.release()
        finally:
            print('Stopped.',session.stop)
            sound('done' if session.stop=='Ten-minute test complete' else 'stop')
            session.save(ROOT/'run_v11')
            time.sleep(.5)

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,OverflowError) as exc:sys.exit('Stopped: '+str(exc))

"""Optional local control panel for one Wingman process. No dependencies or downloads."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,math,secrets,threading,webbrowser,time
from queue import SimpleQueue,Empty
from formation import Formation,MODES,relative
from hold import wrap
from centering import describe

class Panel:
    def __init__(self):
        self.commands=SimpleQueue()
        self.sizes=dict(left=100,trail=200,right=100)
        self.snapshot={}
        self.due=0
        self.server=None
        self.old=[False]*3
        self.f4=False

    def open(self,session,launch=True):
        page=Path(__file__).with_name('panel.html').read_bytes()
        token='/'+secrets.token_urlsafe(24)+'/'
        self.publish(session)
        ui=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def setup(self):
                super().setup()
                self.connection.settimeout(2)
            def respond(self,data,kind='application/json'):
                self.send_response(200)
                self.send_header('Content-Type',kind+'; charset=utf-8')
                self.send_header('Content-Length',str(len(data)))
                self.send_header('Cache-Control','no-store')
                self.send_header('Referrer-Policy','no-referrer')
                self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
                self.end_headers()
                try:self.wfile.write(data)
                except OSError:pass
            def do_GET(self):
                if self.headers.get('Host')!=host:return self.send_error(403)
                if self.path==token:return self.respond(page,'text/html')
                if self.path==token+'state':return self.respond(json.dumps(ui.snapshot,allow_nan=False).encode())
                self.send_error(404)
            def do_POST(self):
                if (self.path!=token+'control' or self.headers.get('Origin')!=origin or
                    self.headers.get('Host')!=host or self.headers.get('Content-Type')!='application/json'):
                    return self.send_error(403)
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    if not 0<n<=192:raise ValueError()
                    req=json.loads(self.rfile.read(n))
                    cmd=req['cmd']
                    if cmd=='select':item=Formation(req['mode'],req['spacing'])
                    elif cmd in ('leader','windows'):
                        if type(req['id']) is not int or not isinstance(req['epoch'],str):raise ValueError()
                        item=(cmd,req['epoch'],req['id'])
                    elif cmd in ('clear','resetPlanes','pause','resume','stop','sport','classic'):item=cmd
                    else:raise ValueError()
                except (KeyError,ValueError,TypeError):return self.send_error(400)
                ui.commands.put(item)
                self.respond(b'{}')
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        host='127.0.0.1:'+str(self.server.server_port)
        origin='http://'+host
        self.url=origin+token
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        print('Windows panel',self.url)
        if launch:threading.Thread(target=webbrowser.open,args=(self.url,),daemon=True).start()

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()

    def publish(self,s):
        form=s.form
        state=dict(fast=s.fast,live=s.live,mode=form.mode,spacing=form.spacing,sizes=self.sizes.copy(),
                   source=s.source,status=s.display_status,pause=s.pause,phase='Waiting',
                   stopped=s.stop if s.exit_requested else '',standby=s.standby,handback=s.can_wake,
                   gap=None,error=None,point=None,target=None,speed=None,height=None,turnBack=0,turnGuard=False,turnFocus=False,steepDive=False,capture=0)
        if s.exit_requested:state['phase']='Stopped'
        elif s.standby:state['phase']='Standby'
        elif s.game_paused:state['phase']='Game paused'
        elif s.pause:state['phase']='Paused'
        elif s.buffering:state['phase']='Checking signal'
        elif s.recovering:state['phase']='Recovering'
        elif s.handback is not None:state['phase']='Recovering' if s.restoring else 'Manual'
        elif s.route:
            state['phase']=s.route.phase.title()
            if s.route.phase=='REPOSITIONING':
                state['phase']={'DROP BACK':'Dropping back','ALIGN':'Moving across'}.get(s.route.join.stage,'Repositioning')
        elif s.hold:state['phase']='Holding'
        elif s.latest:state['phase']='Standby'
        state['axes']=state['motion']=''
        if (s.latest and not s.stop and not s.game_paused and not s.link and
                not s.recovering and not s.buffering and
                (not s.hold or s.handback is not None or s.pause)):
            f=s.latest
            state['axes']=(f'Game inputs    Pitch {f.pitch_input:+.2%}    Roll {f.roll_input:+.2%}'
                           f'    Yaw {f.yaw_input:+.2%}')
            if s.center.start and not s.pause:state['phase']='Checking center'
        if any(s.center.zero) and not s.stop:
            state['axes']+=('    ·    ' if state['axes'] else '')+'Learned center    '+describe(s.center.zero)
        if (s.hold and s.hold.following and (s.hold.recovering_height or s.hold.climb_power>.40) and
            not s.pause and not s.stop and s.handback is None and not s.recovering and not s.buffering):
            state['phase']='Recovering height'
        if s.latest and s.track.last and not s.recovering and not s.stop and not s.buffering:
            f,o=s.latest,s.track.last
            forward,right=relative(f,o)
            state.update(gap=round(math.hypot(forward,right),1),point=[right,-forward,wrap(f.heading-o.course)],
                         speed=round(f.speed*3.6))
            if s.route and s.route.history:
                last=s.route.history[-1]
                if last.formation==form.mode and last.spacing_m==form.spacing:
                    dx,dz=last.slot_x-o.x,last.slot_z-o.z
                    a=math.radians(o.course)
                    if not s.link and not s.game_paused and not s.leader_wait:
                        state['height']=round(f.altitude-last.slot_altitude_m)
                        if (s.fast and s.hold and s.hold.following and not s.pause
                            and s.handback is None and last.response=='Sport'):
                            state['motion']=(f'Bank {f.bank:+.0f}° → {s.hold.request_bank:+.0f}° target'
                                f'    ·    Vertical speed {f.vy:+.1f} → {s.hold.request_vy:+.1f} m/s target'
                                +('    ·    Pullout' if s.hold.vertical.recovery>.05 else ''))
                            if s.hold.completion.guard>.05:
                                state['motion']+=f'    ·    Finishing turn ({abs(s.hold.course_error):.0f}° remaining)'
                            elif s.hold.crest_pull>.05:
                                state['motion']+='    ·    Tight turn'
                            if abs(s.route.rollout.adjustment)>.1:
                                state['motion']+='    ·    Early rollout'
                            if s.hold.power.adjustment>.9:
                                state['motion']+='    ·    Dive power'
                            state['turnBack']=round(last.turn_trail_m)
                            state['turnFocus']=s.hold.turn_focus>.05
                            state['steepDive']=s.hold.request_vy< -55.
                            state['turnGuard']=s.hold.turn_guard>.05
                            state['capture']=round(last.capture_correction_kmh,1)
                    state.update(target=[dx*math.cos(a)-dz*math.sin(a),-dx*math.sin(a)-dz*math.cos(a)],error=round(last.slot_error_m,1))
        if s.roster:
            view=s.roster.snapshot()
            if s.game_paused:view.update(rows=[],ready=False,message='Game paused')
            view.update(bridged=len(s.brief_gaps),holds=sum(g['reason']!='Game paused' for g in s.gaps))
            state['roster']=view
            if not s.stop and not s.standby and not s.game_paused and view['selected'] is None:
                state['phase']='Choose leader'
            if (view.get('unified') and not s.stop and not s.standby and not s.game_paused
                    and not s.pause and view['local'] is None):
                state['phase']='Identify Windows' if view['rows'] else 'Waiting for roster'
        if s.link and not s.stop:
            h=s.link
            state.update(gap=None,error=None,point=None,target=None,speed=None,height=None,turnBack=0,turnGuard=False,turnFocus=False,steepDive=False,capture=0)
            if h.local_ok:state['speed']=round(h.frame.speed*3.6)
            state['link']=dict(heading=round(h.heading,1)%360,altitude=round(h.altitude),
                               ready=h.ready(s,time.monotonic()),preferred=h.preferred,reason=h.reason,
                               local=h.local_ok,
                               actual=([round(h.frame.heading%360,1)%360,round(h.frame.altitude)]
                                       if h.local_ok and h.frame else None))
            state['phase']=('Game paused' if s.game_paused else 'Paused' if s.pause else
                            'Waiting for Windows' if not h.local_ok else 'Manual' if s.handback is not None
                            else 'Holding course')
        self.snapshot=state

    def poll(self,s,now):
        f4=s.kb.down(0x73)
        if f4 and not self.f4 and not s.kb.down(18) and (s.kb.focused() or s.kb.select_game()) and not s.kb.menu():
            self.commands.put('classic' if s.fast else 'sport')
        self.f4=f4
        for i,mode in enumerate(MODES):
            down=s.kb.down(0x74+i)
            if down and not self.old[i] and (s.kb.focused() or s.kb.select_game()) and not s.kb.menu():
                self.commands.put(Formation(mode,self.sizes[mode]))
            self.old[i]=down
        for _ in range(8):
            try:item=self.commands.get_nowait()
            except Empty:break
            if item=='stop':
                s.quit('Panel stop')
                break
            if isinstance(item,tuple) and item[0]=='leader':
                if s.roster and not s.game_paused and s.roster.choose(item[1],item[2],now):
                    if s.link:s.link.preferred=item[2]
                    s.status='Leader selected | verifying aircraft'
            elif isinstance(item,tuple) and item[0]=='windows':
                if (not s.game_paused and not s.hold and hasattr(s.roster,'set_owner') and
                        s.roster.set_owner(item[1],item[2],now)):
                    s.invalid(s.roster.message,now)
            elif item=='resetPlanes':
                s.reset_aircraft()
            elif item=='clear':
                if s.roster:s.release_leader('Leader selection cleared')
            elif item in ('sport','classic'):
                s.set_response(item=='sport')
            elif isinstance(item,Formation):
                if item.mode=='trail':self.sizes['trail']=item.spacing
                else:self.sizes.update(left=item.spacing,right=item.spacing)
                s.select(item)
            else:
                s.set_pause(item=='pause',now)
            self.due=0
        if now>=self.due:
            self.publish(s)
            self.due=now+.15

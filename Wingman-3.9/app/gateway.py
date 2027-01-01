"""Optional second Wingman panel. Normal controller endpoints stay on loopback."""
from collections import deque
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import socket
import threading
import time
from urllib.parse import urlsplit
import webbrowser
import networks
from phone_qr import matrix
from radio import Radio

ROOT=Path(__file__).resolve().parent
TTL=120
CSP=("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
     "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")

def content(file):
    return (ROOT/file).read_text(encoding='utf-8')

def pages(original):
    desk=original.replace('</body>',content('desktop.html')+'\n'+content('radio.html')+'\n</body>')
    # Patch only the LAN copy. Some Wingman versions use a file preview
    # flag that also treats all hosts except 127.0.0.1 as offline.
    phone,count=re.subn(r"""location\.hostname\s*!==?\s*['"]127\.0\.0\.1['"]""",
                        'false',original)
    if not count or not all(s in original for s in ('<head>','</body>','id="canvas"','id="roster"')):
        raise ValueError('This controller has a different panel layout. Your original files are unchanged.')
    phone,n=re.subn(r'(function\s+send\s*\(\s*(\w+)\s*\)\s*\{)',
                    lambda m:m[1]+'return window.wmSend('+m[2]+');',phone,count=1)
    if not n:
        raise ValueError('The send function in this panel is incompatible with phone access.')
    phone=phone.replace('<head>','<head>\n'+content('session.html'),1)
    phone=phone.replace('</body>',content('touch.html')+'\n</body>')
    return desk.encode('utf-8'),phone.encode('utf-8')

def exact(h,name,expected):
    return h.headers.get_all(name,[])==[expected]

def request_body(h,limit):
    sizes=h.headers.get_all('Content-Length',[])
    if (not exact(h,'Content-Type','application/json') or 'Transfer-Encoding' in h.headers
            or len(sizes)!=1 or not re.fullmatch('[0-9]{1,4}',sizes[0])):
        return None
    n=int(sizes[0])
    if not 0<n<=limit:
        return None
    raw=h.rfile.read(n)
    if len(raw)==n:
        return raw

def respond(h,payload=b'{}',status=200,html=False):
    if not isinstance(payload,bytes):
        payload=json.dumps(payload,allow_nan=False,separators=(',',':')).encode()
    h.send_response(status)
    h.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
    h.send_header('Content-Length',str(len(payload)))
    h.send_header('Cache-Control','no-store')
    h.send_header('Referrer-Policy','no-referrer')
    h.send_header('X-Content-Type-Options','nosniff')
    h.send_header('Content-Security-Policy',CSP)
    h.send_header('X-Frame-Options','DENY')
    h.send_header('Connection','close')
    h.end_headers()
    h.close_connection=True
    try:
        h.wfile.write(payload)
    except OSError:
        pass

class LANServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    request_queue_size=12
    def __init__(self,adapter,gate):
        self.adapter=adapter
        self.gate=gate
        self.slots=threading.BoundedSemaphore(12)
        super().__init__((adapter.ip,0),Phone)
        self.host=adapter.ip+':'+str(self.server_port)
        self.origin='http://'+self.host

    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        # Avoid the reverse DNS lookup in HTTPServer. Bind only the chosen IP.
        self.socket.bind(self.server_address)
        self.server_address=self.socket.getsockname()
        self.server_name,self.server_port=self.server_address

    def verify_request(self,request,client_address):
        return self.adapter.permits(client_address[0])

    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self,request,client_address):
        try:
            super().process_request_thread(request,client_address)
        except (OSError,TimeoutError):
            pass
        finally:
            self.slots.release()

class Remote:
    def __init__(self,panel,mobile,adapters=networks.interfaces,clock=time.monotonic):
        self.panel=panel
        self.mobile=mobile
        self.welcome=content('welcome.html').encode('utf-8')
        self.adapters=adapters
        self.clock=clock
        self.lock=threading.RLock()
        self.admin_lock=threading.Lock()
        self.server=None
        self.ended=False
        self.local=urlsplit(panel.url)
        if self.local.hostname!='127.0.0.1' or self.local.scheme!='http':
            raise ValueError('Expected a Windows loopback panel.')
        self.clear()

    def clear(self):
        self.claim=self.bearer=self.device=''
        self.until=0
        self.qr=[]
        self.writes=deque()
        self.stamps=deque(maxlen=24)
        self.order=0

    def start_code(self):
        self.clear()
        self.claim=secrets.token_urlsafe(32)
        self.qr=matrix(self.server.origin+'/#'+self.claim)
        self.until=self.clock()+TTL

    def stop_listener(self):
        with self.lock:
            server,self.server=self.server,None
            self.clear()
        if server is not None:
            server.shutdown()
            server.server_close()

    def shutdown(self):
        with self.admin_lock:
            self.ended=True
            self.stop_listener()

    def admin(self,action='status',ip=None):
        with self.admin_lock:
            if self.ended:
                return {'error':'Wingman has stopped.'}
            error=''
            if action=='close':
                self.stop_listener()
            try:
                adapters={a.ip:a for a in self.adapters()}
            except OSError:
                adapters={}
                error='Windows could not read your network adapters.'
            if self.server and adapters.get(self.server.adapter.ip)!=self.server.adapter:
                self.stop_listener()
                error='The Windows network changed. Connect again on the trusted network.'
            if action=='open':
                if self.server:
                    error='Turn off the current connection before opening another.'
                elif ip not in adapters:
                    error='Select an available private network on this PC.'
                else:
                    try:
                        server=LANServer(adapters[ip],self)
                        with self.lock:
                            self.server=server
                            self.start_code()
                            threading.Thread(target=server.serve_forever,args=(.15,),daemon=True).start()
                    except (OSError,ValueError,RuntimeError):
                        with self.lock:
                            if self.server:
                                self.server.server_close()
                                self.server=None
                            self.clear()
                        error='Could not open phone access on this address. Try the Windows LAN adapter.'
            elif action=='renew':
                with self.lock:
                    if self.server:
                        self.start_code()
                    else:
                        error='Turn on phone access first.'
            with self.lock:
                srv=self.server
                left=max(0,int(self.until-self.clock()+.999)) if self.claim else 0
                if not left:
                    self.claim=''
                    self.qr=[]
                return dict(ips=[dict(ip=a.ip,label=a.label) for a in adapters.values()],
                            active=bool(srv),ip=srv.adapter.ip if srv else '',
                            url=srv.origin+'/#'+self.claim if srv and self.claim else '',
                            qr=self.qr,paired=bool(self.bearer),device=self.device,expires=left,error=error)

    def join(self,server,peer,token):
        with self.lock:
            if (not self.claim or server is not self.server or self.clock()>=self.until
                 or not isinstance(token,str) or not token.isascii()
                 or not secrets.compare_digest(token,self.claim)):
                return None
            self.clear()
            self.device=peer
            self.bearer=secrets.token_urlsafe(32)
            return self.bearer

    def valid(self,h):
        values=h.headers.get_all('Authorization',[])
        return (self.server is h.server and self.device==h.client_address[0] and
                self.bearer and len(values)==1 and values[0].isascii() and
                secrets.compare_digest(values[0],'Bearer '+self.bearer))

    def control(self,h,raw):
        # Only the existing panel parses and queues flight commands. Never
        # forward a path, header, query string or destination from the phone.
        try:
            obj=json.loads(raw)
            if not isinstance(obj,dict) or not isinstance(obj.get('cmd'),str):
                return 400
        except (ValueError,TypeError):
            return 400
        with self.lock:
            if not self.valid(h):
                return 401
            now=self.clock()
            stamp=h.headers.get('X-WM-Tick','')
            seq=h.headers.get('X-WM-Action','')
            if (not re.fullmatch('[0-9]{1,12}',seq) or int(seq)<=self.order or
                    not any(mark==stamp and 0<=now-at<=3 for mark,at in self.stamps)):
                return 409
            self.order=int(seq)
            while self.writes and self.writes[0]<=now-1:
                self.writes.popleft()
            if len(self.writes)>=20 and obj['cmd'] not in ('pause','stop'):
                return 429
            if len(self.writes)>=25:
                return 429
            self.writes.append(now)
            conn=http.client.HTTPConnection('127.0.0.1',self.local.port,timeout=1)
            try:
                conn.request('POST',self.local.path+'control',body=raw,
                             headers={'Content-Type':'application/json','Origin':'http://'+self.local.netloc})
                with conn.getresponse() as result:
                    result.read()
                    return 200 if result.status==200 else 400
            except (OSError,http.client.HTTPException):
                return 503
            finally:
                conn.close()

class Phone(BaseHTTPRequestHandler):
    server_version='Wingman'
    sys_version=''
    def setup(self):
        super().setup()
        self.connection.settimeout(3)
    def log_message(self,*args):
        pass
    def acceptable(self,post=False):
        return (exact(self,'Host',self.server.host) and
            (('Origin' not in self.headers and not post) or exact(self,'Origin',self.server.origin)))
    def do_GET(self):
        if not self.acceptable():
            return respond(self,status=403)
        g=self.server.gate
        if self.path=='/':
            return respond(self,g.welcome,html=True)
        if self.path=='/panel/':
            with g.lock:
                paired=g.server is self.server and g.device==self.client_address[0] and g.bearer
            if paired:
                return respond(self,g.mobile,html=True)
            return respond(self,b'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'
                           b'<title>Wingman</title><h2>Phone disconnected</h2>'
                           b'<p>Open Connect phone on Windows to get a new code.</p>',status=401,html=True)
        if self.path=='/panel/state':
            with g.lock:
                valid=g.valid(self)
                if valid:
                    stamp=secrets.token_hex(8)
                    g.stamps.append((stamp,g.clock()))
                    snap=dict(g.panel.snapshot,_remote=dict(tick=stamp,order=g.order))
            if not valid:
                return respond(self,status=401)
            return respond(self,snap)
        respond(self,status=404)
    def do_POST(self):
        if not self.acceptable(True):
            return respond(self,status=403)
        g=self.server.gate
        if self.path=='/join':
            body=request_body(self,100)
            try:
                token=json.loads(body)['token']
            except (ValueError,TypeError,KeyError):
                return respond(self,status=400)
            key=g.join(self.server,self.client_address[0],token)
            return respond(self,dict(key=key)) if key else respond(self,status=403)
        if self.path!='/panel/control':
            return respond(self,status=404)
        with g.lock:
            authorized=g.valid(self)
        if not authorized:
            return respond(self,status=401)
        raw=request_body(self,192)
        return respond(self,status=g.control(self,raw) if raw else 400)

def attach(panel,desk,mobile,adapters=networks.interfaces):
    gate=Remote(panel,mobile,adapters)
    local=gate.local
    url=local.path+'phone'
    radio_url=local.path+'radio'
    gate.radio=Radio(panel)
    original=panel.server.RequestHandlerClass
    class Desktop(original):
        def do_GET(self):
            if self.path not in (local.path,url,radio_url):
                return super().do_GET()
            if not exact(self,'Host',local.netloc):
                return respond(self,status=403)
            if self.path==local.path:
                return respond(self,desk,html=True)
            if self.path==radio_url:
                return respond(self,gate.radio.status())
            return respond(self,gate.admin())
        def do_POST(self):
            if self.path not in (url,radio_url):
                return super().do_POST()
            if not exact(self,'Host',local.netloc) or not exact(self,'Origin','http://'+local.netloc):
                return respond(self,status=403)
            try:
                obj=json.loads(request_body(self,160))
                if self.path==radio_url:
                    try:
                        status=gate.radio.control(obj)
                    except OSError:
                        return respond(self,dict(error='Unable to save the radio settings.'),500)
                    return respond(self,status)
                action=obj['action']
                ip=obj.get('ip','')
                if action not in ('open','close','renew') or not isinstance(ip,str):
                    raise ValueError()
            except (TypeError,KeyError,ValueError):
                return respond(self,status=400)
            return respond(self,gate.admin(action,ip))
    panel.server.RequestHandlerClass=Desktop
    return gate

def integrate(module,html,diagnostic=False):
    desk,mobile=pages(html)
    original=module.Panel
    class RemotePanel(original):
        gate=None
        radio_test=diagnostic
        radio_frame=None

        def publish(self, session):
            super().publish(session)
            item=getattr(session.roster, 'radio_frame', None)
            view=self.snapshot.get('roster', {})
            self.radio_frame=(item if item and view.get('ready') and
                              (view['epoch'],view['local'],view['selected'] or 0)==item.binding
                              else None)

        def open(self,session,launch=True):
            super().open(session,launch=False)
            self.gate=attach(self,desk,mobile)
            if launch:
                threading.Thread(target=webbrowser.open,args=(self.url,),daemon=True).start()
        def close(self):
            if self.gate:
                self.gate.radio.close()
                self.gate.shutdown()
            super().close()
    module.Panel=RemotePanel

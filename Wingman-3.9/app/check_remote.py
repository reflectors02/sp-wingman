"""Offline test server on loopback only. No SimplePlanes 2 or input hooks."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import ctypes as C
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from zipfile import ZipFile
import networks
import phone_qr

@dataclass(frozen=True)
class TestAdapter:
    ip: str='127.0.0.1'
    label: str='Loopback test'
    def permits(self,address):
        return address=='127.0.0.1'

class Keys:
    def down(self,key):
        return False

def test_adapters():
    assert networks._Info.addresses.offset==(440 if C.sizeof(C.c_void_p)==8 else 428)
    first,second=networks._Info(),networks._Info()
    first.next=C.pointer(second)
    first.description=b'Virtual'
    first.addresses.ip=b'172.17.0.1'
    first.addresses.mask=b'255.255.0.0'
    second.description=b'Home Wi-Fi'
    second.kind=71
    second.addresses.ip=b'192.168.0.60'
    second.addresses.mask=b'255.255.255.0'
    second.gateway.ip=b'192.168.0.1'
    result=networks._adapters(C.pointer(first))
    assert len(result)==2 and result[0].ip=='192.168.0.60'
    assert result[0].permits('192.168.0.87')
    for peer in ('10.0.0.12','192.168.0.0','192.168.0.255','192.168.1.2','127.0.0.1','1.2.3.4','::1'):
        assert not result[0].permits(peer)
    for ip,mask in [('127.0.0.1','255.0.0.0'),('0.0.0.0','0.0.0.0'),('8.8.8.8','255.0.0.0'),
                    ('169.254.0.1','255.255.0.0'),('172.32.0.15','255.255.255.0'),('192.168.2.2','255.0.0.0')]:
        assert networks.checked(ip,mask,'x') is None
    assert networks.checked('10.1.2.3','255.255.255.0','x').permits('10.1.2.4')
    print('Passed adapter, interface and subnet checks')

def http(url,payload=None,auth='',override=None):
    h=urlsplit(url)
    c=HTTPConnection(h.hostname,h.port,timeout=3)
    headers={}
    if auth:
        headers['Authorization']='Bearer '+auth
    if payload is not None:
        headers['Content-Type']='application/json'
        headers['Origin']='http://'+h.netloc
    headers.update(override or {})
    try:
        c.request('GET' if payload is None else 'POST',h.path,
            json.dumps(payload) if payload is not None else None,headers)
        response=c.getresponse()
        content=response.read()
        if response.status==200 and response.headers.get_content_type()=='application/json':
            content=json.loads(content)
        return response.status,content
    finally:
        c.close()

def check(base,pilot,panel,acc):
    app=Path(__file__).resolve().parent
    source=(app/'panel.html').read_text(encoding='utf-8')
    with ZipFile(app/'standard.zip') as bundle:
        packaged=bundle.read('panel.html').decode('utf-8').replace('\r\n','\n')
    assert source==packaged, 'The offline panel and standard.zip are out of sync.'
    assert (app/'pairing.html').read_text(encoding='utf-8').strip() in source
    with tempfile.TemporaryDirectory() as td:
        folder=Path(td)
        s=pilot.Session(Keys(),pilot.profile()[0],False)
        s.roster=acc.AccountRoster(s.kb,s,folder/'test-pref.txt')
        ui=panel.Panel()
        ui.open(s,launch=False)
        try:
            g=ui.gate
            g.adapters=lambda:[TestAdapter()]
            clock=[0.]
            g.clock=lambda:clock[0]
            d=ui.url
            admin=d+'phone'
            desktop=http(d)[1]
            assert desktop.count(b'id="wmPhoneLaunch"')==1
            assert desktop.count(b'id="wmRadioLaunch"')==1
            # Exercise desktop controls without using the pilot's recordings
            # or changing their saved settings.
            from radio import Radio
            g.radio.close()
            g.radio=Radio(ui,folder)
            channel=d+'radio'
            assert http(channel)[1]['counts']['test']==0
            assert http(channel,override={'Host':'bad.test'})[0]==403
            test=dict(action='test',event='join',volume=0)
            assert http(channel,test,override={'Origin':'http://bad.test'})[0]==403
            assert http(channel,dict(test,event='../join'))[0]==400
            assert http(channel,dict(test,volume=True))[0]==400
            assert http(channel,test)[0]==200 and not g.radio.config.exists()
            assert http(channel,dict(action='save',enabled=True,volume=25))[0]==200
            assert http(channel)[1]['enabled'] and g.radio.config.exists() and ui.commands.empty()
            assert b'Wingman 3.9' in desktop
            assert not http(admin)[1]['active'] and not g.server
            args=dict(action='open',ip='127.0.0.1')
            assert http(admin,args,override={'Origin':'http://bad.test'})[0]==403
            assert http(admin,dict(action='open',ip='0.0.0.0'))[1]['error'] and not g.server
            x=http(admin,args)[1]
            assert x['expires']==120 and x['qr']==phone_qr.matrix(x['url'])
            root=x['url'].split('#')[0]
            token=urlsplit(x['url']).fragment
            ph=root+'panel/'
            assert token.encode() not in http(root)[1]
            assert http(ph)[0]==401 and http(ph+'state')[0]==401
            assert http(ph+'control',dict(cmd='stop'))[0]==401
            assert http(root+'join',dict(token='wrong'))[0]==403
            assert http(root+'join',dict(token=token),override={'Origin':'http://wrong.test'})[0]==403
            clock[0]=120.
            assert http(root+'join',dict(token=token))[0]==403
            assert not http(admin)[1]['url']
            token=urlsplit(http(admin,{'action':'renew'})[1]['url']).fragment
            with ThreadPoolExecutor(max_workers=3) as pool:
                results=list(pool.map(lambda _:http(root+'join',dict(token=token)),range(3)))
            assert sorted(i[0] for i in results)==[200,403,403]
            auth=next(i[1]['key'] for i in results if i[0]==200)
            paired=http(admin)[1]
            assert paired['paired'] and not paired['url'] and not paired['qr']
            code,html=http(ph)
            assert code==200 and b'wmOffline' in html and b'wmSections' in html
            assert auth.encode() not in html and token.encode() not in html and b'wmPhoneLaunch' not in html
            assert b"location.hostname!=='127.0.0.1'" not in html
            assert http(ph+'phone',auth=auth)[0]==404
            assert b'wmRadioLaunch' not in html and http(ph+'radio',auth=auth)[0]==404
            assert http(ph+'radio',test,auth=auth)[0]==404
            assert http(ph+'state',auth='fake')[0]==401
            assert http(ph+'state',auth=auth,override={'Host':'host.invalid'})[0]==403
            assert http(ph+'state',auth=auth)[1]['live'] is False
            assert http(ph+'control',{'cmd':'pause'},auth,{'Origin':'http://bad.test'})[0]==403
            assert http(ph+'control',{'cmd':'pause'},auth,{'Content-Type':'text/plain'})[0]==400
            assert http(ph+'control',{'cmd':'pause'},auth)[0]==409
            def latest():
                view=http(ph+'state',auth=auth)[1]['_remote']
                return {'X-WM-Tick':view['tick'],'X-WM-Action':str(view['order']+1)}
            overdue=latest()
            clock[0]+=3.5
            assert http(ph+'control',{'cmd':'pause'},auth,overdue)[0]==409
            assert http(ph+'control',{'cmd':'bad'},auth,latest())[0]==400
            assert http(ph+'control',{'cmd':'a'*200},auth)[0]==400
            assert ui.commands.empty()
            print('Passed single-use QR, expiry, concurrent pairing, host, origin and credential checks')
            def apply(payload):
                headers=latest()
                status,_=http(ph+'control',payload,auth,headers)
                assert http(ph+'control',payload,auth,headers)[0]==409
                assert status==200,(payload,status)
                ui.poll(s,50.)
                ui.publish(s)
                return http(d+'state')[1]
            assert apply({'cmd':'pause'})['pause']
            assert not apply({'cmd':'resume'})['pause']
            assert apply({'cmd':'sport'})['fast']
            assert not apply({'cmd':'classic'})['fast']
            res=apply({'cmd':'select','mode':'right','spacing':120})
            assert (res['mode'],res['spacing'],res['lift_m'])==('right',120,0)
            custom=dict(cmd='select',mode='custom',right=-120,aft=90,lift_m=-30)
            assert len(html)>10000 and b'id="apply"' in html and b'id="lift_mSlider"' in html
            res=apply(custom)
            assert (res['mode'],res['spacing'],res['right'],res['aft'],res['lift_m'])==('custom',150,-120,90,-30)
            assert res['sizes']==dict(left=120,right=120,trail=200)
            for values in (dict(right=True),dict(aft=None),dict(right=12.5),dict(lift_m=201),
                           dict(right=0,aft=59),dict(right=300,aft=1),dict(spacing=150),
                           dict(lift_m=False),dict(mode='left'),dict(mode='unknown')):
                bad=dict(custom,**values)
                assert http(ph+'control',bad,auth,latest())[0]==400
                assert ui.commands.empty()
            assert http(d+'control',dict(cmd='select',mode='trail',spacing=200,lift_m=50))[0]==200
            ui.poll(s,50.)
            after=http(ph+'state',auth=auth)[1]
            assert after['mode']=='trail' and after['lift_m']==50 and after['right']==0
            assert apply(dict(custom,lift_m=0))['lift_m']==0
            assert http(d+'control',{'cmd':'pause'})[0]==200
            ui.poll(s,51.)
            ui.publish(s)
            assert http(ph+'state',auth=auth)[1]['pause']
            print('Passed bidirectional panel sync and input validation')
            nexturl=http(admin,dict(action='renew'))[1]['url']
            assert http(ph+'state',auth=auth)[0]==401
            assert http(ph+'control',{'cmd':'stop'},auth)[0]==401 and not s.exit_requested
            auth=http(root+'join',{'token':urlsplit(nexturl).fragment})[1]['key']
            assert apply({'cmd':'stop'})['stopped'] and s.exit_requested
            assert not http(admin,dict(action='close'))[1]['active']
            assert http(d+'state')[0]==200 and g.server is None
            try:
                http(ph+'state',auth=auth)
            except OSError:
                pass
            else:
                raise AssertionError('Listener remained open')
            http(admin,args)
            g.adapters=lambda:[]
            assert not http(admin)[1]['active'] and not g.server
            print('Passed revocation, Stop, listener closure and network change checks')
        finally:
            ui.close()
        assert not g.radio.worker.is_alive()

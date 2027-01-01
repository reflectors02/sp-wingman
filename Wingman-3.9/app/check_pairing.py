"""Account and save checks using simulated game packets and a fake keyboard."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import base64
import contextlib
import csv
import http.client
import io
import json
from urllib.parse import urlsplit

MAC='c'*32
WINDOWS='d'*32
OTHER='e'*32
EPOCH='1'*32

def wire(i,mac=4,account=MAC,home=6,extra=OTHER,remote_name='Test pilot',session=EPOCH,
         local_name='Local',pitch=0,other_local=False,mark='local',offset=200):
    def row(k,role,name,steam,dz):
        alt=1000. if role=='local' else 1003.
        name=base64.b64encode(name.encode('utf8')).decode()
        fields=[k,role,0,alt,i*4+dz,0,0,100,name]
        fields.extend([alt,0,0,0,.60,pitch,0,0] if role=='local' else ['']*8)
        return fields+[steam]
    rows=[]
    if mac:
        rows.append(row(mac,'remote',remote_name,account,offset))
    if home:
        rows.append(row(home,mark,local_name,WINDOWS,0))
    if extra:
        rows.append(row(50,'local' if other_local else 'remote','Test pilot',extra,800))
    if i%2:
        rows.reverse()
    values=['WMA1',session,i,50+i*.04,200+i*.04,len(rows),0]
    for r in rows:
        values.extend(r)
    return '|'.join(map(str,values)).encode('ascii')

def make(folder,live=False):
    kb=Keys()
    a=pilot.Session(kb,pilot.profile()[0],live)
    a.roster=r=acc.AccountRoster(kb,a,folder/'mac-account.txt')
    return a,r,kb

def feed(r,i,**kw):
    return list(r.feed(True,wire(i,**kw),acc.ACCOUNT_PORT,i*.04))

def run(folder):
    a,r,kb=make(folder)
    for i in range(1,8):
        try:feed(r,i,home=0)
        except acc.MissingLocal:pass
        else:raise AssertionError('Mac selected as Windows')
    for i in range(8,30):
        assert not feed(r,i)
    assert r.local==6 and not r.selected and not kb.history
    opts=r.snapshot(1.16)['pairing']['candidates']
    assert len(opts)==2 and opts[0]['name']==opts[1]['name']
    cand=next(o for o in opts if o['id']==4)
    req=dict(cmd='rememberMac',epoch=EPOCH,id=4,token=cand['token'])
    assert MAC not in json.dumps(r.snapshot(1.16))
    for override in [dict(token='0'*16),dict(epoch='2'*32),dict(id=50)]:
        r.action(acc.panel_command(dict(req,**override)),1.16)
        assert not r.saved and not r.path.exists()
    r.action(acc.panel_command(req),1.7)
    assert not r.saved
    for i in range(30,40):
        assert not feed(r,i)
    ui=panel.Panel()
    with patch.object(acc.time,'monotonic',return_value=1.56):
        try:
            ui.open(a,launch=False)
            url=urlsplit(ui.url)
            def request(method,path='',body=None):
                client=http.client.HTTPConnection(url.hostname,url.port,timeout=3)
                client.request(method,url.path+path,body,headers={'Origin':'http://'+url.netloc,'Content-Type':'application/json'})
                response=client.getresponse()
                payload=response.read()
                client.close()
                return response.status,payload
            assert b'Remember Mac' in request('GET')[1]
            state=json.loads(request('GET','state')[1])
            assert len(state['roster']['pairing']['candidates'])==2
            assert ui.radio_frame.binding == (EPOCH,6,0)
            assert 'radio_frame' not in state
            assert request('POST','control',json.dumps(dict(req,id=True)))[0]==400
            assert request('POST','control',json.dumps(req))[0]==200
            ui.poll(a,1.56)
        finally:
            ui.close()
    assert r.path.read_text().strip()==MAC and r.auto
    assert feed(r,40)[0][0].leader_id==4
    with patch.object(acc.time,'monotonic',return_value=1.60):
        ui.publish(a)
        assert ui.radio_frame.binding == (EPOCH,6,4)
    assert feed(r,41,remote_name='Renamed')[0][0].leader_id==4
    assert not feed(r,42,account=OTHER) and r.selected is None
    with patch.object(acc.time,'monotonic',return_value=1.68):
        ui.publish(a)
        assert ui.radio_frame is None or ui.radio_frame.leader==0
    for i in range(43,62):
        assert not feed(r,i,mac=8,extra=MAC)
    assert not r.snapshot(2.44)['pairing']['candidates']
    for i in range(62,80):
        out=feed(r,i,mac=8)
        if out:assert out[0][0].leader_id==8
    assert r.selected==8 and r.owner==6
    assert not feed(r,80,mac=8,account='')
    assert not r.selected
    assert not r.choose_user('0'*32,50,3.20) and r.auto
    assert r.choose_user(EPOCH,50,3.20) and not r.auto and r.saved
    r.action(acc.panel_command(dict(cmd='forgetMac')),3.20)
    assert not r.saved and r.manual_key==OTHER and r.selected==50
    r.action(acc.panel_command(dict(cmd='rememberMac',epoch=EPOCH,id=50,
             token=r.ready_keys[50][1])),3.20)
    assert r.saved==OTHER and r.auto
    r.path.write_text(MAC)
    for kw in (dict(other_local=True),dict(mark='unknown')):
        try:feed(r,81,**kw)
        except acc.MissingLocal:pass
        else:raise AssertionError('Ambiguous local accepted')
    for bad in [b'WMR3|old',wire(81)[:-2],wire(81,mac=6),wire(81,account='oops')]:
        try:list(r.feed(True,bad,acc.ACCOUNT_PORT,3.24))
        except ValueError:pass
        else:raise AssertionError('Bad packet')
    assert not list(r.feed(True,wire(81),('127.0.0.1',5571),3.24))
    a,r,kb=make(folder)
    assert r.saved==MAC
    for i in range(1,24):
        out=feed(r,i,session='f'*32,mac=21,home=2)
    assert out[0][0].leader_id==21 and r.owner==2
    ui=panel.Panel()
    ui.commands.put('clear')
    ui.poll(a,1.)
    assert not r.selected and not r.auto and r.saved
    for i in range(24,45):
        assert not feed(r,i,session='f'*32,mac=21,home=2)
    r.action(acc.panel_command(dict(cmd='useMac')),1.76)
    assert feed(r,45,session='f'*32,mac=21,home=2)[0][0].leader_id==21
    r.action(acc.panel_command(dict(cmd='forgetMac')),1.80)
    assert not r.auto and not r.saved and not r.path.exists() and not r.selected
    assert not kb.history
    print('Passed packet, Mac-first, duplicate name, duplicate account, stale click, panel, save, restore, manual and forget checks.')

class FakeSocket:
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def bind(self,*args):pass
    def sendto(self,data,dest):
        assert dest==acc.ACCOUNT_PORT and data==b'WMA1-READ'
    def recvfrom(self,*args):return self.item

def flight(folder,mode):
    (folder/'mac-account.txt').write_text(MAC)
    a,r,kb=make(folder,live=(mode not in ('preview','position')))
    if mode in ('gap','position'):
        a.set_response(True)
    ui=panel.Panel()
    old,remote=FakeSocket(),FakeSocket()
    i=0
    def poll(watches,*args):
        nonlocal i
        i+=1
        assert i<460,'Stop not honored'
        assert watches==[remote]
        if mode=='position' and i==140:
            from formation import Formation
            ui.commands.put(Formation.custom(-120,90,-15))
        if i==180:
            assert a.route and a.hold and a.roster.selected==4 and not a.link,(a.display_status,a.stop,i)
        if i==233 and mode not in ('direct','pause'):
            assert a.link and not r.selected and a.link.owner==6,(a.display_status,a.stop,r.selected)
        if i==425:
            assert a.route and a.hold and not a.link and a.roster.selected==8,(a.display_status,a.stop,a.gaps)
            assert a.matched.leader_id==8 and a.roster.local==6
            assert a.gaps[-1]['resumed'] is not None
            if mode in ('preview','position'):assert not kb.history
            else:assert a.successes>0 and not a.misses,(a.successes,a.misses)
            if mode=='position':
                ui.publish(a)
                assert a.route.form==a.form and a.form.matches(a.route.history[-1])
                goal=ui.snapshot['target']
                assert goal and all(abs(x-y)<.001 for x,y in zip(goal,(-120,90,-15)))
            kb.halt=True
            return [],[],[]
        pitch=-.3 if 'KeyS' in kb.held_keys else .3 if 'KeyW' in kb.held_keys else 0.
        opts=dict(home=6 if i>=17 else 0,mac=4 if i<190 else 8,pitch=pitch)
        if 190<=i<270 and mode!='direct':
            if mode=='swap':opts.update(mac=4,account='2'*32)
            elif mode=='duplicate':opts.update(extra=MAC)
            else:opts.update(mac=0)
        if mode=='pause' and 190<=i<221:
            remote.item=(b'WAITR|PAUSE|2|2|2',acc.ACCOUNT_PORT)
            if i>191:
                assert not kb.held
        else:
            remote.item=(wire(i,**opts),acc.ACCOUNT_PORT)
        return [remote],[],[]
    with patch.object(pilot.socket,'socket',side_effect=[old,remote]), \
         patch.object(pilot.select,'select',side_effect=poll), \
         patch.object(pilot.time,'monotonic',side_effect=lambda:i*.04), \
         patch.object(pilot,'CONTROLLER_ROOT',folder/'controller'):
        pilot._connected(a,kb,lambda event:None,pilot.DEST,5563,ui)
    assert a.exit_requested and not kb.held
    return a



class Keys:
    """Simulated keyboard, never a Windows input backend."""
    def __init__(self):
        self.held_keys=set()
        self.history=[]
        self.halt=False
    def down(self,key):
        return self.halt and key==pilot.F9
    def select_game(self):return True
    def focused(self):return True
    def menu(self):return False
    def override(self):return False
    @property
    def held(self):return bool(self.held_keys)
    def press(self,key):
        assert key not in self.held_keys
        self.history.append(key)
        self.held_keys.add(key)
        return True
    def release(self,key=None):
        if key:self.held_keys.discard(key)
        else:self.held_keys.clear()


def exercise(controller,desktop,accounts):
    global pilot,panel,acc
    pilot,panel,acc=controller,desktop,accounts
    from paths import PAIRING
    assert acc.PREFERENCE==PAIRING/'mac-account.txt'
    with TemporaryDirectory() as temp:
        data=Path(temp)
        run(data)
        stopped,_,_=make(data)
        with contextlib.redirect_stdout(io.StringIO()):
            stopped.save(data)
        assert next(data.glob('activation-*.txt')).read_text(encoding='utf-8').startswith('Wingman 3.9 / ')
        for name in ['swap','gap','duplicate','direct','preview','pause','position']:
            with contextlib.redirect_stdout(io.StringIO()):
                a=flight(data,name)
            if name=='position':
                with contextlib.redirect_stdout(io.StringIO()):
                    a.save(data)
                file=next(data.glob('preview-*.html'))
                assert 'Custom 150 m (right -120, aft +90)' in file.read_text(encoding='utf-8')
                with file.with_suffix('.csv').open(encoding='utf8',newline='') as f:
                    rows=list(csv.DictReader(f))
                assert rows and all(None not in row and None not in row.values() for row in rows)
                assert any(row['formation']=='trail' for row in rows)
                assert (rows[-1]['requested_right_m'],rows[-1]['requested_aft_m'],rows[-1]['lift_m'])==('-120','90','-15')
            if name=='gap':
                # Use the same save hook as F9 and asynchronous segment rollover.
                with patch.object(pilot,'CONTROLLER_ROOT',data/'controller'), contextlib.redirect_stdout(io.StringIO()) as output:
                    a.save_segment()
                reports=list((data/'runs').glob('live-*.html'))
                assert reports,output.getvalue()
                stem=reports[-1].with_suffix('')
                for end in ('.csv','.txt','.html','-inputs.csv','-hold.csv','-link-hold.csv'):
                    saved=Path(str(stem)+end)
                    assert saved.is_file() and saved.stat().st_size>0,(end,output.getvalue())
                summary=stem.with_suffix('.txt').read_text(encoding='utf-8')
                assert summary.startswith('Wingman 3.9 / ')
                assert 'Sport after first join' in summary and 'Sport on target' in summary
                with Path(str(stem)+'-inputs.csv').open(encoding='utf8',newline='') as file:
                    events=list(csv.DictReader(file))
                assert events and all(row['controller_version']=='3.9' for row in events)
                assert 'Sport recovery | DROP BACK blend' in summary
                assert 'Sport lookahead | spacing' in summary
                assert all({'projected_spacing_m','spacing_pressure','power_advance_kmh',
                            'pullout_advance_mps','inside_reserve_kmh','outside_entry_deg','outside_lift_fraction',
                            'reserve_kmh','capture_trim_kmh','settling_fraction'}<=row.keys() for row in events)
                assert all('drop_blend_deg' in row and 'align_preview_dps' in row for row in events)
                assert any(row['precision_active']=='1' and row['forecast_dps'] for row in events)
                assert any(row['precision_axis']=='1' for row in events)
                replay=reports[-1].read_text(encoding='utf-8')
                assert 'Wingman 3.9' in replay and 'WINGMAN / 3.9<' in replay
        print('Passed simulated pairing, signal hold, rejoin, pause, F9 and six-file archive in runs.')
        print('Passed custom position restore, panel projection, CSV fields and replay labels.')

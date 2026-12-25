"""End-to-end game-frame fixtures. No network access or OS keyboard."""
from pathlib import Path
from unittest.mock import patch
import contextlib,io,tempfile
from flight_roster import FlightRoster
from roster import ROSTER,LeaderLost,MissingLocal
from track import GamePaused
from session_test import Keys,Socket
from check import profile
from panel import Panel
from windows_keys import VK
import pilot

epoch='d'*32

def sample(i,flag='unknown',roll=0.,pitch=0.,mac=True,win=True,compact=False,session=epoch,other=False,offset=200):
    z=4.*i
    rows=[]
    def plane(k,marker,dz,controls,heading):
        altitude=1263 if k==6 else 1260
        values=[k,marker,0,altitude,z+dz,0,0,100,'Q3JhZnQ=']
        tail=[altitude,0,0,heading,*controls] if k==11 or not compact else ['']*8
        rows.append(values+tail)
    # Mac has the misleading LocalPlayer name hint. It is the only plane
    # visible before Windows spawns, and remains at 71 percent throttle.
    if mac:plane(6,'hint',offset,[.71,0.,0.,0.],110)
    if win:plane(11,flag,0,[.4,pitch,roll,0.],0)
    if other:plane(14,'unknown',900,[.5,0.,0.,0.],88)
    wire=['WMR3',session,i,50+i*.04,200+i*.04,len(rows),0]
    for row in rows if i%2 else rows[::-1]:wire.extend(row)
    return '|'.join(map(str,wire)).encode('ascii')

def feed(r,i,**kwargs):
    return list(r.feed(True,sample(i,**kwargs),ROSTER,i*.04))

class Receiver(Socket):
    def __init__(self):self.requests=[]
    def sendto(self,data,dest):
        assert dest==ROSTER
        self.requests.append(data)

def scenario(folder,mode):
    kb=Keys()
    a=pilot.Session(kb,profile()[0],True)
    a.roster=r=FlightRoster(kb)
    ui=Panel()
    old,remote=Receiver(),Receiver()
    i=0
    def poll(watches,*args):
        nonlocal i
        assert watches==[remote] # no solo Probe socket
        i+=1
        assert i<380
        if i==11:
            assert not r.local and not a.hold and r.snapshot(i*.04)['rows'][0]['id']==6
            ui.commands.put(('leader',epoch,6))
        if i==25:
            assert r.selected==6 and not kb.history
            if mode=='manual':
                assert not r.set_owner(epoch,6,i*.04) and not r.set_owner('a'*32,11,i*.04)
                ui.commands.put(('windows',epoch,11))
        kb.physical=None
        roll=pitch=0.
        if mode=='physical':
            if 31<=i<38:kb.physical=VK['KeyA'];roll=-.3
            if 49<=i<56:kb.physical=VK['KeyS'];pitch=-.25
            if i<56:assert not a.hold and not kb.history
        if i==66:
            assert r.owner==11 and r.selected==6 and a.latest.throttle==.4 and a.latest.heading==0
            assert a.matched.leader_id==6 and a.matched.other[1]==1263
            assert r.method=={'manual':'chosen in panel','physical':'flight keys'}.get(mode,'game marker')
            assert not r.choose(epoch,11,i*.04)
        if i==180:
            if mode=='ignored':
                assert a.standby and len(kb.history)==3 and not kb.held,(i,a.status,a.standby,kb.history)
            else:
                assert a.route and not a.stop and a.hold and r.local==11,(mode,a.status)
                assert not a.pause
        if i==231 and mode=='gap':
            assert a.link and a.link.local_ok and a.link.owner==11 and a.link.preferred==6
        if i==355:
            if mode=='ignored':
                assert a.standby and len(kb.history)==3 and r.selected==6
                ui.commands.put('resetPlanes')
            else:
                assert a.hold and a.route and r.local==11 and r.selected==6 and not a.link,(mode,a.status,a.display_status,a.stop,kb.history)
                assert a.successes>0 and not a.misses,(mode,a.responses)
                if mode=='gap':assert a.gaps[-1]['resumed'] is not None
        if i==360:
            if mode=='ignored':assert not a.hold and not a.standby and r.selected is None
            kb.halt=True
            return [],[],[]
        if mode!='ignored':
            if 'KeyS' in kb.held_keys:pitch=-.3
            if 'KeyW' in kb.held_keys:pitch=.3
        remote.item=(sample(i,flag='unknown' if mode in ('physical','manual') else 'local',
                    win=i>=17,compact=r.owner==11,pitch=pitch,roll=roll,other=i>18,
                    offset=1000 if mode=='ignored' else 200,
                    mac=not (mode=='gap' and 198<=i<258)),ROSTER)
        return [remote],[],[]
    with patch.object(pilot.socket,'socket',side_effect=[old,remote]), \
         patch.object(pilot.select,'select',side_effect=poll), \
         patch.object(pilot.time,'monotonic',side_effect=lambda:i*.04), \
         patch.object(pilot,'ROOT',folder):
        pilot._connected(a,kb,lambda event:None,pilot.DEST,5563,ui)
    assert a.exit_requested and not kb.held
    assert b'WMR3-READ' in remote.requests and ('WMR3-READ|'+epoch+'|11').encode() in remote.requests

def run():
    r=FlightRoster(Keys())
    assert not feed(r,1,flag='local') and r.local==11
    assert not r.choose(epoch,11,.04) and r.choose(epoch,6,.04)
    assert not r.set_owner(epoch,6,.04)
    m=feed(r,2,flag='local',compact=True)[0][0]
    assert m.leader_id==6 and m.frame.altitude==1260 and m.frame.throttle==.4
    assert r.verifies(m) and not feed(r,2)
    assert not list(r.feed(False,b'WM3|garbage',('127.0.0.1',5563),.11))
    assert not list(r.feed(True,sample(3),('127.0.0.1',7777),.12))
    for data,error in ((sample(3,session='a'*32),LeaderLost),(sample(3,win=False),MissingLocal),
                       (sample(3).replace(b'|hint|',b'|local|'),LeaderLost),
                       (sample(3,flag='local').replace(b'|hint|',b'|local|'),MissingLocal),
                       (b'WAITR|PAUSE|2|2|2',GamePaused),(b'WMR2|old',MissingLocal),
                       (sample(3)[:-10],ValueError)):
        try:list(r.feed(True,data,ROSTER,.12))
        except error:pass
        else:raise AssertionError(error)
    a=pilot.Session(Keys(),profile()[0],True)
    a.roster=r
    a.release_leader('Change leader')
    assert r.owner==11 and r.selected is None and r.seen is None
    assert not feed(r,4,compact=True) and r.local==11 and r.choose(epoch,6,.16)
    a.reset_aircraft()
    assert not r.epoch and r.owner is None and r.selected is None and r.local is None
    assert not feed(r,1,session='a'*32) and r.epoch=='a'*32 and r.owner is None
    with tempfile.TemporaryDirectory() as td,contextlib.redirect_stdout(io.StringIO()):
        for mode in ('physical','manual','explicit','gap','ignored'):
            scenario(Path(td)/mode,mode)
    print('Passed same-frame Roster 2.4, Mac-first, selection, held response, loss, recovery, reset and no-response standby.')

if __name__=='__main__':run()

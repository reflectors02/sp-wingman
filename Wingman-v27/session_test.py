"""End-to-end standby checks. Both UDP streams, time and keyboard are simulated."""
import contextlib
import io
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import pilot
from check import base,Fake,packet,profile,start
from hold import Tap
from panel import Panel
from roster_test import ROSTER,RosterSync,epoch,sample
from formation import Formation
from windows_keys import F8,VK


class Socket:
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def bind(self,*args):pass
    def sendto(self,data,dest):assert data in (b'WMR1-READ',b'WMR2-READ') and dest==ROSTER
    def recvfrom(self,*args):return self.item


class Keys(Fake):
    physical=None
    def down(self,key):return key==self.physical or super().down(key)
    def override(self):return self.physical in VK.values() or super().override()


def exercise(mode,folder):
    kb=Keys()
    a=pilot.Session(kb,profile()[0],True)
    a.roster=RosterSync()
    ui=Panel()
    local,remote=Socket(),Socket()
    count=0
    now=0.
    waiting=None
    def poll(*args):
        nonlocal count,now,waiting
        count+=1
        i=(count+1)//2
        assert i<450,'Did not honor stop'
        now=i*.04
        p,r=sample(i,near=34 if mode=='close' and 120<=i<125 else 800,
                   game='a'*32 if mode=='reset' and i>=120 else epoch)
        if count%2==0:
            if 12<=i<=15:r=b'WAITR|PAUSE|3|3|3'
            remote.item=r,ROSTER
            return [remote],[],[]
        kb.physical=None
        if i==14:assert a.game_paused and not a.roster.snapshot(now)['ready']
        if i==20:
            assert not a.game_paused and a.roster.snapshot(now)['ready']
            ui.commands.put(('leader',epoch,9))
            ui.commands.put('sport')
        if i==120:
            assert a.hold and a.route and a.roster.selected==9
            if mode not in ('close','reset'):ui.commands.put(Formation('trail',100))
        if mode=='close' and 121<=i<=425:
            assert a.hold and a.route and not a.standby and not a.pause and not a.stop
            assert a.roster.selected==9 and not a.link and not a.gaps and not a.handback
            if i==124:assert a.matched.separation==34
        if i==220 and mode!='close':
            assert not a.exit_requested and not a.stop and not a.hold and not kb.held
            assert not ui.snapshot['stopped'] and a.fast
            waiting=len(kb.history)
            if mode=='reset':
                assert a.roster.selected is None and ui.snapshot['phase']=='Choose leader'
                ui.commands.put(('leader','a'*32,9))
            else:
                assert a.roster.selected==9 and a.pause and ui.snapshot['phase']=='Standby'
                assert a.form.spacing==100 and a.can_wake and waiting==3,(a.standby,kb.history)
                assert 'unconfirmed throttle' in a.standby
                ui.commands.put(Formation('trail',200))
        if 226<=i<=230 and mode not in ('reset','close'):
            kb.physical=VK['KeyW'] # No axis response must not unlock standby.
        if 238<=i<=244 and mode=='manual':
            # A pre-existing game-axis deflection is not manual handback.
            p=packet(replace(base,seq=i,game=20+now,heading=0.,z=i*5.,roll_input=-.25))
            if i>=241:kb.physical=VK['KeyA']
        if i==260 and mode not in ('reset','close'):
            assert a.pause and not a.hold and len(kb.history)==waiting
            if mode=='F9':kb.halt=True
            elif mode=='stop':ui.commands.put('stop')
            elif mode=='resume':ui.commands.put('resume')
            elif mode=='F8':kb.physical=F8
        if mode=='manual' and 260<=i<=265:
            kb.physical=VK['KeyA']
            p=packet(replace(base,seq=i,game=20+now,heading=0.,z=i*5.,roll_input=-.25))
        if i==293 and mode not in ('reset','close'):assert not a.hold and not a.pause
        if i==425:
            assert a.hold and a.route and a.roster.selected==9 and a.fast,a.display_status
            assert not a.standby and not a.pause
            kb.halt=True
        local.item=p,('127.0.0.1',1234)
        return [local],[],[]
    with patch.object(pilot.socket,'socket',side_effect=[local,remote]), \
         patch.object(pilot.select,'select',side_effect=poll), \
         patch.object(pilot.time,'monotonic',side_effect=lambda:now), \
         patch.object(pilot,'ROOT',folder):
        pilot.run(a,kb,lambda event:None,ui=ui)
    ui.publish(a)
    assert a.exit_requested and not kb.held and ui.snapshot['stopped']==a.stop
    assert a.stop==('Panel stop' if mode=='stop' else 'F9 stop')
    # F9 leaves the active segment to the main entry point for saving.
    expected=0 if mode=='close' else 1
    assert len(list(folder.rglob('*.txt')))==expected
    assert len(list(folder.rglob('*.html')))==expected


def concurrent():
    s=replace(base,heading=0.)
    for action in ('normal','opposite','pause','focus','F9','override'):
        a=start(s,(0.,3100.,200.,0.,0.,125.))
        for axis,seconds in [('roll',.12),('pitch',.16),('throttle',.08)]:
            assert a.issue(Tap(axis,1,seconds),a.matched,.04)
        assert a.kb.held_keys=={'KeyD','KeyS','Shift'} and len(a.pending)==3
        if action in ('normal','opposite'):
            a.observe_probe(replace(a.latest,game=1.745,seq=22,
                roll_input=.22,pitch_input=.22 if action=='opposite' else -.22,throttle=.44),.08)
            assert not a.pending
            if action=='normal':
                assert a.successes==3
                a.tick(.121)
                assert a.kb.held_keys=={'KeyS','KeyD'}
                a.tick(.161)
                assert a.kb.held_keys=={'KeyS'}
                a.tick(.201)
            else:assert a.stop and not a.exit_requested
        elif action=='pause':a.set_pause(True,.08)
        else:
            if action=='focus':a.kb.focus=False
            if action=='F9':a.kb.halt=True
            if action=='override':a.kb.manual=True
            a.tick(.08)
        assert not a.pending and not a.releases and not a.kb.held_keys
        assert a.exit_requested==(action=='F9')


def run():
    concurrent()
    with contextlib.redirect_stdout(io.StringIO()),tempfile.TemporaryDirectory() as td:
        for mode in ('manual','resume','F8','F9','stop','close','reset'):
            exercise(mode,Path(td)/mode)
        a=pilot.Session(Keys(),profile()[0],True)
        a.roster=RosterSync()
        a.roster.selected=9
        a.set_pause(True,0.)
        a.finish('Late key release')
        a.recover_segment(a.roster)
        a.release_leader('Respawn')
        assert a.pause and not a.can_wake
        a=pilot.Session(Keys(),profile()[0],True)
        a.roster=RosterSync()
        ui=Panel()
        ui.commands.put('stop')
        with patch.object(pilot.socket,'socket',side_effect=OSError('port busy')):
            pilot.run(a,a.kb,lambda event:None,ui=ui)
        assert a.exit_requested and a.stop=='Panel stop'
    print('Passed concurrent keys, ignored commands, standby, manual handback, F8, F9, Stop, restart, proximity, logs and port failure.')


if __name__=='__main__':run()

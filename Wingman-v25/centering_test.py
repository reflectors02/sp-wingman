"""Simulate Mac-first roster, startup inputs and automatic return. No OS input."""
from dataclasses import replace
from check import Fake, Session, Frame, packet, profile
from panel import Panel
from hold import Tap
from roster import ROSTER,RosterSync
from spawn_test import wire,epoch
from windows_keys import Windows,VK

class Keyboard(Fake,Windows):
    key=None
    def down(self,key):return key==self.key or super().down(key)
    override=Windows.override

def exercise(axis=None,value=0.,mode='normal',key=None):
    kb=Keyboard()
    a=Session(kb,profile()[0],True)
    a.roster=r=RosterSync()
    a.separate_probe=True
    panel=Panel()
    started=None
    extended=axis=='pitch' and .12<abs(value)<=.35
    calibrate=(.05<abs(value)<=.12 or extended) and mode!='vary'
    release=25 if mode in ('normal','jitter') and key is None and (calibrate or abs(value)<=.05) else 300
    earliest=release+(138 if calibrate and extended else 88 if calibrate else 38)
    label=(axis,value,mode,key)
    report=''
    for i in range(1,501):
        t=.04*i
        blocked=i<release and not (mode=='interrupt' and 261<=i<295)
        kb.focus=not (mode=='focus' and blocked)
        kb.key=key if blocked else None
        if mode=='pause' and i in (32,300):a.set_pause(i==32,t)
        p,other=wire(i,'macfirst',2)
        s=Frame.parse(p)
        if axis and (blocked or calibrate or abs(value)<=.05):
            v= (-value if mode=='vary' and i%16<8 else value)
            if mode=='jitter' and i%2==0:v=.049
            s=replace(s,**{axis+'_input':v})
        a.tick(t)
        assert not list(r.feed(False,packet(s),('127.0.0.1',1024),t))
        a.probe(s,t)
        for m,at in r.feed(True,other,ROSTER,t):
            a.packet(m,at,t)
            a.autostart(t)
        if i==25:
            panel.commands.put(('leader',epoch,1))
            panel.poll(a,t)
        if i>=25:
            assert r.selected==1 and r.local==4 and not a.stop,(i,label,a.stop)
            assert a.pause==(mode=='pause' and 32<=i<300)
        if i==(70 if calibrate and release==25 else 240):
            panel.publish(a)
            report=a.display_status
            assert panel.snapshot['status']==report,report
            if axis and abs(value)>.05 and mode=='normal' and not key:
                assert axis in report.lower() and f'{value:+.2%}' in panel.snapshot['axes'],report
            if key==VK['KeyA']:assert 'Release A' in report
            if mode=='focus':assert 'Focus the Windows game' in report
            if axis=='pitch' and value==.3501:
                import contextlib,io,tempfile
                from pathlib import Path
                with tempfile.TemporaryDirectory() as td,contextlib.redirect_stdout(io.StringIO()):
                    a.save(Path(td),demo=True)
                    contents=next(Path(td).glob('activation-*.txt')).read_text()
                    assert 'Last blocked input' in contents and 'pitch +35.01%' in contents
        if i<earliest:
            assert not a.hold and not kb.history and a.taps==0,(label,i,earliest,a.display_status)
        if a.hold and started is None:started=i
    assert started is not None and a.route and a.route.phase=='IN FORMATION',(label,a.display_status)
    if release==300 and not calibrate:assert started==release+38,(label,started)
    if calibrate and axis in ('pitch','roll'):
        sign=1 if value>0 else -1
        direction=sign if axis=='pitch' else -sign
        assert a.issue(Tap(axis,direction,.12),a.matched,t)
        # A persistent offset alone is not a response; a new signed change is.
        a.probe(replace(s,seq=i+1,game=s.game+.04),t+.04)
        assert axis in a.pending and not a.stop,(label,a.stop,a.responses[-1])
        # First new motion of 3% towards true zero keeps the original absolute sign.
        a.probe(replace(s,seq=i+2,game=s.game+.08,**{axis+'_input':value-.03*sign}),t+.08)
        assert axis in a.pending and not a.stop,(label,a.stop,a.responses[-1])
        a.probe(replace(s,seq=i+3,game=s.game+.12,**{axis+'_input':value-.2*sign}),t+.12)
        assert axis not in a.pending and not a.stop and a.successes==1,(label,a.responses[-1])
        a.tick(t+.12)
        assert not kb.held

    if calibrate:
        panel.publish(a)
        assert 'Learned center' in panel.snapshot['axes']
        assert not a.manual_motion(s,t+1)
        assert a.manual_motion(replace(s,yaw_input=-.45),t+1)
        assert len(a.center.events)==1

def run():
    for axis in ('pitch','roll','yaw'):
        for value in (.051,-.08,.12,.1201,-.185,.05):exercise(axis,value)
        exercise(axis,.09,'vary')
        exercise(axis,.051,'jitter')
    exercise('roll',.30,'interrupt')
    exercise(mode='focus')
    exercise(mode='pause')
    for key in [*VK.values(),81,69]:exercise(key=key)
    exercise('pitch',.075,key=VK['KeyW'])
    exercise('roll',.075,'focus')
    exercise('yaw',.075,'pause')
    for value in (.2892,-.2892,.35,.3501,-.4):exercise('pitch',value)
    exercise('pitch',.2892,'vary')
    exercise('pitch',.2892,'focus')
    exercise('pitch',.2892,'pause')
    exercise('pitch',.2892,key=VK['KeyW'])
    print('Passed 47 tests of keyboard centering, signed feedback, physical controls, missing focus, pause and diagnostics.')

if __name__=='__main__':run()

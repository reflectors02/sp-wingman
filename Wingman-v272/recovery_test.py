"""Offline verification of independent local hold and automatic rejoin."""
from check import base,pair,start,match,decode
from track import direct
from hold import Tap,Frame
from dataclasses import replace
from pathlib import Path
from panel import Panel
import tempfile

def run_checks():
    def frame(i,**kw):
        return replace(replace(base,heading=0.,game=1.665+i*.04,seq=20+i,z=i*5.),**kw)
    def feed(a,i,delay=0.,use_direct=False,slot='b',close=False,**kw):
        t=i*.04+delay
        s=frame(i,**kw)
        raw=pair(s,(0.,3100.,(35. if close else 200.)+i*5.,0.,0.,125.),slot)
        if use_direct:
            instruments='|'.join(str(x) for x in list(vars(s).values())[8:]).encode()
            owner=b'-3' if slot=='b' else b'-8'
            m=direct(b'WMD'+raw[3:]+b'|'+owner+b'|'+instruments)
        else:m=match(decode(raw),s)
        a.tick(t)
        if a.separate_probe:a.probe(s,t)
        a.packet(m,t,t)
        return m

    def begin():
        a=start(replace(base,heading=0.),(0.,3100.,200.,0.,0.,125.))
        for i in range(1,101):feed(a,i)
        assert a.route.phase=='IN FORMATION'
        a.begin_tap(a.matched,Tap('roll',1,.06),'KeyD',4.)
        a.kb.held='KeyD'
        a.releases['roll']=(4.06,'KeyD')
        return a

    # A functioning probe is enough to keep the game plane on course.
    a=begin()
    a.separate_probe=True
    a.gap(4.01,'Leader lost')
    assert a.link and not a.pending and a.responses[-1]['result']=='telemetry interrupted'
    assert not a.kb.held and a.link.local_ok
    for i in range(101,125):
        now=.04*i
        a.tick(now)
        # Simulate the control axes actually being pressed.
        pressed=a.kb.held
        a.probe(frame(i,heading=-6.,y=3100.-(i-100)*.2,altitude=3100.-(i-100)*.2,vy=-5.,
                      roll_input=.25 if pressed=='KeyD' else 0.,
                      pitch_input=-.25 if pressed=='KeyS' else 0.),now)
        assert not a.stop,a.stop
    assert 'KeyD' in a.kb.history and 'KeyS' in a.kb.history,a.kb.history
    assert a.hold.alt==3100. and a.hold.hdg==0. and not a.hold.following
    a.kb.manual=True
    a.tick(4.97)
    assert not a.kb.held and a.link and a.handback
    a.kb.manual=False
    a.tick(5.2)
    a.tick(60.)
    assert a.link and not a.link.local_ok and not a.kb.held and not a.stop
    a.set_pause(True,60.)
    for i in range(1501,1570):feed(a,i)
    assert a.link and a.link.stable and not a.kb.held and not a.stop
    panel=Panel()
    panel.commands.put('resume')
    panel.poll(a,62.76)
    a.kb.manual=True
    for i in range(1570,1620):feed(a,i)
    assert a.link and a.handback and not a.kb.held
    a.kb.manual=False
    a.kb.focus=False
    for i in range(1620,1670):feed(a,i)
    assert a.link and a.handback and not a.kb.held
    a.kb.focus=True
    for i in range(1670,1706):feed(a,i)
    assert a.link and not a.kb.held
    for i in range(1706,1800):feed(a,i)
    assert a.link is None and not a.stop and a.route.phase=='IN FORMATION',a.status
    a.finish('Simulation complete')
    with tempfile.TemporaryDirectory() as td:
        a.save(Path(td),demo=True)
        assert next(Path(td).glob('*-link-hold.csv')).stat().st_size>120
        assert 'auto-rejoin at' in next(Path(td).glob('*.txt')).read_text()

    # Full outage, frozen simulation clock, repeated outages and automatic rejoin.
    for missing,delay,mode in [(7,0.,False),(1,.6,True),(65,0.,True),(1250,0.,False)]:
        a=begin()
        old=a.route.first_join
        a.tick(4.19)
        assert a.link and not a.stop and not a.kb.held and not a.pending
        first=100+missing
        keys=len(a.kb.history)
        for i in range(first,first+200):
            feed(a,i,delay=delay,use_direct=mode)
            assert not a.stop,a.stop
            if i<first+12:assert a.link and len(a.kb.history)==keys
        assert a.link is None,a.status
        assert not a.stop and a.handback is None and a.route.phase=='IN FORMATION'
        assert a.route.first_join==old and len(a.route.history)==len(a.rows)==len(a.diag)
        assert all(u.leader_time_s<v.leader_time_s for u,v in zip(a.route.history,a.route.history[1:]))
        assert a.gaps[0]['resumed'] and a.manual_count==0
    a=begin()
    a.tick(7.01)
    a.kb.halt=True
    a.tick(7.02)
    assert a.stop=='F9 stop'
    a=begin()
    a.tick(4.19)
    feed(a,111,slot='a')
    assert 'changed' in a.stop
    for use_direct in (False,True):
        # Rejoin a verified leader still 35 m away. Waiting for 45 m
        # here would prevent an active session from continuing.
        a=begin()
        a.tick(4.19)
        assert a.link and not a.stop
        for i in range(111,210):
            feed(a,i,close=True,use_direct=use_direct)
            assert not a.stop and not a.pause and not a.standby,a.status
            if not a.link:break
        assert not a.link and a.hold.following and a.matched.separation==35.
        assert a.gaps[-1]['resumed'] and not a.handback
        a.kb.halt=True
        a.tick(i*.04+.005)
        assert a.exit_requested and a.stop=='F9 stop' and not a.kb.held
    a=begin()
    a.tick(4.19)
    for i in range(109,320,9):feed(a,i)
    assert a.link and not a.stop and not a.link.ready(a,i*.04)
    a=begin()
    a.tick(4.19)
    a.probe(frame(3),4.25)
    assert 'reset' in a.stop
    for use_direct in (False,True):
        a=begin()
        a.tick(4.19)
        a.separate_probe=not use_direct
        a.wait_for_game(4.2)
        assert a.game_paused and not a.kb.held and a.link
        feed(a,100,delay=1.,use_direct=use_direct)
        assert a.game_paused and not a.stop
        feed(a,101,delay=1.,use_direct=use_direct,game=.22)
        assert 'reset' in a.stop and not a.exit_requested and not a.kb.held
    print('Passed local heading and height hold, total loss, long gaps, manual control, focus loss, F8/F9, replay and automatic rejoin.')

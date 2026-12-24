"""Offline regression tests for the 180 ms telemetry watchdog."""
from check import base,pair,start,match,decode
from track import direct
from hold import Tap
from dataclasses import replace
from pathlib import Path
import tempfile

def run_checks():
    def begin():
        a=start(replace(base,heading=0.),(0.,3100.,200.,0.,0.,125.))
        for i in range(1,101):feed(a,i)
        assert a.route.phase=='IN FORMATION'
        a.begin_tap(a.matched,Tap('roll',1,.06),'KeyD',4.)
        a.kb.held='KeyD'
        a.release_at=4.06
        a.tick(4.19)
        assert a.recovering and not a.stop and not a.kb.held and not a.pending
        assert a.responses[-1]['result']=='telemetry interrupted'
        return a

    def feed(a,i,slot='b',delay=0.,use_direct=False):
        t=i*.04
        s=replace(base,heading=0.,game=1.665+t,seq=20+i,z=t*125)
        raw=pair(s,(0.,3100.,200.+t*125,0.,0.,125.),slot)
        if use_direct:
            instruments='|'.join(str(x) for x in list(vars(s).values())[8:]).encode()
            owner=b'-3' if slot=='b' else b'-8'
            m=direct(b'WMD'+raw[3:]+b'|'+owner+b'|'+instruments)
        else:m=match(decode(raw),s)
        a.tick(t+delay)
        a.packet(m,t+delay,t+delay)
        return m

    for missing,delay,mode in [(7,0.,False),(1,.6,True),(65,0.,True)]:
        a=begin()
        old=a.route.first_join
        first=100+missing
        keys=len(a.kb.history)
        for i in range(first,first+160):
            feed(a,i,delay=delay,use_direct=mode)
            assert not a.stop,a.stop
            if i<first+38:assert len(a.kb.history)==keys
        assert not a.recovering and a.handback is None
        assert a.route.phase=='IN FORMATION' and a.route.first_join==old
        assert len(a.route.history)==len(a.rows)==len(a.diag)
        assert all(u.leader_time_s<v.leader_time_s for u,v in zip(a.route.history,a.route.history[1:]))
        assert a.gaps[0]['resumed'] and a.manual_count==0
        if mode and delay:
            a.finish('Simulation complete')
            with tempfile.TemporaryDirectory() as td:
                a.save(Path(td),demo=True)
                assert 'telemetry interruptions 1' in next(Path(td).glob('*.txt')).read_text()
    a=begin()
    a.tick(7.01)
    assert '3 seconds' in a.stop
    a=begin()
    a.kb.halt=True
    a.tick(4.21)
    assert a.stop=='F9 stop'
    a=begin()
    feed(a,111,'a')
    assert 'identity' in a.stop
    a=begin()
    a.pause=True
    for i in range(115,205):feed(a,i)
    assert not a.stop and not a.recovering and a.handback and not a.kb.held and a.pause
    a=begin()
    for i in range(109,270,9):
        feed(a,i)
        if a.stop:break
    assert '6 seconds' in a.stop,a.stop
    a=begin()
    a.packet(a.matched,4.25,4.25)
    assert 'reset' in a.stop
    a=begin()
    a.kb.manual=True
    for i in range(108,170):feed(a,i)
    assert a.handback and not a.stop and not a.kb.held
    a.kb.manual=False
    for i in range(170,265):feed(a,i)
    assert not a.handback and a.route.phase=='IN FORMATION'
    print('Passed delayed packets, game freeze, control release, recovery, replay, manual priority, F9, ID change and sustained outages.')

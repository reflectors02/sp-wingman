"""Deterministic SP2 game pause tests. No Windows keys or real clocks."""
from dataclasses import replace
from check import Fake,Session,base,pair,start,match,decode,profile
from hold import Tap
from track import direct,Sync,DEST,GamePaused
from panel import Panel
from formation import Formation

def run():
    def notify(a,now,use_direct=False):
        try:
            if use_direct:direct(b'WAITD|PAUSE|2|2|2')
            else:list(Sync().feed(True,b'WAIT9|PAUSE|2|2|2',DEST,now))
        except GamePaused:a.wait_for_game(now)
        else:raise AssertionError('Ignored game pause')
    def feed(a,i,delay=0.,tag='b',use_direct=False):
        t=i*.04
        s=replace(base,heading=0.,game=1.665+t,seq=20+i,z=t*125)
        raw=pair(s,(0.,3100.,200.+t*125,0.,0.,125.),tag)
        if use_direct:
            axes='|'.join(map(str,list(vars(s).values())[8:])).encode()
            m=direct(b'WMD'+raw[3:]+b'|-3|'+axes)
        else:m=match(decode(raw),s)
        a.tick(t+delay)
        a.packet(m,t+delay,t+delay)
        a.autostart(t+delay)
    def begin():
        a=start(replace(base,heading=0.),(0.,3100.,200.,0.,0.,125.))
        for i in range(1,101):feed(a,i)
        assert a.route.phase=='IN FORMATION'
        return a

    for mode in (False,True):
        a=begin()
        a.set_response(True)
        a.begin_tap(a.matched,Tap('roll',1,.06),'KeyD',4.)
        a.kb.held='KeyD'
        a.releases['roll']=(4.06,'KeyD')
        notify(a,4.01,mode)
        assert not a.kb.held and not a.pending and not a.releases
        n=len(a.kb.history)
        for t in (4.05,4.3,7.2,51.,604.):
            a.tick(t)
            notify(a,t,mode)
        assert len(a.gaps)==1 and not a.stop and len(a.kb.history)==n
        panel=Panel()
        panel.publish(a)
        assert panel.snapshot['phase']=='Game paused' and panel.snapshot['speed'] is None
        a.packet(a.matched,604.,604.)
        assert a.game_paused and not a.stop
        for i in range(101,211):
            feed(a,i,600.,use_direct=mode)
            assert not a.stop,a.stop
            if i<139:assert len(a.kb.history)==n
        assert not a.game_paused and not a.recovering and a.handback is None
        assert a.route.phase=='IN FORMATION' and a.fast and a.route.fast
        assert a.gaps[-1]['resumed']>604 and len(a.rows)==len(a.route.history)
        assert abs(a.clock_offset+600.)<.001
        # A new pause must discard fresh-frame credit from a partial restart.
        notify(a,608.41,mode)
        for i in range(211,219):feed(a,i,610.,use_direct=mode)
        assert a.recovering and a.fresh>0
        notify(a,618.73,mode)
        assert not a.fresh and not a.pending
        a.select(Formation('trail',150))
        for i in range(219,266):feed(a,i,620.,use_direct=mode)
        assert not a.stop and not a.recovering and a.route.form.spacing==150
    a=begin()
    a.kb.menu=lambda:True
    a.tick(4.01)
    assert a.pause
    notify(a,4.06)
    assert not a.pause
    a.tick(34.)
    feed(a,101,30.)
    a.kb.menu=lambda:False
    for i in range(102,175):feed(a,i,30.)
    assert not a.pause and not a.stop and a.handback is None
    for silent in (False,True):
        a=begin()
        a.set_pause(True,4.01)
        if not silent:notify(a,4.03)
        a.tick(4.3)
        a.tick(64.)
        assert (a.link if silent else a.game_paused) and a.pause and not a.stop
        for i in range(101,175):feed(a,i,60.)
        assert a.pause and not a.stop and a.handback and not a.kb.held
        p=Panel()
        p.commands.put('resume')
        p.poll(a,67.)
        for i in range(176,230):feed(a,i,60.)
        assert not a.pause and a.handback is None and not a.stop
        assert a.link is None
    a=begin()
    notify(a,4.1)
    a.kb.halt=True
    a.tick(600.)
    assert a.stop=='F9 stop'
    a=begin()
    notify(a,4.1)
    feed(a,101,15.,tag='a')
    assert 'identity' in a.stop
    a=Session(Fake(),profile()[0],True)
    notify(a,0.)
    a.tick(120.)
    for i in range(1,128):feed(a,i,120.)
    assert a.hold and not a.game_paused and not a.stop
    print('Passed 10-minute pause on both sources, repeated pause, frozen frame, Esc, F8, panel, F9, aircraft change and startup.')
if __name__=='__main__':run()

"""Three-player, no-key tests of roster matching and panel commands."""
from dataclasses import replace
from check import base,Fake,packet,Session,profile
from roster import ROSTER,RosterSync,LeaderLost,MissingLocal
from track import GamePaused
from panel import Panel
from pathlib import Path
import base64,time,tempfile,pilot

epoch='e'*32
def sample(i,ids=(12,3,9),near=800,game=epoch):
    s=replace(base,seq=i,game=20+i*.04,heading=0.,z=i*5.)
    raw=['WMR1',game,str(i),str(s.game),str(s.game),str(len(ids))]
    for k in ids:
        x=0 if k in (3,9) else near
        z=s.z+(200 if k==9 else 0)
        name={3:'',9:'Mac <Guest>',12:'Other'}.get(k,'')
        raw.extend([str(k),'local' if k==3 else 'unknown',str(x),'3100',str(z),
                    '0','0','125',base64.b64encode(name.encode()).decode()])
    return packet(s),'|'.join(raw).encode()

def feed(sync,i,now,**kwargs):
    p,r=sample(i,**kwargs)
    assert not list(sync.feed(False,p,('127.0.0.1',50101),now))
    return list(sync.feed(True,r,ROSTER,now))

def run():
    sync=RosterSync()
    t=time.monotonic()
    assert not feed(sync,1,t)
    assert sync.local==3 and [r['id'] for r in sync.rows]==[3,9,12]
    assert not sync.choose(epoch,3,t) and not sync.choose(epoch,20,t)
    assert not sync.choose('f'*32,9,t) and not sync.choose(epoch,9,t+2)
    a=Session(Fake(),profile()[0],True)
    a.roster=sync
    ui=Panel()
    ui.commands.put(('leader',epoch,9))
    ui.poll(a,t)
    assert sync.selected==9 and not sync.choose(epoch,12,t)
    for i in range(2,116):
        now=t+i*.04
        ids=[3,9] if i%3==0 else ([12,3,9] if i%2 else [9,12,3,17])
        [(m,at)]=feed(sync,i,now,ids=ids)
        assert m.leader_id==9 and m.other[2]-m.frame.z==200 and m.marked
        a.tick(now)
        a.packet(m,at,now)
        a.autostart(now)
    assert a.hold and a.route and not a.stop,a.status
    [(m,at)]=feed(sync,116,t+116*.04,near=38)
    assert m.separation==38 and m.leader_id==9
    try:feed(sync,117,t+117*.04,ids=(3,12))
    except LeaderLost:pass
    else:raise AssertionError('Silent leader change')
    a.kb.held='KeyD'
    old=pilot.ROOT
    try:
        with tempfile.TemporaryDirectory() as td:
            pilot.ROOT=Path(td)
            a.release_leader('Leader left')
            assert list(Path(td).rglob('*.txt'))
    finally:pilot.ROOT=old
    assert not a.kb.held and not a.hold and not a.stop and not sync.selected
    assert not feed(sync,118,t+5,ids=(3,12))
    assert sync.choose(epoch,12,t+5)
    [(m,at)]=feed(sync,119,t+5.04,ids=(3,9,12))
    assert m.leader_id==12 and m.other[0]==800
    try:feed(sync,120,t+5.08,game='a'*32)
    except LeaderLost:pass
    else:raise AssertionError('Invalid roster still active')
    try:feed(sync,120,t+5.08,near=0)
    except MissingLocal:pass
    else:raise AssertionError('Ambiguous crossing accepted')
    assert sync.selected==12
    [(m,at)]=feed(sync,121,t+5.12,near=4)
    assert m.separation==4 and m.leader_id==12
    try:sync.parse(b'WAITR|PAUSE|3|3|3')
    except GamePaused:pass
    else:raise AssertionError('Pause not detected')
    for raw in [sample(5,ids=(3,9,9))[1],b'WMR1|bad']:
        try:sync.parse(raw)
        except ValueError:pass
        else:raise AssertionError('Invalid roster accepted')
    print('Passed roster choices, session IDs, departures, reordering, pause, proximity and clearing controls.')

if __name__=='__main__':run()

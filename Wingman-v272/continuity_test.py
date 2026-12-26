"""Offline continuity tests. The only keyboard is check.Fake."""
from dataclasses import replace
from check import Fake, Session, profile, packet
from hold import Frame
from roster_test import RosterSync, ROSTER, sample, epoch


def frame(a,i,at=None,index=None,mutate=None):
    # index may lag behind the advancing packet counters while a game
    # frame catches up with the wall clock.
    if at is None:at=i*.04
    raw,wire=sample(i if index is None else index)
    s=replace(Frame.parse(raw),seq=i)
    parts=wire.split(b'|')
    parts[2]=str(i).encode()
    raw=packet(s)
    a.tick(at)
    list(a.roster.feed(False,raw,('127.0.0.1',12000),at))
    a.probe(s,at)
    for m,t in a.roster.feed(True,b'|'.join(parts),ROSTER,at):
        if mutate:mutate(m)
        a.packet(m,t,at)
        a.autostart(at)
    if i==2:assert a.roster.choose(epoch,9,at)


def started():
    a=Session(Fake(),profile()[0],True)
    a.roster=RosterSync()
    a.separate_probe=True
    a.fast=True
    for i in range(1,161):frame(a,i)
    assert a.route and a.route.phase=='IN FORMATION' and not a.stop
    assert not a.kb.held and not a.gaps
    return a


def run():
    # Losing both streams previously forced a full approach reset. Require
    # fresh, independent frames. No output is allowed while checking.
    for missing in (5,7,9,10):
        a=started()
        route,trim=a.route,a.hold.trim
        a.kb.held='KeyD'
        a.releases['roll']=(6.68,'KeyD')
        a.tick(6.59)
        assert not a.kb.held and not a.releases and a.buffering and not a.link
        i=161+missing
        frame(a,i)
        assert a.buffering and a.latest.seq==160 and not a.kb.held
        frame(a,i+1)
        assert not a.buffering and not a.link and not a.stop and not a.gaps
        assert a.latest.seq==i+1 and len(a.brief_gaps)==1
        assert a.link_rows and all(len(row)==19 and row[-1]=='CHECKING' and
                                   not row[9] for row in a.link_rows)
        assert a.route is route and a.hold.trim is trim
        assert a.route.phase=='IN FORMATION' and a.roster.selected==9

    # A late frame, then a longer game frame, with matched total elapsed
    # time. A single delayed sample cannot resume the previous commands.
    a=started()
    frame(a,161,6.65,index=161)
    assert a.buffering and a.latest.seq==160
    frame(a,162,6.69,index=164)
    assert a.buffering and not a.link
    frame(a,163,6.73,index=168)
    assert not a.gaps and not a.buffering and a.latest.seq==163
    assert len(a.brief_gaps)==1 and a.brief_gaps[0][-1]>.1

    # A queued burst is insufficient, even if both aircraft match.
    a=started()
    frame(a,166,6.67)
    frame(a,167,6.671)
    assert a.buffering and not a.kb.held and a.latest.seq==160
    frame(a,168,6.72)
    assert a.latest.seq==168 and not a.link

    # No local or leader data ever returns, or the leader teleports.
    # The deadline always runs from the last good pair.
    a=started()
    a.tick(6.60)
    a.tick(6.94)
    assert a.link and not a.link.local_ok and not a.kb.held
    for i in range(175,240):frame(a,i)
    assert {'VERIFYING','HOLD'} <= {row[-1] for row in a.link_rows}
    assert not a.link and not a.stop and a.gaps[-1]['resumed'] is not None
    a=started()
    def jump(m):m.other=(m.other[0]+400.,*m.other[1:])
    for i in range(161,175):frame(a,i,mutate=jump)
    assert a.link and len(a.gaps)==1 and not a.brief_gaps and not a.kb.held

    # Physical control and pause still win while the clock is recovering.
    a=started()
    frame(a,166)
    a.set_pause(True,6.66)
    frame(a,167)
    assert a.pause and a.handback and not a.kb.held
    a=started()
    frame(a,166)
    a.kb.halt=True
    a.tick(6.65)
    assert a.exit_requested and not a.kb.held

    # The same name or trajectory does not authorize a changed leader.
    a=started()
    frame(a,166)
    def change(m):m.leader_id=12
    frame(a,167,mutate=change)
    assert a.link and not a.brief_gaps and a.latest.seq==160
    print('Passed short dual-stream outages, clock catch-up, backlog, unresolved jumps, timeouts, pause, F9 and identity checks.')


if __name__=='__main__':run()

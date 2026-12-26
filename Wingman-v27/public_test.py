"""Offline public-lobby exercises. No Windows input, game or network access."""
import contextlib
import io
from pathlib import Path
import tempfile
from unittest.mock import patch

import pilot
from panel import Panel
from roster_test import ROSTER, RosterSync, epoch, sample
from session_test import Keys, Socket
from windows_keys import F8


class Receiver(Socket):
    def __init__(self):
        self.requests=set()

    def sendto(self,data,dest):
        assert dest==ROSTER and data in (b'WMR1-READ',b'WMR2-READ'),(dest,data)
        self.requests.add(data)


def lobby(i,leader=True,near=False):
    # New spawns, departures and list reordering every frame. Aircraft 12
    # has a position but lacks velocity. Aircraft 19 shares the Mac's label.
    ids=[3,12,19]+([9] if leader else [])+list(range(21,45+i%13))
    if i%2:ids.reverse()
    probe,wire=sample(i,ids)
    parts=wire.split(b'|')
    parts[0]=b'WMR2'
    for offset in range(6,len(parts),9):
        if parts[offset]==b'12':
            parts[offset+5:offset+8]=[b'']*3
            if near:parts[offset+2]=b'39.99' # Rounds to 40.0 on the panel.
        if parts[offset]==b'19':
            parts[offset+8]=b'TWFjIDxHdWVzdD4='
        if parts[offset]==b'9' and 235<=i<238:
            # Three broadcasts of the same XYZ despite forward velocity.
            parts[offset+4]=str(234*5+200).encode()
        if parts[offset]==b'21' and i%5==0:
            parts[offset+2]=b'NaN'
        if parts[offset]==b'22' and i%7==0:
            parts[offset+8]=b'??'
    parts.insert(6,str(i%4).encode())  # network objects without positions
    return probe,b'|'.join(parts)


def exercise(folder,close=None):
    kb=Keys()
    a=pilot.Session(kb,pilot.profile()[0],True)
    a.roster=RosterSync()
    ui=Panel()
    local,remote=Receiver(),Receiver()
    i=0
    limit=680 if close is None else 440

    def poll(*args):
        nonlocal i
        i+=1
        assert i<=limit,'F9 did not end the controller loop'
        if i==20:
            assert a.roster.local==3 and len(a.roster.rows)>20
            assert a.roster.partial==1 and a.roster.skipped==3
            assert not a.roster.choose(epoch,12,i*.04),'Position-only leader accepted'
            ui.commands.put(('leader',epoch,9))
        if i>22:
            assert a.roster.selected in (None,9),'Switched to a bystander'
        if 130<=i<=260:
            assert a.hold and a.route and a.roster.selected==9,(i,a.display_status)
            assert not a.link and not a.standby,(i,a.display_status)
            assert a.matched.leader_id==9
        if i==180:
            # Simulate a key already down when the roster stops reporting.
            kb.held='KeyD'
            a.releases['roll']=(i*.04+.25,'KeyD')
        if i==185:
            assert not kb.held,'Held a key through the stale-data cutoff'
        if i==260:
            assert a.route.phase=='IN FORMATION' and a.latest.seq==259,a.display_status
            assert not a.gaps and a.duplicates==3 and len(a.brief_gaps)>=2
            assert a.wire==2 and a.partial_frames>120
        if i in (310,500):
            assert a.link and a.link.local_ok,(i,a.display_status)
            assert a.link.heading==0. and a.link.altitude==3100.
            assert a.link.preferred==9 or a.roster.selected==9
            assert not a.link.ready(a,i*.04)
        if i in (430,660):
            assert not a.link and a.hold.following and not a.pause,(i,a.display_status)
            assert a.route.phase=='IN FORMATION' and a.roster.selected==9
            assert a.gaps[-1]['resumed'] is not None
        kb.physical=F8 if i in (450,585) else None
        if 455<=i<585:
            assert a.pause and not kb.held,(i,'Manual pause lost')
        if close and close<i<=430:
            assert a.hold and a.route and not a.stop and not a.standby and not a.pause,a.display_status
            assert a.roster.selected==9 or (a.link and a.link.preferred==9)
            if i==close+1:
                assert a.roster.nearest==39.99
                if close==265:assert not a.link and a.hold.following
                if close==281:assert a.buffering and not a.link
                if close==311:assert a.link and a.link.local_ok
            if close==311 and i==430:
                # The intruder remains nearby during the entire rejoin.
                assert a.roster.nearest==39.99 and a.matched.separation==39.99
                assert len(a.gaps)==1 and a.gaps[0]['resumed'] is not None
            if i==430:assert not list(folder.rglob('*.txt'))
        if i==limit:
            kb.halt=True
            return [],[],[]

        # At 25 Hz, five dropped packets give a 240 ms interval between
        # samples. Two missing leader rows give 120 ms between sightings.
        missing=(220<=i<222 or 280<=i<330 or 470<=i<520)
        probe,wire=lobby(i,not missing,i==close or (close==311 and i>=311))
        local.item=probe,('127.0.0.1',1234)
        remote.item=wire,ROSTER
        return ([local] if 180<=i<185 else [local,remote]),[],[]

    # Use the inner receiver loop so failures surface to the test runner
    # instead of triggering the application's automatic socket retry.
    with patch.object(pilot.socket,'socket',side_effect=[local,remote]), \
         patch.object(pilot.select,'select',side_effect=poll), \
         patch.object(pilot.time,'monotonic',side_effect=lambda:i*.04), \
         patch.object(pilot,'ROOT',folder):
        pilot._connected(a,kb,lambda event:None,pilot.DEST,5563,ui)
    assert b'WMR2-READ' in remote.requests
    assert i==limit and a.exit_requested and a.stop=='F9 stop' and not kb.held


def run():
    with tempfile.TemporaryDirectory() as td,contextlib.redirect_stdout(io.StringIO()):
        for close in (None,265,281,311):
            exercise(Path(td)/str(close),close)
    print('Passed public roster churn, partial data, frozen positions, short gaps, same-leader recovery, F8/F9 and close passes during follow, hold and rejoin.')


if __name__=='__main__':run()

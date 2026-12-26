"""Check spawn order through the panel and simulated game sockets."""
import base64,contextlib,io,tempfile
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import pilot
from check import base,packet,profile,pair,Fake
from track import match,decode
from panel import Panel
from roster import ROSTER,RosterSync
from session_test import Socket,Keys

epoch='a'*32
def wire(i,mode,version):
    mac,win=(4,1) if mode=='winfirst' else (1,4)
    s=replace(base,seq=i,game=10.+i*.04,z=5.*i,heading=0.)
    macflag,winflag='hint','unknown'
    if mode=='explicit':winflag='local'
    if mode=='unmarked':macflag='unknown'
    if mode=='both':winflag='hint'
    if mode=='flapping':
        macflag='hint' if i%2 else 'unknown'
        winflag='hint' if i%3 else 'unknown'
    if mode=='conflict' and i>=36:macflag='local'
    if mode=='winfirst':macflag,winflag='unknown','hint'
    me=(win,winflag,0.,s.z)
    leader=(mac,macflag,0.,s.z+200.)
    rows=[me if mode=='winfirst' else leader] if i<12 else [me,leader]
    if i>=12:
        # Reordered bystanders, one with duplicate Mac display name.
        rows.extend([(5,'unknown',550.,s.z+200.)])
        if i%2:rows.extend([(9,'unknown',595.,s.z+200.)])
        if i%3:rows.reverse()
    if mode in ('ambiguous','temporary') and i>=36 and (mode=='ambiguous' or i<56):
        rows.append((10,'unknown',1.,s.z))
    if mode=='localchange' and i>=36:
        rows=[(19,flag,x,z) if ident==win else (ident,flag,x,z) for ident,flag,x,z in rows]
    if mode=='probemoved' and i>=36:
        s=replace(s,z=s.z+200.)
    if mode=='leadergap' and 36<=i<50:
        rows=[row for row in rows if row[0]!=mac]
    e='e'*32 if mode=='epoch' and i>=36 else epoch
    fields=['WMR'+str(version),e,i,s.game,s.game,len(rows)]
    if version==2:fields.append(i%3)
    for ident,flag,x,z in rows:
        name=b'Mac' if ident in (mac,5) else b'F6F'
        fields.extend((ident,flag,x,3100,z,0,0,125,base64.b64encode(name).decode()))
    if mode=='pause' and 36<=i<50:
        return packet(s),b'WAITR|PAUSE|3|3|3'
    return packet(s),'|'.join(map(str,fields)).encode()

def exercise(mode,version,tmp):
    a=pilot.Session(Keys(),profile()[0],True)
    r=a.roster=RosterSync()
    kb=a.kb
    ui=Panel()
    local,remote=Socket(),Socket()
    mac,win=(4,1) if mode=='winfirst' else (1,4)
    i=0
    first=None
    def poll(*args):
        nonlocal i,first
        i+=1
        assert i<=221,(mode,i)
        if i==25:
            assert r.local==win and r.selected is None,(mode,r.local)
            ui.commands.put(('leader',epoch,mac))
        kb.focus = not (mode=='unfocused' and 28<=i<95)
        kb.manual = (mode=='manual' and 28<=i<95)
        if mode in ('unfocused','manual') and i<95:assert not a.hold and not kb.history
        if i==29:assert r.selected==mac,(mode,r.selected)
        if i<=25:assert not a.hold and not kb.history
        if a.route and first is None:first=i
        if a.route:
            assert a.matched.leader_id==mac and r.local==win and r.selected==mac
        if mode=='temporary' and 37<=i<56:
            assert not a.hold and not kb.history and r.selected==mac
        if i==220:
            summary=(mode,version,first,a.display_status,r.selected)
            if mode in ('conflict','ambiguous','epoch','localchange','probemoved'):
                assert first is None and not a.hold and not kb.history,summary
            else:
                assert first and a.hold and a.route and not a.stop and not a.standby,summary
                assert a.route.phase=='IN FORMATION',summary
                assert 'roster + Probe' in a.joined
                assert f'Windows #{win} matched by Probe | Leader #{mac} locked'==r.message
                assert not a.idcheck.ok and not a.idcheck.evidence
            kb.halt=True
            return [],[],[]
        p,wiredata=wire(i,mode,version)
        local.item=(p,('127.0.0.1',12000))
        remote.item=(wiredata,ROSTER)
        return [local,remote],[],[]
    with patch.object(pilot.socket,'socket',side_effect=[local,remote]), \
         patch.object(pilot.select,'select',side_effect=poll), \
         patch.object(pilot.time,'monotonic',side_effect=lambda:i*.04), \
         patch.object(pilot,'ROOT',tmp),contextlib.redirect_stdout(io.StringIO()):
        pilot._connected(a,kb,lambda evt:None,pilot.DEST,5563,ui)
    assert a.exit_requested and not kb.held
    return first

def pair_test():
    a=pilot.Session(Fake(),profile()[0],True)
    for i in range(1,211):
        s=replace(base,seq=i,game=10.+i*.04,z=5.*i,heading=0.)
        r=decode(pair(s,(0.,3100.,s.z+200.,0.,0.,125.),'b','unknown'))
        r['a_flag']='hint'
        m=match(r,s)
        t=.04*i
        a.tick(t)
        a.packet(m,t,t)
        a.autostart(t)
    assert not a.hold and not a.kb.history and 'ID CHECK' in a.status,a.status

def run():
    with tempfile.TemporaryDirectory() as d:
        for v in (2,1):
            starts={}
            for mode in ('macfirst','explicit','winfirst','unmarked','both','ambiguous',
                         'temporary','conflict','epoch','localchange','probemoved',
                         'leadergap','unfocused','manual','pause','flapping'):
                starts[mode]=exercise(mode,v,Path(d)/mode)
            assert starts['winfirst']==starts['macfirst']==starts['flapping']
        pair_test()
    print('Passed both spawn orders, weak hints, conflicting identities, panel selection, pauses and legacy Pair checks.')

if __name__=='__main__':run()

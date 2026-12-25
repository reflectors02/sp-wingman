"""Synthetic Probe readings for the larger keyboard pitch offset."""
from dataclasses import replace
from centering import Centering
from check import base
from track import Match


def series(values,cycles=151,roll=0.,duplicate=False):
    c=Centering()
    for i in range(cycles):
        g=i*.04
        s=replace(base,seq=i,game=g,pitch_input=values[i%len(values)],roll_input=roll)
        m=Match(s,(6,8,'hint','unknown',2,'network','b'),(0,0,0),(0,0,125),
                0.,0.,200.,i,leader_id=6,roster_epoch='f'*32)
        c.sample(m,g)
        if duplicate:c.sample(m,g+.015)
        if g<4.:assert not c.events
    return c,m


def run():
    for values in ((.2891,.2892,.2891,.2892,.2892,.2893),
                   (.119,.121),(.118,.121),(.2892,.2942)):
        c,m=series(values,duplicate=True)
        assert len(c.events)==1 and c.extended_center and c.zero[1:]==(0.,0.)
        for v in values:
            assert c.corrected(replace(m.frame,pitch_input=v)).pitch_input==0.
        assert c.corrected(replace(m.frame,pitch_input=0.)).pitch_input==0.
        assert c.corrected(replace(m.frame,pitch_input=.08)).pitch_input==.08
        assert c.corrected(replace(m.frame,pitch_input=.3501)).pitch_input==.3501

    for values,roll in (((.2891,.2892),.055),((.2891,.2892),-.08),
                        ((.2891,.2942),0.),((.36,),0.)):
        c,m=series(values,roll=roll)
        assert not c.events and c.reason(m.frame)

    # A repeated Probe reading, clock discontinuity, identity change or
    # lost focus cannot finish a partially completed pitch check.
    for reason in ('repeat','clock','identity','focus'):
        c,m=series((.2892,),cycles=90)
        for i in range(90,132):
            t=.04*i
            if reason=='focus' and i==90:c.cancel()
            if reason!='repeat':
                m=replace(m,probe_seq=i,frame=replace(m.frame,seq=i,
                          game=t+(.5 if reason=='clock' else 0.)),
                          roster_epoch='e'*32 if reason=='identity' else m.roster_epoch)
            c.sample(m,t)
        assert not c.events
    print('Passed observed pitch range, 12% boundary, simultaneous axes and interrupted sampling.')


if __name__=='__main__':run()

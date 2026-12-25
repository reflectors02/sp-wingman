"""Offline tests for SP2 turn response. The simulator is approximate."""
from check import simulate,wrap,Session,Fake,profile
from statistics import mean
from panel import Panel

def run():
    class Keys(Fake):
        held_f4=False
        def down(self,k):return self.held_f4 and k==0x73
    kb=Keys()
    s=Session(kb,profile()[0],True)
    panel=Panel()
    assert not s.fast
    for t,focus,key,fast in [(0,False,True,False),(1,True,False,False),(2,True,True,True),
                            (3,True,True,True),(4,True,False,True),(5,True,True,False)]:
        kb.focus,kb.held_f4=focus,key
        panel.poll(s,t)
        assert s.fast==fast and panel.snapshot['fast']==fast
    print('Passed Classic in paired mode, F4 toggle, key repeat and foreground checks.')
    def turn(mode,spacing,rate,fast,reverse=False):
        def motion(t):
            if not 12<=t<24:return 0.
            return -rate if reverse and t>=18 else rate
        a=simulate(speed=100.,side={'left':spacing,'right':-spacing,'trail':0.}[mode],
                   lead=spacing if mode=='trail' else 0.,height=0.,schedule=[(0,mode,spacing)],
                   sport=fast,turns=motion,duration=36)
        assert a.stop=='Simulation complete',a.stop
        assert a.closest>40
        data=[(nav,row) for nav,row in zip(a.route.history,a.rows,strict=True) if 12<=row[2]-1.665<24]
        assert all(n.response==('Sport' if fast else 'Classic') for n,r in data)
        hdg=mean(abs(wrap(n.slot_course_deg-r[12])) for n,r in data)
        error=mean(n.slot_error_m for n,r in data)
        first=next(r[2]-1.665-12 for n,r in data if abs(r[12])>=5)
        print('%s %s %d m, %+d deg/s%s | mean course error %.2f deg | mean slot error %.1f m | 5 deg after %.2f s'%(
            a.response,mode,spacing,rate,' reversal' if reverse else '',hdg,error,first))
        return hdg,error,first
    for m,n,r in [('trail',200,7),('left',100,5),('right',100,-5)]:
        a=turn(m,n,r,False)
        b=turn(m,n,r,True)
        assert b[0]<a[0] and b[1]<a[1] and b[2]<a[2]
    for m,n in [('trail',200),('left',150),('right',150)]:
        turn(m,n,7,True,True)
    print('Passed turns in both directions, 200 m trail, side slots and reversals.')

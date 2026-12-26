"""Offline checks for Sport side changes and recovery after abrupt bends."""
from dataclasses import replace
from check import base,simulate
from follower import Observation
from formation import Formation,Join


def run():
    leader=Observation(0.,0.,0.,base.altitude,0.,100.)
    for mode,sign in (('left',-1),('right',1)):
        form=Formation(mode,100)
        join=Join()
        own=replace(base,x=form.offset,vz=leader.speed,heading=0.)
        assert join.aim(form,own,leader)==(0.,form.offset)
        # A rapid inward turn just put us one metre across the Mac's path.
        # Do not immediately turn back through it, even if the next sample
        # is directly on the centre line.
        for x,z in ((-sign,55.),(0.,50.),(-100.*sign,-90.)):
            back,side=join.aim(form,replace(own,x=x,z=z),leader)
            assert join.stage=='DROP BACK' and back>0 and side*sign<0
        back,side=join.aim(form,replace(own,x=-100.*sign,z=-160.),leader)
        assert join.stage=='ALIGN' and back>0 and side==form.offset

        a=simulate(speed=100.,side=sign*100.,lead=0.,height=0.,sport=True,
                   duration=115.,schedule=[(0,mode,100)])
        crossed=[n.along_error_m for n in a.route.history
                 if abs(n.lateral_error_m+form.offset)<10.]
        assert crossed and max(crossed)<-95.
        assert a.stop=='Simulation complete' and a.closest>40.,a.stop
        assert a.route.phase=='IN FORMATION' and a.route.history[-1].slot_error_m<25.

        def reversal(t):
            if not 12<=t<24:return 0.
            return 7. if t<18 else -7.
        a=simulate(speed=100.,side=-sign*150.,lead=0.,height=0.,sport=True,
                   duration=95.,schedule=[(0,mode,150)],turns=reversal)
        assert a.stop=='Simulation complete' and a.closest>40.,a.stop
        assert a.route.phase=='IN FORMATION' and a.route.history[-1].slot_error_m<25.
        print(f'Sport {mode} | crossing {-max(crossed):.1f} m aft | '
              f'reversal gap {a.closest:.1f} m | final error {a.route.history[-1].slot_error_m:.1f} m')


if __name__=='__main__':
    run()

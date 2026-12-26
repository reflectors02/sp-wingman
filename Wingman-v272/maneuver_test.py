"""Sport pitch regressions for the SP2 F6F. Uses simulated game states only."""
from dataclasses import replace
import math
from check import base
from hold import Hold, HELLCAT
from coordinated_test import trial
from follower import Follower, Observation
from formation import Formation


def turns():
    # Approximate the measured state at 26.49 s, mirrored left and right.
    for side in (-1,1):
        def push(**changes):
            values=dict(bank=59.7,progress=2.,heading=27.,rate=12.,vy=14.9,
                        slot=4.61,below=7.68)
            values.update(changes)
            return trial(side,**values)
        h,tap=push()
        assert h.turn_focus>.95 and h.turn_pull>.95 and h.request_vy>0.
        assert tap and tap.direction==1 and tap.seconds>.255
        assert 69.<abs(h.request_bank)<90.
        h,tap=push(slot=0.,vy=6.,below=-3.)
        assert h.turn_focus and tap and tap.direction==1
        h,tap=push(block=True)
        assert h.turn_focus and not tap
        for kwargs in [dict(progress=12.),dict(rate=0.),dict(rate=-12.),dict(bank=18.),
                       dict(bank=-50.),dict(heading=-20.),dict(fast=False),dict(link=True),
                       dict(steps=2),dict(slot=-34.),dict(below=-55.),dict(vy=49.)]:
            h,tap=push(**kwargs)
            assert h.turn_focus<1e-6,kwargs
            if kwargs.get('slot')==-34.:assert not h.turn_pull
        h,tap=push(vy=-25.,below=55.,slot=10.)
        assert h.recovering_height and not h.turn_focus and tap and tap.direction==1
    print('Passed left and right climbing turns, level turns, climb protection, catch-up and rollout.')


def descent():
    def sample(height=920.,speed=115.,bank=0.,vy=-25.,path=-88.,err=-130.,
               preview=None,fast=True,following=True,link=False):
        s=replace(base,altitude=height,y=height,vz=math.sqrt(speed*speed-vy*vy),
                  heading=0.,bank=bank,vy=vy)
        h=Hold(s)
        h.following,h.fast,h.link_hold=following,fast,link
        h.alt=h.slot_alt=height+err
        h.slot_vy=path
        h.preview_vy=path if preview is None else preview
        h.commands(replace(s,game=s.game+.1),.1,("roll","pitch","throttle"))
        taps=h.commands(replace(s,game=s.game+.2),.2)
        return h,next((x for x in taps if x.axis=='pitch'),None)
    h,tap=sample()
    assert h.request_vy< -96. and tap.direction==-1 and tap.seconds>.255 and h.dive_push
    h,tap=sample(path=0.,height=400.,err=-300.,vy=-10.)
    assert -37.<h.request_vy< -30. and tap.direction==-1
    h,tap=sample(path=0.,height=400.,err=-32.,vy=-28.)
    assert h.request_vy> -9. and tap.direction==1
    h,tap=sample(path=-72.,height=200.,err=-120.,vy=-57.,preview=33.)
    assert h.request_vy>15. and tap.direction==1
    steep=sample()[1].seconds
    for opts in (dict(bank=48.),dict(path=-34.),dict(err=25.)):
        h,tap=sample(**opts)
        assert tap and tap.direction==-1 and tap.seconds<steep,opts
    for opts in (dict(height=120.,err=-65.),dict(fast=False),dict(following=False),dict(link=True)):
        h,tap=sample(**opts)
        assert not h.dive_push and (not tap or tap.direction==1 or tap.seconds<=.13501),opts
    h,tap=sample(height=120.,err=-55.,vy=-55.)
    assert h.request_vy>=0. and tap.direction==1
    print('Passed steep dives, high rejoin, normal trim, sea-level taper and pullout.')


def paths():
    # Optional live velocity is useful only if the slot agrees. A single
    # bad velocity cannot command an abrupt push. Check the fallback too.
    for mode in ('left','right','trail'):
        for direct in (True,False):
            s=replace(base,altitude=1250.,y=1250.,game=0.,z=0.,heading=0.,vz=100.)
            o=Observation(0.,0.,0.,1250.,0.,100.)
            f=Follower.from_track(200,s,HELLCAT,[(0.,o)])
            f.fast=True
            f.select(Formation(mode,100))
            for i in range(1,146):
                t=i*.04
                descent=max(0.,t-1.)
                speed=-100. if direct and (i==10 or i>=25) else 0.
                if i==145:f.select(Formation('left' if mode=='right' else 'right',150))
                s=replace(s,game=t,z=t*100.)
                n=f.step(s,o._replace(t=t,z=t*100.,altitude=1250.-100.*descent,vertical=speed))
                f.history.append(n)
                if i<=25:assert n.slot_vy_mps==0.
                if i==46:
                    if mode=='trail':assert n.slot_vy_mps==0. and n.preview_vy_mps< -80.
                    else:assert n.slot_vy_mps< -90.
                if i==130:assert -101.<n.slot_vy_mps< -97.
            assert n.slot_vy_mps==n.preview_vy_mps==0.
    print('Passed both side slots, Trail preview, velocity dropout, outlier and slot change.')


def replay(gain,delay):
    # Rounded side-slot heights, one per second from 77 s in the v2.4
    # flight. Only altitude is simulated. Airspeed and course are fixed.
    heights=[1007,1007,988,939,876,803,717,625,528,424,335,259,200,152,132,
             131,101,76,64,70,75,73,76,82,90,97,104,110,117,123]
    y=heights[0]
    s=replace(base,heading=0.,altitude=y,y=y,vz=120.,vx=0.,vy=0.,game=0.)
    h=Hold(s)
    h.following=h.fast=True
    monitored=False
    end=sign=u=v=lift=slot_rate=0.
    errors=[]
    for i in range(1,(len(heights)-1)*200):
        t=i*.005
        goal=sign if t<end else 0.
        u+=max(-.025,min(.025,goal-u))
        lift+=(u-lift)*.005/delay
        v+=.005*(gain*lift-1.2-.033*v)
        y+=v*.005
        if i%8:continue
        s=replace(s,y=y,altitude=y,game=t,vy=v,vz=math.sqrt(120.**2-v*v),pitch_input=-u)
        a,b=heights[int(t):int(t)+2]
        h.alt=h.slot_alt=a+(t-int(t))*(b-a)
        slot_rate+=(1.-math.exp(-.04/.22))*(b-a-slot_rate)
        h.slot_vy=h.preview_vy=slot_rate
        errors.append(y-h.alt)
        assert y>50.
        taps=h.commands(s,t)
        if monitored and t<end and not h.keep_pitch(sign):end=t
        for tap in taps:
            if tap.axis=='pitch':
                monitored=tap.seconds>.180
                sign=tap.direction
                end=t+tap.seconds+.005
    assert max(errors)<370. and min(errors)>-25. and abs(errors[-1])<30.
    return round(max(errors))


def tight_turns():
    # Mirror the climb-to-descent transition seen at 151-154 s.
    for side in (-1,1):
        h,tap=trial(side,progress=8.7,bank=65.,rate=12.76,heading=20.,
                    vy=5.3,slot=8.,below=15.,preview=-7.)
        assert h.crest_pull>.7 and h.keep_pitch(1)
        assert tap and tap.direction==1 and tap.seconds>.25
        def through(**changes):
            values=dict(bank=76.,progress=1.,rate=13.,heading=33.,vy=-6.,
                        slot=-7.,below=13.,preview=-22.)
            values.update(changes)
            return trial(side,**values)
        h,tap=through()
        assert h.crest_pull>.7 and h.keep_pitch(1) and not h.keep_pitch(-1)
        assert tap and tap.direction==1 and tap.seconds>.35
        assert through(block=True)[1] is None
        for setting in (dict(progress=16.),dict(rate=-13.),dict(bank=-76.),
                        dict(heading=-30.),dict(below=-75.),dict(fast=False),
                        dict(link=True),dict(steps=2),dict(rate=3.),dict(bank=29.),
                        dict(heading=0.,rate=0.),dict(slot=7.,preview=8.)):
            check,_=through(**setting)
            assert check.crest_pull==0.,setting
        for setting in (dict(rate=-13.,heading=-15.),dict(rate=0.,heading=0.)):
            check,_=through(**setting)
            assert check.crest_guard==0. and not check.keep_pitch(1),setting
    print('Passed mirrored tight turns, descent preview, height, catch-up, reversal and release.')


def run():
    tight_turns()
    turns()
    descent()
    paths()
    peaks=[replay(g,d) for g in (26.,36.,52.) for d in (.16,.30)]
    print('Passed six simulated steep descents and pullouts. Peak height errors (m)',peaks)


if __name__=='__main__':run()

"""Exercise the actual multi-key adapter with a fake Windows input queue."""
from collections import Counter
from itertools import permutations, product
import ctypes as c
from windows_keys import Windows, Input, SCANS, VK, F8, F9, AXIS_KEYS, OPPOSITE


class SimulatedWindows(Windows):
    def __init__(self):
        # No DLL loading or operating-system input. Keep Windows.event,
        # press, release, override, focus, menu and down under test.
        self.target=self.window=(5,17)
        self.held_keys=set()
        self.physical=set()
        self.synthetic=set()
        self.events=[]
        self.reject=Counter()
        self.names={scan:name for name,scan in SCANS.items()}

    def foreground(self):
        return self.window

    def state(self,vk):
        return 0x8000 if vk in self.physical or vk in self.synthetic else 0

    def send(self,count,ptr,size):
        event=c.cast(ptr,c.POINTER(Input)).contents
        assert count==1 and size==c.sizeof(Input) and event.kind==1
        key=event.payload.ki
        assert key.vk==0 and key.flags in (8,10)
        name=self.names[key.scan]
        up=key.flags==10
        self.events.append((name,up))
        if self.reject[name,up]:
            self.reject[name,up]-=1
            return 0
        if up:
            self.synthetic.remove(VK[name])
        else:
            assert VK[name] not in self.synthetic
            assert VK[OPPOSITE[name]] not in self.synthetic
            self.synthetic.add(VK[name])
        return 1


def run():
    # Test all 8 supported chords and every order of press and release.
    for chord in product(*AXIS_KEYS):
        for order in permutations(chord):
            for lift in permutations(chord):
                k=SimulatedWindows()
                for name in order:
                    assert k.press(name) and not k.override()
                    assert not k.press(name) and not k.press(OPPOSITE[name])
                assert k.held_keys==set(chord) and len(k.events)==3
                for name in lift:
                    k.release(name)
                    k.release(name)
                    assert name not in k.held_keys and not k.override()
                    assert k.synthetic=={VK[n] for n in k.held_keys}
                assert k.held is None and len(k.events)==6

    for vk in (VK['KeyW'],VK['KeyA'],VK['Control'],0xA1,0xA3,F9,27,13,18,9,81,69,91,92):
        k=SimulatedWindows()
        assert k.press('KeyS') and k.press('Shift') and k.press('KeyD')
        k.physical.add(vk)
        assert k.override() and not k.press('KeyW')
        assert not k.held_keys and not k.synthetic
        assert k.events[3]==('Shift',True) and k.down(vk)

    k=SimulatedWindows()
    assert k.press('KeyA') and k.press('Control')
    k.physical.add(F8)
    assert k.down(F8)  # Session handles the F8 pause edge.
    k.window=None
    assert not k.press('KeyW') and not k.held_keys and not k.synthetic
    assert k.events[2]==('Control',True)
    k.window=(5,18)
    assert not k.press('KeyD') and len(k.events)==4

    k=SimulatedWindows()
    assert k.press('KeyA') and k.press('Control')
    k.reject['KeyA',True]=1
    k.release('KeyA')
    assert k.held_keys=={'Control'}
    k.reject['KeyS',False]=1
    try:k.press('KeyS')
    except RuntimeError:pass
    else:raise AssertionError('Rejected keydown was ignored')
    assert not k.synthetic and not k.held_keys

    for release in (None,'KeyW'):
        k=SimulatedWindows()
        assert k.press('KeyW') and k.press('KeyA') and k.press('Shift')
        k.reject['KeyW',True]=2
        try:k.release(release)
        except RuntimeError:pass
        else:raise AssertionError('Rejected keyup was ignored')
        assert k.held_keys=={'KeyW'} and k.synthetic=={VK['KeyW']}
        k.release()
        assert not k.synthetic and k.held is None
    print('Passed simulated Windows chords, independent release, override, focus and input errors.')


if __name__=='__main__':run()

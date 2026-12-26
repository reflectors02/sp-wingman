"""Synthetic roster and keyboard. This test never accesses Windows or a game."""
from hold import Frame
from ownership import LocalMotionProof
from windows_keys import VK


class Keyboard:
    def __init__(self):
        self.keys = self.held_keys = set()
        self.focus = True
        self.in_menu = False

    def focused(self):
        return self.focus

    def select_game(self):
        return self.focus

    def menu(self):
        return self.in_menu

    def down(self, code):
        assert code in VK.values()
        return code in self.keys


class Flight:
    def __init__(self):
        self.kb = Keyboard()
        self.proof = LocalMotionProof()
        self.i = 0
        self.clock = 0.
        self.identified = []

    def feed(self, keys=(), changes=None, active=(1, 4, 11)):
        self.i += 1
        self.kb.keys = {VK[key] for key in keys}
        now = self.i * .04
        game = now + self.clock
        frames = {}
        for k in active if self.i % 2 else active[::-1]:
            pitch, roll, throttle = (changes or {}).get(k, (0., 0., 0.))
            # All have the same motion and persistent pitch offset.
            frames[k] = Frame(self.i, game, 0., 1100., 4.*self.i, 0., 0., 100.,
                              1100., 0., 0., 0., .4+throttle, .2892+pitch, roll, 0.)
        result = self.proof.sample(now, game, frames, self.kb)
        if result is not None:
            assert not keys
            self.identified.append(result)

    def rest(self):
        for _ in range(5):
            self.feed()

    def press(self, key, responders=(4,), duration=7, sign=1):
        self.rest()
        for n in range(duration):
            delta = sign * min(n, 5) * .09
            p = delta if key == 'KeyW' else -delta if key == 'KeyS' else 0.
            r = delta if key == 'KeyD' else -delta if key == 'KeyA' else 0.
            t = delta*.1 if key == 'Shift' else -delta*.1 if key == 'Control' else 0.
            self.feed((key,), {k: (p, r, t) for k in responders})
        self.rest()


def run():
    for a, b in [('KeyW', 'KeyA'), ('KeyS', 'KeyD'), ('Shift', 'Control'),
                 ('KeyW', 'KeyW'), ('Shift', 'KeyS')]:
        f = Flight()
        f.press(a)
        assert not f.identified
        f.press(b)
        assert f.identified == [4], (a, b, f.identified)

    # A single hold, a chord, a pre-held key and another plane with the
    # same response must never provide two independent observations.
    f = Flight()
    f.press('KeyA', duration=150)
    assert not f.identified
    f = Flight()
    f.rest()
    for _ in range(12):
        f.feed(('KeyW', 'KeyD'), {4: (.30, .20, .0)})
    f.rest()
    assert not f.identified
    f = Flight()
    for _ in range(15):
        f.feed(('KeyA',), {4: (0., -.4, 0.)})
    f.press('KeyW')
    assert not f.identified
    for ids in [(1, 4), (11,), ()]:
        f = Flight()
        f.press('KeyW')
        f.press('KeyA', responders=ids)
        assert not f.identified

    for conflict in ('focus', 'menu', 'automation', 'opposite', 'dropout',
                     'clock', 'timeout', 'session', 'simultaneous'):
        f = Flight()
        f.press('KeyW')
        if conflict == 'focus':
            f.kb.focus = False
        if conflict == 'menu':
            f.kb.in_menu = True
        if conflict == 'automation':
            f.kb.held_keys = {'KeyW'}
        if conflict == 'clock':
            f.clock -= 1.
        if conflict == 'timeout':
            for _ in range(550):
                f.feed()
        if conflict == 'session':
            f.proof.reset()
        if conflict == 'simultaneous':
            f.feed(('KeyW', 'KeyS'))
        f.feed(active=(1, 11) if conflict == 'dropout' else (1, 4, 11))
        f.kb = Keyboard()
        f.press('KeyD', sign=-1 if conflict == 'opposite' else 1)
        assert not f.identified, conflict

    # Pre-existing pitch changes and one-frame spikes are not evidence.
    for spike in (True, False):
        f = Flight()
        for _ in range(3):
            f.rest()
            if not spike:
                f.feed(changes={4:(.08, 0., 0.)})
            for n in range(8):
                change = .3 if n == 2 or not spike else 0.
                f.feed(('KeyW',), {4: (change, 0., 0.)})
            f.rest()
        assert not f.identified

    print('Passed passive Windows identification, ambiguity, signed input, timing, focus and session tests.')


if __name__ == '__main__':
    run()

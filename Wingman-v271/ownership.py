"""Passively correlate normal Windows flight keys with SP2 roster controls."""
import math
from windows_keys import VK


# First key moves reported axis negative, second positive. The Probe
# pitch sign is positive for nose down. No keys are sent by this module.
KEYS = (('KeyS', 'KeyW'), ('KeyA', 'KeyD'), ('Control', 'Shift'))
QUIET = (.035, .035, .006)
RESPONSE = (.08, .08, .012)
WINDOW = .32


class _Press:
    """One observed key-down edge on one axis, independent of key repeat."""
    def __init__(self, axis, sign, game, before, previous):
        self.axis = axis
        self.sign = sign
        self.start = game
        # Use a delta, not an absolute input. Exclude planes already
        # changing this axis when the Windows key went down.
        self.base = {k: v[axis] for k, v in previous.items()
                     if k in before and abs(v[axis] - before[k][axis]) <= QUIET[axis]}
        self.first = {}
        self.matches = set()

    def observe(self, game, values):
        axis = self.axis
        age = game - self.start
        for k, initial in tuple(self.base.items()):
            if k not in values:
                del self.base[k]
                continue
            delta = self.sign * (values[k][axis] - initial)
            # A delayed movement well after the physical edge is weak
            # evidence. Reject an opposite initial response as well.
            if delta < -QUIET[axis] or (k not in self.first and age > .20):
                del self.base[k]
            elif delta >= RESPONSE[axis]:
                first = self.first.setdefault(k, game)
                if game - first >= .025 and age >= .055:
                    # Preserve ambiguity even if one responder drops out.
                    self.matches.add(k)
            else:
                self.first.pop(k, None)


class LocalMotionProof:
    """Identify an unmarked local row before control starts.

    The caller retains an accepted ID and resets this object for a new
    roster epoch, manual choice, or switch away from passive identification.
    """
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = self.keys = self.vote = self.confirmed = None
        self.before, self.previous, self.active = {}, {}, {}
        self.message = 'Fly normally in the Windows game to identify your plane'

    def _finish(self, press, values):
        if len(press.matches) > 1:
            self.vote = self.confirmed = None
            return
        if not press.matches:
            return
        k = next(iter(press.matches))
        if k not in values or k not in press.base:
            return
        if self.vote and self.vote[0] == k:
            # A chord or repeat within one input burst counts once.
            if press.start - self.vote[1] >= .14:
                self.confirmed = k
        else:
            self.confirmed = None
            self.vote = k, press.start

    def sample(self, now, game, frames, kb):
        if (not frames or kb.held_keys or not math.isfinite(now) or not math.isfinite(game)
                or not (kb.focused() or kb.select_game()) or kb.menu()):
            self.reset()
            return None

        if self.last:
            wall, dt = now - self.last[0], game - self.last[1]
            if not (0 < wall <= .20 and 0 < dt <= .20 and abs(wall - dt) <= .10):
                self.reset()
        self.last = now, game
        values = {k: (s.pitch_input, s.roll_input, s.throttle) for k, s in frames.items()
                  if k > 0 and abs(s.game - game) <= .06}
        if self.vote and (self.vote[0] not in values or game - self.vote[1] > 20.):
            self.vote = self.confirmed = None

        signs = []
        for neg, pos in KEYS:
            low, high = kb.down(VK[neg]), kb.down(VK[pos])
            if low and high:
                self.reset()
                return None
            signs.append(int(high) - int(low))

        for axis, sign in enumerate(signs):
            if self.keys is not None and self.keys[axis] == 0 and sign:
                self.active[axis] = _Press(axis, sign, game, self.before, self.previous)
            press = self.active.get(axis)
            if press is None:
                continue
            age = game - press.start
            if sign == press.sign and age <= WINDOW:
                press.observe(game, values)
            if sign != press.sign or age >= WINDOW:
                if sign in (0, press.sign):
                    self._finish(press, values)
                del self.active[axis]

        self.before, self.previous, self.keys = self.previous, values, signs
        if self.confirmed is not None and not any(signs):
            winner = self.confirmed
            self.reset()
            self.message = f'Windows #{winner} matched your controls'
            return winner
        if self.confirmed is not None:
            self.message = 'Windows controls matched. Release the flight keys when ready.'
        elif self.vote:
            self.message = 'One matching input. Keep flying normally on Windows.'
        else:
            self.message = 'Fly normally in the Windows game to identify your plane'
        return None

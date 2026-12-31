"""Read-only, edge-triggered callouts for the published Wingman panel state."""

# These are Panel.publish labels, including the stage-specific side approaches.
_APPROACH = ('Joining', 'Rejoining', 'Dropping back', 'Moving across',
             'Passing alongside', 'Repositioning', 'Recovering height')
_IDLE = ('Waiting', 'Standby', 'Choose leader', 'Finding Mac',
         'Identify Windows', 'Waiting for roster')
_MODES = ('left', 'right', 'trail')


def _position(snapshot):
    """Use the applied station, never the passing lane or the aircraft's drift."""
    mode = snapshot.get('mode')
    if mode != 'custom':
        return mode
    # Custom positions use signed right/aft metres. Pick the principal
    # direction and ignore distance and height edits within that sector.
    right, aft = snapshot.get('right'), snapshot.get('aft')
    if type(right) is not int or type(aft) is not int or not (right or aft):
        return None
    if abs(right) >= abs(aft):
        return 'left' if right < 0 else 'right'
    return 'trail' if aft > 0 else 'ahead'


class Detector:
    """One per radio. Pass the current snapshot and monotonic time, in seconds."""

    def __init__(self):
        self._last = {}
        self._quiet_until = 0.
        self._initial = True
        self._reset()

    def _reset(self):
        self._candidate = None
        self._active = self._lost = self._paused = self._formed = False
        self._mode = None

    def _speak(self, event, now, cooldown=0.):
        # Rate-limit a flapping signal, repeated pauses and rapid slot cycling.
        group = 'position' if event in _MODES else event
        if self._since - self._last.get(group, float('-inf')) < cooldown:
            return None
        self._last[group] = now
        self._quiet_until = now + 2.4
        return event

    def update(self, snapshot: dict, now: float) -> str | None:
        """Return at most one currently applicable event. Never queue stale calls."""
        phase = snapshot.get('phase')
        if not phase:
            self._candidate = None
            return None
        first, self._initial = self._initial, False
        if (not snapshot.get('live') or snapshot.get('stopped') or
                snapshot.get('standby') or phase == 'Stopped' or phase in _IDLE):
            self._reset()
            return None

        mode = _position(snapshot)
        link = snapshot.get('link')
        if phase in ('Game paused', 'Paused') or snapshot.get('pause') or snapshot.get('game_paused'):
            key = 'pause'
        elif link is not None:
            # During a game pause local telemetry is suspended. Neither that
            # nor a ready flag proves the controller has resumed following.
            key = ('hold' if phase == 'Holding course' and isinstance(link, dict)
                   and link.get('local') and not link.get('ready') else None)
        elif phase in _APPROACH or phase == 'In Formation':
            key = ('formed' if phase == 'In Formation' else 'approach', mode)
            if first:
                # Radio enabled mid-flight. Learn the current assignment quietly.
                self._active = True
                self._mode = mode
                self._formed = phase == 'In Formation'
        else:
            # Manual also covers lost focus and the F8 release delay. Ordinary
            # buffering, recovery and centering do not establish a link loss.
            key = None

        if key != self._candidate:
            self._candidate, self._since = key, now
        if key is None or now < self._quiet_until:
            return None
        elapsed = now - self._since
        if elapsed < .4:
            return None

        if key == 'pause':
            if self._active and not self._paused:
                # Only pair a resume with a pause the listener heard.
                event = self._speak('pause', now, 10.)
                self._paused = bool(event)
                return event
            return None
        if key == 'hold':
            if not self._active or elapsed < 1.:
                return None
            if not self._lost:
                event = self._speak('lost', now, 10.)
                if event:
                    self._lost, self._paused = True, False
                    self._formed = False
                return event
            if self._paused:
                self._paused = False
                return self._speak('resume', now)
            return None

        stage, mode = key
        if not self._active:
            self._active, self._mode = True, mode
            if stage == 'approach':
                return self._speak('join', now, 10.)
        if self._lost:
            self._lost = self._paused = False
            self._mode = mode
            return self._speak('rejoin', now)
        if self._paused:
            self._paused = False
            self._mode = mode
            return self._speak('resume', now)
        if mode is not None and mode != self._mode:
            old, self._mode = self._mode, mode
            if old is not None:
                self._formed = False
                # No forward clip. Remember the move so the return is audible.
                if mode in _MODES:
                    return self._speak(mode, now, 4.)

        if stage == 'approach':
            # A turn can briefly push the controller out of the slot. Require
            # a sustained departure before acknowledging formation again.
            if elapsed >= 20.:
                self._formed = False
        elif elapsed >= 1.5 and not self._formed:
            self._formed = True
            return self._speak('formed', now, 15.)
        return None

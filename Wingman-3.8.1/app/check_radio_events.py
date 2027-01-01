"""Offline radio checks. No simulator, audio device, or controller required."""
from copy import deepcopy

from radio_events import Detector


def run():
    detector = Detector()
    tick = 0

    def play(phase, seconds=4., mode='trail', **options):
        nonlocal tick
        snapshot = dict(phase=phase, mode=mode, live=True, pause=False, standby='', stopped='')
        snapshot.update(options)
        original = deepcopy(snapshot)
        events = []
        for _ in range(round(seconds / .15)):
            event = detector.update(snapshot, tick * .15)
            tick += 1
            if event:
                events.append(event)
        assert snapshot == original, 'Radio mutated the published snapshot'
        return events

    hold = dict(local=True, ready=False)
    suspended = dict(local=False, ready=False)
    assert detector.update({}, 0.) is None
    assert not play('Waiting')
    assert not play('Joining', live=False)
    assert not play('Paused', pause=True)
    assert not play('Choose leader', mode='right')
    assert not play('Holding')
    assert play('Joining') == ['join']
    assert not play('Rejoining')
    assert not play('In Formation', .9)
    assert not play('Rejoining', .6)
    assert play('In Formation', 20.) == ['formed']
    for _ in range(4):
        assert not play('Rejoining', 3.)
        assert not play('In Formation')
    assert not play('Manual', status='MANUAL | Focus the Windows game')
    assert not play('Checking center')
    assert not play('Checking signal')
    assert not play('Holding course', .6, link=hold)
    assert not play('In Formation')
    assert not play('Moving across', .3, 'left')
    assert not play('In Formation', spacing=180)
    assert play('Dropping back', 5., 'left') == ['left']
    assert not play('Moving across', 1., 'left')
    assert play('Repositioning', 5., 'right') == ['right']
    assert play('Joining', 5., 'trail') == ['trail']
    assert play('In Formation', 20.) == ['formed']

    assert not play('Waiting for Windows', link=suspended)
    assert play('Holding course', 6., link=hold) == ['lost']
    # Pausing while in the disconnect hold suspends only local telemetry.
    # Returning to the same hold cannot announce a recovered leader.
    assert play('Game paused', link=suspended) == ['pause']
    assert not play('Waiting for Windows', link=suspended)
    assert play('Holding course', link=hold) == ['resume']
    assert not play('Holding course', link=dict(local=True, ready=True))
    assert not play('Recovering')
    assert play('Rejoining') == ['rejoin']
    assert play('In Formation') == ['formed']

    assert play('Paused', pause=True) == ['pause']
    assert not play('Game paused', pause=True)
    assert not play('Manual', status='MANUAL | return in 1.0s')
    assert play('Rejoining') == ['resume']
    assert not play('In Formation')
    assert not play('Rejoining', 24.)
    assert play('In Formation') == ['formed']
    assert not play('Stopped', stopped='Panel stop')
    assert not play('Standby', pause=True, standby='Interrupted')
    assert not play('Holding course', link=hold)
    assert play('Moving across', mode='right') == ['join']

    detector = Detector()
    assert not play('In Formation', 30.)
    assert not play('Game paused', .15)
    assert not play('In Formation')
    assert play('Holding course', 3., link=hold) == ['lost']
    assert play('Rejoining', 3.) == ['rejoin']
    # A second loss inside the cooldown should not cause an orphan rejoin,
    # even when this second hold outlasts the cooldown.
    assert not play('Holding course', 7., link=hold)
    assert not play('Rejoining')
    assert play('Holding course', 3., link=hold) == ['lost']
    assert play('Rejoining', 3.) == ['rejoin']

    # The 3.8 editor publishes a fixed right/aft offset. The actual aircraft
    # can be on the opposite side while approaching the new position.
    detector = Detector()
    assert not play('Waiting')
    assert play('Passing alongside', 5., 'custom', right=0, aft=-120) == ['join']
    assert play('In Formation', 20., 'custom', right=0, aft=-120) == ['formed']
    assert play('Dropping back', 5., 'custom', right=-120, aft=90, point=[80, 15, 0]) == ['left']
    assert not play('Moving across', 5., 'custom', right=-130, aft=90, lift_m=25)
    assert not play('Recovering height', 5., 'left', lift_m=65)
    assert play('Repositioning', 5., 'custom', right=120, aft=-90) == ['right']
    assert play('Dropping back', 5., 'custom', right=10, aft=100) == ['trail']
    assert not play('Passing alongside', 5., 'custom', right=-10, aft=-100)
    assert play('Joining', 5., 'trail') == ['trail']
    assert not play('Passing alongside', 5., 'custom', right=0, aft=-120, live=False)
    assert not play('Holding course', link=hold)
    assert play('Joining') == ['join']
    assert play('Recovering height', game_paused=True) == ['pause']
    assert not play('Waiting For Mac')
    assert play('Joining') == ['resume']
    print('Radio event checks passed.')


if __name__ == '__main__':
    run()

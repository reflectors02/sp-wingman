# Connecting another flying game

[formation_bridge.py](formation_bridge.py) is a working dry run of the shared [formation director](../Wingman/app/formation_core.py). It needs only Python. It never launches a game or presses keys.

```powershell
python examples/formation_bridge.py --demo
```

The last valid frame describes a wingman 8 m behind and 2 m right of the requested station. The director requests about 101.16 m/s and a slight left bank. The final `null` clears the request.

## Adapter boundary

1. Obtain timestamped local and leader motion from an authorized game interface. Verify identity, time alignment, focus and control ownership in the host. Use one adapter per pair.
2. Set `Coordinates` in [game_adapter.py](../Wingman/app/game_adapter.py). Signed one-based indices pick east, north and up. `Coordinates(1, 3, 2)` handles X right, Y up, Z forward in metres. `Coordinates(2, 1, 3, .01, .01)` handles X forward, Y right, Z up in centimetres and cm/s. The latter is an illustrative test convention. Confirm axes, units, origin, gravity and timestamps for the actual game.
3. Feed each synchronized pair to `FormationAdapter.sample`. Use `Station(right=100)` for Right 100 m, `Station(right=-80, aft=60, above=10)` for a fixed offset, or `Station(trail=150)` to follow recorded track distance. A station change resets history.
4. Map the returned guidance to a game-specific control layer. A virtual stick, mouse and keyboard have different response curves. Use game-specific feedback and limits. The example intentionally stops at the guidance boundary.

The adapter expects a pair already airborne and near formation. It has no automatic join, remote pairing or manual takeover mechanism. The host must stop output on missing data, `None` or invalid samples, and reset on a pause, identity change, manual input or loss of focus. It must enforce a timeout even when no packets arrive. The SimplePlanes launcher already provides its own checks and path history.

## JSON lines

Run `python examples/formation_bridge.py` with one object per input line. A single line will warm up the tracker. Send a stream with increasing times, such as the frames printed by the example's `demo()` generator.

```json
{"time_s":0.0,"leader":[[0,0,90000],[10000,0,0]],"wingman":[[-800,10200,90000],[10000,0,0]],"station":{"right":100}}
```

Both aircraft use `[position, velocity]` in the example coordinate system. Send `{"reset":true}` to clear history. Output is one guidance object or `null` per line.

| Field | Meaning |
| --- | --- |
| `time` | Source timestamp in seconds |
| `bank`, `turn` | Right-positive degrees and degrees per second |
| `speed`, `climb` | Horizontal speed and up-positive vertical speed in m/s |
| `pull` | Desired normal acceleration magnitude in m/s² |
| `along`, `cross`, `above` | Signed position errors in metres, positive ahead, right and high |
| `forecast` | Turn cue in degrees per second |
| `weight` | Blend factor within the supported tracking range, from zero to one |

The current tuning assumes horizontal speeds above 20 m/s, sample intervals up to 210 ms and horizontal spacing of 60–300 m. The reference adapter uses measured turn rate. The SimplePlanes adapter can use the trained forecast. Re-evaluate both the forecast and actuator calibration for new games.

**Brick Rigs** still needs a live feed and game-specific input handling. The existing example W/S throttle mapping alone cannot provide those. No Brick Rigs connection is enabled by this release.

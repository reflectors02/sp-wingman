# Wingman 3.7.1 turn checks

The change targets two parts of a Sport rejoin. The most useful in-game check is whether the wingman begins an outside turn sooner during **ALIGN** and rolls out when the leader does.

## Recorded flights

The original 3.7 and updated 3.7.1 apps processed the same saved leader and wingman positions, speeds and attitudes. Both used the supplied controller and neural weights. Each recording's first sample initialized the replay. Controls were blocked. Times below are seconds from the start of the respective flight.

| Event | Original request | Updated request | Difference |
| --- | --- | --- | --- |
| Dec 28, 19:42:32, outside turn | 40° left at 61.14 s | 40° left at 60.67 s | 0.47 s earlier |
| Dec 30, 14:40:38, outside turn | 40° left at 208.69 s | 40° left at 207.53 s | 1.15 s earlier |
| Dec 30, 14:40:38, crossing at 175.85 s | 36.7° right to 22.6° left | 36.7° right to level | First change reduced from 59.2° to 36.7° |

The turn times mark the first request for at least 40° of bank in the bend. The actual aircraft needs time to roll. Replaying fixed positions can verify a decision, but it cannot measure a new flight path.

Across seven recordings, 460 of 24,994 replayed frames had a changed bank request. There were 293 in **DROP BACK** and 167 in **ALIGN**. All 16,281 **FINAL** frames matched between builds. There were no corrections during manual control. At the same recorded positions the planner chose the same stages, slot coordinates, target speeds and heights. Two recordings originally used 3.4.1. Their trajectories served as extra inputs to both apps. This test does not rank 3.4.1 against 3.7.

## Simulated turns

For the two outside turns above, a separate test let the wingman respond to simulated roll taps. It used the leader's recorded path, the wingman's recorded speed and height, a roll response with a time lag, and a simplified relation between bank and turn rate. Each run started from the same recorded state in both builds. The table shows the median of 48 runs per bend, each scored by its mean distance from the moving formation point.

| Test window | Wingman 3.7 | Wingman 3.7.1 |
| --- | ---: | ---: |
| Dec 28, 59.35–78 s | 338 m | 328 m |
| Dec 30, 207–225 s | 354 m | 328 m |

The 48 settings per bend combined four roll rates (18, 25, 34, 47°/s), three turn multipliers (0.60, 0.85, 1.10), two roll time constants (65, 160 ms) and two key ramp rates (4, 6 units/s). The simulation held speed and altitude to the recorded values and did not reproduce the full game physics.

Average distance from the moving formation point fell in all 96 comparisons. Path width was mixed. Average horizontal distance from the nearest point on the recorded slot path decreased in 75 comparisons and increased in 21. The wingman can still run wide or cut inside. A faster response does not guarantee a tighter turn.

## Checks you can run

**CHECK.cmd** exercises the installed controller using synthetic telemetry. It includes mirrored crossings, turn entry and rollout, reversals, lost samples, manual handoff, blocked inputs and recovery logging. It does not require the recordings or send game keys. The recorded-flight and simulation results above were measured separately during development.

The package was checked offline under Python on Linux. A live Windows flight in SimplePlanes 2 is still needed to confirm the response. Use the [comparison steps](README.md#compare-two-flights) and stop with **F9** before changing versions.

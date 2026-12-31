# Wingman 3.8 Experimental flight checks

**3.7.1 is the stable version.** The tests below ran offline on Linux. SimplePlanes 2 and Windows key delivery still need an in-game check. The two builds use the same neural turn forecast and control profile. Version 3.8 changes Sport guidance and adds three-dimensional position selection.

## Following a moving target

In a simulation of difficult right-wing turns, the average distance to the selected position fell **14.8%**. The largest improvement was in lateral tracking. The gain was smaller on ordinary sections of flight. The tests also found cases where the new controller fell farther behind.

| Leader paths | Trials per build | Average 3D error, stable → 3.8 | Average absolute height error | Entries into DROP BACK |
|---|---:|---:|---:|---:|
| Difficult turns, Right 100 m | 144 | 175.59 → 149.52 m | 25.52 → 17.41 m | 73 → 35 |
| Broader sections, Right and Trail | 92 | 58.72 → 56.62 m | 6.81 → 6.36 m | 6 → 3 |
| Additional starts, Right and Trail | 104 | 64.85 → 64.04 m | 6.68 → 6.63 m | 9 → 6 |
| Historical recordings, Left, Right and Trail | 252 | 34.30 → 33.50 m | 6.02 → 5.96 m | 7 → 4 |

- In the difficult set, mean absolute lateral error fell from 87.70 to 60.61 m. Mean absolute fore/aft error fell from 131.03 to 124.66 m. Time within 25 m of the target rose from 16.0% to 22.2%, averaging each trial equally.
- In the broader set, mean absolute lateral error fell from 22.85 to 18.11 m. Mean absolute fore/aft error **rose** from 48.22 to 49.13 m. In those 92 trials, the planes stayed at least 38 m apart in both builds.
- Each entry into DROP BACK counts once, including a start in that stage. A drop-back is a deliberate maneuver to pass behind the leader. It can be the right response to a crossing.
- **Close passes remain possible.** In the difficult set, 15 stable trials and 7 new trials came within 20 m of the leader. Three trials in each build came within 12 m. Closest approaches were 3.59 m and 6.95 m respectively. Measurements are centre to centre. The simulator does not model airframe collisions.

### How the comparison works

The test starts each pair with the same aircraft state and replays the leader's trajectory. The wingman then responds to each version's own simulated key inputs. A simplified Hellcat model approximates roll, lift, vertical motion, drag and throttle response every 40 ms. Four settings cover nominal response, slower roll and lift with less acceleration, faster roll and lift with more acceleration, and an extra 40 ms of input delay.

The difficult set uses 36 overlapping starting windows of about 16–59 seconds from five recordings. Several starts surround the same loss of formation, including the turns near 261 s in the 15:38 flight and near 381 and 513 s in the 15:54 flight on December 30. The 15:54 recording had an HTML replay and input events. Its starting velocity and attitude were estimated. The other sets use 23, 26 and 63 windows respectively. They share some portions of flight. These are development comparisons. Counts should not be added together or interpreted as independent flights.

Errors use the original requested 3D position, including while the wingman takes a temporary path to rejoin. Each trial contributes equally. The simulator cannot establish how the controller will behave in a collision, a forced flip, damage or a respawn. Full throttle also limits how quickly a wingman can recover on the outside of a turn.

### One reversal that still causes trouble

I also tried 70 variations of the reversal near 261 s in the December 30, 15:38 recording. This separate test used 14 start times from 243.75 to 259.4 s and five slightly different simulated aircraft responses at each start. Each pair ended at 276.5 s. The same leader path was used throughout.

Fewer 3.8 runs entered DROP BACK (60 versus 68), but **more came close to the leader**. In 3.8, 35 came within 20 m and 6 came within 12 m. In 3.7.1, 23 came within 20 m and 5 came within 12 m. Some passes happened on the return crossing after the leader reversed again. Stronger steering and earlier braking also produced close passes in testing. Those extra changes are excluded. The panel's 45 m warning reports measured separation only.

## Replaying the actual aircraft states

A separate test forced both controllers to follow the same recorded positions, speeds and attitudes for 34,720 usable samples across eight main CSV recordings. At identical inputs, join stages, target coordinates, target heights and 3D errors matched between builds. These checks verify the chosen targets. They cannot show an improvement in the resulting flight path.

## Changing position

I checked 120 custom offsets through left and right turns in Classic and Sport, including headings that crossed north while climbing or descending. Across 23,040 frames, the calculated 3D target agreed with the expected coordinates within a millimetre. The wingman was placed exactly on target for this geometry check.

In 32 simulated position changes on a straight course at 90 m/s, the wingman ended within 7 m of the requested position after 125 seconds. The closest pass was 40.6 m. One case moved from 100 m right to 59 m left and 11 m ahead. The wingman went behind the leader before crossing and passed 58.2 m away. Turning, differences in energy and sudden input changes can reduce clearance.

## Wide inside turns

This test compares two versions of **3.8**, with and without the inside speed adjustment. It isolates a problem with very wide lateral positions. The shorter inside arc calls for less speed. Slowing too much can leave the wingman struggling to catch the leader after rollout.

The simulated leader flew at 90 m/s for 155 seconds. It flew straight for 10 seconds, turned right at 3°/s for 28 seconds and then flew straight again. Twelve positions included lateral distances from 150 to 300 m and two diagonals. Each was tested with the four aircraft responses above.

| Average distance from target | Adjustment off | Adjustment on |
|---|---:|---:|
| During the turn | 58.96 m | 63.68 m |
| After rollout | 77.37 m | 39.38 m |
| Whole maneuver, including approach | 69.23 m | 41.39 m |

The wingman stayed a little farther ahead in the turn and recovered sooner on the straight. Average error over the full maneuver dropped in 44 trials. The four trials at 150 m were unchanged. Across a separate set of 27 turns at varying speeds, turn rates and durations, mean error fell from 91.46 to 84.08 m. Some long turns got worse. This adjustment applies only beyond 150 m to the side.

## Checks you can run

1. Run **CHECK.cmd** inside the new folder. It exercises position limits, rotation, signed height, Trail, changes of side, turn response, manual takeover, blocked keys, signal loss, the phone connection and saved reports. No game keys are sent. The larger replay comparisons above ran separately during development.
2. Run **PREVIEW.cmd**. Verify both aircraft and the sign of the live height error. Set **Right 100 m**, apply it, then try a custom position 120 m right, 90 m behind and 25 m above. Check that the displayed horizontal distance is 150 m. Revert a second edit. Confirm that the requested position stays put.
3. End the preview with **F9**. For a live comparison, use the same aircraft, fuel, speed and altitude in a private session with room to recover. Run the stable build and 3.8 separately in **Sport**, Right 100 m and level. Let the wingman settle, make a left turn, roll level, make a right turn and then try a gentle descending turn with a clear pullout. Avoid collisions and keep terrain in view.
4. Stop each session with **F9**. In the saved reports compare time within 25 m, peak error, closest approach and time to return after a turn. Separate unusual impacts and signal holds from normal tracking. The live panel and text summary show when the new assistance is active.

The main flight CSV records `requested_right_m`, `requested_aft_m` and `lift_m`. Trail uses the recorded path distance in `spacing_m`. The input CSV includes `projected_spacing_m`, `spacing_pressure`, `power_advance_kmh`, `inside_reserve_kmh` and `pullout_advance_mps` on relevant events. A speed or climb request is a target for the controller. The game still determines the actual response.

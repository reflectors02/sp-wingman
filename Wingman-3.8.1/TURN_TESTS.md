# Wingman 3.8.1 • Flight checks

**Experimental build for the F6F Hellcat in SimplePlanes 2.** Keep 3.7.1 as the stable fallback. The comparison here uses the 3.8 flight controller as the baseline. All 3.8.1 results are offline simulations or software checks. Windows key delivery and in-game handling still need a live flight.

## What the recorded turns suggest

The 3.8 flight held full throttle from 286.8 to 331.9 seconds. During a roughly 150° left turn, a position 100 m to the right follows an arc about 262 m longer. Earlier throttle alone cannot recover that distance. The new guidance anticipates the roll into the bend while there is room, then eases off small corrections when closing on the assigned position. It always measures error to the original requested position.

The main test used the five turn windows in one 3.8 flight, four simulated aircraft responses each, Sport, Right 100 m, level. Each pair started from the same measured aircraft state. The leader followed the recording. Each controller flew its own simulated wingman using its own commands. The table averages the 20 trials equally.

| Measure | 3.8 | 3.8.1 |
|---|---:|---:|
| Mean absolute fore/aft error | 85.22 m | 81.63 m |
| Mean peak distance behind the slot | 152.66 m | 147.29 m |
| Mean absolute lateral error | 21.06 m | 18.80 m |
| Mean absolute height error | 6.23 m | 5.87 m |
| Mean 3D error | 90.86 m | 86.53 m |
| Samples within 25 m | 27.35% | 27.61% |
| Mean 3D error from the recovery markers onward | 87.19 m | 82.51 m |
| Mean roll command reversals per trial | 23.10 | 13.55 |
| Cumulative bank travel per trial | 354.67° | 315.30° |
| RMS roll rate | 14.10°/s | 13.74°/s |
| RMS vertical acceleration | 6.07 m/s² | 6.11 m/s² |
| RMS roll rate after the markers | 8.53°/s | 7.34°/s |
| RMS vertical acceleration after the markers | 3.62 m/s² | 3.57 m/s² |
| Closest simulated 3D separation across the main set | 78.09 m | 76.86 m |

Mean fore/aft error fell in 16 of 20 pairs. Roll reversals fell substantially in a few runs where 3.8 alternated small inputs near level. Reduced bank movement and fewer reversals suggest smoother recovery. Vertical acceleration across the full windows increased about 0.7%. Individual trials varied.

### Turn-by-turn results

| Window, seconds | Recovery marker | Peak lag in 3.8 | Peak lag in 3.8.1 | Mean 3D error in 3.8 | Mean 3D error in 3.8.1 |
|---|---:|---:|---:|---:|---:|
| 95–137 | 115 | 142.0 m | 142.5 m | 92.7 m | 92.2 m |
| 140–180 | 166 | 169.3 m | 161.6 m | 87.0 m | 82.7 m |
| 240–269 | 255 | 52.4 m | 52.4 m | 29.6 m | 29.7 m |
| 289–344 | 309 | 250.3 m | 235.7 m | 147.3 m | 135.3 m |
| 392–411 | 407 | 149.2 m | 144.3 m | 97.7 m | 92.8 m |

**Hardest turn.** At 320 seconds, the actual 3.8 flight lagged by about 199 m. In the paired simulations, mean lag at that point fell from 171.7 to 158.2 m. Three of four response settings improved. In the fast response case, lag rose from 57.4 to 62.9 m. The baseline model's own difference from the real recording shows why the simulated gain cannot be subtracted directly from the real 199 m.

**Time to recover.** A rejoin requires staying within 25 m for a full second. Timing starts at the same fixed marker for both builds and records the beginning of that interval. 3.8 completed 12 of 20 by the end of each window and 3.8.1 completed 13. For the 12 pairs where both finished, mean time changed from 12.57 to 12.46 s. Six took longer, four were faster and two matched. The recording ended before the last recovery was complete. Extending the first four windows until 140, 225, 275 and 390 s gave 15 completions out of 16 for both versions. In those 15 pairs, time fell from 16.32 to 15.62 s. Mean peak overshoot after the marker edged up from 8.89 to 9.25 m across the extended set.

## Additional checks

- **Starting conditions** matter. Across 48 comparisons with different starting frames on four bends, 44 had less peak lag. Mean 3D error fell from 103.1 to 90.0 m. In the 33 pairs with both rejoins observed, mean recovery fell from 18.26 to 15.69 s. These runs overlap the main set and illustrate sensitivity to input timing.
- **Mirrored turns** reflected the 20 main starts and leader paths to Left 100 m. 3.8.1 produced matching metrics at six decimal places. This tests symmetry. All five original turns were left turns.
- **Other recordings** were kept separate. Twenty simulations on a stable HTML replay gave mean 3D error of 91.84 and 91.09 m. Twelve earlier windows and response combinations from a separate recovery recording gave 78.48 and 73.37 m. These use only the leader paths and initial states from those flights. Both comparisons still run 3.8 versus 3.8.1.
- **Sudden reversal** remains a risk. In 32 separate simulations of the reversal near 261 s in the recovery flight, both builds passed within 20 m nine times. Minimum centre-to-centre separation was 7.89 m in both. The simulated model does not detect airframe contact or damage. The later flip and loss of formation are excluded from ordinary performance figures.
- **Recorded-state replay** held both aircraft to recorded positions while running the controllers. Requested slot coordinates, error, stage and phase matched for all 20,061 automatic samples across the two CSV recordings. In 8,764 settled automatic 3.8 samples the baseline reproduced the recorded speed, heading and bank commands within 0.00001. Manual frames sent no mock keys. An injected takeover during the hard turn released held controls and allowed a fresh return. These checks verify logic and command changes only.

## How to interpret the numbers

These tests use a simplified offline Hellcat model fitted to observed input and motion in the 3.8 recording. It approximates bank, lift, drag, throttle, gravity and control delay at the recorded sample times. The four settings are nominal, slower roll and lift with less acceleration, faster roll and lift with more acceleration, and 40 ms additional input delay. Historical HTML data requires estimated initial velocity and bank. Simulated inputs assume successful delivery. The same data informed tuning, and the windows share maneuvers. Treat this as development evidence.

## Next in-game comparison

1. Extract 3.8.1 separately. Run **CHECK.cmd**, confirm the neural forecast, then run **PREVIEW.cmd** and verify the version, Windows aircraft and Mac leader. Use **F9** between sessions.
2. In a private session with maneuvering room, compare 3.8 and 3.8.1 using the same aircraft, fuel, altitude and entry speed. Start with Sport, Right 100 m, level. Establish steady flight before each turn.
3. Try a broad turn, then a fast 90–150° outside turn with a long straight exit. Repeat on the opposite side with the turn reversed. Watch the initial bank, height, gap at rollout, recovery time and overshoot. Avoid intentional close passes. Take over if clearance shrinks.
4. Use **F8** to pause and **F9** to stop and save. Keep incident runs separate. The input log adds `outside_entry_deg`, `outside_lift_fraction`, `reserve_kmh`, `capture_trim_kmh` and `settling_fraction` for diagnosis. Keep recordings private.

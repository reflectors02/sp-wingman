# Wingman 3.7 formation experiments

**Sport held the requested point more closely in 88 of 94 matched simulations.** The mean distance to that point fell from 52.69 m in 3.6 to 30.78 m in 3.7, a 41.6% reduction. The requested point, error calculation and minimum spacing stayed the same. The comparison uses actual SimplePlanes 2 leader trajectories and a **simulated follower**. Live 3.7 flight results are still needed.

## How much closer?

Each segment gets one vote. The percentages below are averages of the fraction of frames in each segment. The peak row is an average of segment maxima.

| Simulated measure | 3.6 | 3.7 |
| --- | ---: | ---: |
| Mean 3D slot error | 52.69 m | 30.78 m |
| Within 10 m of the target | 28.5% | 44.4% |
| Within 25 m of the target | 56.1% | 70.7% |
| Mean absolute error along the path | 37.52 m | 23.94 m |
| Mean absolute lateral error | 21.66 m | 11.06 m |
| Mean absolute altitude error | 14.54 m | 6.74 m |
| Mean peak slot error | 123.00 m | 78.13 m |
| Commands per segment | 190.5 | 193.6 |

The maximum change in leader course over any one-second interval defines each category. A straight dive can fall in the steady category.

| Leader course | Segments | 3.6 mean | 3.7 mean |
| --- | ---: | ---: | ---: |
| Steady, under 1.5° | 44 | 20.27 m | 14.22 m |
| Gentle, 1.5° to under 6° | 14 | 27.57 m | 21.00 m |
| Sharp, 6° or more | 36 | 102.08 m | 54.82 m |

**Six segments got worse.** The largest increase was a steep straight Trail dive on Dec 25 at 09:50:20, starting 28 seconds into the recording. Error averaged 33.6 m in 3.6 and 42.1 m in 3.7. The second largest increase came during acceleration late in the Dec 28 flight, from 89.4 m to 95.7 m. In the descending turn starting at 370 seconds in that flight, mean error fell from 313.8 m to 80.8 m. Across the full comparison, 3.7's largest instantaneous miss was still 745 m. The system can lose formation. It cannot detect terrain or prevent collisions.

## What made the difference?

The [director](../Wingman/app/formation_core.py) tracks the actual travel vector and the velocity of the requested point as it rotates. It accounts for closing speed and responds earlier when the leader is turning into the wingman's lane. The [Sport controls](../Wingman/app/servo.py) compensate for roll after release and use the current bank to translate a vertical and sideways acceleration request into pitch. When short of speed in a climb, the director can ask for a shallower climb. In a steepening Trail dive, Sport can defer a cut in power while there is room to close. The existing pilot schedules keys and handles focus, manual control, input confirmation and loss of telemetry.

Most of the improvement came from these control changes. With the linear turn predictor, 3.7 already averaged 31.33 m. The neural predictor saved a further 0.56 m on the nominal replay and lost 0.41 m to the linear fit with added delay. It has a small, bounded role.

| Simulated response | 3.6 | 3.7 with linear forecast | 3.7 with neural forecast | Neural 3.7 closer than 3.6 |
| --- | ---: | ---: | ---: | ---: |
| Nominal | 52.69 m | 31.33 m | 30.78 m | 88/94 |
| 80% roll, 90% lift, −0.2 m/s² acceleration | 74.82 m | 50.61 m | 50.38 m | 85/94 |
| 120% roll, 110% lift, +0.2 m/s² acceleration | 43.76 m | 27.68 m | 26.86 m | 90/94 |
| Extra 40 ms of control delay | 55.66 m | 32.76 m | 33.17 m | 87/94 |

A second run capped segments at 30 seconds. It produced 121 pairs from the same recordings. Mean errors were 43.08 m and 26.67 m. This tests sensitivity to segmentation. The controller was developed on these flights, so none of these steering comparisons are blind evaluations.

## What went into the replay?

- The archive and local runs contained 44 primary live logs with 202,186 data rows in total. Six were empty and 29 contained usable formation telemetry. The input event logs recorded 32,767 confirmed responses among 32,860 results. Preview, pairing and earlier logs lacking the target and motion fields cannot supply the training target.
- [records.py](records.py) keeps continuous Sport flight between 45 and 185 m/s for both planes. It breaks at gaps, implausible jumps, manual control or loss of tracking. [replay.py](replay.py) waits for flight marked `IN FORMATION` and `FINAL` with at least 3.5 seconds of history, then scores 12–45 seconds without overlapping another segment or switching the requested point. Subsequent excursions and rejoins count. This tests holding a station after joining.
- Twenty flights supplied 94 segments, including 36 Right, 35 Trail, 14 custom and 9 Left. Each version flew the same 94,764 steps at 40 ms per step, about 63 minutes. Each starts at the recorded follower state with the same leader history. Both versions read identical leader motion as time advances. The follower then evolves from its own simulated controls. The 3.6 comparison disables the new director and servo on the same installed pilot.
- The simplified Hellcat model uses approximate roll and pitch lag and an energy fit based on the Dec 24–25 recordings. It models key ramp, release and early cancellation with ideal feedback. It cannot reproduce the full game physics, timing jitter, a lost key, an interrupted connection or another aircraft's response. Start-up, handoff, pause and signal recovery have separate synthetic checks in `CHECK.cmd`.

### How accurate is the aircraft model?

[response.py](response.py) initializes from actual motion, feeds in the recorded pitch, roll and throttle and compares the predicted position with the real endpoint. It uses separate non-overlapping intervals for each horizon. Future measured control axes are supplied only for this diagnostic. The formation replay uses its own simulated commands. A constant-velocity projection provides context.

| Recording date | 1 s intervals | Constant velocity, 1 s | Model, 1 s | Model, 5 s |
| --- | ---: | ---: | ---: | ---: |
| Dec 24 | 2,324 | 1.64 m | 1.19 m | 26.55 m |
| Dec 25 | 1,757 | 2.35 m | 0.78 m | 14.36 m |
| Dec 27 | 2,340 | 2.37 m | 0.80 m | 13.63 m |
| Dec 28 | 694 | 1.90 m | 0.85 m | 15.57 m |

These are mean 3D endpoint errors in metres. The five-second errors show how quickly the model drifts, particularly in altitude. Only a live comparison can establish the actual improvement in the game.

### Turn prediction

[forecast.py](forecast.py) trains a 4 → 12 → 1 network with a tanh hidden layer on 101,651 overlapping Sport windows through Dec 25, 2026, plus their left/right mirrors. The inputs are the past 0.16, 0.36, 0.78 and 1.4 seconds of average leader course rate. The target is the next second's course change. Course is unwrapped before interpolation. Future dates stay out of fitting. Scores are root mean squared error in degrees, with each forecast limited to 3°/s either side of the observed turn.

| Later flight date | Windows | Continue observed turn | Linear | Neural |
| --- | ---: | ---: | ---: | ---: |
| Dec 27 | 59,427 | 1.162° | 1.114° | 1.096° |
| Dec 28 | 17,177 | 1.061° | 1.007° | 0.976° |

The [runtime](../Wingman/app/turn_forecast.py) uses plain arithmetic and JSON weights. It evaluates both mirrored directions to remove directional bias. The model predicts turn only for side and custom positions once 1.4 seconds of history are available. Trail already has the leader's earlier path. Invalid or missing weights select the linear fit.

## Run locally

The game app needs no lab dependencies. Use a separate Python 3.13 environment for the pinned experiment versions. From the repository root in PowerShell, with the private runs folder on your computer, run the following.

```powershell
.\Wingman\CHECK.cmd
py -3.13 -m venv .lab\env
$py = ".\.lab\env\Scripts\python.exe"
& $py -m pip install -r lab\requirements.txt
$runs = "$HOME\Desktop\Wingman-3080\Wingman\runs"
& $py lab\response.py "$runs" --history
& $py lab\response.py "$runs" --history --seconds 5
& $py lab\replay.py "$runs" --history --linear --stress --output .lab\results.csv
& $py lab\replay.py "$runs" --history --seconds 30 --output .lab\short.csv
& $py lab\forecast.py "$runs" --history --cutoff 20261225 --export .lab\candidate.json
```

- `--history` needs a full Git clone containing `f6dbccd`. It reads historical CSV blobs directly from local Git. Omit this flag in a source ZIP or to use local folders alone. The tools search subfolders and give a local file precedence over an archived copy of the same name.
- The published comparison also used the private Dec 27–28 runs and the existing 3.6 controller with custom formation and relative height support. A standard install excludes unsupported cases. Different recordings or a different controller will change the counts and results. Use `--days 27 28` after the folder argument to select just those days of the month for replay.
- `--export` writes a new file and will refuse to overwrite an existing one. Check later flights and the closed-loop replay in a separate test copy before adopting new weights. Training never runs inside the game. Keep flight data, generated controllers, accounts and local outputs private.

For an in-game comparison use the [flight sequence](../Wingman/README.md#flying-a-comparison), keep the aircraft and spacing fixed, and compare calm flight and both turn directions separately. Keep the main CSV, matching `-inputs.csv` and replay together. A large error during a full-throttle outside turn can indicate insufficient aircraft speed even when every command is confirmed.

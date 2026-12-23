WINGMAN 0.2      Turning formation
===================================

Fly immediately
---------------
Open example/Flight.html in Chrome or Edge. The trained CPU policy is embedded
in the page and runs offline. Choose Fly lead to take the orange plane.

  A / D     bank left / right             W / S     climb / dive
  Q / E     less / more engine power      Release   level and cruise

The controls can be combined. Try a sustained climbing turn, then reverse it.
Use the overhead camera for spacing and the side camera for altitude.
The green wingman acts on simulated flight data four times per second.
The dotted circle marks the slot. The formation target is 24 m to the
leader's right and 32 m behind in the horizontal plane, at the same altitude.
The front aircraft sets the reference heading. The grid spacing is 10 m.
In free flight the controls show live wingman data. The validation panel
always shows the automated benchmark, independent of your flying.
Returning to the replay ends the interactive flight.

Train on Windows
----------------
1. Extract this archive inside the old Wingman directory that contains
   START_3080.cmd and .venv. Keep the Wingman-v02 subfolder intact.
2. Double-click Wingman-v02/START_V2.cmd. No manual activation is needed.
   It can reuse the v0.1 PyTorch installation from one or two folders up.
   It only reads that environment. If installed separately, it uses a new
   local .venv and downloads PyTorch 2.7.1 for CUDA 12.6. Allow several GB.
   Requires a compatible NVIDIA driver and 64-bit Python 3.10 to 3.13
   (3.12 recommended for a fresh installation).
3. The first dashboard shows a snapshot. Refresh it when training finishes
   at 120/120, or reopen run_v2/dashboard.html. Fly lead now uses your own
   latest policy. CHECK_V2.cmd retests your best policy without training.
   The trainer also runs these checks automatically at the end.

The new flight model and input channels require fresh training. The bundled
example never seeds a run. There are 120 PPO updates, each with 512 parallel
flights of 128 steps, for a total of 7,864,320 simulated steps.
Do not run two trainers in the same folder. Keep metrics.csv closed during
training. Press Ctrl+C to stop and relaunch to resume the last checkpoint.
Saves occur at updates 0, 1, every 5 updates and the final update.
Your original v0.1 run and scripts remain separate.

run_v2/best.pt          Lowest mean error on validation flights
run_v2/latest.pt        Latest model, optimizer and history for resuming
run_v2/dashboard.html   Six replays and free flight using the latest policy
run_v2/metrics.csv      Validation history

To start over, rename run_v2 before starting. For a longer run, open Command
Prompt inside Wingman-v02 and use the interpreter printed by START_V2.cmd.
Example for the direct subfolder layout, targeting 180 total updates:

  ..\.venv\Scripts\python.exe train.py --device cuda --resume --updates 180 --open

To test the supplied example weights with that same environment:

  ..\.venv\Scripts\python.exe check.py example\best.pt

How it works
------------
This is a simplified coordinated-turn simulation. Pitch approximates flight
path angle. Roll and pitch have rate limits and lag. Power responds with a
delay. Drag varies with speed and bank. Climbing costs speed and gravity
affects turning. The policy adjusts bank, throttle and pitch relative to
a built-in controller that follows leader attitude and damps relative
velocity. It receives exact telemetry. It learns to correct position errors.

No stall model, full rigid-body aerodynamics, terrain, camera perception,
wind or game integration is included. Results are specific to this model.
The dashboard repeats 128 seeded 32-second flights for model selection.
The error and within-5-m scores cover the final 16 seconds. A close pass
means center separation below 7 m at a sampled instant, including the start.
check.py evaluates best.pt on three additional seeds, 128 flights each.
Steep increases maneuver amplitudes by 35%. Wide increases the spread of
initial position offsets by 50%. Results can differ between CPU and CUDA.

WINGMAN   /   Formation lab 01
Windows x64 · NVIDIA CUDA · Python 3.10–3.13 (3.12 recommended)

Extract the whole ZIP into a writable folder. Double-click START_3080.cmd.
The launcher creates a private .venv and downloads PyTorch 2.7.1 with CUDA
12.6 from the official PyTorch wheel index. Allow several GB for installation.
It uses your existing NVIDIA driver. It won't switch to CPU silently.
The console should identify your NVIDIA GPU. No games need to be open.

Open run/dashboard.html in a browser or use the automatically opened tab.
Refresh to load a newer snapshot. Pause or scrub through the latest replay.
The chart shows mean error in meters versus training update.
The bundled example is a separate CPU run and won't seed your new training.

80 updates x 1024 environments x 96 steps = 7,864,320 simulation steps.
The console shows validation scores at update 0, 1 and every five updates.
Ctrl+C interrupts training. Relaunch to resume from the latest saved update.
After completion, rename run to start over. Keep metrics.csv closed while
training so Windows can write to it. To continue longer from Command Prompt
inside this folder, run

  .venv\Scripts\python.exe train.py --device cuda --resume --updates 120 --open

For a repeatable check of best.pt on 128 separate paths using CPU, run

  .venv\Scripts\python.exe check.py

If CUDA is unavailable, check nvidia-smi in Command Prompt. Check your
NVIDIA driver and internet connection if installation fails. If Python is
missing, install 64-bit Python 3.12 with the launcher and rerun the CMD.
If GPU memory is tight, close other GPU apps, rename any existing run and use

  .venv\Scripts\python.exe train.py --device cuda --envs 256 --resume --open

Use the same environment count when resuming. The GPU does simulation,
rollouts and PPO optimization. The CPU handles scheduling, files and display.
A small network may not fully utilize the GPU. CUDA and CPU scores can vary.

WHAT THIS TESTS
Two arcade point objects move in 3D at a nominal 30 m/s forward. The leader
varies its velocity smoothly along each axis. The wingman starts at a random
offset and commands a bounded velocity with simulated response delay. The
target is fixed in world axes, 24 m right and 32 m aft of the leader. The
policy sees exact slot error, relative velocity and leader velocity. Reward
combines progress, proximity and a penalty for passing within 7 m of the lead.
There is no aircraft attitude, lift, terrain, vision or actual game connection.

Mean error and fraction within 5 m use the last 48 samples of each 96-step
flight. Close-pass rate counts flights with any sampled separation below 7 m.
best.pt contains policy and critic weights from the lowest validation error.
latest.pt includes optimizer state for resuming. The dashboard shows latest
weights, which can differ from best. The independent check uses a separate
seed with the same distribution. It does not test transfer to different physics.

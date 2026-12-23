WINGMAN 0.6  /  SIMPLEPLANES 2  /  VIRTUAL LEADER

What to expect
--------------
In a solo flight, your plane follows an invisible, simulated leader for
30 seconds. The leader is a path in Python. No second plane is spawned in
the game. Open EXAMPLE.html in a browser to see a simulated run. The map
and slider in run_v6 will use your own flight after you finish the test.

At F8, the leader starts 250 m ahead on your ground track, at your current
horizontal speed and altitude. It flies straight for four game seconds,
turns 8 degrees right over 12 seconds, then continues on its new course.
The goal is to follow the same path 250 m behind. Expect a gentle bank and
then a return toward level. The leader continues independently even if you
speed up, slow down or turn away.

First live run
--------------
1. Extract Wingman-v06 into Wingman-3080, beside Wingman-v05. Keep the
   shared .venv and installed v0.3 Probe. Close previous receivers using
   UDP port 5563. No new packages, plugin changes or training needed.
2. SELF_TEST.cmd runs offline checks. START_V6.cmd is a manual preview.
   Preview sends no keyboard input. Close it before a live test.
3. Open LIVE_V6.cmd and type LIVE, then press Enter. Return to your solo
   SimplePlanes 2 flight and find a clear area with room ahead and to the
   right. Stay at normal game speed. Avoid other autopilots and menus.
4. For the first test use the F6F Hellcat at roughly 300 to 400 km/h,
   with steady speed and some throttle left. If you are already at full
   throttle and losing speed, the leader may pull away.
5. Release flight controls near level. Press F8 once with the game focused.
   A high tone confirms activation. A rejected F8 is never queued.
6. F9 stops at any time. Two high tones mark a full 30-second trial.
   A low tone means refusal or early stop. Resume manual control at the
   end of each trial. The game keeps its last throttle setting.

Results
-------
Open run_v6 and look for matching live-*.html, .txt and .csv files. The
HTML replay works offline. Press Play or scrub across the flight. The
light circle is the desired position. Markers are enlarged for visibility.
Gold marks the virtual leader and cyan marks your aircraft. The report
uses the game clock. CSV elapsed_s is wall time since F8. The console
records a refusal in activation-*.txt on exit if F8 could not engage.

The assigned slot is the point the leader passed 250 m of travel earlier.
The time delay is trail_m divided by the starting horizontal speed. At
360 km/h the delay is 2.5 seconds. The steering command anticipates the
curve to allow time for the keyboard controls to bank. Throttle follows
a changing speed command based on how far ahead or behind you are.

slot_error_m       3D distance to the assigned position, including altitude
separation_m       Horizontal distance to the leader itself
along_error_m      Positive when ahead of the assigned position
lateral_error_m    Positive when right of the path
leader_time_s      Game time in seconds since F8
target_kmh         Requested follower speed, also stored as commanded_kmh
leader_kmh         Fixed horizontal speed of the simulated leader

The report includes a fraction within 25 m after five game seconds as a
comparison metric. It is not a pass condition. Preview reports your own
manual track. Results from the built-in test and EXAMPLE.html are synthetic.

Settings
--------
Edit leader.json and restart to change the route. Use "left", "right" or
"straight" for turn and 100 through 500 for trail_m. Example

{"turn":"left","trail_m":250}

The existing speed.json format still applies. Defaults are 250-750 km/h
at F8 and 200-800 km/h during the test. F8 needs the foreground game,
fresh continuous data, neutral controls, bank within 10 degrees and pitch
within 8 degrees. There is no altitude cutoff. Windows 10 x64 with 64-bit
Python 3.10+ is the intended environment.

Control and stopping
--------------------
Use W nose down, S nose up, A left, D right, Shift throttle up, Ctrl down.
Verify your game bindings before live use. F9 is the dedicated stop key.
Holding a key already pressed by Wingman may not signal manual override.
The live session stops on manual override, focus loss, excessive attitude,
steering error above 15 degrees, missing input response or stale data.
Focus checks and Windows key delivery are separate. Stop with F9 before
opening a chat, menu or another window. Do not force-close with keys held.
Tap and release a stuck key manually if interrupted.

This experiment uses the keyboard controller from v0.4.5. It has no
terrain, stall, traffic or obstacle awareness. It does not load PPO or
track another player. No internet connection is required.

WINGMAN 0.8  /  SIMPLEPLANES 2  /  RANDOMIZED VIRTUAL LEADER

First test
----------
Extract Wingman-v08 into Wingman-3080 beside Wingman-v07. Keep your shared
.venv and installed v0.3 Probe. Close other receivers on UDP port 5563.
This release uses the Python standard library on 64-bit Windows with
64-bit Python 3.10 or later. No plugin changes or new training required.

EXAMPLE.html     Interactive offline example from a simulated flight
SELF_TEST.cmd    Offline tests with a simulated keyboard
START_V8.cmd     Manual preview. You fly and Wingman records suggestions
LIVE_V8.cmd      Automatic keyboard control after confirmation

Use one receiver at a time. For the first live test, use the F6F Hellcat
in a solo free flight at normal game speed. Pick open space for at least
90 seconds of flight. At 400 km/h you travel about 10 km. Allow room on
both sides and below. There is no terrain, stall or collision awareness.

1. Run LIVE_V8.cmd, type LIVE and press Enter.
2. Return to the game. Aim for 350 to 450 km/h with some throttle left.
   Get near level, release the controls and tap F8 once.
3. One high tone confirms capture. Follow the flight in the game.
   F9 stops at any time. Two high tones signal a full 90-second run.
   A low tone means a refusal or early stop. Take over when the test ends.
   The throttle remains at its last setting. Start a new process per run.

What changes in v0.8
--------------------
The virtual leader exists only in Python and appears in the replay. This
is a solo game test. No second plane is spawned. No live player connection
or trained PPO policy is used.

At F8 the virtual leader starts 100 m ahead at your current altitude,
horizontal speed and ground course. The first four game seconds are
straight. The generator then chooses new headings, speeds and altitudes
as the flight progresses. The fifth leg brings the leader back toward
its starting course, altitude and speed. It finishes with a straight leg.
The leader's altitude can vary by up to 24 m from the starting point.
Direction changes are gentler at speeds above 486 km/h. The activation
speed range remains 250 to 750 km/h by default.

The follower only receives time-stamped leader observations. It has no
access to the generator, route seed or future positions. At each update
it finds the spot 100 m back along the leader's observed horizontal path.
This spot is called the slot. Altitude is interpolated at that spot, so
the Hellcat should climb or descend a little later than the leader. The
follower estimates motion from recent samples to account for response
delays. It cannot know the next maneuver in advance. At startup the
straight line between the two initial positions fills in the first 100 m.

Results
-------
Find the newest matching live-*.html, live-*.txt and live-*.csv in run_v8.
Open the HTML offline. Press Play, drag the time slider, or click a chart.
Compare the leader, slot and Hellcat altitude. Choose Speed comparison,
3D slot error, forward, sideways or vertical offset in Flight data.
Follow aircraft shows a close view. Full flight path fits the route.
Symbols are enlarged. A right turn bends down on this overhead view.
Preview reports the manual path and proposed commands. If F8 is refused,
exit with F9 and look for activation-*.txt.

slot_error_m       3D distance from Hellcat to assigned position
separation_m       Direct horizontal distance to virtual leader
along_error_m      Positive when ahead of the slot
lateral_error_m    Positive when right of the path
alt_error          Slot altitude minus Hellcat altitude, in metres
slot_altitude_m    Interpolated altitude at the assigned position
slot_age_s         How long ago the leader occupied the assigned position
slot_vy_mps        Smoothed rate of altitude change at the slot
leader_time_s      Game seconds since F8. elapsed_s uses wall time
leader_kmh         Horizontal leader speed
target_kmh         Speed command for the Hellcat, also commanded_kmh
observed_turn_dps  Turn rate estimated from past and present observations
observed_accel_mps2  Horizontal acceleration estimated from observations

On a turn, direct horizontal distance can be shorter than path distance.
The 25 m statistic measures the share of samples after five game seconds
where the 3D error is at most 25 m. It does not end the run. The throttle
may reach its limit if you start at full power or with unstable speed.

Repeat a route
--------------
The default leader.json chooses a fresh random seed each time you engage.

{"trail_m":100,"seed":null}

To repeat a maneuver sequence, copy Route seed from the TXT summary into
leader.json as a number and restart. For the included example, use

{"trail_m":100,"seed":42}

Use the same starting speed, heading, altitude and position to reproduce
the same map path. Different starting conditions change the route. The
example includes a simulated disturbance to test recovery. Live mode
never injects that disturbance. Set seed back to null for fresh trials.
Allowed trail_m is 100 to 500 m. Keep the new leader.json with this build.

Controls
--------
W nose down, S nose up, A left, D right, Shift more power, Ctrl less.
Verify your bindings before use. F8 requires fresh game data, neutral
controls, game focus, pitch within 8 degrees and bank within 10 degrees.
There is no altitude cutoff. Default active speed limits are 200 to
800 km/h. Edit speed.json and restart to customize the speed range.

Use F9 for takeover. Pressing the same key as the controller cannot
reliably signal takeover. Live control ends on manual override, loss of
focus, excessive attitude, steering error above 15 degrees, stale or
invalid data, or missing or reversed input response. Focus checks and
Windows key events are separate. Stop before opening menus, chat or
another window. Avoid force-closing with a key held. If needed, tap and
release a stuck game key manually. Stay at the controls during tests.

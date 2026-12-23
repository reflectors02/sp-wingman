WINGMAN 0.7   /   SIMPLEPLANES 2   /   VARIABLE SPEED FORMATION TEST

Quick start
-----------
Extract Wingman-v07 beside Wingman-v06 in Wingman-3080. Use the existing
shared .venv and v0.3 Probe. Close other UDP 5563 receivers. No additional
training, game plugin changes or Python packages are needed. This build
uses the F6F game keyboard controller and a scripted virtual leader.

EXAMPLE.html     Simulated replay with an intentional disturbance
SELF_TEST.cmd    Offline tests using a simulated keyboard
START_V7.cmd     Preview only. Fly manually while suggested taps are logged
LIVE_V7.cmd      Keyboard control for one 60-second trial after confirmation

Run only one receiver at a time. For live control type LIVE and press Enter.
Return to a solo flight in SimplePlanes 2. Use normal game speed, clear
space and no other autopilot. Aim for a steady 350 to 450 km/h with some
throttle available in both directions. Near 400 km/h the minute covers
about 6.5 km. Make sure you have room along the route.

Release the controls near level and tap F8 once. One high tone means the
test has started. A refused press is never queued. F9 stops at any time.
Two high tones mark 60 seconds completed. A low tone means refusal or an
early stop. Resume manual control at the end. The throttle stays at its
last setting. The controller will never rearm on its own.

Default route
-------------
The virtual leader is computed by Python. It appears in the replay only.
At F8 the leader starts 150 m ahead, at your current altitude, horizontal
speed and direction of travel. Its path then runs on the game clock.

  0-4 s     Straight
  4-17 s    Turn 8 degrees right
 17-20 s    Straight
 20-40 s    Turn 12 degrees left
 40-44 s    Straight
 44-52 s    Turn 4 degrees right to return to the initial course
 52-60 s    Straight

From 6 to 18 s the leader slows by 12 km/h, holds that lower speed until
28 s, then accelerates back to its starting speed by 40 s. The controller
anticipates scheduled speed changes by up to 4 seconds. Expect some early
throttle taps. The pilot aims for the point 150 m back along the current
path, including during speed changes. The follower turns slightly later.

The default turn sizes are reduced together above 486 km/h at capture,
by the factor (486 / initial horizontal speed in km/h) squared. The dip
is limited near the configured lower speed boundary. If the leader starts
at that minimum, it maintains speed. Throttle already at 100 percent may
prevent the Hellcat from catching up.

Logs and replay
---------------
Open run_v7 and find live-*.html, live-*.txt and live-*.csv. Open the HTML
in a browser and press Play. Follow aircraft zooms in on the pair. Full
flight path shows the entire route. At F8 the initial direction points
right and a right turn curves down. Choose a chart from Flight data to
compare speeds, throttle or position. The map symbols are enlarged.

Gold is the leader and cyan is your aircraft. The white circle is the
assigned position, also called the slot. The dashed speed line is the
controller's requested speed. It can differ from the leader's speed as
the controller anticipates changes or tries to close a gap. The replay
uses game time and the CSV also records wall time since activation.
Preview records manual flight only. If the test never starts, F9 saves
any refusal details in activation-*.txt.

slot_error_m       3D distance to assigned position, including altitude
separation_m       Horizontal distance to the leader, measured directly
along_error_m      Positive when ahead of the assigned position
lateral_error_m    Positive when right of the path
leader_time_s      Game seconds since F8
leader_kmh         Leader's horizontal speed at that instant
target_kmh         Commanded speed for the Hellcat, also commanded_kmh
path_distance_m    Distance flown by the leader since F8
slot_distance_m    Location along that path, negative before the start
leader_phase       Speed phase of the virtual leader

On a bend the direct distance can be slightly shorter than the distance
along the route. The 25 m statistic counts samples within 25 m of the
assigned position after five seconds. It is a comparison metric only.

Settings
--------
Edit leader.json then relaunch. The turn value selects which way to turn
first. Use "right", "left" or "straight". The trail_m range is 100 to
500 m. The speed_drop_kmh range is 0 to 25. Set it to 0 for constant
speed. This example mirrors the default route.

{"turn":"left","trail_m":150,"speed_drop_kmh":12}

The speed.json defaults are 250-750 km/h at F8 and 200-800 km/h during
the test. No altitude cutoff is used. F8 requires fresh continuous game
data, game focus, neutral controls, bank within 10 degrees and pitch
within 8 degrees. This build is for 64-bit Windows and Python 3.10+.

Manual takeover
---------------
W nose down, S nose up, A left, D right, Shift more power, Ctrl less.
Verify your bindings before live control. F9 is the dedicated stop key.
Holding the very key Wingman is pressing cannot reliably signal takeover.
The session stops for manual override, focus loss, excessive attitude,
steering error above 15 degrees, invalid or stale data and missing or
reversed input response. Focus checks and Windows input are separate.
Stop with F9 before opening menus, overlays, chat or another window.
Avoid force-closing with keys held. If interrupted, tap and release any
stuck game key manually.

Only for supervised solo game tests. There is no terrain, traffic,
obstacle or stall awareness. No real player, second plane, PPO model or
external server is used. Synthetic tests do not predict in-game accuracy.

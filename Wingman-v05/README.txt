WINGMAN 0.5   /   SIMPLEPLANES 2   /   ONE WAYPOINT

Setup
-----
Extract Wingman-v05 beside Wingman-v045 in Wingman-3080. Keep the shared
.venv and the existing v0.3 Probe installed. This test uses Python 3.10+
on 64-bit Windows and the standard library. Close other receivers on UDP
5563. Keep the game at normal speed in a solo flight. No GPU training or
additional installs are needed.

The default test
----------------
F8 fixes one point 2,000 m ahead and 180 m to your right in game coordinates.
The point stays there as you fly. Wingman aims to pass within 75 m of it
horizontally while maintaining the altitude and speed captured at F8.
Expect a gentle right bank and a return toward level. At 350 km/h this
takes about 21 seconds. The point appears on the report after the run.
The game itself has no new waypoint marker.

1. Run SELF_TEST.cmd for offline checks. It uses a simulated keyboard.
2. START_V5.cmd previews steering without sending keys. Fly manually.
   If you fly straight through the test you can expect a miss.
3. For automatic steering run LIVE_V5.cmd and type LIVE, then press Enter.
   Return to the game. Choose clear open space ahead and to the right.
   The F6F Hellcat at roughly 300 to 400 km/h is a good first test.
4. Release the controls near level and tap F8 once in the game. One high
   tone confirms activation. A refused F8 is never queued. Watch the game.
5. F9 stops and returns control. A double high tone indicates a successful
   pass. A low tone indicates refusal, timeout, interruption or a miss.
   When the trial ends, resume control. The throttle stays where it was.

The trial ends when you pass the perpendicular line through the waypoint
or after 30 seconds, whichever comes first. No second attempt or U-turn
occurs. Arrival is counted on entry into the horizontal circle, even if
the session ends before the crossing. A pass may end before 30 seconds.
The result also shows the stop reason. Launch a fresh process per trial.

Controls and limits
-------------------
W nose down, S nose up, A left, D right, Shift throttle up, Ctrl down.
Wingman checks the sibling Wingman-Controls/profiles.json and can use its
own SimplePlanes 2 defaults. Verify your game bindings before live mode.
F8 needs fresh continuous Probe data, focus on SimplePlanes 2, centered
controls, bank within 10 degrees and pitch within 8 degrees. speed.json
defaults to 250-750 km/h at capture and 200-800 km/h after F8. There is
no altitude cutoff. End live mode before switching windows or opening a
menu. The controller has no terrain, traffic, obstacle or stall awareness.

Live mode stops on manual override, excessive attitude (32 degrees bank,
17 degrees pitch), over 15 degrees of steering error, lost focus, stale
or invalid data and missing or reversed key responses. Preview continues
to record outside flight limits and suspends suggestions. F9 is the
dedicated stop key. A key already being pressed by Wingman cannot
reliably signal takeover. Windows focus checks and key events are separate.
Do not force-close while a key is down. Tap and release a stuck game key
manually if needed.

Changing the point
------------------
Edit waypoint.json and restart. Positive right_m means right and negative
means left. Set right_m to 0 for straight ahead. Relative example for left

{"mode":"relative","forward_m":2000,"right_m":-180,"radius_m":75}

For an exact game position, take global x and z values from a Probe log
and use world mode. Replace the example coordinates with your own.

{"mode":"world","x":-20078.6,"z":-124454.6,"radius_m":75}

The point must be ahead, outside the circle and within 12 degrees of your
heading on F8. Radius may be 5 to 500 m. Choose a point you can reach in
30 seconds. Smaller circles and high speeds make misses more likely.

Reading results
---------------
run_v5 stores a matching TXT, CSV and offline HTML map after activation.
Open the HTML locally and move its slider to inspect heading and range.
If F8 was refused, exit with F9 and see activation-*.txt. CSV speeds are
in m/s except columns ending in _kmh. Target coordinates and ranges are
horizontal game metres. Positive cross_track_m means right of the line
from F8 to the point. course_deg is the desired ground track, while
steer_heading_deg adjusts for measured drift. Heading error is relative
to that steering command. Closest distance uses the path segments between
packets. Preview results describe the path you flew manually.

This single-player experiment uses the v0.4.5 keyboard controller with
a new steering target. It does not load PPO, follow another plane or
automatically plan routes around scenery. Keep v0.4.5 for straight hold.

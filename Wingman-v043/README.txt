WINGMAN 0.4.3 | F6F GAME PRESET |   SIMPLEPLANES 2   |   SOLO HOLD TEST

F8 now counts 12 continuous telemetry frames even while you maneuver.
On the F8 press, the newest frame must be fresh and the controls centered.
The existing speed, pitch, bank, vertical speed and focus checks still apply.
You can release the controls, allow the game's input smoothing to settle,
then tap F8. A refused F8 will not activate later. Try again with a new press.
If it does not start, press F9. The reason and readings for each failed F8
are saved in run_v4/activation-*.txt, even when no test ever started.

Default preset    400 to 500 km/h, inclusive (111.11 to 138.89 m/s)
Aim for 450 km/h (125 m/s) on the Wingman console. F8 holds the speed
at activation. The receiver uses the magnitude of in-game velocity, which
may differ from the speed indicated on the cockpit gauge. The profile is
selected locally. It does not try to recognize the aircraft.
Only the speed settings and reporting have been adapted. The response
model was estimated on a different game aircraft. Test preview first.

Goal
----
Capture the current altitude, heading and speed in the game. Test short
keyboard corrections for up to 30 seconds. This is an experimental game
controller. It has no terrain, obstacle or stall awareness. Use solo free
flight in clear space. Leave the second machine off. Stay at the controls.

The v0.3 read-only Wingman Probe must already be working. Leave its DLL
installed. Close START_V3.cmd and any other receiver on UDP port 5563.
The optional NethLogger stream and Brick Rigs are outside this test.
Extract Wingman-v043 beside Wingman-v03 under Wingman-3080. The scripts use
the shared .venv with 64-bit Python 3.10+ and the standard library.
No installer, additional training, internet connection or GPU is needed.

Step 1    SELF_TEST.cmd
Runs the controller with a simulated keyboard and three synthetic flights.
This checks logic only. It cannot confirm that the game accepts input.

Step 2    START_V4.cmd    PREVIEW
Open a solo flight in SimplePlanes 2. Use the same craft and key layout as
the first recording. Start the script, return to the game and get nearly
level, preferably around 450 km/h and high above clear terrain. Keep normal
game speed, close menus and disable other autopilots. Release the controls.
Press F8 once with the game focused. A high tone indicates target capture.
Once you hear the high tone, use W/S, A/D, Q/E and Shift/Ctrl normally.
Preview records your flight without pressing keys. Outside live hold limits,
suggestions pause and the CSV preview_limit column explains why. Recording
continues. F9, Esc, menu keys, focus loss and stream faults can end it early. It ends at 30 seconds or on a stop condition. A low tone
indicates a refusal or a stop. Check the console message for details.
F9 stops the session. Exit the preview before opening the live test.

Step 3    LIVE_V4.cmd    OPTIONAL KEYBOARD CONTROL
Only after checking the preview, run LIVE_V4.cmd and type LIVE then Enter.
Return to SimplePlanes 2. A fresh F8 press captures new targets. Wingman can
now send short Windows key taps while it sees the game in the foreground.
The first trial should last just a few seconds. Hold F9 until the low tone
and resume manual control. Check each response in the log before trying
a full 30 seconds. Relaunch the script for each trial. It never auto-arms.

W = nose down       S = nose up        A = bank left     D = bank right
Shift = add power   Ctrl = reduce power
The profile reader checks the sibling Wingman-Controls/profiles.json if
available, with a bundled fallback for the old arrow-key pitch defaults.
Only these confirmed SimplePlanes 2 mappings are enabled for live taps.
Verify the actual bindings in the game before enabling live mode.

Control and stopping
--------------------
* F8 needs about half a second of stable data, neutral controls, speed
  400 to 500 km/h, bank within 10 degrees, pitch within 8 degrees and
  vertical speed within 35 m/s. Aim for less than 5 m/s vertical speed.
* F9 is the dedicated takeover key. The script also monitors focus, Esc,
  game time, other flight keys and expired or invalid telemetry. Pressing
  the very key Wingman currently holds cannot reliably signal takeover.
* SendInput is a Windows desktop function. Each key-down checks the active
  window and its process (SimplePlanes 2.exe). Focus checks and key delivery
  are separate. Do not open another window, an overlay, a chat box or a
  menu during live control. Stop with F9 first. Do not force-close the
  console while a key is down. If interrupted, tap and release any stuck
  game key manually. Use a regular desktop session without elevation.
* In live mode, keyboard taps never intentionally overlap. The script requests release
  on stop. A pause, stale feed (180 ms), missing input response, opposite
  response or excessive deviation stops the run. The altitude, heading and
  speed drift cutoffs are 160 m, 15 degrees and 50 km/h respectively.
  The absolute in-run speed limits are 350 and 550 km/h. Crossing back
  over 400 or 500 after engagement does not automatically stop the run.
* Stopping releases the key. The in-game throttle remains at its new setting.

Results
-------
run_v4 contains a timestamped CSV and TXT summary for each armed trial.
The CSV contains raw telemetry, target minus measured errors, proposed
or attempted keys, and requested tap lengths in milliseconds. Positive
heading error means a turn to the right. A preview cannot establish actual
hold performance. If no files appear, check that the launcher detected F8.
If the console reports the port is busy, close the previous listener.
If activation is refused, check the executable name, focus, speed and
neutral controls. If Windows or the game ignores a tap, stop and inspect
the log. The script never attempts to bypass game input restrictions.

How it works
------------
The controller combines feedback with short, separated key pulses. Initial
pulse estimates use one SP2 log and its observed axis ramps. Pitch and roll
rate response estimates are approximate. Throttle response and heading
gains are provisional. This is a separate test of game controls. It does
not load the v0.2 PPO model or perform formation flight.

CSV speed and speed_error remain in m/s for compatibility. The appended
speed_kmh, target_kmh and speed_error_kmh columns use km/h.
The original v0.4 stays in its own folder. To use its speed settings here,
run the following from the Wingman-v043 folder (preview by default):
  ..\.venv\Scripts\python.exe pilot.py --profile original

For offline replay of a v0.3 CSV from a command prompt in Wingman-v043:
  ..\.venv\Scripts\python.exe check.py "path to flight.csv"
The replay follows the recorded path even if the suggested taps differ.

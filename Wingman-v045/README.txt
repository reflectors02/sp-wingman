WINGMAN 0.4.5 | F6F GAME PRESET |   SIMPLEPLANES 2   |   SOLO HOLD TEST

Choose one launcher
-------------------
START_V4.cmd      Preview straight hold. Wingman sends no keys.
LIVE_V4.cmd       Hold the heading captured by F8.
TURN_RIGHT.cmd    Aim 8 degrees right of the F8 heading and hold it.
TURN_LEFT.cmd     Aim 8 degrees left of the F8 heading and hold it.
SELF_TEST.cmd     Run the offline checks with a simulated keyboard.

For any live test, type LIVE in the console. Return to your solo game,
release the controls and press F8. F9 stops. Each turn is a single
heading change. From 272.6 degrees, right targets 280.6 and left targets
264.6. Look for a bank and then a return to wings level as you approach
the new heading. There is no automatic return to your starting heading.
The 15-degree heading limit is measured from the selected target.
To preview a turn with no key output, open a command prompt here and run
  ..\.venv\Scripts\python.exe pilot.py --turn right
Replace right with left for the other direction.

The F6F preset uses vertical speed and altitude error to choose W or S.
It requests 45 to 100 ms pitch taps, at least 520 ms apart. Tuning is
based on one game log. Speed can drift if the throttle is already at 100%.

Quick start
-----------
F8 captures your current altitude, heading and speed. There is no minimum
altitude and no maximum altitude. Climbing, descending or drifting more
than 160 m from the target no longer blocks activation, ends live mode
or pauses preview suggestions. Altitude hold still corrects toward the
captured value. There is no terrain awareness.

The default F8 range is 250 to 750 km/h, inclusive. Any speed in that
range works for the speed check. After F8 the allowed range is 200 to
800 km/h. There is no separate speed drift cutoff in this preset.
To change these limits, edit speed.json and restart the launcher.
The extra margin expands the range on both ends after activation.
These settings apply only to the game controller.

F8 requires 12 continuous frames, a fresh packet, game focus and
centered controls. Release flight keys, let the input indicators settle
and tap F8. A refused press is never queued. F9 stops the session.
Failed attempts are saved to run_v4/activation-*.txt on exit.
Use the console speed from the game velocity vector. This may differ
from an indicated cockpit speed. The controller remains experimental.

Goal
----
Capture the current altitude, heading and speed in the game. Test short
keyboard corrections for up to 30 seconds. This is an experimental game
controller. It has no terrain, obstacle or stall awareness. Use solo free
flight in clear space. Leave the second machine off. Stay at the controls.

The v0.3 read-only Wingman Probe must already be working. Leave its DLL
installed. Close START_V3.cmd and any other receiver on UDP port 5563.
The optional NethLogger stream and Brick Rigs are outside this test.
Extract Wingman-v045 beside Wingman-v03 under Wingman-3080. The scripts use
the shared .venv with 64-bit Python 3.10+ and the standard library.
No installer, additional training, internet connection or GPU is needed.

Step 1    SELF_TEST.cmd
Runs the controller with a simulated keyboard and five synthetic flights.
This checks logic only. It cannot confirm that the game accepts input.

Step 2    START_V4.cmd    PREVIEW
Open a solo flight in SimplePlanes 2. Use the same craft and key layout as
the first recording. Start the script, return to the game and get
roughly level at a comfortable speed with room to maneuver. Keep normal
game speed, close menus and disable other autopilots. Release the controls.
Press F8 once with the game focused. A high tone indicates target capture.
Once you hear the high tone, use W/S, A/D, Q/E and Shift/Ctrl normally.
Preview records your flight without pressing keys. Outside live hold limits,
suggestions pause and the CSV preview_limit column explains why. Recording
continues for up to 30 seconds. F9, Esc, menu keys, focus loss and stream
faults can end it early. A low tone indicates a refusal or a stop. Check the console message for details.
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
  within the configured range, bank within 10 degrees and pitch within
  8 degrees. The attitude limits concern orientation, not elevation.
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
  response or excessive deviation stops the run. Heading drift beyond 15 degrees, bank
  beyond 32 degrees or pitch beyond 17 degrees ends live control.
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
pulse estimates use SP2 logs and their observed axis ramps. The roll
response estimate is approximate. Throttle response and heading
gains are provisional. This is a separate test of game controls. It does
not load the v0.2 PPO model or perform formation flight.

CSV speed and speed_error remain in m/s for compatibility. The appended
speed_kmh, target_kmh and speed_error_kmh columns use km/h.
The optional original jet preset uses its own speed limits. To select it,
run the following from the Wingman-v045 folder (preview by default):
  ..\.venv\Scripts\python.exe pilot.py --profile original

For offline replay of a v0.3 CSV from a command prompt in Wingman-v045:
  ..\.venv\Scripts\python.exe check.py "path to flight.csv"
The replay follows the recorded path even if the suggested taps differ.

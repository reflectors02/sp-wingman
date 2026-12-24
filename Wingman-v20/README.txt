WINGMAN 2.0   /   SIMPLEPLANES 2   /   WINDOWS F6F HELLCAT

UPGRADE FROM 1.9

1. End the old controller with F9. Extract Wingman-v20 beside Wingman-v19
   inside Desktop\Wingman-3080. Leave the shared .venv in place.
   Use the same Windows plugins. Nothing changes on the Mac.
2. Join the private multiplayer game on both computers. On Windows run
   LIVE_V20.cmd. Keep its console open. Use the printed local URL if the
   panel does not open. Closing the browser tab leaves Wingman running.
3. Find the Mac in Aircraft and click Follow. Windows is marked Local.
   If names look alike, move just the Mac and watch which speed changes.
   Return to the Windows game. Fly the Windows plane yourself until
   airborne, then release the controls for 1.5 seconds.
4. To end Wingman, press F9 or click Stop AI. To pause, press F8.

START_V20.cmd previews the same flight without pressing any keys.
SELF_TEST.cmd runs local simulations with a fake keyboard. No training,
new Python packages or plugin reinstall are needed for the upgrade.

WHEN THE GAME AUTOPILOT IS ON

Wingman cannot read an autopilot switch. It checks the game's response
to its own inputs. Three consecutive unanswered commands on one axis
release all Wingman keys, save that flight segment and put the panel in
Standby. Wingman sends no test presses while waiting. The selected leader
stays locked while the same aircraft are available.

Switch off the game autopilot. With the Windows game focused and the
controls centered, use W, S, A or D until the game responds, then let go.
Wingman can resume automatically once it sees matching movement and
1.5 seconds hands off. Alternatively press F8 in the Windows game or
click Resume and return to the game. A fresh flight check runs first.
If the plane cannot respond, take over or respawn. No relaunch is needed.

For a deliberate break, use F8 or Pause before enabling game autopilot.
That pause stays in effect until F8 or Resume. An unconfirmed menu key
like Enter can also pause the controller. Always pause before chat.

WHEN A FLIGHT CHANGES

- Ordinary manual override releases the keys. Return focus to the Windows
  game and let go for 1.5 seconds to rejoin. Windows keyboard polling can
  miss a physical press on the exact key Wingman is already holding.
  Press F8 for uninterrupted control. Game throttle stays where it was.
- A confirmed game pause releases all keys. Resume the same game to rejoin
  automatically. A separate F8 pause still needs F8 or Resume.
- If the leader feed drops, Wingman tries to hold the last Windows heading,
  altitude and speed using fresh local data. If local data also drops,
  it releases its keys. Stable data for the same planes enables automatic
  rejoin. No F3 is required.
- If the aircraft identity changes, verify the new number and click Follow
  again. The program stays open. It never chooses the nearest stranger.
  Change leader clears the previous selection. During a link outage the
  saved hold targets remain active until you pick the replacement.
- Under 40 m from a tracked plane, an unexpected input direction or a late
  key release, Wingman gives you control. Restore separation and check
  your controls. Use F8 or Resume when ready. Starting control needs at
  least 45 m from every tracked plane. A new plane may take time to appear.
- Known game interruptions end control or the current log segment only.
  Windows closing the process, missing startup files or a system failure
  can still stop the application. Use only one Wingman instance at a time.

FLYING

F4   Toggle Classic and Sport. Classic is the default.
F5   Left wing, initially 100 m
F6   Trail, initially 200 m and selected at launch
F7   Right wing, initially 100 m
F8   Pause or resume Wingman
F9   Stop Wingman, release keys and finish logging

The game can receive the same function keys. Use the panel if they
conflict. The Windows key profile is W nose down, S nose up, A left,
D right, Shift more throttle and Ctrl less. Avoid conflicting shortcuts
such as Ctrl+W in the game. Input goes to the foreground Windows game.
There is no automatic takeoff, landing, terrain or collision avoidance.
The plugins infer flight from movement and height changes. Taxiing on a
slope or joining while already moving can look airborne. Stay ready to
take over. Sharp turns and deep dives can exceed the available response.

Formation controls now time pitch, roll and throttle independently.
A long bank no longer forces the throttle to wait behind every pitch
correction. Each input has its own deadline and feedback check. The
existing adaptive height tracking and power assistance remain active.
Solo flight and connection hold still send one key at a time.

Sport estimates how far the aircraft will keep turning while it levels
out. It uses measured roll response, eases sideways corrections as the
slot approaches and plans to slow down earlier on rejoin. If a turn
carries the wingman across the leader's path, it aims to drop back before
crossing again. It cannot predict the player's next keypress.

Use the panel for 60 to 300 m spacing in 10 m steps. Left and Right share
one setting. Trail remembers a separate distance along the recorded path.
The map looks forward along the leader's course. Gold is the leader,
turquoise is Windows and the dashed circle marks the requested position.
Horizontal gap is plane to plane. Slot error includes height. Slot height
is Windows above or below its assigned altitude, which in Trail is the
altitude at that point along the recorded path.

FIRST TEST AND LOGS

Choose Sport and Left at 100 m to compare with the preceding test. Let the
planes settle, fly straight, circle, then level the wings and fly straight
again. Watch for side-to-side swings, loss of height or a long delay in
power changes. Use wider spacing for abrupt reversals. Only offline tests
have been run on this build.

Each completed flight segment goes into run_v20. The TXT summary gives
the reason, slot errors and input counts. The main CSV records paired
samples. Keys starting on the same frame appear together, for example
KeyD+KeyS+Shift. Requested durations follow the same order. The inputs
CSV records each command separately with response timing and result.
Hold and link-hold files contain other phases when present. Open the
HTML replay locally for segments with paired tracking. If several segments
were saved, keep the files with matching timestamps for each.

SETUP AND TROUBLESHOOTING

For existing 1.7 or later roster users, skip setup. Otherwise the Windows
roster mode requires the existing BepInEx and Wingman Probe 0.3 plugin.
Close the Windows game, run SETUP_ROSTER.cmd, and select the game folder,
usually C:\Program Files (x86)\Steam\steamapps\common\SimplePlanes 2.
Check the destination before confirming. The installer builds
WingmanRoster.cs against the local game and BepInEx using the Windows
.NET Framework compiler. It adds BepInEx\plugins\WingmanRoster\WingmanRoster.dll
and leaves Probe, Pair and Direct untouched. Close the game and move that
DLL out of BepInEx to remove the roster plugin.

If waiting for data, check BepInEx\LogOutput.log for Wingman Roster on
loopback UDP 5571 and Wingman Probe on UDP 5563. Stop older controllers.
Roster IDs identify aircraft within one Windows game. The plugin cannot
identify the remote operating system.

PAIR_V20.cmd retains the old live two-player option using Wingman Direct
if present, otherwise Probe and Pair. Only use it with two aircraft.
If ID CHECK appears, move Windows controls normally while the leader
flies steadily. Two distinct matching input directions can confirm the
local plane. An explicit conflicting identity blocks control.

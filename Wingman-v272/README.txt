WINGMAN 2.7.2   /   SIMPLEPLANES 2   /   WINDOWS F6F HELLCAT

FROM 2.4 THROUGH 2.7.1   /   WINDOWS ONLY

1. Press F9 to stop the old controller. Extract Wingman-v272 beside
   your old version under Desktop\Wingman-3080. Keep your shared .venv.
2. If Roster 2.4 already works, leave the plugin and game running.
   For an older plugin only, close the game and run SETUP_ROSTER.cmd
   once. Confirm the Windows game folder, then choose Y to upgrade.
3. Join the same multiplayer session as the Mac. Run LIVE_V272.cmd.
   Either plane can spawn first. No Mac changes.
4. Match the Windows row to the PC gauges. Click Follow on the Mac
   row, refocus the Windows game and let go of the flight keys.
   Sport starts automatically in Trail 200 m. To repeat the last
   recorded flight, set Trail to 150 m on the panel.
   F8 pauses or resumes. F9 stops the program and releases keys.

F4 switches between Sport and Classic. Both roster launchers start in
Sport. The legacy Pair launcher starts in Classic. No new packages,
plugin build or training are needed with a working Roster 2.4 setup.
START_V272.cmd runs a preview only. For live control use LIVE_V272.cmd.
To go back, press F9 and run LIVE_V271.cmd from your 2.7.1 folder.

FINISHING A TIGHT TURN IN 2.7.2

After a sustained steep turn in Sport, the Mac can straighten out while
Windows still needs to turn. Wingman now checks its direction of travel
against the course at its assigned position. It can briefly ease off W
and keep pulling with S while the PC is still banked into that turn.
It accounts for rotation that continues after S is released. It stops
adding pull as the course lines up, the bank unwinds or the Mac reverses.
The remaining course angle excludes corrections for sideways spacing.

Watch for Finishing turn on the panel. The CSV shows slot_course_error_deg
(positive to the right), completion_guard_fraction for easing off W and
completion_pull_fraction for extra S support. Both fractions range from
0 to 1 and describe the plan. See the inputs CSV for actual presses.
A pause, manual takeover, interrupted feed, changed position or mode
clears the remembered turn. No new switches or key bindings are needed.

TIGHT TURNS IN 2.7.1

When the Mac rolls through the top of a climbing turn into a descent,
the Windows plane can bank steeply yet barely change course. Sport now
keeps pulling with S if the plane is banked into the turn and the path
is still curving away. The extra pull eases as the plane catches up,
the turn reverses, or the plane risks climbing too high above its slot.
The panel shows Tight turn while this assistance is active. In the CSV,
tight_turn_pull_fraction records how much the controller asked for,
from 0 to 1. Use the inputs CSV to see what it actually pressed.

SPORT FEATURES FROM 2.7

Trail can now start rolling back toward level before the PC reaches
the end of a turn. It compares the direction of travel on Windows
with the latest observed Mac course and the bend still in the recorded
path. It estimates how quickly the aircraft can level its wings from
the response to roll inputs. The panel shows Early rollout while this
anticipation is active. Left and Right keep their live course tracking.
All three positions can sustain a corrective roll with fresh feedback.

During a descent, Windows can gain horizontal speed quickly just by
leveling off. While still below the commanded horizontal speed, Sport
uses a shorter forecast and accounts for a rising speed target. The
panel shows Dive power during this adjustment. Normal braking returns
as the speed difference closes or the target slows. Climb assistance
and altitude control use the same settings as 2.6.

First test in the game
Use the F6F in Sport, Trail 150 m. Once settled, make a tight turn
on the Mac and straighten out quickly. Hold a steady course for recovery,
then repeat in the other direction. Check spacing and altitude on exit.
For comparison, keep the CSV, inputs CSV and TXT from run_v272.
The change was tested offline. A stronger pull can temporarily carry
Windows higher than the assigned position during a steep turn.

IDENTIFYING THE TWO PLANES

The old solo Probe could remain attached to the first aircraft to spawn.
This version gets the aircraft number, motion, attitude and controls from
the same game object in the same update. It ignores the solo feed.

When the game explicitly identifies one local player, the panel marks
that row Windows. If the marker is absent, fly normally on the PC.
Wingman looks for two distinct flight key presses whose directions
match the response of one aircraft. A first spawn, a display name or
a name containing LocalPlayer never establishes ownership by itself.

If already flying hands off, compare speed, altitude and heading with
the Windows game. Click This is Windows on the matching row. Do this
only if you can distinguish it. The panel will show how the plane was
identified. You can also choose the Mac with Follow before detection
finishes. The Windows aircraft cannot be its own leader. If the gauges
look wrong, click Reset aircraft to release the controls and clear
both choices. Change leader lets you choose a different Mac aircraft.
Aircraft numbers can change after a respawn or game restart.

In this mode the read-only plugin sends flight data to the controller
on this PC over loopback UDP. During identification it includes input
axes for visible candidates. Once identified, only the Windows row needs
these extra fields. Other aircraft continue to supply position and speed.
No flight keys are generated by the identification process.

Before the first confirmed input, Wingman sends only one flight command
at a time. Three unanswered commands put it in standby. Compare the
Windows row with your gauges before retrying. During flight, F8 gives
you manual control and F9 stops the application.

KEYBOARD INPUTS

In the keyboard roster mode, ID OK means that the selected aircraft and
Windows have been matched. If flight control is still waiting, look below
the map. The panel shows the pitch, roll and yaw inputs reported by the
game. These percentages describe input, not the plane's attitude.
The status also reports a held key or missing Windows game focus.

Keep the Windows game in front and release the flight keys. Leave the
game autopilot off. For a steady pitch reading above 12% and up to 35%
in either direction, look for "checking steady pitch". Wingman needs
four seconds of fresh data with no more than half a percentage point of
variation. Roll and yaw must stay within 5% of zero. Once the center is
learned, the normal 1.5 s hands-off countdown starts. Losing focus or
touching the flight keys during the check restarts the four seconds.

For example, a steady +28.92% pitch input can become the resting value.
Only readings within one percentage point of that value and within
the 35% limit get this treatment. Real zero still works. Ordinary
offsets of 5% to 12% still use a two-second check on all three axes.
The learned center is specific to this flight segment. Wingman sends
no test keys. It checks each actual pitch command for a change from
the reading at the start of the tap. Raw game inputs stay in the CSV.

Use this mode for keyboard flight. A steady joystick or game autopilot
input can look like a resting offset. F8 pauses for manual flight. If
the readout does not match your Windows plane, use F8 and check the local
aircraft in the panel before resuming.

If activation still waits, compare the displayed Windows aircraft number,
speed and altitude with your plane. Check the game bindings for the named
axis and any connected controller. F9 saves the last blocked input to
run_v272 in the activation TXT even if no taps were sent.

SPEED MATCHING AND RECONNECTS

Sport starts matching speed earlier on final approach. It estimates
how much distance Windows needs to slow down or regain speed using
its current throttle and closing speed. You may reach the slot a few
seconds later but should see less overshoot. Watch for Slowing early
and Restoring power in the panel. Large speed changes can still leave
the wingman behind.

In roster mode, brief interruptions can clear without resetting the
approach. After a longer hold, Left and Right can resume FINAL if the
same leader returns, the gap in game time is at most six seconds and
the aircraft are still aligned on the requested side. A likely crossing,
changed slot or different leader requires a fresh approach.

SPORT MOTION MATCHING

Sport uses the bend and vertical speed of the selected position in
the formation. Left and Right use live Mac motion. Trail follows the
recorded path and looks ahead to the next bend or change of slope.
Two aircraft in different positions can need different bank and speed
to turn together. The PC only needs the Mac's observed movement.

Sport no longer sets a fixed maximum bank, turn rate, rate of climb or
rate of descent for formation tracking. The requested bank depends on
horizontal speed, turn rate, remaining heading error and the lift needed
for a pullout. Wingman can pull with S while rolling. It favors upright
turns and cannot reproduce an inverted roll or loop. It also compares
horizontal speeds for throttle so that diving can add vertical speed
without automatically asking for less power.

The PC estimates the effect of W and S separately from the response in
the game. Longer pitch and roll presses require feedback. Each new
matched frame can extend the current press until the planned end.
Wingman can release early on reversal. Without fresh confirmation,
the key expires within 180 ms of its last renewal.

The panel shows current and target bank and vertical speed. Pullout
means that estimated recovery room above sea level has reduced the
descent request. The calculation uses current sink, speed, bank and
estimated pitch response. It cannot see terrain or predict a sudden
reversal. Allow room in the game for manual recovery with F8.

On the outside of a hard turn, Sport can temporarily let Windows fall
up to 155 m behind the selected side position before adding catch-up
speed. The panel shows the current allowance. The original slot stays
on the map and all error measurements still use it. The allowance fades
automatically, with no hotkey needed. Trail keeps its recorded path.
Sport changes its target speed gradually as the planes turn back onto
the same course. These changes do not affect Classic or link hold.

Expect some extra height above the leader during steep turns. Even at
full response, a reversal can outrun the wingman. This build was tested
offline. In-game results depend on the plane and multiplayer updates.
For comparison, try a hard climbing turn and a dive with room to recover.
Keep the matching main CSV, inputs CSV and TXT summary from run_v272.

CLOSE PASSES

Flying within 40 m of the Mac or anyone else no longer puts Wingman
in standby. It stays on the selected leader, including during turns,
game pause recovery and automatic rejoin. Distance still appears in the
log. If two aircraft have indistinguishable motion, roster mode waits
for the Windows match to become clear before sending more formation
commands. An actual change of aircraft identity needs verification.

The initial 45 m spacing check only applies when starting a new flight
segment. It does not block an in-flight rejoin. The formation spacing
setting still ranges from 60 to 300 m. This is not collision avoidance.
Press F8 to take over at any time.

Use START_V272.cmd to preview without pressing keys. SELF_TEST.cmd runs
simulations and setup tests using fake inputs and disposable folders.
No new Python packages or training are needed. Only use the controller
in sessions where the host permits it.

PUBLIC SERVER TRACKING

The Roster 2.4 plugin reports each valid aircraft separately. A player
who is still loading no longer blocks the whole aircraft list. A plane
with position but no speed still counts in the distance readout.
It shows Waiting until its velocity is available. Missing positions cannot
be checked. The panel displays how many entries are unavailable or have
position only. These counts may include duplicate network objects.
The roster supports up to 128 linked aircraft.

If the selected aircraft disappears from a report, Wingman releases
the keys. Silence still triggers key release after 180 ms. Wingman
allows up to 520 ms from the last good pair to confirm two fresh,
advancing reports for the same aircraft. It checks both planes' motion
and timing before continuing the route. No keys are sent during verification. Repeated positions
of a moving leader do not count as new movement.

Longer gaps switch to the local hold described below. An aircraft ID can
survive a short link outage if both original game objects still exist.
A new ID, new Windows session or conflicting match needs verification.
The controller never substitutes another plane based on its name.
If the panel shows Older roster, repeat step 2. The updated plugin
also answers requests from older controllers using the earlier format.

IF THE PLANE DOES NOT RESPOND

Wingman cannot read an autopilot switch. It checks the game's response
to its own inputs. After activation, three consecutive misses on one axis
release all Wingman keys, save that flight segment and put the panel in
Standby. Wingman sends no test presses while waiting. The selected leader
stays locked while the same aircraft are available.

Check the Windows row and switch off any game autopilot. With the game focused and the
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
- An unexpected input direction or late key release gives you control.
  Check your controls and use F8 or Resume when ready.
- Known game interruptions end control or the current log segment only.
  Windows closing the process, missing startup files or a system failure
  can still stop the application. Use only one Wingman instance at a time.

FLYING

F4   Toggle Sport and Classic. Roster mode starts in Sport.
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
Wingman infers flight from movement and height changes. Taxiing on a
slope or joining while already moving can look airborne. Stay ready to
take over. Sharp turns and deep dives can exceed the available response.

Formation controls time pitch, roll and throttle independently.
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

PUBLIC SERVER TEST AND LOGS

Watch the Aircraft panel while players come and go. Check whether the leader
number stays locked. Brief gaps recovered counts short interruptions
that preserved the route. Signal holds counts longer interruptions or
failed continuity checks, excluding normal game pauses. The TXT summary
records the roster protocol, partial lists, brief gaps and reasons for
holds. Keep it together with any link-hold CSV if the connection drops.
The summary includes time spent in completed holds and how often the
side approach was kept. In the link-hold CSV, CHECKING marks short
interruptions, VERIFYING marks checks of the local feed and HOLD marks
local flight control. These rows include bank, pitch and game inputs
when the Windows aircraft is reporting. Silence leaves a gap in the log.

Each completed flight segment goes into run_v272. The TXT summary gives
the reason, slot errors and input counts. The main CSV records paired
samples. Keys starting on the same frame appear together, for example
KeyD+KeyS+Shift. Requested durations follow the same order. The inputs
CSV records each command separately with response timing and result.
Hold and link-hold files contain other phases when present. Open the
HTML replay locally for segments with paired tracking. If several segments
were saved, keep the files with matching timestamps for each.

For Sport, compare raw_vy_mps with requested_vy_mps to see how much
pullout_adjustment_mps was added. Compare requested_game_bank_deg with
bank, and requested_vy_mps with vy. The up_response_mps2 and
down_response_mps2 columns estimate how each pitch key affects speed
vertically. horizontal_error_mps compares target and horizontal speed.
The older speed_error column still compares against total speed.
The inputs CSV includes held_ms and release_reason for monitored presses.
Interrupted presses may have no recorded duration.

For the 2.7 changes, rollout_delta_dps is the signed change to the
turn rate request (positive right). rollout_time_s and rollout_gain_dps
are estimated time to level and full-input response. A zero time means
no forecast was calculated. roll_extension_ms is extra planned key time.
horizontal_accel_mps2 and target_accel_mps2 describe changes in measured
and commanded horizontal speed. dive_power_adjustment_mps is the added
speed demand relative to the older forecast. It can soften a power cut
without a Shift press. For actual key events use the inputs CSV.

In the main CSV, turn_focus_fraction marks support for a banked turn.
The field includes turn completion and turns in a descent. dive_push_fraction records added W duration on pitch decisions.
mac_vy_mps is measured Mac vertical speed, including in Trail where the
slot can have a different rate. capture_correction_kmh measures the Sport target change
before speed smoothing. Positive means a lower target, negative means a
higher target. The unity_s column records the reported Unity clock when
available. The main CSV also includes local_turn_dps (positive to the right),
turn_lead_dps (early steering correction), turn_trail_m (allowed lag),
turn_guard_fraction and turn_pull_fraction (from zero to one). The last
two values describe the pitch calculation. The tap and requested_ms
columns show which commands actually started. A pending key or manual
control can prevent a new command.

SETUP AND TROUBLESHOOTING

Only for a first install or an older roster, install BepInEx and Roster 2.4.
Close the Windows game, run SETUP_ROSTER.cmd, and select the game folder,
usually C:\Program Files (x86)\Steam\steamapps\common\SimplePlanes 2.
Check the destination before confirming. The installer builds
WingmanRoster.cs against the local game and BepInEx using the Windows
.NET Framework compiler. It adds BepInEx\plugins\WingmanRoster\WingmanRoster.dll
and leaves Probe, Pair and Direct untouched. If the build fails, setup
leaves your existing DLL in place. To restore the previous DLL, close
the game, run SETUP_ROSTER.cmd again and choose R. For first installs
without a backup, move that DLL out of BepInEx to remove the plugin.

If waiting for data, check BepInEx\LogOutput.log for Wingman Roster on
loopback UDP 5571 (2.4). Stop older controllers.
Roster IDs identify aircraft within one Windows game. The plugin cannot
identify the remote operating system.

PAIR_V272.cmd retains the old live two-player option using Wingman Direct
if present, otherwise Probe and Pair. Only use it with two aircraft.
If ID CHECK appears, move Windows controls normally while the leader
flies steadily. Two distinct matching input directions can confirm the
local plane. An explicit conflicting identity blocks control.

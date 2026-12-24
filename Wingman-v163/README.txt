WINGMAN 1.6.3   /   SIMPLEPLANES 2   /   FORMATION CONTROL

QUICK START
Extract Wingman-v163 beside Wingman-v162 on Windows. Keep the shared
.venv and your installed plugins. No new installation is required. Close older Wingman scripts.
In a private two-player lobby spawn both planes. Run LIVE_V163.cmd.
The local panel opens in your default Windows browser. Pick a position
and spacing, return to the Windows game and fly. No arming key.
Leave the Mac parked until you are ready to fly it.

Let go of the Windows controls. After flight is detected and the
controls have been quiet for 1.5 seconds, Wingman takes over. If the
Mac is still parked, Windows holds its current course, height and speed.
When the Mac flies, Wingman joins the selected formation. No
minimum or maximum airspeed, level flight or matching headings required.

CLIMB POWER IN 1.6.3
In both Classic and Sport, Wingman keeps power available when it is
well below the assigned position and needs to climb. If throttle is
low it can tap Shift even when it is ahead of the requested speed.
It compares horizontal speed with the requested pace when deciding
whether to protect power. The extra power fades as the climb catches
up or the height gap closes. Large speed overruns can still cause cuts.
The temporary passing offset alone does not trigger the extra power.

The panel shows Recovering height during substantial climb assistance.
The CSV field climb_power_floor records the latest desired minimum
throttle fraction, from 0 to 0.92. Actual throttle changes gradually
with each key press. Blank entries indicate manual flight or hold.
Tested offline. The plane can move ahead of its slot during recovery.
Keep F8 available to pause control, or use F9 to end the session.

GAME PAUSE IN 1.6.2
Pause SimplePlanes 2 normally. When the Windows game reports a pause,
Wingman releases its keys and waits indefinitely. The panel shows
Game paused. Resume the same flight, focus the game and let go of
the controls. Wingman checks the aircraft and fresh motion, rebuilds
the trail and rejoins automatically after at least 1.5 seconds hands off.
Formation, spacing and flight response stay selected.

F8 and the panel Pause button pause Wingman separately. If you used
one of those, press F8 or click Resume to re-enable automatic control.
If a menu key freezes the stream without confirming a game pause,
Wingman waits for live data and keeps manual pause on. Press F8 once
you are back in flight. F9 and Stop AI still end the session.

CLIMB RECOVERY IN 1.6.1
Classic and Sport now check how quickly the Windows plane is actually
climbing toward its assigned position. During a climb shortfall below
the slot, Wingman can press S for up to 180 ms and repeat sooner. The
extra input fades as the climb catches up. No mode change is needed.
A large height deficit allows a higher climb request in steady flight.
Wingman delays predicted throttle cuts during recovery unless it is
already going too fast for the speed target. It can still slow down
while closing on the leader. The CSV field climb_assist ranges from
0 (normal) to 1 (full additional pitch authority).
Solo hold, manual takeover and the Sport dive settings are unchanged.
Only tested offline. Start with room to recover and keep F9 handy.

SPORT MODE
Choose Sport in the panel or press F4 in the game. Classic is still
the default. Start with Trail at 150 to 200 m. For a first test, start
high over open water and leave plenty of room for the pullout.

Sport responds to dives with stronger W presses, up to 135 ms. It can
request up to 55 m/s down and 32 m/s up, depending on game speed.
The additional descent rate tapers near game sea level. This does not
add an altitude check for engaging Wingman. There is no terrain data.
Sport uses stronger S presses for pullouts, up to 180 ms, including
when the wings are level. The game may respond more slowly.

In Trail, the Mac has already flown the next part of the route. Wingman
looks ahead by up to roughly 1.35 seconds along the recorded path to
respond to the start and end of a dive. Left and Right follow current
vertical motion. The 85 m passing offset is unchanged. Fast reversals
can still break formation. Keep F8 (pause) and F9 (stop) handy.

The CSV includes slot_vy_mps (current vertical motion), preview_vy_mps
(the path ahead) and requested_vy_mps (the latest controller request).
Negative values indicate descent. See vy for actual Windows motion.
Only tested offline. Input checks and the 40 m stop remain active.

FLIGHT RESPONSE
Press F4 in the Windows game or choose Sport in the panel. Press F4
again for Classic. Each launch starts in Classic.
Two rising notes signal Sport. Two falling notes signal Classic.
This affects follow and join. Solo hold and manual flight are unchanged.

Sport uses the turn rate of the moving formation slot, allows up to
60 degrees of requested bank and adjusts roll more frequently. Actual
bank can overshoot. In Trail it uses recorded bends to begin rolling
before reaching them. In Left or Right it estimates the leader's change
of course from successive game updates. It cannot see future inputs.

Try 200 m Trail first. For simultaneous turns try 150 m or wider on
a wing. Start gently. Tight turns and sudden reversals can still break
formation or trigger the 40 m stop, especially on the inside. Sport
has been tested in a simplified offline simulator. It has no collision
avoidance. Stay ready to take over. Use F8 to pause or F9 to stop.
The CSV and HTML replay show which response was active.

POSITION AND SPACING
Each launch starts in Trail at 200 m. In the Windows game press
  F5  Left     Fly beside the Mac, on its left wing
  F6  Trail    Follow the Mac along its recorded path
  F7  Right    Fly beside the Mac, on its right wing
  F8  Pause or resume
  F9  Stop, release Wingman's keys and save the run
The game can also receive these function keys. If you have a conflicting
game binding, use the panel buttons instead.

Left and right start at 100 m and share the same spacing. Trail has
its own spacing. Adjust either from 60 to 300 m in 10 m steps. The
settings last for this run. A change takes effect on selection or when
you release the slider. Return focus to the game to let the AI fly.

The view looks forward along the Mac's horizontal direction of travel.
Gold shows the Mac, turquoise shows Windows and a dashed circle marks
your requested position. Until data arrives the diagram is a preview.
Horizontal gap measures plane to plane. Slot error includes altitude.
Left and right target the leader's altitude with zero fore/aft offset.
Trail spacing measures distance along the leader's path. A turn can
make the straight-line gap shorter than the trail distance.

Try a 100 m wing position on a smooth flight first. To change sides,
Wingman aims to drop back, cross behind the Mac and move forward again.
Allow time for the maneuver. At 60 m there is only 20 m of margin above
the 40 m stop. Sharp turns, lag or large speed changes can cause a close
pass. There is no collision avoidance. Keep F9 available at all times.

PANEL
The panel runs only on Windows at the loopback address printed in the
console. Keep the console open. Reopen its URL if you close the tab.
Closing a tab does not stop the controller. Use F9 or Stop AI. Opening
panel.html directly only previews the layout. START_V163.cmd displays
live telemetry in preview mode without sending flight controls.

UNEXPECTED DATA LOSS OUTSIDE A PAUSE
After 180 ms without a valid update the script releases its keys.
You can fly manually. No keys are sent during recovery. The script
checks for the same aircraft IDs, advancing clocks, plausible positions
and at least 12 fresh frames over 0.55 seconds. It discards the old
trail and resumes from the new positions after controls are quiet for
at least 1.5 seconds and movement is detected again. F8 keeps it paused.
F9 always ends the flight. Take over if the stream stays silent for
3 seconds, fails to stabilize within 6 seconds or the aircraft change.
The report lists the number and timing of interruptions. A key-response
timeout measures something different from a gap in game data.

TAKING OVER
Use W/S, A/D, Q/E or Shift/Ctrl on Windows to fly manually. Wingman
releases its taps when it detects your input. You have priority. It
keeps tracking the Mac and recalculates the return from your new
position 1.5 seconds after you release the keys and the axes settle.
If you want to fly manually for longer, tap F8 to pause. Tap F8 again
in flight to allow automatic return. F8 is optional.
F9 ends the session and writes the report. You are then in control.
There is no longer a ten-minute time limit.

One high tone means automatic control started. Two rising tones indicate
the approach or return, three rising tones mean formation. One lower
tone means manual control. Check the Windows console if unsure.

GAME BEHAVIOR
- Keep the Windows game in front. Losing focus releases the controls.
  When you return, automatic control can resume after the normal delay
  if the game kept sending data. Esc or Enter without a confirmed
  game pause needs F8 to resume in flight. Use F9 before landing,
  leaving the lobby or opening chat.
- Keyboard polling cannot always distinguish a physical press on the
  exact key the script is momentarily tapping. F8 pauses all taps if
  you need uninterrupted control. The takeover feature is for Windows
  keyboard flight controls. No mouse takeover is assumed.
- The plugins do not report wheel contact. For a parked start the
  detector looks for motion plus a height change from the starting
  surface. If already moving when tracking begins, it can take over
  after sustained movement even in level flight. Taxiing on a slope
  or starting while rolling can look airborne. Start while parked or
  already flying, and use F8 to stay manual as needed.
- There is no terrain, stall or collision avoidance. Extreme maneuvers
  can exceed the controller's ability to recover. No hard pitch, bank
  or airspeed cutoffs are used. The script can still stop on F9,
  aircraft identity changes, telemetry faults, unexpected control
  direction, repeated missed taps or a sampled separation below 40 m.
  Initial activation needs 45 m of separation. Stopping releases the
  script's keys. You must take over. The game keeps its throttle.
- The script checks for a running Wingman Direct plugin on startup.
  When available it reads both planes from Direct. Otherwise it uses
  the original Probe and Pair. The source stays fixed throughout a run.
- In Probe + Pair mode the Windows Probe is matched to one of two network planes. If the
  local label is unclear, normal inputs can confirm it automatically.
  In ID CHECK, leave the Mac controls alone. Two different matching
  control directions such as increasing throttle and pulling up can
  identify Windows. If needed, hold A then D separately while parked,
  releasing between them. An explicit conflicting marker blocks control.
  If the Probe has the wrong plane, let Windows spawn first and rejoin
  with Mac after a few seconds.
- This build uses the existing keyboard controller and telemetry plugins on Windows loopback. No new training or Mac software.

OTHER FILES
START_V163.cmd runs a preview without key output. Fly Windows yourself.
SELF_TEST.cmd runs offline tests with a simulated keyboard.
run_v163 holds the TXT summary, CSV logs and HTML replay after F9.
CSV fields include formation, spacing_m, maneuver and phase. The inputs
CSV records only Wingman's own taps, including cancelled commands.

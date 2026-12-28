WINGMAN 3.4   /   COORDINATED TURNS
Windows add-on for SimplePlanes 2   |   Sport response

QUICK START

1. Stop Wingman with F9. Extract the whole Wingman-3.4-Turns folder into
   Desktop\Wingman-3080, beside Wingman-3.0-Pairing and your existing
   Wingman-v... controller. Keep both. Leave the previous add-on in place.

2. Open Wingman-3.4-Turns and double-click CHECK.cmd. Read "Using controller"
   in the console. The last Trail recording used Wingman-v272. To choose
   that controller explicitly, drag its folder onto CHECK.cmd and later
   onto LIVE.cmd. The checks use simulated flights and local panels and
   send no game keys. Look for "Wingman 3.4 checks passed".

3. Run LIVE.cmd from Wingman-3.4-Turns. Use your usual Mac pairing. Select
   Sport and Trail at 100 m for the first comparison. Return focus to
   SimplePlanes 2 on Windows. Run only one Wingman session at a time.

F4 changes Classic / Sport. F8 pauses or resumes. F9 ends the session.
To go back, press F9 and start LIVE.cmd from Wingman-3.3-Turns.
The add-on uses your existing environment, controller and pairing plugin.
The map and relative altitude controls depend on the installed controller.

WHAT CHANGED IN SPORT

The earlier controller could reach a steep bank but get there late, then
ease off S while still falling below the target. In Trail, 3.4 uses the
part of the Mac's recorded path between the slot and the Mac to anticipate
a bend and ease off before the end. The amount depends on how quickly the
Windows aircraft has been rolling. A plane that rolls slowly can get a
longer A or D press when it still has a lot of bank to make up.

When the PC is banked, too low and turning too slowly, 3.4 can extend the
S press to help both altitude and turn rate. It eases off as vertical speed
recovers. In a descending turn, it checks how much room there is to pull
without flattening the dive. The existing pullout logic takes priority.
Long presses still require fresh game feedback and a confirmed input.
Classic, heading and altitude hold, and throttle logic are unchanged.

FIRST FLIGHT

Use the same aircraft on both computers as in the last recording. Once the
wingman settles, fly a hard right turn, a hard left, then a descending left.
Give it time to settle between turns. Watch for overshoot when the Mac
straightens and for the PC flying high during the dive. Stop before landing
or using game chat. There is no terrain or collision avoidance.

Keep the main live CSV, the matching -inputs.csv and the text report in
Wingman-3.0-Pairing\run_paired. The report header may show the underlying
controller's version. Look for "Wingman 3.4 | Coordinated Turns" in the
formation summary.

READING THE INPUT LOG

Compare requested_ms with held_ms and release_reason on long presses.
A planned extension can end early when the controller gets new feedback.
The following fields explain the decision on each input.

  entry_extra_ms       Extra time requested on A or D for bank entry
  trail_adjust_dps     Turn rate change from the recorded Trail bend
  measured_bank_deg    Bank reported by the game
  requested_bank_deg   Bank requested by the controller
  base_pitch_ms        Original pitch plan, positive for S and negative for W
  proposed_pull_ms     S duration proposed by the turn controller
  coordinated_press    1 when the turn controller scheduled the S press

turn_mode identifies the original plan (base), a turn pull (pull), a pull
to help both height and turning (joint), a descending turn (arc), a climb
out of a dive (pullout), or time for the pitch axis to recenter (coast).

OFFLINE REPLAY

These are peak 3D distances from the requested slot, in metres. All three
turns came from one Sport / Trail 100 m recording. The replay started each
turn at its recorded entry state. The two model columns show medians over
24 matched variations of control response and timing per turn.

  Turn                 Time (s)    Recorded 3.3    Model 3.3    Model 3.4
  Right                 61-85          296.0          298.2        181.7
  Left                 124-148         348.1          341.5        162.5
  Descending left      172-196         316.5          297.1        224.2

The replay reproduced the timing, directions and requested durations of
885 recorded inputs from 50 to 220 seconds. To estimate the effect of
changing those inputs, the model kept the recorded leader path and
throttle. Half the variations kept the recorded horizontal speed and
half estimated changes in speed with extra drag. The same recording was
used to tune 3.4, so a new in-game flight is needed to check the result.

The descending left still had the largest modeled miss in 3.4. On a
separate, older flight with the slot 41 m left and 96 m back, the last
dive showed a tradeoff across 12 variations. Median peak 3D error fell
from 213.5 to 150.3 m, while median peak altitude error rose from 70.5
to 74.0 m. Both comparisons use modeled 3.3 and 3.4 responses.

OPTIONAL PHONE SETUP

1. Keep the original 3.0 Steam pairing folder and working controller.
2. Run PREVIEW.cmd from Wingman-3.4-Turns to test the panel without game
   input. Use the panel that opens on the PC.
3. Put the phone on your trusted home Wi-Fi. The PC can use Ethernet or
   Wi-Fi on the same private IPv4 subnet. Select Connect phone in the PC
   panel. If several adapters appear, choose the home network adapter.
   Click Enable & show QR. If Windows asks, allow Python on Private networks
   only. This add-on makes no firewall or router changes.

4. Scan the QR with your phone camera and open it in a regular browser tab.
   Tap Connect to Wingman within two minutes. For a Mac you can use the full
   link under Use the private link instead. Include everything after #.
   The desktop's 127.0.0.1 address only works on the Windows PC.

5. Verify Phone paired on Windows. Change the spacing on the phone and
   check it on the PC. Try a preset on the PC and check the phone. Preview
   also lets you check the roster with the game open.

6. Press F9 to finish preview. Run LIVE.cmd from Wingman-3.4-Turns. Repeat
   the QR step for this new session. Return focus to the Windows game.
   You can now change settings from the phone while the game stays focused.

WHAT THE PHONE CONTROLS

Use Map, Controls and Aircraft to move around the panel on a narrow screen.
The remote shares the PC panel's live state, roster, leader selection, flight
response, pause, resume and Stop AI commands. Map placement and the relative
altitude slider appear if the installed controller supports them. Changes
apply to the same session immediately. Remember Mac and Forget affect the
same saved Mac choice as on Windows, including in preview.

The existing controller handles keyboard input, handback, telemetry and
rejoining. Use F8 in the game to pause or resume.
F9 stops Wingman. The phone cannot take over control of Windows or change
preview into live mode. Flight logs remain in Wingman-3.0-Pairing\run_paired.

A sleeping or disconnected phone leaves the Windows controller running.
The remote waits for fresh state after interruption and discards queued
changes. Check the displayed setting after reconnecting. If the phone
cannot confirm a stop, press F9 on Windows. Stop before landing or using
game chat. There is no added terrain or collision avoidance.

ACCESS AND RECONNECTION

Use only on a trusted home network. HTTP is unencrypted. A network observer
could read the data or take control of the panel. Keep the QR and link
private. Never forward the port or expose it to the internet. This add-on
binds to one selected LAN address. It does not detect whether Wi-Fi is safe.

The first device to redeem a code gets access for this run. The code then
expires immediately. The tab uses session storage and the same device IP.
Closing the dialog, the browser tab or the phone screen does not turn off
remote access. On the PC, reopen Phone paired or Remote on. Choose Turn off
to close remote access and keep flying, or Replace device to revoke the old
device and display a fresh code. Use New code if the first one expired.

If the page will not open, check the selected adapter, the Windows private
network firewall prompt and whether the router isolates guest devices.
Avoid cellular data, guest Wi-Fi and VPN adapters. If the phone changes
IP or a scanner strips the # part of the link, pair again with a new code.
Use the phone's regular browser if a camera preview fails to keep the tab.

If the launcher cannot find your folders, drag the Wingman-3.0-Pairing
folder onto PREVIEW.cmd or LIVE.cmd. To select a different controller when
the pairing folder was found, drag that Wingman-v... folder onto the same
launcher. You can drag the same folder onto CHECK.cmd to test it first.

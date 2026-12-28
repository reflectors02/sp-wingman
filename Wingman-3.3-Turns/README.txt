WINGMAN 3.3   /   COORDINATED TURNS
Windows add-on for SimplePlanes 2   |   Sport response

QUICK START

1. Stop Wingman with F9. Extract the whole Wingman-3.3-Turns folder into
   Desktop\Wingman-3080, beside Wingman-3.0-Pairing and the controller you
   already use. Keep both. You can leave Wingman-3.2-Tight in place.

2. Open Wingman-3.3-Turns and double-click CHECK.cmd. Confirm the controller
   shown in the console and look for "Wingman 3.3 checks passed". The test
   uses simulated flights and local test panels. It sends no game keys.

3. Start LIVE.cmd from this new folder. Look for v3.3 in the Windows panel.
   Choose Sport. Use your usual Mac pairing, map, spacing and altitude.
   Return focus to SimplePlanes 2 on the PC. Only run one session at a time.

F4 changes Classic / Sport. F8 pauses or resumes. F9 ends the session.
Classic uses the original Classic settings. To go back to the previous Sport
behavior, press F9 and open LIVE.cmd in Wingman-3.2-Tight. No need to
reinstall the game plugin or change Python packages for a working 3.1 or 3.2 setup.

WHAT CHANGED IN SPORT

The controller measures how fast the PC is actually turning. If the leader
and slot are bending the same way and the PC is falling behind, it can
begin its own sustained S press, even when the earlier plan wanted a small
nose-down tap. Each long input still needs fresh, confirmed game feedback.
It eases off as the turn closes, the Mac rolls out or the leader reverses.

In a descending turn, the PC starts the dive before sharing the pitch key
with a strong turn. The controller can request more bank so the pull helps
it turn without flattening the dive as much. On a climbing turn it can
sustain the existing pull to recover height. If the PC is slow to roll,
that extra input tapers off. The chosen altitude and position stay fixed
relative to the formation. The 3.2 custom slot and speed forecast remain.

This is a Sport change only. Manual control, Classic, hold, pause, rejoin,
the original keyboard mappings, Steam selection and phone access still
work through your existing controller. The account plugin provides motion
for the Mac and attitude for Windows. No plugin update is needed.

FIRST FLIGHT

Fly one level turn in each direction, one descending turn and a climbing
turn out of the dive. Use the same aircraft and slot as before. Give the
PC time to settle between turns. Watch for a high wingman early in the dive
and check that it eases off when you straighten out. F8 pauses or resumes.
F9 stops. Stop before landing or using chat. There is no terrain detection.

Logs stay in Wingman-3.0-Pairing\run_paired. The original controller may
print its own version at launch and in report headers. A formation summary
includes "Wingman 3.3 | Coordinated Turns". Keep the main live CSV, the
matching -inputs.csv and the text report. The inputs CSV now includes the
turn mode (base, pull, coast or pullout), requested and measured turn rate,
bank adjustment, and whether 3.3 planned that pitch press. "coast" means
the planner is allowing the virtual pitch axis to recenter.

OFFLINE REPLAY NOTES

The four windows below come from a single Sport flight in SimplePlanes 2
with the target 41 m left and 96 m behind the Mac. Values are peak 3D
distance from the requested position, in metres. The first column is the
recorded controller. The last two come from the same offline model of
pitch and roll, initialized separately for each turn.

  Flight time (s)     Recorded     3.2 model     3.3 model
  61 to 77               260           245           191
  101 to 118             538           508           289
  157 to 175             309           263           202
  198 to 216.15          575           569           199

The model kept the recorded horizontal speed, throttle and leader path.
These figures describe sensitivity to the controller on this recording.
They do not predict the next flight. The earlier 3.2 estimate of 559 m
kept the bank fixed and measured the miss at one time. This comparison
allows both roll and pitch to change and reports each window's peak.

Across 24 response variations per turn, the final window had a median
peak miss of 211 m with 3.3. Through 210 s the peak altitude error in that
window was worse, roughly 74 m versus 43 m recorded. Including the pullout,
the median peak vertical error was 76 m versus 123 m recorded. The tests
varied timing, response and speed assumptions on the same flight. They
do not replace an in-game comparison.

OPTIONAL PHONE SETUP

1. Keep the original 3.0 Steam pairing folder and working controller.
2. Run PREVIEW.cmd from Wingman-3.3-Turns to test the panel without game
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

6. Press F9 to finish preview. Run LIVE.cmd from Wingman-3.3-Turns. Repeat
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

WINGMAN 1.0  |  SIMPLEPLANES 2  |  PRIVATE TWO-PLAYER TEST

You fly the Mac. Wingman can hold the Windows F6F straight while you
get into position, then automatically follow the path you fly on Mac.
Both computers must already be in the same private two-player session.
This is an experimental game controller. It has no terrain awareness,
collision avoidance, takeoff, landing, or automatic recovery. Monitor
both screens and keep the Windows keyboard within reach. F9 stops it.
On any stop, take over Windows. Throttle stays at its last game setting.

Windows setup
-------------
Extract Wingman-v10 into Wingman-3080 beside Wingman-v09. Keep your
installed Probe 0.3 and Pair 0.9 DLLs and shared .venv. Close all older
Wingman scripts, including the identity checker. No new Mac software,
plugin changes, training or downloads. Python 3.10+ x64, Windows x64.

SELF_TEST.cmd   Offline simulated checks. No game or keyboard access.
START_V10.cmd   Manual preview. F8 starts calculations only. You still
                have to fly Windows. F9 ends the preview.
LIVE_V10.cmd    Keyboard control after typing LIVE and pressing F8
                in the foreground Windows game. Use for solo operation.

Quick start for one person
--------------------------
1. Spawn both planes. Leave the Mac parked and ready for takeoff.
   Use an open area and a long straight route. Keep Windows audio on.
   Close chat, menus and other control tools. Run LIVE_V10.cmd on
   Windows, type LIVE, press Enter and return focus to SimplePlanes 2.
2. Fly Windows manually. Give the Mac a head start by positioning
   Windows a few km BEHIND the runway, heading along it. At 300 km/h,
   4 km gives you about 48 seconds before Windows reaches the runway.
   Choose enough altitude and route clearance for the entire test.
   Aim for a steady 300-350 km/h in the Windows Hellcat. F8 accepts
   250-750 km/h with bank <=10 deg, pitch <=8 deg, centered controls
   and at least 45 m between planes. No fixed altitude requirement.
3. Release flight keys and tap F8 once on Windows. One high tone means
   hold started. A low tone means refusal. Check the console if refused.
   Watch the first few seconds. Windows holds heading, altitude and
   speed for up to 4 minutes while you take the Mac controls. Keep
   SimplePlanes 2 in the foreground on Windows. Leave its keys alone.
4. Fly the Mac in the same direction. If overtaking, use a parallel
   path 60-80 m to one side, keep clear and ease back to a similar
   speed once ahead. Avoid crossing in front at close range.
   Aim 200-300 m ahead, with similar height and speed. No second hotkey.
   The console displays the remaining alignment condition.

   The following conditions must hold for one second with sufficient
   recent path history for the chosen gap.
     Mac ahead along its course        100-600 m
     Side offset                       up to 90 m
     Height difference                 up to 60 m
     Course difference                 up to 10 degrees
     Speed difference                  up to 43 km/h
     Mac horizontal speed              250-750 km/h
     Vertical speed                    within +/-7 m/s for each
   The corresponding earlier Mac position must also be within 100 m
   horizontally, 65 m vertically and 12 degrees of Windows heading.
5. Two rising tones mean following has started for up to 60 seconds.
   The trail distance is the forward gap at join. The follower uses the
   observed Mac path including turns and height changes. Start straight
   at steady speed for 10 seconds, then try one gentle, shallow turn.
   The steep climbing turn in the earlier telemetry test was a tracking
   test only. The controller may not keep up with that maneuver.
6. F9 on Windows stops immediately. Three high tones signal completion.
   Two low tones indicate an early stop. Watch the Windows plane and
   resume manual control when the run ends. Stop before using game chat
   or menus. No automatic re-arming. Restart the launcher for a new run.

Results and limitations
-----------------------
Look in run_v10. Send the newest .txt and matching CSV files. The
-hold.csv records alignment, timing and separation. After a join the
main CSV and HTML replay cover following. An unsuccessful F8 attempt
appears in activation-*.txt when the program exits. If the planes
never aligned, the hold CSV shows why. Hold time is separate from
the 60-second follow phase.

The controller reads loopback UDP 5563 and 5569. It matches the local
Probe using time, position, velocity and a local game marker every
sample. There is no stored A/B assignment. IDs can change at respawn.
Rejoin with fresh aircraft if the old local Probe gets stuck. The
Mac track is the other aircraft in this private two-plane test.
Positions reflect what Windows sees. No Mac clock is measured.

The MAC path is estimated using observed game velocities and a 0.2 s
position filter. A raw jump, stale data, lost focus, identity change,
manual override, a sampled gap below 40 m, or other limits can end the
test. Stopping releases the script's keys. It does not steer away or
pause the game. The hold and follow controller uses the calibrated
v0.8 keyboard rules. There is no PPO inference in this test.

Windows controls use W nose down, S nose up, A left, D right,
Shift more throttle and Ctrl less. The game must remain in focus.

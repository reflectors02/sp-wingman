WINGMAN 1.1  /  AUTO-JOIN  /  SimplePlanes 2  /  Windows F6F Hellcat

The Windows plane handles the approach. You can be behind it, ahead of
it, higher, lower or off to either side. You can take off on Mac after
arming Windows. No formation setup or second hotkey is needed.

FIRST FLIGHT
1. Extract Wingman-v11 next to Wingman-v10 inside Wingman-3080. Close
   previous Wingman windows. Keep the current .venv and both Windows
   plugins (Probe 0.3 and Pair 0.9). No changes on the Mac.
2. Spawn both aircraft in your own private two-player lobby. Pick open
   space away from terrain. Leave the Mac parked if flying by yourself.
3. On Windows run LIVE_V11.cmd and type LIVE. Return to the game, get
   airborne, let go of the controls and tap F8. One high beep means
   Wingman has control. A low beep means it refused. Check the console.
4. Leave the Windows game focused. Fly the Mac normally. Two rising
   beeps mean the Windows plane is steering to join. Three higher beeps
   mean it has settled near the 200 m trail point. You can watch
   JOINING, IN FORMATION and REJOINING in the Windows console.
5. F9 on Windows ends the run. Take over immediately when control stops.
   Two low beeps indicate an early stop. Three equal tones indicate
   the end of the 10-minute test. Throttle stays at its last setting.

You do not have to line up or match speeds. Giving the Windows plane
some extra speed to catch up makes a long approach faster. It cannot
catch a plane that keeps outrunning it. A wide turn can initially
increase separation. A big course reversal may take minutes.

Keep the Windows keyboard within reach. There is no terrain or collision
avoidance, takeoff, landing or automatic recovery. Monitor both screens.
Stop before opening menus, using chat, landing or switching Windows apps.
If Windows stops controlling the plane, fly it manually.

OTHER LAUNCHERS
START_V11.cmd  Preview only. No key output. You must fly Windows manually.
SELF_TEST.cmd  Offline simulations using a fake keyboard and synthetic data.
No pip install or retraining is required. Uses Python 3.10+ on Windows x64.

WHAT CHANGED
- After F8 the Windows plane holds its starting course and altitude while
  waiting for the Mac. When the Mac is flying it starts steering toward
  a point 200 m back along the Mac's path, using observed positions.
  If there is less than 200 m of history a straight extension supplies
  the missing part until the aircraft has flown far enough.
- Windows turns, adjusts height and uses throttle to fall back or catch
  up. It can offset to one side and above the path when starting ahead.
  After a large deviation it automatically tries to rejoin. The 55 m
  slot error, 10 degree course and 8 m/s relative speed checks only
  label a settled formation. Steering starts before those checks.
- The game feed lacks a wheels-on-ground flag. Mac flight is estimated
  from sustained horizontal speed (48 m/s for 0.8 s) and, if parked
  height was observed, a rise of 4 m or vertical speed of 2 m/s.
  This can mistake a fast ground run for flight. No fixed altitude.
- Windows activation still checks a fresh two-plane identity match,
  250-750 km/h by default, bank within 24 degrees, pitch within 14,
  centered controls and separation of at least 45 m. These checks apply
  to arming the Windows plane. No relative speed or heading limit to join.
- A single missing throttle response triggers a fresh calculation. Three
  unconfirmed throttle taps in a row stop the test. Opposite input,
  missing pitch or roll response, focus loss, changed aircraft, stale
  telemetry, excessive attitude, low speed or a sampled gap below 40 m
  can stop control. This releases keys without pausing or steering away.
- Max run time is ten minutes from F8, including the wait for Mac.
  Only use the intended private lobby. The program reads the existing
  Windows loopback streams on ports 5563 and 5569. No external service.
  This is a keyboard-based game controller and has no PPO inference.

FILES
run_v11 contains a summary TXT, a wait log ending in -hold.csv and the
main CSV for approach and formation. Open the HTML replay in your browser.
Select 10x or 30x for a long approach. The report includes both initial
position error and error once in formation. If you want help debugging,
share the TXT and the main CSV. For an activation problem, use the
activation TXT or -hold.csv instead.

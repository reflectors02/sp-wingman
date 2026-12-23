WINGMAN 0.9    /    SIMPLEPLANES 2    /    TWO-PLANE CHECK

Can the Windows client see the other player's movement? This experiment
reads both tracks on Windows. The Mac only needs the game. It never sends
control inputs, runs a policy, changes a game setting or trains a model.

Before installing
-----------------
Use matching builds and make sure you can join the same private game
on the two computers. Use only your own two aircraft in this test.
If both players cannot get into one lobby, check the game versions and
multiplayer access on both machines first. No Wingman networking between
computers is required.

Windows setup (once)
--------------------
1. Quit the Windows game and close older Wingman scripts. Keep the v0.3
   plugin, existing BepInEx Mono install and shared .venv in place.
2. Extract Wingman-v09 beside Wingman-v08 inside Wingman-3080.
   SELF_TEST.cmd runs an optional simulation with Python 3.10+.
3. Run SETUP_V9.cmd. Paste the Windows game folder containing SimplePlanes
   2.exe (Steam > Manage > Browse local files). Check the path and type Y.
   It compiles the included C# against your game with the Windows .NET
   Framework compiler, then adds just this file below the game folder
   BepInEx\plugins\WingmanPair\WingmanPair.dll
   The installer checks for BepInEx 5 or 6 Mono and refuses overwrites.
   No downloads or package installs. To remove it, close the game and
   remove just WingmanPair.dll from that location.

First recording
---------------
1. Host via Multiplayer > Create Server. Choose private and two players.
   Join from the other computer. Use the same airfield, park separately
   within sight of each other, and let both aircraft settle. Avoid AI,
   extra craft, respawns and pause. The Hellcat is fine.
2. On Windows run START_V9.cmd and return focus to SimplePlanes 2.
   Leave Windows parked. Wait a few seconds with both planes still.
3. Move only the Mac plane. Taxi at least 20 m and make a small turn.
   Try to stay in sight and keep moving gently for 30 seconds. No
   takeoff, altitude, heading, speed or hotkey requirement.
4. After the first 5 m of observed movement, the program captures another
   30 seconds. It saves the stationary lead-in too. Check the Windows
   console after about 35 seconds of movement. Ctrl+C in that console
   saves a partial run. Allow up to two minutes if no pair is detected.
5. In run_v9, find the newest pair-*.txt and matching .csv if present.
   The text report alone is useful even if neither plane was detected.

Interpreting the report
-----------------------
A and B are ordered by temporary Unity object IDs. Either can be local.
The clearest result is two linked network aircraft, one local flag on the
parked plane, and continuous movement on the other. 'hint' comes from a
game object name. A candidate pair or a movement-based guess needs review.
A capture completing does not establish that the tracks are correct.

One sample uses both GlobalPosition values during the same Windows Unity
LateUpdate. Positions are in meters. Velocity fields are optional (m/s).
The report shows the apparent separation and position changes. Compare
these with what you saw. Windows may interpolate movement. Sampling time
is not the Mac's original simulation time. This cannot measure one-way
network delay or establish clock synchronization.

Network, linked and aircraft are counts of active network components,
their active aircraft links and distinct active aircraft detected. The
plugin checks once per second and refuses ambiguous counts or broken
links. A changed pair, pause or prolonged loss ends an active recording.
If stuck on one aircraft, leave both planes nearby in the game, then
check the report. A missing remote track could require a different data
source. If there is no valid reply, look for Wingman Pair in the Windows
BepInEx\LogOutput.log. Close duplicate recorders before retrying.

The new plugin listens on Windows loopback UDP 5569 only. It scans while
the local recorder requests data and expires the request after 1.6 s.
No external service, Mac listener, LAN port or router changes are needed.
No player names, Steam IDs or chat are written. Logs stay in run_v9.

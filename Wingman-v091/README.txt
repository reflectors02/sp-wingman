WINGMAN 0.9.1  /  SIMPLEPLANES 2  /  PARKED IDENTITY CHECK

Goal
Find which of the two network tracks matches the plane you control
on Windows. This is a read-only check. There is no keyboard hook,
automatic flight control, policy training, game modification or upload.

Setup
Leave the v0.3 and v0.9 plugins installed. Extract Wingman-v091 next to
Wingman-v09 in Wingman-3080. The launchers use your shared .venv.
No new plugin, pip install or Mac software is needed.
SELF_TEST.cmd runs simulated tests without the game.

Private test
1. Close all other Wingman scripts, including START_V9 and any LIVE
   window. In the same private two-player lobby, park both planes
   at least 10 m apart with throttle at idle. Leave the Mac alone.
2. On Windows open CHECK_ID.cmd. Return focus to the Windows game.
3. Leave the controls centered for 4 seconds. Hold A for 1 second.
   Release for 1 second. Hold D for 1 second. Release and wait 2 seconds.
4. Return to the console. If still waiting, follow the displayed step
   in the game. The recorder exits after success or 60 seconds.
5. Look in run_v091 for identity-*.txt and the matching CSV if available.
   Ctrl+C in the console stops early. These are diagnostic results only.

What is checked
The program listens to the local v0.3 Probe on UDP 5563 and requests
v0.9 samples on UDP 5569. Both ports are Windows loopback only.
For each pair it looks for a nearby Probe game time (within 60 ms),
a position match within 0.75 m, and at least 5 m to the other track.
It checks for a consistent network identity and no conflicting marker.
It watches the in-game roll axis for neutral, left, neutral, right,
neutral in sequence. It does not read physical keyboard events.
A match depends on you doing the pattern on Windows only. The Probe
and Pair plugins use similar local-player hints. Neither proves network
ownership on its own. A and B may change after respawning or rejoining.
A successful run does not arm anything or save permanent controls.

If no match is found
- Check both plugins in BepInEx/LogOutput.log and close older recorders.
- Keep the Windows game focused while doing the sequence.
- Verify the planes are stationary, apart and responding to A and D.
- If your game does not report roll on the ground, share the report.

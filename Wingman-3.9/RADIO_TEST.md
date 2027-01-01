# Wingman 3.9 • First multiplayer test

Use **RADIO_TEST.cmd** on the Windows PC. This starts a preview session, leaves both aircraft under manual control and logs game events even with no recordings installed. No software changes are needed on the Mac.

## Start

1. Close SimplePlanes 2 on Windows. Run **CHECK.cmd**. Then run **SETUP_ACCOUNTS.cmd**, choose the Windows game folder and press **Y** to build Account Roster 3.1.0. Do this once even if 3.8.1 was working. Setup backs up the previous recognized DLL before replacing it.
2. Launch SP2 and join the same multiplayer session with both aircraft. Stop any other Wingman session. Start **RADIO_TEST.cmd**. Under **Aircraft**, confirm the Windows plane and select the Mac with **Follow** or **Remember Mac**.
3. Open **Radio**. Look for **RADIO TEST** and **Observing Windows and the selected leader**. **Detected channels** lists properties or hooks the plugin found. Whether the Mac actually sends those changes is the point of this test.
4. If you want to hear the new recordings, import them, enable the radio and save. You can leave the radio off for a silent test. The **Game events** section always shows the four latest events in test mode.

## Fly one pass per aircraft

Try the Windows plane first, then repeat on the Mac. Space actions a few seconds apart. If the plane has no weapons or lock system, skip that row.

| Try this in SP2 | Look for in the CSV |
| --- | --- |
| Take off, retract gear and make a sustained turn | `takeoff`, `gear_up`, and `bank` on Windows |
| Fire a short burst with limited ammo | `trigger` and `guns` if SP2 exposes a matching ammo decrease |
| Try the trigger with empty guns | `trigger` alone, with no gunfire voice |
| Drop one bomb or launch a rocket | `bomb` or `rocket` from the firing aircraft |
| Acquire a lock, then launch in a suitable aircraft | `lock` and `missile` on the shooter. `locked` and possibly `incoming` on the target |
| Take damage without losing the aircraft | `damage` on the affected aircraft |
| Lose a plane, then respawn | `destroyed` if the game emits a kill event. Wait for fresh aircraft identification before continuing |

Press **F9** after both passes. The file to share for debugging is **the newest `runs/radio-*.csv`**. It contains elapsed seconds, aircraft role, event and a short detail field. It omits account IDs, names, positions, voice files and the game session token. The normal preview logs are separate and can stay private.

## Interpret the results

- A `status` row reports channels found by the plugin. For example, a leader `status` containing `damage` establishes that an event handler attached. A separate `leader,damage` row confirms an occurrence. Connection and channel changes are logged automatically.
- If Windows reports the event and the Mac stays silent, check the selected leader and repeat with the same aircraft and limited ammunition. A missing remote event may mean SP2 does not replicate it. A missing channel may also mean a different game build or aircraft implementation. No leader call is guessed from a disappearing contact.
- **Motion only** means the current roster still works, but no event heartbeat arrived. Close the game, run **SETUP_ACCOUNTS.cmd** again and verify the radio observer startup line for UDP 5579 in `BepInEx/LogOutput.log`. The roster uses UDP 5578. Both ports are local to this PC. Stop duplicate Wingman sessions.
- Use **LIVE.cmd** after testing when you want automatic formation flight. The test mode writes a diagnostic CSV. Live mode plays enabled calls without that extra CSV. The observer never aims, fires, releases weapons or changes flight commands. F8 and game pause suspend observation.
- To go back, press **F9** and open your previous Wingman folder. The updated plugin keeps the 3.8 and 3.8.1 roster format. If you also want the older plugin back, close SP2 and use the original folder's **SETUP_ACCOUNTS.cmd** to rebuild it.

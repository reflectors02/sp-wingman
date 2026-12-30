# Wingman 3.7.1

A Sport recovery update for your SimplePlanes 2 Windows wingman. This copy includes the controller and neural weights from your 3.7 package. You can keep using your existing game plugin, Mac pairing and shared controls.

## Try this copy beside 3.7

1. Press **F9** to stop the current session. Extract the ZIP in `Desktop\Wingman-3080` so that `Wingman-3.7.1` and your original `Wingman` sit beside each other. Leave the original folder in place.
2. Open `Wingman-3.7.1\CHECK.cmd`. Look for **Sport turn forecast: neural** and **Wingman 3.7.1 checks passed**. If you see **linear**, the fallback is working. Re-extract the full package to restore the neural predictor.
3. Run **PREVIEW.cmd** from the new folder. Verify the two aircraft, saved Mac and controls. Preview sends no flight keys. Stop with **F9**.
4. Run **LIVE.cmd** from that same folder and select **Sport**. Check the panel for **v3.7.1**. Run one copy at a time.

**To go back**, press **F9** and run the original `Wingman\LIVE.cmd`. Your original controller and flight logs stay in their own folder. The two copies share controls and the saved pairing when installed under the same parent.

## What changes in Sport

- **DROP BACK** can start with a request to level the wings on a shallow, unplanned crossing. The old abrupt switch could ask for a hard bank the other way. Once the wingman is falling behind, the update also checks how far it will drift past its temporary retreat position.
- **ALIGN** uses some of the leader’s current turn rate when the wingman is well behind on the outside of a bend. This helps it start banking before the turn reaches the steering point 200 m back. If the wingman is already turning quickly as the leader rolls out, it can ease the old turn request.
- The planner keeps its existing passing side and separation rules. The slot, speed and height targets, **FINAL** guidance, **Classic**, **Trail** and neural weights are unchanged. The precision controller still waits for **FINAL**.

## Compare two flights

Use two F6F Hellcats in a private session with room to recover. Choose **Right 100 m** and Sport in each version. After joining, hold a steady speed for 30 seconds, make a left turn, roll level, then make a right turn. If the wingman is already in **ALIGN**, try a second left bend. Watch how soon the wingman banks and whether it rolls out with the leader. There is no need to force a crossing. For a mirrored check use **Left 100 m** and reverse the turns.

After **F9**, open the newest live HTML replay and text report in `Wingman-3.7.1\runs`. In the replay, compare the same bends at similar speed and altitude. The 3D slot error measures distance from the requested formation point. The leader-to-wingman gap is a different number. Intentional retreats can produce large slot errors.

- **Sport recovery** counts frames where the new steering cues changed. Zero means the conditions did not arise on that flight.
- **Sport after first join** and **Sport on target** summarize automatic flight, including rejoins and position changes. Use one position per flight for a cleaner comparison. These lines appear only after a first join.
- The main CSV records aircraft motion. The `-inputs.csv` records decisions on key presses. The last two fields, `drop_blend_deg` and `align_preview_dps`, show signed changes to the steering heading and turn rate. Positive values mean rightward. A blank means no applicable reading. A zero means no adjustment on that tap. `precision_active` stays off during recovery.

[Offline tests and limitations](TURN_TESTS.md) explains what was checked. A live game comparison is still needed.

## Files and setup

| Location under Wingman-3080 | Purpose |
| --- | --- |
| `Wingman-3.7.1\app` | Launcher, Sport guidance, panel support, plugin installer and offline checks |
| `Wingman-3.7.1\controller` | Your installed flight controller, panel and replay template |
| `Wingman-3.7.1\runs` | New logs, reports and replays, created on first run |
| `Wingman-Controls\profiles.json` | Shared controls, if present |
| `Wingman-Pairing\mac-account.txt` | Remembered Mac account |
| `.venv` | Shared Python environment, if present |

Keep the entire new folder together. Previous flight logs and saved accounts are excluded from the ZIP. Keep those files private. To copy earlier recordings, drag a recording folder onto **IMPORT_RUNS.cmd**. It skips identical files and reports conflicts.

Use 64-bit Python 3.10 or later on Windows. The launchers use a shared virtual environment, a local virtual environment or the Windows Python launcher. A working Account Roster plugin can stay installed. For a first setup, install BepInEx 5 x64 for Unity Mono in the Windows game, launch the game once and close it. Run **SETUP_ACCOUNTS.cmd** to build the bundled plugin with the Windows .NET Framework compiler. Start the game, run **PREVIEW.cmd** and select **Remember Mac**.

## In flight

Run one session at a time. Use automated controls only where allowed. Take off manually on both computers, keep the Windows game focused, and release the flight controls. Wingman yields to manual input. **F4** changes flight response, **F5–F7** select a position, **F8** pauses or resumes, and **F9** stops Wingman. Closing the browser leaves Wingman running. Stop before landing or opening chat. Wingman has no terrain or collision avoidance.

Phone access starts off. On a trusted private home network, select **Connect phone** on the Windows panel, enable it and scan the QR code. The link expires in two minutes. Keep it private. The local connection uses unencrypted HTTP. Never expose it to the internet. A disconnected phone leaves the Windows controller running.

## Troubleshooting

- **Empty aircraft list.** Look for `Wingman Account Roster ready on loopback UDP 5578` in `BepInEx\LogOutput.log`. If missing, close the game and run **SETUP_ACCOUNTS.cmd**.
- **Wrong leader.** Pause with **F8**. Use **Forget** to clear the saved account, then pair again. **Follow** selects a temporary leader.
- **No input.** Check the Windows aircraft row, flight key bindings and game focus. Disable the Windows aircraft's in-game autopilot. Only **LIVE.cmd** sends keys.
- **Phone lost access.** Reconnect with a fresh QR code when switching from Preview to Live.

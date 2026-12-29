# Wingman 3.6

Wingman uses SimplePlanes 2 multiplayer telemetry and keyboard input to fly a Windows wingman alongside a leader on another computer.

## Upgrade from 3.5

1. Press **F9** to stop Wingman. Extract the ZIP into `Desktop\Wingman-3080`. Merge the included `Wingman` folder with your existing one and replace matching app files. Keep your existing `controller` and `runs` folders. The launcher should be at `Desktop\Wingman-3080\Wingman\CHECK.cmd`.
2. Run **CHECK.cmd** and look for **Wingman 3.6 checks passed**. An existing setup uses its local controller. If you see a first-install prompt, check that you merged the folders and didn't create a second copy.
3. Run **LIVE.cmd** and select **Sport**. The panel should show **v3.6**. Keep the existing game plugin, controls and Mac pairing. New flights go to `Wingman\runs`.

## What changed in Sport

- In a steep descending turn, Wingman checks the course gap and rate of turn before pushing the nose down. If the bend is still getting away, it can briefly let pitch center or make a short pull. Normal pitch control takes priority as the altitude error grows. Straight dives still use the usual dive logic.
- On an outside turn, Wingman estimates the speed of the assigned position. When more power is needed, it can lengthen a Shift tap up to 160 ms and check again sooner. It eases off as the wingman closes, the turn opens up, or throttle approaches full. Braking or changing to the inside of a bend cancels the extra speed request.
- Classic, the selected position, relative altitude, and the hold and rejoin procedures keep their existing behavior. A tight outside position can still require more speed than the plane can produce. During a hard descending turn the wingman can briefly run higher than the assigned position.

For a comparison flight, use the same aircraft and spacing. From a steady formation, fly a descending turn with Windows on the outside, roll level, then turn back. For **Right 100 m**, the first turn is left. Check the replay for heading lag, altitude error and recovery. The `-inputs.csv` log includes the turn mode, the number of frames where a nose-down request was withheld on descent entry since the current hold began, the estimated outside speed when eligible, and any extra Shift time. These are controller decisions. The game determines the resulting motion.

## Moving from a version before 3.5

1. Stop Wingman with **F9**. Extract the **Wingman** folder directly into `Desktop\Wingman-3080`. Keep the old folders in place for this first setup. The launcher should be at `Desktop\Wingman-3080\Wingman\CHECK.cmd`.
2. Run **CHECK.cmd**. Check the line beginning **Copying your flight controller**. For a 3.0 Alpha 1 installation, expect `Wingman-v30a1`. Setup copies the controller files, integrates them with pairing and the panel, tests them using simulated data, and installs them under `Wingman\controller`. It leaves the originals alone. Look for **Wingman 3.6 checks passed**.
3. If you want your old recordings in the same app, run **IMPORT_RUNS.cmd** before archiving anything. This copies the recordings from the old pairing folder’s `run_paired` directory into `Wingman\runs\previous`. For other recording folders, drag each folder onto **IMPORT_RUNS.cmd**. It skips identical files and reports conflicts without replacing existing files. Check the summary and available disk space before retiring the originals.
4. Run **PREVIEW.cmd**. Verify the Windows aircraft, your saved Mac and your position controls. Press **F9** to close preview. Run **LIVE.cmd** for the game.
5. Once those checks pass, you can archive the old version folders, including the old pairing program. Keep your old recordings if you did not import them. The new app never removes old folders.

The initial copy prefers a local 3.0 controller, followed by 2.9.1, 2.9, 2.8 and 2.7.2. Only run setup beside trusted Wingman folders. To choose a specific source on first use, drag that controller folder onto **CHECK.cmd**. An incomplete detected controller stops setup so you can correct it.

**Keep the entire Wingman folder.** After setup, the app always loads its own controller. It does not search older versions on launch. Rechecking or extracting a 3.6 update into the same folder leaves your controller and runs intact. For a backup of your exact setup include the generated controller folder.

## What stays on disk

| Location under Wingman-3080 | Contents |
| --- | --- |
| `Wingman\app` | Launcher, pairing code, phone support, plugin installer and offline checks |
| `Wingman\controller` | Active flight controller, panel and replay template |
| `Wingman\runs` | New flight and preview logs, reports, replays and activation diagnostics |
| `Wingman-Controls\profiles.json` | Shared controls. Setup preserves an existing file. |
| `Wingman-Pairing\mac-account.txt` | Remembered Mac account. Setup copies the old preference once if available. |
| `.venv` | Shared Python environment |

Keep the saved account and flight logs private. To forget the saved Mac use the panel. The file is removed and the next launch respects that decision.

## Fresh installation

Use 64-bit Python 3.10 or later on Windows. The launcher prefers the shared virtual environment and can also use the Windows Python launcher. The package includes a standard controller with Left, Trail and Right positions so a clean installation works with no earlier releases. Custom map placement, relative altitude and the newer hold logic carry over when you import your existing controller. If you expected those features but see **Installing bundled standard controls**, check the extraction location and the old folder before retiring any files.

If you need to redo a first install, stop Wingman, move the generated `controller` folder somewhere safe outside Wingman, and drag the correct source folder onto **CHECK.cmd**. This leaves the recordings alone.

A working Account Roster plugin can stay installed. For a first-time setup, install BepInEx 5 x64 for Unity Mono in the Windows game, launch the game once and close it. Run **SETUP_ACCOUNTS.cmd**. It builds the bundled plugin locally using the Windows .NET Framework compiler. Start the game, run **PREVIEW.cmd** and select **Remember Mac**.

## In flight

Run one session at a time. Use automated controls only where allowed. Take off manually on both computers, keep the Windows game focused, and release the flight controls. Wingman yields to manual input. **F4** changes flight response, **F5–F7** select a position, **F8** pauses or resumes, and **F9** stops Wingman. Closing the browser leaves Wingman running. Stop before landing or opening chat. Wingman has no terrain or collision avoidance.

Phone access starts off. On a trusted private home network, select **Connect phone** on the Windows panel, enable it and scan the QR code. The link expires in two minutes. Keep it private. The local connection uses unencrypted HTTP. Never expose it to the internet. A disconnected phone leaves the Windows controller running.

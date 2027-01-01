# Wingman 3.8.1 Experimental

Wingman 3.8.1 updates Sport guidance for fast outside turns and recovery. It keeps the 3.8 editor and optional [desktop radio](#desktop-radio). [3.7.1](../Wingman-3.7.1/README.md) remains the stable release.

## Start on Windows

1. Press **F9** to stop any running session. Extract the project ZIP containing this version or check out the branch that includes it. Keep `Wingman-3.8.1`, `Wingman-3.8`, `Wingman-3.7.1` and `AI Voice` side by side. If upgrading, keep the same parent folder to reuse your pairing and controls.
2. Open **CHECK.cmd** inside 3.8.1. On a fresh checkout it restores the controller from `app\standard.zip` and runs offline checks with simulated inputs. Look for `Sport turn forecast: neural` and `Wingman 3.8.1 checks passed`. A linear forecast means the fallback loaded. For a new installation, finish [Account Roster setup](#setup-and-recordings) before launching the game.
3. Open **PREVIEW.cmd** with the Windows game running. Check that the panel says **v3.8.1**. Select **Aircraft** to check the Windows aircraft against the game gauges. Choose **Remember Mac** to save your leader. If you use **Follow**, select the leader again when you start Live. Preview sends no flight keys.
4. Press **F9** to end Preview. Launch **LIVE.cmd** in 3.8.1 to fly. Select **Sport** for the new turn assistance. Take off manually, leave room to maneuver, focus the Windows game and release the flight controls. Keep the in-game autopilot off.

After the first check, open `controller\panel.html` locally to try the editor without a game session. Its sample position stays in the browser. Use **PREVIEW.cmd** for the radio and live telemetry. The Windows session starts with the usual **Trail 200 m**, level with the recorded path.

**To switch back**, stop 3.8.1 with **F9** and open `Wingman-3.7.1\LIVE.cmd`. Run one controller at a time. Each release has its own runs folder. Versions installed side by side share a saved account and control profile. Import any radio takes into the new version separately.

## Set the position

The gold aircraft is the leader. Mint shows the requested position. A white pointer shows where your wingman actually is when telemetry is available. The aircraft are enlarged for visibility. Distances refer to their centres.

**Close pass** appears on the map when the measured distance to the leader falls below 45 m. It uses the actual horizontal and vertical separation, even while you edit a different target. The warning clears at 50 m. It cannot see other players or prevent a collision. A fast pass can happen between screen updates.

- **Left / Right** fly beside the leader at the chosen spacing. The slot turns with the leader.
- **Trail** follows a point on the route the leader already flew. Its height is relative to that earlier point. Before there is a path to display, the map shows a straight example.
- **Custom** fixes a three-dimensional offset to the leader's current horizontal heading. A position directly behind the leader rotates as they turn. This can take a different path through a bend than Trail.

Click the grid or drag the mint aircraft to preview a custom position in 5 m steps. Drag the grid in **3D** to orbit, or choose **Top** to face the leader up the screen. Use the round up/down handle or the Height slider for vertical placement. The camera reset button restores the view without changing the position.

| Control | Negative | Positive | Limits |
|---|---|---|---|
| Lateral | Left | Right | Whole metres |
| Longitudinal | Ahead | Behind | Whole metres |
| Height | Below | Above | −200 to +200 m |
| Preset spacing | | | 60–300 m in 10 m steps |

Custom horizontal distance is measured diagonally and must be **60–300 m**. Height is independent. For example, enter **−120**, **90**, **25** to fly 120 m left, 90 m behind and 25 m above. This gives 150 m of horizontal separation.

**Mirror** changes sides. **Level** returns height to zero. **Apply position** sends all position values together. **Revert** or **Esc** discards the preview. Edits on one panel stay there until applied. A newly applied position from another panel or hotkey replaces an older local preview. Flight response, Pause and Stop act immediately.

| Game shortcut | Action |
|---|---|
| F4 | Switch Classic / Sport |
| F5, F6, F7 | Immediately select Left, Trail or Right and keep the applied height |
| F8 | Pause or resume |
| F9 | Stop and save the session |

The wingman can move behind the leader before changing sides. For a fixed position directly ahead, it first aims off to one side to pass. **These paths do not guarantee clearance.** Use a private session with space to recover and take over if either plane gets too close. The controller has no terrain awareness. A negative height can put the target below the ground. Stop before landing or opening chat.

## What changed in Sport

- **Turn entry** uses the growing speed demand of the outside position to lead an existing bank request and start the pull as the wings roll. The extra bank builds at up to 15° per second and stops adding to requests at 74°. The underlying controller can still request steeper banks.
- **Power** comes in earlier when the outside arc grows or the Hellcat has to climb back to its assigned height. High closing speed can strengthen an existing braking command during the return.
- **Recovery** uses lighter roll corrections and shorter upward pulses once the wingman has matched the course and is approaching from behind. Strong corrections and height recovery retain priority.

These changes apply to automatic Sport flight at side positions, including custom positions with at least 60 m lateral offset and zero fore/aft offset. The main entry assistance starts above 315 km/h leader speed. Classic, Trail and fore/aft custom guidance retain their 3.8 behavior. The neural weights, editor, phone controls, position definitions and key limits are unchanged. Manual takeover, pause and signal recovery retain priority.

A full-power F6F can still lose distance on a long outside arc. Reversals can still bring the aircraft close together. Read [TURN_TESTS.md](TURN_TESTS.md) for the measurements, limitations and an in-game test plan.

## Desktop radio

The repository includes [30 Fubuki recordings](../AI%20Voice/Output/Takes) and a [bilingual script](../AI%20Voice/Dialogue.txt). Playback needs no Irodori installation. The radio starts off and plays on the Windows PC, even after the browser closes.

1. Find **`AI Voice`** next to **`Wingman-3.8.1`**. Its `Output\Takes` folder contains ten calls in each set. **A** is standard, **B** is brief and **C** is playful. The older `Fubuki-Sora.zip` export has only ten files.
2. Drag the entire **`AI Voice`** folder onto **`Wingman-3.8.1\IMPORT_VOICES.cmd`**. You can also double-click the command and select `Output` or `Takes`. It checks all 30 WAVs before replacing a pack and keeps the previous one under `voices\previous-…`. It leaves the source recordings alone.
3. Run **PREVIEW.cmd** and open **Radio** beside **Connect phone**. Check for **30 / 30 takes**. Choose a call and click **Preview** three times to hear all its versions. Select **Enable in flight**, set the volume and **Save settings**. Stop preview with **F9** and start **LIVE.cmd**.

Each call plays all its available takes once in random order, then reshuffles. With two or more takes, the first one after a reshuffle always differs from the last one you heard for that call. Preview and flight have separate histories. A resume tries to match the previous pause when the corresponding take is available in its current round.

The radio checks stable panel changes and skips outdated calls. The radio check is manual. Live calls cover joining, reaching formation, moving left, right or into trail, losing contact while holding course, rejoining, pausing and resuming. Custom positions use the dominant lateral or aft offset. There is no forward call.

For manual installation, copy the **Takes** folder into **`Wingman-3.8.1\voices`**. Each of `voices\Takes\A`, `B` and `C` accepts `test.wav`, `join.wav`, `formed.wav`, `left.wav`, `right.wav`, `trail.wav`, `lost.wav`, `rejoin.wav`, `pause.wav` and `resume.wav`. Use 16-bit PCM, mono or stereo, 8–48 kHz, up to ten seconds per file. Choose **Refresh** to rescan. Missing or unreadable takes are skipped. A call with no usable take stays silent.

Git ignores the installed copies in `Wingman-3.8.1\voices` and your `radio.json` preferences. The source files in `AI Voice` are tracked separately. The phone panel has no radio controls or audio access. Existing controller beeps are unchanged.

## Phone control

On the Windows panel choose **Connect phone**, select your trusted home network and enable the QR code. Scan it and accept the connection. The phone has Map, Controls and Aircraft shortcuts. The code expires in two minutes and is single-use. Use a fresh code each time you start a new session.

Access starts off. The local connection uses unencrypted HTTP. Allow private networks only in Windows Firewall and keep links and codes private. Closing a browser tab or losing the phone connection leaves Wingman running. Use **Stop AI** or **F9** to end it.

## Setup and recordings

- Use 64-bit Python 3.10 or newer. The launchers look for a shared `.venv` beside the version folders, a local `.venv` or the Windows Python launcher.
- A working Account Roster plugin can stay installed. For first setup, install BepInEx 5 x64 for Unity Mono in SimplePlanes 2 on Windows. Launch the game once, close it and run **SETUP_ACCOUNTS.cmd**. This uses the Windows .NET Framework compiler. For an empty list, check `BepInEx\LogOutput.log` for `Wingman Account Roster ready on loopback UDP 5578`.
- If the wrong leader is selected, pause with **F8**, check Aircraft, then change the selection or forget and pair again. If no inputs reach the game, check focus, key bindings and the selected Windows aircraft. Only **LIVE.cmd** sends flight keys.
- `Wingman-3.8.1\runs` holds new CSVs, text summaries and HTML replays. Drag a previous recording folder onto **IMPORT_RUNS.cmd** to copy recordings to `runs\previous` without replacing existing files. Keep logs and saved accounts private.
- Shared preferences are `Wingman-Controls\profiles.json` and `Wingman-Pairing\mac-account.txt` under the parent folder. The release contains no personal pairing, session keys or flight data.
- Keep the 3.7.1 controller in its own folder. Older controllers lack the three-coordinate interface.

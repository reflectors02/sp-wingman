# Wingman 3.9 Experimental

Formation flight for a Windows SimplePlanes 2 wingman following a multiplayer leader. This build keeps the 3.8.1 flight controls and adds local radio reactions to flight and combat events. The Mac can keep running the regular game.

## Formation panel

![Wingman desktop formation editor with simulated telemetry](docs/formation.png)

The silver Hellcat marks the leader. Orange shows the selected position, and the turquoise arrow shows the Windows aircraft when its position is available. The models are enlarged for visibility. Distances refer to their centres. The painted numbers identify the two models, independent of multiplayer aircraft IDs.

Open [app/panel.html](app/panel.html) in a browser from your extracted folder to try the editor offline. Edits stay in that tab. The screenshot uses sample flight data. The radio, aircraft roster and phone pairing appear during a Windows session. See the [phone layout](docs/phone.png).

## Start on Windows

1. End the previous Wingman session with **F9**. Extract the new folder alongside your existing Wingman folders to reuse your shared Mac pairing and controller profile.
2. Close SimplePlanes 2. Run **CHECK.cmd** and look for **Wingman 3.9 checks passed**. If you have yet to install the 3.9 plugin, run **SETUP_ACCOUNTS.cmd** and press **Y**, even if you already used 3.8.1. This installs Account Roster 3.1.0 with the new event observer. Keep the older folder for rollback.
3. Start both aircraft in SP2. Open **RADIO_TEST.cmd** and select your Mac under **Aircraft**. The **Radio** dialog shows events from the two aircraft separately. Follow [the short multiplayer test](RADIO_TEST.md). No audio files or flight automation are needed for this check.
4. Press **F9** to finish. **PREVIEW.cmd** is the standard dry run with manual audio previews. Use **LIVE.cmd** for automatic formation. Only run one session at a time. Select Sport for turn assistance. Take off manually with space to maneuver. Focus the Windows game, keep the in-game autopilot off and release the flight controls to join.

If you updated a 3.9 checkout, restart Wingman to use the new panel. Existing stock installations load the redesign without rewriting `controller/panel.html`. Locally modified panels retain their own layout. Each release has its own runs folder. Changing or forgetting the shared Mac pairing affects the other versions.

## Set the position

The map and controls preview changes together. While editing, the orange aircraft shows the proposed position. The small dashed marker shows the previous target. Live telemetry continues to measure the applied position until you choose **Apply position**.

**Close pass** appears on the map when the measured distance to the leader falls below 45 m. It uses the actual horizontal and vertical separation, even while you edit a different target. If you scroll past the map, the header repeats the warning. It clears at 50 m. It cannot see other players or prevent a collision. A fast pass can happen between screen updates.

- **Left / Right** fly beside the leader at the chosen spacing. The slot turns with the leader.
- **Trail** follows a point on the route the leader already flew. Its height is relative to that earlier point. Before there is a path to display, the map shows a straight example.
- **Custom** fixes a three-dimensional offset to the leader's current horizontal heading. A position directly behind the leader rotates as they turn. This can take a different path through a bend than Trail.

Click the grid or drag the orange aircraft to preview a custom position in 5 m steps. Drag the grid in **3D** to orbit, or choose **Top** to face the leader up the screen. Use the round up/down handle or the Height slider for vertical placement. The camera reset button restores the view without changing the position.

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

## Sport guidance carried over from 3.8.1

- **Turn entry** uses the growing speed demand of the outside position to lead an existing bank request and start the pull as the wings roll. The extra bank builds at up to 15° per second and stops adding to requests at 74°. The underlying controller can still request steeper banks.
- **Power** comes in earlier when the outside arc grows or the Hellcat has to climb back to its assigned height. High closing speed can strengthen an existing braking command during the return.
- **Recovery** uses lighter roll corrections and shorter upward pulses once the wingman has matched the course and is approaching from behind. Strong corrections and height recovery retain priority.

These changes apply to automatic Sport flight at side positions, including custom positions with at least 60 m lateral offset and zero fore/aft offset. The main entry assistance starts above 315 km/h leader speed. Classic, Trail and fore/aft custom guidance retain their 3.8 behavior. The neural weights, position definitions and key limits are unchanged. Manual takeover, pause and signal recovery retain priority.

A full-power F6F can still lose distance on a long outside arc. Reversals can still bring the aircraft close together. Read [TURN_TESTS.md](TURN_TESTS.md) for the measurements, limitations and an in-game test plan.

## Desktop radio

The radio starts off. Windows plays local WAV files even when the browser is closed.

1. Open **Radio** and check the number of available takes. A complete pack has **102 / 102 takes** for 34 events.
2. If recordings are missing, drag the **AI Voice** folder from the full project, or a previous Wingman folder with installed takes, onto **IMPORT_VOICES.cmd**. The importer accepts partial packs, preserves other events and backs up a previous installation under `voices/previous-…`.
3. Select a call and choose **Preview**. Enable in-flight audio, adjust the volume and save. **RADIO_TEST.cmd** plays the new event calls with manual flight when enabled. Full formation chatter runs in **LIVE.cmd**.

All available takes play in shuffled order before the next cycle. With at least two takes, a cycle never starts with the previous cycle's last recording. Preview and flight keep separate histories. Missing recordings stay silent. Manual files belong under voices/Takes/A, B or C and must be 16-bit PCM WAVs, mono or stereo, 8–48 kHz and at most ten seconds each. The phone panel has no radio controls or audio access.

### What can trigger a call

| Source | Calls |
| --- | --- |
| Windows aircraft | Damage, destruction, confirmed gun burst, missile, rocket, bomb, target lock, lock warning, incoming missile, weapon empty |
| Windows flight | Takeoff, landing, gear up, low fuel, high G, low and descending, hard bank, dive |
| Selected leader | Damage, destruction, firing, lock warning and incoming missile when observed on Windows |
| Other roster traffic | A third aircraft closing behind the moving leader. Its allegiance is unknown |

Damage does not identify an attacker. A lock warning alone cannot trigger the incoming missile call. Gunfire needs trigger input and a decrease in finite gun ammunition. The observer may miss very short bursts, unlimited ammo or events that SP2 keeps on the other machine. An empty indication applies to one weapon system. No kill credit or specific engine or wing damage is inferred.

For motion calls, a 60° bank or a descent of 25 m/s must persist for one second. Both share an 18-second cooldown with high G. A third aircraft must be closing at 12 m/s or faster from behind the leader within 800 m for at least 0.6 s. Motion works with the original roster. Other events require the updated plugin and available game properties. Flight warnings are advisory. They never steer the aircraft.

Damage, locks and more urgent warnings can interrupt routine chatter. A manual audio preview has priority while it plays. Repeated events are limited and old calls are discarded. The existing formation announcements still cover joining, forming up, changing sides, trail, losing contact, rejoining, pause and resume.

## Phone control

On the Windows panel choose **Connect phone**, select your trusted home network and enable the QR code. Scan it and accept the connection. The phone has Map, Controls and Aircraft shortcuts. The code expires in two minutes and is single-use. Use a fresh code each time you start a new session.

Access starts off. The local connection uses unencrypted HTTP. Allow private networks only in Windows Firewall and keep links and codes private. Closing a browser tab or losing the phone connection leaves Wingman running. Use **Stop AI** or **F9** to end it.

## Setup and recordings

- Use 64-bit Python 3.10 or newer. The launchers look for a shared `.venv` beside the version folders, a local `.venv` or the Windows Python launcher.
- For first setup, install BepInEx 5 x64 for Unity Mono in SimplePlanes 2 on Windows. Launch the game once, close it and run **SETUP_ACCOUNTS.cmd**. This uses the Windows .NET Framework compiler. For an empty list, check `BepInEx\LogOutput.log` for `Wingman Account Roster ready on loopback UDP 5578`.
- If the wrong leader is selected, pause with **F8**, check Aircraft, then change the selection or forget and pair again. If no inputs reach the game, check focus, key bindings and the selected Windows aircraft. Only **LIVE.cmd** sends flight keys.
- The `runs` folder holds new CSVs, text summaries and HTML replays. Drag a previous recording folder onto **IMPORT_RUNS.cmd** to copy recordings to `runs\previous` without replacing existing files. Keep logs and saved accounts private.
- Shared preferences are `Wingman-Controls\profiles.json` and `Wingman-Pairing\mac-account.txt` under the parent folder. The release contains no personal pairing, session keys or flight data.
- On a clean checkout without `controller`, **CHECK.cmd** restores the matching 3.9 copy from `app\standard.zip`. Older controllers lack the three-coordinate interface. Keep the 3.7.1 controller in its own folder.

# Wingman for SimplePlanes 2

Fly the leader on one computer. A Windows PC flies your wingman in the same multiplayer session. Pick a position in the 3D editor and hear your wingman call out in Japanese as she joins formation, changes sides or regains contact.

**[Download the project ZIP](https://github.com/reflectors02/sp-wingman/archive/refs/heads/main.zip)** · **[Join our Discord](https://discord.com/invite/qSYmSYkpuA)** · [First flight](#first-flight) · [Fubuki radio](#fubuki-radio) · [Flight tests](Wingman-3.8.1/TURN_TESTS.md)

**[▶ Watch the Wingman 3.8 demo on YouTube](https://youtu.be/60gfZ7llcuY)**

[![A Wingman 3.8 banking turn and rejoin in SimplePlanes 2, with the 3D formation editor alongside the flight](docs/wingman-rejoin.gif)](https://youtu.be/60gfZ7llcuY)

Extract the whole ZIP. Only the wingman PC needs this software. Keep the folders side by side and run one version at a time.

| Version | Choose it for |
| --- | --- |
| [3.9 experimental](Wingman-3.9/README.md) | 3.8.1 Sport guidance plus flight and combat radio calls and a [manual event test](Wingman-3.9/RADIO_TEST.md) |
| [3.8.1 experimental](Wingman-3.8.1/README.md) | Earlier Sport turn entry and lighter corrections when returning to formation |
| [3.8 experimental](Wingman-3.8/README.md) | Fubuki radio, the 3D formation editor and the previous Sport guidance |
| [3.7.1 stable](Wingman-3.7.1/README.md) | The stable controller with Sport recovery and the earlier formation panel |

## First flight

These steps use **3.8.1**. Install 64-bit Python 3.10 or newer on Windows with the `py.exe` launcher, or use a local or shared `.venv`. The Account Roster plugin uses BepInEx 5 x64 for Unity Mono and the Windows .NET Framework compiler.

1. **Check the installation.** Run `Wingman-3.8.1\CHECK.cmd`. It restores the controller and tests it with simulated inputs. Look for `Wingman 3.8.1 checks passed`.
2. **Connect the game.** If Account Roster is already working, skip this step. Otherwise install BepInEx, launch SimplePlanes 2 once, close it and run `SETUP_ACCOUNTS.cmd` in the version folder. Confirm the game folder and choose **Y** to install the plugin.
3. **Pair the aircraft.** Join a private room on both computers. With both aircraft parked, run `PREVIEW.cmd` on Windows and open **Aircraft**. Compare the Windows aircraft with the game gauges. Choose **Remember Mac** to save the leader for the next session. **Follow** lasts only for the current session. Press **F9** to end preview.
4. **Fly.** Start `LIVE.cmd` and verify the leader. For a first run, try two F6F Hellcats in **Sport** at **Trail 150 m**. Take off manually, keep the Windows game focused and give both aircraft room to maneuver. With the in-game autopilot off, release the Windows flight controls to let Wingman join.

> **F8** pauses or resumes. **F9** releases the keys and stops Wingman. Closing the browser leaves the controller running. Stop before landing or opening chat. Use automation only where permitted. You remain responsible for avoiding terrain and other aircraft. Takeoff and landing are manual.

## Fubuki radio

**Trying 3.9?** Run `Wingman-3.9\CHECK.cmd`, close SimplePlanes 2 and run that folder’s `SETUP_ACCOUNTS.cmd` even if you already have the previous plugin. Use [RADIO_TEST.cmd](Wingman-3.9/RADIO_TEST.md) to check events on both aircraft without automatic flight or voice generation. Remote event availability still needs multiplayer testing.

The [3.9 generator](Wingman-3.9/Irodori/README.txt) adds [72 Japanese lines](Wingman-3.9/Irodori/Dialogue.txt) for 24 events. Import the original **AI Voice** folder and your locally generated **Irodori/Output** folder with the 3.9 importer for up to 102 takes.

### Original formation calls in 3.8.1

The download includes **30 AI-generated Japanese recordings**. Open `AI Voice\Output\Audition.html` locally to listen before setup, or [read the bilingual script](AI%20Voice/Dialogue.txt). Playback needs no Irodori installation.

1. Drag the **`AI Voice`** folder onto **`Wingman-3.8.1\IMPORT_VOICES.cmd`**. The importer finds the three sets in `Output\Takes`.
2. Run `Wingman-3.8.1\PREVIEW.cmd` and open **Radio** beside **Connect phone**. Look for **30 / 30 takes**.
3. Choose **Left wing** and press **Preview** three times, letting each take finish. You'll hear all three versions, including the one where Fubuki catches herself saying “to port.”
4. Select **Enable in flight**, set the volume and click **Save settings**. Press **F9** to end preview, then start `LIVE.cmd`.

Each call plays all three takes in random order before reshuffling. The next round starts with a different take. Preview has its own history. During flight, the radio tries to pair pause and resume lines so the two halves of a joke stay together.

[Radio setup and custom WAVs](Wingman-3.8.1/README.md#desktop-radio) · [Optional voice generation](AI%20Voice/README.txt)

## Formation and controls

**Left** and **Right** rotate with the leader. **Trail** follows the route the leader actually flew. In 3.8 and later, **Custom** lets you set a fixed offset relative to the leader's current heading and altitude. A custom point straight behind the leader can cut across a turn that Trail would follow.

The panel measures **slot error** from the selected target. At **Right 100 m**, a wingman exactly 100 m to the right, level and abeam, has zero slot error.

| Windows shortcut | Action |
| --- | --- |
| F4 | Switch Classic / Sport |
| F5 / F6 / F7 | Move left / into trail / right |
| F8 / F9 | Pause or resume / stop and save |
| A / D | Roll left / right |
| W / S | Nose down / up |
| Shift / Ctrl | Increase / decrease throttle |

## Replays and phone control

After **F9**, open the latest HTML replay in the active version's `runs` folder. The text summary and CSVs show aircraft response and control inputs.

For a second screen, use **Connect phone** on the Windows panel and scan the single-use QR code within two minutes. Use a trusted private network because the connection uses unencrypted HTTP. Keep the QR link, account fingerprint and flight logs private. Radio playback and controls stay on the Windows PC.

## How it works

Wingman reads multiplayer telemetry and sends timed keyboard input to the Windows game. If the leader disappears, it can hold course on local telemetry and rejoin once both aircraft are verified. Loss of local telemetry releases the keys.

Sport uses a small neural network to estimate the leader's next second of turning for side and custom positions. If the weights are unavailable, the controller falls back to a linear forecast. Hard reversals, steep maneuvers and outside turns at full throttle can still open gaps.

The [3.8.1 flight checks](Wingman-3.8.1/TURN_TESTS.md) compare 3.8 and 3.8.1 on recorded leader paths with simulated wingmen. The [3.8 results](Wingman-3.8/TURN_TESTS.md) cover the earlier changes. The [training notes](lab/README.md) cover the earlier forecast experiments.

[Formation logic](Wingman-3.8.1/app/formation_core.py) · [SimplePlanes integration](Wingman-3.8.1/app/tight.py) · [Adapting another game](examples/README.md)

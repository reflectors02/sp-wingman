# Wingman for SimplePlanes 2

**Fly one plane. Let a second computer fly in formation with you.**

Wingman is an experimental multiplayer controller for SimplePlanes 2. Pair your lead aircraft once, take off manually on both computers, and let go of the Windows controls. The wingman catches up and settles into position. You can change sides or spacing from your phone while the game stays in focus.

**v3.4 · Coordinated Turns** &nbsp; · &nbsp; [Setup](#setup) &nbsp; · &nbsp; [First flight](#first-flight) &nbsp; · &nbsp; [Controls](#controls) &nbsp; · &nbsp; [Flight logs](#flight-logs)

## Flying in formation

Turn right with your wingman on the left and it has to fly a longer arc than you do. Copying your inputs would leave it behind. Wingman watches both aircraft and works out its own roll, pitch, and throttle commands.

| Position | What the wingman follows |
| --- | --- |
| **Trail** | Your recent flight path. At 200 m spacing, it aims 200 m back along your route, matching your altitude there. |
| **Left or Right** | A point beside you at your current altitude. It adjusts speed as it moves between the inside and outside of turns. |

In **Sport**, v3.4 looks ahead along your recorded path to anticipate turns. It measures how fast the Windows plane rolls, pulls while banked, and starts leveling the wings before the turn ends. Sharp reversals and diving turns can still pull it out of formation.

## How it works

Only the Windows PC runs Wingman. A read-only C# plugin reports aircraft motion to a local Python controller. The controller sends timed key presses to the foreground game, measures how the plane responds, and adjusts its next input. This loop uses the Python standard library and needs no model training.

```mermaid
flowchart LR
    G[Windows game] -->|Aircraft motion| R[Account Roster]
    R -->|Local UDP| C[Python controller]
    C -->|Flight keys| G
    P[Browser or phone] -->|Formation settings| C
    C -->|Live positions| P
```

The leader runs the regular game. The **Remember Mac** button gets its name from the original two-computer setup. It remembers the pilot by Steam account, so it can recognize the same player after an aircraft swap.

## Setup

On the Windows PC, use **64-bit Python 3.10+** and the Windows .NET Framework compiler. Install [BepInEx 5 x64](https://github.com/BepInEx/BepInEx/releases) for Unity Mono in the SimplePlanes 2 game folder. Launch the game once, then close it. If you already have a working BepInEx Mono installation, keep it.

Keep all three folders side by side. **The 3.4 add-on needs both supporting folders.**

| Folder | Role |
| --- | --- |
| `Wingman-3.4-Turns` | Launchers, coordinated turns, and phone support |
| `Wingman-3.0-Pairing` | Account Roster plugin and saved leader |
| `Wingman-v272` | Base flight controller, keyboard input, and replays |

From their parent folder, run these commands in PowerShell. Skip the first line if you already have a compatible `.venv`.

```powershell
py -3 -m venv .venv
.\Wingman-3.4-Turns\CHECK.cmd
```

When you see **Wingman 3.4 checks passed**, run the plugin installer.

```powershell
.\Wingman-3.0-Pairing\SETUP_ACCOUNTS.cmd
```

Confirm the folder containing `SimplePlanes 2.exe` and choose **Y**. The installer builds `WingmanAccountRoster.dll` locally. You can skip the older Roster, Probe, and Pair installers.

## First flight

Start in a private room. Only use Wingman where the host allows automated controls. Run one launcher at a time from **`Wingman-3.4-Turns`**.

1. **Preview.** Spawn both planes and leave them parked. Run `PREVIEW.cmd` to see live data without sending keys.
2. **Pair.** Check the Windows row against the PC gauges. Under **Mac pairing**, choose the leader and click **Remember Mac**. Wait for **Saved Mac matched**, then press **F9** to end preview.
3. **Go live.** Run `LIVE.cmd`. Try two F6F Hellcats in **Sport** with **Trail** set to **200 m**. Check the bindings below, disable the Windows plane's in-game autopilot, and refocus the game.
4. **Join.** Fly the leader steadily, then take off on Windows. The 2.7.2 base requires at least 45 m from other planes for initial activation. Once the checks pass, release the Windows controls for 1.5 seconds. No precise lineup is needed.

> [!IMPORTANT]
> **F8** pauses or resumes. **F9** releases the keys and stops Wingman. Closing the browser leaves it running. Stop before landing or opening chat. Wingman has no automatic takeoff, landing, terrain detection, or collision avoidance.

## Controls

| Windows keys | Action |
| --- | --- |
| **F4** | Switch between Classic and Sport |
| **F5** / **F6** / **F7** | Left / Trail / Right |
| **F8** / **F9** | Pause or resume / Stop |
| **A** / **D** | Bank left / right |
| **W** / **S** | Nose down / up |
| **Shift** / **Ctrl** | Increase / decrease throttle |

The panel shows both aircraft and the target position. The 2.7.2 base offers 60–300 m spacing in 10 m steps. Click-to-place positions and relative altitude controls depend on the installed base.

**Taking over.** Wingman yields to manual input. Release the controls to rejoin, or press **F8** to stay in manual control.

**Losing the leader.** With fresh Windows data, Wingman tries to hold heading, altitude, and speed. If local data goes stale, it releases its keys. It rejoins automatically once it verifies both aircraft and their motion.

### Phone control

On the PC panel, select **Connect phone → Enable & show QR**. Scan on the same trusted home network and tap **Connect to Wingman** within two minutes. Pair again when switching from preview to live.

Phone access starts off and uses unencrypted HTTP. Keep the QR code and link private. Never expose the port to the internet.

## Flight logs

Open the newest HTML replay in `Wingman-3.0-Pairing/run_paired/`. Choose **Follow aircraft** and **3D slot error**. Slot error measures distance from the requested position. At a perfect 200 m trail, the error is zero.

For a bug report, include the replay time, aircraft, formation, and spacing. The matching text summary, flight CSV, and `-inputs.csv` help distinguish a late command from a slow aircraft response. Review logs before sharing and keep the saved account fingerprint in `mac-account.txt` private.

<details>
<summary>Troubleshooting</summary>

- **Empty aircraft list.** Check `BepInEx/LogOutput.log` for `Wingman Account Roster ready on loopback UDP 5578`. If missing, close the game and rerun `SETUP_ACCOUNTS.cmd`.
- **Wrong base version.** Check `Using controller` in the console. Drag the desired base folder onto `CHECK.cmd`, then onto the 3.4 launcher.
- **Wrong pilot.** Pause with **F8**. Use **Forget** to clear the saved account and pair again. **Follow** selects a temporary leader.
- **No input.** Confirm you started `LIVE.cmd`, check the Windows row and key bindings, and bring the game back into focus.

</details>

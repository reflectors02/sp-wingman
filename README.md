# Wingman for SimplePlanes 2

Fly the leader on one computer. A Windows PC flies the second aircraft in formation using the game's multiplayer telemetry and timed keyboard input. Only the Windows PC needs Wingman.

**[3.7.1 stable](Wingman-3.7.1/README.md)** · **[3.8 experimental](Wingman-3.8/README.md)** · **[Replay results and training](lab/README.md)** · **[Adapting another game](examples/README.md)**

**[Wingman 3.8 ZIP](Wingman-3.8.zip)** includes an optional [desktop radio](Wingman-3.8/README.md#desktop-radio). Drop the existing `Output\Takes` folder onto `IMPORT_VOICES.cmd` to shuffle three recordings per call. Audio stays local.

## First flight

Choose one version to run. Keep the two releases in separate folders and stop the active session with **F9** before switching.

1. Use 64-bit Python 3.10+ on Windows. Run `CHECK.cmd` inside the chosen version. On a fresh install, this builds the local controller from the bundled standard files. It tests the planner, simulated input and pairing without sending game keys.
2. For a new game connection, run `SETUP_ACCOUNTS.cmd` in that folder. The C# plugin needs BepInEx 5 x64 for Unity Mono and the Windows .NET Framework compiler.
3. In a private room, start `PREVIEW.cmd` with both aircraft parked. Verify the local gauges and choose the leader with **Remember Mac**. The name comes from the original two-computer setup. Press **F9** to end preview.
4. Start `LIVE.cmd` and select **Sport**. Try two F6F Hellcats at **Right 100 m** or **Trail 150 m**. Take off manually on both computers, keep the Windows game in focus and release the Windows flight controls. Allow room to join.

Use automated controls only where permitted. Wingman yields to manual input. **F8** pauses or resumes. **F9** releases the keys and stops the session. Closing the browser leaves the controller running. Stop before landing or opening chat. There is no automatic takeoff, landing, collision avoidance or terrain detection.

| Key | Control |
| --- | --- |
| F4 | Classic or Sport |
| F5 / F6 / F7 | Left / Trail / Right |
| A / D | Roll left / right |
| W / S | Nose down / up |
| Shift / Ctrl | Increase / decrease throttle |

## What tighter formation means

Slot error is the 3D distance from the requested position. At exactly 100 m to the right, level and abeam, Right 100 m has **zero** error. Side positions rotate with the leader. Trail follows the earlier path by distance. Installations that already support custom map positions and relative height keep those features.

Sport uses the wingman's actual travel direction, measured roll response and estimated slot velocity to coordinate bank, pitch and throttle. A 12-unit neural network estimates the leader's next second of turning for side and custom positions. It uses only recent course changes and can move the turn estimate by at most 3°/s. Trail keeps its path preview. The controller runs on the Python standard library with a linear fallback if the weights are missing or invalid.

The [offline comparison](lab/README.md) uses recorded leader paths and a simulated follower. Hard reversals, steep vertical maneuvers and full-throttle outside turns can still open large gaps. Live verification is outstanding.

## Recording and phone access

After **F9**, open the most recent HTML replay in the active version's `runs` folder. The matching text summary, main CSV and `-inputs.csv` help distinguish an aircraft response from a command. When the leader disappears, Wingman can hold with fresh local telemetry and rejoin once both aircraft are verified. Loss of local telemetry releases the keys.

For a phone or second browser, use **Connect phone** on the PC and scan the single-use QR code within two minutes. Phone access starts off. Use only a trusted private network, as the connection uses unencrypted HTTP. Keep the QR link, account fingerprint and flight logs private.

## Developers

The [formation director](Wingman-3.8/app/formation_core.py) takes motion and slot data in metres and seconds. It returns bank, turn rate, climb and horizontal pace. [SimplePlanes integration](Wingman-3.8/app/tight.py) supplies the live slot and keeps joining, keyboard scheduling and telemetry checks with the installed game controller. A [second adapter example](examples/formation_bridge.py) runs from JSON lines or synthetic data. Brick Rigs still needs a verified telemetry source and control backend.

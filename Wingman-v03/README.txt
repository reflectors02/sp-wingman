WINGMAN 0.3    |    First flight telemetry test
SimplePlanes 2 for Windows x64, single player, one aircraft

The goal is to verify that we can read the flight state and the game's own
control axes. You fly the aircraft. This test never sends flight commands,
captures the keyboard or mouse, or connects the two machines. Nothing is
uploaded. Leave your laptop off for now.

SETUP
1. Extract the ZIP to the existing Wingman-3080 directory. Wingman-v03
   goes beside Wingman-v02 and the shared .venv. No pip installs needed.
   SELF_TEST.cmd checks the receiver with simulated packets, without SP2.
2. If NethLogger 7.3 already works, skip the plugin setup below. Close its
   normal listener and use USE_NETHLOGGER.cmd instead of START_V3.cmd.
   The first 47-field stream on 127.0.0.1 UDP 5555 is expected.
3. Otherwise open the SimplePlanes 2 installation directory from Steam
   (Manage > Browse local files). Find SimplePlanes 2.exe.
   Use an existing working BepInEx Mono setup if present. For a clean game,
   get BepInEx 5 Windows x64 from the official release page below. Extract
   its contents beside the game EXE. Run the game once and exit. Check for
   BepInEx/LogOutput.log and BepInEx/core/BepInEx.dll. Do not mix loaders,
   replace an existing loader, or use IL2CPP. If a different mod loader or
   winhttp.dll is already present, check that installation before proceeding.
4. With the game closed, double-click SETUP_V3.cmd. Paste the full game
   directory at the prompt. Verify the output location, then type Y.
   It uses the Windows .NET Framework compiler and the installed game's
   assemblies. It installs only BepInEx/plugins/WingmanProbe/WingmanProbe.dll.
   No DLLs or game files are bundled. The script also recognizes a standard
   BepInEx 6 Mono layout. It will stop if it finds an existing probe DLL.
   To uninstall this probe, exit the game and remove that DLL.
5. Restart the game. Start a solo flight with a simple, stable aircraft.
   Once airborne, double-click START_V3.cmd and return to the game.
   The plugin sends data only to 127.0.0.1 UDP 5563. No router setup or
   network permissions for other machines are required.

60-SECOND MANUAL TEST
Use your current flight bindings. Keep the same plane and camera.
   0-10  Hold a steady course.
  10-25  Bank gently left, level off, then right. Return to level.
  25-40  Pitch up slightly, level out, then lower the nose.
  40-55  Increase throttle, then reduce it to roughly the starting setting.
  55-60  Straighten out. Let the receiver finish.
The timer starts with the first valid aircraft sample and uses wall time.
Keep the game focused and unpaused. Ctrl+C in the receiver saves a partial log.

RESULTS
Look in run_v3 for a timestamped TXT summary and matching CSV. They include
only numerical game telemetry and diagnostics. Check that position, pitch,
bank, throttle, roll input and pitch input vary during the matching actions.
Start with the TXT summary and keep the CSV to fit response curves later.
Values are raw. Axis directions, units, global coordinate alignment across
clients and the response of the controls still need verification. The speed
column is the magnitude of Velocity. An empty field means unavailable. A
zero can also be a missing value in the optional third-party NethLogger path.

TROUBLESHOOTING
No valid packet for two minutes ends the receiver. Restart it when ready.
Waiting for plugin     Check BepInEx/LogOutput.log for Wingman Probe.
Plugin online          Unpause, enter a solo flight, use one active plane.
Missing values         Keep the TXT summary with the game and loader versions.
Address in use         Close other viewers or another instance of the receiver.
Build errors           Keep the first compiler error and BepInEx version.
Repeated flights       Run START_V3.cmd again. Each flight gets new files.

References
https://github.com/BepInEx/BepInEx/releases/tag/v5.4.23.6
https://docs.bepinex.dev/articles/user_guide/installation/
https://github.com/nethereal/NethLogger (optional protocol and game field names)

Compatibility status
The receiver was tested with synthetic loopback data. Build path checks use
mock files. The plugin has to compile locally against your game and must be
validated in flight. This is a prototype. No v0.2 weights are modified.

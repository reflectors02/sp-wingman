Wingman | Control profiles
--------------------------
Extract this archive under Wingman-3080, beside Wingman-v02 and Wingman-v03.
Double-click OPEN_CONTROLS.cmd to load your existing v0.2 run into a new
My-Controls.html dashboard. The launcher reads run_v2/dashboard.html and
leaves the original files untouched. It uses the existing parent .venv.
The included Wingman-Controls.html works independently with the CPU example
if the parent interpreter or your dashboard is unavailable.

Use the Profile menu to change games while flying the orange leader.
Hold Shift to increase throttle and Ctrl to decrease it for SimplePlanes 2.
Use W and S for Brick Rigs. Release to keep the selected power. The ramp
rate is 35 percentage points per simulated second for this demo only.
SimplePlanes 2 uses W for nose down and S for nose up. Brick Rigs keeps
Down Arrow for pitch up and Up Arrow for pitch down. A/D are editable
bank placeholders on both profiles. In a browser, Ctrl+W may close the
tab. For simultaneous power reduction and nose down, use the on-screen
Throttle - button with W, or rebind Ctrl for the browser demo.
Yaw is unassigned. The v0.2 flight model does not simulate rudder input.
The keyboard labels use physical key positions on a US keyboard.

Open Change bindings to set your own keys. Clear the old action first
if reusing a key. Profiles switch independently. Browser shortcuts can
take priority, especially Ctrl+W. Use on-screen buttons for those cases.
Pause and switch clear held keys. The throttle setting persists until
you change it or restart the flight. Browser storage is local to the page
and may be unavailable for local files. Use Export JSON to keep a copy.

To reuse changes in Python, replace this folder's profiles.json with
your exported version. Import the same JSON when moving to another page.
Browser edits do not automatically overwrite local files.

From Python in this directory
    from bindings import Bindings
    keys = Bindings()
    keys.select("Brick Rigs")
    print(keys.keys(throttle=1))           # {'KeyW'}
    print(keys.axes({'KeyS'})['throttle']) # -1

This is an input mapping module and v0.2 browser simulator. It only reads
input inside the active browser page. It does not send keystrokes to other
applications, connect to a game or change the v0.3 telemetry installation.
Both profiles use the same simulation. Changing key names requires no
training. Actual flight physics and telemetry still vary by game.

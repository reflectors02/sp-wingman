FUBUKI  /  Japanese radio for Wingman 3.8

The project includes 30 ready-to-play WAVs. Irodori is optional.
Each of the ten calls has three takes in Output\Takes.

    A    Standard
    B    Brief
    C    Playful

Use the included recordings

1. Run CHECK.cmd in Wingman-3.8. On the first run it restores the controller.
2. Drag the AI Voice folder onto Wingman-3.8\IMPORT_VOICES.cmd. You can
   also double-click the command and select the Output or Takes folder.
3. Start PREVIEW.cmd in Wingman-3.8. Open Radio on the Windows panel
   and confirm that it shows 30 / 30 takes.
4. Select a call and press Preview three times. Let each clip finish.
   Each take should play once. The next round starts with a different take.
5. Choose Enable in flight, adjust the volume and click Save settings.
   Press F9 to stop preview, then start LIVE.cmd for your flight.

Preview and flight shuffle separately. Radio check is manual. The other
nine calls respond to flight events. Pause and resume try to use matching
takes when available. The installed recordings live in the version folder
under voices\Takes. Importing a replacement backs up the previous set
under voices\previous-… and leaves the source recordings alone.

Listen without the game

Open Output\Audition.html in a local browser to compare takes with Japanese
text and English translations. Select a card to play it. Play set runs through
your choices. Press Escape to stop. Dialogue.txt lists all 30 lines.

Some generator labels still say 3.7. The Sora and Miyabi exports, including
Output\Fubuki-Sora.zip, contain ten selected clips for the older single-take
radio. Wingman 3.8 uses the A, B and C folders directly. Choosing a card in
the audition page has no effect on the in-flight shuffle.

Generate a different set (optional)

Use Python 3.10+ and speech.cpp with a cached Irodori v5 model. The generator
targets speech.cpp v0.20.1 and uses the Python standard library. The voice
model runs only during generation. You can edit lines.json in UTF-8. Each
row contains Japanese text, an English translation and an acting direction.
Only the Japanese dialogue is spoken.

Work in a separate copy if you want to keep your changes private. The
repository tracks files in AI Voice, including generated output. Keep
personal reference recordings and new exports outside the repository.

To use your own voice reference, drag a clean WAV you have permission to use
onto GENERATE.cmd. Aim for 6–12 seconds of natural Japanese from one speaker.
Double-clicking the launcher uses fubuki.wav beside the script if present.
Without a reference, PDD4 creates an original speaker sample and reuses it
across the set. MF requires a reference.

The default run refreshes Output. To preserve the supplied recordings, use
a different output folder. For example, in Command Prompt from AI Voice, run

    python fubuki.py --reference "D:\Voices\speaker.wav" --output "D:\MyRadio" --open

When generation finishes, drag D:\MyRadio\Takes onto IMPORT_VOICES.cmd.
Keep all three take folders together. If a run stops, repeat it with the
same settings to reuse completed recordings in that output folder's cache.

Engine setup

   The launcher looks for Wingman's Python environment and then py or python.
   It checks these locations for speech.exe under your Windows account

       %USERPROFILE%\Amadeus\runtime\tools\irodori
       %USERPROFILE%\Amadeus\speech
       %LOCALAPPDATA%\Programs\speech.cpp\current
       the speech subfolder of this kit, then this kit, then PATH

   The engine runs in a private worker process. You do not need Amadeus
   running. Close other GPU applications if memory is tight. The script
   checks the model cache and prefers PDD4. It respects SPEECH_MODEL_DIR.
   There is no need to move your model or replace any Amadeus reference.

   To inspect the dialogue without generating audio, run

       python fubuki.py --list

   To set an engine path or use the CPU, run one of these commands

       python fubuki.py --speech "D:\speech\speech.exe" --output "D:\MyRadio" --open
       python fubuki.py --device cpu --output "D:\MyRadio" --open

   Set IRODORI_SPEECH to the full speech.exe path to override detection.
   Use --voice-seed for a different original speaker when no WAV is supplied.
   Use --seed to vary the delivery. Check the audio by ear for misread words.

   Worker protocol and model options
   https://github.com/nyosegawa/speech.cpp/blob/v0.20.1/docs/worker.md
   https://github.com/nyosegawa/speech.cpp/blob/v0.20.1/docs/models/irodori-tts.md

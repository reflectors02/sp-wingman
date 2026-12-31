FUBUKI  /  Japanese radio for Wingman 3.7

Generate 30 original Japanese lines on Windows with your Irodori installation.
Each event has three choices. A is earnest, B is brief, and C is playful.
Try C for the radio check, left wing, pause and resume. Use B for frequent
position changes if you want the radio to clear quickly.

1. Generate
   Extract the full kit to a writable folder. Keep its files together.
   Use Python 3.10+ and speech.cpp with a cached Irodori v5 model. This
   script targets speech.cpp v0.20.1. No extra Python packages are needed.

   If you have a voice reference, drag a WAV you have permission to use onto
   GENERATE.cmd. Aim for 6–12 seconds of clear, natural Japanese from a single
   speaker. Avoid background music, effects, long pauses and overlapping voices.
   You can also put it beside the script as fubuki.wav and double-click GENERATE.cmd.

   Without a reference, double-click GENERATE.cmd. With PDD4, the script
   generates one original speaker sample and reuses it for all 30 calls.
   This provides a consistent casting starting point. It cannot guarantee a
   match to a particular performance. MF requires a reference WAV. The kit
   contains original dialogue, no cast recording, and no model weights.

2. Listen
   When the run finishes, Output\Audition.html opens in your browser. You can
   also open it directly. Each card selects and plays one take. The top
   buttons switch all ten lines to A, B or C. Play set runs through your
   choices. Press Escape to stop. Choose Sora or Miyabi, then Export 10 WAVs.
   Save the ZIP before closing the page. The selections reset when reopened.

   For all A takes, use the generated Output\Fubuki-Sora.zip directly.
   For a manual mix, copy your ten choices from Output\Takes\A, B and C.

3. Use in Wingman
   Close Wingman. Back up any existing custom recordings for the chosen slot.
   Extract the exported ZIP into the Wingman folder containing CHECK.cmd.
   The expected layout for Sora is

       Wingman\CHECK.cmd
       Wingman\voices\sora\test.wav
       Wingman\voices\sora\join.wav
       ... and eight more WAVs in that same folder.

   Avoid an extra Fubuki-Sora folder inside Wingman. For Miyabi the folder is
   Wingman\voices\miyabi. Run PREVIEW.cmd, open Radio, select the same slot
   and press Preview. Enable radio and Save. Preview plays the check only.
   The nine flight events play during a live flight when the detector fires.

   Wingman 3.7 uses one custom WAV per event. The selector still shows Sora
   or Miyabi, and the panel shows the event name for custom clips. There is
   no automatic rotation. The bilingual text is on the audition page.
   To restore the default recordings, move the custom clips out of the slot.
   Neither the generator nor the exported ZIP changes controller code.

Editing and troubleshooting
   Read the full bilingual script in Dialogue.txt. Edit lines.json to change
   what is rendered. Each event contains three rows in A, B, C order.
   Each row contains Japanese dialogue, an English gloss and a Japanese acting
   direction. Irodori gets only the Japanese with the direction passed as a
   separate option. The English is displayed only. Save the JSON as UTF-8.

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

   Example commands from this folder in a Windows terminal

       python fubuki.py --list
       python fubuki.py --reference "D:\Voices\my reference.wav" --open
       python fubuki.py --speech "D:\speech\speech.exe" --open
       python fubuki.py --device cpu --open
       python fubuki.py --model "D:\models\irodori-v5.gguf" --open
       python fubuki.py --voice-seed 876 --output "NewSpeaker" --open
       python fubuki.py --seed 282 --output "NewTakes" --open

   Set IRODORI_SPEECH to your full speech.exe path to override detection.
   Use --voice-seed for a new original speaker when no WAV is supplied.
   Use --seed to change the delivery. On a failed run, retry with the same
   options to reuse finished takes in Output\cache. Existing generated
   outputs in a given output folder are refreshed when the run succeeds.
   Preserve favorite mixes in separate ZIPs. Cached WAVs are local, and the
   audition page embeds the 30 rendered takes. The export contains only the
   ten selected WAVs. Check the audio by ear for any misread words.

   For the worker protocol and model options, see
   https://github.com/nyosegawa/speech.cpp/blob/v0.20.1/docs/worker.md
   https://github.com/nyosegawa/speech.cpp/blob/v0.20.1/docs/models/irodori-tts.md

FUBUKI  /  Wingman 3.9  /  Flight and combat calls

24 new events, three Japanese takes each. These complement the ten original
radio events. Fubuki calls the formation leader 司令官, as in the first pack.
Read Dialogue.txt for all 72 lines with English translations. Some calls
depend on which events the game reports for your plane or the leader.

1. Match your existing voice

   If the first pack used a reference, drag that same clean WAV onto
   GENERATE.cmd. You can also place it here as fubuki.wav and double-click
   GENERATE.cmd. To reuse a previously generated speaker, drag the original
   kit's Output\cache\original-*.wav onto GENERATE.cmd. Use a single-speaker
   reference you have permission to use, preferably 6–12 seconds long.

   Without a WAV, double-click GENERATE.cmd to make a synthetic speaker.
   PDD4 supports this. MF requires a reference. This kit uses the original
   voice prompt and seed. Reusing the exact WAV gives the closest match.

   Requirements are Python 3.10+ and a local speech.cpp installation with
   a cached Irodori v5 model. The generator targets the speech.cpp v0.20.1
   worker protocol. It contains no recordings, model weights or downloads.

2. Listen

   Output\Audition.html opens after a successful run. Pick a card to listen.
   Play set auditions one take per event. Press Escape to stop. Your choices
   here only change the preview. Wingman rotates among all imported takes.

   A is standard, B is brief and C is more expressive. Give the hard turn,
   takeoff and leader damage calls a listen before importing.

3. Add the calls to Wingman

   Close Wingman. Drag Output\Takes onto IMPORT_VOICES.cmd one folder above
   this one. Existing formation calls are kept. To bring them over from 3.8,
   drag the previous voices\Takes folder onto the same command.
   Run PREVIEW.cmd, open Radio and test a call. Enable the radio and save.

   Import only what you want by copying your picks into a separate folder
   with A, B and C subfolders. Preserve each exact filename and take letter.
   Drag that folder onto IMPORT_VOICES.cmd.

Editing and rerunning

   Edit lines.json to change a line. Each event has three rows in A, B, C
   order, each with Japanese, an English gloss and a delivery instruction.
   The generator reuses completed takes from Output\cache when the model,
   reference and synthesis settings match. After an interruption, run the
   same command again. Each successful WAV is saved as it finishes.

   From this folder in a Windows command prompt, try a few events first.

   py -3 fubuki.py --events bank dive damage --takes A C --output Sample --open

   To redo one take with another performance seed, use

   py -3 fubuki.py --events leader_damage --takes B --seed 2134 --open

   The audition page shows only the most recent run. Other WAVs remain
   under Output\Takes. Use a new --output folder for an isolated run.
   Import the corresponding Takes folder again after changes.

   If speech.exe is elsewhere, pass --speech "D:\path\to\speech.exe".
   For a local GGUF, use --model "D:\path\to\model.gguf".
   For a reference on the command line, use --reference "D:\voice.wav".
   If GPU memory is low, try --device cpu. Keep WAVs, the audition page
   and cache private. The page embeds the rendered audio.

# Voice

Two levels. `--master-only` is the default: free, no account, it cleans and levels the recorded voice. Re-voicing
with ElevenLabs is optional, for people who already use it; everything below about speech-to-speech applies only then.

## Why speech-to-speech

The aim is the person's own voice, as if recorded on a good microphone in a quiet room. Two ways to get there:

- Text-to-speech from a transcript: clean, but the timing is new. Words land up to a second early or late, and on a
  face that is visible at once.
- Speech-to-speech: the real recording goes in, the same performance comes out in the cloned voice. Every syllable
  stays where it was. Measured drift is normally 0 to 10 ms.

So `voice.py` uses speech-to-speech with the person's **own** cloned voice (they create it in their ElevenLabs
account and put its id in the settings file). Re-voicing someone with another person's voice is not what this is for.

## What the tool does

1. Takes the sound out of the video. The cache is keyed by the sound itself, so a re-export with the same recording
   (a new zoom, a fixed frame) costs nothing the second time.
2. Speech-to-speech. Recordings over about four minutes are cut at silences into pieces and joined again at exactly
   the original length.
3. Checks lip sync against the original.
4. Masters the voice: rumble out, harsh S sounds down, a little warmth and presence, gentle compression, then a
   measured gain to the loudness target (default -16 LUFS) with peaks caught at -1.5 dBTP.
5. Splits the original soundtrack into old voice and everything else (Demucs), and uses the "everything else" as the
   bed under the new voice. Outside the speech, the original sound is used untouched, so an opening or closing sound
   stays exactly as it was.
6. Mixes and writes the file. The picture is copied bit for bit.

`--master-only` does step 4 on the existing voice and nothing else. It is free and often enough for a decent
microphone in a quiet room.

## Reading the report

Good: lip sync 40 ms or less (usually 0 to 10), loudness within 0.3 of the target, true peak at or under -1.5, lengths
equal (the output may be one frame shorter), "picture untouched: yes".

## Cost and care

- About 11 credits per second of sound at the time of writing; `--estimate` prints the number. Their plan may differ.
- Always estimate first and get a yes. For a batch, give the total.
- The key is read from `ELEVENLABS_API_KEY` or `~/.config/elevenlabs/api_key`. Never print it, never put it in a
  command you show.

## When it fails

| What you see | What it means |
|---|---|
| HTTP 401 with `quota_exceeded` | out of credits. Stop and say so; finished pieces are kept |
| HTTP 401 otherwise, 403 | wrong key, or the voice id is not in this account |
| HTTP 429, 5xx | busy. The tool waits and retries by itself |
| lag over 40 ms | look at the video before delivering; re-run that piece |
| the first run sits at "splitting" for many minutes | Demucs is downloading its model once. Not a hang |
| music sounds thin under the voice | the split took part of the music for voice; try `--master-only` |

# Practice plan

The booth began as a tool for narrating videos. It should also help you rehearse a presentation, and later show how your pronunciation changes over time.

## The practice ladder

Choose how much to practice (a line, a section or the whole talk) and how much help you get. A section is the run of cues under one `##` heading.

| Step | What you do | What it trains |
|---|---|---|
| 1. Listen | Hear the section while the booth follows along in the text | Flow and phrasing |
| 2. Repeat | Hear a line, then say it in the gap that follows | Sounds and pitch |
| 3. Read together | Speak along with the model, text visible | Pace and pauses |
| 4. Shadow | Follow about half a second behind, then again with the text hidden | Rhythm and intonation |
| 5. Solo | Record without the model, then compare | Doing it unaided |
| 6. Full run | Give the whole talk against the clock, with keywords only | Delivery |

After a full run, mark the weak spots and take those back to step 2 or 4.

Shadow 15 to 30 seconds at a time. Finish with a solo take, because it is easy to sound good while leaning on the model. Slow the model down if you need to, but return to full speed soon. Slowed speech distorts the rhythm.

## Phases

### 1. Section playback (done)

- Play every line in a section as one piece, with pauses between lines.
- Show and highlight the line being spoken. Picking another line in the section jumps to it.
- Loop a line or a section, and change the speed without changing the pitch.

The joined lines flow well enough to copy. Keep rendering one line at a time so changing a line only costs us one new reading.

### 2. Repeat and shadow (done)

- Leave a gap after each line for repeating it.
- Record while the model plays. This needs headphones, or the microphone picks up the model.
- Hide the text.
- Play the model in one ear and the recording in the other.
- Compare pause positions and phrase lengths with the model on this machine.

The booth records the model and microphone on separate channels of one stereo file. It compares the length and pauses of each line. For shadowing it estimates how far behind the model you are. For repeats it listens in the gap after each line.

Section recordings stay in `practice/`, apart from video takes. Each WAV has a JSON file with the date, step, speed, voice, cue times, original text, any spoken overrides and the timing comparison.

### 3. Practice log

- Extend the recording details we save for repeats and shadowing to solo takes. Keep the original text and target reading so editing a cue won’t change the record of what you practiced.
- Save each diagnosis. It currently disappears when the page reloads.
- Ask for issues in a fixed form: type (vowel length, doubled consonant, pitch, rhythm, misread kanji), phrase and suggestion. They can then be counted.
- Keep shadowed recordings separate from solo ones in any measure of progress.

The log stays in the booth folder next to the recordings.

### 4. Full run

- Make one continuous recording while stepping through the cues.
- Show the elapsed time against a target, and the time spent on each section.
- Play back any cue from the run, and send weak ones back to practice.
- Show keywords or notes in place of the script.

### 5. Pronunciation over time

- Show the problems that keep coming back.
- Build short drills from the phrases that went wrong, and test them again days later.
- Record a fixed set of lines every month as a fair comparison.

A diagnosis is a model's opinion and can change between runs. Treat something as a pattern only when it appears in several takes.

## Decisions

- Presentations can be in Japanese or English. Only Japanese needs pronunciation practice.
- Play recordings with Drier processing by default when the audio tools are installed. Light and Raw are available from the same menu. Keep the original recordings on disk.
- Keep the pauses between individually rendered lines. There’s no need to render a whole section in one pass.

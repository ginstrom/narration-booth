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

### 3. Practice log (done)

Each solo take has a JSON file next to the WAV. It keeps the original line, target reading and voice so you can still check the take after you edit the script. For older takes we only know what the script said when you first asked for a diagnosis.

The booth saves each diagnosis with the date and model. Astra gives the phrase and a suggestion for each issue it flags under vowel length, doubled consonant, pitch, rhythm or misread kanji. Other observations go in the summary.

Solo, repeat and shadow recordings each have their own step in the log. When we measure progress, compare solo takes with other solo takes and count each take once, even if you asked for several diagnoses.

### 4. Full run (done)

- Make one continuous recording while stepping through the cues.
- Show the elapsed time against a target, and the time spent on each section.
- Play back any cue from the run, and send weak ones back to practice.
- Show keywords or notes in place of the script.

### 5. Pronunciation over time (done)

- Show the problems that keep coming back.
- Build short drills from the phrases that went wrong, and test them again days later.
- Record a fixed set of lines every month as a fair comparison.

**Progress** groups diagnosed solo takes by recording month. Only the latest diagnosis counts, and each issue type counts once per take. The phrase list puts recurring problems first.

Drills come due three days after you record them. Monthly lines come due on the first of the next month. Both keep their own prompts, voice settings, recordings and diagnoses in `exercises/`.

A diagnosis is a model's opinion and can change between runs. Treat something as a pattern only when it appears in several takes.

## Decisions

- Presentations can be in Japanese or English. Only Japanese needs pronunciation practice.
- Play recordings with Drier processing by default when the audio tools are installed. Light and Raw are available from the same menu. Keep the original recordings on disk.
- Keep the pauses between individually rendered lines. There’s no need to render a whole section in one pass.

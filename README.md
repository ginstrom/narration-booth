# Narration booth

Record the narration for a video or practice a presentation. Both use the same Markdown file. You need Python 3.11 or later and ffmpeg on your PATH.

Save a file called `talk.md` with a numbered line for each cue. Use a heading to start a chapter and italics for a note you want to see while recording.

```markdown
## Introduction
01. Let me show you what happened.
*Start the screen recording here.*
02. I clicked the same button twice.
```

Run `python3 booth.py talk.md --open`. Leave the terminal open while you record. Without `--open`, go to http://127.0.0.1:8765.

The booth opens in **Video narration**. Click **Presentation practice** at the top to rehearse the whole talk or work on a few lines. You can switch back and pick up where you left off.

## Video narration

![Selecting a take for the first cue in Video narration](docs/screenshot.png)

Press Space to record or stop. Use the arrow keys to move between cues. The booth picks the first take for you. Record another, listen to it, and click **Use take** if you like it better. **Exclude** leaves the files alone. Click **Compose preview** to hear the selected takes together.

With the optional audio processing installed, takes play with **Drier** processing by default. Use the menu at the top to switch to **Light** or **Raw**. The same setting applies to the preview, and the browser remembers it. The recordings on disk stay raw.

Back up `talk.booth/` along with your manuscript. The folder holds the WAV files, `choices.json`, and the latest `preview.wav`, `preview.srt`, and `edit.json`. Each cue number identifies its recordings. Keep the numbers unique and stable, including leading zeros.

## Presentation practice

![Setting a ten-minute target and previewing the first note](docs/presentation.png)

Set a target in minutes and click **Start full run**. **Notes only** shows the italic note under each cue, or the heading if there’s no note. Uncheck it to see the script.

Press → as you move to each new cue. Space ends the recording. You can go past the target. The booth stops after two hours.

Scroll down to **Saved runs** to hear the whole talk or a single cue and see how long each section took. Mark weak spots with the star. Click **Practice** beside a cue to work on the current version. The original script and recording stay in `runs/`.

You can also go straight to **Cue practice**. Click **Record solo** to try a line on your own. Solo rehearsals go in `solo/`. They never show up in the video take menu or change your preview. Older takes are still in **Video narration**. **Progress** includes diagnoses from both.

See the [practice plan](docs/practice-plan.md) for more ways to rehearse.

## Other layouts

- `python3 booth.py episodes/01/` reads `episodes/01/docs/01-narration.md` and saves to `episodes/01/booth/`.
- `python3 booth.py talk.md --data recordings/` uses an existing folder of takes and selections. You can also set `BOOTH_DIR`. Give each manuscript its own folder.

## Japanese narration and optional audio processing

Open **Reading aids** and click **Japanese reading** to hear the line before you record it. The default is `ja_bobcat-a`, a male baritone from [Office Species](https://github.com/ginstrom/office-species). The booth uses the same version of [sound-tool](https://github.com/ginstrom/sound-tool), Chatterbox Multilingual model, reference clips and audio settings as Office Species.

For those voices you'll need an Apple silicon Mac, [uv](https://docs.astral.sh/uv/) and an Office Species checkout next to this one. If you keep it elsewhere, set `OFFICE_SPECIES_HOME` to the checkout directory. The first reading can take a while. The model download is several gigabytes. The booth saves each reading in `talk.booth/references/`, so you can play it again without running the model.

```sh
python3 booth.py --list-voices
python3 booth.py talk.md --voice ja_bear --open
```

Click **Play section** to hear every line under the current heading as one piece. The booth follows along, and choosing another line in the section jumps to it. **Loop** repeats the line or section. The speed menu slows the voice without lowering its pitch. The first time through a section, the booth prepares each line and shows its progress.

In **Presentation practice** → **Cue practice**, check **Repeat gaps** and play a line or section. When you see **Your turn**, say the line you just heard. You get as long as the model took, plus half a second at normal speed. Click **Record repeats** to record your answers for the whole section.

To shadow a section, put on headphones so the microphone won’t pick up the model. Uncheck **Repeat gaps**, click **Shadow section**, and start speaking about half a second behind the voice. Once you know the lines, try it again with **Hide text** checked. The booth records one pass at the speed you picked, without repeat gaps. Press Space to finish early. Recording stops after five minutes.

Play it back and you’ll hear the model in your left ear and yourself in your right. The bars show how long each phrase lasted. Click one to listen from there. The processing menu changes what you hear in your right ear. It leaves the model and the timing alone.

The table shows how long you and the model took to say each line and how many times you paused for at least a quarter of a second. Click a cue number to hear it again. The booth estimates your delay from where you both spoke and paused over the whole section. If the delay is close to zero, check whether the mic picked up the model. You might also just be reading along.

You’ll find each stereo WAV in `talk.booth/practice/` next to a JSON file with the lines you practiced, any spoken overrides, the voice, speed, date, practice step and timing estimates. These recordings stay out of the preview.

You can also set `BOOTH_VOICE`. The command line wins. For a quick reading on a Mac without the model or the Office Species checkout, use `--voice Kyoko` to run `say`.

For furigana, Light and Drier processing, and the comparison player, run the following from this directory. I tested this with Python 3.14.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python booth.py talk.md --open
```

Check **Furigana** to show readings above the kanji. The browser remembers the setting. Try it with this line.

```markdown
01. 今日はいい天気ですね。
```

Sudachi supplies the furigana and converts kanji to kana for Chatterbox. If it gets a name or a number wrong, give the line a spoken version and restart the booth. Only the reference recording changes. The screen and subtitles still say ４０分.

```markdown
02. ４０分かかりました。
<!-- spoken: よんじゅっぷんかかりました。 -->
```

To check your pronunciation, install the Codex CLI and run `codex login`. Sign in with a ChatGPT account that has access to Astra 6.3. I tested this with Codex 0.180.0.

Pick a take in the player, open **Pronunciation feedback** and click **Diagnose take**. If you recorded three takes and picked the first for the preview, you can still check the third without changing your selection. Astra compares the two recordings and suggests what to try on the next take. Listen again before you change anything. A perfectly good reading can differ from the model’s.

Recording, playback and furigana work locally. Diagnosis sends the line, the synthetic reading and the current take to OpenAI and counts against your ChatGPT usage. Keep private manuscripts and recordings outside your Git checkout.

### Practice log

Pick a take to see the line you recorded and the latest diagnosis. Click **Diagnose again** for a second opinion. You can use the menu below the button to go back to an earlier diagnosis.

Each solo WAV has a JSON file beside it with the date, duration, line, target reading, voice and all the diagnoses for that take. If you change the manuscript or switch voices, the booth still uses the original line and voice when you ask for a diagnosis.

For takes made before the booth kept a log, check the line above the button first. The booth uses the current script and voice for the first diagnosis, then saves them for next time.

### Pronunciation over time

Open **Progress** to see which phrases keep coming up. The table groups solo takes by the month you recorded them. If you ask for a second opinion, only the latest diagnosis counts. Two pitch problems in one take count as one take with a pitch problem. Older takes with no recording date appear under **Undated**.

Click **Add drill** beside a phrase you want to work on. Record it, then come back in three days and try it again. If you want feedback, click **Diagnose take**. The booth uses the phrase on its own for the model reading. A spoken override for the whole line carries over only when you drill the whole line.

For a monthly check, pick a few lines and click **Add monthly line** for each one. Record them before you listen to the model. The same lines come due on the first of each month, even if you’ve edited the manuscript in the meantime.

Click **Recordings** under a drill or monthly line to listen to earlier attempts and read the latest feedback on each one. These recordings stay in `exercises/` with the original prompts and voice settings. They don’t affect the solo counts or your preview.

## Compare mixes

Once you've picked some takes, run `.venv/bin/python compare.py talk.booth/` to rebuild the three mixes and the player in `talk.booth/comparison/`.

Run `python3 -m unittest -v` to test recording and playback files with temporary audio.

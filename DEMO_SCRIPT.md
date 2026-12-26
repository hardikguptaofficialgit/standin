# StandIn: the 60-second demo

Record at 1440x900 with screen and microphone audio. Every number here was measured on the
demo machine; see the latency table in [`README.md`](README.md).

| Time | On screen | Voiceover / action |
|---|---|---|
| 0:00-0:06 | Landing page | "Freelancers miss calls. StandIn picks up for you, in any Indian language." |
| 0:06-0:14 | Studio: persona, rates, Availability | "I give it my bio, rates, documents and working hours. It answers only from what I gave it." |
| 0:14-0:30 | `/p/hardik`, Talk tab: "Bhai, kya Hardik is week ek quick call ke liye free hai? Thursday shaam ko slot hai kya?" | Filler line at about 0.9 s, real answer at about 2.5 s, in Hinglish, with real open slots. Point at the First audio pill. |
| 0:30-0:42 | Same page, Tamil: "வணக்கம், ஹார்திக் இந்த வாரம் ஒரு சிறிய அழைப்புக்கு நேரம் இருக்கிறதா?" | Saaras detects Tamil, 105B replies in Tamil. "No language picker. It follows the caller." |
| 0:42-0:50 | Chat: "Book Thursday 10:45", then the confirmation | "It books into my calendar and captures the lead." |
| 0:50-0:57 | Studio: conversations, leads, bookings, takeover toggle | "I see every conversation and can take over any time." |
| 0:57-1:00 | Logo and URL | "StandIn. Your voice, always on. Built on Sarvam." |

## Before recording, the two-minute microphone check

Run the checklist in the README under "The two-minute microphone check" on this machine, in this
room, once. It is the only way to know the microphone path works here: one sentence in, a
transcript in about 0.3 s, the answer's own voice at 2.5 to 3 s, in the cloned voice. If anything
in that list comes back bad, fix it before rehearsing rather than on camera.

## Before recording

- API on 8100, web on 3100, `GET /api/health` shows `"sarvam":"configured"` and
  `"sarvam_features":"on"`.
- Run `scripts_prewarm.py` a minute before. The first turn after a restart costs 10.8 to 15.9 s
  instead of about 6.2 s.
- Do one throwaway warm-up turn so the recorded take is not the first one.
- Grant the microphone permission during rehearsal, not on camera.

## Known speech-recognition edges

- Short confirmations get mangled ("haan" came back as "AAN"). Say "haan, kar do" as a full
  phrase, or type the confirmation in the chat tab.
- Spoken email addresses drift. Type them in the chat tab, or spell them slowly and check the
  lead row before cutting to Studio.
- If the automatic pause detection does not fire in a quiet room, tap the square button: it
  ends the turn with whatever transcript exists and answers immediately.

## Optional beats

- **Opener (50 s):** `/voice-start`, record 20 s in Hinglish, build, hear the greeting in your
  own cloned voice. Then open the link, so the audience has seen where the voice came from.
- **Closer (10 s):** Studio → Conversations → "Voice debrief". The memo plays in the owner's
  cloned voice: who called, what they wanted, what got booked.

## Fallbacks, said out loud rather than hidden

- Voice cloning is beta. If it is unavailable, the StandIn speaks in a stock Bulbul voice and the
  response says `voice.cloned: false`. Say so first: "cloning is beta and the account is on a
  stock voice today; the profile and the booking are the same either way."
- If a turn is slow, the Talk tab shows Hear / Think / Speak timings, so say the timing out
  loud instead of waiting silently.

## Recording a demo in this repo: what actually happens

Learned the hard way while recording the Sarvam checkpoint clip. Read this before pointing a
browser at `/p/<handle>` and expecting a turn.

- **The turn does not fire on a pause in a headless setup.** The page's voice activity detection
  runs off `requestAnimationFrame` and the turn-stop timer, and in a headless Chrome under Xvfb
  it never fires. What sends the turn is the 28 second safety timeout in `startTalk()`. So a take
  is about 50 seconds even when the question is three seconds long, and the text that gets sent
  is whatever fragment the speech stream had when the timeout landed.
- **Short questions get mangled.** A three second question comes back as "What does Hardy build?"
  or "Work on work on."; an eight second, two-sentence question survives. Prefer a long question.
- **Feed the microphone a file, once.** Chrome's `--use-file-for-fake-audio-capture` loops the
  file, and a looping file makes the transcript repeat the question several times on screen.
  Build the clip as the question followed by 40 seconds of silence.
- **Click the start button from JavaScript.** `button[aria-label="Start live conversation"]` is
  there and visible, but a normal Playwright click never fires it and times out after 30 seconds.
  `eval_on_selector(..., 'el => el.click()')` works.
- **Capture the screen with scrot, not ImageMagick's `import`.** The bundled ImageMagick has no
  X11 delegate, so `import -window root` fails silently and you end up with an empty frame folder.
  `ffmpeg` in this image has no `x11grab` either. Capture PNG frames with `scrot` and assemble them
  with the concat demuxer.
- **Record the audio from the sink.** Playback goes to a PulseAudio null sink; `parec` on its
  monitor captures exactly what the page played, so the clip carries the real TTS output.
- **Start the web server, take the shot and stop, all inside one shell call.** Long-lived
  background processes here are killed between calls.

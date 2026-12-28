# StandIn — submission pack

A version of you, on call. One page at your own address where visitors talk or type to an AI that
answers from what you gave it, in their language, in a cloned voice, and books a time with you.

Live: https://standin.takealookatmy.cv
Persona: https://standin.takealookatmy.cv/p/strykerin
Source: https://github.com/hardikguptaofficialgit/standin
API health: https://standin-api-gb6v.onrender.com/api/health

---

## 1. The write-up (paste into the submission form)

**What it is.** StandIn gives a person a public page that answers for them. A visitor opens
`/p/<handle>`, sees who they are talking to, and can either type or press one button and speak.
The persona answers only from material the owner supplied — profile, rates, FAQs, uploaded
documents — and when the answer is not in that material it says so, saves the question for the
owner, and stops. That refusal is the product, not a limitation of it: a persona that invents a
price or a commitment is worse than no persona at all.

**Every speech and language model is Sarvam.**
- Speech in: Saaras v4 in codemix mode, streamed over a socket while the visitor is still talking.
- The answer: Sarvam 105B, with tools for availability, booking and lead capture.
- Speech out: Bulbul v4 Flash, streamed a sentence at a time.
- Voice: instant cloning from a short clip, kept per persona.
- Documents: Sarvam Vision reads a photographed or handwritten page into the knowledge base.

**The engineering that makes it feel fast.** The obvious build waits for the model to finish a
sentence, then opens a speech connection, then speaks. That is three round trips where one will
do. Here the speech socket for sentence *n+1* is opened while the model is still writing it, so the
first sound arrives while the rest of the answer is still being generated. Measured on the deployed
instance: **1.5 s to first sound, 4.0 s to have the whole reply spoken** (was 2.0 s and 7.4 s).
The chat path answers in about 1.2 s.

**Languages.** Eleven answer languages, with Hinglish understood without being asked for. The
visitor's language is read from what they wrote or said, not picked from a menu.

**What the owner gets.** A studio with the persona, the knowledge, the voice, availability rules
(buffers, minimum notice, a daily cap), bookings, leads, conversations with a debrief, and a Gaps
page that lists the questions the persona could not answer — one click drafts an answer from what
the page already says, and saving it turns that gap into knowledge the persona uses next time.

**Honest state at submission.** Everything above runs on the deployment except two things that
depend on Google Cloud console toggles for this project, both of which are implemented in the code
and fail with Google's own message until they are switched on:
- writing a confirmed booking to the owner's Google Calendar (the Google Calendar API is disabled
  for the project, so a booking attempt ends with "the calendar could not confirm this booking");
- sending the owner an email about a new booking, lead or gap (the Gmail API is disabled for the
  project; the OAuth scope is granted).
Slots, the booking form, the confirmation page, cancel and reschedule all work; only the calendar
write and the outbound mail are gated.

---

## 2. Demo flow (what to click, in order, about 4 minutes)

Start on the landing page, not on the persona page, so the story is clear.

1. **https://standin.takealookatmy.cv** — say: "one page at your own address, and it answers for
   you". Point at the measured band: 1.5 s to first sound, 4.0 s for a whole reply.
2. **Click "Talk to Hardik's StandIn"** → the persona page.
3. **Chat first** (typed, so it is readable): ask *"What do you build with?"* — answer arrives in
   about a second, with the source under it.
4. **Ask something it cannot know**: *"What is your notice period?"* — it says it does not know and
   the page offers to send the question to the owner. This is the honesty feature; do not skip it.
5. **Talk**: press the mic, say *"what do you charge for a small build?"* out loud. Let the room
   hear the first sound arrive before the sentence finishes. This is the latency claim.
6. **Book tab**: show the slots, the pre-call question, and the "what happens next" panel. Do not
   press Book in front of a judge: the calendar write is gated (see above), and the page says so
   plainly rather than pretending.
7. **Language**: in the chat box, switch "Answer in" to Hindi, ask the same question again.

If there is time and a second screen: open `/b/<token>` from a previous confirmation to show that a
visitor can move or cancel their own booking without an account.

**Do not do in the demo:** do not open the studio (it needs the owner's Google sign-in), do not
attempt a booking, do not claim email notifications work.

---

## 3. Judge checklist — what to verify, and where

| # | Claim | Where to check |
|---|-------|----------------|
| 1 | A persona page exists at a real address, on a phone | https://standin.takealookatmy.cv/p/strykerin at 390 px |
| 2 | Chat answers from the owner's material, with the source shown | ask "What do you build with?" in Chat |
| 3 | It refuses instead of inventing | ask "What is your notice period?" |
| 4 | Voice works, with streamed speech in and out | the Talk tab, allow the mic |
| 5 | Latency figures are real and dated | the band on the landing page, measured on the deployed API |
| 6 | Eleven languages, Hinglish included | the "Answer in" control in the chat box |
| 7 | Slots and the pre-call question before the call | the Book tab (a completed booking, and so a `/b/<token>` cancel/reschedule link, needs the calendar write; see §4) |
| 8 | The stack is Sarvam end to end | `SUBMISSION.md` §1 and the landing page's "What it is made of" |
| 9 | The source is public | https://github.com/hardikguptaofficialgit/standin |
| 10 | The service is up | https://standin-api-gb6v.onrender.com/api/health |

---

## 4. Known gaps, stated plainly

- Booking does not complete end to end until the Google Calendar API is enabled for the project;
  the failure is Google's own 403 and the page tells the visitor the calendar could not confirm.
- Owner email (booking, lead, gap notifications) does not send until the Gmail API is enabled.
- There is no account for a visitor and no payments; paid consults are deliberately not built.
- The demo persona is sample content: the rates line and the three FAQs are illustrative.
- The embeddable widget and multiple personas per account are written and committed but held out of
  the deployed build pending a build failure that has not yet been diagnosed.

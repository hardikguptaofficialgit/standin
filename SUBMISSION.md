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

**Honest state at submission.** Everything above runs on the deployment. A booking writes a real
event to the owner's Google Calendar, with a Meet link, and two emails go out from the owner's own
Gmail: the owner's, naming the visitor and the slot, and the visitor's, carrying the details and the
one link that moves or cancels the booking without an account.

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
6. **Book tab**: show the slots, the pre-call question, and the "what happens next" panel, then
   press Book. It completes: a real event lands on the calendar with a Google Meet link, and the
   owner gets the notification email. If a judge asks whether the visitor hears back, the honest
   answer today is that the confirmation is on screen, not in their inbox.
7. **Language**: in the chat box, switch "Answer in" to Hindi, ask the same question again.

If there is time and a second screen: open `/b/<token>` from a previous confirmation to show that a
visitor can move or cancel their own booking without an account.

**Do not do in the demo:** do not open the studio (it needs the owner's Google sign-in).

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
| 7 | Booking completes: slots, pre-call question, real calendar event, Meet link | the Book tab, then the confirmation screen |
| 8 | A visitor can move or cancel their own booking without an account | the `/b/<token>` link on the confirmation screen |
| 9 | The owner is emailed when something arrives | his own inbox: the "New booking" mail |
| 10 | The stack is Sarvam end to end | `SUBMISSION.md` §1 and the landing page's "What it is made of" |
| 11 | The source is public | https://github.com/hardikguptaofficialgit/standin |
| 12 | The service is up | https://standin-api-gb6v.onrender.com/api/health |

---

## 4. Known gaps, stated plainly

- Both emails send from the owner's own Gmail rather than a transactional provider, so a strict spam
  filter on the recipient's side could hold one; the page itself always shows the confirmation.
- There is no account for a visitor and no payments; paid consults are deliberately not built.
- The demo persona is sample content: the rates line and the three FAQs are illustrative.
- The embeddable widget ships, but multiple personas per account is written and not exposed.

"use client";
import Link from "next/link";
import Image from "next/image";
import { Logo, Nav, W } from "@/components/ui";
import CallPath from "@/components/CallPath";
import { Section } from "@/components/landing/Section";
import { DefinitionList } from "@/components/landing/DefinitionList";
import { ClaimForm } from "@/components/landing/ClaimForm";
import { MeasureBand } from "@/components/landing/MeasureBand";
import { TurnFigure } from "@/components/landing/TurnFigure";
import { Steps } from "@/components/landing/Steps";
import { Faq } from "@/components/landing/Faq";
import HeroAscii from "@/components/bg/HeroAscii";

/* The landing page is set like a page, not like a product template: one serif headline, hairline
   rules, monospaced labels for anything factual, and real product output as the only illustration.
   No wallpaper, no cards, no icon set, no numbers we cannot point at.

   It is composed from components in components/landing, so a section cannot quietly invent its own
   type scale, and this file is structure rather than markup. */

// Read off the deployed API on 26 Dec 2026 (Render free tier, three warm turns, the same question
// each time). Re-measure before changing these; they are evidence, not decoration.
const MEASURED = { first: "1.5", full: "4.0", date: "26 December 2026" };

// Named in Latin script on purpose: an English word always renders, and a reader who does not read
// Kannada still knows Kannada is supported. Each of these is a Bulbul voice language.
const LANGUAGES = ["English", "Hindi", "Tamil", "Telugu", "Kannada", "Bengali", "Marathi", "Gujarati", "Malayalam", "Punjabi", "Odia"];

const SURFACES: [string, string][] = [
  ["Chat", "Type a question and it answers from your material, with the source it used under the answer."],
  ["Talk", "Press once and speak. Speech streams in while the visitor talks and streams back a sentence at a time."],
  ["Book", "Slots come from your availability and your calendar. A time is booked only when the visitor confirms one."],
  ["Studio", "Bio, knowledge, voice, availability, bookings, leads, and the questions it could not answer."],
  ["Your page", "One address, /p/yourname. Nothing to install, and no account for the visitor."],
];

const STEPS: [string, string][] = [
  ["Someone opens your link", "They see your name, what you do, and what you charge. Nothing they did not ask for."],
  ["They type or talk", "Their language is read off what they wrote or said, not picked from a menu. Hinglish included."],
  ["It answers from your material", "Bio, rates, FAQs, documents you uploaded. Outside that it says it does not know and saves the question."],
  ["It offers a time and books it", "Real slots, offered in the conversation, booked only when the visitor picks one."],
];

const PARTS: [string, string][] = [
  ["Speech to text", "Sarvam Saaras v4 in codemix mode, streaming while the visitor is still talking"],
  ["The answer", "Sarvam 105B, with tools for availability, booking and leads"],
  ["Speech", "Sarvam Bulbul v4 Flash, streamed a sentence at a time, so the first sound arrives early"],
  ["Voice cloning", "Sarvam instant cloning from a short clip, kept per persona"],
  ["Scans", "Sarvam Vision reads a photographed or handwritten document into the knowledge base"],
  ["The app", "Next.js 15, FastAPI, Postgres, on Render"],
];

const LIMITS: [string, string][] = [
  ["It does not guess", "Ask something outside your material and it says it does not know. The question is kept for you."],
  ["It does not invent a price", "Rates come from your profile or it points at the intro call. Nothing is made up on the spot."],
  ["It does not book on its own", "Slots are offered, and only the one the visitor confirms is booked."],
];

const FAQ: [string, string][] = [
  ["Does it sound like me?", "You record a short clip and the voice is cloned from it. Until you do, the persona speaks in a stock voice, and the page says so."],
  ["What happens when it does not know?", "It says so in the conversation and the question is saved in Studio, so the gap is visible instead of covered up."],
  ["Can I take over?", "Yes. Open the conversation in Studio and reply as yourself. The visitor sees your message in the same thread."],
  ["What does it cost to run?", "The demo runs on Render's free tier with Sarvam's API. There is no card on file and no paid plan behind this page."],
];

export default function Landing() {
  return (
    <main className="min-h-screen bg-canvas text-ink">
      <Nav />

      {/* Hero: the claim, the control, and one real exchange, over the pixel field. Nothing else
          competes with them. */}
      <section className="relative isolate overflow-hidden pb-4 pt-10 sm:pt-14">
        {/* The field is the wallpaper, not the content: held back a little and faded out under the
            hero so it never sits directly behind a line of text at full strength. */}
        <div className="absolute inset-0 -z-10 opacity-70 [mask-image:linear-gradient(to_bottom,black_58%,transparent)]">
          <HeroAscii />
        </div>
        <div className={`${W} grid gap-10 sm:gap-12 lg:grid-cols-[1.06fr_0.94fr] lg:items-start lg:gap-16`}>
        <div className="rounded-[28px] bg-canvas/80 p-6 shadow-[0_18px_50px_-30px_rgba(60,50,110,.6)] backdrop-blur-md sm:p-8">
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-ink-mute">A persona you can call</p>
          <h1 className="display mt-5 text-[40px] leading-[0.95] tracking-[-0.03em] sm:text-[58px] lg:text-[68px]">
            You, on call.<br />Even when you&rsquo;re not.
          </h1>
          <p className="mt-6 max-w-[44ch] text-[16px] leading-relaxed text-ink-soft">
            One page at your own address. Visitors talk or type to an AI that answers from what you gave it,
            in a voice, in their language, and can book a time with you.
          </p>
          <div className="mt-8"><ClaimForm /></div>
          <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-ink-mute">
            <Link href="/p/strykerin" className="text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Talk to Hardik&rsquo;s StandIn &rarr;</Link>
            <span>Free while in beta &middot; no card</span>
          </p>
        </div>
        <div className="lg:pt-14">
          <TurnFigure handle="strykerin" first={MEASURED.first} full={MEASURED.full} measured={MEASURED.date} />
        </div>
        </div>
      </section>

      <MeasureBand measured={MEASURED.date} facts={[
        { value: MEASURED.first, unit: "s", label: "from the visitor finishing a sentence to the first sound" },
        { value: MEASURED.full, unit: "s", label: "to have the whole reply spoken out loud" },
        { value: String(LANGUAGES.length), label: "languages it answers in, Hinglish understood without being asked" },
      ]} />

      <Section tone="lilac" index="01" eyebrow="What you get" title="Five surfaces, one address." note="No app to install"
        lede="Each one is a thing a visitor can do without an account, and each one is already running on the live demo.">
        <DefinitionList items={SURFACES} labelWidth="11rem" />
      </Section>

      <Section id="how" tone="white" index="02" eyebrow="How it works" title="What happens when someone opens your link" note="Four things, in order">
        <Steps steps={STEPS} />
      </Section>

      <Section id="path" tone="mint" index="03" eyebrow="The call path" title="The 1.5 seconds" note="Measured, not estimated"
        lede="Every sentence used to wait for its own connection before it could be spoken. The socket now opens while the model is still writing that sentence, so the first sound lands about half a second earlier and the rest of the answer arrives behind it.">
        <CallPath />
      </Section>

      <Section tone="white" index="04" eyebrow="The page a visitor gets" title="Your page, at phone width." note="/p/strykerin · 390 px">
        <div className="grid gap-8 lg:grid-cols-[1fr_330px] lg:items-start">
          <div>
            <p className="max-w-[52ch] text-[14.5px] leading-relaxed text-ink-soft">
              Your name, what you do, the languages you answer in, your bio, and a plain account of what it knows.
              Then one box to talk or type in, and a booking button. Nothing to install, and no account for the visitor.
            </p>
            <Link href="/p/strykerin" className="mt-5 inline-block text-[13px] text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Open /p/strykerin &rarr;</Link>
          </div>
          <figure className="w-full max-w-[330px] border border-rule bg-white">
            <Image src="/images/persona-top-390.png" alt="The top of Hardik's StandIn page at phone width: name, headline, languages and bio." width={390} height={318} className="block w-full" />
            <figcaption className="border-t border-rule px-3 py-2 font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">/p/strykerin &middot; 390 px</figcaption>
          </figure>
        </div>
      </Section>

      <Section id="features" tone="sky" index="05" eyebrow="What it is made of" title="Sarvam for every part that speaks." note="Source is public"
        lede="Every speech and language model here is a Sarvam product, and the code that calls them is in the open.">
        <DefinitionList items={PARTS} />
        <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-2 text-[13px]">
          <a href="https://github.com/hardikguptaofficialgit/standin" className="text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Read the source</a>
          <a href="https://standin-api-gb6v.onrender.com/api/health" className="text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Live API health</a>
        </div>
      </Section>

      <Section tone="white" index="06" eyebrow="What it won't do" title="The honesty is the feature." note={`${LANGUAGES.length} languages`}
        lede="A persona that admits a gap is worth more than one that fills it in.">
        <DefinitionList items={LIMITS} />
        <p className="mt-6 max-w-[58ch] text-[13.5px] leading-relaxed text-ink-soft">
          {LANGUAGES.slice(0, -1).join(", ")} and {LANGUAGES[LANGUAGES.length - 1]}. Hinglish is understood without being asked for.
        </p>
      </Section>

      <Section id="faq" tone="butter" index="07" eyebrow="FAQ" title="Questions, answered">
        <Faq items={FAQ} />
      </Section>

      {/* Closing band, inverted, because the page should end on one action rather than trailing off. */}
      <section className="py-3">
        <div className={`${W} rounded-[28px] p-1.5 shadow-[0_20px_50px_-30px_rgba(60,50,110,.7)]`}
          style={{ background: "linear-gradient(125deg, oklch(88% 0.06 300), oklch(90% 0.05 160) 50%, oklch(92% 0.06 95))" }}>
        <div className="rounded-[24px] bg-ink px-6 py-10 text-canvas sm:px-9 sm:py-12">
        <div className="flex flex-col gap-8 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="display text-[30px] leading-tight sm:text-[38px]">Claim your link.</h2>
            <p className="mt-2 max-w-[42ch] text-[14.5px] leading-relaxed text-canvas/70">
              Set up a persona, give it what it should know, share the address. Five minutes.
            </p>
          </div>
          <ClaimForm id="claim-footer" dark />
        </div>
        </div>
        </div>
      </section>

      <footer className="border-t border-rule">
        <div className={`${W} flex flex-col gap-4 py-7 text-[12.5px] text-ink-mute sm:flex-row sm:items-center sm:justify-between`}>
          <div className="flex flex-wrap items-center gap-3">
            <Logo />
            <span>A version of you, on call.</span>
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
            <Link href="/p/strykerin" className="hover:text-ink">Live demo</Link>
            <a href="https://github.com/hardikguptaofficialgit/standin" className="hover:text-ink">Source</a>
            <Link href="/login" className="hover:text-ink">Sign in</Link>
          </div>
        </div>
      </footer>
    </main>
  );
}

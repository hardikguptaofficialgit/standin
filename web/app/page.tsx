"use client";
import Link from "next/link";
import Image from "next/image";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Logo, Nav, W } from "@/components/ui";
import CallPath from "@/components/CallPath";
import { token } from "@/lib/api";

/* The landing page is set like a page, not like a product template: one serif headline,
   hairline rules, monospaced labels for anything factual, and real product output as the
   only illustration. No wallpaper, no cards, no icons, no numbers we cannot point at. */

// Read off the deployed API on 26 Dec 2026 (Render free tier, three warm turns, the same
// question each time). Re-measure before changing these; they are evidence, not decoration.
const MEASURED = { first: "1.5", full: "4.0", date: "26 December 2026" };

// Named in Latin script on purpose: an English word always renders, and a reader who does not
// read Kannada still knows Kannada is supported. Each of these is a Bulbul voice language.
const LANGUAGES = ["English", "Hindi", "Tamil", "Telugu", "Kannada", "Bengali", "Marathi", "Gujarati", "Malayalam", "Punjabi", "Odia"];

const STEPS: [string, string][] = [
  ["Someone opens your link", "They see your name, what you do, and what you charge. Nothing they did not ask for."],
  ["They type or talk", "Their language is read off what they wrote or said, not picked from a menu. Hinglish included."],
  ["It answers from your material", "Bio, rates, FAQs, documents you uploaded. Outside that, it says it does not know and saves the question."],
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

function ClaimBar({ id = "claim" }: { id?: string }) {
  const r = useRouter(); const [h, setH] = useState("");
  const go = () => {
    const clean = h.toLowerCase().replace(/[^a-z0-9-]/g, "");
    const target = token() ? `/onboarding?handle=${encodeURIComponent(clean)}` : `/login?next=${encodeURIComponent(`/onboarding?handle=${clean}`)}&handle=${encodeURIComponent(clean)}`;
    r.push(target);
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); go(); }} className="flex w-full max-w-[26rem] items-stretch border border-ink">
      <label htmlFor={id} className="flex min-w-0 flex-1 items-center gap-0.5 pl-3">
        <span className="shrink-0 font-mono text-[12.5px] text-ink-mute">standin.ai/</span>
        <input id={id} name="handle" autoComplete="username" value={h} onChange={(e) => setH(e.target.value)} placeholder="yourname"
          className="min-w-0 flex-1 bg-transparent py-2.5 text-[14px] font-medium text-ink outline-none placeholder:text-ink-mute/60" />
      </label>
      <button type="submit" className="shrink-0 bg-ink px-4 text-[13px] font-medium text-canvas transition-colors hover:bg-ink-soft">
        Claim
      </button>
    </form>
  );
}

function Turn() {
  return (
    <figure className="border border-rule bg-white">
      <figcaption className="flex items-center justify-between border-b border-rule px-4 py-2 font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">
        <span>A real turn</span>
        <span>/p/strykerin</span>
      </figcaption>
      <div className="divide-y divide-rule">
        <div className="grid grid-cols-[4.5rem_1fr] gap-3 px-4 py-3.5">
          <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">Visitor</span>
          <p className="text-[13.5px] leading-relaxed text-ink">What do you do?</p>
        </div>
        <div className="grid grid-cols-[4.5rem_1fr] gap-3 px-4 py-3.5">
          <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">StandIn</span>
          <p className="text-[13.5px] leading-relaxed text-ink">I build full-stack and AI products. My recent work uses Next.js front ends with Python APIs behind them, and voice AI on Sarvam.</p>
        </div>
      </div>
      <div className="border-t border-rule px-4 py-2.5 font-mono text-[11px] text-ink-mute">
        first sound {MEASURED.first}s &middot; whole reply synthesised {MEASURED.full}s &middot; measured {MEASURED.date}
      </div>
    </figure>
  );
}

function Rows({ items }: { items: [string, string][] }) {
  return (
    <dl className="border-t border-rule">
      {items.map(([k, v], i) => (
        <div key={k} className={`grid gap-1 py-4 sm:grid-cols-[13rem_1fr] sm:gap-6 ${i ? "border-t border-rule" : ""}`}>
          <dt className="font-mono text-[11.5px] uppercase tracking-[0.06em] text-ink-mute">{k}</dt>
          <dd className="max-w-[62ch] text-[14.5px] leading-relaxed text-ink-soft">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function Landing() {
  return (
    <main className="min-h-screen bg-canvas text-ink">
      <Nav />

      <section className={`${W} grid gap-12 pb-16 pt-12 md:pt-20 lg:grid-cols-[1.05fr_0.95fr] lg:gap-16`}>
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-ink-mute">A persona you can call</p>
          <h1 className="display mt-5 text-[42px] leading-[0.94] tracking-[-0.03em] sm:text-[58px] lg:text-[68px]">
            You, on call.<br />Even when you&rsquo;re not.
          </h1>
          <p className="mt-6 max-w-[46ch] text-[16px] leading-relaxed text-ink-soft">
            One page at your own address. Visitors talk or type to an AI that answers from what you gave it,
            in a voice, in their language, and can book a time with you.
          </p>
          <div className="mt-8"><ClaimBar /></div>
          <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-ink-mute">
            <Link href="/p/strykerin" className="text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Talk to Hardik&rsquo;s StandIn &rarr;</Link>
            <span>Free while in beta &middot; no card</span>
          </p>
        </div>
        <div className="lg:pt-14"><Turn /></div>
      </section>

      <section className={`${W} grid gap-10 border-t border-rule py-14 lg:grid-cols-[1fr_0.62fr] lg:items-start`}>
        <div>
          <h2 className="display text-[26px] sm:text-[32px]">The page a visitor gets</h2>
          <p className="mt-3 max-w-[52ch] text-[14.5px] leading-relaxed text-ink-soft">
            Your name, what you do, the languages you answer in, your bio, and a plain account of what it knows.
            Then one box to talk or type in, and a booking button. Nothing to install, and no account for the visitor.
          </p>
          <Link href="/p/strykerin" className="mt-5 inline-block text-[13px] text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Open /p/strykerin &rarr;</Link>
        </div>
        <figure className="w-full max-w-[330px] justify-self-start border border-rule bg-white lg:justify-self-end">
          <Image src="/images/persona-top-390.png" alt="The top of Hardik's StandIn page at phone width: name, headline, languages and bio." width={390} height={318} className="block w-full" />
          <figcaption className="border-t border-rule px-3 py-2 font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">/p/strykerin &middot; 390 px</figcaption>
        </figure>
      </section>

      <section id="how" className={`${W} scroll-mt-16 border-t border-ink py-14`}>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="display text-[26px] sm:text-[32px]">What happens when someone opens your link</h2>
          <p className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">Four things, in order</p>
        </div>
        <ol className="mt-8 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(([t, d], i) => (
            <li key={t} className="border-t border-rule pt-4">
              <span className="tnum font-mono text-[11.5px] text-ink-mute">{String(i + 1).padStart(2, "0")}</span>
              <h3 className="mt-2 text-[15px] font-medium" style={{ fontFamily: "var(--font-sans)", letterSpacing: 0 }}>{t}</h3>
              <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-soft">{d}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="path" className={`${W} scroll-mt-16 border-t border-rule py-14`}>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="display text-[26px] sm:text-[32px]">The 1.5 seconds</h2>
          <p className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">Measured, not estimated</p>
        </div>
        <p className="mt-3 max-w-[58ch] text-[14.5px] leading-relaxed text-ink-soft">
          Every sentence used to wait for its own connection before it could be spoken. The socket now opens while
          the model is still writing that sentence, so the first sound lands about half a second earlier and the
          rest of the answer arrives behind it.
        </p>
        <div className="mt-8"><CallPath /></div>
      </section>

      <section id="features" className={`${W} scroll-mt-16 border-t border-rule py-14`}>
        <h2 className="display text-[26px] sm:text-[32px]">What it is made of</h2>
        <p className="mt-2 max-w-[54ch] text-[14.5px] leading-relaxed text-ink-soft">
          Every speech and language model here is a Sarvam product, and the source is public.
        </p>
        <div className="mt-7"><Rows items={PARTS} /></div>
        <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-2 text-[13px]">
          <a href="https://github.com/hardikguptaofficialgit/standin" className="text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Read the source</a>
          <a href="https://standin-api-gb6v.onrender.com/api/health" className="text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Live API health</a>
        </div>
      </section>

      <section className={`${W} border-t border-rule py-14`}>
        <div className="grid gap-8 lg:grid-cols-[0.85fr_1.15fr]">
          <div>
            <h2 className="display text-[26px] sm:text-[32px]">What it won&rsquo;t do</h2>
            <p className="mt-3 max-w-[38ch] text-[14.5px] leading-relaxed text-ink-soft">
              The honesty is the feature. A persona that admits a gap is worth more than one that fills it in.
            </p>
            <p className="mt-5 font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">
              Answers in {LANGUAGES.length} languages
            </p>
            <p className="mt-2 max-w-[44ch] text-[13.5px] leading-relaxed text-ink-soft">
              {LANGUAGES.slice(0, -1).join(", ")} and {LANGUAGES[LANGUAGES.length - 1]}. Hinglish is understood without being asked for.
            </p>
          </div>
          <div><Rows items={LIMITS} /></div>
        </div>
      </section>

      <section id="faq" className={`${W} scroll-mt-16 border-t border-rule py-14`}>
        <h2 className="display text-[26px] sm:text-[32px]">Questions, answered</h2>
        <div className="mt-7 border-t border-rule">
          {FAQ.map(([q, a], i) => (
            <details key={q} className={`group py-4 ${i ? "border-t border-rule" : ""}`} open={i === 0}>
              <summary className="flex cursor-pointer list-none items-start justify-between gap-4 text-[15px] font-medium text-ink [&::-webkit-details-marker]:hidden">
                {q}
                <span aria-hidden className="mt-0.5 shrink-0 font-mono text-[13px] text-ink-mute group-open:hidden">+</span>
                <span aria-hidden className="mt-0.5 hidden shrink-0 font-mono text-[13px] text-ink-mute group-open:block">&minus;</span>
              </summary>
              <p className="mt-2 max-w-[64ch] text-[14px] leading-relaxed text-ink-soft">{a}</p>
            </details>
          ))}
        </div>
      </section>

      <section className={`${W} border-t border-ink py-14`}>
        <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="display text-[30px] sm:text-[38px]">Claim your link.</h2>
            <p className="mt-2 max-w-[42ch] text-[14.5px] leading-relaxed text-ink-soft">
              Set up a persona, give it what it should know, share the address. Five minutes.
            </p>
          </div>
          <ClaimBar id="claim-footer" />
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

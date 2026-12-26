"use client";
import Link from "next/link";
import Image from "next/image";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Nav, W } from "@/components/ui";
import { token } from "@/lib/api";
import CallPath from "@/components/CallPath";
import VoiceOrb from "@/components/VoiceOrb";

/* Variant B, for comparison only. Same page as "/", with the hero's weight carried by one
   generated object and every surface in the clay language the rest of the app already uses.
   The evidence blocks below the hero are the same real material: the live turn, the diagram
   drawn from the code, and the persona page at phone width. Nothing here is invented, and the
   numbers are the ones measured on the deployment. */

const MEASURED = { first: "1.5", full: "4.0", date: "26 December 2026" };

const LANGUAGES = ["English", "Hindi", "Tamil", "Telugu", "Kannada", "Bengali", "Marathi", "Gujarati", "Malayalam", "Punjabi", "Odia"];

function ClaimBar({ id = "clay-claim" }: { id?: string }) {
  const r = useRouter(); const [h, setH] = useState("");
  const go = () => {
    const clean = h.toLowerCase().replace(/[^a-z0-9-]/g, "");
    const target = token() ? `/onboarding?handle=${encodeURIComponent(clean)}` : `/login?next=${encodeURIComponent(`/onboarding?handle=${clean}`)}&handle=${encodeURIComponent(clean)}`;
    r.push(target);
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); go(); }} className="clay-sm flex w-full max-w-[26rem] items-stretch overflow-hidden bg-white p-1">
      <label htmlFor={id} className="flex min-w-0 flex-1 items-center pl-2">
        <span className="shrink-0 font-mono text-[12.5px] text-ink-mute">/p/</span>
        <input id={id} name="handle" autoComplete="username" value={h} onChange={(e) => setH(e.target.value)} placeholder="yourname"
          className="min-w-0 flex-1 bg-transparent px-1 py-2 text-[14px] font-medium text-ink outline-none placeholder:text-ink-mute/60" />
      </label>
      <button type="submit" className="shrink-0 rounded-[10px] bg-ink px-4 text-[13px] font-medium text-canvas transition-colors hover:bg-ink-soft">
        Claim
      </button>
    </form>
  );
}

export default function ClayLanding() {
  return (
    <main className="relative min-h-screen">
      <div className="border-b border-rule bg-paper-2/60 py-1.5 text-center font-mono text-[10.5px] uppercase tracking-[0.08em] text-ink-mute">
        Variant B &middot; clay &middot; for comparison, not the live page
      </div>
      <Nav />

      <section className={`${W} grid gap-10 pb-14 pt-12 md:pt-16 lg:grid-cols-[1fr_0.85fr] lg:items-center lg:gap-14`}>
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-ink-mute">A persona you can call</p>
          <h1 className="display mt-5 text-[42px] leading-[0.94] tracking-[-0.03em] sm:text-[56px] lg:text-[64px]">
            You, on call.<br />Even when you&rsquo;re not.
          </h1>
          <p className="mt-6 max-w-[44ch] text-[16px] leading-relaxed text-ink-soft">
            One page at your own address. Visitors talk or type to an AI that answers from what you gave it,
            in a voice, in their language, and can book a time with you.
          </p>
          <div className="mt-8"><ClaimBar /></div>
          <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-ink-mute">
            <Link href="/p/strykerin" className="text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Talk to Hardik&rsquo;s StandIn &rarr;</Link>
            <span>Free while in beta &middot; no card</span>
          </p>
        </div>
        <div className="clay p-5 sm:p-7">
          <VoiceOrb label="A sphere drawn in black halftone dots, lit from the upper left" className="mx-auto block w-full max-w-[340px]" />
          <div className="mt-4 flex items-baseline justify-between gap-3 border-t border-rule pt-3">
            <p className="font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">One object, drawn in dots</p>
            <p className="font-mono text-[10.5px] text-ink-mute">no gradient</p>
          </div>
        </div>
      </section>

      <section className={`${W} border-t border-rule py-14`}>
        <div className="grid gap-8 lg:grid-cols-[1fr_1fr] lg:items-start">
          <div>
            <h2 className="display text-[26px] sm:text-[30px]">A real turn</h2>
            <p className="mt-3 max-w-[46ch] text-[14.5px] leading-relaxed text-ink-soft">
              Quoted from the deployed persona today, with the timings taken from the same API on the same day.
            </p>
            <div className="mt-5 flex flex-wrap gap-x-6 gap-y-1 font-mono text-[11px] text-ink-mute">
              <span>first sound {MEASURED.first}s</span>
              <span>whole reply synthesised {MEASURED.full}s</span>
              <span>{MEASURED.date}</span>
            </div>
            <p className="mt-5 max-w-[46ch] text-[13px] leading-relaxed text-ink-soft">
              Answers in {LANGUAGES.slice(0, -1).join(", ")} and {LANGUAGES[LANGUAGES.length - 1]}. Hinglish is
              understood without being asked for.
            </p>
          </div>
          <div className="clay p-5">
            <div className="grid grid-cols-[4.5rem_1fr] gap-3 border-b border-rule pb-3">
              <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">Visitor</span>
              <p className="text-[13.5px] leading-relaxed text-ink">What do you do?</p>
            </div>
            <div className="grid grid-cols-[4.5rem_1fr] gap-3 pt-3">
              <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">StandIn</span>
              <p className="text-[13.5px] leading-relaxed text-ink">I build full-stack and AI products. My recent work uses Next.js front ends with Python APIs behind them, and voice AI on Sarvam.</p>
            </div>
          </div>
        </div>
      </section>

      <section className={`${W} border-t border-rule py-14`}>
        <div className="clay p-5 sm:p-7">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 className="display text-[24px] sm:text-[28px]">The 1.5 seconds</h2>
            <p className="font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">Measured, not estimated</p>
          </div>
          <div className="mt-6"><CallPath /></div>
        </div>
      </section>

      <section className={`${W} border-t border-rule py-14`}>
        <div className="grid gap-8 lg:grid-cols-[1fr_0.55fr] lg:items-center">
          <div>
            <h2 className="display text-[26px] sm:text-[30px]">The page a visitor gets</h2>
            <p className="mt-3 max-w-[46ch] text-[14.5px] leading-relaxed text-ink-soft">
              Your name, what you do, the languages you answer in, your bio, and a plain account of what it knows.
              Then one box to talk or type in.
            </p>
            <Link href="/p/strykerin" className="mt-5 inline-block text-[13px] text-ink underline decoration-ink/25 underline-offset-4 hover:decoration-ink">Open /p/strykerin &rarr;</Link>
          </div>
          <figure className="clay w-full max-w-[320px] justify-self-start overflow-hidden p-2 lg:justify-self-end">
            <Image src="/images/persona-top-390.png" alt="The top of Hardik's StandIn page at phone width: name, headline, languages and bio." width={390} height={318} className="block w-full rounded-[10px]" />
          </figure>
        </div>
      </section>

      <section className={`${W} border-t border-rule py-14`}>
        <h2 className="display text-[24px] sm:text-[28px]">The control, in its four states</h2>
        <p className="mt-2 max-w-[54ch] text-[13.5px] leading-relaxed text-ink-soft">
          The same component the profile page now uses, at 136 px, and at 56 px, which is the size
          that decides whether it reads as a button or as decoration.
        </p>
        <div className="mt-7 flex flex-wrap items-end gap-x-8 gap-y-6">
          {([["idle", 0], ["listening", 0.55], ["thinking", 0], ["speaking", 0.8]] as [("idle" | "listening" | "thinking" | "speaking"), number][]).map(([st, lv]) => (
            <figure key={st} className="text-center">
              <VoiceOrb size={136} state={st} level={lv} />
              <figcaption className="mt-2 font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">{st}</figcaption>
            </figure>
          ))}
          <figure className="text-center">
            <VoiceOrb size={56} state="listening" level={0.5} />
            <figcaption className="mt-2 font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">56 px, listening</figcaption>
          </figure>
        </div>
      </section>

      <footer className="border-t border-rule">
        <div className={`${W} flex flex-wrap items-center justify-between gap-3 py-6 text-[12.5px] text-ink-mute`}>
          <span>Variant B, for comparison with the live page.</span>
          <Link href="/" className="hover:text-ink">Back to the live page &rarr;</Link>
        </div>
      </footer>
    </main>
  );
}

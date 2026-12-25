"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, CircleNotch, Microphone, Stop, UploadSimple, WarningCircle } from "@phosphor-icons/react";
import { api, encodeWav, token } from "@/lib/api";
import { Logo } from "@/components/ui";

type Result = {
  persona: { id: string; handle: string; name: string; headline: string; bio: string; rates: string; faqs: { q: string; a: string }[] };
  transcript: string;
  fields: { name?: string; headline?: string; bio?: string; rates?: string; greeting?: string };
  voice: { cloned: boolean; voice_id?: string; reason?: string };
  greeting: string;
  preview_audio_b64: string;
  notice?: string;
  greeting_error?: string;
  url: string;
  latency: Record<string, number>;
};

export default function VoiceStartPage() {
  const [signedIn, setSignedIn] = useState(false);
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [clip, setClip] = useState<Blob | null>(null);
  const [handle, setHandle] = useState("");
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => setSignedIn(!!token()), []);

  async function start() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const parts: Blob[] = [];
      const rec = new MediaRecorder(stream);
      recorder.current = rec;
      rec.ondataavailable = (event) => parts.push(event.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        if (timer.current) clearInterval(timer.current);
        setSeconds(0);
        try {
          setClip(await encodeWav(new Blob(parts)));
        } catch {
          setClip(new Blob(parts, { type: "audio/webm" }));
        }
      };
      rec.start();
      setRecording(true);
      const started = Date.now();
      timer.current = setInterval(() => {
        const elapsed = (Date.now() - started) / 1000;
        setSeconds(elapsed);
        if (elapsed >= 45) stop();
      }, 100);
    } catch {
      setError("I could not reach the microphone. Upload a voice clip instead, or allow the microphone and try again.");
    }
  }

  function stop() {
    recorder.current?.stop();
    recorder.current = null;
    setRecording(false);
  }

  async function build() {
    if (!clip) return;
    setBusy(true);
    setError("");
    const steps = ["Listening", "Writing your profile", "Cloning your voice", "Recording your greeting"];
    let step = 0;
    setStage(steps[0]);
    const ticker = setInterval(() => { step = Math.min(step + 1, steps.length - 1); setStage(steps[step]); }, 2600);
    try {
      const form = new FormData();
      form.append("audio", clip, "intro.wav");
      if (handle.trim()) form.append("handle", handle.trim());
      const out = await api<Result>("/api/personas/voice-first", { method: "POST", body: form });
      setResult(out);
    } catch (e: any) {
      setError(e?.message || "That did not work. Try a longer recording.");
    } finally {
      clearInterval(ticker);
      setStage("");
      setBusy(false);
    }
  }

  return (
    <main className="min-h-dvh bg-paper-1">
      <div className="mx-auto max-w-2xl px-4 py-8">
        <Logo />
        <h1 className="mt-8 text-[26px] font-semibold tracking-[-0.02em]">Say who you are. Get a Saya.</h1>
        <p className="mt-2 text-[14px] text-ink-soft">
          Speak for 20 to 40 seconds about what you do, what you charge and what people ask you. Saya listens,
          writes your profile, clones your voice from the same clip, and greets you back in it.
        </p>

        {!signedIn && (
          <div className="mt-6 rounded-2xl border border-rule bg-white/70 p-4 text-[13px]">
            Sign in first so the Saya can be saved to your account. <Link href="/login" className="underline">Go to sign in</Link>.
          </div>
        )}

        <section className="mt-6 rounded-2xl border border-rule bg-white/70 p-5">
          <div className="flex flex-wrap items-center gap-2">
            {!recording ? (
              <button onClick={start} disabled={!signedIn || busy} className="inline-flex h-10 items-center gap-2 rounded-full bg-ink px-4 text-[13.5px] font-medium text-canvas disabled:opacity-40">
                <Microphone size={16} /> Start recording
              </button>
            ) : (
              <button onClick={stop} className="inline-flex h-10 items-center gap-2 rounded-full bg-peach px-4 text-[13.5px] font-medium text-ink">
                <Stop size={15} weight="fill" /> Stop ({Math.max(0, Math.floor(seconds))}s)
              </button>
            )}
            <button onClick={() => fileInput.current?.click()} disabled={recording || busy} className="inline-flex h-10 items-center gap-2 rounded-full border border-rule px-4 text-[13.5px] disabled:opacity-40">
              <UploadSimple size={15} /> Upload a clip
            </button>
            <input ref={fileInput} type="file" accept="audio/*" className="hidden" onChange={(event) => setClip(event.target.files?.[0] || null)} />
            <input value={handle} onChange={(event) => setHandle(event.target.value)} placeholder="handle (optional)"
              className="h-10 w-40 rounded-full border border-rule bg-white px-3 text-[13px] outline-none" />
          </div>
          {clip && !result && (
            <div className="mt-4">
              <audio controls src={URL.createObjectURL(clip)} className="h-9 w-full" />
              <button onClick={build} disabled={busy} className="mt-3 inline-flex h-10 items-center gap-2 rounded-full bg-ink px-4 text-[13.5px] font-medium text-canvas disabled:opacity-40">
                {busy ? <CircleNotch size={15} className="animate-spin" /> : <ArrowRight size={15} />}
                {busy ? stage : "Build my Saya from this"}
              </button>
            </div>
          )}
          {error && (
            <p role="alert" className="mt-4 flex items-start gap-2 rounded-xl border border-peach-deep/20 bg-peach/25 px-3 py-2.5 text-[12.5px] text-peach-deep">
              <WarningCircle size={16} className="mt-0.5 shrink-0" /> {error}
            </p>
          )}
        </section>

        {result && (
          <section className="mt-6 space-y-4">
            <div className="rounded-2xl border border-mint-deep/20 bg-mint/20 p-5">
              <div className="flex items-center gap-2 text-[13px] font-medium text-mint-deep"><Check size={15} weight="bold" /> {result.persona.name || "Your Saya"} is live</div>
              <p className="mt-1 text-[13px] text-ink-soft">Heard: “{result.transcript}”</p>
              {result.notice && (
                <p className="mt-3 rounded-xl border border-rule bg-white/60 px-3 py-2 text-[12px] text-ink-soft">{result.notice}</p>
              )}
              {result.greeting && result.preview_audio_b64 && (
                <div className="mt-4">
                  <div className="text-[12px] text-ink-mute">First greeting, in {result.voice.cloned ? "your cloned voice" : "a stock voice"}</div>
                  <audio controls src={`data:audio/wav;base64,${result.preview_audio_b64}`} className="mt-1 h-9 w-full" />
                </div>
              )}
              {result.greeting && !result.preview_audio_b64 && (
                <p className="mt-3 text-[12.5px] text-ink-soft">Greeting: “{result.greeting}”</p>
              )}
              <div className="mt-4 flex flex-wrap gap-2">
                <Link href={result.url} className="inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[13px] font-medium text-canvas">Open my Saya <ArrowRight size={14} /></Link>
                <Link href="/studio/persona" className="inline-flex h-9 items-center rounded-full border border-rule px-4 text-[13px]">Edit the profile</Link>
              </div>
            </div>

            <div className="rounded-2xl border border-rule bg-white/70 p-5">
              <h2 className="text-[15px] font-medium">What it wrote down</h2>
              <dl className="mt-3 space-y-3 text-[13px]">
                <div><dt className="text-[11.5px] uppercase tracking-wide text-ink-mute">Headline</dt><dd>{result.persona.headline || "-"}</dd></div>
                <div><dt className="text-[11.5px] uppercase tracking-wide text-ink-mute">Bio</dt><dd>{result.persona.bio || "-"}</dd></div>
                <div><dt className="text-[11.5px] uppercase tracking-wide text-ink-mute">Rates</dt><dd>{result.persona.rates || "-"}</dd></div>
                {result.persona.faqs?.length > 0 && (
                  <div><dt className="text-[11.5px] uppercase tracking-wide text-ink-mute">Questions it can answer</dt>
                    <dd><ul className="mt-1 list-disc pl-4">{result.persona.faqs.map((faq, i) => <li key={i}>{faq.q}</li>)}</ul></dd></div>
                )}
              </dl>
              <p className="mt-4 text-[11.5px] text-ink-mute">
                {Object.entries(result.latency).map(([key, ms]) => `${key.replace("_ms", "")} ${ms}ms`).join(" · ")}
              </p>
            </div>
          </section>
        )}
      </div>
    </main>
  );
}

"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, CircleNotch, Microphone, Stop, UploadSimple, WarningCircle, Waveform } from "@phosphor-icons/react";
import { api, encodeWav, token } from "@/lib/api";
import { Logo } from "@/components/ui";

const LANGUAGES = ["English", "Hindi", "Hinglish", "Tamil", "Telugu", "Kannada", "Bengali", "Marathi"];
const PROMPTS = ["What you do", "What you charge", "One question people ask you"];
const STAGES = ["Listening", "Writing your profile", "Cloning your voice", "Recording your greeting"];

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
  const [level, setLevel] = useState(0);
  const [clip, setClip] = useState<Blob | null>(null);
  const [handle, setHandle] = useState("");
  const [showHandle, setShowHandle] = useState(false);
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const clipUrl = useRef("");

  useEffect(() => setSignedIn(!!token()), []);
  useEffect(() => () => { if (clipUrl.current) URL.revokeObjectURL(clipUrl.current); }, []);

  async function start() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const parts: Blob[] = [];
      const rec = new MediaRecorder(stream);
      recorder.current = rec;
      const ctx = new AudioContext();
      const analyser = ctx.createAnalyser();
      ctx.createMediaStreamSource(stream).connect(analyser);
      const buffer = new Uint8Array(analyser.fftSize);
      rec.ondataavailable = (event) => parts.push(event.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        ctx.close();
        if (timer.current) clearInterval(timer.current);
        setLevel(0);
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
        analyser.getByteTimeDomainData(buffer);
        let sum = 0;
        buffer.forEach((value) => (sum += Math.abs(value - 128)));
        setLevel(Math.min(1, sum / buffer.length / 26));
        const elapsed = (Date.now() - started) / 1000;
        setSeconds(elapsed);
        if (elapsed >= 45) stop();
      }, 80);
    } catch {
      setError("I could not reach the microphone. Upload a clip instead, or allow the microphone in the browser and try again.");
    }
  }

  function stop() {
    recorder.current?.stop();
    recorder.current = null;
    setRecording(false);
  }

  function choose(file?: File | null) {
    if (!file) return;
    if (clipUrl.current) URL.revokeObjectURL(clipUrl.current);
    clipUrl.current = URL.createObjectURL(file);
    setClip(file);
  }

  async function build() {
    if (!clip) return;
    setBusy(true);
    setError("");
    setStage(0);
    const ticker = setInterval(() => setStage((current) => Math.min(current + 1, STAGES.length - 1)), 2600);
    try {
      const form = new FormData();
      form.append("audio", clip, "intro.wav");
      if (handle.trim()) form.append("handle", handle.trim());
      setResult(await api<Result>("/api/personas/voice-first", { method: "POST", body: form }));
    } catch (e: any) {
      setError(e?.message || "That did not work. Try a longer recording.");
    } finally {
      clearInterval(ticker);
      setStage(-1);
      setBusy(false);
    }
  }

  const preview = result?.persona;
  return (
    <main className="min-h-dvh bg-paper-1">
      <div className="mx-auto max-w-5xl px-5 py-8">
        <div className="flex items-center justify-between">
          <Logo />
          <Link href="/studio" className="text-[13px] text-ink-soft hover:text-ink">Studio</Link>
        </div>

        <header className="mt-10 max-w-2xl">
          <h1 className="text-[30px] font-semibold leading-[1.15] tracking-[-0.02em]">Say who you are. Get a StandIn.</h1>
          <p className="mt-3 text-[14.5px] leading-relaxed text-ink-soft">
            Talk for twenty seconds about your work. StandIn writes the profile, clones your voice from that same
            clip, and answers the first question back in it. Nothing to type.
          </p>
          <p className="mt-3 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[12.5px] text-ink-mute">
            <Waveform size={14} className="text-ink-soft" />
            Speak in any of eight languages: {LANGUAGES.join(" · ")}
          </p>
        </header>

        <div className="mt-7 grid items-start gap-5 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)]">
          {/* ---------------- record ---------------- */}
          <section className="rounded-[26px] border border-rule bg-white/75 p-5 shadow-[0_1px_0_rgba(0,0,0,0.03)]">
            <div className="flex items-center justify-between">
              <h2 className="text-[14px] font-medium">Your introduction</h2>
              <span className="text-[11.5px] text-ink-mute">{clip ? "ready" : recording ? "recording" : "not started"}</span>
            </div>

            <div className="mt-4 rounded-2xl border border-rule/70 bg-paper-1/60 px-4 py-5">
              <div className="flex h-16 items-end justify-center gap-[3px]" aria-hidden>
                {Array.from({ length: 28 }).map((_, i) => {
                  const base = 6 + Math.abs(Math.sin(i * 1.7)) * 8;
                  const active = recording ? Math.max(base, level * 52 * (0.35 + Math.abs(Math.sin(i * 0.9 + seconds * 2)) * 0.9)) : base;
                  return <span key={i} className="w-[5px] rounded-full bg-ink/70 transition-[height] duration-75" style={{ height: `${Math.round(active)}px` }} />;
                })}
              </div>
              <div className="mt-3 text-center text-[12.5px] text-ink-soft">
                {recording ? `${Math.floor(seconds)}s of 45s` : clip ? "Have a listen, then build" : "Press record and talk normally"}
              </div>
              {recording && (
                <div className="mt-2 text-center text-[11.5px] text-ink-mute">
                  {seconds < 10 ? "Keep going, cloning needs ten seconds or more" : "Good. A little more is fine, up to 45"}
                </div>
              )}
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              {!recording ? (
                <button onClick={start} disabled={!signedIn || busy} className="inline-flex h-10 items-center gap-2 rounded-full bg-ink px-4 text-[13.5px] font-medium text-canvas disabled:opacity-40">
                  <Microphone size={16} /> {clip ? "Record again" : "Start recording"}
                </button>
              ) : (
                <button onClick={stop} className="inline-flex h-10 items-center gap-2 rounded-full bg-peach px-4 text-[13.5px] font-medium text-ink">
                  <Stop size={15} weight="fill" /> Stop
                </button>
              )}
              <button onClick={() => fileInput.current?.click()} disabled={recording || busy} className="inline-flex h-10 items-center gap-2 rounded-full border border-rule bg-white px-4 text-[13.5px] disabled:opacity-40">
                <UploadSimple size={15} /> Upload a clip
              </button>
              <input ref={fileInput} type="file" accept="audio/*" className="hidden" onChange={(event) => choose(event.target.files?.[0])} />
              <button type="button" onClick={() => setShowHandle((v) => !v)} className="ml-auto text-[12px] text-ink-mute underline-offset-2 hover:text-ink hover:underline">
                {showHandle ? "Hide link name" : "Choose my link name"}
              </button>
            </div>

            {showHandle && (
              <label className="mt-3 block text-[12px] text-ink-soft">
                Link name, optional. Yours would be standinlink/<span className="font-medium text-ink">{handle.trim() || "your-name"}</span>
                <input value={handle} onChange={(event) => setHandle(event.target.value)} placeholder="your-name"
                  className="mt-1 h-9 w-full rounded-xl border border-rule bg-white px-3 text-[13px] outline-none" />
              </label>
            )}

            {clip && !result && (
              <div className="mt-4">
                <audio controls src={clipUrl.current} className="h-9 w-full" />
                <button onClick={build} disabled={busy} className="mt-3 inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-ink px-4 text-[14px] font-medium text-canvas disabled:opacity-50">
                  {busy ? <CircleNotch size={15} className="animate-spin" /> : <ArrowRight size={15} />}
                  {busy ? "Building" : "Build my StandIn from this"}
                </button>
              </div>
            )}

            {busy && (
              <ol className="mt-4 space-y-1.5">
                {STAGES.map((label, i) => (
                  <li key={label} className={`flex items-center gap-2 text-[12.5px] ${i <= stage ? "text-ink" : "text-ink-mute/70"}`}>
                    {i < stage ? <Check size={13} weight="bold" className="text-mint-deep" /> : i === stage ? <CircleNotch size={13} className="animate-spin" /> : <span className="h-[13px] w-[13px] rounded-full border border-rule" />}
                    {label}
                  </li>
                ))}
              </ol>
            )}

            <p className="mt-4 border-t border-rule pt-3 text-[11.5px] leading-relaxed text-ink-mute">
              Your clip goes to Sarvam's API, which transcribes it and builds the voice clone; the clone lives in your
              account and you can replace it any time by recording again. If cloning is unavailable, your StandIn still
              works and speaks in a stock voice, and it says so rather than hiding it.
            </p>

            {!signedIn && (
              <p className="mt-3 rounded-xl border border-rule bg-white/70 px-3 py-2 text-[12.5px]">
                <Link href="/login" className="underline">Sign in</Link> so this StandIn is saved to your account.
              </p>
            )}
            {error && (
              <p role="alert" className="mt-3 flex items-start gap-2 rounded-xl border border-peach-deep/20 bg-peach/25 px-3 py-2.5 text-[12.5px] text-peach-deep">
                <WarningCircle size={16} className="mt-0.5 shrink-0" /> {error}
              </p>
            )}
          </section>

          {/* ---------------- what you get ---------------- */}
          <section className="rounded-[26px] border border-rule bg-white/55 p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-[14px] font-medium">What you get</h2>
              {preview && <span className="rounded-full bg-mint/50 px-2 py-0.5 text-[11px] font-medium text-mint-deep">live</span>}
            </div>

            {!preview ? (
              <div className="mt-4 space-y-3">
                <div className="rounded-2xl border border-dashed border-rule bg-white/60 p-4">
                  <div className="flex items-center gap-2.5">
                    <span className="h-9 w-9 rounded-full bg-lilac/50" />
                    <div className="space-y-1.5">
                      <span className="block h-2.5 w-28 rounded-full bg-ink/10" />
                      <span className="block h-2 w-40 rounded-full bg-ink/[0.07]" />
                    </div>
                  </div>
                  <div className="mt-3 space-y-1.5">
                    <span className="block h-2 w-full rounded-full bg-ink/[0.07]" />
                    <span className="block h-2 w-11/12 rounded-full bg-ink/[0.07]" />
                    <span className="block h-2 w-7/12 rounded-full bg-ink/[0.07]" />
                  </div>
                </div>
                <ul className="space-y-2 text-[12.5px] text-ink-soft">
                  {["A public link that answers for you, day or night",
                    "Your voice, cloned from the clip above, speaking their language",
                    "Answers drawn only from what you actually said",
                    "A meeting on your calendar when someone wants one"].map((line) => (
                    <li key={line} className="flex gap-2"><Check size={13} className="mt-0.5 shrink-0 text-mint-deep" />{line}</li>
                  ))}
                </ul>
                <div className="rounded-xl bg-paper-1/70 px-3 py-2.5 text-[11.5px] leading-relaxed text-ink-mute">
                  Try saying: “{PROMPTS.join(", ")}.” That is enough for a working profile.
                </div>
              </div>
            ) : (
              <div className="mt-4 space-y-4">
                <div>
                  <div className="text-[15px] font-medium">{preview.name}</div>
                  <div className="text-[12.5px] text-ink-soft">{preview.headline}</div>
                  <p className="mt-2 text-[12.5px] leading-relaxed text-ink-soft">{preview.bio}</p>
                  {preview.rates && <p className="mt-2 rounded-xl bg-paper-1/70 px-3 py-2 text-[12px] text-ink-soft"><span className="text-ink-mute">Rates · </span>{preview.rates}</p>}
                </div>

                {result.greeting && result.preview_audio_b64 && (
                  <div>
                    <div className="mb-1 text-[11.5px] text-ink-mute">First greeting, {result.voice.cloned ? "in your cloned voice" : "in a stock voice"}</div>
                    <audio controls src={`data:audio/wav;base64,${result.preview_audio_b64}`} className="h-9 w-full" />
                  </div>
                )}
                {result.greeting && !result.preview_audio_b64 && <p className="text-[12.5px] text-ink-soft">“{result.greeting}”</p>}

                {result.notice && <p className="rounded-xl border border-rule bg-white/70 px-3 py-2 text-[11.5px] leading-relaxed text-ink-soft">{result.notice}</p>}

                {preview.faqs?.length > 0 && (
                  <div>
                    <div className="text-[11.5px] uppercase tracking-wide text-ink-mute">Can answer</div>
                    <ul className="mt-1 space-y-1 text-[12.5px] text-ink-soft">{preview.faqs.map((faq, i) => <li key={i}>· {faq.q}</li>)}</ul>
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <Link href={result.url} className="inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[13px] font-medium text-canvas">Open my StandIn <ArrowRight size={14} /></Link>
                  <Link href="/studio/persona" className="inline-flex h-9 items-center rounded-full border border-rule bg-white px-4 text-[13px]">Fix a field</Link>
                </div>
                <p className="text-[11px] text-ink-mute">{Object.entries(result.latency).map(([key, ms]) => `${key.replace("_ms", "")} ${ms}ms`).join(" · ")}</p>
              </div>
            )}
          </section>
        </div>
      </div>
    </main>
  );
}

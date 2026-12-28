"use client";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { motion, AnimatePresence } from "motion/react";
import { ArrowUpRight, Check, Clock, Translate as Languages, Microphone as Mic, PaperPlaneRight as Send, ChatCircle as MessageSquare, Waveform as AudioLines, Stop as Square, CalendarCheck, UserPlus, MagnifyingGlass as Search, SquaresFour, X } from "@phosphor-icons/react";
import { api, API, connectWs, Persona, ACCENTS, encodeWav, token } from "@/lib/api";
import { Backdrop, Logo, Pill, StandInLoader } from "@/components/ui";
import { Orb } from "@/components/Orb";
import VoiceOrb from "@/components/VoiceOrb";
import { ProfileAvatar, profileAvatarUrl } from "@/components/ProfileAvatar";

type Msg = { role: "visitor" | "persona" | "owner"; text: string; tools?: any[]; id?: string; sources?: { id?: string; used?: boolean }[] };
type BookingSlot = { start: string; say: string };
type BookingDraft = BookingSlot & { name?: string; email?: string; topic?: string };
type ConversationSnapshot = { conversationId: string; messages: Msg[]; bookingDraft: BookingDraft | null; savedAt: number };
const TOOL_LABEL: Record<string, [string, any, string]> = {
  check_availability: ["Checked calendar", Search, "sky"], book_meeting: ["Meeting booked", CalendarCheck, "mint"], capture_lead: ["Saved as lead", UserPlus, "butter"],
};
// Pipeline internals (provider fallbacks, stage timings) are for development only. A visitor
// sees a product, not a debug readout. Set NEXT_PUBLIC_STANDIN_DEBUG=1 to bring them back.
const DEV = process.env.NEXT_PUBLIC_STANDIN_DEBUG === "1";
// Asking in words is the honest switch: it is a real message the visitor sends, it shows up in
// the transcript, and the model already answers in the caller's language.
const LANG_CHOICES: [string, string, string][] = [
  ["en", "English", "Please answer in English from now on."],
  ["hi", "Hindi", "\u0905\u092c \u0938\u0947 \u0939\u093f\u0902\u0926\u0940 \u092e\u0947\u0902 \u091c\u0935\u093e\u092c \u0926\u0947\u0902\u0964"],
  ["ta", "Tamil", "\u0b87\u0ba9\u0bbf \u0ba4\u0bae\u0bbf\u0bb4\u0bbf\u0bb2\u0bcd \u0baa\u0ba4\u0bbf\u0bb2\u0bcd \u0b9a\u0bca\u0bb2\u0bcd\u0bb2\u0bc1\u0b99\u0bcd\u0b95\u0bb3\u0bcd."],
  ["te", "Telugu", "\u0c07\u0c2a\u0c4d\u0c2a\u0c1f\u0c3f \u0c28\u0c41\u0c02\u0c1a\u0c3f \u0c24\u0c46\u0c32\u0c41\u0c17\u0c41\u0c32\u0c4b \u0c38\u0c2e\u0c3e\u0c27\u0c3e\u0c28\u0c02 \u0c1a\u0c46\u0c2a\u0c4d\u0c2a\u0c02\u0c21\u0c3f."],
  ["kn", "Kannada", "\u0c87\u0ca8\u0ccd\u0ca8\u0cc1 \u0cae\u0cc1\u0c82\u0ca6\u0cc6 \u0c95\u0ca8\u0ccd\u0ca8\u0ca1\u0ca6\u0cb2\u0ccd\u0cb2\u0cbf \u0c89\u0ca4\u0ccd\u0ca4\u0cb0\u0cbf\u0cb8\u0cbf."],
  ["bn", "Bengali", "\u098f\u0996\u09a8 \u09a5\u09c7\u0995\u09c7 \u09ac\u09be\u0982\u09b2\u09be\u09df \u0989\u09a4\u09cd\u09a4\u09b0 \u09a6\u09be\u0993\u0964"],
  ["mr", "Marathi", "\u0906\u0924\u093e\u092a\u093e\u0938\u0942\u0928 \u092e\u0930\u093e\u0920\u0940\u0924 \u0909\u0924\u094d\u0924\u0930 \u0926\u0947."],
  ["gu", "Gujarati", "\u0ab9\u0ab5\u0ac7\u0aa5\u0ac0 \u0a97\u0ac1\u0a9c\u0ab0\u0abe\u0aa4\u0ac0\u0aae\u0abe\u0a82 \u0a9c\u0ab5\u0abe\u0aac \u0a86\u0aaa\u0acb."],
  ["ml", "Malayalam", "\u0d07\u0d28\u0d3f \u0d2e\u0d32\u0d2f\u0d3e\u0d33\u0d24\u0d4d\u0d24\u0d3f\u0d7d \u0d2e\u0d31\u0d41\u0d2a\u0d1f\u0d3f \u0d2a\u0d31\u0d2f\u0d42."],
];
// The chip only ever claims a language the answer actually arrived in.
const SCRIPT: Record<string, RegExp> = { hi: /[\u0900-\u097F]/, mr: /[\u0900-\u097F]/, bn: /[\u0980-\u09FF]/, ta: /[\u0B80-\u0BFF]/, te: /[\u0C00-\u0C7F]/, kn: /[\u0C80-\u0CFF]/, ml: /[\u0D00-\u0D7F]/, gu: /[\u0A80-\u0AFF]/, pa: /[\u0A00-\u0A7F]/ };
const answeredIn = (text: string, code: string) => { if (!text) return false; if (code === "en") return !/[\u0900-\u0D7F]/.test(text); const re = SCRIPT[code]; return re ? re.test(text) : false; };
// A source is named only when the server says the answer used it, never because it was fetched.
// Retrieval always returns a few chunks; naming one of those would credit a source the answer did
// not lean on. The label is the visitor's words for it, not the chunk id.
const SOURCE_LABEL: Record<string, string> = { "profile:bio": "his bio", "profile:rates": "his rates", "profile:faq": "an answer he wrote on this page", "profile:links": "his links" };
const sourceLine = (sources?: { id?: string; used?: boolean }[]) => {
  const used = (sources || []).filter((s) => s && s.used === true && typeof s.id === "string").slice(0, 2);
  if (!used.length) return "";
  const labels = used.map((s) => (s.id as string).startsWith("doc:") ? `\u201c${(s.id as string).slice(4)}\u201d` : SOURCE_LABEL[s.id as string] || "his page");
  return labels.length === 1 ? `From ${labels[0]}` : `From ${labels[0]} and ${labels[1]}`;
};
const LANG: Record<string, string> = { hinglish: "Hinglish", "hi-IN": "Hindi", "ta-IN": "Tamil", "en-IN": "English", "te-IN": "Telugu", "kn-IN": "Kannada", "bn-IN": "Bengali", "mr-IN": "Marathi" };
// A URL that is only a domain - https://github.com/ - sends a visitor to a homepage, not to the
// person. Those render as plain text: the label still tells the truth about what exists, and nothing
// on the page invites a click that lands nowhere useful.
const isAddressable = (url?: string) => {
  if (!url || !url.trim()) return false;
  const raw = url.trim();
  const parse = (value: string) => { try { return new URL(value); } catch { return null; } };
  // A stored link without a scheme is still a link; parse it as https so "github.com/hardik" is not
  // mistaken for a bare domain.
  const parsed = parse(raw) || parse(`https://${raw}`);
  if (!parsed) return false;
  const path = parsed.pathname.replace(/^\/+|\/+$/g, "");
  return path.length > 0 || parsed.search.length > 1 || parsed.hash.length > 1;
};
const linkLabel = (link: { label?: string; url: string }) => {
  if (link.label?.trim()) return link.label.trim();
  try { return new URL(link.url).hostname.replace(/^www\./, ""); } catch { return link.url || "Website"; }
};

function SlotPicker({ slots, onConfirm, disabled = false }: { slots: BookingSlot[]; onConfirm: (slot: BookingSlot) => void; disabled?: boolean }) {
  const days = Array.from(new Map(slots.map((slot) => [slot.start.slice(0, 10), slot])).entries()).map(([key, slot]) => ({ key, label: new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short" }).format(new Date(`${key}T12:00:00`)) }));
  const [day, setDay] = useState(days[0]?.key || "");
  const [selected, setSelected] = useState("");
  useEffect(() => { if (!days.some((item) => item.key === day)) { setDay(days[0]?.key || ""); setSelected(""); } }, [day, days]);
  const daySlots = slots.filter((slot) => slot.start.startsWith(day));
  const chosen = daySlots.find((slot) => slot.start === selected);
  return <div className="mt-2 rounded-2xl border border-rule bg-white/70 p-3">
    <div className="mb-2 flex items-center justify-between"><span className="text-[11px] font-medium uppercase tracking-[0.12em] text-ink-mute">Choose a day</span><span className="text-[10.5px] text-ink-mute">{slots.length} times available</span></div>
    <div className="standin-scrollbar flex gap-1.5 overflow-x-scroll pb-1 [touch-action:pan-x]">
      {days.map((item) => <button key={item.key} type="button" onClick={() => { setDay(item.key); setSelected(""); }} className={`shrink-0 rounded-xl border px-2.5 py-1.5 text-[11px] transition ${day === item.key ? "border-ink bg-ink text-canvas" : "border-rule bg-white text-ink-soft hover:bg-lilac"}`}>{item.label}</button>)}
    </div>
    <div className="mt-3 grid grid-cols-2 gap-1.5 sm:grid-cols-3">
      {daySlots.map((slot) => <button key={slot.start} type="button" disabled={disabled} onClick={() => setSelected(slot.start)} className={`rounded-xl border px-2.5 py-2 text-left text-[11.5px] transition ${selected === slot.start ? "border-ink bg-lilac text-ink" : "border-rule bg-white text-ink-soft hover:bg-lilac/60"}`}><span className="block font-medium text-ink">{slot.say}</span><span className="text-[10px]">Available</span></button>)}
    </div>
    <button type="button" disabled={!chosen || disabled} onClick={() => chosen && onConfirm(chosen)} className="mt-3 h-9 w-full rounded-full bg-ink text-[12px] font-medium text-canvas transition hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-40">{chosen ? `Continue with ${chosen.say}` : "Select a time to continue"}</button>
  </div>;
}

function BookingDetailsForm({ draft, onSubmit, disabled = false }: { draft: BookingDraft; onSubmit: (details: { name: string; email: string; topic: string }) => void; disabled?: boolean }) {
  const [details, setDetails] = useState({ name: draft.name || "", email: draft.email || "", topic: draft.topic || "" });
  return <form onSubmit={(event) => { event.preventDefault(); onSubmit(details); }} className="mt-2 rounded-2xl border border-rule bg-white/85 p-3">
    <div className="text-[11px] font-medium uppercase tracking-[0.12em] text-ink-mute">Booking details</div>
    <div className="mt-1 text-[12px] text-ink-soft">{draft.say}</div>
    <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
      <input required autoComplete="name" className="field h-9 text-[12px]" placeholder="Your name" value={details.name} onChange={(event) => setDetails({ ...details, name: event.target.value })} />
      <input required type="email" autoComplete="email" className="field h-9 text-[12px]" placeholder="you@email.com" value={details.email} onChange={(event) => setDetails({ ...details, email: event.target.value })} />
    </div>
    <textarea className="field mt-1.5 min-h-[62px] w-full resize-y py-1.5 text-[12px]" maxLength={400}
      placeholder="What do you want to talk about? One or two lines, so the call starts warm." value={details.topic}
      onChange={(event) => setDetails({ ...details, topic: event.target.value })} />
    <button type="submit" disabled={disabled} className="mt-2 h-9 w-full rounded-full bg-ink text-[12px] font-medium text-canvas disabled:cursor-not-allowed disabled:opacity-40">{disabled ? "Confirming…" : "Confirm booking"}</button>
  </form>;
}

export default function PublicPersona() {
  const { handle } = useParams<{ handle: string }>();
  const [p, setP] = useState<Persona | null>(null);
  const [mode, setMode] = useState<"chat" | "voice" | "book">("chat");
  const [copied, setCopied] = useState(false);
  const [mobileActionOpen, setMobileActionOpen] = useState(false);
  const [mobileMode, setMobileMode] = useState<"chat" | "voice" | "book" | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [cid, setCid] = useState("");
  const [busy, setBusy] = useState(false);
  const [human, setHuman] = useState(false);
  const [orb, setOrb] = useState<"idle" | "listening" | "thinking" | "speaking">("idle");
  const [level, setLevel] = useState(0);
  const [lang, setLang] = useState("");
  // Real topics come from what visitors actually asked. Empty until the endpoint answers, and the
  // persona's own questions stand in when it has nothing, so the panel never invents a subject.
  const [topics, setTopics] = useState<{ text: string; asked_count?: number }[] | null>(null);
  const [err, setErr] = useState("");
  const [lat, setLat] = useState<{ stt_ms: number; llm_ms: number; tts_ms: number; total_ms: number; client_ms: number; first_audio_ms: number } | null>(null);
  const [note, setNote] = useState("");
  const [status, setStatus] = useState<{ label: string; since: number } | null>(null);
  const [failed, setFailed] = useState<{ text: string } | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [atBottom, setAtBottom] = useState(true);
  const [, setTick] = useState(0);
  const voiceSince = useRef(0);
  const askedFor = useRef<string>("");
  // The visitor's own words, held so the unanswered offer sends exactly what they asked.
  const [askHardik, setAskHardik] = useState<{ q: string; state: "offer" | "sending" | "sent" | "already" | "quiet" } | null>(null);
  // A call can end because the server ended it - the time limit or a long silence - and it says why in
  // its own words. The page shows that sentence as it arrives instead of inventing a limit of its own.
  const [callEnded, setCallEnded] = useState<{ reason?: string; notice?: string } | null>(null);
  // A turn that runs long gets three plain words in the row the visitor is already watching. Not a
  // banner, not a colour change, and not a claim that anything is wrong.
  const [slowTurn, setSlowTurn] = useState(false);
  const slowTurnTimer = useRef<number | null>(null);
  const barge = useRef<{ stop: () => void } | null>(null);
  const stopPlayback = useRef<(() => void) | null>(null);
  const interrupted = useRef(false);
  const [bookingDraft, setBookingDraft] = useState<BookingDraft | null>(null);
  const rec = useRef<MediaRecorder | null>(null);
  const sttSocket = useRef<WebSocket | null>(null);
  const micStream = useRef<MediaStream | null>(null);
  const raf = useRef<number>(0);
  const callActive = useRef(false);
  const turnStarted = useRef(false);
  const turnStopTimer = useRef<number | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const mobileClose = useRef<HTMLButtonElement>(null);
  const bookingSubmitLock = useRef(false);
  const skipConversationPersist = useRef(false);
  // Embed mode: the same page with the profile stripped away, so it can sit inside someone's site
  // as a chat box. The hook has to sit up here with the rest: React requires the same hooks in the
  // same order on every render, and this component returns early while the persona is loading.
  const [embedded, setEmbedded] = useState(false);
  useEffect(() => { try { setEmbedded(new URLSearchParams(window.location.search).get("embed") === "1"); } catch { /* keep the full page */ } }, []);

  useEffect(() => { api<Persona>(`/api/p/${handle}`).then((persona) => { setP(persona); if (persona.has_voice) setMode("voice"); }).catch(() => setErr("This StandIn does not exist.")); }, [handle]);
  useEffect(() => {
    if (!handle || typeof window === "undefined") return;
    const key = `standin-public-conversation-v1:${handle}`;
    skipConversationPersist.current = true;
    setCid(""); setMsgs([]); setBookingDraft(null);
    try {
      const saved = JSON.parse(localStorage.getItem(key) || "null") as ConversationSnapshot | null;
      const fresh = saved && Date.now() - saved.savedAt < 30 * 24 * 60 * 60 * 1000;
      if (fresh) {
        setCid(typeof saved.conversationId === "string" ? saved.conversationId : "");
        setMsgs(Array.isArray(saved.messages) ? saved.messages.filter((message) => message && (message.role === "visitor" || message.role === "persona" || message.role === "owner") && typeof message.text === "string") : []);
        setBookingDraft(saved.bookingDraft && typeof saved.bookingDraft.start === "string" && typeof saved.bookingDraft.say === "string" ? saved.bookingDraft : null);
      } else if (saved) localStorage.removeItem(key);
    } catch { /* local storage can be unavailable in private browsing */ }
  }, [handle]);
  useEffect(() => {
    if (!handle || typeof window === "undefined") return;
    if (skipConversationPersist.current) { skipConversationPersist.current = false; return; }
    if (!cid && !msgs.length && !bookingDraft) return;
    try { localStorage.setItem(`standin-public-conversation-v1:${handle}`, JSON.stringify({ conversationId: cid, messages: msgs, bookingDraft, savedAt: Date.now() } satisfies ConversationSnapshot)); } catch { /* a full or disabled storage must not interrupt chat */ }
  }, [handle, cid, msgs, bookingDraft]);
  useEffect(() => { if (atBottom) end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy, atBottom]);
  useEffect(() => {
    let live = true;
    api(`/api/p/${handle}/top-questions?limit=5`)
      .then((data: any) => { if (live) setTopics((data?.questions || []).filter((q: any) => q?.text).map((q: any) => ({ text: q.text, asked_count: q.asked_count }))); })
      .catch((error: any) => { if (DEV) console.warn("[standin] top-questions fell back to the persona's own questions:", error?.message || error); if (live) setTopics([]); });
    return () => { live = false; };
  }, [handle]);
  useEffect(() => { if (!busy) return; const id = setInterval(() => setTick((n) => n + 1), 500); return () => clearInterval(id); }, [busy]);
  useEffect(() => { if (orb !== "thinking") return; const id = setInterval(() => setTick((n) => n + 1), 500); return () => clearInterval(id); }, [orb]);
  useEffect(() => {
    const locked = mobileActionOpen || !!mobileMode;
    if (!locked) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.setTimeout(() => mobileClose.current?.focus(), 0);
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") { setMobileActionOpen(false); setMobileMode(null); } };
    window.addEventListener("keydown", onKey);
    return () => { document.body.style.overflow = previous; window.removeEventListener("keydown", onKey); };
  }, [mobileActionOpen, mobileMode]);
  useEffect(() => () => {
    callActive.current = false;
    if (turnStopTimer.current) window.clearTimeout(turnStopTimer.current);
    if (rec.current?.state === "recording") rec.current.stop();
    micStream.current?.getTracks().forEach((t) => t.stop());
    micStream.current = null;
    speechSynthesis?.cancel();
    cancelAnimationFrame(raf.current);
  }, []);
  useEffect(() => {
    if (!cid) return;
    return connectWs(`/ws/conversations/${cid}`, (d) => {
      if (d.type === "takeover") setHuman(d.on);
      if (d.type === "message" && d.role === "owner") setMsgs((m) => [...m, { role: "owner", text: d.text }]); });
  }, [cid]);

  const accent = ACCENTS[p?.accent || "lilac"] || ACCENTS.lilac;

  async function send(t = text) {
    if (!t.trim() || busy) return;
    const requestStarted = performance.now();
    const streamId = typeof crypto !== "undefined" && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
    setMsgs((m) => [...m, { role: "visitor", text: t }, { role: "persona", text: "", id: streamId }]); setText(""); setBusy(true); setFailed(null); setAskHardik(null);
    setStatus({ label: "Thinking", since: performance.now() });
    setSlowTurn(false);
    if (slowTurnTimer.current) window.clearTimeout(slowTurnTimer.current);
    slowTurnTimer.current = window.setTimeout(() => setSlowTurn(true), 4500);
    try {
      const response = await fetch(`${API}/api/p/${handle}/chat/stream`, { method: "POST", headers: { "Content-Type": "application/json", ...(token() ? { Authorization: `Bearer ${token()}` } : {}) }, body: JSON.stringify({ text: t, conversation_id: cid }) });
      if (!response.ok || !response.body) throw new Error("The conversation could not be reached.");
      const reader = response.body.getReader(); const decoder = new TextDecoder(); let pending = ""; let tools: any[] = [];
      const updateReply = (reply: string, nextTools = tools, nextSources: { id?: string; used?: boolean }[] = []) => setMsgs((messages) => { const next = [...messages]; const index = next.findIndex((message) => message.id === streamId); if (index < 0) return next; next[index] = { ...next[index], role: "persona", text: reply, tools: nextTools, sources: nextSources }; return next; });
      for (;;) {
        const { value, done } = await reader.read(); if (done) break;
        pending += decoder.decode(value, { stream: true });
        let newline; while ((newline = pending.indexOf("\n")) >= 0) {
          const line = pending.slice(0, newline).trim(); pending = pending.slice(newline + 1); if (!line) continue;
          const event = JSON.parse(line);
          if (event.type === "conversation") setCid(event.conversation_id);
          else if (event.type === "text") { setStatus((current) => current && current.label === "Writing" ? current : { label: "Writing the answer", since: current?.since || performance.now() }); setMsgs((messages) => { const next = [...messages]; const index = next.findIndex((message) => message.id === streamId); if (index < 0) return next; next[index] = { ...next[index], text: `${next[index].text}${event.delta}` }; return next; }); }
          else if (event.type === "tool") { tools = [...tools, { name: event.name, result: event.result }]; setStatus((current) => ({ label: event.name === "check_availability" ? "Checking the calendar" : event.name === "book_meeting" ? "Booking the meeting" : "Saving your details", since: current?.since || performance.now() })); }
          else if (event.type === "done") {
            // The server decides whether an answer was a non-answer, in the same code that writes the
            // instruction to say so. The page does not read the wording: a prompt change would make a
            // phrase list stop matching, and nothing on screen would look wrong.
            const unanswered = event.unanswered === true;
            setStatus(null); if (!event.takeover && unanswered) setAskHardik({ q: t, state: "offer" }); if (askedFor.current) { const code = askedFor.current; askedFor.current = ""; setLang(answeredIn(event.reply || "", code) ? code : ""); } setCid(event.conversation_id || cid); setHuman(event.takeover); updateReply(event.reply || "", event.tools || tools, Array.isArray(event.sources) ? event.sources : []); if (event.tools?.some((tool: any) => tool.name === "book_meeting" && tool.result?.booked)) setBookingDraft(null); const elapsed = performance.now() - requestStarted; if (elapsed >= 4500) window.dispatchEvent(new CustomEvent("standin:latency", { detail: { ms: Math.round(elapsed), mode: "chat" } }));  }
          else if (event.type === "error") throw new Error(event.message || "The conversation could not be reached.");
        }
      }
    } catch (error: any) {
      setStatus(null);
      setFailed({ text: t });
      setMsgs((messages) => messages.filter((message) => !(message.id === streamId && !message.text)));
    }
    finally { setBusy(false); setStatus(null); setSlowTurn(false); if (slowTurnTimer.current) { window.clearTimeout(slowTurnTimer.current); slowTurnTimer.current = null; } }
  }

  async function askTheOwner() {
    if (!askHardik || askHardik.state !== "offer") return;
    const question = askHardik.q;
    setAskHardik({ q: question, state: "sending" });
    try {
      const response = await fetch(`${API}/api/p/${handle}/questions`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...(token() ? { Authorization: `Bearer ${token()}` } : {}) },
        body: JSON.stringify({ text: question, conversation_id: cid || undefined, language: (lang || "").split("-")[0] || undefined }),
      });
      if (response.status === 429 || response.status === 422) { setAskHardik({ q: question, state: "quiet" }); return; }
      if (!response.ok) { setAskHardik({ q: question, state: "quiet" }); return; }
      const data = await response.json().catch(() => ({}));
      setAskHardik({ q: question, state: data?.duplicate ? "already" : "sent" });
    } catch { setAskHardik({ q: question, state: "quiet" }); }
  }

  function meter(stream: MediaStream | null, el?: HTMLAudioElement) {
    const ctx = new AudioContext(); const an = ctx.createAnalyser(); an.fftSize = 256;
    (el ? ctx.createMediaElementSource(el) : ctx.createMediaStreamSource(stream!)).connect(an);
    if (el) an.connect(ctx.destination);
    const data = new Uint8Array(an.frequencyBinCount);
    const tick = () => { an.getByteFrequencyData(data); setLevel(data.reduce((a, b) => a + b, 0) / data.length / 90); raf.current = requestAnimationFrame(tick); };
    tick(); return () => { cancelAnimationFrame(raf.current); ctx.close(); setLevel(0); };
  }

  async function startTalk() {
    if (rec.current?.state === "recording") return;
    setErr("");
    try {
      const stream = micStream.current?.active ? micStream.current : await navigator.mediaDevices.getUserMedia({ audio: true });
      micStream.current = stream;
      // Stream the mic to the server's Sarvam STT socket while the visitor is still talking, so the
      // transcript is already in hand when they stop instead of costing a full round trip after.
      const heard = { text: "", partial: "" };
      let sttWs: WebSocket | null = null;
      let pcmCtx: AudioContext | null = null;
      try {
        sttWs = new WebSocket(`${API.replace(/^http/, "ws")}/ws/stt/${handle}`);
        sttSocket.current = sttWs;
        sttWs.binaryType = "arraybuffer";
        sttWs.onmessage = (ev) => {
          try {
            const m = JSON.parse(ev.data);
            if (m.type === "final" && m.text) heard.text = m.text;
            else if (m.type === "partial" && m.text) { heard.partial = m.text; setNote(`"${m.text}"`); }
            // The silence watchdog runs on this socket, because this is the socket that hears the
            // microphone. It sends the same call_ended shape the voice stream uses.
            else if (m.type === "call_ended") { setCallEnded({ reason: m.reason, notice: m.notice }); endCall(); }
          } catch { /* ignore malformed frames */ }
        };
        pcmCtx = new AudioContext({ sampleRate: 16000 });
        const pcmSrc = pcmCtx.createMediaStreamSource(stream);
        const proc = pcmCtx.createScriptProcessor(4096, 1, 1);
        proc.onaudioprocess = (ev) => {
          if (!sttWs || sttWs.readyState !== WebSocket.OPEN) return;
          const f = ev.inputBuffer.getChannelData(0);
          const i16 = new Int16Array(f.length);
          for (let i = 0; i < f.length; i++) i16[i] = Math.max(-1, Math.min(1, f[i])) * 0x7fff;
          sttWs.send(i16.buffer);
        };
        pcmSrc.connect(proc); proc.connect(pcmCtx.destination);
      } catch { /* streaming STT is best effort; the server still transcribes the clip */ }
      const ctx = new AudioContext(); const source = ctx.createMediaStreamSource(stream); const analyser = ctx.createAnalyser(); analyser.fftSize = 512; source.connect(analyser);
      const samples = new Uint8Array(analyser.frequencyBinCount); const chunks: Blob[] = [];
      const r = new MediaRecorder(stream); rec.current = r;
      r.ondataavailable = (e) => chunks.push(e.data);
      const stopTurn = () => { if (r.state === "recording") r.stop(); };
      let noiseFloor = 2.5; let speechFrames = 0; let quietFrames = 0;
      const listen = () => {
        analyser.getByteTimeDomainData(samples);
        const volume = samples.reduce((sum, value) => sum + Math.abs(value - 128), 0) / samples.length;
        setLevel(Math.min(1, volume / 18));
        if (!turnStarted.current) {
          noiseFloor = noiseFloor * 0.96 + volume * 0.04;
          const threshold = Math.max(4, noiseFloor * 2.1);
          speechFrames = volume > threshold ? speechFrames + 1 : 0;
          if (speechFrames >= 3) { turnStarted.current = true; quietFrames = 0; }
        } else {
          const threshold = Math.max(3.5, noiseFloor * 1.35);
          if (volume > threshold) {
            quietFrames = 0;
            if (turnStopTimer.current) { window.clearTimeout(turnStopTimer.current); turnStopTimer.current = null; }
          } else quietFrames += 1;
          if (quietFrames >= 4 && !turnStopTimer.current) turnStopTimer.current = window.setTimeout(stopTurn, 650);
        }
        if (r.state === "recording") raf.current = requestAnimationFrame(listen);
      };
      r.onstop = async () => {
        cancelAnimationFrame(raf.current); if (turnStopTimer.current) window.clearTimeout(turnStopTimer.current); turnStopTimer.current = null;
        source.disconnect(); await ctx.close();
        try {
          // Ask for the final transcript and leave as soon as it lands. The socket usually has it
          // within a couple of frames; the wait only exists so a slow final cannot be lost.
          if (sttWs?.readyState === WebSocket.OPEN) sttWs.send("end");
          const askedAt = performance.now();
          while (!heard.text && performance.now() - askedAt < 700) await new Promise((r) => window.setTimeout(r, 25));
          sttWs?.close(); await pcmCtx?.close();
        } catch { /* already gone */ }
        if (!callActive.current) { stream.getTracks().forEach((t) => t.stop()); if (micStream.current === stream) micStream.current = null; }
        setLevel(0);
        const heardText = (heard.text || heard.partial).trim();
        const captured = turnStarted.current && chunks.length > 0;
        if (!captured && !heardText) {
          setOrb("idle");
          if (callActive.current) window.setTimeout(() => startTalk(), 300);
          return;
        }
        const blob = captured ? new Blob(chunks, { type: r.mimeType }) : new Blob([new Uint8Array(0)], { type: "audio/wav" });
        await voiceTurn(blob, heardText, () => { if (callActive.current) startTalk(); });
      };
      r.start(); setOrb("listening");
      turnStarted.current = false; listen();
      window.setTimeout(() => r.state === "recording" && stopTurn(), 28000);
    } catch { setErr("Microphone is blocked. Type below instead, or allow mic access."); }
  }

  function stopBarge() { barge.current?.stop(); barge.current = null; }

  /** While StandIn is speaking, listen for the visitor starting to talk. Speaking over it fades the
   *  answer out and starts listening immediately. If the mic cannot be opened, nothing changes:
   *  the conversation stays turn-based, exactly as before. */
  async function startBargeIn() {
    if (barge.current) return;
    try {
      const stream = micStream.current || await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext(); const src = ctx.createMediaStreamSource(stream);
      const an = ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
      const data = new Uint8Array(an.frequencyBinCount);
      let hot = 0, raf = 0, stopped = false;
      const stop = () => { if (stopped) return; stopped = true; cancelAnimationFrame(raf); try { src.disconnect(); } catch { /* already gone */ } ctx.close().catch(() => {}); if (barge.current?.stop === stop) barge.current = null; };
      const loop = () => {
        if (stopped) return;
        an.getByteTimeDomainData(data);
        let sum = 0; for (const v of data) { const x = (v - 128) / 128; sum += x * x; }
        hot = Math.sqrt(sum / data.length) > 0.055 ? hot + 1 : 0;
        if (hot >= 9) {  // about a quarter second of speech, so a cough or a door does not cut it off
          stop(); interrupted.current = true;
          try { stopPlayback.current?.(); } catch { /* nothing playing */ }
          cancelAnimationFrame(raf); setLevel(0); setNote("Listening, go ahead.");
          if (callActive.current) startTalk();
          return;
        }
        raf = requestAnimationFrame(loop);
      };
      barge.current = { stop }; loop();
    } catch { /* mic unavailable: turn-based behaviour, as before */ }
  }

  function beginCall() { callActive.current = true; setCallEnded(null); setNote("Live conversation on — pause briefly when you finish speaking."); startTalk(); }
  function endCall() {
    callActive.current = false; speechSynthesis?.cancel(); cancelAnimationFrame(raf.current); stopBarge(); stopPlayback.current = null; interrupted.current = false;
    try { if (sttSocket.current?.readyState === WebSocket.OPEN) sttSocket.current.send("end"); } catch { /* already closing */ }
    if (turnStopTimer.current) window.clearTimeout(turnStopTimer.current);
    if (rec.current?.state === "recording") rec.current.stop();
    micStream.current?.getTracks().forEach((t) => t.stop());
    micStream.current = null;
    setOrb("idle"); setLevel(0); setNote("");
  }

  /** Plays reply segments back to back (first one starts while later ones are queued).
   *  With no real TTS audio it falls back to the browser's speech engine. Resolves with the time the first audio started. */
  function playQueue(reply: string, segs: string[], language: string): Promise<number> {
    return new Promise((resolve) => {
      let started = 0; const mark = () => { if (!started) { started = performance.now(); resolve(started); } };
      const done = () => { stopBarge(); stopPlayback.current = null; setOrb(interrupted.current ? "listening" : "idle"); mark(); };
      if (!reply) return done();
      setOrb("speaking");
      if (!segs.length) {
        if (typeof speechSynthesis === "undefined") return done();
        const u = new SpeechSynthesisUtterance(reply); u.lang = language === "hinglish" ? "hi-IN" : language || "en-IN";
        u.onstart = mark; u.onend = done; u.onerror = done; speechSynthesis.cancel(); speechSynthesis.speak(u);
        let fake = 0; const pulse = () => { if (speechSynthesis.speaking) { setLevel(0.3 + 0.4 * Math.abs(Math.sin((fake += 0.25)))); raf.current = requestAnimationFrame(pulse); } else setLevel(0); };
        pulse(); setTimeout(() => { if (!started) done(); }, 1500 + reply.length * 90); return;
      }
      const queue = segs.map((b) => { const el = new Audio(`data:audio/wav;base64,${b}`); el.preload = "auto"; return el; });
      stopPlayback.current = () => queue.forEach((el) => { el.pause(); });
      startBargeIn();
      const next = (i: number) => {
        if (i >= queue.length) return done();
        const el = queue[i]; const stop = meter(null, el);
        el.onplaying = mark; el.onended = () => { stop(); next(i + 1); }; el.onerror = () => { stop(); next(i + 1); };
        el.play().catch(() => { stop(); next(i + 1); });
      };
      next(0);
    });
  }

  /** Streaming voice turn: reads NDJSON from /voice/stream, shows LLM tokens as they arrive and
   *  schedules raw PCM16 chunks (Timbre SSE) back to back on one AudioContext, so the first
   *  sentence plays while the rest is still being generated. Falls back to the batch endpoint. */
  async function voiceTurn(blob: Blob, hint = "", afterSpeaking?: () => void) {
    setOrb("thinking"); setNote(""); voiceSince.current = performance.now();
    const fd = new FormData();
    try { fd.append("audio", await encodeWav(blob), "turn.wav"); } catch { fd.append("audio", blob, "turn.webm"); }
    fd.append("conversation_id", cid); fd.append("text_hint", hint);
    if (hint.trim()) fd.append("skip_stt", "1");
    const t0 = performance.now();
    let res: Response;
    try { res = await fetch(`${API}/api/p/${handle}/voice/stream`, { method: "POST", body: fd }); if (!res.ok || !res.body) throw 0; }
    catch { return voiceTurnBatch(fd, t0, afterSpeaking); }
    const ctx = new AudioContext(); const an = ctx.createAnalyser(); an.fftSize = 256; an.connect(ctx.destination);
    const data = new Uint8Array(an.frequencyBinCount);
    const tick = () => { an.getByteFrequencyData(data); setLevel(data.reduce((a, b) => a + b, 0) / data.length / 90); raf.current = requestAnimationFrame(tick); };
    let rate = 24000, at = 0, firstAudio = 0, reply = "", language = "", mock = false, carry = new Uint8Array(0);
    const speakLocal: string[] = [];
    const play = (b64: string) => {
      const raw = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      const bytes = new Uint8Array(carry.length + raw.length); bytes.set(carry); bytes.set(raw, carry.length);
      const n = bytes.length >> 1; carry = bytes.slice(n * 2);
      if (!n) return;
      const dv = new DataView(bytes.buffer); const buf = ctx.createBuffer(1, n, rate); const ch = buf.getChannelData(0);
      for (let i = 0; i < n; i++) ch[i] = dv.getInt16(i * 2, true) / 32768;
      const src = ctx.createBufferSource(); src.buffer = buf; src.connect(an);
      if (!firstAudio) { firstAudio = performance.now(); setOrb("speaking"); tick(); at = ctx.currentTime + 0.05; stopPlayback.current = () => { try { ctx.close(); } catch { /* already closed */ } }; startBargeIn(); }
      at = Math.max(at, ctx.currentTime); src.start(at); at += buf.duration;
    };
    const reader = res.body.getReader(); const dec = new TextDecoder(); let pending = "";
    try {
      for (;;) {
        const { value, done } = await reader.read(); if (done) break;
        pending += dec.decode(value, { stream: true });
        let i; while ((i = pending.indexOf("\n")) >= 0) {
          const line = pending.slice(0, i); pending = pending.slice(i + 1); if (!line.trim()) continue;
          const e = JSON.parse(line);
          if (e.type === "transcript") {
            setCid(e.conversation_id); setLang(e.language); language = e.language; rate = e.rate || 24000;
            setMsgs((m) => [...m, { role: "visitor", text: e.text }, { role: "persona", text: "" }]);
          } else if (e.type === "text") {
            reply += e.delta; const r = reply;
            setMsgs((m) => { const c = [...m]; c[c.length - 1] = { ...c[c.length - 1], text: r }; return c; });
          } else if (e.type === "audio") { if (e.mock) mock = true; else play(e.pcm); }
          else if (e.type === "speak_fallback") speakLocal.push(e.text);
          else if (e.type === "call_ended") { setCallEnded({ reason: e.reason, notice: e.notice }); endCall(); }
          else if (e.type === "done") {
            if (e.reply) setMsgs((m) => { const c = [...m]; c[c.length - 1] = { role: "persona", text: e.reply, tools: e.tools }; return c; });
            if (DEV && e.fallback?.length) setNote(`Fallback: ${e.fallback.join(", ")}`);
            else if (DEV && mock) setNote("Demo voice (browser speech) until a voice provider key is set");
            const L = e.latency || {};
            if (L.total_ms >= 4500) window.dispatchEvent(new CustomEvent("standin:latency", { detail: { ms: L.total_ms, mode: "voice" } }));
            setLat({ stt_ms: L.stt_ms, llm_ms: L.first_token_ms ? L.first_token_ms - L.stt_ms : L.llm_ms, tts_ms: L.first_audio_ms && L.first_sentence_ms ? Math.max(0, L.first_audio_ms - Math.min(L.first_sentence_ms, L.filler_ms || 1e9)) : 0,
              total_ms: L.total_ms, client_ms: Math.round((firstAudio || performance.now()) - t0), first_audio_ms: Math.round((firstAudio || performance.now()) - t0) });
            reply = e.reply || reply;
          }
        }
      }
    } catch { setErr("Voice stream interrupted."); }
    const finish = () => {
      cancelAnimationFrame(raf.current); setLevel(0); stopBarge(); stopPlayback.current = null;
      if (interrupted.current) { interrupted.current = false; setOrb(callActive.current ? "listening" : "idle"); try { ctx.close(); } catch { /* already closed */ } return; }
      setOrb("idle"); ctx.close(); afterSpeaking?.();
    };
    if (firstAudio) setTimeout(finish, Math.max(0, (at - ctx.currentTime) * 1000) + 150);
    else if (mock || speakLocal.length) {
      cancelAnimationFrame(raf.current); setLevel(0); ctx.close();
      playQueue(mock ? reply : speakLocal.join(" "), [], language).then(() => afterSpeaking?.());
    }
    else finish();
  }

  async function voiceTurnBatch(fd: FormData, t0: number, afterSpeaking?: () => void) {
    try {
      const d = await api(`/api/p/${handle}/voice`, { method: "POST", body: fd });
      setCid(d.conversation_id); setLang(d.language || "");
      setMsgs((m) => [...m, { role: "visitor", text: d.transcript }, ...(d.reply ? [{ role: "persona" as const, text: d.reply, tools: d.tools }] : [])]);
      if (d.tools?.some((tool: any) => tool.name === "book_meeting" && tool.result?.booked)) setBookingDraft(null);
      setNote(DEV ? (d.fallback?.length ? `Fallback: ${d.fallback.join(", ")}` : d.mock_tts ? "Demo voice (browser speech) until a voice provider key is set" : "") : "");
      const segs: string[] = d.segments?.length ? d.segments : d.audio ? [d.audio] : [];
      const first = await playQueue(d.reply, d.mock_tts ? [] : segs, d.language);
      if (d.latency) setLat({ ...d.latency, client_ms: Math.round(first - t0), first_audio_ms: Math.round(first - t0) });
      afterSpeaking?.();
    } catch { setOrb("idle"); setErr("Voice request failed."); }
  }

  if (err && !p) return <main className="grid min-h-screen place-items-center"><Backdrop /><div className="glass px-6 py-5 text-[13.5px] text-ink-soft">{err}</div></main>;
  if (!p) return <main className="grid min-h-screen place-items-center"><Backdrop /><StandInLoader label="Finding this StandIn" /></main>;

  const first = p.name.split(" ")[0];
  const initials = p.name.split(" ").map((w) => w[0]).join("").slice(0, 2);
  // One mark: the product's drawn mark, at 22px in the header and 150px in the orb. An uploaded
  // photo wins, because that is the owner's own face rather than a second brand.
  // One identity on the page: the product's drawn mark lives in the header, and the persona is a
  // monogram (or the owner's own photo). No second brand, and no generic silhouette either.
  const avatarImage = p.avatar_url ? `${API}${p.avatar_url}` : "";
  const share = typeof window !== "undefined" ? window.location.href : "";
  const spoken = (p.languages || []).map((code) => LANG[code] || LANG[`${code}-IN`] || code).filter(Boolean);
  // The call limits are the server's, read from the same config the watchdog enforces. The numbers
  // below are only a fallback for a server that does not send the fields yet.
  const callMaxMinutes = typeof p.call_max_minutes === "number" && p.call_max_minutes > 0 ? p.call_max_minutes : 10;
  const callSilenceSeconds = typeof p.call_silence_seconds === "number" && p.call_silence_seconds > 0 ? p.call_silence_seconds : 45;
  // The trust card states only what this page actually holds, so it can never promise knowledge the
  // persona does not have. Counts come from the fields the visitor can already see.
  const topicCards: { text: string; asked_count?: number }[] = (topics && topics.length ? topics : (p.faqs || []).map((f) => ({ text: f.q }))).slice(0, 4);
  const knows: string[] = [];
  if (p.headline || p.bio) knows.push(`what ${first} does`);
  if (p.rates) knows.push("rates");
  if (p.faqs.length === 1) knows.push("1 answer written on the page");
  else if (p.faqs.length > 1) knows.push(`${p.faqs.length} answers written on the page`);
  if (p.links.length === 1) knows.push("1 link");
  else if (p.links.length > 1) knows.push(`${p.links.length} links`);
  if (spoken.length === 1) knows.push(`the language ${first} speaks`);
  else if (spoken.length > 1) knows.push(`the languages ${first} speaks`);
  const spokenList = spoken.length ? spoken.join(" · ") : "English · Hindi";
  // Questions a visitor can actually ask this persona. Their own FAQ first, then what the page
  // already knows about them, so a StandIn with no documents is never a blank box.
  const askable = (p.faqs || []).map((faq) => faq.q).filter(Boolean).slice(0, 3);
  if (!askable.length) {
    if (p.headline || p.bio) askable.push("What do you work on?");
    if (p.rates) askable.push("What do you charge?");
    if ((p.languages || []).length > 1) askable.push("Which languages can I talk to you in?");
    if (p.links.length) askable.push("Where can I see your work?");
    askable.push("Can we book a call this week?");
  }
  const TABS = [["chat", "Chat", MessageSquare], ["voice", "Talk", AudioLines]] as const;
  const latestBookingMessage = [...msgs].reverse().find((message) => (message.tools || []).some((tool: any) => tool.name === "check_availability" || tool.name === "book_meeting"));
  const bookingComplete = !!latestBookingMessage?.tools?.some((tool: any) => tool.name === "book_meeting" && tool.result?.booked);
  const latestAvailabilityIndex = [...msgs].map((message, index) => ({ message, index })).reverse().find(({ message }) => (message.tools || []).some((tool: any) => tool.name === "check_availability" && (tool.result?.slots || []).length > 0))?.index ?? -1;
  const latestVoiceSlots = ([...msgs].reverse().map((message) => (message.tools || []).flatMap((tool: any) => tool.name === "check_availability" ? (tool.result?.slots || []) : [])).find((slots) => slots.length > 0) || []) as BookingSlot[];
  const chooseSlot = (slot: BookingSlot) => { setBookingDraft(slot); setNote(`Selected ${slot.say}. Add your details to continue.`); };
  async function submitBooking(details: { name: string; email: string; topic: string }) {
    if (!bookingDraft || busy || bookingSubmitLock.current) return;
    bookingSubmitLock.current = true;
    const slot = bookingDraft;
    setBusy(true);
    setMsgs((messages) => [...messages, { role: "visitor", text: `I’d like to book ${slot.say}.` }]);
    try {
      const result = await api(`/api/p/${handle}/book`, { method: "POST", body: JSON.stringify({ start: slot.start, name: details.name, email: details.email, topic: details.topic, conversation_id: cid }) });
      setMsgs((messages) => [...messages, { role: "persona", text: `Your meeting is confirmed for ${result.label} (${result.minutes} min).`, tools: [{ name: "book_meeting", result: { booked: true, on_calendar: result.on_calendar !== false } }] }]);
      setBookingDraft(null);
    } catch (error: any) {
      setMsgs((messages) => [...messages, { role: "persona", text: error?.message || "I couldn’t confirm that time. Please choose another available slot." }]);
    } finally { bookingSubmitLock.current = false; setBusy(false); }
  }
  const modeContent = mode === "book" ? <BookPanel handle={handle} first={first} conversationId={cid} />
    : mode === "voice" ? (
      <div data-lenis-prevent="true" className="standin-scrollbar flex min-h-0 flex-1 items-start overflow-y-auto overscroll-contain bg-paper-2/30 p-3 [touch-action:pan-y] md:p-5" onWheel={(event) => event.stopPropagation()}>
        <div className="glass mx-auto flex w-full max-w-[760px] flex-col rounded-[30px] p-4 md:p-6">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-[0.14em] text-ink-mute">Live voice</span>
            <span className="text-[11.5px] text-ink-mute">{lang ? `Hearing ${LANG[lang] || lang}` : `Speaks ${spokenList}`}</span>
          </div>

          <div className="flex flex-1 flex-col items-center justify-center gap-3 py-2">
            <VoiceOrb size={136} state={orb} level={level} />
            <div className="text-center">
              <div className="display text-[19px] leading-tight">{{ idle: callActive.current ? "Your turn" : `Talk to ${first}'s StandIn`, listening: "Listening", thinking: "Thinking", speaking: `${first}'s StandIn is speaking` }[orb]}</div>
              <div className="mx-auto mt-1 max-w-[330px] text-[12.5px] leading-relaxed text-ink-soft">
                {callActive.current ? "Speak naturally. Your turn is sent after a short pause." : `It answers as ${first}, in ${spokenList}.`}
              </div>
            </div>

            {msgs.length === 0 ? (
              <div className="w-full max-w-[430px]">
                <div className="text-center text-[11px] font-medium uppercase tracking-[0.12em] text-ink-mute">Say one of these to start</div>
                <div className="mt-2 flex flex-wrap justify-center gap-1.5">
                  {topicCards.slice(0, 2).map((topic) => (
                    <button key={topic.text} type="button" onClick={() => { if (!callActive.current) beginCall(); send(topic.text); }}
                      className="rounded-full border border-rule bg-white/80 px-3 py-1.5 text-[12.5px] text-ink-soft transition hover:bg-white hover:text-ink">
                      “{topic.text}”
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="w-full max-w-[440px] space-y-2">
                {msgs.slice(-2).map((m, i) => (
                  <p key={i} className={m.role === "visitor" ? "ml-auto max-w-[92%] rounded-2xl rounded-br-md bg-ink px-3 py-2 text-right text-[13px] leading-relaxed text-canvas" : "mr-auto max-w-[92%] rounded-2xl rounded-bl-md bg-white/85 px-3 py-2 text-[13px] leading-relaxed text-ink"}>{m.text}</p>
                ))}
              </div>
            )}

            <div className="flex flex-col items-center">
              {callEnded && !callActive.current && (
                <div className="hairline mb-2 w-full max-w-[430px] rounded-2xl bg-white/80 px-3.5 py-3 text-center">
                  <div className="eyebrow">Call ended</div>
                  <p className="mt-1 text-[12.5px] leading-snug text-ink-soft">{callEnded.notice || "The call has ended. You can start it again whenever you like."}</p>
                </div>)}
              {note && <div className="mb-2 text-center text-[11.5px] text-ink-mute">{note}</div>}
              <motion.button aria-label={callActive.current ? "End live conversation" : "Start live conversation"} whileTap={{ scale: 0.94 }} onClick={() => callActive.current ? endCall() : beginCall()}
                className="grid h-14 w-14 place-items-center rounded-full text-white" style={{ background: orb === "listening" ? accent.deep : "var(--color-ink)" }}>
                {callActive.current ? <Square size={18} /> : <Mic size={20} />}
              </motion.button>
              <div className="mt-2 text-center text-[11.5px] text-ink-mute tnum">
                {orb === "thinking"
                  ? `Thinking · ${Math.max(0, Math.round((performance.now() - voiceSince.current) / 1000))}s`
                  : callActive.current ? "Tap to end" : lat?.total_ms ? `Tap to start · last answer took ${(lat.total_ms / 1000).toFixed(1)}s` : "Tap to start · answers start in about 5 seconds"}
              </div>
              {DEV && lat && <div className="mt-2 flex flex-wrap justify-center gap-1 text-[11px]">{([["Hear", lat.stt_ms], ["First token", lat.llm_ms], ["TTS chunk", lat.tts_ms], ["First audio", lat.first_audio_ms]] as const).map(([k, v]) => (
                <span key={k} className="hairline rounded-full bg-white/70 px-2 py-0.5 text-ink-soft">{k} <span className="font-medium text-ink tnum">{((v || 0) / 1000).toFixed(1)}s</span></span>))}</div>}
              {err && <p className="mt-2 text-center text-[12.5px] text-peach-deep">{err}</p>}
            </div>

            {/* The limits are the server's, enforced by its watchdog, so the page states them as facts in
                the one place they apply - before a visitor starts talking, not after a call stops. */}
            <div className="w-full max-w-[430px] border-t border-rule/70 pt-2.5 text-center text-[11.5px] leading-relaxed text-ink-mute">
              A call ends after {callMaxMinutes} {callMaxMinutes === 1 ? "minute" : "minutes"}, or after {callSilenceSeconds} {callSilenceSeconds === 1 ? "second" : "seconds"} with no sound. You are talking to an AI, not to {first}.
            </div>
          </div>

          {latestVoiceSlots.length > 0 && !bookingDraft && !bookingComplete && <div className="mt-3 w-full"><SlotPicker slots={latestVoiceSlots} onConfirm={chooseSlot} disabled={busy} /></div>}
          {bookingDraft && <div className="mt-3 w-full"><BookingDetailsForm draft={bookingDraft} onSubmit={submitBooking} disabled={busy} /></div>}
        </div>
      </div>
    ) : (
      <>
        <div data-lenis-prevent="true" className="standin-scrollbar relative min-h-0 flex-1 space-y-3 overflow-y-scroll overscroll-contain px-3 py-4 [touch-action:pan-y]" onWheel={(event) => event.stopPropagation()}
          onScroll={(event) => { const el = event.currentTarget; setAtBottom(el.scrollHeight - el.scrollTop - el.clientHeight < 80); }}>
          {msgs.length > 30 && !showAll && (
            <button onClick={() => setShowAll(true)} className="mx-auto block rounded-full border border-rule bg-white/80 px-3 py-1 text-[12px] text-ink-soft hover:text-ink">
              Show the {msgs.length - 30} earlier message{msgs.length - 30 > 1 ? "s" : ""}
            </button>)}
          {msgs.length === 0 && (
            <div className="mx-auto flex min-h-[calc(100%-0.5rem)] w-full max-w-[540px] flex-col justify-center">
              <div className="flex flex-col items-start gap-2.5 sm:flex-row sm:items-center sm:gap-3">
                <Orb size={48} color={accent.soft} deep={accent.deep} initials={initials} image={avatarImage} />
                <div className="min-w-0">
                  <h2 className="display text-[23px] leading-[1.15] sm:text-[27px] sm:leading-[1.1]">Hi, I&rsquo;m {first}&rsquo;s StandIn.</h2>
                  <p className="mt-0.5 text-[13px] leading-snug text-ink-soft">Ask about the work, the rates, or when there is time for a call.</p>
                </div>
              </div>
              {/* Topics, not pills: four real subjects a visitor can open, ordered by how often they
                  were actually asked when the server says so. */}
              <div className="mt-5 divide-y divide-rule/60 border-y border-rule/60">
                {topicCards.map((topic) => (
                  <button key={topic.text} onClick={() => send(topic.text)}
                    className="group flex min-h-[46px] w-full items-center gap-3 py-2.5 text-left transition-colors hover:bg-white/60">
                    <span className="min-w-0 flex-1 text-[13.5px] leading-snug text-ink">{topic.text}</span>
                    {(topic.asked_count || 0) > 1 && <span className="shrink-0 text-[11px] text-ink-mute tnum">{topic.asked_count}x</span>}
                    <ArrowUpRight size={13} className="shrink-0 text-ink-mute group-hover:text-ink" />
                  </button>))}
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-3">
                {p.has_voice && <button onClick={() => setMode("voice")} className="inline-flex h-10 items-center gap-2 rounded-full bg-ink px-4 text-[13px] font-medium text-canvas"><AudioLines size={14} />Talk instead of typing</button>}
                <span className="text-[11.5px] text-ink-mute">Answers in {spokenList}</span>
              </div>
            </div>
          )}
          <AnimatePresence initial={false}>
            {(showAll ? msgs : msgs.slice(-30)).map((m, i) => {
              // Keep an empty assistant message as the streaming target in state,
              // but never render it as a second empty chat bubble beside the
              // dedicated typing indicator below.
              if (m.role === "persona" && !m.text) return null;
              return <motion.div key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className={m.role === "visitor" ? "flex justify-end" : "flex justify-start"}>
                <div className="max-w-[78%]">
                  {m.role === "owner" && <div className="mb-0.5 text-[11px] font-medium text-peach-deep">{p.name} (live)</div>}
                  <div className={m.role === "visitor" ? "rounded-2xl rounded-br-md bg-ink px-3.5 py-2 text-[13.5px] leading-relaxed text-canvas" : "hairline whitespace-pre-wrap rounded-2xl rounded-bl-md px-3.5 py-2 text-[13.5px] leading-relaxed"} style={m.role === "visitor" ? {} : { background: m.role === "owner" ? "#f8dacb" : "#fbfbfd" }}>{m.text}</div>
                  {m.role === "persona" && sourceLine(m.sources) && <div className="mt-1.5 text-[11.5px] text-ink-mute">{sourceLine(m.sources)}</div>}
                  {m.role === "persona" && (m.tools || []).some((t: any) => t.name === "book_meeting" && t.result?.booked) && <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11.5px] text-ink-mute">
                    <span>{(m.tools || []).some((t: any) => t.name === "book_meeting" && t.result?.on_calendar) ? `On ${first}\u2019s calendar` : `Saved in ${first}\u2019s StandIn`}</span>
                    {(() => { const tok = (m.tools || []).find((t: any) => t.name === "book_meeting" && t.result?.cancel_token)?.result?.cancel_token; return tok ? <Link href={`/b/${tok}`} className="underline decoration-rule underline-offset-2 hover:text-ink">Manage booking</Link> : null; })()}
                  </div>}
                  {m.tools && m.tools.length > 0 && <div className="mt-1.5 flex flex-wrap gap-1">{m.tools.map((t, j) => { const [l, I, tone] = TOOL_LABEL[t.name] || [t.name, Search, "white"]; return <Pill key={j} tone={tone}><I size={11} />{l}</Pill>; })}</div>}
                  {i === latestAvailabilityIndex && !bookingDraft && !bookingComplete && (m.tools || []).flatMap((t) => t.name === "check_availability" ? (t.result?.slots || []) : []).length > 0 && <SlotPicker slots={(m.tools || []).flatMap((t) => t.name === "check_availability" ? (t.result?.slots || []) : [])} onConfirm={chooseSlot} disabled={busy} />}
                </div>
              </motion.div>;
            })}
          </AnimatePresence>
          {busy && (
            <div role="status" className="hairline flex w-fit items-center gap-2 rounded-2xl bg-[#fbfbfd] px-3.5 py-2.5 text-[12.5px] text-ink-soft">
              <span className="h-3 w-3 animate-spin rounded-full border-2 border-rule border-t-ink" />
              {status?.label || "Thinking"}
              {status ? <span className="tnum text-ink-mute">{Math.max(0, Math.round((performance.now() - status.since) / 1000))}s</span> : null}
              {slowTurn && <span className="text-ink-soft">slower than usual</span>}
            </div>)}
          {failed && !busy && (
            <div className="hairline flex w-fit items-center gap-2 rounded-2xl bg-white/80 px-3.5 py-2.5 text-[12.5px]">
              <span className="text-ink-soft">That answer did not come through.</span>
              <button onClick={() => { const text = failed.text; setFailed(null); setMsgs((messages) => { const next = [...messages]; while (next.length && next[next.length - 1].role !== "visitor") next.pop(); next.pop(); return next; }); send(text); }} className="rounded-full bg-ink px-3 py-1 text-[12px] font-medium text-canvas">Try again</button>
            </div>)}
          {bookingDraft && <BookingDetailsForm draft={bookingDraft} onSubmit={submitBooking} disabled={busy} />}
          <div ref={end} />
          {!atBottom && msgs.length > 3 && !bookingDraft && (
            <div className="pointer-events-none sticky bottom-0 z-10 flex justify-center pb-1 pt-6">
              <button onClick={() => { setAtBottom(true); end.current?.scrollIntoView({ behavior: "smooth" }); }}
                className="pointer-events-auto rounded-full bg-ink px-3 py-1.5 text-[12px] font-medium text-canvas shadow-[0_4px_14px_rgba(23,23,26,0.22)]">Jump to latest</button>
            </div>)}
        </div>
        {/* A non-answer gets one way forward instead of a dead end: the visitor's own words go to the
            owner's queue, and the page says plainly what happened. */}
        {askHardik && mode === "chat" && (
          <div className="hairline mx-1 mb-1 rounded-2xl bg-white/70 px-3.5 py-3">
            {askHardik.state === "offer" && (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="eyebrow">Not covered here</div>
                  <p className="mt-1 text-[12.5px] leading-snug text-ink-soft">This is not on {first}&rsquo;s page yet. Send the question and {first} can answer it himself.</p>
                </div>
                <button type="button" onClick={askTheOwner} className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full bg-ink px-3 text-[12.5px] font-medium text-canvas">Send to {first}</button>
              </div>)}
            {askHardik.state === "sending" && <p className="text-[12.5px] text-ink-soft">Sending&hellip;</p>}
            {(askHardik.state === "sent" || askHardik.state === "already") && (
              <p className="flex items-start gap-1.5 text-[12.5px] leading-snug text-ink-soft"><Check size={13} className="mt-0.5 shrink-0" />{askHardik.state === "sent" ? <>Sent. {first} will see this question.</> : <>Already in {first}&rsquo;s queue.</>}</p>)}
            {askHardik.state === "quiet" && <p className="text-[12.5px] leading-snug text-ink-soft">That is enough for now. Try again in a little while.</p>}
          </div>)}
        <form onSubmit={(e) => { e.preventDefault(); send(); }} className="clay-sm m-1 flex items-center gap-1 bg-white p-1">
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder={`Message ${first}...`} className="h-9 min-w-0 flex-1 bg-transparent px-3 text-[13.5px] outline-none placeholder:text-ink-mute" />
          {/* The language belongs with the message being written, not in the header. Same switch as
              before: it sends a real request, and the chip only names a language an answer arrived in. */}
          <label className="flex shrink-0 items-center gap-1 rounded-full pl-1 text-[11.5px] text-ink-mute">
            <Languages size={13} />
            <span className="hidden sm:inline">Answer in</span>
            <select value={(lang || "").split("-")[0]} onChange={(event) => { const choice = LANG_CHOICES.find(([code]) => code === event.target.value); if (choice) { askedFor.current = choice[0]; setMode("chat"); send(choice[2]); } }}
              aria-label={lang ? `Answering in ${LANG[lang] || lang}` : "Choose the language StandIn answers in"}
              className="max-w-[104px] rounded-full bg-transparent py-1 pr-1 text-[11.5px] text-ink-soft outline-none">
              <option value="">{lang ? "Any" : "any language"}</option>
              {[...LANG_CHOICES].sort((a, b) => { const own = (c: string) => ((p.languages || []).includes(c) || (p.languages || []).includes(`${c}-IN`) ? 0 : 1); return own(a[0]) - own(b[0]); }).map(([code, name]) => <option key={code} value={code}>{name}</option>)}
            </select>
          </label>
          <button type="button" aria-label="Talk instead" onClick={() => setMode("voice")} className="grid h-8 w-8 place-items-center rounded-full text-ink-soft hover:bg-paper-2"><Mic size={15} /></button>
          <motion.button aria-label="Send" whileTap={{ scale: 0.94 }} className="grid h-8 w-8 place-items-center rounded-full bg-ink text-canvas"><Send size={14} /></motion.button>
        </form>
      </>
    );
  if (embedded) return (
    <main className="clay-app h-dvh bg-canvas">
      <section className="glass flex h-full min-h-0 flex-col p-1.5">
        <div className="flex items-center justify-between px-2 pb-1.5 pt-1">
          <span className="truncate text-[12px] text-ink-mute">{first}&rsquo;s StandIn</span>
          <div className="clay-pressed flex p-0.5">
            {TABS.map(([m, label, I]) => (
              <button key={m} onClick={() => setMode(m)} className="relative flex h-6 items-center rounded-[9px] px-2.5 text-[11.5px] font-medium">
                {mode === m && <motion.span layoutId="embed-tab" className="clay-sm absolute inset-0 bg-white" style={{ borderRadius: 9 }} />}
                <span className="relative flex items-center gap-1"><I size={12} />{label}</span>
              </button>))}
          </div>
        </div>
        <div className="hair-t" />
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden">{modeContent}</div>
      </section>
    </main>);

  return (
    <main className="clay-app relative min-h-screen pb-24 lg:h-dvh lg:overflow-hidden lg:pb-0">
      <Backdrop />
      <div className="sticky top-0 z-30 border-b border-rule bg-canvas/75 backdrop-blur-xl">
        <div className="mx-auto flex h-14 w-[min(1320px,calc(100%-1.5rem))] items-center justify-between">
          <Logo />
          <span className="flex items-center gap-1.5">
            <button type="button" onClick={async () => { try { await navigator.clipboard.writeText(share); setCopied(true); window.setTimeout(() => setCopied(false), 1600); } catch { /* clipboard can be blocked */ } }}
              className="mr-2 hidden items-center gap-1.5 rounded-full border border-rule/70 bg-white/70 px-3 py-1 text-[11.5px] text-ink-soft transition hover:bg-white hover:text-ink sm:flex">
              {copied ? <><Check size={11} weight="bold" className="text-mint-deep" />Copied</> : <>Copy link</>}
            </button>
            {[["linkedin", "LinkedIn", "https://www.linkedin.com/sharing/share-offsite/?url="], ["x", "X", "https://x.com/intent/post?url="], ["whatsapp", "WhatsApp", "https://wa.me/?text="]].map(([k, n, u]) => (
              <a key={k} aria-label={`Share on ${n}`} target="_blank" rel="noreferrer" href={u + encodeURIComponent(share)} className="hairline grid h-7 w-7 place-items-center rounded-full bg-white/80 hover:bg-white"><Image src={`/brands/${k}.svg`} alt="" width={13} height={13} /></a>
            ))}
          </span>
        </div>
      </div>
      <div className="reveal mx-auto grid w-[min(1320px,calc(100%-1.5rem))] gap-3 pt-3 lg:h-[calc(100dvh-3rem)] lg:min-h-0 lg:grid-cols-[296px_minmax(0,1fr)] lg:overflow-hidden">
        <aside data-lenis-prevent="true" className="standin-scrollbar glass order-2 divide-y divide-rule overflow-hidden lg:order-1 lg:min-h-0 lg:h-full lg:overflow-y-scroll lg:pr-2 [touch-action:pan-y]" onWheel={(event) => event.stopPropagation()}>
          <div className="p-5">
            <div className="flex items-center gap-3">
              {avatarImage
                ? <ProfileAvatar seed={p.name} image={avatarImage} size={56} alt={`${p.name}'s profile`} className="clay-sm shrink-0 ring-2 ring-white/70" />
                : <span aria-hidden className="display grid h-14 w-14 shrink-0 place-items-center rounded-full bg-lilac/70 text-[19px] ring-2 ring-white/70" style={{ color: accent.deep }}>{initials}</span>}
              <div className="min-w-0">
                <h1 className="display truncate text-[25px] leading-[1.1]">{p.name}</h1>
                <p className="mt-0.5 truncate text-[12px] text-ink-soft">{p.headline}</p>
                <p className="mt-0.5 truncate text-[11px] text-ink-mute">Speaks {spokenList}</p>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              <Pill tone={human ? "peach" : "mint"}>{human ? `${first} joined` : "Online now"}</Pill>
              {p.has_voice && <Pill tone="lilac">Own voice</Pill>}
            </div>
            <button onClick={() => setMode("book")} className="mt-3 hidden h-9 w-full items-center justify-center gap-2 rounded-full bg-ink text-[13px] font-medium text-canvas hover:bg-ink-soft lg:flex"><CalendarCheck size={14} />Book a call</button>
            {p.bio && <p className="mt-4 border-t border-rule pt-4 text-[13px] leading-[1.65] text-ink-soft">{p.bio}</p>}
            {p.rates && <div className="mt-3.5"><div className="eyebrow">Rates</div><p className="mt-1 text-[12.5px] leading-relaxed text-ink-soft">{p.rates}</p></div>}
          </div>
          {p.links.length > 0 && <div className="divide-y divide-rule/60">
            {p.links.map((l) => isAddressable(l.url) ? (
              <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className="group flex min-h-11 items-center justify-between gap-3 px-4 py-2.5 text-[13px] text-ink transition-colors hover:bg-white/60">
                <span className="min-w-0 flex-1 truncate font-medium text-ink">{linkLabel(l)}</span><ArrowUpRight size={14} className="shrink-0 text-ink-mute group-hover:text-ink" />
              </a>
            ) : (
              <div key={l.url || linkLabel(l)} className="flex min-h-11 items-center justify-between gap-3 px-4 py-2.5 text-[13px]">
                <span className="min-w-0 flex-1 truncate font-medium text-ink-soft">{linkLabel(l)}</span>
              </div>
            ))}
          </div>}
          <div className="p-4">
            <div className="eyebrow mb-2">What StandIn knows</div>
            <p className="text-[12.5px] leading-relaxed text-ink-soft">{knows.length ? <>Only what {first} put here: {knows.join(", ")}.</> : <>Only what {first} put here. There is not much on this page yet, so it will say so rather than guess.</>}</p>
            <div className="mt-3 space-y-1.5 text-[12px] leading-snug text-ink-mute">
              <p className="flex gap-1.5"><Check size={12} className="mt-0.5 shrink-0 text-ink-mute" />It says so when it does not know, instead of guessing.</p>
              <p className="flex gap-1.5"><Check size={12} className="mt-0.5 shrink-0 text-ink-mute" />It books nothing until you pick a time and confirm it.</p>
            </div>
          </div>
          {p.faqs?.[0]?.a && <div className="p-4">
            <div className="eyebrow mb-2">A real answer</div>
            <p className="text-[13px] font-medium leading-snug text-ink">&ldquo;{p.faqs[0].q}&rdquo;</p>
            <p className="mt-1.5 line-clamp-6 text-[14px] leading-relaxed text-ink">{p.faqs[0].a}</p>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              <button onClick={() => { setMode("chat"); send(p.faqs[0].q); }} className="inline-flex h-7 items-center gap-1.5 rounded-full bg-ink px-3 text-[12px] font-medium text-canvas">Ask it yourself</button>
              {p.has_voice && <button onClick={() => setMode("voice")} className="inline-flex h-7 items-center gap-1.5 rounded-full border border-rule bg-white px-3 text-[12px] font-medium"><AudioLines size={12} />Talk instead</button>}
            </div>
          </div>}
          {p.faqs.length === 0 && <div className="p-4"><div className="eyebrow mb-2">Try asking</div>
            <div className="flex flex-wrap gap-1.5 lg:flex-col lg:gap-1">{askable.slice(0, 3).map((q) => <button key={q} onClick={() => { setMode("chat"); send(q); }} className="rounded-full border border-rule/70 bg-white/60 px-3 py-1.5 text-left text-[12.5px] text-ink-soft hover:bg-white hover:text-ink lg:rounded-lg lg:border-0 lg:bg-transparent lg:px-2.5 lg:text-[13px]">{q}</button>)}</div></div>}
          
        </aside>

        <section className="glass order-1 hidden min-h-0 min-w-0 flex-col p-2 lg:order-2 lg:flex lg:h-full">
          <div className="flex items-center justify-between px-3 pb-2.5 pt-2">
            <span className="text-[12.5px] text-ink-mute">{first}&rsquo;s StandIn</span>
            <div className="flex items-center gap-2.5">
            <div className="clay-pressed flex p-0.5">
              {TABS.map(([m, label, I]) => (
                <button key={m} onClick={() => setMode(m)} className="relative flex h-7 items-center rounded-[10px] px-3 text-[12.5px] font-medium">
                  {mode === m && <motion.span layoutId="tab" className="clay-sm absolute inset-0 bg-white" style={{ borderRadius: 10 }} />}
                  <span className="relative flex items-center gap-1.5"><I size={13} />{label}</span>
                </button>
              ))}
            </div>
            </div>
            {/* The sidebar carries the booking button from lg up. Below that it is off screen, so this
                one appears instead. Never both at once. */}
            <button onClick={() => setMode("book")} aria-pressed={mode === "book"}
              className={`ml-1.5 flex h-7 items-center gap-1.5 rounded-[10px] px-3 text-[12.5px] font-medium transition-colors lg:hidden ${mode === "book" ? "bg-ink text-canvas" : "hairline bg-white/70 text-ink hover:bg-white"}`}>
              <CalendarCheck size={13} />Book a call
            </button>
          </div>
          <div className="hair-t" />

          <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
            {modeContent}
          </div>
        </section>
      </div>
      <div className="lg:hidden">
        <AnimatePresence>
          {!mobileActionOpen && !mobileMode && <motion.div
            initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .25 }}
            className="fixed inset-x-0 bottom-0 z-40 border-t border-rule bg-canvas/92 px-3 pb-[calc(0.6rem+env(safe-area-inset-bottom))] pt-2.5 backdrop-blur-xl">
            {/* On a phone the profile reads first, so the product itself gets a named bar instead of a
                floating icon a visitor has to guess at. Each action opens the same surface as desktop. */}
            <div className="mx-auto flex max-w-[520px] items-center gap-2">
              <button type="button" onClick={() => { setMode("voice"); setMobileMode("voice"); }}
                className="flex h-11 min-w-0 flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-full bg-ink text-[13.5px] font-medium text-canvas active:scale-[.99]">
                <AudioLines size={15} className="shrink-0" /><span className="truncate">Talk to {first}</span>
              </button>
              <button type="button" onClick={() => { setMode("chat"); setMobileMode("chat"); }}
                className="inline-flex h-11 shrink-0 items-center gap-1.5 rounded-full border border-rule bg-white/80 px-4 text-[13px] font-medium text-ink"><MessageSquare size={14} />Chat</button>
              <button type="button" onClick={() => { setMode("book"); setMobileMode("book"); }}
                className="inline-flex h-11 shrink-0 items-center gap-1.5 rounded-full border border-rule bg-white/80 px-4 text-[13px] font-medium text-ink"><CalendarCheck size={14} />Book</button>
            </div>
          </motion.div>}
        </AnimatePresence>

        <AnimatePresence>
          {mobileActionOpen && !mobileMode && <>
            <motion.button aria-label="Close connection actions" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMobileActionOpen(false)} className="fixed inset-0 z-40 bg-ink/20 backdrop-blur-[2px]" />
            <motion.div role="dialog" aria-modal="true" aria-labelledby="connect-title" initial={{ y: "100%" }} animate={{ y: 0 }} exit={{ y: "100%" }} transition={{ type: "spring", stiffness: 420, damping: 34 }} className="fixed inset-x-0 bottom-0 z-50 rounded-t-[28px] border-t border-white/80 bg-canvas px-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] pt-4 shadow-[0_-12px_32px_oklch(22%_0.025_285/0.12)]">
              <div className="mx-auto mb-4 h-1 w-10 rounded-full bg-rule" />
              <div className="flex items-start justify-between gap-4">
                <div><p className="eyebrow">Connect</p><h2 id="connect-title" className="display mt-1 text-[25px]">Connect with {first}</h2></div>
                <button ref={mobileClose} type="button" aria-label="Close" onClick={() => setMobileActionOpen(false)} className="grid h-9 w-9 shrink-0 place-items-center rounded-full border border-rule bg-white/70 text-ink-soft"><X size={17} /></button>
              </div>
              <div className="mt-5 space-y-2">
                {([["chat", "Chat", "Start a text conversation", MessageSquare, "bg-lilac"], ["voice", "Talk", "Speak with the real-time voice experience", AudioLines, "bg-mint"], ["book", "Book", "Schedule a time to meet", CalendarCheck, "bg-sky"]] as const).map(([next, title, description, Icon, tone]) => (
                  <button key={next} type="button" onClick={() => { setMode(next); setMobileMode(next); setMobileActionOpen(false); }} className="flex w-full items-center gap-3 rounded-2xl border border-rule/80 bg-white/75 p-3 text-left transition-transform active:scale-[.99]">
                    <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-2xl ${tone}`}><Icon size={20} /></span>
                    <span className="min-w-0"><span className="block text-[14px] font-medium">{title}</span><span className="mt-0.5 block text-[12px] text-ink-soft">{description}</span></span>
                    <ArrowUpRight size={15} className="ml-auto shrink-0 text-ink-mute" />
                  </button>
                ))}
              </div>
            </motion.div>
          </>}
        </AnimatePresence>

        <AnimatePresence>
          {mobileMode && <motion.div role="dialog" aria-modal="true" aria-labelledby="mobile-mode-title" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-50 flex min-h-0 flex-col bg-canvas">
            <div className="flex shrink-0 items-center justify-between border-b border-rule px-4 pb-3 pt-[calc(.75rem+env(safe-area-inset-top))]">
              <div><p className="text-[12px] text-ink-mute">{first}&rsquo;s StandIn</p><h2 id="mobile-mode-title" className="text-[15px] font-medium">{mobileMode === "chat" ? "Chat" : mobileMode === "voice" ? "Talk" : "Book a time"}</h2></div>
              <button ref={mobileClose} type="button" aria-label="Close experience" onClick={() => setMobileMode(null)} className="grid h-9 w-9 place-items-center rounded-full border border-rule bg-white/70 text-ink-soft"><X size={17} /></button>
            </div>
            <div className="flex min-h-0 flex-1 flex-col">{modeContent}</div>
          </motion.div>}
        </AnimatePresence>
      </div>
    </main>
  );
}

type Slot = { start: string; label: string };

// The API speaks IST. Everything a visitor reads is shown on their own clock, and the calendar
// file carries the same instant.
const IST = "+05:30";
const slotInstant = (start: string) => new Date(`${start}:00${IST}`);
const zoneLabel = (date: Date) => { if (-date.getTimezoneOffset() === 330) return "IST"; try { return new Intl.DateTimeFormat(undefined, { timeZoneName: "short" }).formatToParts(date).find((part) => part.type === "timeZoneName")?.value || ""; } catch { return ""; } };
const inIst = (date: Date) => -date.getTimezoneOffset() === 330;
const visitorZone = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || "your timezone"; } catch { return "your timezone"; } };
const fmtLocalTime = (date: Date) => date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
const fmtLocalDay = (date: Date) => date.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
const icsStamp = (date: Date) => date.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");

function calendarFile({ start, minutes, name, email, topic }: { start: string; minutes: number; name: string; email: string; topic: string }) {
  const from = slotInstant(start);
  const to = new Date(from.getTime() + minutes * 60000);
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//StandIn//booking//EN", "BEGIN:VEVENT",
    `UID:${icsStamp(from)}-${Math.random().toString(36).slice(2, 8)}@standin.invalid`,
    `DTSTAMP:${icsStamp(new Date())}`, `DTSTART:${icsStamp(from)}`, `DTEND:${icsStamp(to)}`,
    `SUMMARY:${topic || `Call with ${name}`}`.replace(/\n/g, " "),
    `DESCRIPTION:Booked through ${name}'s StandIn.`.replace(/\n/g, " "),
    `ATTENDEE;CN=${name}:mailto:${email}`, "END:VEVENT", "END:VCALENDAR"];
  return new Blob([lines.join("\r\n")], { type: "text/calendar;charset=utf-8" });
}
function BookPanel({ handle, first, conversationId }: { handle: string; first: string; conversationId: string }) {
  const cacheKey = `standin-slots-${handle}`;
  const [data, setData] = useState<{ minutes: number; slots: Slot[] } | null>(() => {
    if (typeof window === "undefined") return null;
    try { return JSON.parse(sessionStorage.getItem(cacheKey) || "null"); } catch { return null; }
  });
  const [loading, setLoading] = useState(false);
  const [day, setDay] = useState("");
  const [pick, setPick] = useState("");
  const [f, setF] = useState({ name: "", email: "", topic: "" });
  const [state, setState] = useState<{ busy?: boolean; err?: string; done?: string; onCalendar?: boolean; token?: string }>({});
  const load = () => { setLoading(true); return api(`/api/p/${handle}/slots?days=14`).then((d) => { setData(d); setDay(d.slots[0]?.start.slice(0, 10) || ""); try { sessionStorage.setItem(cacheKey, JSON.stringify(d)); } catch {} }).catch(() => { if (!data) setData({ minutes: 30, slots: [] }); }).finally(() => setLoading(false)); };
  useEffect(() => { load(); }, [handle]); // eslint-disable-line react-hooks/exhaustive-deps
  const days = Array.from(new Set((data?.slots || []).map((s) => s.start.slice(0, 10))));
  const fmt = (d: string, o: Intl.DateTimeFormatOptions) => new Date(d + "T12:00:00").toLocaleDateString("en-IN", o);
  async function book(e: React.FormEvent) {
    e.preventDefault(); setState({ busy: true });
    try { const r = await api(`/api/p/${handle}/book`, { method: "POST", body: JSON.stringify({ start: pick, ...f, conversation_id: conversationId }) }); setState({ done: r.label, onCalendar: r.on_calendar !== false, token: r.cancel_token }); }
    catch (x: any) { setState({ err: String(x?.message || "Could not book.") }); load(); setPick(""); }
  }
  if (!data) return <div className="grid flex-1 place-items-center"><div className="text-center"><div className="mx-auto h-6 w-6 animate-spin rounded-full border-2 border-rule border-t-ink" /><p className="mt-2 text-[12px] text-ink-mute">Checking available times…</p></div></div>;
  if (state.done) {
    const from = pick ? slotInstant(pick) : null;
    return (
    <div data-lenis-prevent="true" className="standin-scrollbar flex flex-1 items-start overflow-y-auto p-4">
      <div className="w-full max-w-[400px]">
        <div className="flex items-center gap-2.5">
          <span className="grid h-9 w-9 place-items-center rounded-full bg-mint text-mint-deep"><Check size={16} weight="bold" /></span>
          <div><h3 className="display text-[20px] leading-tight">{state.onCalendar ? "You\u2019re booked." : "Your time is saved."}</h3>
            <p className="text-[12.5px] text-ink-soft">{state.onCalendar
              ? (f.email ? "Details are in your calendar file below." : "Save the time below.")
              : `${first}\u2019s StandIn has this time. Keep the calendar file below as your own copy.`}</p></div>
        </div>
        <dl className="mt-3 divide-y divide-rule/70 rounded-2xl border border-rule/70 bg-white/70 text-[13px]">
          <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">When</dt>
            <dd className="text-right font-medium">{from ? `${fmtLocalDay(from)}, ${fmtLocalTime(from)} ${zoneLabel(from)}` : state.done}
              {from && !inIst(from) && <span className="block text-[11.5px] font-normal text-ink-mute">Hardik&rsquo;s calendar says {state.done}</span>}</dd></div>
          <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">For</dt><dd className="font-medium tnum">{data.minutes} minutes</dd></div>
          <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">Where</dt><dd className="text-right font-medium">{state.onCalendar ? `On ${first}\u2019s calendar` : `In ${first}\u2019s StandIn`}</dd></div>
          <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">With</dt>
            <dd className="max-w-[62%] text-right font-medium">{first}{f.email && <span className="block truncate text-[11.5px] font-normal text-ink-mute">{f.email}</span>}</dd></div>
        </dl>
        <div className="mt-3 flex flex-wrap gap-1.5">
          <a download="standin-call.ics" href={from ? URL.createObjectURL(calendarFile({ start: pick, minutes: data.minutes, name: f.name || "Guest", email: f.email, topic: f.topic })) : undefined}
            className="inline-flex h-8 items-center gap-1.5 rounded-full bg-ink px-3 text-[12.5px] font-medium text-canvas"><CalendarCheck size={13} />Add to calendar</a>
          <button type="button" onClick={() => setState({})} className="inline-flex h-8 items-center gap-1.5 rounded-full border border-rule bg-white px-3 text-[12.5px] font-medium">Book another time</button>
          {state.token && <Link href={`/b/${state.token}`} className="inline-flex h-8 items-center gap-1.5 rounded-full border border-rule bg-white px-3 text-[12.5px] font-medium">Manage this booking</Link>}
        </div>
        <p className="mt-3 text-[12px] leading-relaxed text-ink-soft">{state.token
          ? "The link above moves or cancels this booking. Keep the calendar file and you always have the details."
          : `If that time stops working, ask ${first}\u2019s StandIn in the chat and it will find another one.`}</p>
        <div className="mt-3 rounded-xl bg-paper-2/60 px-3 py-2 text-[12px] leading-relaxed text-ink-soft">
          <span className="font-medium text-ink">What happens next. </span>
          {f.topic ? `${first} gets what you wrote about the call, so it starts on the thing you asked. ` : `${first} gets the time and your email. `}
          You have the time in the calendar file above; nothing else is needed from you.
        </div>
      </div>
    </div>);
  }
  return (
    <div data-lenis-prevent="true" className="standin-scrollbar relative grid min-h-0 flex-1 gap-4 overflow-y-scroll overscroll-contain p-4 md:grid-cols-[minmax(0,1fr)_260px] [touch-action:pan-y]" onWheel={(event) => event.stopPropagation()}>
      {loading && <div className="pointer-events-none absolute right-4 top-3 z-10 rounded-full border border-rule bg-white/85 px-2.5 py-1 text-[11px] text-ink-mute">Updating times…</div>}
      <div>
        <div className="flex items-baseline justify-between"><h3 className="text-[15px] font-medium">Pick a time</h3><span className="flex items-center gap-1 text-[12px] text-ink-mute"><Clock size={12} />{data.minutes} min · {visitorZone().split("/").pop()?.replace(/_/g, " ")}</span></div>
        {days.length === 0 ? <p className="mt-6 text-[13px] text-ink-mute">No open times this week. Ask in chat and {first} will get back to you.</p> : <>
          <div className="mt-3 grid grid-cols-4 gap-1.5 sm:grid-cols-7">
            {days.map((d) => (
              <button key={d} onClick={() => { setDay(d); setPick(""); }} className={"rounded-xl py-2 text-center transition-colors " + (d === day ? "bg-ink text-canvas" : "hairline bg-white/70 hover:bg-white")}>
                <div className="text-[10.5px] uppercase opacity-70">{fmt(d, { weekday: "short" })}</div><div className="text-[15px] font-medium tnum">{fmt(d, { day: "numeric" })}</div>
              </button>))}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-1.5 sm:grid-cols-3">
            {data.slots.filter((s) => s.start.startsWith(day)).map((s) => (
              <button key={s.start} onClick={() => setPick(s.start)} className={"h-9 rounded-lg text-[13px] font-medium tnum transition-colors " + (pick === s.start ? "bg-lilac text-ink ring-1 ring-lilac-deep/40" : "hairline bg-white/70 hover:bg-white")}>
                {s.label.split(", ")[1]?.replace(" IST", "") || s.label}
              </button>))}
          </div></>}
      </div>
      <form onSubmit={book} className="clay-sm space-y-2.5 self-start bg-white/80 p-3.5">
        <div className="text-[12.5px] text-ink-mute">{pick ? data.slots.find((s) => s.start === pick)?.label : "Choose a time first"}</div>
        <input required className="field" placeholder="Your name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <input required type="email" className="field" placeholder="you@email.com" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        <input className="field" placeholder="What is it about? (optional)" value={f.topic} onChange={(e) => setF({ ...f, topic: e.target.value })} />
        {state.err && <p className="text-[12px] text-peach-deep">{state.err}</p>}
        <button disabled={!pick || state.busy} className="flex h-9 w-full items-center justify-center rounded-full bg-ink text-[13px] font-medium text-canvas disabled:opacity-40">{state.busy ? "Booking..." : "Confirm booking"}</button>
      </form>
    </div>);
}

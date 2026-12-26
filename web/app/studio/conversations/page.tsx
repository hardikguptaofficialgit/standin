"use client";
import Image from "next/image";
import { Suspense, useEffect, useState, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import { motion } from "motion/react";
import { ArrowLeft, ChatCircle as MessageSquare, Hand, Headphones, CircleNotch, PaperPlaneRight as Send, PaperPlaneTilt } from "@phosphor-icons/react";
import { api, API, connectWs, token } from "@/lib/api";
import { Button, Card, Pill } from "@/components/ui";
import { useStudio, Page, Empty, Skeleton, ago } from "../ctx";

const READ_LANGS: [string, string][] = [["en", "English"], ["hi", "Hindi"], ["bn", "Bengali"], ["ta", "Tamil"], ["te", "Telugu"], ["kn", "Kannada"], ["ml", "Malayalam"], ["mr", "Marathi"], ["gu", "Gujarati"], ["pa", "Punjabi"], ["or", "Odia"], ["as", "Assamese"], ["ur", "Urdu"]];

export default function ConversationsPage() { return <Suspense><Conversations /></Suspense>; }

function Conversations() {
  const { ov, toast } = useStudio();
  const sp = useSearchParams();
  const [sel, setSel] = useState<string>(sp.get("c") || "");
  const [conv, setConv] = useState<any>(null);
  const [reply, setReply] = useState("");
  const [memo, setMemo] = useState<any>(null);
  const [memoBusy, setMemoBusy] = useState(false);
  const [memoAudio, setMemoAudio] = useState("");
  const [readIn, setReadIn] = useState("");
  useEffect(() => { const saved = localStorage.getItem("standin-read-language"); if (saved) setReadIn(saved); }, []);
  const reads: Record<string, any> = Object.fromEntries((conv?.owner_read || []).map((entry: any) => [entry.message_id, entry]));
  const loadConv = useCallback(async () => { if (sel) try { setConv(await api(`/api/conversations/${sel}${readIn ? `?read_in=${readIn}` : ""}`)); } catch { toast("Could not load conversation", "err"); } }, [sel, readIn]); // eslint-disable-line
  useEffect(() => {
    loadConv(); if (!sel) return;
    return connectWs(`/ws/conversations/${sel}`, (event) => {
      if (event.type === "takeover") setConv((current: any) => current ? { ...current, takeover: !!event.on } : current);
      if (event.type === "message") setConv((current: any) => {
        if (!current || current.messages.some((message: any) => message.id === event.id)) return current;
        return { ...current, messages: [...current.messages, { id: event.id || `live-${Date.now()}`, role: event.role, text: event.text, tools: event.tools || [] }] };
      });
    });
  }, [sel, loadConv]);
  useEffect(() => { if (!sel && ov?.conversations?.[0] && window.innerWidth >= 1024) setSel(ov.conversations[0].id); }, [ov, sel]);
  useEffect(() => {
    setMemo(null); setMemoAudio("");
    if (!sel) return;
    api(`/api/conversations/${sel}/debrief`).then(async (existing: any) => { setMemo(existing); setMemoAudio(await loadMemoAudio(existing.audio_url)); }).catch(() => {});
  }, [sel]); // eslint-disable-line
  async function loadMemoAudio(url?: string | null) {
    if (!url) return "";
    const r = await fetch(API + url, { headers: { Authorization: `Bearer ${token()}` } });
    return r.ok ? URL.createObjectURL(await r.blob()) : "";
  }
  async function makeMemo() {
    if (!sel) return;
    setMemoBusy(true);
    try {
      const out = await api(`/api/conversations/${sel}/debrief`, { method: "POST" });
      setMemo(out); setMemoAudio(await loadMemoAudio(out.audio_url));
      toast(out.voice === "cloned" ? "Debrief ready, in your voice" : "Debrief ready");
    } catch (e: any) { toast(e.message || "Could not write the debrief", "err"); } finally { setMemoBusy(false); }
  }
  async function takeover(on: boolean) {
    const previous = !!conv?.takeover; setConv((current: any) => current ? { ...current, takeover: on } : current);
    try { await api(`/api/conversations/${sel}/takeover`, { method: "POST", body: JSON.stringify({ on }) }); toast(on ? "You are live in this chat" : "Handed back to StandIn"); }
    catch (e: any) { setConv((current: any) => current ? { ...current, takeover: previous } : current); toast(e.message, "err"); }
  }
  async function send() {
    const text = reply.trim(); if (!text || !conv?.takeover) return;
    setReply("");
    try { await api(`/api/conversations/${sel}/reply`, { method: "POST", body: JSON.stringify({ text }) }); }
    catch (e: any) { setReply(text); toast(e.message, "err"); }
  }
  const comingSoon = (label: string, icon: React.ReactNode) => <span className="group relative grid h-8 w-8 place-items-center rounded-full border border-rule bg-white/70 text-ink-soft" aria-label={`${label} coming soon`}>
    {icon}<span role="tooltip" className="pointer-events-none absolute right-0 top-full z-20 mt-2 whitespace-nowrap rounded-lg bg-ink px-2 py-1 text-[10px] font-medium text-canvas opacity-0 shadow-sm transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">Coming soon</span>
  </span>;
  return (
    <Page title="Conversations" sub="Every chat and call. Take over any time to reply as yourself." actions={<div className="flex items-center gap-1.5" aria-label="Messaging channels">{comingSoon("WhatsApp", <Image src="/brands/whatsapp.svg" alt="" width={15} height={15} />)}{comingSoon("Telegram", <PaperPlaneTilt size={15} weight="fill" className="text-[#229ED9]" />)}{comingSoon("iMessage", <img src="https://cdn.simpleicons.org/imessage/0A84FF" alt="" width={16} height={16} />)}{comingSoon("Google Messages", <img src="https://cdn.simpleicons.org/googlemessages/4285F4" alt="" width={16} height={16} />)}</div>}>
      <div className="grid gap-3 lg:grid-cols-[300px_1fr]">
          <Card glass className={`flex h-[calc(100dvh-170px)] min-h-[420px] flex-col overflow-hidden p-0 ${sel ? "hidden lg:flex" : "flex"}`}>
            <div className="flex items-center justify-between border-b border-rule px-4 py-2.5 text-[12px] font-medium text-ink-mute"><span>Conversations</span><span className="normal-case tracking-normal">{ov?.conversations.length ?? 0} total</span></div>
            <div data-lenis-prevent="true" className="standin-scrollbar min-h-0 flex-1 overflow-y-scroll overscroll-contain p-1.5 [touch-action:pan-y]" onWheel={(event) => event.stopPropagation()}>
            {!ov ? <Skeleton rows={5} /> : ov.conversations.length === 0 && <Empty icon={<MessageSquare size={18} />} title="No conversations yet" sub="Share your link and chats will show up here." />}
            {ov?.conversations?.map((c: any) => (
              <button key={c.id} onClick={() => setSel(c.id)} className={`mb-1 w-full rounded-xl px-3 py-2.5 text-left transition ${sel === c.id ? "clay-sm bg-white" : "hover:bg-white/50"}`}>
                <div className="flex items-center justify-between"><span className="text-[13px] font-medium">{c.visitor_name}</span><span className="text-xs text-ink-mute">{ago(c.updated_at)}</span></div>
                <p className="mt-0.5 line-clamp-2 text-[12.5px] text-ink-soft">{c.summary || c.last}</p>
                <div className="mt-1.5 flex gap-1"><Pill tone={c.channel === "voice" ? "sky" : "lilac"}>{c.channel}</Pill><Pill tone="white">{c.language}</Pill>{c.takeover ? <Pill tone="peach">You</Pill> : null}</div>
              </button>))}
            </div>
          </Card>
          <Card className={`flex h-[calc(100dvh-170px)] min-h-[420px] flex-col overflow-hidden p-0 ${sel ? "flex" : "hidden lg:flex"}`}>
            {conv ? <>
              <div className="flex items-center justify-between border-b border-rule px-4 py-3">
                <div className="flex min-w-0 items-center gap-2"><button type="button" aria-label="Back to conversations" onClick={() => setSel("")} className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-rule bg-white text-ink-soft lg:hidden"><ArrowLeft size={15} /></button><div className="min-w-0"><div className="truncate text-[14px] font-medium">{conv.visitor_name}</div><p className="mt-0.5 max-w-xl truncate text-[12.5px] text-ink-soft">{conv.summary}</p></div></div>
                <div className="flex items-center gap-1.5">
                <Button size="sm" variant="clay" onClick={makeMemo}><>{memoBusy ? <CircleNotch size={13} className="animate-spin" /> : <Headphones size={13} />}<span className="hidden sm:inline">{memo ? "Redo debrief" : "Voice debrief"}</span></></Button>
                <label className="flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[11.5px] text-ink-mute" title="Read this conversation in your language">
                  Read in
                  <select value={readIn} onChange={(event) => { setReadIn(event.target.value); localStorage.setItem("standin-read-language", event.target.value); }}
                    className="hairline h-7 shrink-0 rounded-full bg-white/80 px-2 text-[11.5px] text-ink">
                    <option value="">Default</option>
                    {READ_LANGS.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
                  </select>
                </label>
                <Button size="sm" variant={conv.takeover ? "mint" : "primary"} onClick={() => takeover(!conv.takeover)}><Hand size={13} /><span className="hidden sm:inline">{conv.takeover ? "Hand back to StandIn" : "Take over"}</span><span className="sm:hidden">{conv.takeover ? "Hand back" : "Take over"}</span></Button>
                </div>
              </div>
              {memo && <div className="border-b border-rule bg-paper-2/70 px-4 py-2.5">
                <div className="flex items-center gap-1.5 text-[11.5px] font-medium text-ink-mute"><Headphones size={13} />Debrief{memo.voice ? <span className="font-normal">· {memo.voice === "cloned" ? "your voice" : "stock voice"}</span> : null}</div>
                <p className="mt-1 text-[12.5px] leading-relaxed text-ink-soft">{memo.text}</p>
                {memoAudio && <audio controls src={memoAudio} className="mt-1.5 h-8 w-full" />}
              </div>}
              <div data-lenis-prevent="true" className="standin-scrollbar min-h-0 flex-1 space-y-2.5 overflow-y-scroll overscroll-contain p-4 [touch-action:pan-y]" onWheel={(event) => event.stopPropagation()}>{conv.messages.map((m: any) => (
                <motion.div key={m.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className={m.role === "visitor" ? "flex justify-start" : "flex justify-end"}>
                  <div className="max-w-[75%]">
                    <div className="mb-0.5 text-[11px] text-ink-mute">{m.role === "visitor" ? conv.visitor_name : m.role === "owner" ? "You" : `StandIn${m.meta?.provider ? " · " + m.meta.provider : ""}`}</div>
                    <div className={`rounded-2xl px-3.5 py-2 text-[13px] leading-relaxed ${m.role === "visitor" ? "clay-pressed" : m.role === "owner" ? "bg-peach" : "bg-ink text-canvas"}`}>{m.role === "visitor" && reads[m.id]?.translated ? reads[m.id].text : m.text}</div>
                    {m.role === "visitor" && reads[m.id]?.translated && <div className="mt-1 text-[11px] leading-snug text-ink-mute">In their words: {m.text}</div>}
                    {m.role === "visitor" && reads[m.id] && !reads[m.id].translated && reads[m.id].note && <div className="mt-1 text-[11px] leading-snug text-ink-mute">{reads[m.id].note}</div>}
                    {m.meta?.tools?.length > 0 && <div className="mt-1.5 flex flex-wrap justify-end gap-1.5">{m.meta.tools.map((t: any, i: number) => <Pill key={i} tone="sky">{t.name}</Pill>)}</div>}
                  </div>
                </motion.div>))}</div>
              <form onSubmit={(e) => { e.preventDefault(); send(); }} className="clay-pressed m-2 flex items-center gap-1 p-1">
                <input disabled={!conv.takeover} value={reply} onChange={(e) => setReply(e.target.value)} placeholder={conv.takeover ? "Reply as yourself..." : "Take over to reply live"} className="flex-1 bg-transparent h-9 px-3 text-[13px] outline-none" />
                <button disabled={!conv.takeover} className="grid h-8 w-8 place-items-center rounded-full bg-ink text-canvas disabled:opacity-40"><Send size={15} /></button>
              </form>
            </> : <div className="grid flex-1 place-items-center text-sm text-ink-mute">Select a conversation</div>}
          </Card>
        </div>
    </Page>
  );
}

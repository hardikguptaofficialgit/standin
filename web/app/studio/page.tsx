"use client";
import Link from "next/link";
import { ChatCircle, Users, CalendarCheck, Waveform, Copy, ArrowRight, Check, Microphone, Clock, ShareNetwork } from "@phosphor-icons/react";
import { Card, Pill } from "@/components/ui";
import { useStudio, Page, Empty, Skeleton, ago, fmtIST } from "./ctx";

export default function Overview() {
  const { persona: p, ov, toast, me } = useStudio();
  const link = typeof window !== "undefined" ? `${location.origin}/p/${p.handle}` : "";
  const copyLink = () => { navigator.clipboard.writeText(link).then(() => toast("Link copied")).catch(() => toast("Copy failed, select it by hand", "err")); };
  const upcoming = (ov?.bookings || []).filter((b: any) => new Date(b.start + "+05:30") > new Date());
  const stats = [
    { l: "Conversations", v: ov?.conversations?.length, I: ChatCircle, t: "bg-lilac" },
    { l: "Leads", v: ov?.leads?.length, I: Users, t: "bg-butter" },
    { l: "Upcoming meetings", v: upcoming.length, I: CalendarCheck, t: "bg-mint" },
    { l: "Voice calls", v: ov?.conversations?.filter((c: any) => c.channel === "voice").length, I: Waveform, t: "bg-sky" },
  ];
  const counts = { conversations: ov?.conversations?.length || 0, leads: ov?.leads?.length || 0, upcoming: upcoming.length };
  const started = counts.conversations + counts.leads + counts.upcoming > 0;
  const availabilitySet = Boolean(p.availability?.days?.length);
  const steps = [
    { done: started, label: "Share your link", sub: "Anyone with it can chat or call your Saya", action: <button onClick={copyLink} className="inline-flex h-8 items-center gap-1.5 rounded-full bg-ink px-3 text-[12.5px] font-medium text-canvas"><ShareNetwork size={13} />Copy link</button> },
    { done: !!p.has_voice, label: "Clone your voice", sub: p.has_voice ? "Your Saya answers in your voice" : "20 seconds of you talking is enough", action: <Link href="/studio/voice" className="clay-sm inline-flex h-8 items-center bg-white px-3 text-[12.5px] font-medium">Record</Link> },
    { done: availabilitySet, label: "Set your hours", sub: availabilitySet ? "Visitors can book inside them" : "So bookings land at times you actually take", action: <Link href="/studio/availability" className="clay-sm inline-flex h-8 items-center bg-white px-3 text-[12.5px] font-medium">Set hours</Link> },
  ];
  return (
    <Page title={`Hi ${(me.name || "there").split(" ")[0]}`} sub={started ? "What your Saya has been up to." : "Your Saya is live. Three things make it useful."}
      actions={<button onClick={copyLink} className="clay-sm inline-flex h-8 items-center gap-1.5 bg-white px-3 text-[13px] font-medium"><Copy size={14} /><span className="font-mono text-[12px]">{link.replace(/^https?:\/\//, "")}</span></button>}>
      {!ov ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{stats.map(({ l, I, t }) => (
          <Card key={l} className="p-4"><span className={`clay-sm grid h-8 w-8 place-items-center ${t}`}><I size={15} /></span>
            <div className="mt-3 h-6 w-10 animate-pulse rounded bg-ink/[0.07]" /><div className="mt-1 text-[12.5px] text-ink-soft">{l}</div></Card>))}</div>
      ) : started ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {stats.map(({ l, v, I, t }) => (
            <Card key={l} className="p-4"><span className={`clay-sm grid h-8 w-8 place-items-center ${t}`}><I size={15} /></span>
              <div className="mt-3 text-[22px] font-semibold tnum">{v ?? 0}</div><div className="text-[12.5px] text-ink-soft">{l}</div></Card>))}
        </div>
      ) : (
        <Card className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-1.5 text-[12px] font-medium text-mint-deep"><Check size={13} weight="bold" />Live</div>
              <h2 className="display mt-1 text-[22px] leading-tight">Your Saya is ready at <span className="font-mono text-[17px]">saya.ai/{p.handle}</span></h2>
              <p className="mt-1 max-w-lg text-[13px] leading-relaxed text-ink-soft">Nobody has visited yet. Share the link, or finish the two things below and the first visitor gets the whole experience.</p>
            </div>
            <a href={`/p/${p.handle}`} target="_blank" rel="noreferrer" className="inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[13px] font-medium text-canvas">Open my Saya <ArrowRight size={13} /></a>
          </div>
          <ul className="mt-4 grid gap-2 md:grid-cols-3">
            {steps.map((step) => (
              <li key={step.label} className="clay-pressed flex flex-col gap-2 p-3">
                <div className="flex items-center gap-1.5 text-[13px] font-medium">{step.done ? <Check size={13} weight="bold" className="text-mint-deep" /> : <span className="h-3 w-3 rounded-full border border-ink/25" />}{step.label}</div>
                <p className="text-[12px] leading-relaxed text-ink-soft">{step.sub}</p>
                <div className="mt-auto">{step.done ? <span className="text-[11.5px] text-ink-mute">Done</span> : step.action}</div>
              </li>))}
          </ul>
        </Card>
      )}
      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between"><h2 className="text-[14px] font-medium">Recent chats</h2><Link href="/studio/conversations" className="inline-flex items-center gap-1 text-[12.5px] text-ink-soft hover:text-ink">All<ArrowRight size={12} /></Link></div>
          {!ov ? <Skeleton /> : ov.error ? <p className="text-[13px] text-peach-deep">Could not load. It will retry shortly.</p> : ov.conversations.length === 0 ? <Empty icon={<ChatCircle size={18} />} title="No chats yet" sub="Share your link and the first conversation lands here." action={<button onClick={copyLink} className="mt-1 inline-flex h-8 items-center gap-1.5 rounded-full bg-ink px-3 text-[12.5px] font-medium text-canvas"><Copy size={13} />Copy my link</button>} /> :
            <div className="space-y-1.5">{ov.conversations.slice(0, 5).map((c: any) => (
              <Link key={c.id} href={`/studio/conversations?c=${c.id}`} className="clay-pressed block px-3 py-2">
                <div className="flex items-center justify-between text-[13px]"><span className="font-medium">{c.visitor_name}</span><span className="text-[11.5px] text-ink-mute">{ago(c.updated_at)}</span></div>
                <p className="line-clamp-1 text-[12.5px] text-ink-soft">{c.summary || c.last}</p></Link>))}</div>}
        </Card>
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between"><h2 className="text-[14px] font-medium">Upcoming bookings</h2><Link href="/studio/bookings" className="inline-flex items-center gap-1 text-[12.5px] text-ink-soft hover:text-ink">All<ArrowRight size={12} /></Link></div>
          {!ov ? <Skeleton /> : upcoming.length === 0 ? <Empty icon={<CalendarCheck size={18} />} title="Nothing booked yet" sub="Visitors can book from your page or by asking your Saya." action={<Link href="/studio/availability" className="mt-1 inline-flex h-8 items-center gap-1.5 rounded-full bg-ink px-3 text-[12.5px] font-medium text-canvas"><Clock size={13} />Set my hours</Link>} /> :
            <div className="space-y-1.5">{upcoming.slice(0, 5).map((b: any) => (
              <div key={b.id} className="clay-pressed flex items-center justify-between gap-3 px-3 py-2 text-[13px]"><div className="min-w-0"><div className="truncate font-medium">{b.guest_name}</div><div className="truncate text-[12px] text-ink-soft">{b.topic || "Meeting"}</div></div><Pill tone="mint">{fmtIST(b.start + "+05:30")}</Pill></div>))}</div>}
        </Card>
      </div>
    </Page>
  );
}

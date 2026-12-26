"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, ReactNode } from "react";
import clsx from "clsx";
import { SquaresFour, UserCircle, Waveform, CalendarBlank, CalendarCheck, Users, ChatCircle, GearSix, SidebarSimple, ArrowSquareOut, Warning, SignOut, X, BookOpen, Lightbulb, Bell } from "@phosphor-icons/react";
import { api, API } from "@/lib/api";
import { useOwner } from "@/lib/useOwner";
import { Backdrop, Mark, StandInLoader } from "@/components/ui";
import { ProfileAvatar } from "@/components/ProfileAvatar";
import { StudioCtx, useToasts, useOverview } from "./ctx";

const NAV = [
  { href: "/studio", label: "Overview", I: SquaresFour, group: "Your StandIn" },
  { href: "/studio/persona", label: "Persona", I: UserCircle, group: "Your StandIn" },
  { href: "/studio/voice", label: "Voice", I: Waveform, group: "Your StandIn" },
  { href: "/studio/availability", label: "Availability", I: CalendarBlank, group: "Your StandIn" },
  { href: "/studio/knowledge", label: "Knowledge", I: BookOpen, group: "Your StandIn" },
  { href: "/studio/bookings", label: "Bookings", I: CalendarCheck, group: "Visitors" },
  { href: "/studio/leads", label: "Leads", I: Users, group: "Visitors" },
  { href: "/studio/conversations", label: "Conversations", I: ChatCircle, group: "Visitors" },
  { href: "/studio/gaps", label: "Gaps", I: Lightbulb, group: "Visitors" },
  { href: "/studio/settings", label: "Settings", I: GearSix, group: "Account" },
];
const GROUPS = ["Your StandIn", "Visitors", "Account"];
const MOBILE = ["/studio", "/studio/conversations", "/studio/bookings", "/studio/persona", "/studio/settings"];

const CAL_MSG: Record<string, string> = {
  revoked: "Google Calendar access was revoked or expired. Bookings use the demo calendar until you reconnect.",
  api_disabled: "The Google Calendar API is turned off for this app's Google project, so no booking can be confirmed until it is enabled in the Cloud console. Visitors are told the calendar could not confirm, rather than being told they are booked.",
  needs_reconnect: "Calendar access was not granted. Reconnect and allow calendar access so StandIn can see your free times.",
};

export default function StudioLayout({ children }: { children: ReactNode }) {
  const r = useRouter(); const path = usePathname();
  const { me, setMe, reloadMe, personas, persona, choosePersona, reload, loaded } = useOwner();
  const { ov, loadOv } = useOverview(persona);
  const { toast, view } = useToasts();
  const [dirty, setDirty] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [calendarPrompt, setCalendarPrompt] = useState(false);
  useEffect(() => { setCollapsed(localStorage.getItem("standin_sidebar") === "1"); }, []);
  useEffect(() => { if (loaded && !persona) r.replace("/onboarding"); }, [loaded, persona, r]);   // new users finish onboarding first
  const availabilityReady = Boolean(persona?.availability?.days?.length && persona?.availability?.start && persona?.availability?.end && persona.availability.start < persona.availability.end);
  useEffect(() => {
    if (!me?.id || !persona?.published || (me.calendar_status === "connected" && availabilityReady)) return;
    const key = `standin-calendar-prompt-${me.id}`;
    if (!localStorage.getItem(key)) setCalendarPrompt(true);
  }, [me?.id, me?.calendar_status, persona?.published, availabilityReady]);

  const guard = (e: React.MouseEvent) => { if (dirty && !confirm("You have unsaved changes. Leave without saving?")) e.preventDefault(); else setDirty(false); };
  const active = (h: string) => (h === "/studio" ? path === h : path.startsWith(h));
  async function logout() { await api("/api/auth/logout", { method: "POST" }).catch(() => {}); localStorage.removeItem("proxy_token"); r.replace("/login"); }
  async function markSeen() {
    try { await api("/api/me/seen", { method: "POST" }); await reloadMe(); await loadOv(); } catch { /* the count just stays */ }
  }
  function dismissCalendarPrompt() { if (me?.id) localStorage.setItem(`standin-calendar-prompt-${me.id}`, "1"); setCalendarPrompt(false); }
  const st = me?.calendar_status;
  const initials = (persona?.name || me?.name || me?.email || "S").split(/[\s@.]+/).filter(Boolean).map((w: string) => w[0]).join("").slice(0, 2).toUpperCase();

  if (!me || !loaded || !persona) return <main className="grid min-h-screen place-items-center text-[13px] text-ink-mute"><Backdrop /><StandInLoader label="Loading your studio" /></main>;

  return (
    <StudioCtx.Provider value={{ me, setMe, reloadMe, persona, reload, ov, loadOv, toast, dirty, setDirty }}>
      <Backdrop />
      <div className="flex min-h-screen text-[14px]">
        <aside className={clsx("glass sticky top-0 hidden h-screen shrink-0 flex-col border-r border-rule p-2 md:flex", collapsed ? "w-[56px]" : "w-[200px]")} style={{ borderRadius: 0 }}>
          <div className="flex h-10 items-center justify-between px-1.5">
            {!collapsed && <Link href="/" className="flex items-center gap-1.5"><Mark size={20} /><span className="font-display text-[16px]">StandIn</span></Link>}
            <button aria-label="Toggle sidebar" onClick={() => { setCollapsed(!collapsed); localStorage.setItem("standin_sidebar", collapsed ? "0" : "1"); }} className="grid h-8 w-8 place-items-center rounded-lg text-ink-soft hover:bg-white/70"><SidebarSimple size={17} /></button>
          </div>
          {personas.length > 1 && (
            <div className={clsx("mt-1", collapsed && "px-0.5")}>
              {!collapsed && <div className="px-2.5 pb-1 text-[10px] font-medium uppercase tracking-[0.12em] text-ink-mute">Persona</div>}
              <select value={persona?.id || ""} onChange={(e) => choosePersona(e.target.value)}
                aria-label="Choose which persona you are editing"
                className={clsx("w-full rounded-lg border border-rule bg-white/80 text-[12.5px] outline-none", collapsed ? "px-1 py-1" : "px-2 py-1.5")}>
                {personas.map((item) => <option key={item.id} value={item.id}>{item.name || item.handle}</option>)}
              </select>
              {!collapsed && <Link href="/onboarding" className="mt-1 block px-2.5 text-[11.5px] text-ink-mute hover:text-ink">+ Another persona</Link>}
            </div>)}
          <nav className="mt-2 flex flex-1 flex-col gap-0.5">
            {GROUPS.map((group, index) => (
              <div key={group} className={clsx(index > 0 && "mt-2 border-t border-rule/60 pt-2")}>
                {!collapsed && <div className="px-2.5 pb-1 text-[10px] font-medium uppercase tracking-[0.12em] text-ink-mute">{group}</div>}
                {NAV.filter((item) => item.group === group).map(({ href, label, I }) => (
                  <Link key={href} href={href} onClick={guard} title={collapsed ? label : undefined} aria-current={active(href) ? "page" : undefined}
                    className={clsx("flex h-7 items-center gap-2.5 rounded-lg px-2.5 text-[13.5px] transition-colors", active(href) ? "clay-sm bg-white font-medium text-ink" : "text-ink-soft hover:bg-white/60 hover:text-ink")}>
                    <I size={17} weight={active(href) ? "fill" : "regular"} />{!collapsed && label}
                  </Link>))}
              </div>))}
          </nav>
          <a href={`/p/${persona.handle}`} target="_blank" className="mb-1 flex h-8 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-ink-soft hover:bg-white/60"><ArrowSquareOut size={16} />{!collapsed && "Public page"}</a>
          <div className={clsx("flex items-center gap-2 rounded-xl px-1.5 py-1.5", !collapsed && "hairline bg-white/50")}>
            {persona.avatar_url || me.picture
              ? <ProfileAvatar seed={persona.name || me.name || me.email} image={persona.avatar_url ? `${API}${persona.avatar_url}` : me.picture} size={28} />
              : <span aria-hidden className="display grid h-7 w-7 shrink-0 place-items-center rounded-full bg-lilac/70 text-[11px]">{initials}</span>}
            {!collapsed && <div className="min-w-0 flex-1"><div className="truncate text-[12.5px] font-medium">{me.name}</div><div className="truncate text-[11px] text-ink-mute">{me.email}</div></div>}
            {!collapsed && <button aria-label="Sign out" title="Sign out" onClick={logout} className="text-ink-mute hover:text-ink"><SignOut size={15} /></button>}
          </div>
        </aside>
        <div className="min-w-0 max-w-full flex-1 overflow-x-hidden pb-20 md:pb-0">
          {st && CAL_MSG[st] && (
            <div className="mx-4 mt-3 flex flex-wrap items-center gap-2 rounded-xl bg-butter/70 px-3 py-2 text-[12.5px] md:mx-6">
              <Warning size={15} /><span className="flex-1">{CAL_MSG[st]}</span>
              {st !== "api_disabled" && <a href={`${API}/api/auth/google/login?next=${encodeURIComponent(path)}&calendar=1`} className="rounded-full bg-ink px-3 py-1 text-[12px] font-medium text-canvas">Reconnect</a>}
            </div>)}
          {calendarPrompt && (
            <div className="mx-4 mt-3 rounded-2xl border border-rule bg-white/70 px-4 py-3 md:mx-6">
              <div className="flex flex-wrap items-center gap-3">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-mint text-mint-deep"><CalendarCheck size={18} weight="duotone" /></span>
                <div className="min-w-0 flex-1">
                  <div className="text-[13px] font-medium">{me.calendar_status === "connected" ? "Set the hours people can book" : "Connect your calendar so bookings land for real"}</div>
                  <p className="mt-0.5 text-[12px] leading-relaxed text-ink-soft">{me.calendar_status === "connected" ? "Your calendar is connected. Add the days and hours you take meetings." : "Until then, bookings go to a demo calendar. You can connect it later from Settings."}</p>
                </div>
                <div className="flex items-center gap-1.5">
                  {me.calendar_status !== "connected" && <a href={`${API}/api/auth/google/login?next=${encodeURIComponent("/studio/settings")}&calendar=1`} onClick={dismissCalendarPrompt} className="inline-flex h-8 items-center rounded-full bg-ink px-3 text-[12.5px] font-medium text-canvas">Connect</a>}
                  <Link href="/studio/availability" onClick={dismissCalendarPrompt} className="clay-sm inline-flex h-8 items-center bg-white px-3 text-[12.5px] font-medium">Set availability</Link>
                  <button type="button" aria-label="Dismiss" onClick={dismissCalendarPrompt} className="grid h-8 w-8 place-items-center rounded-full text-ink-mute hover:text-ink"><X size={14} /></button>
                </div>
              </div>
            </div>)}
          {(() => {
            const n = ov?.since_seen;
            const total = n ? (n.bookings || 0) + (n.leads || 0) + (n.questions || 0) : 0;
            if (!n || total === 0) return null;
            const bits = [
              n.bookings ? { n: n.bookings, label: n.bookings === 1 ? "booking" : "bookings", href: "/studio/bookings" } : null,
              n.leads ? { n: n.leads, label: n.leads === 1 ? "lead" : "leads", href: "/studio/leads" } : null,
              n.questions ? { n: n.questions, label: n.questions === 1 ? "question it could not answer" : "questions it could not answer", href: "/studio/gaps" } : null,
            ].filter(Boolean) as { n: number; label: string; href: string }[];
            return (
              <div className="mx-4 mt-3 flex flex-wrap items-center gap-x-2 gap-y-1.5 rounded-xl border border-rule bg-white/70 px-3 py-2 text-[12.5px] md:mx-6">
                <Bell size={15} className="shrink-0 text-ink-soft" />
                <span className="text-ink-soft">Since you last looked:</span>
                {bits.map((b) => (
                  <Link key={b.href} href={b.href} className="font-medium text-ink underline decoration-rule underline-offset-2 hover:decoration-ink">
                    {b.n} {b.label}
                  </Link>))}
                <button type="button" onClick={markSeen} className="ml-auto rounded-full border border-rule bg-white px-2.5 py-0.5 text-[11.5px] text-ink-soft hover:text-ink">Mark as seen</button>
              </div>);
          })()}
          {children}
        </div>
      </div>
      <nav className="glass fixed inset-x-2 bottom-2 z-40 flex justify-around p-1 md:hidden" style={{ borderRadius: 18 }}>
        {NAV.filter((n) => MOBILE.includes(n.href)).map(({ href, label, I }) => (
          <Link key={href} href={href} onClick={guard} className={clsx("flex flex-1 flex-col items-center gap-0.5 rounded-xl py-1.5 text-[10.5px]", active(href) ? "bg-white font-medium text-ink" : "text-ink-soft")}>
            <I size={18} weight={active(href) ? "fill" : "regular"} />{label}</Link>))}
      </nav>
      {view}
    </StudioCtx.Provider>
  );
}

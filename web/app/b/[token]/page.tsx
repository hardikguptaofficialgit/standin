"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { CalendarCheck, Check, Clock, Warning } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { Backdrop, Logo, StandInLoader } from "@/components/ui";

/**
 * The visitor's own booking, reachable only from the link in their confirmation. Two things it
 * does: move the booking, or cancel it. Nothing here needs an account, and the token in the URL
 * is the whole credential, so a guessed id cannot reach someone else's booking.
 */
type Slot = { start: string; label: string };
type Booking = {
  token: string; start: string; label: string; minutes: number; topic: string; status: string;
  owner: string; handle: string; on_calendar: boolean; slots?: Slot[]; moved_from?: string;
  // Only present on the cancel response.
  calendar_removed?: boolean; already?: boolean;
};

const IST = "+05:30";
const asInstant = (start: string) => new Date(`${start}:00${IST}`);
const zone = (d: Date) => { if (-d.getTimezoneOffset() === 330) return "IST"; try { return new Intl.DateTimeFormat(undefined, { timeZoneName: "short" }).formatToParts(d).find((p) => p.type === "timeZoneName")?.value || ""; } catch { return ""; } };
const inIst = (d: Date) => -d.getTimezoneOffset() === 330;
const local = (start: string) => {
  const d = asInstant(start);
  return `${d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}, ${d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })} ${zone(d)}`;
};

export default function ManageBooking() {
  const params = useParams<{ token: string }>();
  const token = String(params?.token || "");
  const [booking, setBooking] = useState<Booking | null>(null);
  const [failed, setFailed] = useState("");
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    if (!token) return;
    api<Booking>(`/api/bookings/${encodeURIComponent(token)}`)
      .then(setBooking)
      .catch((e: any) => setFailed(String(e?.message || "This booking link is not valid.")));
  }, [token]);

  async function cancel() {
    setBusy("cancel"); setNote("");
    try {
      const r = await api<Booking>(`/api/bookings/${encodeURIComponent(token)}/cancel`, { method: "POST" });
      setBooking({ ...booking!, ...r });
      setNote(r.calendar_removed === false
        ? "Cancelled here. The calendar entry could not be removed, so delete it from your own calendar."
        : "Cancelled. The time is free again.");
    } catch (e: any) { setNote(String(e?.message || "That did not go through. Try again.")); }
    finally { setBusy(""); setConfirming(false); }
  }

  async function move(start: string) {
    setBusy(start); setNote("");
    try {
      const r = await api<Booking>(`/api/bookings/${encodeURIComponent(token)}/reschedule`, {
        method: "POST", body: JSON.stringify({ start }),
      });
      setBooking({ ...booking!, ...r });
      setPicking(false);
      setNote(r.moved_from ? `Moved from ${r.moved_from}.` : "That is the time it was already at.");
    } catch (e: any) { setNote(String(e?.message || "That time could not be taken. Pick another.")); }
    finally { setBusy(""); }
  }

  if (failed) return (
    <main className="clay-app relative grid min-h-screen place-items-center px-5"><Backdrop />
      <div className="w-full max-w-[420px] rounded-2xl border border-rule bg-white/80 p-5 text-center">
        <span className="mx-auto grid h-9 w-9 place-items-center rounded-full bg-paper-2 text-ink-soft"><Warning size={16} /></span>
        <h1 className="mt-3 text-[18px] font-medium">This link does not open a booking</h1>
        <p className="mt-1.5 text-[13px] leading-relaxed text-ink-soft">{failed}</p>
        <Link href="/" className="mt-4 inline-flex h-9 items-center rounded-full bg-ink px-4 text-[13px] font-medium text-canvas">Go to StandIn</Link>
      </div>
    </main>);

  if (!booking) return <main className="grid min-h-screen place-items-center"><Backdrop /><StandInLoader label="Opening your booking" /></main>;

  const cancelled = booking.status === "cancelled";
  const from = asInstant(booking.start);

  return (
    <main className="clay-app relative min-h-screen px-5 py-8 sm:py-14"><Backdrop />
      <div className="mx-auto w-full max-w-[520px]">
        <Logo />
        <div className="mt-8 rounded-[22px] border border-rule bg-white/80 p-5">
          <div className="flex items-center gap-2.5">
            <span className={`grid h-9 w-9 place-items-center rounded-full ${cancelled ? "bg-paper-2 text-ink-mute" : "bg-mint text-mint-deep"}`}>
              {cancelled ? <Warning size={16} /> : <Check size={16} weight="bold" />}
            </span>
            <div>
              <p className="eyebrow">{cancelled ? "Cancelled" : "Your booking"}</p>
              <h1 className="display mt-0.5 text-[22px] leading-tight">
                {local(booking.start)}
              </h1>
            </div>
          </div>
          {!inIst(from) && <p className="mt-1 text-[11.5px] text-ink-mute">{booking.owner}&rsquo;s calendar says {booking.label}</p>}

          <dl className="mt-4 divide-y divide-rule/70 rounded-xl border border-rule/70 text-[13px]">
            <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">With</dt><dd className="font-medium">{booking.owner}</dd></div>
            <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">For</dt><dd className="flex items-center gap-1 font-medium tnum"><Clock size={12} className="text-ink-mute" />{booking.minutes} minutes</dd></div>
            {booking.topic && <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">About</dt><dd className="max-w-[62%] text-right font-medium">{booking.topic}</dd></div>}
            <div className="flex items-baseline justify-between gap-3 px-3 py-2"><dt className="text-ink-mute">Where</dt><dd className="text-right font-medium">{booking.on_calendar ? `On ${booking.owner}\u2019s calendar` : `In ${booking.owner}\u2019s StandIn`}</dd></div>
          </dl>

          {note && <p className="mt-3 rounded-xl bg-paper-2/70 px-3 py-2 text-[12.5px] leading-snug text-ink-soft">{note}</p>}

          {!cancelled && !picking && (
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" onClick={() => setPicking(true)} className="inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[13px] font-medium text-canvas">
                <CalendarCheck size={14} />Move this booking
              </button>
              {!confirming ? (
                <button type="button" onClick={() => setConfirming(true)} className="inline-flex h-9 items-center rounded-full border border-rule bg-white px-4 text-[13px] font-medium">Cancel booking</button>
              ) : (
                <span className="flex items-center gap-2">
                  <button type="button" onClick={cancel} disabled={busy === "cancel"} className="inline-flex h-9 items-center rounded-full bg-peach-deep px-4 text-[13px] font-medium text-white disabled:opacity-60">{busy === "cancel" ? "Cancelling" : "Yes, cancel it"}</button>
                  <button type="button" onClick={() => setConfirming(false)} className="inline-flex h-9 items-center rounded-full px-3 text-[13px] text-ink-soft">Keep it</button>
                </span>)}
            </div>)}

          {cancelled && (
            <p className="mt-4 text-[12.5px] leading-relaxed text-ink-soft">
              This time is free again. You can book a new one from {booking.owner}&rsquo;s page.
            </p>)}

          {picking && !cancelled && (
            <div className="mt-4">
              <div className="flex items-baseline justify-between">
                <p className="text-[13px] font-medium">Pick a new time</p>
                <button type="button" onClick={() => setPicking(false)} className="text-[12px] text-ink-soft">Close</button>
              </div>
              {(booking.slots || []).length === 0
                ? <p className="mt-2 text-[12.5px] text-ink-soft">No other times are open in the next two weeks.</p>
                : <div className="mt-2 max-h-[260px] overflow-y-auto rounded-xl border border-rule/70">
                    {(booking.slots || []).map((s) => (
                      <button key={s.start} type="button" onClick={() => move(s.start)} disabled={Boolean(busy)}
                        className="flex w-full items-center justify-between gap-3 border-b border-rule/50 px-3 py-2 text-left text-[13px] last:border-0 hover:bg-white disabled:opacity-60">
                        <span>{local(s.start)}</span>
                        <span className="text-[11.5px] text-ink-mute">{busy === s.start ? "Moving" : "Choose"}</span>
                      </button>))}
                  </div>}
            </div>)}
        </div>
        <p className="mt-4 text-center text-[11.5px] leading-relaxed text-ink-mute">
          This page is the only place your booking can be changed. Keep the link.
        </p>
      </div>
    </main>);
}

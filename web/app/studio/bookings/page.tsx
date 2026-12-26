"use client";
import { useState } from "react";
import { CalendarCheck } from "@phosphor-icons/react";
import { Card, Pill } from "@/components/ui";
import { api } from "@/lib/api";
import { useStudio, Page, Empty, Skeleton, fmtIST } from "../ctx";

export default function Bookings() {
  const { ov, persona, loadOv, toast } = useStudio();
  const [tab, setTab] = useState<"up" | "past">("up");
  const [busy, setBusy] = useState("");
  // Cancelling here is the owner's side of the same action the visitor has from their link: the
  // booking stops holding its slot, the visitor's event is removed from the calendar, and the row
  // stays visible as cancelled rather than disappearing.
  async function cancel(id: string) {
    if (!persona || busy) return;
    setBusy(id);
    try {
      const r = await api(`/api/personas/${persona.id}/bookings/${id}/cancel`, { method: "POST" });
      await loadOv();
      toast(r.calendar_removed === false ? "Cancelled here. Remove the calendar entry yourself." : "Booking cancelled.", r.calendar_removed === false ? "err" : "ok");
    } catch (e: any) { toast(String(e?.message || "Could not cancel that booking."), "err"); }
    finally { setBusy(""); }
  }
  const now = new Date();
  // Upcoming means a booking that still holds its slot. A cancelled one is history, so it belongs
  // in Past whatever date it was for.
  const list = (ov?.bookings || []).filter((b: any) => {
    const cancelled = (b.status || "confirmed") === "cancelled";
    const future = new Date(b.start + "+05:30") > now;
    return tab === "up" ? future && !cancelled : (!future || cancelled);
  });
  if (tab === "past") list.reverse();
  return (
    <Page title="Bookings" sub="Meetings booked from your page or by your StandIn."
      actions={<div className="clay-sm flex bg-white p-0.5">{(["up", "past"] as const).map((t) => <button key={t} onClick={() => setTab(t)} className={`h-7 rounded-full px-3 text-[12.5px] ${tab === t ? "bg-ink text-canvas" : "text-ink-soft"}`}>{t === "up" ? "Upcoming" : "Past"}</button>)}</div>}>
      <Card className="p-3">
        {!ov ? <Skeleton rows={4} /> : list.length === 0 ? <Empty icon={<CalendarCheck size={18} />} title={tab === "up" ? "No upcoming bookings" : "No past bookings"} sub="Bookings show up here as soon as a visitor picks a time." /> :
          <div className="divide-y divide-rule">{list.map((b: any) => (
            <div key={b.id} className="flex flex-wrap items-center gap-3 px-2 py-2.5 text-[13px]">
              <div className="min-w-0 flex-1">
                <div className="font-medium">{b.guest_name || "Guest"} <span className="font-normal text-ink-mute">{b.guest_email}</span></div>
                {b.topic
                  ? <div className="mt-0.5 text-[12.5px] leading-snug text-ink-soft"><span className="text-ink-mute">Wants to talk about: </span>{b.topic}</div>
                  : <div className="mt-0.5 text-[12.5px] text-ink-mute">No topic given</div>}
              </div>
              <Pill tone={b.calendar_event_id?.startsWith("mock-") ? "butter" : "mint"}>{b.calendar_event_id?.startsWith("mock-") ? "Demo calendar" : "Google Calendar"}</Pill>
              {(b.status || "confirmed") === "cancelled" && <Pill tone="white">Cancelled</Pill>}
              <Pill tone="white">{fmtIST(b.start + "+05:30")}</Pill>
              {tab === "up" && (b.status || "confirmed") !== "cancelled" && (
                <button type="button" onClick={() => cancel(b.id)} disabled={busy === b.id}
                  className="h-7 shrink-0 rounded-full border border-rule bg-white px-3 text-[12px] font-medium text-ink-soft hover:text-ink disabled:opacity-50">
                  {busy === b.id ? "Cancelling" : "Cancel"}
                </button>)}
            </div>))}</div>}
      </Card>
    </Page>
  );
}

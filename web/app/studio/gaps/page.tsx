"use client";
import { useEffect, useState } from "react";
import { BookOpen, Check, PaperPlaneRight, Sparkle, X } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { Card, Pill } from "@/components/ui";
import { useStudio, Page, Empty, Skeleton, ago } from "../ctx";

/**
 * What the page could not answer. Every row here is a question a real visitor asked and the
 * persona refused, which makes it the cheapest thing to fix: the owner already knows the answer.
 * One click drafts it from what the page already says, the owner edits, and saving it writes a
 * knowledge note the persona uses the next time the question is asked.
 */
type Gap = { id: string; text: string; language: string; status: string; asked_count: number; last_asked_at: string };

export default function Gaps() {
  const { persona, toast } = useStudio();
  const [tab, setTab] = useState<"open" | "answered" | "dismissed">("open");
  const [data, setData] = useState<{ questions: Gap[]; counts: Record<string, number> } | null>(null);
  const [open, setOpen] = useState<Record<string, { draft: string; busy: string; needs: boolean }>>({});

  async function load() {
    if (!persona) return;
    try { setData(await api(`/api/personas/${persona.id}/questions?status=${tab}&limit=100`)); }
    catch { setData({ questions: [], counts: {} }); }
  }
  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [persona?.id, tab]);

  async function draft(gap: Gap) {
    if (!persona) return;
    setOpen((o) => ({ ...o, [gap.id]: { draft: o[gap.id]?.draft || "", busy: "draft", needs: false } }));
    try {
      const r = await api(`/api/personas/${persona.id}/gaps/${gap.id}/draft`, { method: "POST" });
      setOpen((o) => ({ ...o, [gap.id]: { draft: r.draft || "", busy: "", needs: Boolean(r.needs_filling) } }));
    } catch (e: any) {
      setOpen((o) => ({ ...o, [gap.id]: { draft: o[gap.id]?.draft || "", busy: "", needs: false } }));
      toast(String(e?.message || "The draft could not be written."), "err");
    }
  }

  async function save(gap: Gap) {
    if (!persona) return;
    const text = (open[gap.id]?.draft || "").trim();
    if (!text) { toast("Write the answer first.", "err"); return; }
    setOpen((o) => ({ ...o, [gap.id]: { ...o[gap.id], busy: "save" } }));
    try {
      await api(`/api/personas/${persona.id}/gaps/${gap.id}/answer`, { method: "POST", body: JSON.stringify({ answer: text }) });
      setOpen((o) => { const next = { ...o }; delete next[gap.id]; return next; });
      toast("Saved. Your StandIn can answer that now.");
      load();
    } catch (e: any) {
      setOpen((o) => ({ ...o, [gap.id]: { ...o[gap.id], busy: "" } }));
      toast(String(e?.message || "That did not save."), "err");
    }
  }

  async function dismiss(gap: Gap) {
    if (!persona) return;
    try { await api(`/api/personas/${persona.id}/gaps/${gap.id}/dismiss`, { method: "POST" }); load(); toast("Dismissed."); }
    catch { toast("That did not go through.", "err"); }
  }

  const counts = data?.counts || {};
  const rows = data?.questions || [];

  return (
    <Page title="Gaps" sub="Questions visitors asked that your StandIn could not answer."
      actions={<div className="clay-sm flex bg-white p-0.5">{(["open", "answered", "dismissed"] as const).map((t) => (
        <button key={t} onClick={() => setTab(t)}
          className={`h-7 rounded-full px-3 text-[12.5px] capitalize ${tab === t ? "bg-ink text-canvas" : "text-ink-soft"}`}>
          {t}{counts[t] ? ` ${counts[t]}` : ""}
        </button>))}</div>}>

      {tab === "open" && <p className="mb-3 text-[12.5px] leading-relaxed text-ink-soft">
        Each one is a question you already know the answer to. Answer it once and your StandIn stops saying it does not know.
      </p>}

      <Card className="p-3">
        {!data ? <Skeleton rows={4} /> : rows.length === 0 ? (
          <Empty icon={<BookOpen size={18} />}
            title={tab === "open" ? "Nothing unanswered" : `No ${tab} questions`}
            sub={tab === "open"
              ? "When a visitor asks something your page does not cover, it lands here instead of being guessed at."
              : undefined} />
        ) : (
          <div className="divide-y divide-rule">
            {rows.map((gap) => {
              const draftState = open[gap.id];
              return (
                <div key={gap.id} className="px-2 py-3">
                  <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
                    <p className="min-w-0 flex-1 text-[13.5px] leading-snug text-ink">&ldquo;{gap.text}&rdquo;</p>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {(gap.asked_count || 1) > 1 && <Pill tone="white">{gap.asked_count}&times;</Pill>}
                      {gap.language && <Pill tone="white">{gap.language}</Pill>}
                      <span className="text-[11.5px] text-ink-mute">{ago(gap.last_asked_at)}</span>
                    </div>
                  </div>

                  {tab === "open" && !draftState && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <button onClick={() => draft(gap)} className="inline-flex h-7 items-center gap-1.5 rounded-full bg-ink px-3 text-[12px] font-medium text-canvas">
                        <Sparkle size={12} />Draft an answer
                      </button>
                      <button onClick={() => setOpen((o) => ({ ...o, [gap.id]: { draft: "", busy: "", needs: false } }))}
                        className="inline-flex h-7 items-center rounded-full border border-rule bg-white px-3 text-[12px] font-medium">Write it myself</button>
                      <button onClick={() => dismiss(gap)} className="inline-flex h-7 items-center rounded-full px-2.5 text-[12px] text-ink-mute hover:text-ink">Dismiss</button>
                    </div>)}

                  {tab === "open" && draftState && (
                    <div className="mt-2">
                      {draftState.busy === "draft" && <p className="text-[12.5px] text-ink-mute">Writing a draft from your page…</p>}
                      <textarea value={draftState.draft} rows={3} autoFocus={!draftState.busy}
                        onChange={(e) => setOpen((o) => ({ ...o, [gap.id]: { ...o[gap.id], draft: e.target.value } }))}
                        placeholder="Your answer, in your words."
                        className="w-full resize-y rounded-xl border border-rule bg-white px-3 py-2 text-[13px] leading-relaxed outline-none focus:border-ink/30" />
                      {draftState.needs && <p className="mt-1 text-[11.5px] text-peach-deep">The draft left something in brackets. Fill it in before saving, or the answer will be refused.</p>}
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <button onClick={() => save(gap)} disabled={draftState.busy === "save"}
                          className="inline-flex h-7 items-center gap-1.5 rounded-full bg-ink px-3 text-[12px] font-medium text-canvas disabled:opacity-60">
                          <Check size={12} />{draftState.busy === "save" ? "Saving" : "Save as knowledge"}
                        </button>
                        <button onClick={() => draft(gap)} disabled={draftState.busy === "draft"}
                          className="inline-flex h-7 items-center gap-1.5 rounded-full border border-rule bg-white px-3 text-[12px] font-medium"><Sparkle size={12} />Draft again</button>
                        <button onClick={() => setOpen((o) => { const n = { ...o }; delete n[gap.id]; return n; })}
                          className="inline-flex h-7 items-center gap-1 rounded-full px-2 text-[12px] text-ink-mute"><X size={12} />Cancel</button>
                      </div>
                    </div>)}

                  {tab === "answered" && <p className="mt-1 text-[11.5px] text-ink-mute">Answered. Your StandIn uses this from now on.</p>}
                  {tab === "dismissed" && (
                    <button onClick={() => { setOpen((o) => ({ ...o, [gap.id]: { draft: "", busy: "", needs: false } })); setTab("open"); }}
                      className="mt-1 inline-flex items-center gap-1 text-[11.5px] text-ink-mute hover:text-ink"><PaperPlaneRight size={11} />Put it back</button>)}
                </div>);
            })}
          </div>)}
      </Card>
    </Page>);
}

"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { token } from "@/lib/api";

/** The handle field. Same control in the hero and at the end of the page, so a reader who scrolls
 *  past the first one does not have to scroll back up to act. Pill-shaped, because the rest of the
 *  page is. */
export function ClaimForm({ id = "claim", dark = false }: { id?: string; dark?: boolean }) {
  const r = useRouter(); const [h, setH] = useState("");
  const go = () => {
    const clean = h.toLowerCase().replace(/[^a-z0-9-]/g, "");
    const next = `/onboarding?handle=${encodeURIComponent(clean)}`;
    r.push(token() ? next : `/login?next=${encodeURIComponent(next)}&handle=${encodeURIComponent(clean)}`);
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); go(); }}
      className={`flex w-full max-w-[26rem] items-stretch rounded-full border p-1 shadow-[0_8px_24px_-16px_rgba(60,50,110,.6)] ${dark ? "border-white/25 bg-white/10" : "border-rule bg-white/85"}`}>
      <label htmlFor={id} className="flex min-w-0 flex-1 items-center gap-0.5 pl-4">
        <span className={`shrink-0 font-mono text-[12.5px] ${dark ? "text-canvas/60" : "text-ink-mute"}`}>/p/</span>
        <input id={id} name="handle" autoComplete="username" value={h} onChange={(e) => setH(e.target.value)} placeholder="yourname"
          className={`min-w-0 flex-1 bg-transparent py-2 text-[14px] font-medium outline-none ${dark ? "text-canvas placeholder:text-canvas/40" : "text-ink placeholder:text-ink-mute/60"}`} />
      </label>
      <button type="submit" className={`shrink-0 rounded-full px-5 text-[13px] font-medium transition-colors ${dark ? "bg-canvas text-ink hover:bg-white" : "bg-ink text-canvas hover:bg-ink-soft"}`}>
        Claim
      </button>
    </form>
  );
}

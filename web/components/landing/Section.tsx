import type { ReactNode } from "react";

const W = "mx-auto w-[min(1040px,calc(100%-2rem))]";

/**
 * One section of the page, as a soft panel: rounded corners, a translucent white ground, a small
 * mono index so a reader can see where they are, a display title and one line of lede. Every
 * section uses this, so the rhythm belongs to the page rather than to each block, and a new
 * section cannot arrive with its own type scale or its own idea of a corner radius.
 */
export function Section({ id, index, eyebrow, title, lede, note, children, tone = "white" }: {
  id?: string; index: string; eyebrow?: string; title: ReactNode; lede?: ReactNode; note?: ReactNode;
  children: ReactNode; tone?: "white" | "lilac" | "mint" | "sky" | "butter";
}) {
  const tones: Record<string, string> = {
    white: "bg-white/62",
    lilac: "bg-lilac/25",
    mint: "bg-mint/25",
    sky: "bg-sky/25",
    butter: "bg-butter/30",
  };
  return (
    <section id={id} className="scroll-mt-16 py-2.5 sm:py-3">
      <div className={W}>
        <div className={`rounded-[28px] border border-white/70 p-6 shadow-[0_10px_30px_-22px_rgba(60,50,110,.45)] backdrop-blur-sm sm:p-9 ${tones[tone]}`}>
          <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
            <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-ink-mute">
              <span className="text-ink">{index}</span>
              {eyebrow ? <span className="ml-3">{eyebrow}</span> : null}
            </p>
            {note ? <p className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">{note}</p> : null}
          </div>
          <h2 className="display mt-4 max-w-[24ch] text-[28px] leading-[1.06] tracking-[-0.02em] sm:text-[36px]">{title}</h2>
          {lede ? <p className="mt-4 max-w-[58ch] text-[15px] leading-relaxed text-ink-soft">{lede}</p> : null}
          <div className="mt-8">{children}</div>
        </div>
      </div>
    </section>
  );
}

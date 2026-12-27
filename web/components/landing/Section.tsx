import type { ReactNode } from "react";

const W = "mx-auto w-[min(1040px,calc(100%-2rem))]";

/**
 * One section of the page: a rule across the top, a small mono index so a reader can see where
 * they are, a display title, one line of lede, then whatever the section is made of. Every
 * section on the landing page uses this, so the rhythm belongs to the page rather than to each
 * block, and a new section cannot arrive with its own type scale.
 */
export function Section({ id, index, eyebrow, title, lede, note, children }: {
  id?: string; index: string; eyebrow?: string; title: ReactNode; lede?: ReactNode; note?: ReactNode; children: ReactNode;
}) {
  return (
    <section id={id} className="scroll-mt-14 border-t border-rule py-14 sm:py-16">
      <div className={W}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-ink-mute">
            <span className="text-ink">{index}</span>
            {eyebrow ? <span className="ml-3">{eyebrow}</span> : null}
          </p>
          {note ? <p className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">{note}</p> : null}
        </div>
        <h2 className="display mt-4 max-w-[24ch] text-[28px] leading-[1.06] tracking-[-0.02em] sm:text-[36px]">{title}</h2>
        {lede ? <p className="mt-4 max-w-[58ch] text-[15px] leading-relaxed text-ink-soft">{lede}</p> : null}
        <div className="mt-9">{children}</div>
      </div>
    </section>
  );
}

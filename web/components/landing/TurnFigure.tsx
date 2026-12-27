/** A real exchange, quoted. The page's only illustration is the product answering, which is the
 *  one thing here that a nicer font cannot fake. */
export function TurnFigure({ handle, first, full, measured }: { handle: string; first: string; full: string; measured: string }) {
  return (
    <figure className="border border-ink bg-white">
      <figcaption className="flex items-center justify-between border-b border-rule px-4 py-2 font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">
        <span>A real turn</span><span>/p/{handle}</span>
      </figcaption>
      <div className="divide-y divide-rule">
        <div className="grid grid-cols-[4.5rem_1fr] gap-3 px-4 py-4">
          <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">Visitor</span>
          <p className="text-[13.5px] leading-relaxed text-ink">What do you do?</p>
        </div>
        <div className="grid grid-cols-[4.5rem_1fr] gap-3 px-4 py-4">
          <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-ink-mute">StandIn</span>
          <p className="text-[13.5px] leading-relaxed text-ink">I build full-stack and AI products. My recent work uses Next.js front ends with Python APIs behind them, and voice AI on Sarvam.</p>
        </div>
      </div>
      <div className="border-t border-rule px-4 py-2.5 font-mono text-[11px] text-ink-mute">
        first sound {first}s &middot; whole reply {full}s &middot; {measured}
      </div>
    </figure>
  );
}

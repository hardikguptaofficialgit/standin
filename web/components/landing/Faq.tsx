/** Questions as a disclosure list inside a rounded panel. First one open, because an empty
 *  accordion looks like a page with nothing to say. */
export function Faq({ items }: { items: [string, string][] }) {
  return (
    <div className="overflow-hidden rounded-[22px] border border-white/70 bg-white/65">
      {items.map(([q, a], i) => (
        <details key={q} className={`group px-5 py-4 ${i ? "border-t border-rule/60" : ""}`} open={i === 0}>
          <summary className="flex cursor-pointer list-none items-start justify-between gap-4 text-[15px] font-medium text-ink [&::-webkit-details-marker]:hidden">
            {q}
            <span aria-hidden className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-lilac/40 font-mono text-[12px] text-ink-soft group-open:hidden">+</span>
            <span aria-hidden className="mt-0.5 hidden h-6 w-6 shrink-0 place-items-center rounded-full bg-lilac/40 font-mono text-[12px] text-ink-soft group-open:grid">&minus;</span>
          </summary>
          <p className="mt-2 max-w-[64ch] text-[14px] leading-relaxed text-ink-soft">{a}</p>
        </details>
      ))}
    </div>
  );
}

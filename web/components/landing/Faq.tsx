/** Questions as a disclosure list. First one open, because an empty accordion looks like a page
 *  with nothing to say. */
export function Faq({ items }: { items: [string, string][] }) {
  return (
    <div className="border-t border-rule">
      {items.map(([q, a], i) => (
        <details key={q} className="group py-4" open={i === 0} style={{ borderTop: i ? "1px solid var(--color-rule)" : undefined }}>
          <summary className="flex cursor-pointer list-none items-start justify-between gap-4 text-[15px] font-medium text-ink [&::-webkit-details-marker]:hidden">
            {q}
            <span aria-hidden className="mt-0.5 shrink-0 font-mono text-[13px] text-ink-mute group-open:hidden">+</span>
            <span aria-hidden className="mt-0.5 hidden shrink-0 font-mono text-[13px] text-ink-mute group-open:block">&minus;</span>
          </summary>
          <p className="mt-2 max-w-[64ch] text-[14px] leading-relaxed text-ink-soft">{a}</p>
        </details>
      ))}
    </div>
  );
}

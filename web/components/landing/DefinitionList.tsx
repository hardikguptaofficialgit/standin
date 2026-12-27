/** Hairline rows of label and text. Used for the parts list and for the promises, so the two read
 *  as the same kind of statement rather than as two different treatments. */
export function DefinitionList({ items, labelWidth = "13rem" }: { items: [string, string][]; labelWidth?: string }) {
  return (
    <dl className="border-t border-rule">
      {items.map(([term, description], i) => (
        <div key={term} className={`grid gap-1.5 py-4 sm:gap-6 ${i ? "border-t border-rule/80" : ""}`}
          style={{ gridTemplateColumns: `minmax(0,${labelWidth}) minmax(0,1fr)` }}>
          <dt className="font-mono text-[11.5px] uppercase leading-relaxed tracking-[0.06em] text-ink-mute">{term}</dt>
          <dd className="max-w-[64ch] text-[14.5px] leading-relaxed text-ink-soft">{description}</dd>
        </div>
      ))}
    </dl>
  );
}

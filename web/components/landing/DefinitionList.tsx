/** Hairline rows of label and text inside a rounded panel. Used for the parts list and for the
 *  promises, so the two read as the same kind of statement.
 *
 *  Stacked on a phone: a label column at 390px leaves the sentence about fourteen words wide, which
 *  reads as a column of fragments. Two columns return at sm and up. */
export function DefinitionList({ items, labelWidth = "13rem" }: { items: [string, string][]; labelWidth?: string }) {
  const columns = { "--dl": `minmax(0,${labelWidth}) minmax(0,1fr)` } as React.CSSProperties;
  return (
    <dl className="overflow-hidden rounded-[22px] border border-white/70 bg-white/65 px-5">
      {items.map(([term, description], i) => (
        <div key={term} style={columns}
          className={`grid grid-cols-1 gap-1.5 py-4 sm:grid-cols-[var(--dl)] sm:gap-6 ${i ? "border-t border-rule/60" : ""}`}>
          <dt className="font-mono text-[11.5px] uppercase leading-relaxed tracking-[0.06em] text-ink-mute">{term}</dt>
          <dd className="max-w-[64ch] text-[14.5px] leading-relaxed text-ink-soft">{description}</dd>
        </div>
      ))}
    </dl>
  );
}

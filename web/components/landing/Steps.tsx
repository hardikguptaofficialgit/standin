/** Four steps in order. Numbered because the order is the point, set on hairlines rather than in
 *  cards so the eye reads a sequence and not four options. */
export function Steps({ steps }: { steps: [string, string][] }) {
  return (
    <ol className="grid gap-x-8 gap-y-7 sm:grid-cols-2 lg:grid-cols-4">
      {steps.map(([title, body], i) => (
        <li key={title} className="border-t border-ink pt-4">
          <span className="tnum font-mono text-[11.5px] text-ink-mute">{String(i + 1).padStart(2, "0")}</span>
          <h3 className="mt-2 text-[15px] font-medium leading-snug" style={{ fontFamily: "var(--font-sans)", letterSpacing: 0 }}>{title}</h3>
          <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-soft">{body}</p>
        </li>
      ))}
    </ol>
  );
}

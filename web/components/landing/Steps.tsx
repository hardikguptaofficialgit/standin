/** Four steps in order. Numbered because the order is the point, each on its own soft tint so the
 *  set reads as a sequence of stages rather than four interchangeable cards. */
const TONES = ["bg-lilac/30", "bg-sky/30", "bg-mint/30", "bg-butter/35"];

export function Steps({ steps }: { steps: [string, string][] }) {
  return (
    <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {steps.map(([title, body], i) => (
        <li key={title} className={`rounded-[20px] border border-white/70 p-4 ${TONES[i % TONES.length]}`}>
          <span className="grid h-7 w-7 place-items-center rounded-full bg-white/80 font-mono text-[11.5px] text-ink-soft tnum">{String(i + 1).padStart(2, "0")}</span>
          <h3 className="mt-2.5 text-[15px] font-medium leading-snug" style={{ fontFamily: "var(--font-sans)", letterSpacing: 0 }}>{title}</h3>
          <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-soft">{body}</p>
        </li>
      ))}
    </ol>
  );
}

/** The numbers, in their own soft panel rather than a caption. Three figures a reader can check,
 *  and the date they were measured, because a number without a date is a claim. */
export function MeasureBand({ facts, measured }: { facts: { value: string; unit?: string; label: string }[]; measured: string }) {
  return (
    <div className="mx-auto w-[min(1040px,calc(100%-2rem))] py-2.5 sm:py-3">
      <div className="rounded-[28px] p-1 shadow-[0_14px_40px_-26px_rgba(60,50,110,.55)]"
        style={{ background: "linear-gradient(120deg, oklch(90% 0.06 300 / .55), oklch(92% 0.05 160 / .55) 45%, oklch(93% 0.05 95 / .5))" }}>
        <div className="rounded-[24px] bg-canvas/72 px-6 py-5 backdrop-blur-sm sm:px-8">
          <div className="grid gap-x-10 sm:grid-cols-3">
            {facts.map((f, i) => (
              <div key={f.label} className={`py-4 ${i ? "border-t border-rule/70 sm:border-l sm:border-t-0 sm:pl-10" : ""}`}>
                <p className="display text-[32px] leading-none tracking-[-0.02em] sm:text-[38px]">
                  {f.value}{f.unit ? <span className="ml-0.5 text-[15px] text-ink-soft">{f.unit}</span> : null}
                </p>
                <p className="mt-2 max-w-[24ch] text-[13px] leading-snug text-ink-soft">{f.label}</p>
              </div>
            ))}
          </div>
          <p className="mt-2 border-t border-rule/60 pt-2 font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">
            Measured on the deployed API, {measured}
          </p>
        </div>
      </div>
    </div>
  );
}

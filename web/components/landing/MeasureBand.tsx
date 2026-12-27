/** The numbers, given their own band instead of a caption. Three figures a reader can check, and
 *  the date they were measured, because a number without a date is a claim. */
export function MeasureBand({ facts, measured }: { facts: { value: string; unit?: string; label: string }[]; measured: string }) {
  return (
    <div className="border-y border-ink bg-paper-2/40">
      <div className="mx-auto w-[min(1040px,calc(100%-2rem))]">
        <div className="grid gap-x-10 sm:grid-cols-3">
          {facts.map((f, i) => (
            <div key={f.label} className={`py-6 ${i ? "sm:border-l sm:border-rule sm:pl-10" : ""}`}>
              <p className="display text-[32px] leading-none tracking-[-0.02em] sm:text-[38px]">
                {f.value}{f.unit ? <span className="ml-0.5 text-[15px] text-ink-soft">{f.unit}</span> : null}
              </p>
              <p className="mt-2 max-w-[24ch] text-[13px] leading-snug text-ink-soft">{f.label}</p>
            </div>
          ))}
        </div>
        <p className="border-t border-rule py-2 font-mono text-[10.5px] uppercase tracking-[0.06em] text-ink-mute">
          Measured on the deployed API, {measured}
        </p>
      </div>
    </div>
  );
}

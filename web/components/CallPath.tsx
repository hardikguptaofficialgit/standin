/* The call path, drawn from the code rather than from how it feels.
   Every claim here is one of these lines:
   - the browser streams 16 kHz PCM to /ws/stt, which proxies Sarvam's realtime socket while the
     visitor is still talking (api/app/main.py -> ws_stt, api/app/config.py SARVAM_STT_RATE);
   - Saaras returns the final transcript about 0.2 s after they stop (README, measured);
   - Sarvam 105B writes the answer and may call slots/booking/lead tools (api/app/llm.py);
   - the reply is cut into sentences and each sentence gets its own Bulbul socket, opened before
     that sentence exists (api/app/voice.py TTSSession, api/app/main.py voice_stream);
   - Bulbul streams linear16 at 24 kHz and the page plays the chunks back to back.
   Nothing is drawn that the code does not do. */

type Node = { n: string; key: string; name: string; a: string; b?: string };

const NODES: Node[] = [
  { n: "01", key: "Mic", name: "Visitor's mic", a: "16 kHz, sent while", b: "they are still talking" },
  { n: "02", key: "Saaras v4", name: "Sarvam speech to text", a: "codemix, Hinglish included", b: "final ~0.2 s after they stop" },
  { n: "03", key: "Sarvam 105B", name: "The answer", a: "can call slots, booking", b: "and lead tools" },
  { n: "04", key: "Bulbul v4 Flash", name: "Sarvam speech", a: "one socket per sentence,", b: "opened before it exists" },
  { n: "05", key: "Speaker", name: "Visitor's speaker", a: "24 kHz PCM, played", b: "as the chunks arrive" },
];

const mono = "var(--font-mono)";
const sans = "var(--font-sans)";
const INK = "var(--color-ink)";
const MUTE = "var(--color-ink-mute)";
const RULE = "var(--color-rule)";

export default function CallPath() {
  const COL = 150, GAP = 30;
  return (
    <div>
      {/* Desktop and tablet: one row, left to right. */}
      <svg viewBox="0 0 870 190" role="img" aria-label="The call path: microphone, Sarvam speech to text, Sarvam 105B, Sarvam speech, speaker" className="hidden w-full sm:block">
        <line x1="2" y1="26" x2="868" y2="26" stroke={RULE} strokeWidth="1" />
        <line x1="2" y1="20" x2="2" y2="32" stroke={RULE} strokeWidth="1" />
        <line x1="868" y1="20" x2="868" y2="32" stroke={RULE} strokeWidth="1" />
        <text x="435" y="16" textAnchor="middle" fontFamily={mono} fontSize="10" letterSpacing="0.08em" fill={MUTE}>
          FIRST SOUND ≈ 1.5 S, MEASURED ON THIS DEPLOYMENT
        </text>
        {NODES.map((node, i) => {
          const x = i * (COL + GAP);
          return (
            <g key={node.n}>
              <line x1={x} y1="56" x2={x + COL} y2="56" stroke={INK} strokeWidth="1" />
              <text x={x} y="74" fontFamily={mono} fontSize="9.5" letterSpacing="0.08em" fill={MUTE}>{node.n} {node.key.toUpperCase()}</text>
              <text x={x} y="96" fontFamily={sans} fontSize="13.5" fill={INK}>{node.name}</text>
              <text x={x} y="114" fontFamily={mono} fontSize="10" fill={MUTE}>{node.a}</text>
              <text x={x} y="128" fontFamily={mono} fontSize="10" fill={MUTE}>{node.b}</text>
              {i < NODES.length - 1 && (
                <g stroke={MUTE} strokeWidth="1" fill="none">
                  <line x1={x + COL + 5} y1="90" x2={x + COL + GAP - 8} y2="90" />
                  <polyline points={`${x + COL + GAP - 12},86 ${x + COL + GAP - 7},90 ${x + COL + GAP - 12},94`} />
                </g>
              )}
            </g>
          );
        })}
        <line x1="2" y1="160" x2="868" y2="160" stroke={RULE} strokeWidth="1" />
        <text x="2" y="178" fontFamily={mono} fontSize="10" fill={MUTE}>
          SENTENCE 1 IS SPOKEN WHILE SENTENCE 2 IS STILL BEING WRITTEN
        </text>
      </svg>

      {/* Phone: the same five steps, top to bottom. */}
      <svg viewBox="0 0 340 420" role="img" aria-label="The call path: microphone, Sarvam speech to text, Sarvam 105B, Sarvam speech, speaker" className="w-full sm:hidden">
        <text x="0" y="10" fontFamily={mono} fontSize="9.5" letterSpacing="0.08em" fill={MUTE}>FIRST SOUND ≈ 1.5 S</text>
        <line x1="5" y1="30" x2="5" y2="372" stroke={RULE} strokeWidth="1" />
        {NODES.map((node, i) => {
          const y = 40 + i * 78;
          return (
            <g key={node.n}>
              <circle cx="5" cy={y} r="3" fill={INK} />
              <text x="20" y={y + 4} fontFamily={mono} fontSize="9.5" letterSpacing="0.08em" fill={MUTE}>{node.n} {node.key.toUpperCase()}</text>
              <text x="20" y={y + 24} fontFamily={sans} fontSize="13.5" fill={INK}>{node.name}</text>
              <text x="20" y={y + 42} fontFamily={mono} fontSize="10" fill={MUTE}>{node.a}</text>
              <text x="20" y={y + 56} fontFamily={mono} fontSize="10" fill={MUTE}>{node.b}</text>
            </g>
          );
        })}
        <text x="0" y="400" fontFamily={mono} fontSize="9.5" fill={MUTE}>SENTENCE 1 PLAYS WHILE 2 IS WRITTEN</text>
      </svg>
    </div>
  );
}

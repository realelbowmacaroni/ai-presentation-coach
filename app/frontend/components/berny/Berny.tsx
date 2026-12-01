/* Berny, redrawn from the logo as vector art so ears and eyes can move from CSS.
   Two faces only: neutral (default) and happy for friendly moments (hello, a click, a file dragged
   over). Never tied to measurements or results, so it can't read as a judgement.
   Head viewBox 0 0 120 110. The prefix keeps class names apart for the home figure ("b") and the
   peek over the upload button ("d"). Styles live in globals.css. */

const ink = { stroke: "var(--ink)" };

export function BernyHead({ p }: { p: "b" | "d" }) {
  return (
    <>
      <g className={`${p}-ear-l`}>
        <circle cx="23" cy="36" r="17.5" fill="var(--fur)" {...ink} strokeWidth="5" />
        <circle cx="26.5" cy="39.5" r="9" fill="var(--fur-light)" />
      </g>
      <g className={`${p}-ear-r`}>
        <circle cx="97" cy="36" r="17.5" fill="var(--fur)" {...ink} strokeWidth="5" />
        <circle cx="93.5" cy="39.5" r="9" fill="var(--fur-light)" />
      </g>
      <path
        d="M60 32 C91 32 110 48 110 71 C110 93 90 105 60 105 C30 105 10 93 10 71 C10 48 29 32 60 32 Z"
        fill="var(--fur)"
        {...ink}
        strokeWidth="5"
        strokeLinejoin="round"
      />
      <path d="M60 70 C74 70 83 77 83 87 C83 97 73 102 60 102 C47 102 37 97 37 87 C37 77 46 70 60 70 Z" fill="var(--fur-light)" />
      <path d="M53.5 77 C57 74.5 63 74.5 66.5 77 C66 81 63 83.5 60 84 C57 83.5 54 81 53.5 77 Z" fill="var(--ink)" />
      <g className={`${p}-face-n`}>
        <g className={`${p}-look`}>
          <g className={`${p}-eyes`}>
            <ellipse cx="40" cy="69" rx="4.4" ry="5.8" fill="var(--ink)" />
            <ellipse cx="80" cy="69" rx="4.4" ry="5.8" fill="var(--ink)" />
          </g>
        </g>
        <path d="M53.5 88 q3.25 3.6 6.5 0 q3.25 3.6 6.5 0" fill="none" {...ink} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      </g>
      <g className={`${p}-face-h`}>
        <path d="M34.5 70 q5.5 -7 11 0 M74.5 70 q5.5 -7 11 0" fill="none" {...ink} strokeWidth="3.4" strokeLinecap="round" />
        <path d="M51.5 87 h17 q-1.5 11 -8.5 11 q-7 0 -8.5 -11 z" fill="var(--ink)" />
        <path d="M54.5 94.5 q5.5 -4.5 11 0 q-2 3 -5.5 3 q-3.5 0 -5.5 -3 z" fill="var(--tongue)" />
      </g>
      <path d="M43 26 h36 v10 q-18 6.5 -36 0 z" fill="var(--cap-band)" {...ink} strokeWidth="3" strokeLinejoin="round" />
      <path d="M22 21 L62 7 L101 20 L62 33 Z" fill="var(--cap)" {...ink} strokeWidth="3" strokeLinejoin="round" />
      <path d="M30 20 L30 38" fill="none" stroke="var(--tassel)" strokeWidth="4.6" strokeLinecap="round" />
      <path
        d="M30 36 c3.6 0 4.6 3.4 4.6 7.6 c0 4.6 -2.2 7.4 -4.6 7.4 c-2.4 0 -4.6 -2.8 -4.6 -7.4 c0 -4.2 1 -7.6 4.6 -7.6 z"
        fill="var(--tassel)"
        {...ink}
        strokeWidth="1.6"
      />
    </>
  );
}

/** Berny's bust with a mic, for the start screen. */
export function BernyFigure() {
  return (
    <svg className="b-fig" viewBox="0 0 150 150" aria-hidden="true" focusable="false">
      <g className="b-bob">
        <path
          d="M22 150 C22 112 44 98 75 98 C106 98 128 112 128 150 Z"
          fill="var(--fur)"
          {...ink}
          strokeWidth="5"
          strokeLinejoin="round"
        />
        <g transform="translate(15 0)">
          <BernyHead p="b" />
        </g>
        <g>
          <rect x="104" y="104" width="7" height="26" rx="3" fill="var(--ink)" transform="rotate(-18 107 117)" />
          <circle cx="113" cy="100" r="9" fill="var(--ink)" />
          <circle cx="111" cy="98" r="3" fill="#ffffff" opacity=".35" />
        </g>
        <g>
          <ellipse cx="106" cy="122" rx="11" ry="9" fill="var(--fur)" {...ink} strokeWidth="4" />
        </g>
        <g className="b-paw-l">
          <ellipse cx="34" cy="122" rx="11" ry="9" fill="var(--fur)" {...ink} strokeWidth="4" />
        </g>
        <g className="b-sound" fill="none" stroke="var(--tassel)" strokeWidth="4" strokeLinecap="round">
          <path d="M128 84 l8 -6" />
          <path d="M131 97 h10" />
          <path d="M128 110 l8 5" />
        </g>
      </g>
    </svg>
  );
}

/** Berny peeking over the "Choose a recording" button when the drop zone is hovered or focused. */
export function BernyPeek() {
  return (
    <>
      <span className="d-peek-clip" aria-hidden="true">
        <svg className="d-peek-head" viewBox="0 0 120 110" focusable="false">
          <BernyHead p="d" />
        </svg>
      </span>
      <svg className="d-peek-paws" viewBox="0 0 84 16" aria-hidden="true" focusable="false">
        <ellipse cx="14" cy="8" rx="12" ry="7" fill="var(--fur)" {...ink} strokeWidth="3" />
        <ellipse cx="70" cy="8" rx="12" ry="7" fill="var(--fur)" {...ink} strokeWidth="3" />
        <path d="M9 6v4M14 5v5M19 6v4M65 6v4M70 5v5M75 6v4" {...ink} strokeWidth="1.6" strokeLinecap="round" />
      </svg>
    </>
  );
}

/** A speech-like waveform for the drop zone: bars with two gaps where pauses sit. */
export function DropWave() {
  const bars = [];
  for (let i = 0; i < 64; i++) {
    const gap = (i > 17 && i < 21) || (i > 41 && i < 45);
    const h = gap
      ? 4
      : Math.round(10 + 30 * Math.abs(Math.sin(i * 0.55) * Math.cos(i * 0.21)) + (14 * ((i * 7) % 5)) / 5);
    bars.push(
      <rect
        key={i}
        x={i * 8 + 2}
        y={50 - h / 2}
        width="4"
        height={h}
        rx="2"
        style={{ "--d": `${(i % 16) * 0.09}s` } as React.CSSProperties}
      />,
    );
  }
  return (
    <svg className="d-wave" viewBox="0 0 512 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">
      {bars}
    </svg>
  );
}

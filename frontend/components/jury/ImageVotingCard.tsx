"use client";
/* eslint-disable @next/next/no-img-element */
import { useEffect, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import type { VoteDecision } from "@/lib/types";
import { Button } from "@/components/shared/Button";

const CHIPS: { value: 1 | 2 | 3; label: string }[] = [
  { value: 1, label: "Nisam siguran/na" },
  { value: 2, label: "Prilično siguran/na" },
  { value: 3, label: "Vrlo siguran/na" },
];

const HINT_KEY = "oneye.swipeHintSeen";
const FLY_MS = 260;
const THRESHOLD = 0.3; // fraction of card width
const FLICK_V = 0.6; // px per ms
const DRAG_START = 6; // px before a touch counts as a drag, not a tap

function reducedMotion() {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function readHintSeen() {
  try {
    return window.localStorage.getItem(HINT_KEY) === "1";
  } catch {
    return true;
  }
}

function CheckIcon() {
  return (
    <svg aria-hidden="true" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}
function StopIcon() {
  return (
    <svg aria-hidden="true" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="9" />
      <path d="M6 18L18 6" />
    </svg>
  );
}

export function ImageVotingCard({
  imageUrl,
  nextImageUrl,
  sending,
  onVote,
  onReport,
}: {
  imageUrl: string;
  nextImageUrl?: string;
  sending: boolean;
  /** Resolves true when the vote was stored, false on error. */
  onVote: (d: VoteDecision, confidence?: 1 | 2 | 3) => Promise<boolean>;
  onReport: () => void;
}) {
  const [conf, setConf] = useState<1 | 2 | 3 | undefined>();
  const [dx, setDx] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [fly, setFly] = useState<-1 | 1 | null>(null);
  const [busy, setBusy] = useState(false);
  const [zoom, setZoom] = useState(false);
  const [hint, setHint] = useState(() => !readHintSeen());
  const cardRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: number; x0: number; y0: number; moved: boolean; samples: { x: number; t: number }[] } | null>(null);
  const lockedRef = useRef(false);

  // Prefetch the next image.
  useEffect(() => {
    if (!nextImageUrl) return;
    const img = new Image();
    img.src = nextImageUrl;
  }, [nextImageUrl]);

  const locked = busy || sending;

  function dismissHint() {
    setHint(false);
    try {
      window.localStorage.setItem(HINT_KEY, "1");
    } catch {
      /* ignore */
    }
  }

  async function commit(d: VoteDecision) {
    if (lockedRef.current || sending) return;
    lockedRef.current = true;
    setBusy(true);
    if (hint) dismissHint();
    const dir = d === "accept" ? 1 : -1;
    const animate = !reducedMotion();
    if (animate) setFly(dir);
    const [ok] = await Promise.all([
      onVote(d, conf),
      animate ? new Promise((r) => setTimeout(r, FLY_MS)) : Promise.resolve(),
    ]);
    if (ok) {
      setConf(undefined);
      // Card is replaced by the next one (key change); keep it locked until then.
    } else {
      setFly(null);
      setDx(0);
      lockedRef.current = false;
      setBusy(false);
    }
  }

  function onPointerDown(e: ReactPointerEvent<HTMLDivElement>) {
    if (lockedRef.current || (e.pointerType === "mouse" && e.button !== 0)) return;
    drag.current = { id: e.pointerId, x0: e.clientX, y0: e.clientY, moved: false, samples: [{ x: e.clientX, t: e.timeStamp }] };
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function onPointerMove(e: ReactPointerEvent<HTMLDivElement>) {
    const s = drag.current;
    if (!s || s.id !== e.pointerId) return;
    const x = e.clientX - s.x0;
    if (!s.moved && Math.abs(x) < DRAG_START) return;
    if (!s.moved) {
      s.moved = true;
      setDragging(true);
    }
    s.samples.push({ x: e.clientX, t: e.timeStamp });
    if (s.samples.length > 6) s.samples.shift();
    setDx(x);
  }
  function finish(e: ReactPointerEvent<HTMLDivElement>, cancelled: boolean) {
    const s = drag.current;
    if (!s || s.id !== e.pointerId) return;
    drag.current = null;
    setDragging(false);
    if (!s.moved) {
      setDx(0);
      if (!cancelled) setZoom(true);
      return;
    }
    const w = cardRef.current?.offsetWidth ?? 300;
    const x = e.clientX - s.x0;
    const first = s.samples[0];
    const dt = e.timeStamp - first.t;
    const v = dt > 0 ? (e.clientX - first.x) / dt : 0;
    const far = Math.abs(x) > w * THRESHOLD;
    const flick = Math.abs(v) > FLICK_V && Math.abs(x) > 30 && Math.sign(v) === Math.sign(x);
    if (!cancelled && (far || flick)) void commit(x > 0 ? "accept" : "reject");
    else setDx(0);
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      void commit("accept");
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      void commit("reject");
    }
  }

  const x = fly ? fly * 520 : dx;
  const tx = fly ? `${fly * 130}%` : `${dx}px`;
  const rot = fly ? fly * 18 : Math.max(-20, Math.min(20, dx / 12));
  const strength = Math.min(1, Math.abs(x) / 120);
  const showAccept = x > 0 ? strength : 0;
  const showReject = x < 0 ? strength : 0;
  const still = reducedMotion();

  return (
    <div
      className="flex flex-col gap-4 rounded-2xl"
      tabIndex={0}
      role="group"
      aria-label="Glasanje. Strelica desno: Propusti u feed. Strelica lijevo: Zaustavi objavu."
      onKeyDown={onKeyDown}
    >
      <div className="relative h-[55dvh] max-h-[480px] min-h-[260px] overflow-hidden rounded-2xl">
        {nextImageUrl && (
          <img
            src={nextImageUrl}
            alt=""
            aria-hidden="true"
            draggable={false}
            className="absolute inset-0 h-full w-full scale-95 rounded-2xl border-2 border-navy-500 bg-navy-600 object-contain opacity-70"
          />
        )}
        <div
          ref={cardRef}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={(e) => finish(e, false)}
          onPointerCancel={(e) => finish(e, true)}
          data-testid="swipe-card"
          style={{
            touchAction: "pan-y",
            transform: `translateX(${tx}) rotate(${rot}deg)`,
            transition: dragging || still ? "none" : `transform ${FLY_MS}ms ease-out, opacity ${FLY_MS}ms`,
            opacity: fly && !still ? 0.4 : 1,
          }}
          className="absolute inset-0 cursor-grab select-none overflow-hidden rounded-2xl border-2 border-navy-500 bg-navy-600 will-change-transform active:cursor-grabbing"
        >
          <img
            src={imageUrl}
            alt="Slika za procjenu"
            draggable={false}
            className="pointer-events-none h-full w-full object-contain"
          />
          <div
            aria-hidden="true"
            style={{ opacity: showAccept }}
            className="pointer-events-none absolute left-3 top-3 flex -rotate-12 items-center gap-2 rounded-xl border-4 border-teal bg-navy/80 px-3 py-1 text-2xl font-extrabold tracking-wide text-teal-300"
          >
            <CheckIcon />
            PROPUSTI
          </div>
          <div
            aria-hidden="true"
            style={{ opacity: showReject }}
            className="pointer-events-none absolute right-3 top-3 flex rotate-12 items-center gap-2 rounded-xl border-4 border-white bg-navy/80 px-3 py-1 text-2xl font-extrabold tracking-wide text-white"
          >
            <StopIcon />
            ZAUSTAVI
          </div>
          {hint && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 bg-navy/85 p-6 text-center">
              <p className="text-lg font-semibold">Povuci desno za Propusti u feed, lijevo za Zaustavi objavu</p>
              <Button
                onPointerDown={(e) => e.stopPropagation()}
                onClick={(e) => {
                  e.stopPropagation();
                  dismissHint();
                }}
              >
                Razumijem
              </Button>
            </div>
          )}
        </div>
      </div>
      <fieldset>
        <legend className="mb-2 text-sm text-muted">Koliko si siguran/na? (neobavezno)</legend>
        <div className="flex flex-wrap gap-2">
          {CHIPS.map((c) => (
            <button
              key={c.value}
              type="button"
              aria-pressed={conf === c.value}
              onClick={() => setConf(conf === c.value ? undefined : c.value)}
              className={`min-h-12 rounded-full border-2 px-4 text-sm font-semibold ${
                conf === c.value ? "border-teal bg-teal text-navy" : "border-navy-500 bg-navy-700 text-ink"
              }`}
            >
              {conf === c.value && <span aria-hidden="true">✓ </span>}
              {c.label}
            </button>
          ))}
        </div>
      </fieldset>
      <div className="grid grid-cols-2 gap-3">
        <Button variant="secondary" className="min-h-16 px-2 text-base" disabled={locked} onClick={() => void commit("reject")}>
          <span aria-hidden="true">←</span> Zaustavi objavu
        </Button>
        <Button variant="primary" className="min-h-16 px-2 text-base" disabled={locked} onClick={() => void commit("accept")}>
          Propusti u feed <span aria-hidden="true">→</span>
        </Button>
      </div>
      <button
        type="button"
        onClick={onReport}
        className="inline-flex min-h-12 items-center justify-center text-sm text-muted underline underline-offset-4"
      >
        Prijavi neprikladan sadržaj
      </button>
      {zoom && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Uvećana slika"
          className="fixed inset-0 z-50 mx-auto flex max-w-[430px] flex-col items-center justify-center gap-3 bg-navy/95 p-3"
          onClick={() => setZoom(false)}
          onKeyDown={(e) => e.key === "Escape" && setZoom(false)}
        >
          <img src={imageUrl} alt="Slika za procjenu, uvećano" className="max-h-[80dvh] w-full object-contain" />
          <Button autoFocus onClick={() => setZoom(false)}>Zatvori</Button>
        </div>
      )}
    </div>
  );
}

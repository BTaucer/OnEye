"use client";
import { useSyncExternalStore, useState } from "react";
import { Button } from "@/components/shared/Button";

const KEY = "oneye_intro_dismissed";
const subscribe = () => () => {};

export function FirstVisitCard() {
  const stored = useSyncExternalStore(
    subscribe,
    () => {
      try {
        return localStorage.getItem(KEY) === "1" ? "1" : "0";
      } catch {
        return "1";
      }
    },
    () => "1",
  );
  const [closed, setClosed] = useState(false);
  if (stored === "1" || closed) return null;
  return (
    <section className="card border-teal" aria-labelledby="intro-h">
      <h2 id="intro-h" className="text-lg font-bold">Kako igra funkcionira</h2>
      <ol className="mt-2 list-decimal space-y-1 pl-5 text-ink">
        <li>Svaki dan izaberi sliku koja će najlakše zavarati porotu.</li>
        <li>Porota za svaku sliku odlučuje: propustiti u feed ili zaustaviti objavu.</li>
        <li>Nakon glasanja otkriva se što je što, a ti dobivaš bodove.</li>
      </ol>
      <div className="mt-3">
        <Button
          variant="secondary"
          onClick={() => {
            try {
              localStorage.setItem(KEY, "1");
            } catch {
              /* ignore */
            }
            setClosed(true);
          }}
        >
          Razumijem
        </Button>
      </div>
    </section>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";

/*
 * The page's signature moment: a number traced back to where it came from, as the origin
 * explorer of the analysis page does (DESIGN.md §2.2). Synthetic FORGE-TEST data that adds up:
 * ROE = 148.320 / avg(1.236.000; 1.104.400) = 12,7 %; the current ratio's path ends on the
 * deferred-tax line the reviewer added in the hero (SP.C.II.5ter.E, 18.400,00).
 *
 * Motion: the trail line draws down once, lighting each node as it reaches it, the first time the
 * section comes into view (IntersectionObserver), and again, faster, when another indicator is
 * chosen. Text never hides: only the line, the dots and the node highlight move. The resting state
 * is the finished trail (no script, prefers-reduced-motion, or already on screen at load).
 */

type Step = { kind: "metric" | "line" | "origin" | "correction"; title: string; id?: string; value?: string; note: string };
type Trace = {
  key: string;
  name: string;
  id: string;
  value: string;
  formula: string;
  steps: Step[];
};

const TRACES: Trace[] = [
  {
    key: "roe",
    name: "ROE",
    id: "ROE",
    value: "12,7 %",
    formula: "NET_INCOME / avg(EQUITY)",
    steps: [
      { kind: "metric", title: "Utile netto", id: "NET_INCOME", value: "148.320 €", note: "Formula CE.21, esercizio 2025" },
      { kind: "line", title: "Voce CE.21", value: "148.320,00 €", note: "Utile (perdita) dell'esercizio, snapshot confermato v1" },
      {
        kind: "origin",
        title: "itcc-ci:UtilePerditaEsercizio",
        note: "Contesto d_2025 nel file Officine-Rossi_2025.xbrl depositato al Registro Imprese",
      },
    ],
  },
  {
    key: "current",
    name: "Indice di liquidità corrente",
    id: "CURRENT_RATIO",
    value: "1,42×",
    formula: "CURRENT_ASSETS / CURRENT_LIABILITIES",
    steps: [
      { kind: "metric", title: "Attivo corrente", id: "CURRENT_ASSETS", value: "2.310.500 €", note: "LIQ_IMMEDIATE + LIQ_DEFERRED + INVENTORIES" },
      { kind: "metric", title: "Liquidità differite", id: "LIQ_DEFERRED", value: "1.402.300 €", note: "Crediti entro l'esercizio, attività finanziarie a breve, ratei" },
      { kind: "line", title: "Voce SP.C.II.5ter.E", value: "18.400,00 €", note: "Imposte anticipate, entro l'esercizio" },
      {
        kind: "correction",
        title: "Correzione registrata in revisione",
        note: "Motivazione: ripartizione dalla nota integrativa. Registrata da FORGE-TEST-alice, con il valore precedente",
      },
    ],
  },
];

type TraceState = "rest" | "armed" | "play";

export function OriginExplorer({ children }: { children?: React.ReactNode }) {
  const [active, setActive] = useState(0);
  const [state, setState] = useState<TraceState>("rest");
  const [run, setRun] = useState(0);
  const [fast, setFast] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  // First view: arm only when the trail is still below the fold, then play once on entry.
  useEffect(() => {
    const el = root.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (el.getBoundingClientRect().top < window.innerHeight * 0.85) return;
    setState("armed");
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setState("play");
          io.disconnect();
        }
      },
      { threshold: 0.35 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  function choose(index: number, focus = false) {
    if (index === active) return;
    setActive(index);
    if (focus) tabs.current[index]?.focus();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setState("rest");
      return;
    }
    setFast(true);
    setState("play");
    setRun((n) => n + 1);
  }

  function onKey(event: React.KeyboardEvent) {
    const last = TRACES.length - 1;
    const keys: Record<string, number> = {
      ArrowDown: active === last ? 0 : active + 1,
      ArrowRight: active === last ? 0 : active + 1,
      ArrowUp: active === 0 ? last : active - 1,
      ArrowLeft: active === 0 ? last : active - 1,
      Home: 0,
      End: last,
    };
    const next = keys[event.key];
    if (next === undefined) return;
    event.preventDefault();
    choose(next, true);
  }

  const trace = TRACES[active] ?? TRACES[0]!;

  return (
    <div className="ox" ref={root}>
      <div className="ox-side">
      {children}
      <div className="ox-tabs" role="tablist" aria-label="Indicatori di esempio" aria-orientation="vertical" onKeyDown={onKey}>
        {TRACES.map((t, i) => (
          <button
            key={t.key}
            ref={(node) => {
              tabs.current[i] = node;
            }}
            type="button"
            role="tab"
            id={`ox-tab-${t.key}`}
            aria-selected={i === active}
            aria-controls="ox-panel"
            tabIndex={i === active ? 0 : -1}
            className="ox-tab"
            onClick={() => choose(i)}
          >
            <span className="ox-tab-name">
              {t.name}
              <span className="ox-tab-formula">{t.formula}</span>
            </span>
            <span className="ox-tab-value">{t.value}</span>
          </button>
        ))}
      </div>
      <dl className="ox-legend">
        <dt>Dove finisce ogni percorso</dt>
        <dd><span className="ox-key is-origin" aria-hidden="true" />Concetto XBRL del file depositato</dd>
        <dd><span className="ox-key is-origin" aria-hidden="true" />Cella del modello Excel di Forge</dd>
        <dd><span className="ox-key is-correction" aria-hidden="true" />Correzione registrata in revisione, con motivazione e autore</dd>
      </dl>
      </div>

      <div
        className="ox-sheet"
        data-ui
        id="ox-panel"
        role="tabpanel"
        aria-labelledby={`ox-tab-${trace.key}`}
        data-trace={state}
        data-pace={fast ? "fast" : "slow"}
      >
        <div className="ox-head">
          <div>
            <p className="ox-name">{trace.name}</p>
            <p className="ox-id">{trace.id}</p>
          </div>
          <span className="ox-badge">Calcolato dal motore</span>
        </div>
        <p className="ox-value">{trace.value}</p>
        <p className="ox-label">Formula (fs-1.1.0)</p>
        <p className="ox-formula">{trace.formula}</p>
        <p className="ox-label">Input e origine</p>
        <ol
          key={`${trace.key}-${run}`}
          className="ox-trail"
          style={{ "--n": trace.steps.length } as React.CSSProperties}
        >
          {trace.steps.map((s, i) => (
            <li
              key={s.title}
              className={`ox-step is-${s.kind}`}
              style={{ "--i": i } as React.CSSProperties}
            >
              <span className="ox-dot" aria-hidden="true" />
              <div className="ox-step-head">
                <span className={s.kind === "origin" ? "ox-mono" : undefined}>
                  {s.title}
                  {s.id && <span className="ox-step-id">{s.id}</span>}
                </span>
                {s.value && <strong>{s.value}</strong>}
              </div>
              <span className="ox-note">{s.note}</span>
            </li>
          ))}
        </ol>
        <p className="ox-foot">
          <span className="ox-foot-seal">Snapshot confermato v1</span>
          <span>
            Percorso salvato con lo snapshot <code>7f3a2c41</code>.
          </span>
        </p>
      </div>
    </div>
  );
}

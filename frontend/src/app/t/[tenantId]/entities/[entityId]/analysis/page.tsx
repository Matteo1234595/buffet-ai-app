"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Shell } from "../../../../../Shell";
import { Icon } from "../../../../../icons";
import { type PaletteItem, usePaletteItems } from "../../../../../palette";
import { formatDate, PageHeader, Panel, Seal, Skeleton } from "../../../../../ui";
import {
  type Analysis,
  type AnalysisSummary,
  api,
  ApiError,
  type Entity,
  formatAmount,
  formatMetric,
  formatPlain,
  type MetricInput,
  type MetricResult,
  type Snapshot,
  type SnapshotDetail,
} from "@/lib/api";

// Presentation only: how the engine's metrics are grouped on the page (DESIGN.md §7.4).
const FAMILIES: [string, string[]][] = [
  [
    "Conto economico",
    [
      "REVENUE", "PRODUCTION_VALUE_OPERATING", "EXTERNAL_COSTS", "VALUE_ADDED", "EBITDA",
      "D_AND_A", "EBIT", "INTEREST_EXPENSE", "PRE_TAX_INCOME", "NET_INCOME", "NOPAT",
    ],
  ],
  [
    "Redditività",
    ["ROE", "ROA", "ROI", "ROIC", "ROS", "EBITDA_MARGIN", "EBIT_MARGIN", "NET_MARGIN"],
  ],
  [
    "Liquidità",
    [
      "CASH", "LIQ_IMMEDIATE", "LIQ_DEFERRED", "CURRENT_ASSETS", "CURRENT_FIN_ASSETS",
      "CURRENT_LIABILITIES", "CCN", "CCNO", "CURRENT_RATIO", "QUICK_RATIO", "CASH_RATIO",
      "CASH_RUNWAY",
    ],
  ],
  [
    "Solidità e debito",
    [
      "TOTAL_ASSETS", "NET_FIXED_ASSETS", "CIN", "EQUITY", "QUASI_EQUITY", "NONCURRENT_LIABILITIES",
      "FIN_DEBT", "PFN", "EQUITY_RATIO", "DEBT_EQUITY", "DEBT_ASSETS", "LEVERAGE", "PFN_EBITDA",
      "PFN_EQUITY", "ICR", "EBITDA_INTEREST_COVER", "DSCR", "FIXED_ASSET_COVERAGE",
    ],
  ],
  [
    "Efficienza e circolante",
    [
      "TRADE_RECEIVABLES", "INVENTORIES", "TRADE_PAYABLES", "OPERATING_PAYABLES", "DSO", "DIO",
      "DPO", "CASH_CONVERSION_CYCLE", "ASSET_TURNOVER", "WORKING_CAPITAL_TURNOVER",
      "VALUE_ADDED_PER_PERSONNEL_COST",
    ],
  ],
  [
    "Flussi di cassa",
    [
      "CF_OPERATING", "CF_INVESTING", "CF_FINANCING", "CF_NET_CHANGE",
      "CF_CASH_RECONCILIATION_DIFF", "FCFF", "FCFE", "CASH_CONVERSION",
    ],
  ],
  ["Creazione di valore", ["COST_OF_EQUITY", "WACC", "ROIC_WACC_SPREAD", "EVA"]],
];
const HEADLINE = ["REVENUE", "EBITDA_MARGIN", "PFN_EBITDA", "ROE"];
const LINE_CODE = /^(SP|CE)\./;
const PERIOD_LABELS: Record<string, string> = {
  current: "esercizio corrente",
  prior: "esercizio precedente",
};

function periodText(p: string): string {
  return PERIOD_LABELS[p] ?? p;
}

export default function AnalysisPage() {
  const { tenantId, entityId } = useParams<{ tenantId: string; entityId: string }>();
  const router = useRouter();
  const [entity, setEntity] = useState<Entity | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[] | null>(null);
  const [runs, setRuns] = useState<AnalysisSummary[]>([]);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [details, setDetails] = useState<Record<string, SnapshotDetail>>({});
  const [current, setCurrent] = useState("");
  const [prior, setPrior] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [trail, setTrail] = useState<string[]>([]);
  const opener = useRef<HTMLElement | null>(null);

  const fail = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
    },
    [router],
  );

  const open = useCallback(
    async (id: string) => {
      try {
        const run = await api.getAnalysis(tenantId, id);
        setAnalysis(run);
        const ids = [run.current_snapshot_id, run.prior_snapshot_id].filter(
          (s): s is string => s !== null,
        );
        const loaded = await Promise.all(ids.map((s) => api.getSnapshot(tenantId, s)));
        setDetails(Object.fromEntries(loaded.map((d) => [d.id, d])));
      } catch (err) {
        fail(err);
      }
    },
    [tenantId, fail],
  );

  useEffect(() => {
    void (async () => {
      try {
        const [e, s, r] = await Promise.all([
          api.getEntity(tenantId, entityId),
          api.listSnapshots(tenantId, entityId),
          api.listAnalyses(tenantId, entityId),
        ]);
        setEntity(e);
        setSnapshots(s);
        setRuns(r);
        if (s[0]) setCurrent(s[0].id);
        if (r[0]) await open(r[0].id);
      } catch (err) {
        fail(err);
      }
    })();
  }, [tenantId, entityId, open, fail]);

  // ISO dates compare as strings: an ordering check for the menu, no arithmetic.
  const currentSnap = snapshots?.find((s) => s.id === current);
  const priorOptions = (snapshots ?? []).filter(
    (s) => currentSnap !== undefined && s.period_end < currentSnap.period_start,
  );

  async function run(event: React.FormEvent) {
    event.preventDefault();
    if (!current) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createAnalysis(tenantId, entityId, current, prior || null);
      setRuns(await api.listAnalyses(tenantId, entityId));
      await open(created.id);
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  const byId = useMemo(
    () => new Map((analysis?.results ?? []).map((m) => [m.metric_id, m])),
    [analysis],
  );

  const showMetric = useCallback((id: string) => {
    opener.current = document.activeElement as HTMLElement | null;
    setTrail([id]);
  }, []);

  const paletteItems = useMemo<PaletteItem[]>(
    () =>
      (analysis?.results ?? []).map((m) => ({
        id: `metric:${m.metric_id}`,
        group: "Indicatori",
        label: m.name,
        hint: m.metric_id,
        icon: "analysis",
        run: () => showMetric(m.metric_id),
      })),
    [analysis, showMetric],
  );
  usePaletteItems(paletteItems);

  const grouped = useMemo(() => {
    if (!analysis) return [];
    const placed = new Set<string>();
    const out: [string, MetricResult[]][] = [];
    for (const [family, ids] of FAMILIES) {
      const metrics = ids.flatMap((id) => {
        const m = byId.get(id);
        if (m) placed.add(id);
        return m ? [m] : [];
      });
      if (metrics.length) out.push([family, metrics]);
    }
    const rest = analysis.results.filter((m) => !placed.has(m.metric_id));
    if (rest.length) out.push(["Altri indicatori", rest]);
    return out;
  }, [analysis, byId]);

  const canWrite = entity?.access_level === "write";
  const currentSnapshot = snapshots?.find((s) => s.id === analysis?.current_snapshot_id);
  const computed = analysis?.results.filter((m) => m.status === "ok").length ?? 0;
  const sheetMetric = trail.length ? byId.get(trail[trail.length - 1] ?? "") : undefined;

  return (
    <Shell
      nav={{
        tenantId,
        entity: entity ? { id: entity.id, name: entity.legal_name } : undefined,
      }}
    >
      <PageHeader
        crumbs={[
          { label: "Organizzazioni", href: "/tenants" },
          { label: "Aziende", href: `/t/${tenantId}/entities` },
          { label: entity?.legal_name ?? "Azienda", href: `/t/${tenantId}/entities/${entityId}` },
          { label: "Analisi" },
        ]}
        title="Analisi"
        lede="Indicatori del motore finanziario su un prospetto confermato. Apri un indicatore per vedere formula, input e origine di ogni numero."
        actions={
          (currentSnapshot || analysis) && (
            <>
              {currentSnapshot && (
                <Seal snapshotId={currentSnapshot.id} version={currentSnapshot.version} small />
              )}
              {analysis && (
                <Link
                  className="button secondary"
                  href={`/t/${tenantId}/entities/${entityId}/analysis/report?analysis=${analysis.id}`}
                >
                  Crea il report
                </Link>
              )}
            </>
          )
        }
        meta={
          analysis
            ? [
                { label: "Versione delle formule", value: analysis.formula_set },
                {
                  label: "Esercizio",
                  value: currentSnapshot
                    ? `${currentSnapshot.period_start} – ${currentSnapshot.period_end}`
                    : "—",
                },
                { label: "Confronto", value: analysis.prior_snapshot_id ? "Con l'anno precedente" : "Nessuno" },
                { label: "Calcolati", value: `${computed} su ${analysis.results.length}` },
                { label: "Eseguita", value: formatDate(analysis.created_at) },
              ]
            : undefined
        }
      />

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {snapshots === null && !error && (
        <section className="panel">
          <Skeleton rows={5} />
        </section>
      )}

      {snapshots !== null && snapshots.length === 0 && (
        <Panel title="Nessun prospetto confermato">
          <p className="empty">
            Le analisi partono da un prospetto confermato.{" "}
            <Link href={`/t/${tenantId}/entities/${entityId}`}>Carica e conferma un bilancio</Link>.
          </p>
        </Panel>
      )}

      {snapshots !== null && snapshots.length > 0 && canWrite && (
        <Panel title="Nuova analisi">
          {/* Only statements that end before the analysed one; contiguity is checked by the engine (V-09). */}
          <form className="panel-body run-form" onSubmit={run}>
            <div className="field">
              <label htmlFor="a-current">Esercizio da analizzare</label>
              <select
                id="a-current"
                value={current}
                onChange={(e) => {
                  setCurrent(e.target.value);
                  setPrior("");
                }}
              >
                {snapshots.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.period_start} – {s.period_end}, versione {s.version}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="a-prior">Esercizio precedente (facoltativo)</label>
              <select id="a-prior" value={prior} onChange={(e) => setPrior(e.target.value)}>
                <option value="">Nessun confronto</option>
                {priorOptions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.period_start} – {s.period_end}, versione {s.version}
                    </option>
                  ))}
              </select>
            </div>
            <button type="submit" disabled={busy || !current}>
              {busy ? "Analisi in corso…" : "Esegui analisi"}
            </button>
          </form>
          {runs.length > 1 && (
            <div className="panel-body hint">
              Analisi precedenti:{" "}
              {runs.slice(0, 6).map((r, n) => (
                <span key={r.id}>
                  {n > 0 && ", "}
                  <button type="button" className="link" onClick={() => void open(r.id)}>
                    {formatDate(r.created_at)}
                  </button>
                </span>
              ))}
            </div>
          )}
        </Panel>
      )}

      {analysis && (
        <>
          {analysis.validation.length > 0 && (
            <p className={analysis.blocked ? "error" : "warn"} role="status">
              {analysis.blocked
                ? "Il prospetto ha errori bloccanti: gli indicatori non sono stati calcolati."
                : `${analysis.validation.length} avvisi del motore sul prospetto.`}
            </p>
          )}

          <div className="kpis">
            {HEADLINE.flatMap((id) => {
              const m = byId.get(id);
              return m
                ? [
                    <button
                      key={id}
                      type="button"
                      className="kpi"
                      onClick={() => showMetric(id)}
                      aria-label={`${m.name}: ${formatMetric(m.value, m.unit)}. Apri l'origine`}
                    >
                      <span className="kpi-label">{m.name}</span>
                      <span className="kpi-value">{formatMetric(m.value, m.unit)}</span>
                      <span className="kpi-foot">{m.formula}</span>
                    </button>,
                  ]
                : [];
            })}
          </div>

          {grouped.map(([family, metrics]) => (
            <Panel key={family} title={family} count={metrics.length}>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Indicatore</th>
                      <th className="num">Valore</th>
                      <th className="col-optional">Stato</th>
                      <th>
                        <span className="visually-hidden">Origine</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {metrics.map((m) => (
                      <tr key={m.metric_id}>
                        <td>
                          <span className="metric-name">{m.name}</span>
                          <span className="metric-id">{m.metric_id}</span>
                          {m.status !== "ok" && m.reasons[0] && (
                            <span className="hint">{m.reasons[0].message}</span>
                          )}
                        </td>
                        <td className="num">{formatMetric(m.value, m.unit)}</td>
                        <td className="col-optional">
                          <span className={`badge metric-${m.status}`}>
                            {m.status === "ok" ? "Calcolato" : "Non calcolabile"}
                          </span>
                        </td>
                        <td className="num">
                          <button
                            type="button"
                            className="secondary small"
                            onClick={() => showMetric(m.metric_id)}
                            aria-label={`Origine di ${m.name}`}
                          >
                            Origine
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          ))}
        </>
      )}

      {sheetMetric && analysis && (
        <OriginSheet
          metric={sheetMetric}
          depth={trail.length}
          prevName={trail.length > 1 ? byId.get(trail[trail.length - 2] ?? "")?.name : undefined}
          byId={byId}
          analysis={analysis}
          details={details}
          tenantId={tenantId}
          onOpen={(id) => setTrail((t) => [...t, id])}
          onBack={() => setTrail((t) => t.slice(0, -1))}
          onClose={() => {
            setTrail([]);
            // Opened from the palette the opener is gone: fall back to the search trigger.
            const el = opener.current;
            (el?.isConnected ? el : document.querySelector<HTMLElement>(".cmd-trigger"))?.focus();
          }}
        />
      )}
    </Shell>
  );
}

function OriginSheet({
  metric,
  depth,
  prevName,
  byId,
  analysis,
  details,
  tenantId,
  onOpen,
  onBack,
  onClose,
}: {
  metric: MetricResult;
  depth: number;
  prevName: string | undefined;
  byId: Map<string, MetricResult>;
  analysis: Analysis;
  details: Record<string, SnapshotDetail>;
  tenantId: string;
  onOpen: (id: string) => void;
  onBack: () => void;
  onClose: () => void;
}) {
  // A native modal dialog: the browser makes the page inert, keeps focus inside and
  // handles Esc (as a cancel event).
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const d = dialog.current;
    if (d && !d.open) d.showModal();
  }, []);

  useEffect(() => {
    heading.current?.focus();
  }, [metric.metric_id]);

  function lineSource(input: MetricInput): {
    value: string | null;
    source: Record<string, string> | undefined;
  } {
    const currentSnap = details[analysis.current_snapshot_id];
    const priorSnap = analysis.prior_snapshot_id ? details[analysis.prior_snapshot_id] : undefined;
    if (input.period === "prior" && priorSnap) {
      return { value: input.value, source: priorSnap.sources[`current:${input.ref}`] };
    }
    const column = input.period === "prior" ? "comparative" : "current";
    return { value: input.value, source: currentSnap?.sources[`${column}:${input.ref}`] };
  }

  return (
    <dialog
      className="sheet"
      aria-labelledby="sheet-title"
      ref={dialog}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === dialog.current) onClose(); // click on the backdrop
      }}
    >
        <div className="sheet-head">
          <div>
            {depth > 1 && (
              <button
                type="button"
                className="link"
                onClick={onBack}
                aria-label={`Indietro a ${prevName ?? "l'indicatore precedente"}`}
              >
                Indietro
              </button>
            )}
            <h2 id="sheet-title" tabIndex={-1} ref={heading}>
              {metric.name}
            </h2>
            <span className="metric-id">{metric.metric_id}</span>
          </div>
          <button
            type="button"
            className="ghost icon-only"
            onClick={onClose}
            aria-label="Chiudi l'origine"
          >
            <Icon name="close" />
          </button>
        </div>
        <div className="sheet-body">
          <span className={`badge metric-${metric.status}`}>
            {metric.status === "ok" ? "Calcolato dal motore" : "Non calcolabile"}
          </span>
          <p className="sheet-value">{formatMetric(metric.value, metric.unit)}</p>
          {metric.reasons.map((r) => (
            <p key={r.code} className="warn">
              {r.message}
            </p>
          ))}
          <p className="section-title">Formula ({analysis.formula_set})</p>
          <div className="formula">{metric.formula}</div>
          {Object.keys(metric.variants).length > 0 && (
            <p className="hint">
              Varianti:{" "}
              {Object.entries(metric.variants)
                .map(([k, v]) => `${k} = ${v}`)
                .join(", ")}
            </p>
          )}
          <p className="section-title">Input e origine</p>
          <ul className="trail">
            {metric.inputs.map((input) => {
              const key = `${input.ref}-${input.period}`;
              const sub = byId.get(input.ref);
              if (sub) {
                return (
                  <li key={key}>
                    <div className="trail-head">
                      <span>
                        {sub.name} <span className="hint">({periodText(input.period)})</span>
                      </span>
                      <strong className="num">{formatMetric(input.value, sub.unit)}</strong>
                    </div>
                    <div>
                      <button type="button" className="link" onClick={() => onOpen(sub.metric_id)}>
                        Apri {sub.name}
                      </button>
                    </div>
                  </li>
                );
              }
              if (LINE_CODE.test(input.ref)) {
                const { source } = lineSource(input);
                return (
                  <li key={key}>
                    <div className="trail-head">
                      <span>
                        Voce <code>{input.ref}</code>{" "}
                        <span className="hint">({periodText(input.period)})</span>
                      </span>
                      <strong className="num">{formatAmount(input.value)} €</strong>
                    </div>
                    <OriginLine source={source} tenantId={tenantId} />
                  </li>
                );
              }
              return (
                <li key={key}>
                  <div className="trail-head">
                    <span>
                      Parametro <code>{input.ref.replace(/^param:/, "")}</code>
                    </span>
                    <strong className="num">{formatPlain(input.value)}</strong>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
    </dialog>
  );
}

function OriginLine({
  source,
  tenantId,
}: {
  source: Record<string, string> | undefined;
  tenantId: string;
}) {
  if (!source) {
    return <span className="hint">Valore dello snapshot confermato (totale o inserimento di prova).</span>;
  }
  // Monospace only for real identifiers (concept and context, sheet and cell).
  let where: React.ReactNode;
  if (source.correction_id) where = "Correzione registrata in revisione";
  else if (source.concept)
    where = (
      <>
        <span className="mono">{source.concept}</span>, contesto{" "}
        <span className="mono">{source.context ?? "—"}</span>
      </>
    );
  else if (source.cell) where = <span className="mono">{`${source.sheet ?? "Bilancio"}!${source.cell}`}</span>;
  else where = "Documento di origine";
  return (
    <>
      <span className="origin">{where}</span>
      {source.document_id && (
        <span>
          <Link href={`/t/${tenantId}/documents/${source.document_id}`}>Apri il documento</Link>
        </span>
      )}
    </>
  );
}

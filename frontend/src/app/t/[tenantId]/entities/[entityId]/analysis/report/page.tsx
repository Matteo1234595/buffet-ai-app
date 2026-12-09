"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { Icon } from "../../../../../../icons";
import { Seal } from "../../../../../../ui";
import {
  type Analysis,
  api,
  ApiError,
  type DocumentDetail,
  type Entity,
  formatAmount,
  formatMetric,
  formatPlain,
  type MetricInput,
  type MetricResult,
  type SnapshotDetail,
  type ValidationItem,
} from "@/lib/api";
import "@/app/report.css";

// The printable "Check-up finanziario" (DESIGN.md §7). It only formats the engine's values:
// no number on this page is computed in the browser (CLAUDE.md §2.3).

// Presentation only: the same grouping as the analysis page (analysis/page.tsx, DESIGN.md §7.4).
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

/** The summary of the report, in this order; each one only if the analysis has it. */
const KEY = [
  "REVENUE", "EBITDA", "EBITDA_MARGIN", "NET_INCOME", "PFN", "PFN_EBITDA", "CURRENT_RATIO", "ROE",
];
const LINE_CODE = /^(SP|CE)\./;
const PERIOD_LABELS: Record<string, string> = {
  current: "Esercizio corrente",
  prior: "Esercizio precedente",
};
const SEVERITY_LABELS: Record<string, string> = {
  error: "Errore",
  warning: "Avviso",
  info: "Informazione",
};
const KIND_TEXT: Record<string, string> = { xbrl: "XBRL", excel_template: "Excel Forge" };

/** A calendar date (YYYY-MM-DD) as Italian text, read as given: no time zone shift. */
function longDate(isoDate: string): string {
  return new Date(`${isoDate.slice(0, 10)}T00:00:00Z`).toLocaleDateString("it-IT", {
    dateStyle: "long",
    timeZone: "UTC",
  });
}

/** A timestamp as an Italian date in the reader's time zone. */
function stampDate(iso: string): string {
  return new Date(iso).toLocaleDateString("it-IT", { dateStyle: "long" });
}

function metricAnchor(id: string): string {
  return `origine-${id.toLowerCase().replace(/_/g, "-")}`;
}

export default function ReportPage() {
  // useSearchParams needs a Suspense boundary for the static shell.
  return (
    <Suspense fallback={<ReportShell status="Caricamento del report…" />}>
      <Report />
    </Suspense>
  );
}

function ReportShell({ status, backHref }: { status: string; backHref?: string }) {
  return (
    <div className="report">
      <div className="report-canvas">
        <div className="report-sheet report-sheet-message" role="status">
          <p>{status}</p>
          {backHref && <Link href={backHref}>Torna alle analisi</Link>}
        </div>
      </div>
    </div>
  );
}

function Report() {
  const { tenantId, entityId } = useParams<{ tenantId: string; entityId: string }>();
  const analysisId = useSearchParams().get("analysis");
  const router = useRouter();
  const backHref = `/t/${tenantId}/entities/${entityId}/analysis`;

  const [entity, setEntity] = useState<Entity | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [snapshots, setSnapshots] = useState<Record<string, SnapshotDetail>>({});
  const [documents, setDocuments] = useState<Record<string, DocumentDetail>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!analysisId) return;
    void (async () => {
      try {
        // The same calls as the analysis page: the entity, the analysis, its snapshots.
        const [e, run] = await Promise.all([
          api.getEntity(tenantId, entityId),
          api.getAnalysis(tenantId, analysisId),
        ]);
        if (run.entity_id !== e.id) throw new ApiError(404, "Analisi non trovata per questa azienda.");
        const ids = [run.current_snapshot_id, run.prior_snapshot_id].filter(
          (s): s is string => s !== null,
        );
        const loaded = await Promise.all(ids.map((s) => api.getSnapshot(tenantId, s)));
        setEntity(e);
        setAnalysis(run);
        setSnapshots(Object.fromEntries(loaded.map((d) => [d.id, d])));
        // The source documents give line labels, corrections and checks. Optional: the
        // report stands without them, so a failure here is not an error of the report.
        const docIds = [
          ...new Set(
            loaded.flatMap((d) =>
              Object.values(d.sources).flatMap((s) => (s.document_id ? [s.document_id] : [])),
            ),
          ),
        ];
        const docs = await Promise.all(
          docIds.map((id) => api.getDocument(tenantId, id).catch(() => null)),
        );
        setDocuments(
          Object.fromEntries(docs.flatMap((d) => (d ? [[d.id, d] as [string, DocumentDetail]] : []))),
        );
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
      }
    })();
  }, [tenantId, entityId, analysisId, router]);

  if (!analysisId) {
    return (
      <ReportShell
        status="Nessuna analisi selezionata: apri il report dalla pagina delle analisi."
        backHref={backHref}
      />
    );
  }
  if (error) return <ReportShell status={error} backHref={backHref} />;
  if (!entity || !analysis) return <ReportShell status="Caricamento del report…" />;

  return (
    <ReportBody
      entity={entity}
      analysis={analysis}
      snapshots={snapshots}
      documents={documents}
      backHref={backHref}
    />
  );
}

function ReportBody({
  entity,
  analysis,
  snapshots,
  documents,
  backHref,
}: {
  entity: Entity;
  analysis: Analysis;
  snapshots: Record<string, SnapshotDetail>;
  documents: Record<string, DocumentDetail>;
  backHref: string;
}) {
  const current = snapshots[analysis.current_snapshot_id];
  const prior = analysis.prior_snapshot_id ? snapshots[analysis.prior_snapshot_id] : undefined;

  const byId = useMemo(
    () => new Map(analysis.results.map((m) => [m.metric_id, m])),
    [analysis],
  );

  const grouped = useMemo(() => {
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

  const key = KEY.flatMap((id) => {
    const m = byId.get(id);
    return m ? [m] : [];
  });

  // The lineage appendix: the key indicators, then every indicator they are built from,
  // down to the statement lines (a walk of the engine's own input lists).
  const lineage = useMemo(() => {
    const seen = new Set<string>();
    const order: MetricResult[] = [];
    const queue = KEY.filter((id) => byId.has(id));
    while (queue.length) {
      const id = queue.shift() as string;
      if (seen.has(id)) continue;
      seen.add(id);
      const m = byId.get(id);
      if (!m) continue;
      order.push(m);
      for (const input of m.inputs) if (byId.has(input.ref) && !seen.has(input.ref)) queue.push(input.ref);
    }
    return order;
  }, [byId]);

  const currentDocs = useMemo(() => {
    if (!current) return [];
    const ids = new Set(
      Object.values(current.sources).flatMap((s) => (s.document_id ? [s.document_id] : [])),
    );
    return [...ids].flatMap((id) => (documents[id] ? [documents[id]] : []));
  }, [current, documents]);

  function lineOrigin(input: MetricInput): {
    source: Record<string, string> | undefined;
    label: string | undefined;
  } {
    // As the analysis page's origin sheet: a prior-period line comes from the prior
    // snapshot's own current column when there is one, else from the comparative column.
    let snap = current;
    let column: "current" | "comparative" = input.period === "prior" ? "comparative" : "current";
    if (input.period === "prior" && prior) {
      snap = prior;
      column = "current";
    }
    const source = snap?.sources[`${column}:${input.ref}`];
    const doc = source?.document_id ? documents[source.document_id] : undefined;
    // A line without a recorded source (a total or a derived line): its label, if any
    // document of the analysed statement lists it.
    const label = (doc ? [doc] : snap === current ? currentDocs : [])
      .flatMap((d) => d.review?.lines ?? [])
      .find((l) => l.code === input.ref && l.column === column)?.label;
    return { source, label };
  }

  const computed = analysis.results.filter((m) => m.status === "ok").length;
  const period = current ? `${longDate(current.period_start)} – ${longDate(current.period_end)}` : "—";
  const title = `Check-up finanziario ${entity.legal_name}${current ? ` ${current.period_end.slice(0, 4)}` : ""}`;

  return (
    <div className="report">
      {/* React 19 hoists it to <head>; the browser proposes it as the PDF file name. */}
      <title>{`${title} – Forge OS`}</title>

      <div className="report-toolbar" role="toolbar" aria-label="Azioni del report">
        <Link href={backHref} className="button secondary">
          Torna alle analisi
        </Link>
        <p className="report-toolbar-hint">
          Nella finestra di stampa scegli “Salva come PDF”.
        </p>
        <button type="button" onClick={() => window.print()}>
          Scarica il PDF
        </button>
      </div>

      <div className="report-canvas">
        <article className="report-sheet" aria-labelledby="report-title">
          {/* ---------- Cover ---------- */}
          <header className="report-cover">
            <div className="report-brand">
              <span className="report-mark">
                <Icon name="logo" size={20} />
              </span>
              <span>
                Forge <span className="report-brand-sub">AI CFO</span>
              </span>
            </div>
            <div className="report-cover-main">
              <div>
                <h1 id="report-title">Check-up finanziario</h1>
                <p className="report-company">{entity.legal_name}</p>
                {(entity.tax_code || entity.legal_form || entity.ateco_code) && (
                  <p className="report-company-ids">
                    {entity.tax_code && <span>Codice fiscale {entity.tax_code}</span>}
                    {entity.legal_form && <span>Forma giuridica {entity.legal_form}</span>}
                    {entity.ateco_code && <span>ATECO {entity.ateco_code}</span>}
                  </p>
                )}
              </div>
              {current && (
                <div className="report-seal">
                  <Seal
                    snapshotId={current.id}
                    version={current.version}
                    confirmedAt={current.confirmed_at}
                  />
                </div>
              )}
            </div>
            <dl className="report-meta">
              <div>
                <dt>Esercizio</dt>
                <dd>{period}</dd>
              </div>
              <div>
                <dt>Analisi del</dt>
                <dd>{stampDate(analysis.created_at)}</dd>
              </div>
              <div>
                <dt>Confronto</dt>
                <dd>
                  {prior
                    ? `Con l'esercizio ${longDate(prior.period_start)} – ${longDate(prior.period_end)}`
                    : "Nessuno"}
                </dd>
              </div>
              <div>
                <dt>Formule</dt>
                <dd>{analysis.formula_set}</dd>
              </div>
              <div>
                <dt>Indicatori calcolati</dt>
                <dd>
                  {computed} su {analysis.results.length}
                </dd>
              </div>
            </dl>
            <p className="report-cover-note">
              Analisi descrittiva dei dati del bilancio confermato. Non è consulenza finanziaria, né
              un giudizio sul merito di credito, né un’attestazione: vedi le avvertenze in fondo.
            </p>
          </header>

          {analysis.blocked && (
            <p className="report-notice report-notice-danger">
              Il prospetto ha errori bloccanti: il motore non ha calcolato gli indicatori.
            </p>
          )}

          {/* ---------- Summary ---------- */}
          <section className="report-section" aria-labelledby="r-sintesi">
            <h2 id="r-sintesi">Sintesi</h2>
            {key.length > 0 ? (
              <dl className="report-kpis">
                {key.map((m) => (
                  <div key={m.metric_id} className="report-kpi">
                    <dt>{m.name}</dt>
                    <dd className="report-kpi-value">
                      {m.status === "ok" ? formatMetric(m.value, m.unit) : "Non calcolabile"}
                    </dd>
                    {m.status !== "ok" && m.reasons[0] && (
                      <dd className="report-kpi-reason">{m.reasons[0].message}</dd>
                    )}
                  </div>
                ))}
              </dl>
            ) : (
              <p className="report-muted">L’analisi non contiene gli indicatori di sintesi.</p>
            )}
            <p className="report-muted">
              Valori calcolati dal motore Forge sul prospetto confermato; l’origine di ciascuno è
              nell’appendice “Origine degli indicatori di sintesi”.
            </p>
          </section>

          {/* ---------- Indicators by family ---------- */}
          <section className="report-section" aria-labelledby="r-famiglie">
            <h2 id="r-famiglie">Indicatori per famiglia</h2>
            {grouped.map(([family, metrics]) => (
              <section key={family} className="report-family" aria-label={family}>
                <h3>{family}</h3>
                <table className="report-table">
                  <thead>
                    <tr>
                      <th scope="col">Indicatore e formula</th>
                      <th scope="col" className="report-num">
                        Valore
                      </th>
                      <th scope="col" className="report-col-status">
                        Stato
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {metrics.map((m) => (
                      <tr key={m.metric_id} className={m.status === "ok" ? undefined : "report-row-nc"}>
                        <th scope="row">
                          <span className="report-metric-name">{m.name}</span>
                          <span className="report-formula">{m.formula}</span>
                        </th>
                        <td className="report-num">
                          {m.status === "ok" ? formatMetric(m.value, m.unit) : "—"}
                        </td>
                        <td className="report-col-status">
                          {m.status === "ok" ? (
                            <span className="report-status report-status-ok">Calcolato</span>
                          ) : (
                            <>
                              <span className="report-status report-status-nc">Non calcolabile</span>
                              {m.reasons.map((r, n) => (
                                <span key={`${r.code}-${n}`} className="report-reason">
                                  {r.message}
                                </span>
                              ))}
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            ))}
          </section>

          {/* ---------- Statement checks ---------- */}
          <section className="report-section" aria-labelledby="r-verifica">
            <h2 id="r-verifica">Verifica del prospetto</h2>
            {current ? (
              <dl className="report-facts">
                <div>
                  <dt>Prospetto</dt>
                  <dd>
                    Snapshot confermato, versione {current.version}, confermato il{" "}
                    {stampDate(current.confirmed_at)}
                  </dd>
                </div>
                <div>
                  <dt>Identificativo</dt>
                  <dd>
                    <code>{current.id}</code>
                  </dd>
                </div>
                <div>
                  <dt>Schema e origine</dt>
                  <dd>
                    Bilancio {current.schema}, da file {KIND_TEXT[current.source_kind] ?? current.source_kind}
                    {current.complete ? "" : " (prospetto incompleto)"}
                  </dd>
                </div>
                {currentDocs.map((d) => (
                  <div key={d.id}>
                    <dt>Documento</dt>
                    <dd>{d.original_name}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="report-muted">Il prospetto confermato non è disponibile.</p>
            )}

            <h3>Controlli all’estrazione</h3>
            <Checks
              items={currentDocs.flatMap((d) => d.extraction?.validation ?? [])}
              empty={
                currentDocs.length
                  ? "Nessun controllo segnalato all’estrazione."
                  : "Dettaglio non disponibile."
              }
            />

            <h3>Correzioni registrate prima della conferma</h3>
            <Corrections docs={currentDocs} />

            <h3>Controlli aperti alla conferma e avvisi del motore</h3>
            <Checks
              items={[
                ...currentDocs.flatMap((d) => d.review?.validation ?? []),
                ...analysis.validation,
              ]}
              empty="Nessun controllo aperto sul prospetto confermato e nessun avviso del motore."
            />
          </section>

          {/* ---------- Lineage appendix ---------- */}
          <section className="report-section report-appendix" aria-labelledby="r-origine">
            <h2 id="r-origine">Origine degli indicatori di sintesi</h2>
            <p className="report-muted">
              Per ogni indicatore di sintesi: la formula, gli input e la loro origine nel prospetto
              confermato (voce di bilancio, concetto XBRL o cella Excel, oppure correzione
              registrata). Gli input che sono altri indicatori sono descritti più sotto.
            </p>
            {lineage.map((m) => (
              <section
                key={m.metric_id}
                id={metricAnchor(m.metric_id)}
                className="report-origin"
                aria-labelledby={`${metricAnchor(m.metric_id)}-t`}
              >
                <div className="report-origin-head">
                  <h3 id={`${metricAnchor(m.metric_id)}-t`}>{m.name}</h3>
                  <span className="report-origin-value">
                    {m.status === "ok" ? formatMetric(m.value, m.unit) : "Non calcolabile"}
                  </span>
                </div>
                <p className="report-formula report-formula-block">{m.formula}</p>
                {m.reasons.map((r, n) => (
                  <p key={`${r.code}-${n}`} className="report-reason">
                    {r.message}
                  </p>
                ))}
                {m.inputs.length > 0 ? (
                  <table className="report-table report-table-origin">
                    <thead>
                      <tr>
                        <th scope="col">Input</th>
                        <th scope="col" className="report-num">
                          Valore
                        </th>
                        <th scope="col">Origine</th>
                      </tr>
                    </thead>
                    <tbody>
                      {m.inputs.map((input) => (
                        <OriginRow
                          key={`${input.ref}-${input.period}`}
                          input={input}
                          sub={byId.get(input.ref)}
                          showPeriod={prior !== undefined || input.period !== "current"}
                          lineOrigin={lineOrigin}
                        />
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="report-muted">Il motore non riporta input per questo indicatore.</p>
                )}
              </section>
            ))}
          </section>

          {/* ---------- Disclaimer ---------- */}
          <section className="report-section report-disclaimer" aria-labelledby="r-avvertenze">
            <h2 id="r-avvertenze">Avvertenze</h2>
            <p>
              Questo report descrive i dati del bilancio confermato. L’analisi è descrittiva e
              deterministica: gli indicatori sono calcolati dal motore Forge con il set di formule{" "}
              {analysis.formula_set}, senza stime né valutazioni soggettive.
            </p>
            <p>
              Il report non costituisce consulenza finanziaria o di investimento, non è un giudizio
              sul merito di credito o sulla solvibilità dell’azienda e non è un’attestazione o una
              certificazione del bilancio.
            </p>
            <p>Le definizioni degli indicatori sono in attesa di validazione professionale.</p>
            <dl className="report-facts report-facts-small">
              <div>
                <dt>Analisi</dt>
                <dd>
                  <code>{analysis.id}</code>
                </dd>
              </div>
              <div>
                <dt>Impronta delle formule</dt>
                <dd>
                  <code>{analysis.formula_set_digest}</code>
                </dd>
              </div>
              <div>
                <dt>Impronta del motore</dt>
                <dd>
                  <code>{analysis.engine_sources_sha256}</code>
                </dd>
              </div>
              <div>
                <dt>Impronta dei parametri</dt>
                <dd>
                  <code>{analysis.parameters_hash}</code>
                </dd>
              </div>
            </dl>
          </section>
        </article>
      </div>
    </div>
  );
}

function OriginRow({
  input,
  sub,
  showPeriod,
  lineOrigin,
}: {
  input: MetricInput;
  sub: MetricResult | undefined;
  showPeriod: boolean;
  lineOrigin: (input: MetricInput) => {
    source: Record<string, string> | undefined;
    label: string | undefined;
  };
}) {
  const period = showPeriod ? (
    <span className="report-period">{PERIOD_LABELS[input.period] ?? input.period}</span>
  ) : null;

  if (sub) {
    return (
      <tr>
        <th scope="row">
          <span className="report-metric-name">{sub.name}</span>
          {period}
        </th>
        <td className="report-num">{formatMetric(input.value, sub.unit)}</td>
        <td>
          Indicatore del motore,{" "}
          <a href={`#${metricAnchor(sub.metric_id)}`}>vedi {sub.name}</a>
        </td>
      </tr>
    );
  }

  if (LINE_CODE.test(input.ref)) {
    const { source, label } = lineOrigin(input);
    return (
      <tr className={source?.correction_id ? "report-row-corrected" : undefined}>
        <th scope="row">
          <span className="report-metric-name">{label ?? "Voce di bilancio"}</span>
          <code className="report-code">{input.ref}</code>
          {period}
        </th>
        <td className="report-num">{formatAmount(input.value)} €</td>
        <td>
          <SourceText source={source} />
        </td>
      </tr>
    );
  }

  return (
    <tr>
      <th scope="row">
        <span className="report-metric-name">Parametro</span>
        <code className="report-code">{input.ref.replace(/^param:/, "")}</code>
        {period}
      </th>
      <td className="report-num">{formatPlain(input.value)}</td>
      <td>Parametro dell’analisi</td>
    </tr>
  );
}

function SourceText({ source }: { source: Record<string, string> | undefined }) {
  if (!source) return <>Valore dello snapshot confermato (totale o inserimento di prova)</>;
  // Monospace only for real identifiers (concept and context, sheet and cell).
  if (source.correction_id) return <>Correzione registrata in revisione</>;
  if (source.concept)
    return (
      <>
        Concetto XBRL <code className="report-code">{source.concept}</code>, contesto{" "}
        <code className="report-code">{source.context ?? "—"}</code>
      </>
    );
  if (source.cell)
    return (
      <>
        Cella Excel <code className="report-code">{`${source.sheet ?? "Bilancio"}!${source.cell}`}</code>
      </>
    );
  return <>Documento di origine</>;
}

function Checks({ items, empty }: { items: ValidationItem[]; empty: string }) {
  if (!items.length) return <p className="report-muted">{empty}</p>;
  return (
    <table className="report-table">
      <thead>
        <tr>
          <th scope="col">Controllo</th>
          <th scope="col">Esito</th>
          <th scope="col">Descrizione</th>
        </tr>
      </thead>
      <tbody>
        {items.map((v, n) => (
          <tr key={`${v.code}-${v.statement}-${n}`}>
            <th scope="row">
              <code className="report-code">{v.code}</code>
            </th>
            <td>{SEVERITY_LABELS[v.severity] ?? v.severity}</td>
            <td>{v.message}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Corrections({ docs }: { docs: DocumentDetail[] }) {
  const rows = docs.flatMap((d) =>
    (d.review?.corrections ?? []).map((c) => ({
      c,
      line: d.review?.lines.find((l) => l.code === c.code && l.column === c.column),
    })),
  );
  if (!docs.length) return <p className="report-muted">Dettaglio non disponibile.</p>;
  if (!rows.length) return <p className="report-muted">Nessuna correzione: il prospetto è quello estratto.</p>;
  return (
    <table className="report-table">
      <thead>
        <tr>
          <th scope="col">Voce</th>
          <th scope="col" className="report-num">
            Valore estratto
          </th>
          <th scope="col" className="report-num">
            Valore registrato
          </th>
          <th scope="col">Motivazione</th>
          <th scope="col">Data</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ c, line }) => (
          <tr key={c.id} className="report-row-corrected">
            <th scope="row">
              <span className="report-metric-name">{line?.label ?? "Voce di bilancio"}</span>
              <code className="report-code">{c.code}</code>
              {c.column === "comparative" && <span className="report-period">Colonna comparativa</span>}
            </th>
            <td className="report-num">
              {line === undefined
                ? "—"
                : line.extracted_value !== null
                  ? `${formatAmount(line.extracted_value)} €`
                  : "Assente"}
            </td>
            <td className="report-num">{c.value === null ? "Voce rimossa" : `${formatAmount(c.value)} €`}</td>
            <td>{c.reason}</td>
            <td>{stampDate(c.created_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

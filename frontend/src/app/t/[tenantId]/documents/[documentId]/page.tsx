"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Shell } from "../../../../Shell";
import { type PaletteItem, usePaletteItems } from "../../../../palette";
import { formatDate, PageHeader, Panel, Seal, Skeleton, StatusBadge } from "../../../../ui";
import {
  api,
  ApiError,
  type DocumentDetail,
  type Entity,
  formatAmount,
  KIND_LABELS,
  type ReviewLine,
  type Snapshot,
} from "@/lib/api";

type Column = "current" | "comparative";

const COLUMNS: Column[] = ["current", "comparative"];
const COLUMN_LABELS: Record<Column, string> = {
  current: "Esercizio",
  comparative: "Esercizio precedente",
};

const SEVERITY_LABELS: Record<string, string> = {
  error: "Errore",
  warning: "Avviso",
  info: "Nota",
};

const MONEY = /^-?(0|[1-9][0-9]{0,17})(\.[0-9]{1,2})?$/;

const EMPTY_FORM = { column: "current" as Column, code: "", value: "", remove: false, reason: "" };

/** Margin marks of the working paper (DESIGN.md §2.1). */
type Mark = { glyph: string; label: string; kind: string };
const MARKS = {
  extracted: { glyph: "✓", label: "estratta dalla fonte", kind: "m-extracted" },
  corrected: { glyph: "Δ", label: "corretta in revisione", kind: "m-corrected" },
  added: { glyph: "+", label: "aggiunta in revisione", kind: "m-added" },
  flagged: { glyph: "!", label: "citata in un'anomalia", kind: "m-flagged" },
} satisfies Record<string, Mark>;

function source(line: ReviewLine): string {
  const ref = line.source_ref;
  if (!ref) return "aggiunta in revisione";
  if (ref.cell) return `${ref.sheet ?? ""}!${ref.cell}`;
  if (ref.concept) return ref.concept;
  return "—";
}

/** Italian input ("1.234,56") or plain ("1234.56") to the API format, or null. */
function toApiAmount(raw: string): string | null {
  let text = raw.trim().replace(/\s/g, "").replace("−", "-");
  if (text.includes(",")) text = text.replace(/\./g, "").replace(",", ".");
  return MONEY.test(text) ? text : null;
}

/** Plain API amount to the Italian input format ("1234.5" → "1.234,50"). */
function toInputAmount(value: string): string {
  return formatAmount(value).replace("−", "-");
}

function rowId(column: string, code: string): string {
  return `line-${column}-${code.replace(/[^A-Za-z0-9_-]/g, "_")}`;
}

export default function DocumentPage() {
  const { tenantId, documentId } = useParams<{ tenantId: string; documentId: string }>();
  const router = useRouter();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [entity, setEntity] = useState<Entity | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [column, setColumn] = useState<Column>("current");
  const [form, setForm] = useState(EMPTY_FORM);
  const [amountError, setAmountError] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  // Corrections the user had seen when a confirmation was refused because the review
  // changed meanwhile: the others are highlighted (review M3 closing F-09 b).
  const [seenCorrections, setSeenCorrections] = useState<Set<string> | null>(null);
  const [justConfirmed, setJustConfirmed] = useState(false);
  const amountInput = useRef<HTMLInputElement>(null);
  // Focus moves after React has rendered the form (enabled input, aria-invalid set).
  const pendingFocus = useRef<"focus" | "select" | null>(null);
  const tabRefs = useRef<Record<Column, HTMLButtonElement | null>>({
    current: null,
    comparative: null,
  });

  const fail = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
    },
    [router],
  );

  const load = useCallback(async (clearError = false) => {
    try {
      const detail = await api.getDocument(tenantId, documentId);
      if (clearError) setError(null);
      setDoc(detail);
      const owner = await api.getEntity(tenantId, detail.entity_id);
      setEntity(owner);
      if (detail.snapshot_id) {
        const list = await api.listSnapshots(tenantId, detail.entity_id);
        setSnapshot(list.find((s) => s.id === detail.snapshot_id) ?? null);
      }
    } catch (err) {
      fail(err);
    }
  }, [tenantId, documentId, fail]);

  useEffect(() => {
    void load();
  }, [load]);

  const pending = doc?.status === "uploaded" || doc?.status === "extracting";
  useEffect(() => {
    if (!pending) return;
    // At most 5 minutes of polling per page view (review M3.4 F-08).
    let ticks = 0;
    const timer = setInterval(() => {
      ticks += 1;
      if (ticks > 150) clearInterval(timer);
      else void load(true);
    }, 2000);
    return () => clearInterval(timer);
  }, [pending, load]);

  // The row reached with "Vai alla voce" or just corrected flashes once.
  useEffect(() => {
    if (!flash) return;
    const target = document.getElementById(flash);
    target?.scrollIntoView({ block: "center" });
    target?.focus({ preventScroll: true });
    const timer = setTimeout(() => setFlash(null), 700);
    return () => clearTimeout(timer);
  }, [flash, column]);

  useEffect(() => {
    const how = pendingFocus.current;
    if (!how || !amountInput.current) return;
    pendingFocus.current = null;
    amountInput.current.focus();
    if (how === "select") amountInput.current.select();
  }, [form, amountError]);

  const review = doc?.review;
  const extraction = doc?.extraction;
  const underReview = doc?.status === "needs_review" || doc?.status === "needs_confirmation";
  const editable = entity?.access_level === "write" && underReview;
  const hasComparative = review?.lines.some((l) => l.column === "comparative") ?? false;
  // If the last comparative line is removed, the table falls back to the current year.
  const shown: Column = hasComparative ? column : "current";
  const lines = review?.lines.filter((l) => l.column === shown) ?? [];

  const flagged = useMemo(
    () => new Set(review?.validation.flatMap((v) => v.refs) ?? []),
    [review],
  );
  const errors = review?.validation.filter((v) => v.severity === "error").length ?? 0;
  const warnings = review?.validation.filter((v) => v.severity === "warning").length ?? 0;

  const paletteItems = useMemo<PaletteItem[]>(
    () =>
      (review?.lines ?? []).map((l) => ({
        id: `line:${l.column}:${l.code}`,
        group: `Voci, ${COLUMN_LABELS[l.column].toLowerCase()}`,
        label: l.label,
        hint: l.code,
        icon: "line",
        run: () => {
          setColumn(l.column);
          setFlash(rowId(l.column, l.code));
        },
      })),
    [review],
  );
  usePaletteItems(paletteItems);

  function markOf(line: ReviewLine): Mark {
    if (flagged.has(line.code)) return MARKS.flagged;
    if (line.extracted_value === null) return MARKS.added;
    if (line.corrected) return MARKS.corrected;
    return MARKS.extracted;
  }

  function goTo(code: string) {
    const target =
      review?.lines.find((l) => l.code === code && l.column === column) ??
      review?.lines.find((l) => l.code === code);
    if (!target) {
      // A line the statement does not have yet: prepare its correction.
      setForm({ ...EMPTY_FORM, column, code });
      pendingFocus.current = "focus";
      return;
    }
    setColumn(target.column);
    setFlash(rowId(target.column, target.code));
  }

  function edit(line: ReviewLine) {
    setForm({
      column: line.column,
      code: line.code,
      value: toInputAmount(line.value),
      remove: false,
      reason: "",
    });
    setAmountError(null);
    pendingFocus.current = "select";
  }

  function onTabKey(event: React.KeyboardEvent, current: Column) {
    let next: Column;
    if (event.key === "Home") next = "current";
    else if (event.key === "End") next = "comparative";
    else if (event.key === "ArrowRight" || event.key === "ArrowLeft")
      next = current === "current" ? "comparative" : "current";
    else return;
    event.preventDefault();
    setColumn(next);
    tabRefs.current[next]?.focus();
  }

  async function submitCorrection(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    const value = form.remove ? null : toApiAmount(form.value);
    if (!form.remove && value === null) {
      setAmountError("Importo non valido: al massimo 2 decimali, per esempio 1.234,56 o -500.");
      pendingFocus.current = "focus";
      return;
    }
    setAmountError(null);
    setBusy(true);
    try {
      const updated = await api.correct(tenantId, documentId, {
        column: form.column,
        code: form.code.trim(),
        value,
        reason: form.reason.trim(),
      });
      setDoc(updated);
      setSeenCorrections(null);
      const corrected = form;
      setForm(EMPTY_FORM);
      setNotice("Correzione registrata. Il report anomalie è stato ricalcolato.");
      if (!corrected.remove) {
        setColumn(corrected.column);
        setFlash(rowId(corrected.column, corrected.code.trim()));
      }
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!review) return;
    if (!window.confirm("Confermare il prospetto? Lo snapshot confermato non è più modificabile."))
      return;
    setBusy(true);
    setError(null);
    try {
      await api.confirm(tenantId, documentId, review.token);
      setNotice("Prospetto confermato: ora è disponibile per le analisi.");
      setSeenCorrections(null);
      setJustConfirmed(true);
      await load();
    } catch (err) {
      fail(err);
      if (err instanceof ApiError && err.code === "review_changed") {
        setSeenCorrections(new Set(review.corrections.map((c) => c.id)));
        setNotice(
          "Il prospetto è cambiato mentre lo rivedevi: controlla le correzioni evidenziate prima di confermare di nuovo.",
        );
      }
      await load();
    } finally {
      setBusy(false);
    }
  }

  async function reject(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.reject(tenantId, documentId, rejectReason.trim());
      setRejectReason("");
      setNotice("Documento rifiutato.");
      await load();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  const meta = doc
    ? [
        { label: "Formato", value: KIND_LABELS[doc.kind] },
        ...(extraction?.period_start
          ? [
              {
                label: "Esercizio",
                value: `${extraction.period_start} – ${extraction.period_end}`,
              },
              { label: "Schema", value: extraction.schema ?? "—" },
            ]
          : []),
        { label: "Caricato", value: formatDate(doc.uploaded_at) },
      ]
    : undefined;

  const confirmedSeal = doc?.status === "confirmed" && doc.snapshot_id && (
    <>
      <Link
        className="button secondary"
        href={`/t/${tenantId}/entities/${doc.entity_id}/analysis`}
      >
        Apri le analisi
      </Link>
      <Seal
        snapshotId={doc.snapshot_id}
        version={snapshot?.version}
        confirmedAt={snapshot?.confirmed_at}
        stamp={justConfirmed}
      />
    </>
  );

  const tally = { extracted: 0, corrected: 0, added: 0, flagged: 0 };
  for (const l of lines) {
    const m = markOf(l);
    if (m === MARKS.flagged) tally.flagged += 1;
    else if (m === MARKS.added) tally.added += 1;
    else if (m === MARKS.corrected) tally.corrected += 1;
    else tally.extracted += 1;
  }

  return (
    <Shell
      nav={{
        tenantId,
        entity: entity ? { id: entity.id, name: entity.legal_name } : undefined,
        current: entity ? `/t/${tenantId}/entities/${entity.id}` : undefined,
      }}
    >
      <PageHeader
        crumbs={[
          { label: "Organizzazioni", href: "/tenants" },
          { label: "Aziende", href: `/t/${tenantId}/entities` },
          ...(doc && entity
            ? [{ label: entity.legal_name, href: `/t/${tenantId}/entities/${doc.entity_id}` }]
            : []),
          { label: doc?.original_name ?? "Documento" },
        ]}
        title={doc?.original_name ?? "Documento"}
        badge={doc && <StatusBadge status={doc.status} />}
        actions={confirmedSeal}
        meta={meta}
      />

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div role="status" aria-live="polite">
        {notice && <p className="notice">{notice}</p>}
      </div>
      {!doc && !error && (
        <section className="panel">
          <Skeleton rows={6} />
        </section>
      )}
      {pending && (
        <p className="info" role="status">
          Estrazione in corso: la pagina si aggiorna da sola.
        </p>
      )}

      {extraction?.outcome === "failed" && (
        <Panel title="File non accettato">
          <div className="panel-body">
            <p>
              Motivo: <code>{extraction.error_code}</code>. Correggi il file e caricalo di nuovo
              dalla pagina dell&apos;azienda.
            </p>
          </div>
        </Panel>
      )}

      {review && (
        <div className={editable ? "review-layout has-aside" : "review-layout"}>
          <div className="review-main">
            <Panel
              title="Stato della verifica"
              count={`${lines.length} voci, ${COLUMN_LABELS[shown].toLowerCase()}`}
            >
              <div className="panel-body verify">
                <div
                  className="verify-bar"
                  role="img"
                  aria-label={`Voci nell'ordine del prospetto: ${tally.extracted} estratte, ${tally.corrected} corrette, ${tally.added} aggiunte, ${tally.flagged} citate in anomalie.`}
                >
                  {lines.map((l) => (
                    <i
                      key={rowId(l.column, l.code)}
                      className={`${markOf(l).kind}${l.total ? " total" : ""}`}
                      title={`${l.code} ${l.label}`}
                    />
                  ))}
                </div>
                <dl className="verify-stats">
                  {(
                    [
                      ["extracted", "estratte dalla fonte"],
                      ["corrected", "corrette"],
                      ["added", "aggiunte"],
                      ["flagged", "in anomalia"],
                    ] as const
                  ).map(([k, label]) => (
                    <div key={k}>
                      <span className={`swatch ${MARKS[k].kind}`} aria-hidden="true" />
                      <dt>{label}</dt>
                      <dd>{tally[k]}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </Panel>
            <Panel
              title="Report anomalie"
              count={review.validation.length === 0 ? "nessuna" : review.validation.length}
            >
              {review.validation.length === 0 && (
                <p className="empty">Nessuna anomalia: i controlli del motore sono superati.</p>
              )}
              {review.validation.length > 0 && (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Gravità</th>
                        <th>Controllo</th>
                        <th>Descrizione</th>
                        <th>Voci</th>
                      </tr>
                    </thead>
                    <tbody>
                      {review.validation.map((v, n) => (
                        <tr key={`${v.code}-${n}`}>
                          <td>
                            <span className={`badge severity-${v.severity}`}>
                              {SEVERITY_LABELS[v.severity] ?? v.severity}
                            </span>
                          </td>
                          <td>
                            <code>{v.code}</code>
                          </td>
                          <td className="message">{v.message}</td>
                          <td>
                            {v.refs.map((ref) => (
                              <div key={ref}>
                                <button
                                  type="button"
                                  className="link"
                                  onClick={() => goTo(ref)}
                                  aria-label={`Vai alla voce ${ref}`}
                                >
                                  {ref}
                                </button>
                              </div>
                            ))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>

            {extraction && extraction.issues.length > 0 && (
              <Panel title="Segnalazioni dell'estrazione" count={extraction.issues.length}>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Gravità</th>
                        <th>Codice</th>
                        <th>Posizione</th>
                      </tr>
                    </thead>
                    <tbody>
                      {extraction.issues.map((i, n) => (
                        <tr key={`${i.code}-${i.location}-${n}`}>
                          <td>
                            <span className={`badge severity-${i.severity}`}>
                              {SEVERITY_LABELS[i.severity] ?? i.severity}
                            </span>
                          </td>
                          <td>
                            <code>{i.code}</code>
                          </td>
                          <td className="source">{i.location || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            )}

            <Panel
              title="Voci del prospetto"
              count={lines.length}
              actions={
                hasComparative && (
                  <div className="tabs" role="tablist" aria-label="Colonna del prospetto">
                    {COLUMNS.map((c) => (
                      <button
                        key={c}
                        ref={(el) => {
                          tabRefs.current[c] = el;
                        }}
                        type="button"
                        role="tab"
                        id={`tab-${c}`}
                        aria-selected={shown === c}
                        aria-controls="lines-table"
                        tabIndex={shown === c ? 0 : -1}
                        onClick={() => setColumn(c)}
                        onKeyDown={(e) => onTabKey(e, c)}
                      >
                        {COLUMN_LABELS[c]}
                      </button>
                    ))}
                  </div>
                )
              }
            >
              <div className="panel-body legend" aria-hidden="true">
                {Object.values(MARKS).map((m) => (
                  <span key={m.kind}>
                    <b className={m.kind}>{m.glyph}</b> {m.label}
                  </span>
                ))}
              </div>
              <div
                className="table-scroll"
                id="lines-table"
                role={hasComparative ? "tabpanel" : undefined}
                aria-labelledby={hasComparative ? `tab-${shown}` : undefined}
              >
                <table className="numeric">
                  <thead>
                    <tr>
                      <th>
                        <span className="visually-hidden">Segno</span>
                      </th>
                      <th className="col-code">Codice</th>
                      <th>Voce</th>
                      <th className="num">Importo</th>
                      <th className="col-source">Origine</th>
                      {editable && (
                        <th className="col-action">
                          <span className="visually-hidden">Azioni</span>
                        </th>
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {lines.map((l) => {
                      const mark = markOf(l);
                      const id = rowId(l.column, l.code);
                      const classes = [
                        l.corrected ? "corrected" : "",
                        l.total ? "total" : "",
                        flash === id ? "flash" : "",
                      ]
                        .filter(Boolean)
                        .join(" ");
                      return (
                        <tr key={id} id={id} className={classes} tabIndex={-1}>
                          <td className={`mark ${mark.kind}`}>
                            <span aria-hidden="true">{mark.glyph}</span>
                            <span className="visually-hidden">{mark.label}</span>
                          </td>
                          <td className="code col-code">
                            <code>{l.code}</code>
                          </td>
                          <td className="voce">
                            {l.label}
                            <span className="code-line">
                              <code>{l.code}</code>
                            </span>
                            <span className="source-line" title={source(l)}>
                              {source(l)}
                            </span>
                            {editable && (
                              <button
                                type="button"
                                className="secondary small row-action"
                                onClick={() => edit(l)}
                                aria-label={`Correggi ${l.code}`}
                              >
                                Correggi
                              </button>
                            )}
                          </td>
                          <td className="num">
                            {formatAmount(l.value)}
                            {l.corrected && l.extracted_value !== null && (
                              <div className="was">estratto {formatAmount(l.extracted_value)}</div>
                            )}
                          </td>
                          <td className="source col-source" title={source(l)}>
                            <span className="clip">{source(l)}</span>
                          </td>
                          {editable && (
                            <td className="col-action">
                              <button
                                type="button"
                                className="secondary small"
                                onClick={() => edit(l)}
                                aria-label={`Correggi ${l.code}`}
                              >
                                Correggi
                              </button>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {review.removed.length > 0 && (
                <div className="panel-body hint">
                  Voci rimosse in revisione:{" "}
                  {review.removed.map((r) => (
                    <code key={r}>{r}</code>
                  ))}
                </div>
              )}
            </Panel>

            {review.corrections.length > 0 && (
              <Panel title="Correzioni registrate" count={review.corrections.length}>
                <div className="table-scroll">
                  <table className="numeric">
                    <thead>
                      <tr>
                        <th>Quando</th>
                        <th>Voce</th>
                        <th className="num">Nuovo importo</th>
                        <th>Motivazione</th>
                      </tr>
                    </thead>
                    <tbody>
                      {review.corrections.map((c) => {
                        const isNew = seenCorrections !== null && !seenCorrections.has(c.id);
                        return (
                        <tr key={c.id} className={isNew ? "changed" : undefined}>
                          <td>
                            {formatDate(c.created_at)}
                            {isNew && <span className="badge new-mark">nuova</span>}
                          </td>
                          <td className="code">
                            <code>{c.code}</code>
                            {c.column === "comparative" ? " esercizio precedente" : ""}
                          </td>
                          <td className="num">
                            {c.value === null ? "rimossa" : formatAmount(c.value)}
                          </td>
                          <td className="reason">{c.reason}</td>
                        </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </Panel>
            )}
          </div>

          {editable && (
            <aside className="review-aside" aria-label="Pannello di revisione">
              <Panel title="Pannello di revisione">
                <div className="panel-body">
                  <div className="counts">
                    <span className={`badge ${errors ? "severity-error" : "plain"}`}>
                      {errors} {errors === 1 ? "errore bloccante" : "errori bloccanti"}
                    </span>
                    <span className={`badge ${warnings ? "severity-warning" : "plain"}`}>
                      {warnings} {warnings === 1 ? "avviso" : "avvisi"}
                    </span>
                  </div>
                  <form onSubmit={submitCorrection} id="correction">
                    <h2 className="visually-hidden">Correzione</h2>
                    <div className="row">
                      <div className="field">
                        <label htmlFor="c-column">Colonna</label>
                        <select
                          id="c-column"
                          value={form.column}
                          onChange={(e) => setForm({ ...form, column: e.target.value as Column })}
                        >
                          <option value="current">{COLUMN_LABELS.current}</option>
                          <option value="comparative">{COLUMN_LABELS.comparative}</option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="c-code">Codice della voce</label>
                        <input
                          id="c-code"
                          className="mono"
                          value={form.code}
                          placeholder="es. SP.C.II.5ter.E"
                          onChange={(e) => setForm({ ...form, code: e.target.value })}
                          required
                        />
                      </div>
                    </div>
                    <div className="field">
                      <label htmlFor="c-value">Importo</label>
                      <input
                        id="c-value"
                        ref={amountInput}
                        className="amount"
                        value={form.value}
                        inputMode="decimal"
                        placeholder="es. 1.234,56"
                        disabled={form.remove}
                        aria-invalid={amountError ? true : undefined}
                        aria-describedby={amountError ? "c-value-error" : undefined}
                        onChange={(e) => setForm({ ...form, value: e.target.value })}
                      />
                      {amountError && (
                        <p className="field-error" id="c-value-error" role="alert">
                          {amountError}
                        </p>
                      )}
                    </div>
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={form.remove}
                        onChange={(e) => setForm({ ...form, remove: e.target.checked })}
                      />
                      Rimuovi la voce dal prospetto
                    </label>
                    <div className="field">
                      <label htmlFor="c-reason">Motivazione</label>
                      <input
                        id="c-reason"
                        value={form.reason}
                        maxLength={500}
                        placeholder="es. ripartizione dalla nota integrativa"
                        aria-describedby="c-hint"
                        onChange={(e) => setForm({ ...form, reason: e.target.value })}
                        required
                      />
                    </div>
                    <p className="hint" id="c-hint">
                      Motivazione di almeno 3 caratteri. Registrata nell&apos;audit con il valore
                      precedente e il nuovo; l&apos;estrazione originale resta invariata.
                    </p>
                    <div className="actions">
                      <button
                        type="submit"
                        disabled={busy || form.code.trim() === "" || form.reason.trim().length < 3}
                      >
                        Registra correzione
                      </button>
                      {(form.code || form.value || form.reason) && (
                        <button
                          type="button"
                          className="ghost"
                          onClick={() => {
                            setForm(EMPTY_FORM);
                            setAmountError(null);
                          }}
                        >
                          Annulla
                        </button>
                      )}
                    </div>
                  </form>
                </div>
              </Panel>

              <Panel title="Decisione">
                <div className="panel-body">
                  <p className="hint">
                    La conferma crea lo snapshot immutabile su cui si eseguono le analisi. Il
                    rifiuto è definitivo.
                  </p>
                  <div className="actions">
                    <button
                      type="button"
                      disabled={busy || doc?.status !== "needs_confirmation"}
                      aria-describedby={errors > 0 ? "confirm-hint" : undefined}
                      onClick={() => void confirm()}
                    >
                      Conferma e crea lo snapshot
                    </button>
                  </div>
                  {errors > 0 && (
                    <p className="hint after" id="confirm-hint">
                      Prima risolvi {errors === 1 ? "l'errore bloccante" : `${errors} errori bloccanti`}.
                    </p>
                  )}
                </div>
                <form onSubmit={reject} className="panel-body">
                  <div className="field">
                    <label htmlFor="r-reason">Motivo del rifiuto</label>
                    <input
                      id="r-reason"
                      value={rejectReason}
                      maxLength={500}
                      aria-describedby="r-hint"
                      onChange={(e) => setRejectReason(e.target.value)}
                    />
                  </div>
                  <p className="hint" id="r-hint">
                    Almeno 3 caratteri.
                  </p>
                  <div className="actions">
                    <button
                      type="submit"
                      className="danger"
                      disabled={busy || rejectReason.trim().length < 3}
                    >
                      Rifiuta il documento
                    </button>
                  </div>
                </form>
              </Panel>
            </aside>
          )}
        </div>
      )}
    </Shell>
  );
}

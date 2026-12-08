"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "../../../../Shell";
import {
  api,
  ApiError,
  type DocumentDetail,
  formatAmount,
  KIND_LABELS,
  type ReviewLine,
  STATUS_LABELS,
} from "@/lib/api";

type Column = "current" | "comparative";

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

export default function DocumentPage() {
  const { tenantId, documentId } = useParams<{ tenantId: string; documentId: string }>();
  const router = useRouter();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [canWrite, setCanWrite] = useState(false);
  const [column, setColumn] = useState<Column>("current");
  const [form, setForm] = useState(EMPTY_FORM);
  const [rejectReason, setRejectReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const fail = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
    },
    [router],
  );

  const load = useCallback(async () => {
    try {
      const detail = await api.getDocument(tenantId, documentId);
      setDoc(detail);
      const entity = await api.getEntity(tenantId, detail.entity_id);
      setCanWrite(entity.access_level === "write");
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
      else void load();
    }, 2000);
    return () => clearInterval(timer);
  }, [pending, load]);

  const underReview = doc?.status === "needs_review" || doc?.status === "needs_confirmation";
  const editable = canWrite && underReview;
  const lines = doc?.review?.lines.filter((l) => l.column === column) ?? [];
  const hasComparative = doc?.review?.lines.some((l) => l.column === "comparative") ?? false;

  function edit(line: ReviewLine) {
    setForm({ column: line.column, code: line.code, value: line.value, remove: false, reason: "" });
    document.getElementById("correction")?.scrollIntoView({ behavior: "smooth" });
  }

  async function submitCorrection(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    const value = form.remove ? null : toApiAmount(form.value);
    if (!form.remove && value === null) {
      setError("Importo non valido: usa al massimo 2 decimali, per esempio 1.234,56 o -500.");
      return;
    }
    setBusy(true);
    try {
      const updated = await api.correct(tenantId, documentId, {
        column: form.column,
        code: form.code.trim(),
        value,
        reason: form.reason.trim(),
      });
      setDoc(updated);
      setForm(EMPTY_FORM);
      setNotice("Correzione registrata. Il report anomalie è stato ricalcolato.");
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!window.confirm("Confermare il prospetto? Lo snapshot confermato non è più modificabile."))
      return;
    setBusy(true);
    setError(null);
    try {
      if (!doc?.review) return;
      await api.confirm(tenantId, documentId, doc.review.token);
      setNotice("Prospetto confermato: ora è disponibile per le analisi.");
      await load();
    } catch (err) {
      fail(err);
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

  const extraction = doc?.extraction;
  const review = doc?.review;

  return (
    <Shell>
      <div className="breadcrumb">
        {doc && <Link href={`/t/${tenantId}/entities/${doc.entity_id}`}>← Azienda</Link>}
      </div>
      <h1>{doc?.original_name ?? "Documento"}</h1>
      {doc && (
        <p className="subtitle">
          <span className={`badge status-${doc.status}`}>{STATUS_LABELS[doc.status]}</span>
          {" · "}
          {KIND_LABELS[doc.kind]}
          {extraction?.period_start && (
            <>
              {" · "}esercizio {extraction.period_start} – {extraction.period_end}
              {" · "}schema {extraction.schema}
            </>
          )}
        </p>
      )}

      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      {!doc && !error && <p className="empty">Caricamento…</p>}
      {pending && <p className="empty">Estrazione in corso: la pagina si aggiorna da sola.</p>}

      {doc?.status === "confirmed" && doc.snapshot_id && (
        <div className="card">
          <h2>Prospetto confermato</h2>
          <p>
            Snapshot <code>{doc.snapshot_id}</code>: valori immutabili, ciascuno collegato alla
            cella, al concetto XBRL o alla correzione da cui proviene.
          </p>
        </div>
      )}

      {extraction?.outcome === "failed" && (
        <div className="card">
          <h2>File non accettato</h2>
          <p>
            Motivo: <code>{extraction.error_code}</code>. Correggi il file e caricalo di nuovo.
          </p>
        </div>
      )}

      {extraction && extraction.issues.length > 0 && (
        <div className="card">
          <h2>Segnalazioni dell&apos;estrazione</h2>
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
      )}

      {review && (
        <div className="card">
          <h2>Report anomalie</h2>
          {review.validation.length === 0 && <p className="empty">Nessuna anomalia rilevata.</p>}
          {review.blocking && (
            <p className="hint">
              Ci sono errori bloccanti: correggi le voci indicate prima di confermare.
            </p>
          )}
          {review.validation.length > 0 && (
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
                    <td>{v.message}</td>
                    <td className="refs">{v.refs.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {review && (
        <div className="card">
          <h2>Voci del prospetto</h2>
          {hasComparative && (
            <div className="tabs" role="tablist">
              {(["current", "comparative"] as Column[]).map((c) => (
                <button
                  key={c}
                  type="button"
                  role="tab"
                  aria-selected={column === c}
                  className={column === c ? "" : "secondary"}
                  onClick={() => setColumn(c)}
                >
                  {COLUMN_LABELS[c]}
                </button>
              ))}
            </div>
          )}
          <table className="numeric">
            <thead>
              <tr>
                <th>Codice</th>
                <th>Voce</th>
                <th className="num">Importo</th>
                <th>Origine</th>
                {editable && <th />}
              </tr>
            </thead>
            <tbody>
              {lines.map((l) => (
                <tr key={`${l.column}-${l.code}`} className={l.corrected ? "corrected" : ""}>
                  <td>
                    <code>{l.code}</code>
                  </td>
                  <td>{l.label}</td>
                  <td className="num">
                    {formatAmount(l.value)}
                    {l.corrected && (
                      <div className="was">estratto: {formatAmount(l.extracted_value)}</div>
                    )}
                  </td>
                  <td className="hint source" title={source(l)}>
                    {source(l)}
                  </td>
                  {editable && (
                    <td>
                      <button type="button" className="secondary small" onClick={() => edit(l)}>
                        Correggi
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          {review.removed.length > 0 && (
            <p className="hint">Voci rimosse in revisione: {review.removed.join(", ")}</p>
          )}
        </div>
      )}

      {review && editable && (
        <div className="card" id="correction">
          <h2>Correzione</h2>
          <p className="hint">
            Ogni correzione richiede una motivazione ed è registrata nel registro di audit con
            il valore precedente e quello nuovo. L&apos;estrazione originale resta invariata.
          </p>
          <form onSubmit={submitCorrection}>
            <div className="row">
              <div>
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
              <div>
                <label htmlFor="c-code">Codice della voce</label>
                <input
                  id="c-code"
                  value={form.code}
                  placeholder="es. SP.C.II.5ter.E"
                  onChange={(e) => setForm({ ...form, code: e.target.value })}
                  required
                />
              </div>
              <div>
                <label htmlFor="c-value">Importo</label>
                <input
                  id="c-value"
                  value={form.value}
                  inputMode="decimal"
                  placeholder="es. 1.234,56"
                  disabled={form.remove}
                  onChange={(e) => setForm({ ...form, value: e.target.value })}
                />
              </div>
            </div>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={form.remove}
                onChange={(e) => setForm({ ...form, remove: e.target.checked })}
              />
              Rimuovi la voce dal prospetto
            </label>
            <label htmlFor="c-reason">Motivazione</label>
            <input
              id="c-reason"
              value={form.reason}
              maxLength={500}
              placeholder="es. ripartizione dalla nota integrativa"
              onChange={(e) => setForm({ ...form, reason: e.target.value })}
              required
            />
            <div className="actions">
              <button
                type="submit"
                disabled={busy || form.code.trim() === "" || form.reason.trim().length < 3}
              >
                Registra correzione
              </button>
            </div>
          </form>
        </div>
      )}

      {review && review.corrections.length > 0 && (
        <div className="card">
          <h2>Correzioni registrate</h2>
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
              {review.corrections.map((c) => (
                <tr key={c.id}>
                  <td>{new Date(c.created_at).toLocaleString("it-IT")}</td>
                  <td>
                    <code>{c.code}</code> {c.column === "comparative" ? "(prec.)" : ""}
                  </td>
                  <td className="num">{c.value === null ? "rimossa" : formatAmount(c.value)}</td>
                  <td>{c.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {review && editable && (
        <div className="card">
          <h2>Conferma o rifiuto</h2>
          <p className="hint">
            La conferma crea lo snapshot immutabile su cui si eseguono le analisi; è possibile
            solo senza errori bloccanti. Il rifiuto è definitivo.
          </p>
          <div className="actions">
            <button
              type="button"
              disabled={busy || doc?.status !== "needs_confirmation"}
              onClick={() => void confirm()}
            >
              Conferma il prospetto
            </button>
          </div>
          <form onSubmit={reject}>
            <label htmlFor="r-reason">Motivo del rifiuto</label>
            <input
              id="r-reason"
              value={rejectReason}
              maxLength={500}
              onChange={(e) => setRejectReason(e.target.value)}
            />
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
        </div>
      )}
    </Shell>
  );
}

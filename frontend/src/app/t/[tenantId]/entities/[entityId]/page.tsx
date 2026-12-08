"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Shell } from "../../../../Shell";
import {
  api,
  ApiError,
  type Entity,
  KIND_LABELS,
  type Snapshot,
  type SourceDocument,
  STATUS_LABELS,
  uploadType,
} from "@/lib/api";

const PENDING = new Set(["uploaded", "extracting"]);

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" });
}

export default function EntityPage() {
  const { tenantId, entityId } = useParams<{ tenantId: string; entityId: string }>();
  const router = useRouter();
  const [entity, setEntity] = useState<Entity | null>(null);
  const [docs, setDocs] = useState<SourceDocument[] | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const fail = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
    },
    [router],
  );

  const load = useCallback(async () => {
    try {
      const [e, d, s] = await Promise.all([
        api.getEntity(tenantId, entityId),
        api.listDocuments(tenantId, entityId),
        api.listSnapshots(tenantId, entityId),
      ]);
      setEntity(e);
      setDocs(d);
      setSnapshots(s);
    } catch (err) {
      fail(err);
    }
  }, [tenantId, entityId, fail]);

  useEffect(() => {
    void load();
  }, [load]);

  // While a document is being extracted, refresh the list every 2 seconds.
  const pending = docs?.some((d) => PENDING.has(d.status)) ?? false;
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

  async function upload(event: React.FormEvent) {
    event.preventDefault();
    if (!file) return;
    const type = uploadType(file.name);
    if (!type) {
      setError("Formato non accettato: carica un file .xlsx del modello Forge o un'istanza XBRL (.xbrl, .xml).");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.uploadDocument(tenantId, entityId, file, type);
      setFile(null);
      if (input.current) input.current.value = "";
      await load();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  async function downloadTemplate() {
    try {
      const blob = await api.excelTemplate(tenantId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "forge-bilancio-v1.xlsx";
      link.click();
      // Revoked after the browser has started the download (review M3.4 F-08).
      setTimeout(() => URL.revokeObjectURL(url), 30_000);
    } catch (err) {
      fail(err);
    }
  }

  const canWrite = entity?.access_level === "write";

  return (
    <Shell>
      <div className="breadcrumb">
        <Link href={`/t/${tenantId}/entities`}>← Aziende</Link>
      </div>
      <h1>{entity?.legal_name ?? "Azienda"}</h1>
      <p className="subtitle">
        Bilanci caricati, revisione e conferma
        {entity && (
          <>
            {" · "}chiusura esercizio {entity.fiscal_year_end}
          </>
        )}
      </p>

      {error && <p className="error" role="alert">{error}</p>}

      {canWrite && (
        <div className="card">
          <h2>Carica un bilancio</h2>
          <p className="hint">
            File Excel compilato sul modello Forge (<code>.xlsx</code>) oppure istanza XBRL del
            bilancio depositato (<code>.xbrl</code>, <code>.xml</code>, tassonomia PCI
            2018-11-04). Massimo 20 MB; solo dati sintetici in questo ambiente.
          </p>
          <form onSubmit={upload}>
            <label htmlFor="file">File del bilancio</label>
            <input
              id="file"
              ref={input}
              type="file"
              accept=".xlsx,.xbrl,.xml"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <div className="actions">
              <button type="submit" disabled={busy || !file}>
                {busy ? "Caricamento…" : "Carica"}
              </button>
              <button type="button" className="secondary" onClick={() => void downloadTemplate()}>
                Scarica il modello Excel
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="card">
        <h2>Documenti</h2>
        {docs === null && !error && <p className="empty">Caricamento…</p>}
        {docs !== null && docs.length === 0 && <p className="empty">Nessun documento caricato.</p>}
        {docs !== null && docs.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>File</th>
                <th>Formato</th>
                <th>Caricato</th>
                <th>Stato</th>
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td>
                    <Link href={`/t/${tenantId}/documents/${d.id}`}>{d.original_name}</Link>
                  </td>
                  <td>{KIND_LABELS[d.kind]}</td>
                  <td>{formatDate(d.uploaded_at)}</td>
                  <td>
                    <span className={`badge status-${d.status}`}>{STATUS_LABELS[d.status]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <h2>Prospetti confermati</h2>
        {snapshots.length === 0 && (
          <p className="empty">
            Nessun prospetto confermato: le analisi sono possibili solo dopo la conferma di un
            documento.
          </p>
        )}
        {snapshots.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Esercizio</th>
                <th>Versione</th>
                <th>Schema</th>
                <th>Origine</th>
                <th>Confermato</th>
              </tr>
            </thead>
            <tbody>
              {snapshots.map((s) => (
                <tr key={s.id}>
                  <td>
                    {s.period_start} – {s.period_end}
                  </td>
                  <td>v{s.version}</td>
                  <td>{s.schema}</td>
                  <td>{s.source_kind}</td>
                  <td>{formatDate(s.confirmed_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Shell>
  );
}

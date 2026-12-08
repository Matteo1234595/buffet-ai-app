"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Shell } from "../../../../Shell";
import { formatDate, PageHeader, Panel, Seal, Skeleton, StatusBadge } from "../../../../ui";
import {
  api,
  ApiError,
  type DocumentStatus,
  type Entity,
  KIND_LABELS,
  type Snapshot,
  type SourceDocument,
  uploadType,
} from "@/lib/api";

const PENDING = new Set(["uploaded", "extracting"]);

// Work queue: what needs the user first (DESIGN.md §7.5).
const QUEUE_ORDER: Record<DocumentStatus, number> = {
  needs_review: 0,
  needs_confirmation: 1,
  extracting: 2,
  uploaded: 3,
  confirmed: 4,
  rejected: 5,
};

const SOURCE_LABELS: Record<string, string> = {
  excel: "Excel",
  xbrl: "XBRL",
  manual: "Inserimento di prova",
  pdf: "PDF",
};

export default function EntityPage() {
  const { tenantId, entityId } = useParams<{ tenantId: string; entityId: string }>();
  const router = useRouter();
  const [entity, setEntity] = useState<Entity | null>(null);
  const [docs, setDocs] = useState<SourceDocument[] | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[] | null>(null);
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

  const load = useCallback(async (clearError = false) => {
    try {
      const [e, d, s] = await Promise.all([
        api.getEntity(tenantId, entityId),
        api.listDocuments(tenantId, entityId),
        api.listSnapshots(tenantId, entityId),
      ]);
      setEntity(e);
      setDocs(d);
      setSnapshots(s);
      if (clearError) setError(null);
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
      else void load(true);
    }, 2000);
    return () => clearInterval(timer);
  }, [pending, load]);

  const queue = useMemo(
    () =>
      [...(docs ?? [])].sort(
        (a, b) =>
          QUEUE_ORDER[a.status] - QUEUE_ORDER[b.status] ||
          b.uploaded_at.localeCompare(a.uploaded_at),
      ),
    [docs],
  );
  const toDo = queue.filter((d) => d.status === "needs_review" || d.status === "needs_confirmation");

  async function upload(event: React.FormEvent) {
    event.preventDefault();
    if (!file) return;
    const type = uploadType(file.name);
    if (!type) {
      setError(
        "Formato non accettato: carica un file .xlsx del modello Forge o un'istanza XBRL (.xbrl, .xml).",
      );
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
  const meta = entity
    ? [
        { label: "Chiusura esercizio", value: entity.fiscal_year_end },
        ...(entity.tax_code ? [{ label: "Codice fiscale", value: entity.tax_code }] : []),
        ...(entity.ateco_code ? [{ label: "ATECO", value: entity.ateco_code }] : []),
        { label: "Accesso", value: canWrite ? "Scrittura" : "Lettura" },
      ]
    : undefined;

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
          { label: entity?.legal_name ?? "Azienda" },
        ]}
        title={entity?.legal_name ?? "Azienda"}
        meta={meta}
        actions={
          snapshots !== null &&
          snapshots.length > 0 && (
            <Link className="button" href={`/t/${tenantId}/entities/${entityId}/analysis`}>
              Apri le analisi
            </Link>
          )
        }
      />

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {canWrite && (
        <Panel title="Carica un bilancio">
          <form onSubmit={upload} className="panel-body">
            <p className="hint">
              Modello Excel Forge (<code>.xlsx</code>) oppure istanza XBRL del bilancio
              depositato (<code>.xbrl</code>, <code>.xml</code>, tassonomia PCI 2018-11-04).
              Massimo 20 MB; in questo ambiente solo dati sintetici.
            </p>
            <div className="upload-row">
              <div className="field">
                <label htmlFor="file">File del bilancio</label>
                <input
                  id="file"
                  ref={input}
                  type="file"
                  accept=".xlsx,.xbrl,.xml"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                />
              </div>
              <button type="submit" disabled={busy || !file}>
                {busy ? "Caricamento…" : "Carica"}
              </button>
              <button type="button" className="secondary" onClick={() => void downloadTemplate()}>
                Scarica il modello Excel
              </button>
            </div>
          </form>
        </Panel>
      )}

      <Panel
        title="Documenti"
        count={
          docs === null
            ? undefined
            : toDo.length > 0
              ? `${toDo.length} da lavorare su ${docs.length}`
              : docs.length
        }
      >
        {docs === null && !error && <Skeleton />}
        {docs !== null && docs.length === 0 && (
          <p className="empty">
            Nessun documento caricato.
            {canWrite ? " Carica un bilancio Excel o XBRL per iniziare la revisione." : ""}
          </p>
        )}
        {docs !== null && docs.length > 0 && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Stato</th>
                  <th>File</th>
                  <th className="col-optional">Formato</th>
                  <th>Caricato</th>
                </tr>
              </thead>
              <tbody>
                {queue.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <StatusBadge status={d.status} />
                    </td>
                    <td className="file">
                      <Link href={`/t/${tenantId}/documents/${d.id}`}>{d.original_name}</Link>
                    </td>
                    <td className="col-optional">{KIND_LABELS[d.kind]}</td>
                    <td>{formatDate(d.uploaded_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="Prospetti confermati" count={snapshots?.length || undefined}>
        {snapshots === null && !error && <Skeleton rows={2} />}
        {snapshots !== null && snapshots.length === 0 && (
          <p className="empty">
            Nessun prospetto confermato. Le analisi partono da un prospetto confermato: rivedi e
            conferma un documento.
          </p>
        )}
        {snapshots !== null && snapshots.length > 0 && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Esercizio</th>
                  <th>Sigillo</th>
                  <th className="col-optional">Schema</th>
                  <th className="col-optional">Origine</th>
                  <th>Confermato il</th>
                </tr>
              </thead>
              <tbody>
                {snapshots.map((s) => (
                  <tr key={s.id}>
                    <td className="period">
                      <span>{s.period_start}</span> – <span>{s.period_end}</span>
                    </td>
                    <td>
                      <Seal snapshotId={s.id} version={s.version} small />
                    </td>
                    <td className="col-optional">{s.schema}</td>
                    <td className="col-optional">{SOURCE_LABELS[s.source_kind] ?? s.source_kind}</td>
                    <td>{formatDate(s.confirmed_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </Shell>
  );
}

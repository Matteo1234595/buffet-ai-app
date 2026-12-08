"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "../../../Shell";
import { PageHeader, Panel, Skeleton } from "../../../ui";
import { api, ApiError, type Entity, type Me, ROLE_LABELS } from "@/lib/api";

const EMPTY_FORM = { legal_name: "", tax_code: "", legal_form: "", ateco_code: "", fiscal_year_end: "" };

export default function EntitiesPage() {
  const { tenantId } = useParams<{ tenantId: string }>();
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [entities, setEntities] = useState<Entity[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const fail = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
    },
    [router],
  );

  const load = useCallback(async () => {
    // Profile first: the organisation name and role stay visible even when the entity
    // list is refused (e.g. MFA required for the role).
    try {
      setMe(await api.me());
      const page = await api.listEntities(tenantId);
      setEntities(page.items);
      setCursor(page.next_cursor);
    } catch (err) {
      fail(err);
    }
  }, [tenantId, fail]);

  useEffect(() => {
    void load();
  }, [load]);

  async function loadMore() {
    if (!cursor) return;
    try {
      const page = await api.listEntities(tenantId, cursor);
      setEntities((prev) => [...(prev ?? []), ...page.items]);
      setCursor(page.next_cursor);
    } catch (err) {
      fail(err);
    }
  }

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    // Optional fields are sent only when filled: no silent defaults (CLAUDE.md §2.2).
    const body = Object.fromEntries(
      Object.entries(form)
        .map(([k, v]) => [k, v.trim()] as const)
        .filter(([, v]) => v !== ""),
    );
    try {
      const created = await api.createEntity(tenantId, body);
      setEntities((prev) => [...(prev ?? []), created]);
      setForm(EMPTY_FORM);
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  const membership = me?.memberships.find((m) => m.tenant_id === tenantId);
  const canCreate = membership && ["owner", "admin", "analyst"].includes(membership.role);

  return (
    <Shell nav={{ tenantId }}>
      <PageHeader
        crumbs={[{ label: "Organizzazioni", href: "/tenants" }, { label: membership?.tenant_name ?? "Aziende" }]}
        title={membership?.tenant_name ?? "Aziende analizzate"}
        badge={
          membership && <span className="badge plain">{ROLE_LABELS[membership.role]}</span>
        }
        lede="Aziende analizzate"
      />

      {error && entities === null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {entities === null && !error && (
        <section className="panel">
          <Skeleton />
        </section>
      )}

      {entities !== null && (
        <Panel title="Elenco aziende" count={entities.length}>
          {entities.length === 0 && (
            <p className="empty">
              Nessuna azienda visibile. Gli Analyst vedono solo le aziende assegnate
              {canCreate ? "; aggiungine una qui sotto." : "."}
            </p>
          )}
          {entities.length > 0 && (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Ragione sociale</th>
                    <th>Codice fiscale</th>
                    <th>Forma</th>
                    <th>ATECO</th>
                    <th>Chiusura esercizio</th>
                    <th>Accesso</th>
                  </tr>
                </thead>
                <tbody>
                  {entities.map((e) => (
                    <tr key={e.id}>
                      <td>
                        <Link href={`/t/${tenantId}/entities/${e.id}`}>
                          <strong>{e.legal_name}</strong>
                        </Link>
                      </td>
                      <td className="mono">{e.tax_code ?? "—"}</td>
                      <td>{e.legal_form ?? "—"}</td>
                      <td className="mono">{e.ateco_code ?? "—"}</td>
                      <td>{e.fiscal_year_end}</td>
                      <td>
                        <span className={`badge ${e.access_level}`}>
                          {e.access_level === "write" ? "Scrittura" : "Lettura"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {cursor && (
            <div className="panel-body">
              <button type="button" className="secondary" onClick={() => void loadMore()}>
                Carica altre aziende
              </button>
            </div>
          )}
        </Panel>
      )}

      {canCreate && entities !== null && (
        <Panel title="Nuova azienda">
          <form onSubmit={create} className="panel-body">
            <div className="field">
              <label htmlFor="legal_name">Ragione sociale *</label>
              <input
                id="legal_name"
                value={form.legal_name}
                maxLength={300}
                onChange={(e) => setForm({ ...form, legal_name: e.target.value })}
                required
              />
            </div>
            <div className="row">
              <div className="field">
                <label htmlFor="tax_code">Codice fiscale / P.IVA</label>
                <input
                  id="tax_code"
                  value={form.tax_code}
                  maxLength={32}
                  onChange={(e) => setForm({ ...form, tax_code: e.target.value })}
                />
              </div>
              <div className="field">
                <label htmlFor="legal_form">Forma giuridica</label>
                <input
                  id="legal_form"
                  value={form.legal_form}
                  maxLength={50}
                  placeholder="srl, spa…"
                  onChange={(e) => setForm({ ...form, legal_form: e.target.value })}
                />
              </div>
              <div className="field">
                <label htmlFor="ateco_code">Codice ATECO</label>
                <input
                  id="ateco_code"
                  value={form.ateco_code}
                  placeholder="25.62"
                  onChange={(e) => setForm({ ...form, ateco_code: e.target.value })}
                />
              </div>
              <div className="field">
                <label htmlFor="fiscal_year_end">Chiusura esercizio (MM-GG) *</label>
                <input
                  id="fiscal_year_end"
                  value={form.fiscal_year_end}
                  placeholder="es. 12-31"
                  pattern="((01|03|05|07|08|10|12)-(0[1-9]|[12][0-9]|3[01])|(04|06|09|11)-(0[1-9]|[12][0-9]|30)|02-(0[1-9]|1[0-9]|2[0-8]))"
                  title="Formato MM-GG di una data valida, es. 12-31 (fine febbraio: 02-28)"
                  onChange={(e) => setForm({ ...form, fiscal_year_end: e.target.value })}
                  required
                />
              </div>
            </div>
            {error && entities !== null && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <div className="actions">
              <button
                type="submit"
                disabled={busy || form.legal_name.trim() === "" || form.fiscal_year_end.trim() === ""}
              >
                Aggiungi azienda
              </button>
            </div>
          </form>
        </Panel>
      )}
      {error && entities !== null && !canCreate && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </Shell>
  );
}

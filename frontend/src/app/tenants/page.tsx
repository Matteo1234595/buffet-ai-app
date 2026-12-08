"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "../Shell";
import { PageHeader, Panel, Skeleton } from "../ui";
import { api, ApiError, type Me, ROLE_LABELS } from "@/lib/api";

export default function TenantsPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setMe(await api.me());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
    }
  }, [router]);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const tenant = await api.createTenant(name.trim());
      router.push(`/t/${tenant.id}/entities`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Errore imprevisto.");
      setBusy(false);
    }
  }

  return (
    <Shell>
      <PageHeader
        title="Organizzazioni"
        lede="Scegli lo studio o l'azienda su cui lavorare."
      />
      <Panel title="Le tue organizzazioni" count={me ? me.memberships.length : undefined}>
        {me === null && !error && <Skeleton rows={3} />}
        {me !== null && me.memberships.length === 0 && (
          <p className="empty">Non appartieni ancora a nessuna organizzazione: creane una qui sotto.</p>
        )}
        {me !== null && me.memberships.length > 0 && (
          <ul className="list">
            {me.memberships.map((m) => (
              <li key={m.tenant_id}>
                <div>
                  <Link href={`/t/${m.tenant_id}/entities`}>
                    <strong>{m.tenant_name}</strong>
                  </Link>
                </div>
                <span className="badge plain">{ROLE_LABELS[m.role] ?? m.role}</span>
              </li>
            ))}
          </ul>
        )}
      </Panel>
      <Panel title="Nuova organizzazione">
        <form onSubmit={create} className="panel-body">
          <div className="field">
            <label htmlFor="tenant-name">Nome</label>
            <input
              id="tenant-name"
              value={name}
              maxLength={200}
              onChange={(e) => setName(e.target.value)}
              placeholder="FORGE-TEST Studio Rossi & Associati"
              required
            />
          </div>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <div className="actions">
            <button type="submit" disabled={busy || name.trim() === ""}>
              Crea organizzazione
            </button>
            <span className="hint">Ne diventi Owner; serve l&apos;autenticazione a più fattori.</span>
          </div>
        </form>
      </Panel>
    </Shell>
  );
}

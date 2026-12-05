"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Shell } from "../Shell";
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
      <h1>Organizzazioni</h1>
      <p className="subtitle">Scegli lo studio o l&apos;azienda su cui lavorare.</p>
      <div className="card">
        <h2>Le tue organizzazioni</h2>
        {me === null && !error && <p className="empty">Caricamento…</p>}
        {me !== null && me.memberships.length === 0 && (
          <p className="empty">Non appartieni ancora a nessuna organizzazione: creane una.</p>
        )}
        {me !== null && me.memberships.length > 0 && (
          <ul className="tenant-list">
            {me.memberships.map((m) => (
              <li key={m.tenant_id}>
                <div>
                  <strong>{m.tenant_name}</strong>{" "}
                  <span className="badge">{ROLE_LABELS[m.role] ?? m.role}</span>
                </div>
                <Link href={`/t/${m.tenant_id}/entities`}>Apri →</Link>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="card">
        <h2>Nuova organizzazione</h2>
        <form onSubmit={create}>
          <label htmlFor="tenant-name">Nome</label>
          <input
            id="tenant-name"
            value={name}
            maxLength={200}
            onChange={(e) => setName(e.target.value)}
            placeholder="FORGE-TEST Studio Rossi & Associati"
            required
          />
          <div className="actions">
            <button type="submit" disabled={busy || name.trim() === ""}>
              Crea organizzazione
            </button>
            <span className="hint">Diventerai Owner (MFA richiesta).</span>
          </div>
        </form>
        {error && <p className="error">{error}</p>}
      </div>
    </Shell>
  );
}

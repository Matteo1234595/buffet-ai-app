"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { logout, setDevToken, startOidcLogin } from "@/lib/auth";
import { authMode, oidcConfigured } from "@/lib/config";

export default function LoginPage() {
  const router = useRouter();
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const mode = authMode();

  async function devLogin(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setDevToken(token);
    try {
      await api.me(); // verifies the token against the API before continuing
      router.replace("/tenants");
    } catch (err) {
      await logout();
      setError(err instanceof ApiError ? err.message : "Accesso non riuscito.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="card">
        <h1>Forge OS</h1>
        <p className="subtitle">Accedi per analizzare le aziende del tuo studio.</p>
        {mode === "oidc" ? (
          <>
            <button type="button" disabled={!oidcConfigured()} onClick={() => void startOidcLogin()}>
              Accedi con il provider di identità
            </button>
            {!oidcConfigured() && (
              <p className="error">
                Provider di identità non configurato (NEXT_PUBLIC_OIDC_AUTHORITY,
                NEXT_PUBLIC_OIDC_CLIENT_ID). La scelta dell&apos;IdP è la decisione D-08.
              </p>
            )}
          </>
        ) : (
          <form onSubmit={devLogin}>
            <p className="hint">
              <strong>Accesso di sviluppo (solo locale).</strong> Genera un token con{" "}
              <code>make token SUBJECT=FORGE-TEST-alice MFA=1</code> e incollalo qui.
            </p>
            <label htmlFor="token">Token di sviluppo</label>
            <textarea
              id="token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="eyJ…"
              required
            />
            <div className="actions">
              <button type="submit" disabled={busy || token.trim() === ""}>
                Accedi
              </button>
            </div>
            {error && <p className="error">{error}</p>}
          </form>
        )}
      </div>
    </div>
  );
}

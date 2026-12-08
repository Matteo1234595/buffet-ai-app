"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { logout, setDevToken, startOidcLogin } from "@/lib/auth";
import { authMode, oidcConfigured } from "@/lib/config";
import { Icon } from "../icons";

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
    <main className="login-page">
      <title>Accesso – Forge OS</title>
      <div className="login-wrap">
      <section className="panel">
        <div className="panel-body">
          <span className="brand-mark">
            <Icon name="logo" size={22} />
          </span>
          <h1>Forge OS</h1>
          <p className="lede">
            Bilanci verificati voce per voce, analisi con l&apos;origine di ogni numero.
          </p>
        </div>
        <div className="panel-body">
          {mode === "oidc" ? (
            <>
              <button
                type="button"
                disabled={!oidcConfigured()}
                onClick={() => void startOidcLogin()}
              >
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
              <p className="warn">
                Accesso di sviluppo, solo in locale. Genera un token con{" "}
                <code>make token SUBJECT=FORGE-TEST-alice MFA=1</code> e incollalo qui.
              </p>
              <div className="field">
                <label htmlFor="token">Token di sviluppo</label>
                <textarea
                  id="token"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="eyJ…"
                  required
                />
              </div>
              {error && (
                <p className="error" role="alert">
                  {error}
                </p>
              )}
              <div className="actions">
                <button type="submit" disabled={busy || token.trim() === ""}>
                  {busy ? "Verifica in corso…" : "Accedi"}
                </button>
              </div>
            </form>
          )}
        </div>
      </section>
      </div>
    </main>
  );
}

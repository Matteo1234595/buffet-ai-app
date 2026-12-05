# Dipendenze — Schede di verifica (CLAUDE.md §5)

| Versione | 1.0 (M1) | Data | 2026-12-05 |
|---|---|---|---|

**Stato approvazione:**
- Dipendenze Python dirette di M1: approvate dal fondatore in blocco il 2026-12-05 ("Approvo in blocco").
- Voci ⚠ (psycopg LGPL-3.0, cryptography, cffi): approvate il 2026-12-05 ("approvo dipendenze").
- Dipendenze npm del frontend (§6): approvate il 2026-12-05 ("procedi e mostrami anche anteprima", in risposta alla richiesta di approvazione del §6.3), inclusa la presa d'atto del §6.2.

Legenda: [F] fatto verificato in sessione · [I] ipotesi o valutazione · [V] da verificare.

## 1. Verifiche eseguite il 2026-12-05 [F]
- `pip-audit --skip-editable` sull'ambiente completo (runtime + dev, 70 pacchetti): **nessuna vulnerabilità nota**.
- Licenze lette dai metadati dei pacchetti installati (`License-Expression`/classifier).
- Tutte le versioni dirette sono pinnate in `backend/pyproject.toml`. Il lockfile con hash delle transitive è previsto in M7 (vedi §5).

## 2. Dipendenze runtime dirette

| Pacchetto | Versione | Scopo | Alternative considerate | Licenza | Superficie |
|---|---|---|---|---|---|
| fastapi | 0.165.1 | Framework HTTP, OpenAPI automatico (serve a ISO-05) | Starlette nudo (più codice), Django (troppo pesante), nessuna dipendenza (non realistico) | MIT | Puro Python; porta starlette, pydantic |
| uvicorn | 0.55.0 | Server ASGI | hypercorn, granian | BSD-3-Clause | Puro Python (senza extra `[standard]`) |
| pydantic | 2.14.4 | Validazione input API (`extra=forbid`) | attrs + validazione manuale | MIT | `pydantic_core` contiene codice nativo (Rust) |
| sqlalchemy | 2.1.10 | Engine, pool e SQL testuale parametrizzato (niente ORM nel dominio) | psycopg diretto (si perdono pool e integrazione Alembic) | MIT | Estensioni C opzionali |
| alembic | 1.20.1 | Migrazioni versionate | SQL manuale con tabella di versione | MIT | Porta Mako (template) |
| psycopg[binary] | 3.3.9 | Driver PostgreSQL | psycopg2 (in manutenzione ridotta), asyncpg (non supporta SQLAlchemy sync) | ⚠ **LGPL-3.0-only** | `psycopg-binary` include libpq compilata |
| pyjwt[crypto] | 2.15.1 | Verifica JWT OIDC (RS256/ES256), client JWKS | authlib (più ampio), python-jose (manutenzione discontinua [I]) | MIT | Extra `crypto` porta cryptography |

### 2.1 Nota su psycopg (LGPL-3.0) ⚠
- **Fatto:** LGPL-3.0 non è nella lista ammessa di CLAUDE.md §5, quindi serve approvazione esplicita.
- **Valutazione [I]:** il rischio è basso. Psycopg è usato come libreria dinamica, non modificato, non incorporato staticamente. Gli obblighi LGPL (possibilità di sostituire la libreria, avviso di licenza) si rispettano installandolo come pacchetto separato. Per un SaaS non distribuito ai clienti l'obbligo di distribuzione di fatto non scatta.
- **Alternativa se non approvata:** asyncpg (Apache-2.0), che però richiede uno stack async e un driver diverso per Alembic. Costo stimato: 2–3 giorni di refactoring.
- **Esito:** approvata dal fondatore il 2026-12-05.

## 3. Dipendenze di sviluppo dirette (non vanno in produzione)

| Pacchetto | Versione | Scopo | Licenza |
|---|---|---|---|
| pytest | 9.2.0 | Test runner | MIT |
| hypothesis | 6.170.28 | Test property-based (catena hash audit, poi identità contabili) | MPL-2.0 |
| httpx | 0.29.0 | Richiesto dal `TestClient` di Starlette | BSD-3-Clause |
| coverage | 7.18.0 | Gate di copertura | Apache-2.0 |
| ruff | 0.17.6 | Lint e format (binario nativo) | MIT |
| mypy | 2.4.1 | Type check strict | MIT |
| import-linter | 2.17 | Contratti di architettura (layer, divieti) | BSD-2-Clause |
| bandit | 1.9.4 | SAST | Apache-2.0 |
| pip-audit | 2.10.1 | Audit vulnerabilità (interroga l'advisory DB: accesso rete solo in CI/dev) | Apache-2.0 |

## 4. Dipendenze transitive rilevanti (runtime)

| Pacchetto | Versione | Portato da | Licenza | Note |
|---|---|---|---|---|
| ⚠ cryptography | 51.0.1 | pyjwt[crypto] | Apache-2.0 OR BSD-3-Clause | Codice nativo (Rust + OpenSSL). Non era nell'elenco della richiesta di approvazione. È **indispensabile** per verificare firme RSA/EC dei token OIDC. Usato anche direttamente in `devtools/dev_token.py` (solo sviluppo) e nei test. |
| ⚠ cffi | 2.1.1 | cryptography | MIT-0 | MIT-0 è più permissiva di MIT; non è nella lista testuale |
| pycparser | 3.12 | cffi | BSD-3-Clause | |
| starlette | 1.10.0 | fastapi | BSD-3-Clause | |
| pydantic_core | 2.50.5 | pydantic | MIT | Nativo |
| anyio, h11, idna, click | — | starlette, uvicorn | MIT / BSD-3-Clause | |
| Mako, MarkupSafe | 1.4.3 / 3.0.4 | alembic | MIT / BSD-3-Clause | |
| typing_extensions, typing-inspection, annotated-types, annotated-doc | — | pydantic, fastapi | PSF-2.0 / MIT | |

Tra le transitive di sviluppo c'è `certifi` (MPL-2.0, via httpx/pip-audit).

## 5. Rischi e azioni aperte
| # | Azione | Quando |
|---|---|---|
| 1 | ~~Presa d'atto ⚠ psycopg (LGPL), cryptography e cffi~~ | ✅ Approvata 2026-12-05 |
| 2 | Lockfile con hash per le transitive (`pip-compile --generate-hashes` o `uv lock`): **nuovo strumento da verificare con scheda** | Prima di M7 |
| 3 | Dependabot o rinnovo periodico di pip-audit in CI (già nel workflow a ogni push) | Attivo |
| 4 | Manutenzione e adozione: progetti con ampia adozione [I], date dell'ultimo rilascio non verificate in sessione [V] | Prossima revisione |
| 5 | Avviso Starlette: `TestClient` basato su httpx è deprecato in favore di un nuovo client; per ora è solo informativo | Rivalutare a M2 |

## 6. Frontend (M1) — schede npm, approvate il 2026-12-05

Verifiche eseguite il 2026-12-05 [F]:
- Metadati letti dal registry npm (versione, licenza, data di rilascio, maintainer).
- Lockfile risolto **senza installare nulla** (`npm install --package-lock-only --ignore-scripts`): 77 pacchetti in tutto.
- `npm audit`: **0 vulnerabilità**.
- Nessun pacchetto con script di installazione.

### 6.1 Dipendenze dirette proposte

| Pacchetto | Versione | Scopo | Alternative considerate | Licenza | Manutenzione [F] | Superficie |
|---|---|---|---|---|---|---|
| next | 16.5.0 | Framework UI (ADR-003): routing, build, server di sviluppo | Vite + React Router (più assemblaggio); nessun framework (non sostenibile oltre M1) | MIT | Rilascio 2026-12-02; progetto attivo dal 2011; 4 maintainer npm | Binari nativi SWC opzionali per piattaforma; porta postcss, styled-jsx, caniuse-lite |
| react / react-dom | 19.3.1 | Libreria UI | Preact, Svelte | MIT | Rilascio 2026-10-14 | react-dom porta `scheduler` |
| oidc-client-ts | 3.5.0 | Login OIDC Authorization Code + PKCE nel browser | next-auth/Auth.js (più ampio, gestione sessione lato server); implementazione PKCE manuale (rischio di errori) | Apache-2.0 | Rilascio 2026-03-13; 2 maintainer | 1 dipendenza (`jwt-decode`, MIT) |
| typescript (dev) | 6.0.3 | Type check | TypeScript 7.0.2 (port nativo: 20 binari per piattaforma, compatibilità con la build di Next da verificare [V]) | Apache-2.0 | Rilascio 2026-04-16 | 0 dipendenze, puro JS |
| @types/react, @types/react-dom, @types/node (dev) | 19.3.3 / 19.3.0 / 26.6.11 | Tipi | — | MIT | DefinitelyTyped | Solo dichiarazioni |
| @playwright/test (dev) | 1.63.0 | Test E2E (E2E-05) | Cypress | Apache-2.0 | Allineata alla versione di Chromium preinstallata nell'ambiente (1.63.0): nessun download di browser | Porta `playwright` |

### 6.2 Licenze nelle transitive da segnalare ⚠
| Pacchetto | Licenza | Portato da | Valutazione [I] | Mitigazione proposta |
|---|---|---|---|---|
| `@img/sharp-libvips-*` (binari, uno per piattaforma) | LGPL-3.0-or-later | `sharp`, dipendenza **opzionale** di next (ottimizzazione immagini) | Libreria nativa caricata dinamicamente e non modificata; stessa logica di psycopg | Configurare `images.unoptimized = true`, così sharp non viene mai usato; valutare l'esclusione dal build di produzione in M7 |
| caniuse-lite | CC-BY-4.0 | next (via browserslist) | Dataset di compatibilità dei browser, non codice eseguito nel prodotto; richiede attribuzione | Attribuzione nel file NOTICE alla prima distribuzione |
| tslib | 0BSD | dipendenze di build | Più permissiva di MIT | Nessuna |

Il resto delle transitive è MIT (37), Apache-2.0 (21), ISC (2) e BSD-3-Clause (1).

### 6.3 Esito
Approvate il 2026-12-05. Installazione con `npm ci --ignore-scripts` dal lockfile (`frontend/package-lock.json`, `save-exact`): `npm audit` riporta 0 vulnerabilità. sharp non viene mai usato (`images.unoptimized`).

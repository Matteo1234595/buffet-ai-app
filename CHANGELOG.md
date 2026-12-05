# CHANGELOG — Forge OS

Formato ispirato a [Keep a Changelog](https://keepachangelog.com/it/1.1.0/). Le versioni del prodotto saranno numerate dal primo rilascio in beta; fino ad allora le voci sono raggruppate per milestone. I cambi di formula seguono il versioning `formula_set` (FINANCIAL_ENGINE §1.5) e sono registrati anche qui.

## [Non rilasciato] — M2 Financial Engine (in corso)

### Aggiunto
- Contratto del motore `fs-1.0.0`:
  - piano dei conti canonico secondo il codice civile (art. 2424, 2425, 2435-bis, 2435-ter) in `finance/engine/chart.py`;
  - tipi del motore in `finance/engine/model.py`;
  - specifica normativa in `docs/FORMULAS_fs-1.0.0.md`.
- Contratto import-linter: il motore non può importare `platform`, `api`, librerie di I/O, rete, tempo o casualità.
- Job `e2e` nella CI GitHub, con stack completo sul runner (Postgres, API, Next) e Playwright.

### Modificato
- `fiscal_year_end` obbligatorio in creazione di un'azienda. Rimosso il default implicito del 31 dicembre da:
  - API;
  - service;
  - database, con la migrazione `0003` (dati esistenti invariati).

### Documentazione
- `ROADMAP` v0.2: estensioni del mandato (Intelligence Engine, Forecasting, Valuation, Digital Twin, design system, packaging B2B).
- `FINANCIAL_ENGINE` v0.2: gerarchia dei documenti, metodologie, OIC vs IFRS.
- `SKILLS_MAP` v0.2: risorse verificate e organizzazione del team di agenti.
- Nuovi file: `CHANGELOG.md` e `FORGE_STATUS.md`.

## M1 — Platform Skeleton (chiusa 2026-12-05, perimetro di sviluppo locale)

### Aggiunto
- **Backend FastAPI:**
  - identity OIDC/JWKS;
  - authz a ruoli con MFA via `amr`;
  - audit con hash chain per tenant;
  - coda job su Postgres;
  - gestione aziende con scoping per entità;
  - errori RFC 9457;
  - log JSON con allow-list.
- **PostgreSQL 16:**
  - RLS ENABLED+FORCED su tutte le tabelle tenant;
  - ruoli `forge_owner`, `forge_app`, `forge_worker`, `forge_definer`;
  - funzioni SECURITY DEFINER minime;
  - migrazioni `0001`, `0002`.
- **Frontend Next.js:**
  - login di sviluppo e OIDC con PKCE;
  - selezione dell'organizzazione;
  - elenco e creazione delle aziende;
  - test E2E Playwright.
- **CI:** ruff, mypy strict, import-linter, bandit, pip-audit, coverage ≥ 80%, gate di isolamento tenant, secret scan, npm audit, build del frontend.

### Sicurezza
- Security review indipendente M1: `docs/security-reviews/M1-2026-12-05.md`.
  - 20 problemi trovati, 14 corretti (incluso F-01, di gravità alta).
  - Backlog motivato: F-02, F-12, F-13, F-17, F-18.

## M0 — Fondamenta documentali (approvata 2026-12-05)
- MASTER_PLAN, PRODUCT_SPEC, ARCHITECTURE, DATABASE_SCHEMA, FINANCIAL_ENGINE, SECURITY, TEST_PLAN, ROADMAP, BUSINESS_MODEL, SKILLS_MAP, CLAUDE.md, RIPRESA.md.
- Prototipo preesistente archiviato in `legacy/` (D-10).

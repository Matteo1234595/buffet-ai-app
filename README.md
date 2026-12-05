# Forge OS

Piattaforma SaaS B2B multi-tenant, AI-native, per l'analisi e la pianificazione finanziaria d'impresa. Primo modulo: **Forge AI CFO**.

**Stato:** Milestone 1, *Platform Skeleton*: backend, frontend minimale e security review indipendente completati in locale. Si attende la chiusura formale da parte del fondatore. Dettagli in [RIPRESA.md](RIPRESA.md).

Nessuna funzionalità finanziaria è ancora presente: il Financial Engine arriva in M2.

## Cosa c'è oggi (M1)
| Area | Contenuto |
|---|---|
| `backend/src/forge/platform` | identity (OIDC/JWT, provisioning utenti), authz (RBAC + scoping per entity), audit (log append-only con hash chain), jobs (coda Postgres `SKIP LOCKED`), entities, observability (log JSON con allow-list) |
| `backend/src/forge/api` | FastAPI: `/healthz`, `/readyz`, `/api/v1/me`, `/tenants`, `/tenant`, `/entities`, `/audit-events`; errori RFC 9457 |
| `backend/migrations` | Schema core con Row-Level Security **forzata** su ogni tabella tenant |
| `backend/tests` | Test di isolamento tenant (SQL e API), auth/MFA, audit, jobs, migrazioni up/down |
| `frontend/` | Next.js: login (OIDC, o token di sviluppo in locale), selezione organizzazione, elenco e creazione aziende; E2E Playwright |
| `scripts/secret_scan.py` | Scanner di segreti usato in CI |
| `.github/workflows/ci.yml` | Lint, mypy strict, import-linter, bandit, pip-audit, secret scan, test con gate di copertura |

## Avvio locale (solo dati sintetici)
```bash
cp .env.example .env      # compilare i valori localmente: .env non va mai committato
make install
make db-up db-bootstrap migrate
make dev                  # API su http://127.0.0.1:8000/api/docs
make web-install web-dev  # frontend su http://127.0.0.1:3000
make token SUBJECT=FORGE-TEST-alice MFA=1   # token da incollare nella pagina di login
make check                # tutti i gate della CI
```

## Documentazione
- [MASTER_PLAN.md](MASTER_PLAN.md): visione, decisioni, rischi, decisioni aperte
- [RIPRESA.md](RIPRESA.md): stato di avanzamento e istruzioni per riprendere il lavoro
- [CLAUDE.md](CLAUDE.md): regole operative per lo sviluppo con Claude Code
- [docs/](docs/): PRODUCT_SPEC, ARCHITECTURE, DATABASE_SCHEMA, SECURITY, FINANCIAL_ENGINE, BUSINESS_MODEL, ROADMAP, SKILLS_MAP, TEST_PLAN, [dependencies](docs/dependencies.md)

## Codice preesistente
`legacy/` contiene il prototipo Streamlit precedente ("Buffett AI"), archiviato (D-10). Non fa parte di Forge OS.

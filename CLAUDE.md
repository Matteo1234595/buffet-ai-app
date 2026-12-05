# CLAUDE.md — Regole operative per Claude Code su Forge OS

Questo file è letto automaticamente da Claude Code. Le regole sono vincolanti per ogni sessione e ogni subagent.

## 1. Contesto
- Progetto: **Forge OS**, SaaS B2B multi-tenant AI-native. Primo modulo: **Forge AI CFO**.
- Documenti di riferimento: `MASTER_PLAN.md`, `RIPRESA.md` (leggere **sempre** all'inizio della sessione), `FORGE_STATUS.md`, `CHANGELOG.md`, `docs/*.md`. Per il motore finanziario la fonte normativa è `docs/FORMULAS_fs-1.0.0.md`.
- Stato: vedi `RIPRESA.md`. Non iniziare una milestone senza approvazione del fondatore registrata in RIPRESA.md.
- Lingua: documentazione e UI in italiano; codice, identificatori, commit message in inglese.

## 2. Standard inderogabili
1. **Nessuna funzionalità fittizia presentata come operativa.** Niente mock nel percorso di produzione; funzioni incomplete dietro feature flag e dichiarate.
2. **Nessun dato finanziario inventato.** Mai valori di default silenziosi; input mancante → `not_computable` con motivazione.
3. **L'LLM non calcola numeri.** Ogni numero proviene da `finance.engine`. Nessuna chiamata LLM fuori da `platform.ai_gateway`.
4. **Nessun segreto nel repository.** Configurazione da variabili d'ambiente/secret manager; `.env` mai committato; solo `.env.example` senza valori.
5. **Nessuna dipendenza non verificata.** Vedi §5.
6. **Nessuna esposizione tra tenant.** `tenant_id` solo dal contesto autenticato; ogni tabella di dominio con RLS forzata e test di isolamento nella stessa PR.
7. **Nessuna azione esterna senza autorizzazione**: email, messaggi, post, chiamate a servizi di terzi, pagamenti, deployment, creazione di risorse cloud a pagamento.
8. **Solo dati sintetici** in sviluppo e test (prefisso `FORGE-TEST-`). Mai bilanci reali di aziende identificabili nel repo.
9. **Test automatici** per ogni funzionalità critica; CI verde prima di proporre il merge.
10. **Security review indipendente** su PR sensibili (authz, RLS, migrazioni, ai_gateway, upload/parsing, segreti, infra).
11. **Documentazione aggiornata** nella stessa PR del codice.
12. **Nessuna raccomandazione su strumenti finanziari** (azioni, obbligazioni, fondi) in nessuna funzionalità.

## 3. Regole di codice
- Python 3.12+, type hints ovunque, `mypy --strict`, `ruff`.
- `finance/engine`: funzioni pure; vietati `float`, I/O, rete, DB, orologio di sistema, import da `platform`/`api`. Usare `decimal.Decimal` con contesto esplicito.
- Importi DB: `numeric(20,2)`; indicatori: `numeric(28,10)`.
- Modifica di una formula → prima la specifica (`docs/FORMULAS_<fs>.md`), poi il codice; bump di `formula_set`, CHANGELOG, golden test rigenerati dall'implementazione di riferimento con motivazione nella PR.
- Il motore e l'implementazione di riferimento dei golden test (`backend/tests/finance/golden/`) devono restare indipendenti: chi modifica l'uno non copia logica dall'altro.
- Errori API in formato RFC 9457; nessun dato C4 in log o messaggi d'errore.
- Prompt e definizioni tool versionati nel repo (`backend/finance/assistant/prompts/`), mai stringhe sparse.
- Modello LLM di default `claude-opus-5-5`; ogni cambio di modello richiede rerun delle eval (TEST_PLAN §6.4).

## 4. Workflow Git
- Branch di lavoro corrente: `claude/forge-os-architecture-10fv8d`. Non fare push su altri branch senza permesso.
- Commit piccoli e descrittivi (inglese, imperativo). Nessun identificativo di modello AI nei commit o nel codice.
- Nessuna pull request senza richiesta esplicita del fondatore.
- Mai `--force` su branch condivisi; mai riscrivere la storia di branch altrui.

## 4bis. Team di agenti (mandato 2026-12-05)
- L'orchestrator (sessione principale) definisce contratti, assegna, integra, esegue i gate, committa. I subagent **non committano** e non eseguono azioni esterne.
- Autore e revisore sono sempre agenti distinti; la review di PR sensibili usa la checklist SECURITY §10.
- Decisioni tecniche ordinarie e reversibili coerenti con il Master Plan: si decide, si documenta, si implementa. Serve autorizzazione del fondatore per: spese, servizi a pagamento, deployment pubblici, dati aziendali reali, modifiche distruttive o irreversibili, cambi strategici, software non verificabile, nuovi rischi di sicurezza significativi, operazioni esterne con responsabilità giuridiche o finanziarie. L'autorizzazione generale non consente di aggirare i controlli di sicurezza.

## 5. Scheda di verifica dipendenze (obbligatoria prima di aggiungere un pacchetto)
Compilare nella PR:
| Campo | Valore |
|---|---|
| Pacchetto e versione pinnata | |
| Scopo e alternative considerate (inclusa "nessuna dipendenza") | |
| Licenza (ammesse: MIT, BSD, Apache-2.0, ISC, PSF, MPL-2.0; altre → approvazione) | |
| Manutenzione (ultimo rilascio, maintainer, adozione) | |
| Vulnerabilità note (pip-audit/npm audit, advisory) | |
| Superficie (dipendenze transitive, codice nativo, accesso rete) | |
| Approvazione fondatore | sì/no |

## 6. Comandi (dalla radice del repo; vedi `Makefile`, `make help`)
```
make install       # venv + dipendenze pinnate (backend[dev])
make db-up         # Postgres 16 locale (docker compose; POSTGRES_PASSWORD da .env)
make db-bootstrap  # ruoli forge_owner/forge_app/forge_worker/forge_definer + database (DB=forge_dev)
make migrate       # alembic upgrade head (come forge_owner)
make dev           # API su 127.0.0.1:8000
make token SUBJECT=FORGE-TEST-alice MFA=1   # JWT di sviluppo (chiavi in backend/.dev-keys, gitignored)
make test          # suite completa (richiede superuser Postgres: FORGE_TEST_ADMIN_DATABASE_URL)
make isolation     # solo test di isolamento tenant (gate bloccante)
make lint          # ruff + format check + mypy strict + import-linter
make sast          # bandit
make secret-scan   # scanner segreti (scripts/secret_scan.py)
make audit         # pip-audit
make web-install   # dipendenze frontend dal lockfile (npm ci --ignore-scripts)
make web-dev       # frontend su 127.0.0.1:3000 con login di sviluppo
make web-build     # type check + build di produzione del frontend
make e2e           # Playwright E2E sullo stack locale avviato (make dev + make web-dev)
make check         # tutto ciò che esegue la CI (.github/workflows/ci.yml)
```

## 7. Fine sessione
Prima di terminare: aggiornare `RIPRESA.md` (stato, cosa è stato fatto, prossimi passi, decisioni pendenti), `FORGE_STATUS.md` e `CHANGELOG.md`, committare e fare push sul branch di lavoro, verificare l'esito della CI (`gh api repos/Matteo1234595/buffet-ai-app/commits/<sha>/check-runs`).

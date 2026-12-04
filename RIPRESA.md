# RIPRESA — Stato del progetto e istruzioni per riprendere il lavoro

> Leggere questo file all'inizio di ogni sessione. Aggiornarlo alla fine di ogni sessione.

## Stato corrente

| Campo | Valore |
|---|---|
| Data ultimo aggiornamento | 2026-12-04 |
| Milestone corrente | **M0 — Fondamenta documentali**: completata, **in attesa di approvazione** |
| Branch di lavoro | `claude/forge-os-architecture-10fv8d` |
| Codice applicativo Forge OS | Nessuno (per scelta: si attende approvazione) |
| Codice preesistente | `app.py` (prototipo Streamlit "Buffett AI", non parte di Forge OS; proposta: spostare in `legacy/` — D-10) |
| Dipendenze installate | Nessuna |
| Risorse cloud create | Nessuna |
| Spese sostenute | Nessuna |

## Cosa è stato fatto (sessione 2026-12-04)
1. Analisi del repository esistente e dell'ambiente Claude Code (skill, plugin, subagent, connettori, toolchain).
2. Ricerca documentata su concorrenza (Italia e internazionale), normativa (AI Act/Digital Omnibus), prezzi API Claude.
3. Redazione dei 12 documenti della Milestone 0:
   - `MASTER_PLAN.md`, `CLAUDE.md`, `RIPRESA.md` (radice)
   - `docs/PRODUCT_SPEC.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE_SCHEMA.md`, `docs/SECURITY.md`, `docs/FINANCIAL_ENGINE.md`, `docs/BUSINESS_MODEL.md`, `docs/ROADMAP.md`, `docs/SKILLS_MAP.md`, `docs/TEST_PLAN.md`

## Decisioni pendenti (bloccanti per M1)
Vedi `MASTER_PLAN.md` §8. Le più urgenti:
- **D-02** segmento primario (commercialisti vs PMI dirette)
- **D-03** budget a 12 mesi
- **D-04** obbligo di inferenza AI in UE (impatta provider e costi)
- **D-05** composizione del team
- **D-07 / D-08** cloud provider e Identity Provider
- **D-10** archiviazione del prototipo `app.py`

## Prossimi passi (dopo approvazione)
1. Registrare qui l'approvazione e le risposte alle decisioni D-01…D-12.
2. Avviare **M1 — Platform Skeleton** (`docs/ROADMAP.md` §2): scaffold monorepo, CI, schema core con RLS, test di isolamento, audit hash-chain.
3. Per ogni dipendenza di M1 compilare la scheda di verifica (`CLAUDE.md` §5) e chiedere approvazione in blocco.

## Come riprendere
1. `git checkout claude/forge-os-architecture-10fv8d && git pull`
2. Leggere `RIPRESA.md` → `CLAUDE.md` → `MASTER_PLAN.md` → documento della milestone corrente.
3. Verificare in "Decisioni pendenti" se ci sono risposte nuove del fondatore.
4. Non iniziare implementazione se la milestone non risulta approvata in questo file.

## Registro approvazioni
| Data | Oggetto | Decisione | Note |
|---|---|---|---|
| — | M0 — pacchetto documentale | in attesa | |

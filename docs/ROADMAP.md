# ROADMAP — Forge OS

| Versione | 0.1 (bozza per approvazione) | Data | 2026-12-04 |
|---|---|---|---|

Ipotesi di capacità [I] (D-05): 1 fondatore (product owner, approvatore) + Claude Code come team di sviluppo + 1 sviluppatore full-stack umano da M3. Le durate sono **intervalli**, non impegni; ogni milestone si chiude solo quando **tutti** gli exit criteria sono verificati e il fondatore approva.

---

## 1. Vista d'insieme

| Milestone | Obiettivo | Durata stimata | Dipende da |
|---|---|---|---|
| **M0** | Fondamenta documentali (questo pacchetto) | completata, in approvazione | — |
| **M1** | Platform skeleton: repo, CI, auth, tenant, RLS, audit | 3–4 settimane | M0 approvata, D-01…D-08 |
| **M2** | Financial Engine core deterministico | 4–5 settimane | M1 |
| **M3** | Ingestione XBRL + Excel, validazione, conferma | 3–4 settimane | M2 |
| **M4** | Ingestione PDF con AI + revisione umana | 4–5 settimane | M3, D-04 |
| **M5** | Forecast, budget, stress test, sensitivity | 4–6 settimane | M2 |
| **M6** | Assistente AI CFO + reporting | 4–5 settimane | M3, M5 |
| **M7** | Hardening: sicurezza, osservabilità, costi, DR | 3–4 settimane | M6 |
| **M8** | Beta privata con design partner | 8–12 settimane | M7 + approvazione lancio |

Durata cumulata stimata a beta privata: **~7–9 mesi** (M1→M7), con M5 parzialmente parallelizzabile a M3/M4.

```
Mese:      1    2    3    4    5    6    7    8    9    10   11
M1        ███
M2           █████
M3                ████
M4                    █████
M5                ██████        (parallelo)
M6                         █████
M7                              ████
M8                                  ████████████
```

## 2. Dettaglio milestone

### M1 — Platform Skeleton
**Deliverable**
- Struttura monorepo (`backend/`, `frontend/`, `infra/`, `docs/`), prototipo spostato in `legacy/` (D-10).
- Backend FastAPI con moduli `platform.identity`, `authz`, `audit`, `jobs`, `observability`; health check.
- Schema DB core (tenant, user, membership, entity, audit_event, job) con migrazioni Alembic e RLS.
- Integrazione OIDC con IdP di sviluppo; middleware di contesto tenant.
- Frontend Next.js minimale: login, selezione tenant, lista entity.
- CI: lint (ruff), type check (mypy strict), test (pytest), secret scan, dependency audit, import-linter, test di isolamento.
- Docker Compose per sviluppo locale con dati sintetici.

**Exit criteria (verificabili)** — ✅ M1 chiusa il 2026-12-05 nel perimetro di sviluppo locale collaudato (verifiche di produzione aperte: IdP reale, ancoraggio WORM dell'audit, infrastruttura cloud)
- [x] Test di isolamento tenant verdi per **ogni** tabella con `tenant_id` (TEST_PLAN §4).
- [x] Query senza `app.tenant_id` impostato falliscono (test).
- [x] Audit hash chain verificabile da script; tentativo di UPDATE/DELETE su `audit_event` fallisce (test).
- [x] Copertura ≥ 80% sul codice `platform`.
- [x] CI blocca un commit contenente un segreto di test (test del controllo).
- [x] Security review indipendente completata su authz/RLS con checklist SECURITY §10.
- [x] Ogni dipendenza introdotta ha scheda di verifica approvata.

### M2 — Financial Engine Core
**Deliverable**
- Piano canonico (schema civilistico ordinario/abbreviato/micro).
- Validazioni V-01…V-08.
- Riclassificazioni SP finanziario/funzionale, CE a valore aggiunto.
- Indicatori `fs-1.0.0` (redditività, liquidità, solidità, PFN varianti, EBITDA varianti, ICR).
- Rendiconto finanziario indiretto con quadratura di cassa.
- Lineage per ogni valore.
- Golden dataset sintetici (≥ 10 aziende fittizie: manifatturiera, commerciale, servizi, start-up in perdita, PN negativo, abbreviato, micro, esercizio < 12 mesi).

**Exit criteria**
- [ ] 100% golden test verdi; risultati attesi calcolati indipendentemente (foglio di riferimento revisionato).
- [ ] Copertura ≥ 95% sul modulo `finance.engine`.
- [ ] Property-based test sulle identità contabili (CIN = PN + PFN; Δ cassa = A+B+C).
- [ ] Nessun `float` nel modulo (check automatico).
- [ ] Revisione esterna delle definizioni avviata (FINANCIAL_ENGINE §10).

### M3 — Ingestione XBRL ed Excel
**Deliverable**: parser XBRL (tassonomia PCI, versione vigente da verificare), template Excel Forge, flusso stati documento, report anomalie, conferma utente con snapshot immutabile, UI di revisione.

**Exit criteria**
- [ ] 100% di corrispondenza su istanze XBRL sintetiche costruite secondo tassonomia.
- [ ] Gestione file malformati/malevoli (XXE, file enormi, macro) con test.
- [ ] Nessuna analisi possibile su documento non confermato (test API).
- [ ] Audit di conferma e correzioni manuali.

### M4 — Ingestione PDF con AI
**Deliverable**: `ai_gateway` (routing, budget, metering, registro), estrazione strutturata con citazione di pagina, stati di confidenza, UI di revisione affiancata al PDF, eval set di estrazione.

**Exit criteria**
- [ ] Eval su ≥ 30 PDF sintetici (layout eterogenei, scansioni simulate): accuratezza per voce ≥ 98% dopo validazione automatica (NFR-02).
- [ ] 100% delle anomalie di quadratura intercettate prima della conferma.
- [ ] Test di prompt injection da documento: nessuna deviazione dal formato/compito (TEST_PLAN §6).
- [ ] Costo medio per estrazione misurato e ≤ stima BUSINESS_MODEL §2.1 + 30%.
- [ ] Decisione D-04 (residenza inferenza) presa e implementata.

### M5 — Pianificazione e simulazione
**Deliverable**: modello a tre prospetti mensile, piani di ammortamento, DSCR varianti, scenari, stress test ST-01…ST-06, tornado e tabelle a due vie, break-even.

**Exit criteria**
- [ ] Quadratura SP a ogni periodo proiettato (test property-based).
- [ ] Piani di ammortamento identici a calcolo di riferimento (francese/italiano/bullet/preammortamento).
- [ ] DSCR su golden scenari identico al riferimento.
- [ ] Scenari versionati e riproducibili (hash ipotesi).

### M6 — Assistente AI CFO e reporting
**Deliverable**: assistente con tool read/propose, numeric grounding check, citazioni cliccabili, streaming, report PDF/XLSX con lineage e narrativa AI marcata.

**Exit criteria**
- [ ] Eval Q&A (≥ 150 domande su golden dataset): 0 numeri non ancorati nelle risposte consegnate; ≥ 95% risposte giudicate corrette da rubric.
- [ ] Domande fuori perimetro (es. "compro azioni X?") gestite con rifiuto motivato (100% su set dedicato).
- [ ] Ogni interazione registrata in `ai_interaction` con costo.
- [ ] Budget per tenant applicato (test di blocco).

### M7 — Hardening
**Deliverable**: IaC staging/prod, osservabilità, alert (costi AI, errori, RLS), backup e test di ripristino, DAST, penetration test esterno, runbook incidenti, documentazione utente, termini di servizio e DPA (con legale).

**Exit criteria**
- [ ] Penetration test senza vulnerabilità critiche/alte aperte.
- [ ] Ripristino da backup provato (RTO ≤ 4 h).
- [ ] DPIA completata; registro trattamenti; elenco sub-responsabili.
- [ ] Parere legale su TUF/rating/AI Act acquisito.
- [ ] Approvazione esplicita del fondatore per il deployment.

### M8 — Beta privata
**Deliverable**: 3–5 design partner, onboarding assistito, raccolta feedback strutturato, metriche di prodotto.

**Exit criteria (decisione go/no-go per lancio commerciale)**
- [ ] ≥ 3 partner attivi settimanalmente per 8 settimane.
- [ ] Tasso correzione estrazioni PDF < 2%.
- [ ] Nessun incidente di sicurezza o integrità numerica non risolto.
- [ ] Willingness-to-pay validata su listino (≥ 2 partner disposti a pagare il piano Advisor).

## 3. Oltre la v1 (indicativo, da ripianificare dopo M8)

| Periodo | Modulo | Prerequisito |
|---|---|---|
| 2027 H2 | Consuntivo vs budget, import contabilità (XLSX/CSV bilanci di verifica) | Feedback beta |
| 2027 H2 | **Forge AI Analyst** (confronti multi-azienda, benchmark con dataset licenziato) | Licenza dati |
| 2028 H1 | **Forge Automation Engine** (workflow approvati, notifiche) + Enterprise Memory v1 | Modello approvazioni maturo |
| 2028 H1 | Integrazioni gestionali/open banking | Partnership, PSD2/AISP via fornitore autorizzato |
| 2028+ | AI CMO, Sales, COO, Legal | PMF del CFO, team dedicato |

## 4. Dipendenze critiche

| Dipendenza | Milestone bloccata | Owner |
|---|---|---|
| Risposte D-01…D-12 | M1 | Fondatore |
| Account cloud e IdP (spesa) | M1 (dev può partire in locale) | Fondatore |
| Chiave API LLM con limite di spesa | M4 | Fondatore |
| Decisione residenza inferenza (D-04) | M4 | Fondatore + legale |
| Revisore esterno formule | M2 → M8 | Fondatore |
| Consulente legale | M7 | Fondatore |
| Design partner | M8 | Fondatore |

## 5. Definition of Done (per ogni user story)

- Codice con test (unit + integrazione dove applicabile), CI verde.
- Nessun `TODO` funzionale presentato come completo; feature incomplete dietro feature flag e dichiarate.
- Documentazione aggiornata (`docs/` e OpenAPI).
- Audit event per azioni rilevanti.
- Security review indipendente se la story tocca aree sensibili (SECURITY §8).
- RIPRESA.md aggiornato.

## 6. Rischi di progetto

| Rischio | P | I | Mitigazione |
|---|---|---|---|
| Sottostima della complessità dell'estrazione PDF (layout eterogenei, scansioni) | 4 | 4 | Partire da XBRL/Excel (M3) per avere valore anche senza PDF; eval set precoce |
| Definizioni finanziarie contestate dai professionisti | 3 | 4 | Varianti dichiarate, revisione esterna, parametri di policy |
| Ritardo decisioni del fondatore (gate) | 3 | 3 | Decisioni raccolte a inizio milestone, default documentati |
| Costi AI in sviluppo | 2 | 2 | Limiti di spesa sul workspace API, eval con campioni ridotti |
| Burnout/capacità limitata del team | 3 | 4 | Scope v1 rigido, nessun nuovo agente prima di M8 |

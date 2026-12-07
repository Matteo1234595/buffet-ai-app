# FORGE_STATUS — Cruscotto dello stato di Forge OS

> Aggiornato a ogni fine sessione insieme a `RIPRESA.md`. Le percentuali sono calcolate **solo** su deliverable ed exit criteria verificabili elencati in `docs/ROADMAP.md`: ogni voce vale 1, una voce parziale vale 0. Nessuna stima soggettiva di avanzamento.
>
> Legenda: ✅ fatto e collaudato · 🟡 parziale · ⏳ da fare · 🔒 richiede autorizzazione del fondatore.

**Data:** 2026-12-07 · **Branch:** `claude/forge-os-architecture-10fv8d` · **Formula set corrente:** `fs-1.1.0` (non rilasciato)

## 1. Milestone

| Milestone | Stato | Avanzamento oggettivo | Base di calcolo |
|---|---|---|---|
| M0 Fondamenta documentali | ✅ approvata 2026-12-05 | 100% | Pacchetto documentale approvato |
| M1 Platform Skeleton | ✅ chiusa 2026-12-05 (perimetro locale) | 8/8 exit criteria = **100%** | ROADMAP §2 M1. Le verifiche di produzione (IdP reale, cloud, WORM) sono fuori perimetro e restano aperte |
| M2 Financial Engine Core | 🟡 in corso | 7/7 deliverable, 3/5 exit criteria = **10/12 = 83%** | Vedi §2 |
| M2b Financial Intelligence | ⏳ | 0% | Non avviata |
| M3 Ingestione XBRL/Excel | ⏳ | 0% | Non avviata |
| M4 Ingestione PDF con AI | ⏳ | 0% | Dipende da D-04 |
| M5 / M5b Forecasting, Valuation | ⏳ | 0% | Non avviate |
| M6 AI CFO, Digital Twin | ⏳ | 0% | Non avviata |
| M7 Hardening, packaging B2B | ⏳ | 0% | Spese e cloud 🔒 |
| M8 Beta privata | ⏳ | 0% | Lancio 🔒 |

**Avanzamento verso la beta privata** (milestone M1…M7 a peso uguale; M0 esclusa): (100 + 83) / 7 = **26%**. È un indicatore grezzo: le milestone non hanno lo stesso costo.

## 2. Dettaglio M2

| Deliverable (ROADMAP §2) | Stato | Evidenza |
|---|---|---|
| Piano canonico ordinario/abbreviato/micro | ✅ | `finance/engine/chart.py`; test indipendente `tests/finance/golden/test_chart_civil_code.py` |
| Validazioni (V-01…V-09) | ✅ | `validation.py`; tolleranza 0 per tutte le fonti (fs-1.1.0) |
| Riclassificazioni SP finanziario/funzionale, CE a valore aggiunto | ✅ | `aggregates.py`; identità CIN = PN + quasi-equity + PFN verificata in esecuzione |
| Indicatori (72 id, varianti dichiarate) | ✅ | `indicators.py`, `registry.py` |
| Rendiconto finanziario indiretto con quadratura | ✅ | `cashflow.py`; differenza di cassa richiesta = 0 |
| Lineage per ogni valore | ✅ | `MetricResult.inputs`, `param:*` inclusi |
| Golden dataset sintetici ≥ 10 | ✅ | GD-01…GD-16, implementazione di riferimento indipendente in `Fraction` |

| Exit criterion | Stato | Nota |
|---|---|---|
| 100% golden verdi, attesi calcolati indipendentemente | 🟡 | Verdi e indipendenti. Manca il "foglio di riferimento **revisionato**": serve un revisore professionale (dottore commercialista) |
| Copertura ≥ 95% su `finance.engine` | ✅ | Vedi §3 |
| Property-based test sulle identità | ✅ | `test_properties.py`, importi fino a 1e17 |
| Nessun `float` nel modulo | ✅ | `test_purity.py` + contratto import-linter |
| Revisione esterna delle definizioni avviata | ⏳ 🔒 | Richiede l'incarico a un professionista (spesa) |

Fuori dagli exit criteria ma necessario per l'uso: il motore non è ancora esposto via API né persistito (arriva con M3, insieme all'ingestione).

## 3. Test e qualità (ultima esecuzione locale e CI)

| Gate | Esito |
|---|---|
| Test backend | 615 superati, 3 `xfail` stretti (rilievi C-01…C-03 sul piano dei conti) |
| Copertura globale / `platform` / `finance.engine` | 98% / 96% / 99% (soglie 80% / 80% / 95%) |
| Golden test e piano dei conti | 297 superati su GD-01…GD-16; `generate_expected --check` senza differenze |
| Isolamento tenant (gate bloccante) | 23 superati |
| ruff, format, mypy strict, import-linter, bandit, pip-audit, secret scan | verdi |
| Frontend: type check, build, npm audit | verdi |
| E2E Playwright | verdi in CI (job `e2e`) |
| CI GitHub (ultimo commit di codice verificato) | `acbda1b` (identità, migrazione `0005`): backend, frontend, e2e verdi |

I test automatici riducono il rischio ma non dimostrano che il software sia sicuro o conforme in senso assoluto.

## 4. Funzionalità

| Area | Funzionalità | Stato |
|---|---|---|
| Identità | Login OIDC con PKCE, utente identificato da (issuer, subject), mappatura dei claim configurabile per IdP (MFA via `amr`, claim con namespace o `acr`), durata massima del token | 🟡 collaudato con IdP di sviluppo e token sintetici; IdP reale da scegliere (ADR-015); un solo issuer alla volta (§6.4 da fare) |
| Multi-tenant | RLS forzata, ruoli DB separati, header tenant verificato | ✅ |
| Audit | Hash chain per tenant, verifica | 🟡 manca l'ancoraggio esterno (F-02), prerequisito della beta |
| Aziende | Creazione con esercizio obbligatorio, elenco, scoping | ✅ |
| Motore finanziario | Validazioni, riclassificazioni, 72 indicatori, rendiconto, lineage | ✅ come libreria; ⏳ API e persistenza |
| Ingestione | XBRL, Excel, PDF | ⏳ |
| AI | Gateway, assistente | ⏳ (nessuna chiamata LLM nel codice) |

## 5. Debito tecnico

| ID | Descrizione | Impatto | Piano |
|---|---|---|---|
| TD-01 | La suite di test reimposta le password dei ruoli globali, quindi il DB di sviluppo va ri-inizializzato dopo i test | Attrito in sviluppo | Isolare i ruoli di test con un cluster dedicato (M3) |
| ~~TD-02~~ | ~~Identità utente legata al solo `subject`~~ | — | **Risolto 2026-12-07**: migrazione `0005`, review `docs/security-reviews/M2-identity-2026-12-07.md` |
| TD-08 | `app_user.idp_subject` deprecato ma ancora presente; un solo issuer configurabile | Nessun rischio attuale; blocca il cambio di IdP senza fermo | Rimozione della colonna in una migrazione successiva; multi-issuer e tabella di corrispondenza (ADR-015 §6.4–6.5) con nuova review |
| TD-03 | Nessun lockfile con hash; action non fissate per SHA (F-12) | Supply chain | M7 |
| TD-04 | Nessun rate limit né quota (F-13) | Abuso, costi | M7 |
| TD-05 | Ambiguità residue della specifica: codice motivo per PFN con leasing mancante, `param:period_days` su periodi di 12 mesi, ordine dei motivi concorrenti | Coerenza dei messaggi, non dei numeri | Da chiarire nella prossima versione della specifica |
| TD-06 | E2E in CI su `next dev`, non sulla build di produzione | Copertura parziale | M7 |
| TD-07 | Piano dei conti meno dettagliato della legge in tre punti (C-01 sotto-voci di C.16/D.18/D.19, C-02 entro/oltre dei crediti immobilizzati, C-03 raggruppamenti dell'abbreviato) | Perdita di dettaglio in ingestione XBRL; nessun effetto sulle formule attuali | Con M3, nuova versione del contratto |

## 6. Rischi principali

| Rischio | Livello | Mitigazione |
|---|---|---|
| Definizioni degli indicatori non validate da un professionista (FORMULAS §13) | Alto per l'uso commerciale | Revisione esterna 🔒 prima della beta |
| Integrità dell'audit senza ancoraggio esterno (F-02) | Medio ora, inaccettabile in beta | WORM o HMAC con chiave esterna (M7) |
| Scelta e costo dell'IdP (D-08) | Medio | ADR-015 propone Keycloak locale + Zitadel Cloud nel pilota, con uscita su Keycloak; prezzi da verificare |
| Qualità dell'estrazione da PDF (M4) | Alto | Revisione umana obbligatoria; nessun dato confermato senza conferma |

## 7. Costi

| Voce | Sostenuto | Note |
|---|---|---|
| Infrastruttura cloud | 0 € | Nessuna risorsa creata |
| API LLM | 0 € | Nessuna chiamata |
| Servizi di terzi | 0 € | IdP gestito stimato ~100 $/mese nel pilota (ADR-015, prezzo da verificare) 🔒 |

## 8. Dipendenze

Python e npm pinnate, con scheda in `docs/dependencies.md`, approvate il 2026-12-05. Nessuna dipendenza aggiunta in M2: il motore usa solo la libreria standard.

## 9. Decisioni pendenti del fondatore

1. Avvio M3: proposta in `docs/M3_PROPOSAL.md`, decisioni D-M3-1…D-M3-4 (nessuna spesa, nessuna nuova dipendenza).
2. ADR-015 (IdP): account di prova, piano Zitadel, DPA, presa d'atto della licenza AGPL di Zitadel, scheda dell'immagine Keycloak.
3. Incarico per la revisione professionale delle definizioni (FORMULAS §13) — spesa.
4. D-01…D-12 (MASTER_PLAN §8): restano valide le ipotesi di default.

## 10. Prossime attività

1. Avvio M3 dopo l'approvazione della proposta (`docs/M3_PROPOSAL.md`): persistenza dei prospetti e delle analisi, API del motore, ingestione XBRL ed Excel con conferma umana.
2. Multi-issuer e cambio di IdP (ADR-015 §6.4–6.5) quando l'IdP sarà scelto, con review indipendente.
3. M2b: confronti e regole di deterioramento parametriche sopra il motore.

## 11. Prontezza commerciale

| Prerequisito per un pilota pagante | Stato |
|---|---|
| Analisi di un bilancio caricato dall'utente | ⏳ (manca l'ingestione) |
| Interfaccia per le analisi | ⏳ |
| IdP reale e MFA in produzione | ⏳ 🔒 |
| Ambiente cloud UE con backup e DR | ⏳ 🔒 |
| Definizioni validate da un professionista | ⏳ 🔒 |
| Audit con ancoraggio esterno | ⏳ |
| Contratti, DPA, informativa privacy | ⏳ 🔒 |

**Prontezza commerciale: 0/7.** Il prodotto non è vendibile. Il valore oggi è un nucleo tecnico verificato: piattaforma multi-tenant e motore deterministico.

# FORGE_STATUS — Cruscotto dello stato di Forge OS

> Aggiornato a ogni fine sessione insieme a `RIPRESA.md`. Le percentuali sono calcolate **solo** su deliverable ed exit criteria verificabili elencati in `docs/ROADMAP.md`: ogni voce vale 1, una voce parziale vale 0. Nessuna stima soggettiva di avanzamento.
>
> Legenda: ✅ fatto e collaudato · 🟡 parziale · ⏳ da fare · 🔒 richiede autorizzazione del fondatore.

**Data:** 2026-12-09 · **Branch:** `claude/forge-os-architecture-10fv8d` · **Formula set corrente:** `fs-1.1.0` (non rilasciato)

## 1. Milestone

| Milestone | Stato | Avanzamento oggettivo | Base di calcolo |
|---|---|---|---|
| M0 Fondamenta documentali | ✅ approvata 2026-12-05 | 100% | Pacchetto documentale approvato |
| M1 Platform Skeleton | ✅ chiusa 2026-12-05 (perimetro locale) | 8/8 exit criteria = **100%** | ROADMAP §2 M1. Le verifiche di produzione (IdP reale, cloud, WORM) sono fuori perimetro e restano aperte |
| M2 Financial Engine Core | 🟡 in corso | 7/7 deliverable, 3/5 exit criteria = **10/12 = 83%** | Vedi §2 |
| M2b Financial Intelligence | 🟡 avviata 2026-12-08 | M2b.0 ✅, M2b.1 ✅ (2/6 incrementi; M2b.3 golden ◐ per i valori): pacchetto puro con copertura 100%, 1.232 valori uguali al riferimento indipendente; criteri §9.2: 3/11 | `docs/RULES_rs-1.0.0.md`, `M2B_PROPOSAL.md` §9.1 |
| M3 Ingestione XBRL/Excel | ✅ chiusa 2026-12-08 (perimetro di sviluppo locale) | 10/10 exit criteria = **100%** | M3_PROPOSAL §9.2: tutti i criteri, compresi E2E-01b in CI e la security review di chiusura (`M3-closing` e `M3-closing-fixes`). Restano bloccanti per i dati reali D-M3-3, TD-04, TD-09, TD-11, TD-12, TD-13 e la CSP |
| M4 Ingestione PDF con AI | ⏳ | 0% | Dipende da D-04 |
| M5 / M5b Forecasting, Valuation | ⏳ | 0% | Non avviate |
| M6 AI CFO, Digital Twin | ⏳ | 0% | Non avviata |
| M7 Hardening, packaging B2B | ⏳ | 0% | Spese e cloud 🔒 |
| M8 Beta privata | ⏳ | 0% | Lancio 🔒 |

**Avanzamento verso la beta privata** (milestone M1…M7 a peso uguale; M0 esclusa): (100 + 83 + 70) / 7 = **36%**. È un indicatore grezzo: le milestone non hanno lo stesso costo.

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

Fuori dagli exit criteria ma necessario per l'uso: dal 2026-12-07 (M3.1) il motore è esposto via API e i risultati sono persistiti; gli snapshot nascono per ora solo da input JSON strutturato in sviluppo e test.

## 3. Test e qualità (ultima esecuzione locale e CI)

| Gate | Esito |
|---|---|
| Test backend | 866 superati, 3 `xfail` stretti (rilievi C-01…C-03 sul piano dei conti) |
| Copertura globale / `finance.engine` / `forge.ingestion` | 98% / 99% / 92–99% per modulo, `review` 99%, `xbrl` 99% (soglie 80% / 95% / —) |
| Golden test e piano dei conti | 297 superati su GD-01…GD-16; `generate_expected --check` senza differenze; parità attraverso API e DB su tutti i 16 dataset (FE-14) |
| Isolamento tenant (gate bloccante) | verdi, incluse le 6 tabelle finanziarie di M3.1, le 3 dei documenti di M3.2 e `document_correction` di M3.4; ISO-05 sulle route di correzione, conferma e rifiuto |
| ruff, format, mypy strict, import-linter, bandit, pip-audit, secret scan | verdi |
| Frontend: type check, build, npm audit | verdi |
| E2E Playwright | verdi in CI (job `e2e`) |
| CI GitHub (ultimo commit di codice verificato) | `9daeaf2` (chiusura M3, design v2): backend, frontend, e2e verdi, con worker ed E2E-01b |

I test automatici riducono il rischio ma non dimostrano che il software sia sicuro o conforme in senso assoluto.

## 4. Funzionalità

| Area | Funzionalità | Stato |
|---|---|---|
| Identità | Login OIDC con PKCE, utente identificato da (issuer, subject), mappatura dei claim configurabile per IdP (MFA via `amr`, claim con namespace o `acr`), durata massima del token | 🟡 collaudato con IdP di sviluppo e token sintetici; IdP reale da scegliere (ADR-015); un solo issuer alla volta (§6.4 da fare) |
| Multi-tenant | RLS forzata, ruoli DB separati, header tenant verificato | ✅ |
| Audit | Hash chain per tenant, verifica | 🟡 manca l'ancoraggio esterno (F-02), prerequisito della beta |
| Aziende | Creazione con esercizio obbligatorio, elenco, scoping | ✅ |
| Motore finanziario | Validazioni, riclassificazioni, 72 indicatori, rendiconto, lineage | ✅ libreria, API e persistenza su snapshot confermati (M3.1); pagina delle analisi con origine di ogni numero fino al documento (2026-12-08) |
| Ingestione | Excel con modello Forge e XBRL dei bilanci depositati: upload controllato, storage locale, estrazione esatta nel worker, validazione del motore, revisione con correzioni motivate, conferma che crea lo snapshot con lineage | 🟡 Excel (M3.2), XBRL PCI 2018-11-04 (M3.3), revisione e conferma (M3.4) collaudati in locale, anche nel browser; PDF (M4) da fare; antimalware assente (D-M3-3) |
| Interfaccia | Design system "carta di lavoro vidimata" (`DESIGN.md`): coda di lavoro dell'azienda, revisione a due colonne con sigillo dello snapshot, layout mobile a 375 px | ✅ redesign del 2026-12-08 con review UI indipendente; ✅ pagina delle analisi con scheda "Origine" (design v2); ⏳ segnali e confronti (M2b), report (M5) |
| AI | Gateway, assistente | ⏳ (nessuna chiamata LLM nel codice) |

## 5. Debito tecnico

| ID | Descrizione | Impatto | Piano |
|---|---|---|---|
| TD-01 | La suite di test reimposta le password dei ruoli globali, quindi il DB di sviluppo va ri-inizializzato dopo i test | Attrito in sviluppo | Isolare i ruoli di test con un cluster dedicato (M3) |
| TD-09 | Immutabilità dei dati finanziari garantita solo dai trigger: il proprietario può disattivarli, `content_hash` non ha chiave; nessuna procedura di cancellazione (review M3.1 F-04, F-05); motivazione del rifiuto in chiaro nella catena di audit e lineage fuori dal `content_hash` (review M3.4 F-06); limite di `value_exact` non coperto da un test sugli estremi (F-06) | Nessun rischio con dati sintetici; da chiudere prima del primo dato reale | HMAC o WORM insieme all'audit (M7); procedura di purge verbalizzata; test di proprietà |
| ~~TD-10~~ | ~~Nessun limite globale al body, lista degli snapshot non paginata~~ | — | **Risolto 2026-12-07 (M3.2)**: limite del corpo e `limit` sulla lista; la quota sulle analisi passa a TD-04 |
| TD-11 | Un file scritto nello storage resta orfano se il commit della registrazione fallisce | Spazio occupato, nessuna esposizione (chiave non referenziata) | Job di pulizia degli oggetti senza riga in `source_document` (M3.4 o M7) |
| TD-12 | Se storage o DB restano non disponibili oltre i 3 tentativi del job, oppure se un job interrotto esaurisce i tentativi per scadenza del lease (`LeaseExpired`, es. un file che fa terminare il worker a ogni tentativo), il documento resta `uploaded` senza esito; questi documenti non si possono rifiutare e occupano il limite dei 20 in attesa (review M3.4 F-07, M3 chiusura F-02). Il job interrotto ora torna in coda dopo 5 minuti (migrazione `0009`) e il worker sopravvive agli errori del DB. Residui (review delle correzioni S-02, S-03, S-09): il lease non ha fencing (`locked_by` non verificato alla chiusura, nessun `lock_timeout` nelle transazioni del job, nessun heartbeat), la ripresa per `LeaseExpired` non produce un evento di sicurezza attribuibile, l'arresto durante un'attesa può tardare fino a 60 s | L'utente non vede un risultato | Stato e allarme per i job falliti (anche `LeaseExpired`), ripresa manuale, fencing del lease e `lock_timeout` prima di più worker (M7) |
| TD-13 | Parsing dei file non fidati nello stesso processo che tiene la connessione `forge_worker` (che eredita `forge_app`) e legge tutto lo storage; limiti di memoria applicati solo dal codice (review M3 chiusura F-03). Limite di concorrenza dell'upload acquisito dopo la lettura del corpo e dentro il threadpool (F-04) | Difesa in profondità: nessun difetto dimostrato nel parser | Prima di qualunque dato reale, con D-M3-3: sottoprocesso senza credenziali né rete con `RLIMIT_AS`/`RLIMIT_CPU`, ruolo `forge_worker` ridotto; semaforo asincrono prima della lettura |
| ~~TD-02~~ | ~~Identità utente legata al solo `subject`~~ | — | **Risolto 2026-12-07**: migrazione `0005`, review `docs/security-reviews/M2-identity-2026-12-07.md` |
| TD-08 | `app_user.idp_subject` deprecato ma ancora presente; un solo issuer configurabile | Nessun rischio attuale; blocca il cambio di IdP senza fermo | Rimozione della colonna in una migrazione successiva; multi-issuer e tabella di corrispondenza (ADR-015 §6.4–6.5) con nuova review |
| TD-03 | Nessun lockfile con hash; action non fissate per SHA (F-12) | Supply chain | M7 |
| TD-04 | Nessun rate limit né quota (F-13); nessuna quota per tenant su storage e analisi (review M3.1 F-08, M3.2 F-09); documenti in attesa limitati a 20 per tenant (M3.3 F-06), ma senza deduplicazione per SHA-256 né equità tra tenant nella coda dei job; nessun limite ai documenti in revisione e motore ricalcolato 2–3 volte per richiesta di revisione (review M3.4 F-07). Review M3 chiusura F-01: i limiti per tenant erano aggirabili creando tenant a volontà; dal 2026-12-08 un utente possiede al massimo 10 organizzazioni (409 `tenant_limit`), ma restano da fare il limite dei documenti in attesa per utente, l'equità round-robin per tenant nella `forge_claim_job`, le quote di storage e la pulizia dei file dei documenti rifiutati; `check_pending` conta senza serializzare (F-08, scostamento piccolo e interno al tenant). Il tetto conta solo le membership `owner` attive e vale per identità IdP: dipende dalla politica di registrazione dell'IdP (più account aggirano il tetto) e una futura sospensione di tenant libererebbe posti (S-04) | Abuso, costi | M7, prima di qualunque deployment con più clienti |
| TD-05 | Ambiguità residue della specifica: codice motivo per PFN con leasing mancante, `param:period_days` su periodi di 12 mesi, ordine dei motivi concorrenti | Coerenza dei messaggi, non dei numeri | Da chiarire nella prossima versione della specifica |
| TD-06 | E2E in CI su `next dev`, non sulla build di produzione | Copertura parziale | M7 |
| TD-07 | Piano dei conti e tassonomia non allineati in quattro punti (C-01 sotto-voci di C.16/D.18/D.19, C-02 entro/oltre dei crediti immobilizzati, C-03 raggruppamenti dell'abbreviato; C-05: la tassonomia PCI non ripartisce entro/oltre le imposte anticipate C.II.5-ter, quindi un ordinario con 5-ter va sempre in `needs_review` con `breakdown_missing`) | Perdita di dettaglio in ingestione XBRL; nessun effetto sulle formule attuali | Con M3, nuova versione del contratto |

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

Python e npm pinnate, con scheda in `docs/dependencies.md`, approvate il 2026-12-05. Nessuna dipendenza aggiunta in M2, M3.1, M3.2 e M3.3 (upload senza multipart, XML, zip e XBRL con la libreria standard): motore e persistenza usano solo la libreria standard e le dipendenze già approvate.

## 9. Decisioni pendenti del fondatore

1. ADR-015 (IdP): account di prova, piano Zitadel, DPA, presa d'atto della licenza AGPL di Zitadel, scheda dell'immagine Keycloak.
2. Incarico per la revisione professionale delle definizioni (FORMULAS §13) — spesa.
3. D-01…D-12 (MASTER_PLAN §8): restano valide le ipotesi di default.
4. **Licenza della tassonomia XBRL PCI** (azione del fondatore): nessuna licenza trovata; prima dell'uso commerciale chiedere a XBRL Italia una conferma scritta delle condizioni d'uso. Nel repo c'è solo la tabella derivata (`docs/XBRL_PCI.md`).

## 10. Prossime attività

1. **Decisione del fondatore**: passare al "pilota minimo" (M2b completa, report esportabile, M7 ridotto) e avviare subito revisione professionale, IdP, cloud UE, contratti e 3–5 studi pilota.
2. M2b.2: registry `rs-1.0.0`, regole, policy, template, termini vietati; poi il confronto delle valutazioni con i golden. Prima di M2b.2: V2-03 e F-02 (purezza e impronta sui sottopacchetti).
2. Multi-issuer e cambio di IdP (ADR-015 §6.4–6.5) quando l'IdP sarà scelto, con review indipendente.

## 11. Prontezza commerciale

| Prerequisito per un pilota pagante | Stato |
|---|---|
| Analisi di un bilancio caricato dall'utente | ✅ in sviluppo locale: upload, revisione, conferma, analisi e lineage nell'interfaccia (E2E-01b) |
| Interfaccia per le analisi | 🟡 indicatori, origine e **report di check-up stampabile in PDF**; mancano segnali e confronti (M2b) |
| Sito pubblico per presentare l'offerta | 🟡 pronto in locale (`/`, brand Forge, movimento); mancano email reale, privacy, dominio, hosting e prezzi 🔒 |
| IdP reale e MFA in produzione | ⏳ 🔒 |
| Ambiente cloud UE con backup e DR | ⏳ 🔒 |
| Definizioni validate da un professionista | ⏳ 🔒 |
| Audit con ancoraggio esterno | ⏳ |
| Contratti, DPA, informativa privacy | ⏳ 🔒 |

**Prontezza commerciale: 0/7.** Il prodotto non è vendibile. Il valore oggi è un nucleo tecnico verificato: piattaforma multi-tenant e motore deterministico.

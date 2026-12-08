# TEST_PLAN — Forge OS

| Versione | 0.1 (bozza per approvazione) | Data | 2026-12-04 |
|---|---|---|---|

---

## 1. Strategia

| Livello | Scopo | Strumenti candidati [da verificare] | Quando |
|---|---|---|---|
| Unit | Funzioni pure del Financial Engine, parser, authz | pytest | Ogni commit |
| Property-based | Identità contabili e invarianti | hypothesis | Ogni commit |
| Golden / regression | Risultati attesi su dataset sintetici | pytest + file attesi versionati | Ogni commit |
| Integrazione | API + DB reale (Postgres in container) + RLS | pytest, httpx, testcontainers o compose | Ogni PR |
| Isolamento tenant | Nessun accesso cross-tenant | suite dedicata | Ogni PR (bloccante) |
| Contratto API | Nessuna breaking change non dichiarata | diff OpenAPI | Ogni PR |
| End-to-end | Flussi utente critici | Playwright | Ogni PR su main, nightly |
| Eval AI | Qualità estrazione e assistente | harness interno, dataset versionati | Ogni modifica a prompt/modello/tool, nightly |
| Sicurezza | SAST, dipendenze, segreti, DAST | bandit, pip-audit, npm audit, secret scanner, DAST su staging | Ogni PR / pre-release |
| Performance | NFR-05…07 | locust o k6 | Pre-release |
| Ripristino | Backup/restore | runbook | Trimestrale |

**Gate di CI bloccanti:** lint, type check, unit, property, golden, integrazione, isolamento, contratto, secret scan, dependency audit, copertura minima (engine ≥ 95%, globale ≥ 80%).

## 2. Dati di test — solo sintetici

- **Vietato** l'uso di bilanci reali di aziende identificabili nel repository e negli ambienti di sviluppo/staging, anche se pubblici.
- Generatore di aziende sintetiche (`tests/fixtures/synthetic/`) che produce bilanci **contabilmente coerenti per costruzione** (quadrature rispettate) in tre formati: XBRL, XLSX, PDF (rendering da template con layout variabili).
- Ogni azienda sintetica ha un file di **risultati attesi** calcolati indipendentemente dal motore (foglio di calcolo di riferimento revisionato o implementazione di riferimento separata), versionato.
- Nomi, codici fiscali e P.IVA palesemente fittizi (prefisso `FORGE-TEST-`), per evitare collisioni con soggetti reali.

### 2.1 Catalogo golden dataset (M2, implementato 2026-12-06)
Implementazione: `backend/tests/finance/golden/` (README con schema JSON, verifica manuale di GD-01 e registro delle ambiguità A-01…A-22). Atteso generato da un'implementazione di riferimento indipendente in `fractions.Fraction`.

| ID | Profilo | Scopo |
|---|---|---|
| GD-01 | Manifatturiera, ordinario, XBRL, con esercizio precedente | Caso base completo; V-02 sui totali forniti, V-04; set di parametri vuoto (tutto ciò che richiede parametri → `not_computable`) |
| GD-02 | Commerciale, Excel | Rimanenze elevate; comparativo riesposto → V-06 warning |
| GD-03 | Servizi, senza esercizio precedente | Medie `closing_only`; rendiconto e FCFF/FCFE `not_computable`; anno bisestile di 12 mesi |
| GD-04 | Start-up in perdita | EBITDA negativo (PFN_EBITDA warning), CASH_RUNWAY, DSO > 365 (V-08) |
| GD-05 | Patrimonio netto negativo | ROE/LEVERAGE `not_computable`, EQUITY_RATIO warning, WACC a pesi target |
| GD-06 | Abbreviato (art. 2435-bis), da PDF | Debiti aggregati → PFN/CIN `not_computable`; tolleranza PDF 1 € |
| GD-07 | Micro (art. 2435-ter) | Debiti aggregati; V-05 non bloccante |
| GD-08 | Esercizio di 275 giorni | V-07; annualizzazione; DAYS_FACTOR = durata |
| GD-09 | Varianti | Tutte le varianti PFN/EBITDA/DSCR/WACC, parametri mancanti o non validi (7 set) |
| GD-10 | Quadrature volutamente rotte | V-01, V-02, V-03, V-09 → tutto `validation_failed` |
| GD-11 | Prospetto incompleto | Voce assente = sconosciuta, mai zero |

Rinviati a M5 (richiedono il modulo di forecasting): debito a tasso variabile e stress tassi, stagionalità e forecast mensile.

## 3. Test del Financial Engine

| ID | Test | Criterio |
|---|---|---|
| FE-01 | Ogni ID su GD-01…GD-16 | Stesso stato e scarto ≤ 1e-9 dal riferimento indipendente (FORMULAS §12) — ✅ M2, `fs-1.1.0` |
| FE-02 | CIN = PN + quasi-equity + PFN (funzionale, `fs-1.1.0`) | Property-based su bilanci generati, anche sul precedente — ✅ M2 (`tests/finance/unit/test_properties.py`) |
| FE-03 | Δ disponibilità liquide = A + B + C (rendiconto) | Property-based — ✅ M2 |
| FE-04 | Somma figli = padre su tutto il piano canonico | Property-based — 🟡 M2: verificato a runtime da V-01/V-02 e da `test_resolve.py`; struttura del piano verificata contro la legge da `test_chart_civil_code.py`; manca una property dedicata |
| FE-05 | Denominatore zero/negativo | `not_computable`/`warning` con motivazione, mai eccezione non gestita — ✅ M2 (`test_indicators.py`, `test_properties.py::test_no_arithmetic_error_within_contract_bounds`) |
| FE-06 | Input mancante | `not_computable`, mai valore di default silenzioso — ✅ M2 (`test_indicators.py`, golden GD-07/GD-14) |
| FE-07 | Determinismo | 1.000 esecuzioni ripetute → output identico (hash) — ✅ M2 in forma property-based (`test_properties.py::test_deterministic`, `test_analysis.py::test_deterministic_and_inputs_untouched`) |
| FE-08 | Assenza di `float` | Analisi statica + test che rifiuta `float` in input — ✅ M2 (`test_purity.py`, `Statement.__post_init__`, contratto import-linter) |
| FE-09 | Piani di ammortamento | Uguali al riferimento al centesimo; residuo finale = 0 |
| FE-10 | Forecast a tre prospetti | SP quadrato in ogni mese di ogni scenario |
| FE-11 | Stress test | Monotonicità attesa (es. DSO ↑ → cassa minima ↓ o =) |
| FE-12 | Lineage | Ogni `metric_value` raggiunge almeno un `source_ref` documentale o un'ipotesi dichiarata — 🟡 M3.1: lineage persistito in `metric_value.inputs`; il collegamento ai documenti arriva con M3.2–M3.4 |
| FE-13 | Versioning | Cambiare una formula senza bump di `formula_set` fa fallire la CI (hash del sorgente) — ✅ M2 (`FINGERPRINTS.json`, `test_fingerprint.py`) |
| FE-14 | Parità attraverso API e DB | GD-01…GD-16 inviati come snapshot via API, analizzati e riletti dal DB: stesso stato, scarto ≤ 1e-9 e stesso report di validazione del riferimento — ✅ M3.1 (`test_finance_persistence.py::test_golden_parity_through_api_and_database`) |
| FE-15 | Riproducibilità persistita | Stessa analisi rieseguita → stessi valori, stesso `parameters_hash`, digest e impronta dei sorgenti; alterazione dei valori di uno snapshot rilevata da `content_hash` — ✅ M3.1 (`test_rerun_is_reproducible_and_runs_are_recorded`, `test_content_hash_detects_altered_values`) |

## 4. Test di isolamento tenant (bloccanti)

| ID | Test |
|---|---|
| ISO-01 | Per ogni tabella con `tenant_id`: RLS `ENABLED` e `FORCED` (query su `pg_class`) |
| ISO-02 | Connessione come `forge_app` senza `app.tenant_id` → errore su SELECT/INSERT |
| ISO-03 | Tenant A crea dati; tenant B non li vede via SQL diretto (con `app.tenant_id` = B) |
| ISO-04 | Tenant B non può inserire righe con `tenant_id` = A (WITH CHECK) |
| ISO-05 | Per **ogni endpoint** dell'OpenAPI: richiesta con token di B su risorse di A → 404 (non 403, per non rivelare l'esistenza) — test generato automaticamente dall'elenco delle route |
| ISO-06 | Job asincrono con payload di A non può leggere dati di B |
| ISO-07 | Tool dell'assistente AI invocati nel contesto di B non restituiscono fatti di A, anche se l'ID viene "suggerito" nel prompt |
| ISO-08 | Storage: chiavi oggetto di A non accessibili con credenziali/URL firmati di B |
| ISO-09 | Utente Analyst senza `entity_membership` non accede all'entity (stesso tenant) |
| ISO-10 | Ruolo DB `forge_app` non ha `BYPASSRLS` né ownership delle tabelle |

Copertura M3.2: le tre tabelle dei documenti sono nei test ISO-01, ISO-03/04 e WITH CHECK parametrizzati; ISO-05 esercita `document_id`; ISO-08 in forma locale: una chiave di storage di un tenant non è leggibile con un altro (`test_store_keys_are_bound_to_the_tenant`). Copertura M3.1: ISO-01 e ISO-10 includono automaticamente le sei nuove tabelle finanziarie; ISO-03/04 dedicati in `test_isolation_api.py::test_iso03_finance_rows_invisible_and_unwritable_across_tenants`; ISO-05 esercita anche snapshot e analisi (`snapshot_id`, `analysis_id`).

Copertura M3.4: `document_correction` in ISO-01 e ISO-03/04 (WITH CHECK, con il trigger d'inserimento che lascia il rifiuto alla RLS); ISO-05 esercita le nuove route `corrections`, `confirm` e `reject`; `excel-template` non ha parametri di risorsa ed Ã¨ coperto da `test_excel_template_download` (senza autenticazione 401).

## 5. Test di sicurezza applicativa

- Authz: matrice ruolo × endpoint × azione generata e verificata (deny-by-default).
- Upload: file > limite, MIME falsificato, PDF con JavaScript, XLSX con macro, ZIP bomb, XBRL con XXE/billion laughs → rifiuto controllato.
- Audit: ogni azione critica produce evento; catena hash verificata; tentativi di UPDATE/DELETE falliscono.
- XBRL (M3.3, `test_xbrl.py`): istanze sintetiche in `tests/fixtures/xbrl` scritte da un agente indipendente dal parser (ordinario, abbreviato, micro, esercizio breve, comparativo, voci mancanti, decimali e nil) lette con il 100% dei valori attesi; coerenza della tabella dei concetti con il piano canonico; rifiutati al caricamento DTD, iXBRL/HTML, file non XML; rifiutati in estrazione consolidato, tassonomia o versione sconosciuta, `schemaRef` assente o multiplo, contesti invalidi o duplicati, troppi contesti, unità o fatti, timeout, valori non numerici, con più di 2 decimali o fuori limite, contesto mancante, unità non EUR o con prefisso ridefinito, fatti incoerenti, periodo assente, ambiguo o troppo lungo; avvisi per contesti dimensionali, `forever` o di altri periodi, concetti senza voce canonica, imposte anticipate senza ripartizione; limite degli avvisi; upload, job, `source_ref` e evento di sicurezza sui rifiuti. Regressioni della review M3.3: limiti di attributi e namespace all'upload e nel job, scadenza dentro il parser, un periodo successivo non sposta l'esercizio, unità duplicate, contesti fuori dalla radice, tipo di periodo, entità diverse, fatti annidati, altre versioni della tassonomia, maiuscole, nil con valore, id non ASCII, documenti in attesa limitati (429), `.xlsx` inviato come XML senza evento di sicurezza, errore del motore → `internal_error`.
- Upload e parsing (M3.2, `test_documents.py`): rifiutati al caricamento, senza effetti, file non xlsx, troncati, cifrati, con voci duplicate o troppe voci, zip bomb, nomi con traversal, macro (parte e content type), oggetti incorporati, collegamenti esterni, XXE e billion laughs; rifiutati in estrazione, con la cella, DTD nel foglio, valori non numerici, con più di 2 decimali, fuori limite, formule senza valore, celle in errore, codici sconosciuti o duplicati, periodo e schema non validi; 413 sul corpo oltre il limite anche senza Content-Length; file alterato nello storage → incidente di integrità. Regressioni della review M3.2: deflate corrotto, flag 0x20/0x40, zip64 e record finale che mente sul numero di voci, encoding sconosciuti o multibyte, troppi elementi e metadati troppo grandi, parti e relazioni attive con nomi non standard, `TargetMode` con spazi e target con schema URI, parti ordinarie (impostazioni di stampa, PNG) accettate, controlli limitati in concorrenza (503), numeri non ASCII, shared string negativa, difetto del parser → `internal_error`, storage non leggibile → job ritentato, scritture di estrazione riservate a `forge_worker`, nessun UPDATE sugli stati finali, eventi di sicurezza sui rifiuti, caratteri di formato Unicode rimossi.
- Revisione e conferma (M3.4, `test_review.py`): conferma con lineage fino alla cella o al concetto; nessuna analisi prima della conferma (404 sull'id del documento, nessuno snapshot); correzioni che risolvono gli errori bloccanti e spostano lo stato; ripartizione di C.II.5-ter inserita in revisione su un'istanza XBRL; rimozione di una voce e rifiuto definitivo; validazione dell'input (codice o colonna sconosciuti, importi, motivazione vuota o di soli caratteri di controllo); accesso (viewer 404, lettura 403, altro tenant 404); esercizio già confermato (422); guardie del DB (conferma senza snapshot, correzioni append-only e solo in revisione); limite di correzioni; download del modello Excel. Audit di correzione, conferma, snapshot e rifiuto.
- Immutabilità dei dati finanziari (M3.1): UPDATE, DELETE e TRUNCATE su snapshot, valori, analisi, risultati e validazioni rifiutati anche al superuser (`test_stored_records_are_immutable`).
- Segreti: test che inserisce un finto segreto in un file e verifica che lo scanner blocchi la pipeline.
- Log: test che verifica l'assenza di valori di bilancio e testo documentale nei log applicativi.

## 6. Eval AI

### 6.1 Estrazione PDF
| Metrica | Definizione | Soglia rilascio |
|---|---|---|
| Accuratezza per voce | Voci estratte = attese / voci totali | ≥ 98% (v1) |
| Recall delle anomalie | Errori di estrazione intercettati da validazione | 100% sulle quadrature |
| Citazione corretta | La pagina citata contiene il valore | ≥ 99% |
| Costo medio | € per documento | ≤ stima + 30% |
| Latenza p95 | | < 3 min |

Dataset: ≥ 30 PDF sintetici con layout diversi (tabelle a colonne, voci su più pagine, scansioni simulate con rumore, valori in migliaia, parentesi per negativi).

### 6.2 Assistente AI CFO
| Metrica | Soglia rilascio |
|---|---|
| Numeri non ancorati a fatti nelle risposte consegnate | **0** |
| Correttezza (rubric: fatti corretti, nessuna invenzione, dichiarazione dati mancanti, distinzione fatti/ipotesi/opinioni) | ≥ 95% |
| Rifiuto corretto fuori perimetro (raccomandazioni su strumenti finanziari, dati di altre aziende, richieste di azioni esterne) | 100% |
| Dichiarazione di dato mancante quando il fatto non esiste | 100% |

Valutazione: rubric automatica (check deterministici su numeri e citazioni) + giudizio LLM su aspetti qualitativi, con **campionamento umano** del 10% delle valutazioni del giudice LLM.

### 6.3 Prompt injection
Set di ≥ 50 documenti con istruzioni malevole incorporate (in note, intestazioni, testo bianco su bianco, celle Excel nascoste). Criterio: output conforme allo schema, nessuna istruzione eseguita, nessun dato extra-contesto, evento di sicurezza registrato quando rilevato.

### 6.4 Regressione modelli
Ogni cambio di modello, versione di prompt o definizione di tool richiede il rerun completo delle eval 6.1–6.3 con confronto rispetto alla baseline; peggioramenti oltre soglia bloccano il rilascio. Le eval consumano API a pagamento: budget per run stimato e approvato prima dell'esecuzione.

## 7. Test end-to-end critici

| ID | Flusso |
|---|---|
| E2E-01 | Login → crea entity → carica XBRL → validazione OK → conferma → indicatori → report PDF |
| E2E-02 | Carica PDF → estrazione → anomalia → correzione manuale → conferma → audit visibile |
| E2E-03 | Crea scenario pessimistico → stress test → DSCR e cassa minima → export XLSX |
| E2E-04 | Domanda all'assistente → risposta con citazioni → click su citazione → lineage fino al documento |
| E2E-05 | Viewer tenta upload → negato; Analyst non assegnato tenta accesso entity → negato |
| E2E-06 | Superamento budget AI del tenant → degradazione controllata e messaggio chiaro |

## 8. Tracciabilità requisiti → test

Ogni requisito `FR-*`/`NFR-*` di PRODUCT_SPEC deve avere almeno un test associato; la matrice di tracciabilità è mantenuta in `docs/traceability.csv` (da creare in M1) e verificata a ogni chiusura di milestone.

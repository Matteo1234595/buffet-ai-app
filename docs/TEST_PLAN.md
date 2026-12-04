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

### 2.1 Catalogo golden dataset (minimo M2)
| ID | Profilo | Scopo |
|---|---|---|
| GD-01 | Manifatturiera, ordinario, 3 esercizi, utile | Caso base completo |
| GD-02 | Commerciale, abbreviato | Debiti aggregati → PFN `not_computable` senza input |
| GD-03 | Micro-impresa | Schema 2435-ter |
| GD-04 | Servizi, PN negativo | ROE `not_computable`, warning |
| GD-05 | Start-up in perdita, EBITDA negativo | PFN/EBITDA warning |
| GD-06 | Esercizio di 9 mesi | Annualizzazione e warning |
| GD-07 | Alta leva con finanziamenti soci | Varianti PFN |
| GD-08 | Debito a tasso variabile | Stress tassi |
| GD-09 | Forte stagionalità | Forecast mensile |
| GD-10 | Quadrature volutamente rotte | Validazione bloccante |

## 3. Test del Financial Engine

| ID | Test | Criterio |
|---|---|---|
| FE-01 | Ogni indicatore su GD-01…GD-09 | Uguaglianza esatta (Decimal) con atteso |
| FE-02 | CIN = PN + PFN (funzionale) | Property-based su bilanci generati |
| FE-03 | Δ disponibilità liquide = A + B + C (rendiconto) | Property-based |
| FE-04 | Somma figli = padre su tutto il piano canonico | Property-based |
| FE-05 | Denominatore zero/negativo | `not_computable`/`warning` con motivazione, mai eccezione non gestita |
| FE-06 | Input mancante | `not_computable`, mai valore di default silenzioso |
| FE-07 | Determinismo | 1.000 esecuzioni ripetute → output identico (hash) |
| FE-08 | Assenza di `float` | Analisi statica + test che rifiuta `float` in input |
| FE-09 | Piani di ammortamento | Uguali al riferimento al centesimo; residuo finale = 0 |
| FE-10 | Forecast a tre prospetti | SP quadrato in ogni mese di ogni scenario |
| FE-11 | Stress test | Monotonicità attesa (es. DSO ↑ → cassa minima ↓ o =) |
| FE-12 | Lineage | Ogni `metric_value` raggiunge almeno un `source_ref` documentale o un'ipotesi dichiarata |
| FE-13 | Versioning | Cambiare una formula senza bump di `formula_set` fa fallire la CI (hash del sorgente) |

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

## 5. Test di sicurezza applicativa

- Authz: matrice ruolo × endpoint × azione generata e verificata (deny-by-default).
- Upload: file > limite, MIME falsificato, PDF con JavaScript, XLSX con macro, ZIP bomb, XBRL con XXE/billion laughs → rifiuto controllato.
- Audit: ogni azione critica produce evento; catena hash verificata; tentativi di UPDATE/DELETE falliscono.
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

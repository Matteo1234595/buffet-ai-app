# Proposta di avvio M3 — Ingestione XBRL ed Excel, persistenza e API del motore

| Campo | Valore |
|---|---|
| Data | 2026-12-07 |
| Stato | **Proposta — in attesa di approvazione del fondatore**. Nessun lavoro M3 è iniziato |
| Autore | CTO / orchestrator (Claude Code) |
| Riferimenti | ROADMAP §2 M3, PRODUCT_SPEC §5.2–5.4, ARCHITECTURE §4.1, DATABASE_SCHEMA §6, SECURITY §4.4 e §10, FORMULAS_fs-1.1.0 |

> Convenzione: **[F]** fatto verificato · **[I]** ipotesi da validare · **[O]** raccomandazione.

---

## 1. Sintesi e decisione richiesta

Oggi il motore `fs-1.1.0` è una libreria collaudata ma inutilizzabile da un cliente: non c'è modo di caricare un bilancio, confermarlo, salvarlo e ottenere un'analisi [F: FORGE_STATUS §2, §11]. M3 chiude questo vuoto con il primo percorso reale **documento → revisione umana → snapshot immutabile → analisi persistita con lineage**, per due formati deterministici (XBRL ed Excel con template Forge). Il PDF resta in M4.

**Decisione richiesta (§10):** approvare l'avvio di M3 con il perimetro del §3, **senza nuove dipendenze software e senza spese**. Due punti secondari richiedono un sì esplicito: il download della tassonomia XBRL ufficiale (D-M3-2) e la politica antimalware provvisoria (D-M3-3).

**Costo stimato:** 0 €. Nessuna risorsa cloud, nessun servizio di terzi, nessuna chiamata LLM.

## 2. Punto di partenza

| Prerequisito (ROADMAP: M3 dipende da M2) | Stato |
|---|---|
| Motore deterministico con validazioni, riclassificazioni, 72 indicatori, lineage | ✅ [F] |
| Golden test verdi e indipendenti, copertura 99% | ✅ [F] |
| Revisione professionale delle definizioni (2 exit criteria M2 su 5) | ⏳ 🔒 richiede spesa |
| Piattaforma: RLS, audit, job, identità (issuer, subject) | ✅ [F] |

[O] **Avviare M3 senza attendere la chiusura formale di M2.** I due exit criteria mancanti di M2 dipendono da un incarico professionale esterno, non dal codice, e non bloccano l'ingestione. Il rischio è contenuto: se la revisione cambierà una definizione, nascerà `fs-1.2.0`, e le analisi già salvate resteranno riproducibili perché ognuna registra il proprio formula set (§5). M2 resta aperta finché la revisione non è avviata.

## 3. Perimetro

### 3.1 Incluso
| # | Blocco | Requisiti coperti |
|---|---|---|
| B1 | **Persistenza**: documenti sorgente, esercizi, snapshot immutabili e versionati, analisi con parametri, risultati e lineage | FR-ING-06, FR-ING-07, FR-VAL-05, FR-FIN-11 |
| B2 | **API del motore**: avvio di un'analisi su snapshot confermati, lettura dei risultati con formula, varianti, motivazioni e lineage | FR-FIN-01…08, FR-FIN-10, FR-FIN-11 |
| B3 | **Ingestione Excel con template Forge** (un foglio per esercizio, codici del piano canonico) | FR-ING-02, FR-ING-05 (dichiarato nel template) |
| B4 | **Ingestione XBRL** (istanza del bilancio depositato, tassonomia PCI italiana) con rilevamento dello schema | FR-ING-01, FR-ING-05, FR-ING-06 |
| B5 | **Validazione e revisione**: report anomalie (V-01…V-09 del motore), correzioni manuali con audit, conferma esplicita, nessuna analisi su dati non confermati | FR-VAL-01…07 |
| B6 | **UI di revisione e conferma** nel frontend esistente, con il design system minimo necessario (token, tabelle numeriche, stati) | Traccia design system (ROADMAP §2bis) |

### 3.2 Escluso (e dove va)
| Escluso | Motivo | Dove |
|---|---|---|
| PDF | Richiede AI e la decisione D-04 sulla residenza dei dati | M4 |
| Excel libero con mapping assistito (FR-ING-03) | Richiede AI | M4/M6 |
| Scansione antimalware con motore esterno | Servizio o software da approvare; vedi politica provvisoria D-M3-3 | M7, prima di qualunque dato reale |
| Object storage cloud e cifratura per tenant (KMS) | Risorsa cloud a pagamento | M7 |
| Inline XBRL (iXBRL), bilanci IFRS, consolidati | Fuori dal perimetro v1 o di `fs-1.1.0` (FORMULAS §11) | Dopo la beta |
| Confronti, trend, alert | Sopra il motore, non ingestione | M2b |
| Export PDF/XLSX dei report | Reporting | M6 |

## 4. Architettura

Nuovo modulo `forge.ingestion`, sopra `forge.platform` e `forge.finance.engine` e sotto `forge.api`: può usare piattaforma e motore, mentre il motore resta puro e non lo vede. Il contratto import-linter viene esteso di conseguenza.

```
POST /documents (upload) ─▶ storage locale (chiave opaca, SHA-256, sola scrittura)
   └─▶ job ingest(document_id)            [tenant_transaction del job, ISO-06]
         ├─ excel_template → parser → extracted_item (sheet!cell)
         └─ xbrl           → parser → mapping concetto→codice canonico → extracted_item (concept, contextRef)
   └─▶ validazione con il motore (V-01…V-09 su Statement provvisorio)
         ├─ nessun errore → needs_confirmation
         └─ errori        → needs_review (report anomalie, correzioni manuali con audit)
POST /documents/{id}/confirm ─▶ statement_snapshot (immutabile, versione, content_hash) + audit
POST /analyses {snapshot corrente, snapshot precedente?, parametri} ─▶ engine.analyze()
   └─▶ analysis_run + metric_value (+ inputs come lineage) ; solo su snapshot confermati
```

Scelte [O]:
1. **Il motore resta l'unico validatore.** L'ingestione costruisce uno `Statement` provvisorio e chiama le validazioni del motore: un solo codice di quadratura, già coperto da golden test.
2. **Snapshot immutabili a livello DB**: trigger che rifiutano UPDATE/DELETE (stesso schema di `audit_event`). Una correzione crea `version + 1`.
3. **Analisi riproducibili**: ogni `analysis_run` registra snapshot usati, parametri canonici (JSON con chiavi ordinate), `formula_set`, `formula_set_digest` e impronta del codice. Ricalcolare con lo stesso formula set deve dare gli stessi valori (test).
4. **Lineage in M3 come `metric_value.inputs` (jsonb)**, che replica `MetricResult.inputs` e punta a `line_item_value` → `extracted_item.source_ref`. La tabella grafo `lineage_edge` di DATABASE_SCHEMA è rinviata a M6, quando servirà la navigazione dell'assistente. È una deviazione dichiarata dallo schema documentato, reversibile.
5. **Storage**: interfaccia `DocumentStore` con un'unica implementazione su filesystem locale in M3 (directory fuori dal repo, chiavi generate dal server, mai dal nome del file). L'implementazione cloud arriva in M7.
6. **Nessuna nuova dipendenza** (§7): parsing XML con la libreria standard, protetto da un modulo `safe_xml` che rifiuta DTD ed entità; lettura `.xlsx` come archivio zip con limiti espliciti.

## 5. Modello dati (migrazioni `0006`+)

Allineato a DATABASE_SCHEMA §6, con le differenze dichiarate. Tutte le tabelle hanno `tenant_id`, RLS abilitata e forzata, policy per tenant, test di isolamento ISO-01…03 nella stessa modifica (CLAUDE.md §2.6), scoping per entity applicato come per `entity`.

| Tabella | Contenuto | Note |
|---|---|---|
| `source_document` | file caricato: tipo, nome originale (solo visualizzazione), chiave di storage, SHA-256, dimensione, stato | Stati: `uploaded → extracting → needs_review / needs_confirmation → confirmed / rejected`; `malware_scan_status` = `not_scanned` in M3 (D-M3-3) |
| `extraction_run` | metodo, versione del parser, esito, tempi | `xbrl_parser`, `excel_template` |
| `extracted_item` | codice canonico, esercizio, valore `numeric(20,2)`, `source_ref`, etichetta originale, eventuale `user_override` | Ogni override produce un evento di audit con valore precedente e nuovo |
| `fiscal_period` | esercizio dell'entity: inizio, fine | Esercizi non di 12 mesi ammessi e dichiarati (V-07); **modifica in M3.1:** nessun vincolo con il `fiscal_year_end` corrente (un cambio di chiusura produce proprio un esercizio breve, es. GD-08), si rifiuta invece la sovrapposizione con un altro periodo della stessa entity |
| `statement_snapshot` | snapshot confermato: schema, completezza, versione, `content_hash`, chi e quando | Immutabile (trigger); `UNIQUE (entity, period, version)` |
| `line_item_value` | valori dello snapshot per codice canonico, con riferimento all'`extracted_item` | Immutabile |
| `analysis_run` | snapshot corrente e precedente, parametri, formula set, digest, impronta | **Nuova** rispetto a DATABASE_SCHEMA |
| `metric_value` | risultato per indicatore: valore `numeric(28,10)` o NULL, stato, motivazioni, varianti, `inputs` jsonb | Una riga per ID di `fs-1.1.0` per analisi (72) |
| `validation_item` | esiti V-01…V-09 dell'analisi o della revisione | **Nuova**, per esporre il report anomalie |

## 6. API (v1, RFC 9457, permessi esistenti)

| Metodo e percorso | Permesso | Note |
|---|---|---|
| `POST /api/v1/entities/{id}/documents` | scrittura sull'entity | multipart; limiti del §7; risposta 202 con id del job |
| `GET /api/v1/documents/{id}` | lettura | stato, report anomalie, voci estratte con `source_ref` |
| `PATCH /api/v1/documents/{id}/items/{item}` | scrittura | correzione manuale con motivazione obbligatoria; audit |
| `POST /api/v1/documents/{id}/confirm` · `/reject` | scrittura | conferma solo senza errori bloccanti; crea lo snapshot; audit |
| `GET /api/v1/entities/{id}/snapshots` | lettura | versioni per esercizio |
| `POST /api/v1/entities/{id}/analyses` | scrittura | snapshot confermati + `AnalysisParameters`; **409 se uno snapshot non è confermato** |
| `GET /api/v1/analyses/{id}` | lettura | risultati, motivazioni, varianti, lineage fino alla cella o al concetto XBRL |

Il dettaglio dei permessi (es. un `viewer` può leggere analisi ma non crearle) segue la matrice esistente in `authz/roles.py`, estesa con permessi `document.*` e `analysis.*` dichiarati nella stessa modifica.

**Note M3.2** (scelte tecniche reversibili, nel perimetro approvato):
- un file Excel contiene **un** prospetto (colonna dell'esercizio e comparativo), non un foglio per esercizio: ogni esercizio è un documento, così che conferma, versione e lineage restino uno a uno con lo snapshot;
- l'upload invia il file come corpo della richiesta, con il nome in un'intestazione: niente multipart, che in FastAPI richiede una dipendenza in più;
- il contenitore è controllato in modo sincrono all'upload, così un file pericoloso è rifiutato subito e non viene mai salvato; la lettura del contenuto avviene nel job, con limite di righe e di tempo;
- `extracted_item` è immutabile: le correzioni manuali di M3.4 saranno record separati con audit, non un `user_override` sulla riga.

**Note M3.4** (scelte tecniche reversibili, nel perimetro approvato):
- le correzioni sono righe di `document_correction` (append-only, motivazione obbligatoria), non modifiche di `extracted_item`. L'API è `POST /api/v1/documents/{id}/corrections` con `{column, code, value, reason}`, al posto del `PATCH …/items/{item}` del §6: una correzione può anche **aggiungere** una voce che l'estrazione non ha trovato (es. la ripartizione entro/oltre di C.II.5-ter, TD-07 C-05) o **rimuoverla** (`value = null`), e un'operazione su una riga esistente non lo permetterebbe. Il valore effettivo è l'ultima correzione, altrimenti il valore estratto;
- dopo ogni correzione il motore ricalcola il report anomalie (resta l'unico validatore) e il documento passa tra `needs_review` (errori bloccanti) e `needs_confirmation`;
- la conferma blocca la riga del documento, crea lo snapshot con il lineage di ogni valore (`line_item_value.source_ref`: cella, concetto e contesto, oppure la correzione) e porta il documento a `confirmed` nella stessa transazione. Un trigger impedisce `confirmed` senza uno snapshot del documento;
- "nessuna analisi su dati non confermati": le analisi accettano solo id di snapshot, e uno snapshot da documento esiste solo dopo la conferma. Un id di documento o di uno snapshot inesistente risponde 404, la conferma di un documento con errori bloccanti risponde **409** (`not_confirmable`), come ogni operazione su un documento non in revisione (`not_under_review`);
- non si correggono le intestazioni (esercizio, schema, completezza): un documento con l'intestazione sbagliata si rifiuta e si ricarica corretto;
- il modello Excel si scarica da `GET /api/v1/documents/excel-template`.

**Nota M3.1:** snapshot e analisi usano il livello di accesso all'entity (lettura/scrittura, con il tetto del ruolo), come le route di `entities.py`; non sono stati introdotti permessi `analysis.*` separati perché non distinguerebbero nessun caso in più. I permessi `document.*` saranno valutati con M3.2.

**Decisione sui permessi `document.*` (chiusura M3, review F-07).** Upload, correzione, conferma e rifiuto richiedono tutti l'accesso in scrittura all'entity, con il tetto del ruolo (`viewer` e `external_auditor` non scrivono). Non sono stati introdotti permessi `document.*` distinti: oggi non separerebbero nessun ruolo esistente, e la stessa persona può correggere e confermare. Il doppio controllo (chi corregge non conferma) resta un'opzione per tenant da valutare con il fondatore prima della beta (decisione pendente D-M3-5 in `RIPRESA.md`). La conferma resta legata alla revisione mostrata (`review_token`, registrato in `document.confirm`).

## 7. Sicurezza dell'upload e del parsing (PR sensibile: review §10 obbligatoria)

| Minaccia | Controllo |
|---|---|
| XXE, entità esterne, billion laughs | `safe_xml`: rifiuto di qualunque `DOCTYPE`, dichiarazione di entità o riferimento esterno prima del parsing; test con i payload classici |
| Zip bomb (`.xlsx` è uno zip) | limite su dimensione compressa (20 MB, FR-ING-08), dimensione decompressa totale, rapporto di compressione, numero di voci; lettura in streaming con interruzione al superamento |
| Macro e contenuti attivi | estensione e contenuto: solo `.xlsx`; rifiuto di `vbaProject.bin`, oggetti incorporati, collegamenti esterni |
| Formule nel foglio | accettati solo valori numerici; una cella con formula è ammessa solo se ha un valore in cache, ed è segnalata nel report |
| Path traversal, nomi malevoli | la chiave di storage è generata dal server; il nome originale è solo testo da visualizzare, normalizzato e troncato |
| File enormi o lenti | limiti di dimensione prima della lettura completa; parsing nel job, con timeout e numero massimo di fatti/celle |
| Accesso cross-tenant o cross-entity | RLS su ogni tabella; il documento eredita tenant ed entity dal contesto verificato; test ISO e ISO-09 estesi |
| Dati C4 in log ed errori | i messaggi citano codici e posizioni (foglio, cella, concetto), mai valori |
| Malware | M3 non ha uno scanner: vedi D-M3-3 |

## 8. Dipendenze

[O] **Nessuna nuova dipendenza.** Alternative valutate:

| Opzione | Pro | Contro [F: PyPI, 2026-12-07] |
|---|---|---|
| Libreria standard (`zipfile`, `xml.etree` con guardia `safe_xml`) — **raccomandata** | Nessuna superficie aggiunta; controllo completo su limiti e formati; il template è nostro e semplice | Più codice da scrivere e testare (stimato 400–600 righe); va revisionato |
| `defusedxml` 0.7.1 (PSF) | Protezione XML collaudata | Ultimo rilascio 2021-03-08; replicabile in poche righe |
| `openpyxl` 3.1.5 (MIT) + `et-xmlfile` 2.0.0 (MIT) | Lettore `.xlsx` completo | Superficie molto più ampia del necessario per un template a valori; ultimo rilascio 2024-06-28 |
| Arelle (processore XBRL completo) | Validazione completa della tassonomia | Pesante; serve solo un sottoinsieme (contesti, unità, fatti numerici) |

Se in corso d'opera una dipendenza si rivelasse necessaria, si compila la scheda di CLAUDE.md §5 e si chiede l'approvazione prima di aggiungerla.

## 9. Piano di lavoro, test ed exit criteria

### 9.1 Incrementi (ciascuno con CI verde, documentazione e commit propri)
| # | Incremento | Durata stimata [I] |
|---|---|---|
| M3.1 | Tabelle, migrazioni, RLS e test di isolamento; snapshot immutabili; API delle analisi su snapshot creati da un input JSON strutturato (`source_kind = manual`, solo per test e sviluppo) | 4–6 giorni |
| M3.2 | Storage locale, upload con limiti, job di ingestione, template Excel e parser | 4–6 giorni |
| M3.3 | Parser XBRL, mapping concetti PCI → piano canonico, istanze sintetiche | 5–8 giorni |
| M3.4 | Revisione, correzioni, conferma, report anomalie; UI | 4–6 giorni |
| M3.5 | Security review indipendente, correzioni, E2E completo, chiusura | 2–4 giorni |

Totale stimato **3–4 settimane**, coerente con la ROADMAP. Agenti: autore e revisore distinti. I fixture di test XBRL ed Excel sono scritti da un agente che non legge i parser, come per i golden test del motore.

### 9.2 Exit criteria (ROADMAP M3, resi verificabili)
- [x] 100% di corrispondenza tra valori attesi e importati su almeno 6 istanze XBRL sintetiche (ordinario, abbreviato, micro, esercizio breve, con comparativo, con voci mancanti) costruite secondo la tassonomia. — M3.3: 7 istanze in `backend/tests/fixtures/xbrl` scritte da un agente indipendente dal parser, 7/7 con il 100% dei valori, anche attraverso upload e job (`test_xbrl.py`).
- [x] Stessa verifica su almeno 4 file Excel sintetici dal template. — M3.2: 6 file dal template costruiti dai golden dataset GD-01, 03, 06, 07, 08, 14 (indipendenti dal parser), letti esattamente attraverso upload e job (`test_documents.py::test_template_values_extracted_exactly`).
- [x] Test sui file malformati o malevoli: XXE, billion laughs, zip bomb, macro, formule senza valore, file troncati, codici sconosciuti, valori non numerici o con più di 2 decimali. Tutti rifiutati con un errore RFC 9457 e nessun effetto parziale. — M3.5: all'upload 422 `application/problem+json` e nulla registrato né scritto nello storage (`test_upload_refusals_leave_nothing_behind` per Excel, `test_xbrl_upload_refusals_leave_nothing_behind` per XBRL: DTD, XXE, entità annidate, file troncati, zip bomb dichiarate, macro, contenuti attivi, link esterni); nel job `rejected` senza voci estratte, senza snapshot e con la conferma rifiutata (409), verificato anche sul DB (`_assert_no_partial_effect`: errori di contenuto, DTD nel foglio, archivio corrotto, dimensioni dichiarate false, valori XBRL non validi, concetti con maiuscole diverse, consolidato). Limite complessivo dell'archivio (`test_archive_total_uncompressed_limit`). I concetti XBRL fuori tabella sono ignorati per scelta, e una voce persa così emerge come V-02 (`XBRL_PCI.md`).
- [x] Nessuna analisi possibile su un documento non confermato (test API, 409). — M3.4: le analisi accettano solo snapshot, creati solo dalla conferma (trigger DB); 404 sull'id del documento, 409 sulla conferma con errori bloccanti e su ogni operazione fuori revisione (`test_review.py`). Vedi le note M3.4 al §6.
- [x] Audit per upload, correzioni manuali, conferma, rifiuto e avvio delle analisi. — `document.upload` (`test_documents.py`), `document.correct` con valore precedente e nuovo, `document.confirm`, `snapshot.create`, `document.reject` (`test_review.py`), `analysis.create` (`test_finance_persistence.py`).
- [x] Snapshot e valori immutabili a livello DB (test di UPDATE/DELETE rifiutati). — Snapshot e valori dal M3.1 (`test_finance_persistence.py`); correzioni append-only e documento confermato in stato finale dal M3.4 (`test_review.py::test_database_guards`).
- [x] Ricalcolo riproducibile: stessa analisi, stessi valori, stesso digest. — `test_finance_persistence.py::test_rerun_is_reproducible_and_runs_are_recorded`.
- [x] Test di isolamento verdi per ogni nuova tabella; copertura ≥ 80% su `ingestion`. — ISO-01…05 su tutte le tabelle di M3.1, M3.2 e M3.4 (`document_correction`); copertura dei moduli di `forge.ingestion` 92–99% (`make check` del 2026-12-08).
- [x] E2E: upload → revisione → conferma → analisi → lettura del lineage fino alla cella o al concetto. — 2026-12-08: E2E-01b in CI (`frontend/e2e/flows.spec.ts`) con API, worker e Postgres sul runner: XBRL sintetico `ordinario-full` → V-02 → correzione motivata di SP.C.II.5ter.E → conferma → "Esegui analisi" → scheda "Origine" dei ricavi fino al concetto `itcc-ci:ValoreProduzioneRicaviVenditePrestazioni` → documento.
- [x] Security review indipendente completata con la checklist §10. — `docs/security-reviews/M3-closing-2026-12-08.md` (M3 nel suo insieme, approvabile con correzioni: F-01, F-02, F-05, F-06 corretti; F-03, F-04, F-07, F-08, F-09 registrati) e `docs/security-reviews/M3-closing-fixes-2026-12-08.md` (review delle correzioni: S-01, S-06, S-07, S-08 corretti, residui in TD-04 e TD-12; "M3 si può chiudere").

## 10. Decisioni richieste al fondatore

| ID | Decisione | Raccomandazione [O] | Se no |
|---|---|---|---|
| **D-M3-1** | Avvio di M3 con il perimetro §3, senza chiudere formalmente M2 | **Sì** | Si attende l'incarico di revisione professionale; nel frattempo solo M2b o pulizia del debito tecnico |
| **D-M3-2** | Download della tassonomia XBRL PCI ufficiale dalla fonte pubblica (XBRL Italia), dopo verifica di licenza e versione vigente; si conserva nel repo **solo** la tabella di mapping derivata, con fonte e versione | **Sì** | Mapping costruito a mano su un elenco ristretto di concetti, con rischio di errori e copertura parziale |
| **D-M3-3** | Politica antimalware provvisoria: in M3 nessuno scanner; upload solo in sviluppo locale con file sintetici; nessun file aperto se non dal parser del formato dichiarato; scanner obbligatorio prima di qualunque dato reale o deployment | **Sì** | Serve scegliere ora uno scanner (es. ClamAV in container: software da verificare) |
| D-M3-4 | Deviazioni dallo schema documentato: lineage in `metric_value.inputs` invece di `lineage_edge`; nuove tabelle `analysis_run` e `validation_item` | Presa d'atto (decisione tecnica reversibile) | — |

[I] Da verificare all'avvio di M3.3, senza decisioni del fondatore: versione vigente della tassonomia PCI e formato dei bilanci depositati al Registro Imprese (istanza XBRL e non inline XBRL).

**Esito della verifica (M3.3, 2026-12-07).** Il Registro Imprese richiede ancora la tassonomia PCI 2018-11-04 per i bilanci d'esercizio, con istanza XBRL (non iXBRL). Pacchetto ufficiale scaricato in una cartella temporanea e verificato (hash in `docs/XBRL_PCI.md`); **nessuna licenza trovata**. Il fondatore ha confermato D-M3-2 nella forma "solo tabella di mapping": nel repo la tabella derivata con fonte, versione e hash, nessun file, etichetta o linkbase della tassonomia; conferma scritta di XBRL Italia da chiedere prima dell'uso commerciale.

## 11. Rischi

| Rischio | Livello | Mitigazione |
|---|---|---|
| Mapping tassonomia → piano canonico incompleto (anche per TD-07: il piano è meno dettagliato della legge in tre punti) | Medio | Concetti non mappati segnalati come anomalie, mai scartati in silenzio; TD-07 affrontato con una nuova versione del piano se il mapping lo richiede |
| Parser fatti in casa con bug di sicurezza | Medio | Superficie minima, limiti espliciti, test con payload d'attacco, review indipendente |
| Ritardo della revisione professionale e definizioni da cambiare | Medio | Analisi legate al formula set; ricalcolo con `fs-1.2.0` senza perdere le precedenti |
| Perimetro che si allarga (PDF, AI, export) | Medio | Esclusioni del §3.2; ogni aggiunta passa da una nuova approvazione |
| Uso improprio dell'input JSON `manual` come scorciatoia in produzione | Basso | Disponibile solo con `FORGE_ENV` development o test (guardia di configurazione e test) |

Cosa succede se la proposta non viene approvata: nessun lavoro M3 inizia. La proposta resta in questo file e in RIPRESA.md tra le decisioni pendenti.

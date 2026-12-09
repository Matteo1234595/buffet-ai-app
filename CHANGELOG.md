# CHANGELOG — Forge OS

Formato ispirato a [Keep a Changelog](https://keepachangelog.com/it/1.1.0/). Le versioni del prodotto saranno numerate dal primo rilascio in beta; fino ad allora le voci sono raggruppate per milestone. I cambi di formula seguono il versioning `formula_set` (FINANCIAL_ENGINE §1.5) e sono registrati anche qui.

## [Non rilasciato] — M3 Ingestione XBRL/Excel (in corso)

### Aggiunto (sito pubblico e report di check-up, 2026-12-09)
- Sito pubblico su `/` con il brand Forge:
  - anteprima della revisione nell'hero, tracciato dell'origine dei numeri come momento firma, offerta di check-up, domande, `/privacy` segnaposto;
  - movimento in CSS e IntersectionObserver, con riduzione del movimento rispettata;
  - nessuna dipendenza, font o immagine esterna.
- Report di check-up stampabile (`…/analysis/report`, "Crea il report"):
  - copertina con sigillo, sintesi, indicatori per famiglia, verifica del prospetto, appendice sull'origine, avvertenze;
  - "Scarica il PDF" con la stampa del browser.
- E2E-01b apre il report e ne controlla titolo e avvertenze.
- `DESIGN.md` §7.5 e §10.

### Aggiunto (M2b.1 e M2b.3, 2026-12-09)
- Pacchetto puro `forge.finance.intelligence` (RULES rs-1.0.0 §2–§11, §15.1, §16): `AnalysisView`, comparabilità, confronti tra esercizi, trend, confronto tra aziende con mediana, DuPont a 3 e 5 fattori, ROI, ponte dell'EBITDA per voce, ponte volume/margine, attribuzione di Shapley; richieste canoniche e `results_hash`. Nessun float, nessun I/O, contratti import-linter, copertura 100%.
- Golden GI-01…GI-08 con riferimento indipendente in `Fraction`, scritto solo dalla specifica (`tests/finance/golden_intelligence/`), e confronto con il pacchetto: 1.232 valori uguali.
- Test di purezza ad allowlist per il motore e per il pacchetto.
- Specifica `RULES_rs-1.0.0.md` v1.3: §21 con i chiarimenti C-01…C-13 emersi dal confronto e dalla review.
- Review indipendenti `docs/security-reviews/M2b1-package-review-2026-12-09.md` e `M2b1-package-fixes-2026-12-09.md`.

### Aggiunto (chiusura M3 e design v2, 2026-12-08)
- Pagina delle analisi: esecuzione su uno snapshot confermato, indicatori di sintesi, tabelle per famiglia, scheda "Origine" che risale da ogni indicatore agli input, fino alla voce del prospetto e al concetto XBRL o alla cella Excel da cui proviene, con link al documento. Nessun calcolo nel browser.
- E2E-01b in CI: upload di un XBRL sintetico → revisione → correzione → conferma → analisi → lineage fino al concetto; il job E2E avvia anche il worker con storage temporaneo sul runner.
- `docs/RULES_rs-1.0.0.md` (specifica M2b.0, 19 regole, Shapley e DuPont) con FR-INT-01…08 in `PRODUCT_SPEC.md`; review indipendente `docs/security-reviews/M2b0-rules-spec-review-2026-12-08.md` (approvabile con correzioni). Specifica v1.1 con i rilievi R-01…R-30 recepiti: messaggi a parti fisse con template completi (Appendice B), `ref` ordinato, nomi dal registry, policy illustrativa marcata, normalizzazione Unicode dei termini vietati, tabelle pianificate in `DATABASE_SCHEMA.md` §6bis e piano GI in `TEST_PLAN.md`. La migrazione M2b diventa `0010`. Verifica indipendente `docs/security-reviews/M2b0-rules-spec-recheck-2026-12-08.md`: 3 rilievi medi, chiusi nella specifica v1.2; seconda verifica `M2b0-rules-spec-recheck2-2026-12-08.md`: M2b.1 può iniziare.

### Modificato (design v2 "strumento di verifica", 2026-12-08)
- Rail di navigazione scura con contesto dell'azienda, barra di comando con palette ⌘K (pagine, voci del prospetto, indicatori), tema chiaro e scuro con contrasti verificati (testo ≥ 4,5:1, bordi dei campi ≥ 3:1), icone disegnate per il progetto.
- Pagina del documento: barra "Stato della verifica" con una tacca per voce, sigillo con animazione di timbro alla conferma, link alle analisi; pannello a scomparsa sotto i 1024 px.
- Accessibilità (review UI indipendente del design v2, 2 P0 e 6 P1 corretti):
  - la scheda "Origine" è un `<dialog>` modale nativo (pagina inerte, Esc, focus contenuto);
  - anello di focus e segno della pagina corrente sulla barra scura a ≥ 6,6:1;
  - menu mobile con focus all'apertura, pagina inerte e ritorno del focus al pulsante;
  - palette che non perde il focus, con il numero di risultati annunciato;
  - ritorno del focus quando l'indicatore è stato aperto dalla palette;
  - `scroll-padding` sotto la barra fissa;
  - un titolo per pagina;
  - barra di verifica a ≥ 3:1, con forme diverse per stato.
- Rifiniture P2:
  - barra superiore senza vetro;
  - indicatori di sintesi in una striscia unica;
  - tema applicato prima del primo disegno;
  - scorciatoia mostrata come Ctrl K fuori da macOS;
  - modalità a contrasto forzato;
  - bersagli da 44 px su mobile;
  - avviso "Sviluppo" visibile anche su mobile;
  - parametri con la virgola decimale;
  - "Versione delle formule";
  - monospazio solo sugli identificativi nella scheda.

### Sicurezza (chiusura M3, review indipendente `docs/security-reviews/M3-closing-2026-12-08.md`)
- Al massimo 10 organizzazioni possedute per utente, creazioni serializzate per utente: i limiti per tenant non si aggirano più creando tenant (F-01; il resto in TD-04).
- Migrazione `0009`: un job interrotto (`running` con lease di 5 minuti scaduto) torna in coda contando il tentativo, oppure finisce `failed` con `LeaseExpired`; il worker sopravvive agli errori del DB con attesa crescente (F-02, TD-12 esteso).
- Eventi `security.parser_failure` con tenant, entity e job (F-05). Audit `document.reopen` quando la conferma riporta il documento in revisione, stato risultante in `document.correct`, `review_token` in `document.confirm` (F-06).
- Registrati: parsing non isolato e limite di concorrenza dell'upload tardivo (F-03, F-04 → TD-13), decisione sui permessi `document.*` (F-07, D-M3-5), conteggio non serializzato dei documenti in attesa (F-08 → TD-04), CSP come prerequisito della beta (F-09).

### Aggiunto (M3.5, 2026-12-08)
- Test dei file malformati o malevoli (criterio M3_PROPOSAL §9.2 spuntato, 8/10): dopo ogni rifiuto nel job nessuna voce estratta, nessuno snapshot, conferma impossibile (verificato anche sul DB); DTD con entità esterne, annidate e parametriche nel foglio; dimensione dichiarata falsa di una parte dell'archivio; limite complessivo dell'archivio; XXE, entità annidate e file troncati via HTTP anche per XBRL, con risposta `application/problem+json`; valori XBRL con esponente, `NaN`, virgola, concetti con maiuscole diverse.
- `XBRL_PCI.md`: i concetti fuori dalla tabella sono ignorati per scelta, e una voce di prospetto persa così emerge come errore V-02 (test dedicato).

### Modificato (redesign, 2026-12-08)
- Nuovo design system "carta di lavoro vidimata" (`DESIGN.md`) su tutte le pagine: intestazione con percorso e metadati, pannelli, badge a timbro, sigillo dello snapshot confermato, tabelle numeriche con intestazione fissa, totali a doppia riga, segni a margine ✓ Δ + ! con legenda, scheletri di caricamento, stati vuoti che indicano l'azione successiva.
- Pagina del documento a due colonne da 1100 px con pannello di revisione fisso; "Vai alla voce" dal report anomalie evidenzia la riga; schede per esercizio con navigazione da tastiera; layout mobile senza scorrimento orizzontale (375 px).
- Pagina dell'azienda come coda di lavoro: documenti da correggere e da confermare in cima, conteggio "da lavorare".
- Accessibilità (review UI indipendente): errore d'importo annunciato e focus spostato dopo il rendering; "Vai alla voce" porta il focus sulla riga; area di stato sempre presente; pannello di revisione scorrevole entro lo schermo; scheda selezionata con contrasto 3:1; Home/Fine sulle schede; bersagli dei link ad almeno 24 px (44 su mobile); requisiti minimi delle motivazioni dichiarati; caricamento dei prospetti confermati con scheletro; errori del polling che si azzerano al caricamento riuscito.
- API: `ReviewLineOut.total` indica le voci di totale (non foglia del piano dei conti) per la resa a doppia riga.

### Aggiunto (M3.4, 2026-12-08)
- Revisione e conferma dei documenti estratti (`forge.ingestion.review`): `POST /api/v1/documents/{id}/corrections` (imposta, aggiunge o rimuove una voce con motivazione obbligatoria), `POST …/confirm` (crea lo snapshot e conferma il documento nella stessa transazione), `POST …/reject` (definitivo, con motivazione). Il dettaglio del documento mostra voci effettive in ordine di prospetto, valore estratto, origine, correzioni e report anomalie del motore, ricalcolato a ogni correzione. Audit `document.correct` (valore precedente e nuovo), `document.confirm`, `snapshot.create`, `document.reject`.
- Migrazione `0008`: `document_correction` append-only con RLS forzata e inserimento ammesso solo in revisione; `line_item_value.source_ref` con il lineage di ogni valore confermato (cella, concetto e contesto, oppure correzione), esposto come `sources` in `GET /snapshots/{id}`; un documento diventa `confirmed` solo con uno snapshot che lo referenzia.
- La ripartizione entro/oltre di C.II.5-ter mancante negli XBRL si inserisce in revisione (TD-07 C-05).
- `GET /api/v1/documents/excel-template`: download del modello Excel.
- Interfaccia: pagina dell'azienda (upload, modello, documenti, prospetti confermati) e pagina del documento (segnalazioni, report anomalie, voci con importi in formato italiano, correzione, storico, conferma, rifiuto); design system minimo (badge di stato e gravità, tabelle numeriche).
- Spuntati in M3_PROPOSAL §9.2 i criteri "nessuna analisi su dati non confermati", audit, immutabilità, ricalcolo riproducibile, isolamento e copertura (7/10).
- `DESIGN.md`: direzione del design system "carta di lavoro vidimata" (token, componenti, pagine); `docs/M2B_PROPOSAL.md`: proposta M2b approvata nel mandato del 2026-12-08.

### Sicurezza (M3.4, review indipendente `docs/security-reviews/M3.4-review-confirm-2026-12-08.md`)
- La conferma presenta il token della revisione mostrata: se il prospetto è cambiato nel frattempo, 409 `review_changed` (F-01).
- Correzioni ordinate da una sequenza per documento assegnata sotto lock, non dall'orologio (F-02).
- Motivazioni contate dopo la normalizzazione: 422 `reason_too_long` invece di un errore del DB (F-03).
- Errori bloccanti alla conferma → 409 e ritorno a `needs_review`; eccezione dedicata per i codici sconosciuti (F-04).
- Guardie del DB anche per sessioni senza tenant, autore della correzione legato alla sessione, un solo snapshot per documento e solo da `needs_confirmation` (F-05). `reason_sha256` negli eventi di correzione (F-06). Id validati e codificati nei percorsi del frontend, polling limitato (F-08).

### Aggiunto (M3.3, 2026-12-08)
- Ingestione XBRL dei bilanci d'esercizio con tassonomia PCI 2018-11-04 (`docs/XBRL_PCI.md`): stesso endpoint di upload con `Content-Type` XML e estensione `.xbrl`/`.xml`; schema dall'entry point (ordinario, abbreviato, micro), esercizio e comparativo dai contesti, importi esatti in euro; consolidato, iXBRL e altre tassonomie rifiutati. Voci estratte con `source_ref = {concept, context}`, `method = xbrl`, snapshot con `source_kind = xbrl`.
- `forge.ingestion.pci_2018_11_04`: tabella derivata concetto → codice canonico (179 mappati, 70 dettagli, 4 senza equivalente) con fonte, versione e SHA-256 del pacchetto. Nessun file, etichetta o linkbase della tassonomia nel repository (D-M3-2, "solo tabella di mapping"); licenza non trovata, conferma di XBRL Italia da chiedere prima dell'uso commerciale.
- `forge.ingestion.parsed`: tipi comuni ai parser; `safe_xml.scan` per la verifica in streaming senza albero.
- 7 istanze XBRL sintetiche scritte da un agente indipendente dal parser (`backend/tests/fixtures/xbrl`), lette con il 100% dei valori attesi, anche attraverso upload e job. Spuntati in M3_PROPOSAL §9.2 i criteri XBRL ed Excel.

### Sicurezza (M3.3, review indipendente `docs/security-reviews/M3.3-xbrl-2026-12-07.md`)
- Limiti di attributi (64 per elemento) e dichiarazioni di namespace (1.000) in `safe_xml`, scadenza controllata dentro il parser, limite XBRL di 5 MiB e 150.000 elementi (F-01).
- Un periodo diverso dall'esercizio e dal comparativo è un errore: un fatto in un anno successivo non sposta più l'esercizio (F-02).
- Regole strutturali: contesti e unità solo figli della radice, id ASCII, unità duplicate, tipo di periodo per sezione, entità unica, fatti annidati, altre versioni della tassonomia, maiuscole, nil con valore (F-03…F-05).
- Verifica completa all'upload e al più 20 documenti in attesa per tenant (429 `too_many_pending`, entrambi i formati) (F-06). Eventi di sicurezza per tipo di documento (F-07); un errore del motore porta il documento in uno stato finale (F-08).

### Aggiunto (M3.2, 2026-12-07)
- Migrazione `0007`: `source_document` (stato con transizioni imposte da trigger, solo `status` modificabile, nessuna cancellazione), `extraction_run` ed `extracted_item` immutabili, chiave esterna da `statement_snapshot.source_document_id`. RLS forzata e chiavi composte su tenant, entity e documento.
- Upload `POST /api/v1/entities/{id}/documents` del modello Excel Forge (`docs/EXCEL_TEMPLATE.md`), lista e dettaglio dei documenti con voci estratte (foglio e cella), problemi e report di validazione del motore. Audit `document.upload` e `document.extract`.
- Pacchetto `forge.ingestion`, con la sola libreria standard: `safe_xml` (rifiuta qualunque DTD), controllo del contenitore `.xlsx` (zip bomb, cifratura, traversal, macro, contenuti attivi, collegamenti esterni), lettore e generatore del modello, storage locale con chiavi generate dal server e verifica dello SHA-256.
- Worker dei job: `make worker` (`FORGE_WORKER_DATABASE_URL`, `FORGE_DOCUMENT_STORAGE_DIR`).
- Limite del corpo delle richieste: 1 MiB per il JSON, 20 MB per l'upload, anche senza `Content-Length` (review M3.1 F-08). Parametro `limit` sulla lista degli snapshot.

### Sicurezza (M3.2, review indipendente `docs/security-reviews/M3.2-upload-excel-2026-12-07.md`)
- Controllo del contenitore fuori dalla transazione e limitato a 4 in parallelo (503 `busy`). Central directory letta dal record finale prima di `zipfile`. Limiti di byte ed elementi per i metadati del pacchetto e per ogni XML (F-01).
- Ogni errore di zip, zlib ed expat diventa un codice di rifiuto. Un difetto del parser porta il documento a `rejected` (`internal_error`) invece di lasciarlo `uploaded` (F-02).
- Allow-list dei content type e deny-list dei tipi di relazione; target con schema URI e `TargetMode` con spazi rifiutati; impostazioni di stampa di Excel accettate (F-03).
- Evento `security.upload_refused` sui rifiuti che suggeriscono un attacco (F-04).
- Storage: errori di integrità separati dagli errori di I/O, che fanno ritentare il job; radice a 0700; scrittura senza sovrascrittura con `os.link` (F-05, F-09).
- Numeri solo in cifre ASCII, indici di shared string validati, esercizi di 24 mesi o più segnalati su B4 (F-06).
- Scritture di estrazione riservate a `forge_worker`; nessun UPDATE su documenti in stato finale; un documento nasce sempre `uploaded` (F-07).
- Caratteri di formato Unicode rimossi da nomi ed etichette (F-08).

### Aggiunto (M3.1, 2026-12-07)
- Migrazione `0006`: tabelle `fiscal_period`, `statement_snapshot`, `line_item_value`, `analysis_run`, `metric_value`, `validation_item`, tutte con `tenant_id`, RLS forzata e chiavi esterne composte su tenant ed entity. Snapshot, valori, analisi, risultati e validazioni sono immutabili: UPDATE, DELETE e TRUNCATE rifiutati da trigger.
- Pacchetto `forge.finance.persistence`: snapshot versionati per esercizio, scritti solo se il motore non trova errori bloccanti; `content_hash` del contenuto canonico riverificato a ogni analisi; analisi registrate con parametri completi, formula set, digest e impronta dei sorgenti del motore, così da essere riproducibili. Il valore esatto di ogni indicatore è conservato come testo accanto alla forma `numeric(28,10)`.
- API: `GET /api/v1/entities/{id}/snapshots`, `GET /api/v1/snapshots/{id}`, `POST`/`GET /api/v1/entities/{id}/analyses`, `GET /api/v1/analyses/{id}`, con audit `snapshot.create` e `analysis.create`. `POST /api/v1/entities/{id}/snapshots` (input JSON strutturato, `source_kind = manual`) esiste **solo** negli ambienti `development` e `test`.
- Test: parità dei 16 golden dataset attraverso API e database, immutabilità anche per il superuser, riproducibilità, isolamento tenant sulle nuove tabelle (ISO-03/04/05).

### Modificato
- Un esercizio non è più vincolato al `fiscal_year_end` corrente dell'azienda (proposta M3 §5): si rifiuta invece la sovrapposizione con un altro periodo registrato.

## [Non rilasciato] — M2 Financial Engine (in corso)

### Aggiunto
- Motore finanziario `fs-1.1.0` (`backend/src/forge/finance/engine/`), libreria pura in `Decimal`:
  - piano dei conti canonico secondo il codice civile (art. 2424, 2425, 2435-bis, 2435-ter);
  - validazioni V-01…V-09, riclassificazioni, rendiconto finanziario indiretto con quadratura esatta;
  - 72 indicatori con metadati, varianti dichiarate e lineage di ogni input e parametro;
  - nuovo aggregato `QUASI_EQUITY` (finanziamenti soci con clausola di postergazione dichiarata) e identità CIN = PN + quasi-equity + PFN;
  - limiti di dominio sugli input (importi < 10^18 con al più 2 decimali, tassi |r| ≤ 10), indipendenti dal contesto decimale del chiamante;
  - impronta del formula set (`FINGERPRINTS.json`, FE-13): un cambio di codice del motore senza nuova versione fa fallire i test.
- Specifica normativa `docs/FORMULAS_fs-1.1.0.md`. La versione `fs-1.0.0` non è mai stata rilasciata: la review indipendente ha portato direttamente a `fs-1.1.0`.
- Test indipendenti: implementazione di riferimento in `Fraction`, golden dataset GD-01…GD-16, verifica autonoma del piano dei conti contro il codice civile, property test fino a 1e17.
- Contratto import-linter: il motore non può importare `platform`, `api`, librerie di I/O, rete, tempo o casualità.
- Job `e2e` nella CI GitHub, con stack completo sul runner (Postgres, API, Next) e Playwright.
- Identità utente per (issuer, subject) (ADR-015 §6.3, chiude TD-02): migrazione `0005` con la tabella `app_user_identity` (RLS forzata, nessun accesso dal runtime), `forge_upsert_user` con `p_issuer` e backfill degli utenti esistenti con la variabile dedicata `FORGE_MIGRATION_BACKFILL_ISSUER` (URL `https://` esatto, obbligatoria solo se esistono utenti). Evento `security.identity_created` sul logger `forge.security` a ogni nuova identità. Una coppia nuova crea sempre un utente nuovo: nessun collegamento per email o per solo subject.
- Mappatura dei claim configurabile per IdP (ADR-015 §6.2): `FORGE_OIDC_MFA_CLAIM`, `FORGE_OIDC_ACR_VALUES`, `FORGE_OIDC_EMAIL_CLAIM`, `FORGE_OIDC_NAME_CLAIM`, insieme a `FORGE_MFA_AMR_VALUES`. I default riproducono il comportamento precedente.

### Modificato
- `fiscal_year_end` obbligatorio in creazione di un'azienda. Rimosso il default implicito del 31 dicembre da:
  - API;
  - service;
  - database, con la migrazione `0003` (dati esistenti invariati).

- Durata massima dei token OIDC configurabile (`FORGE_OIDC_MAX_TOKEN_LIFETIME`, default 3600 s), finding F-17.
- Migrazione `0004`: vincolo sul database che accetta solo date di chiusura esercizio valide, con la stessa regola dell'API.
- `app_user.idp_subject` deprecato (0005): non più scritto né univoco; sarà rimosso in una migrazione successiva.
- Email e nome dell'utente vengono scartati se il claim non è una stringa o supera 320/200 caratteri.
- `tests/test_config.py` non dipende più dalle variabili `FORGE_*` dell'ambiente (prima falliva se `.env` impostava una chiave statica).

### Sicurezza
- Corretto F-18: la PATCH di un'azienda nega l'accesso fuori dalla transazione, senza effetti parziali.
- Security review indipendente dell'identità: `docs/security-reviews/M2-identity-2026-12-07.md` (I-01…I-08, esito "approvare con correzioni"): corretti I-01…I-04, I-07, I-08; I-05 e I-06 documentati.
- Test generico: ogni tabella di `public` ha RLS abilitata e forzata, non solo quelle con `tenant_id`.
- Security review indipendente del motore: `docs/security-reviews/M2-engine-2026-12-06.md` (R-01…R-16, esito "approvare con correzioni"); correzioni integrate in `fs-1.1.0`.

### Documentazione
- `docs/M3_PROPOSAL.md`: proposta di avvio M3 (ingestione XBRL ed Excel, persistenza e API del motore), in attesa di approvazione.
- `docs/adr/ADR-015-identity-provider.md` (proposta): analisi comparativa degli IdP per D-08.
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

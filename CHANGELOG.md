# CHANGELOG — Forge OS

Formato ispirato a [Keep a Changelog](https://keepachangelog.com/it/1.1.0/). Le versioni del prodotto saranno numerate dal primo rilascio in beta; fino ad allora le voci sono raggruppate per milestone. I cambi di formula seguono il versioning `formula_set` (FINANCIAL_ENGINE §1.5) e sono registrati anche qui.

## [Non rilasciato] — M3 Ingestione XBRL/Excel (in corso)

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

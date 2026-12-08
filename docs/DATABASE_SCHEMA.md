# DATABASE_SCHEMA — Forge OS

| Versione | 0.1 (bozza per approvazione) | Data | 2026-12-04 |
|---|---|---|---|
| DBMS | PostgreSQL 16 | Migrazioni | Alembic (versionate, reversibili, revisionate in PR) |

---

## 1. Convenzioni

| Regola | Dettaglio |
|---|---|
| Chiavi primarie | `uuid` (UUIDv7, ordinabili nel tempo) generate dall'applicazione |
| Tenant | Ogni tabella di dominio ha `tenant_id uuid NOT NULL` + FK a `tenant` + indice composito che inizia con `tenant_id` |
| Importi | `numeric(20,2)` per valori contabili in euro; `numeric(28,10)` per indicatori e parametri; **mai** `float`/`double` |
| Valuta | `currency char(3)` (ISO 4217), default `EUR` |
| Tempo | `timestamptz` in UTC; periodi contabili con `date` (inizio/fine esercizio) |
| Soft delete | Non usato per dati finanziari: i dati confermati sono **immutabili**; correzioni = nuova versione |
| Naming | snake_case, tabelle al singolare |
| JSONB | Solo per payload semi-strutturati (metadati, parametri scenario), con schema validato lato applicazione |

## 2. Isolamento tenant (Row-Level Security)

```sql
-- Ruoli (implementati in M1: backend/src/forge/devtools/db_bootstrap.py)
CREATE ROLE forge_owner LOGIN NOBYPASSRLS;   -- proprietario delle tabelle, esegue le migrazioni
CREATE ROLE forge_app LOGIN NOBYPASSRLS;     -- runtime applicazione: solo DML concesso tabella per tabella
CREATE ROLE forge_worker LOGIN NOBYPASSRLS;  -- worker dei job: eredita forge_app + unico con EXECUTE su forge_claim_job
CREATE ROLE forge_definer NOLOGIN BYPASSRLS; -- possiede SOLO le funzioni SECURITY DEFINER (vedi §2.1)
-- forge_owner è membro di forge_definer solo per le migrazioni: credenziale mai disponibile al runtime
-- forge_readonly_audit: previsto per l'export di audit (M7), non ancora creato

-- Pattern applicato a ogni tabella di dominio
ALTER TABLE entity ENABLE ROW LEVEL SECURITY;
ALTER TABLE entity FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON entity
  USING      (tenant_id = current_setting('app.tenant_id', false)::uuid)
  WITH CHECK (tenant_id = current_setting('app.tenant_id', false)::uuid);
```

Regole:
1. L'applicazione apre una transazione per richiesta ed esegue `set_config('app.tenant_id', $1, true)` (equivalente a `SET LOCAL`) con il tenant del contesto autenticato: header `X-Forge-Tenant` accettato solo dopo verifica server-side della membership (ARCHITECTURE §7, ADR-013).
2. `current_setting('app.tenant_id', false)` **fallisce** se il parametro non è impostato → nessuna query "senza tenant" può restituire dati.
3. Le tabelle globali (es. `formula_set`, `taxonomy_concept`) non hanno `tenant_id` e sono in sola lettura per `forge_app`.
4. Job asincroni: il `tenant_id` è nel payload del job e viene impostato allo stesso modo prima di ogni operazione.
5. Test CI obbligatori: per ogni tabella con `tenant_id`, verifica che (a) RLS sia abilitata e forzata, (b) un tenant B non legga/scriva righe del tenant A, (c) query senza `app.tenant_id` falliscano. Vedi TEST_PLAN §4.
6. Anche la tabella `tenant` ha RLS forzata (`id = app.tenant_id`). `app_user` non ha `tenant_id`: la policy `self_or_same_tenant` (solo SELECT) mostra l'utente stesso e gli utenti con membership nel tenant corrente. INSERT e UPDATE passano esclusivamente da `forge_upsert_user`.
7. `app_user_identity` (0005) non ha `tenant_id` e non è leggibile dal runtime: RLS abilitata e forzata **senza policy** e nessun grant a `forge_app` o `forge_worker`. Solo `forge_upsert_user` (owner `forge_definer`) la legge e la scrive.

### 2.1 Funzioni SECURITY DEFINER (M1)
Possedute da `forge_definer`, con `SET search_path = public, pg_temp` ed `EXECUTE` revocato a `PUBLIC`. Dalla migrazione 0002, `ALTER DEFAULT PRIVILEGES` revoca EXECUTE a PUBLIC anche per tutte le funzioni future.

| Funzione | Scopo | Perché serve attraversare la RLS |
|---|---|---|
| `forge_upsert_user(p_new_id, p_issuer, p_subject, p_email, p_name) → uuid` (0005; sostituisce la versione senza issuer) | Provisioning e aggiornamento dell'utente al login per l'identità (issuer, subject); aggiorna `last_seen_at`. Una coppia nuova crea **sempre** un utente nuovo: nessun collegamento per email o per solo subject (ADR-015 §6.5) | Al login non esiste ancora un tenant attivo |
| `forge_current_user_memberships() → (tenant_id, tenant_name, role)` (0002; sostituisce `forge_user_memberships(uuid)`) | Membership attive e non scadute dell'utente legato ad `app.user_id`, solo su tenant `active`. Eseguibile da `forge_app` | Serve a scegliere e verificare il tenant attivo |
| `forge_claim_job(p_worker, p_kinds[]) → (id, tenant_id, kind, payload, attempts)` | Claim atomico con `FOR UPDATE SKIP LOCKED`. Eseguibile **solo** da `forge_worker` (0002) | Il worker serve tutti i tenant; il job viene poi elaborato in `tenant_transaction` del suo tenant (ISO-06) |

Grant di `forge_app` per tabella: `tenant` SIU · `app_user` S · `app_user_identity` nessuno · `app_user_membership` SIUD · `entity` SIU · `entity_membership` SIUD · `audit_event` **SI** · `job` SIU · `fiscal_period`, `statement_snapshot`, `line_item_value`, `analysis_run`, `metric_value`, `validation_item` **SI** (0006) · `source_document` S + I(colonne di registrazione) + U(`status`, `updated_at`) · `extraction_run`, `extracted_item` **S**, INSERT solo a `forge_worker` (0007).

## 3. Diagramma entità-relazioni (sintesi)

```
tenant ─┬─< app_user_membership >── app_user
        ├─< entity ─┬─< entity_membership >── app_user
        │           ├─< source_document ─< extraction_run ─< extracted_item
        │           ├─< fiscal_period ─< statement_snapshot ─< line_item_value
        │           │                         │
        │           │                         └─< metric_value ─< lineage_edge
        │           ├─< scenario ─< scenario_run ─< projection_value
        │           ├─< debt_instrument ─< debt_schedule_row
        │           └─< report
        ├─< conversation ─< conversation_message
        ├─< ai_interaction ─< ai_tool_call
        ├─< approval_request
        ├─< usage_ledger
        ├─< audit_event
        └─< job
Globali: formula_set ─< formula_definition;  canonical_account;  taxonomy_concept ─< taxonomy_mapping
```

## 4. Tabelle — Piattaforma (Forge Core)

### `tenant`
| Colonna | Tipo | Note |
|---|---|---|
| id | uuid PK | |
| name | text | |
| plan | text | `starter`/`professional`/`advisor`/`enterprise` |
| status | text | `active`/`suspended`/`closing` |
| data_region | text | `eu` |
| ai_monthly_budget_eur | numeric(12,2) | Limite di spesa AI |
| created_at | timestamptz | |

### `app_user`
| Colonna | Tipo | Note |
|---|---|---|
| id | uuid PK | |
| idp_subject | text NULL | **Deprecato** dalla 0005: non più scritto né univoco; rimosso in una migrazione successiva |
| email | text | Dato personale (GDPR); dal claim configurato, max 320 caratteri. **Dato di visualizzazione non verificato** (nessun controllo di `email_verified`): mai usarlo per autorizzare o collegare identità (review I-06) |
| display_name | text | |
| created_at | timestamptz | |

### `app_user_identity` (0005, ADR-015 §6.3)
| Colonna | Tipo | Note |
|---|---|---|
| issuer | text, PK con `subject` | Issuer OIDC verificato (1–2048 caratteri) |
| subject | text, PK con `issuer` | `sub` dell'IdP (1–255 caratteri) — nessuna password nel DB |
| user_id | uuid FK → `app_user.id` | `DEFERRABLE INITIALLY DEFERRED`: la funzione rivendica l'identità prima di creare l'utente, così due primi login concorrenti non creano utenti duplicati |
| created_at, last_seen_at | timestamptz | |

`app_user.id` resta l'unica chiave usata da membership, audit e RLS: un cambio di IdP non tocca i dati di dominio.

### `app_user_membership`
`(tenant_id, user_id, role, status, invited_by, created_at)` — PK `(tenant_id, user_id)`; `role ∈ {owner, admin, analyst, viewer, external_auditor}`; `expires_at` per auditor esterni.

### `entity_membership`
`(tenant_id, entity_id, user_id, access_level)` — scoping per azienda analizzata.

### `audit_event` (append-only, hash chain)
| Colonna | Tipo | Note |
|---|---|---|
| id | bigint identity | Chiave tecnica |
| tenant_id | uuid | |
| seq | bigint | Progressivo per tenant, `UNIQUE (tenant_id, seq)`; ordine della catena |
| occurred_at | timestamptz | |
| actor_type | text | `user`/`system`/`ai_agent` |
| actor_id | text | user id o nome agente@versione |
| action | text | es. `document.confirm`, `metric.compute`, `authz.denied` |
| target_type / target_id | text / uuid | |
| request_id | text | Correlazione (`trace_id` e `ip_hash` previsti, non ancora implementati in M1) |
| payload | jsonb | Diff o parametri, **senza** contenuti documentali integrali |
| prev_hash | bytea | Hash dell'evento precedente dello stesso tenant |
| hash | bytea | SHA-256(prev_hash ‖ canonical_json(evento)) |

Protezioni (M1): `forge_app` ha solo `INSERT` e `SELECT`; il trigger `forge_reject_audit_mutation` rifiuta `UPDATE`/`DELETE` (per riga) e `TRUNCATE` (per statement) ai ruoli applicativi. **Limite (review F-02):** il proprietario della tabella (`forge_owner`) o un superuser può disattivare i trigger e riscrivere o troncare la catena senza che `verify` se ne accorga. Serve l'ancoraggio esterno della testa della catena (WORM o HMAC con chiave esterna al DB), **prerequisito della beta**. Dalla migrazione 0002, il trigger `forge_check_audit_append` (BEFORE INSERT) rifiuta eventi con tenant diverso dal contesto, attore `user` diverso da `app.user_id`, `seq` non consecutivo o `prev_hash` che non punta all'ultimo evento. Le scritture sono serializzate per tenant con `pg_advisory_xact_lock(hashtextextended('audit:'||tenant_id, 0))`. Il primo evento ha `prev_hash` = 32 byte a zero. La forma canonica è JSON con chiavi ordinate, `occurred_at` in UTC con microsecondi, payload limitato a valori JSON con round-trip esatto (niente float, interi entro ±2^53, profondità ≤ 8). La verifica è esposta da `GET /api/v1/audit-events/verify` e da `platform.audit.service.verify_chain`. **Da fare (M7):** job giornaliero di verifica ed export su storage WORM.

### `job`
`(id, tenant_id, kind, payload jsonb, status, attempts, max_attempts, run_after, locked_by, locked_at, idempotency_key, last_error, created_at, updated_at)`. Il consumo avviene con `forge_claim_job` (`FOR UPDATE SKIP LOCKED`), con il vincolo `UNIQUE (tenant_id, idempotency_key)`. `kind` deve rispettare `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$`. Retry con backoff `min(300 s, 2^attempts)`; oltre `max_attempts` il job va in `failed`. `last_error` contiene **solo** il nome della classe dell'eccezione, mai il messaggio, per non esporre dati C4.

### `approval_request`
`(id, tenant_id, requested_by_actor, action_type, action_payload jsonb, status ∈ {pending, approved, rejected, expired}, decided_by, decided_at, expires_at)` — ogni azione di livello `act` di un agente passa da qui.

## 5. Tabelle — Intelligenza artificiale e costi

### `ai_interaction`
| Colonna | Tipo | Note |
|---|---|---|
| id | uuid PK | |
| tenant_id | uuid | |
| user_id | uuid NULL | NULL per job di sistema |
| agent_name / agent_version | text | es. `cfo_assistant` / `1.3.0` |
| purpose | text | `pdf_extraction`, `excel_mapping`, `assistant_answer`, `report_narrative` |
| provider / model | text | es. `anthropic` / `claude-opus-5-5` |
| prompt_template_id / version | text | Prompt versionati nel repo |
| request_hash | bytea | Hash del payload inviato (il payload integrale **non** è conservato di default) |
| input_tokens / output_tokens | int | |
| cache_read_tokens / cache_write_tokens | int | |
| cost_eur | numeric(12,6) | Calcolato da tabella prezzi versionata |
| stop_reason | text | `end_turn`, `max_tokens`, `refusal`, … |
| grounding_check | text | `passed`/`failed`/`n_a` |
| latency_ms | int | |
| provider_request_id | text | Per supporto/incident |
| created_at | timestamptz | |

### `ai_tool_call`
`(id, tenant_id, interaction_id, seq, tool_name, tool_level ∈ {read, propose, act}, input jsonb, output_ref jsonb, fact_ids uuid[], status, duration_ms)` — consente di ricostruire **quali fatti** l'AI ha visto e citato.

### `usage_ledger`
`(id, tenant_id, period_month date, category ∈ {ai, storage, documents}, quantity numeric, unit, cost_eur, source_interaction_id)` — base per budget, alert, fatturazione a consumo e margine per tenant.

### `model_price` (globale, versionata)
`(provider, model, valid_from, input_per_mtok_usd, output_per_mtok_usd, cache_read_per_mtok_usd, cache_write_5m_multiplier, fx_rate_source)`.

### `conversation` / `conversation_message`
Messaggi utente e assistente; `conversation_message.citations jsonb` contiene i `fact_id` citati. Retention configurabile per tenant.

## 6. Tabelle — Dominio finanziario (Forge AI CFO)

### `entity` (azienda analizzata)
| Colonna | Tipo | Note |
|---|---|---|
| id, tenant_id | uuid | |
| legal_name | text | |
| tax_code | text | Codice fiscale / P.IVA (cifrato a livello applicativo se richiesto dal cliente) |
| legal_form | text | srl, spa, … |
| ateco_code | text | |
| fiscal_year_end | text | `MM-GG` di una data esistente in ogni anno (fine febbraio = `02-28`), obbligatorio, **nessun default** (migrazioni `0003`, `0004`) |
| statement_scheme | text | `ordinario`/`abbreviato`/`micro` (ultimo rilevato) |

> **Implementato in M3.2 (migrazione `0007`).** Le tre tabelle hanno `tenant_id`, RLS forzata con la policy `tenant_isolation`, nessun privilegio a PUBLIC; `forge_app` (e quindi `forge_worker`) ha `SELECT` sulle tre tabelle, `INSERT` su `source_document` solo sulle colonne di registrazione (senza `status`: un documento nasce sempre `uploaded`) e `UPDATE (status, updated_at)`; l'`INSERT` su `extraction_run` ed `extracted_item` è concesso solo a `forge_worker` (review M3.2 F-07). Chiavi esterne composte `(tenant_id, entity_id, …)` e `(tenant_id, document_id, …)` legano voce → esecuzione → documento → entity. Deviazioni dallo schema originario: `kind` e `status` ridotti a ciò che M3 usa; `extracted_item` immutabile e senza `user_override`/`confidence` (le correzioni manuali di M3.4 saranno record separati con audit, l'AI arriva in M4); un documento contiene un solo prospetto (colonna corrente più comparativo), quindi niente `fiscal_year` per voce.

### `source_document`
`(id, tenant_id, entity_id, kind ∈ {excel_template, xbrl}, original_name, storage_key, sha256, size_bytes ≤ 20 MB, status, malware_scan_status = not_scanned, uploaded_by, uploaded_at, updated_at)`. `original_name` è solo testo da visualizzare (normalizzato, ≤ 200 caratteri); `storage_key` è generata dal server (`<tenant>/<documento>`), mai dal nome. Stati e transizioni ammesse, imposte dal trigger `forge_check_document_update` che vieta anche di cambiare qualunque altra colonna: `uploaded → extracting | needs_review | needs_confirmation | rejected`; `extracting → needs_review | needs_confirmation | rejected`; `needs_review → needs_confirmation | rejected`; `needs_confirmation → needs_review | confirmed | rejected`. `confirmed` e `rejected` sono finali: il trigger rifiuta qualunque UPDATE su un documento in questi stati. DELETE e TRUNCATE rifiutati. `malware_scan_status` ammette solo `not_scanned` (D-M3-3: nessuno scanner in M3, obbligatorio prima di dati reali o deployment).

### `extraction_run` (immutabile)
`(id, tenant_id, entity_id, document_id, method, parser_version, outcome ∈ {succeeded, failed}, error_code, issues jsonb, validation jsonb, period_start, period_end, schema, complete, started_at, finished_at)` — una lettura del documento. `issues`: codici e posizioni (`Bilancio!C12`), mai valori. `validation`: report V-01…V-08 del motore sul prospetto provvisorio. Periodo, schema e completezza dichiarati sono valorizzati solo se l'esito è `succeeded`.

### `extracted_item` (immutabile)
`(tenant_id, entity_id, document_id, extraction_run_id, column_kind ∈ {current, comparative}, canonical_code, value numeric(20,2), source_ref jsonb, raw_label)` — PK `(extraction_run_id, column_kind, canonical_code)`. `source_ref` = `{sheet, cell}` per Excel, `{concept, context}` per XBRL (M3.3: concetto con prefisso `itcc-ci:` e id del contesto; nessuna migrazione, `kind` e `method` ammettevano già `xbrl`). `statement_snapshot.source_document_id` ha ora la chiave esterna composta verso `source_document`.

> **Implementato in M3.1 (migrazione `0006`).** Le tabelle seguenti (`fiscal_period`, `statement_snapshot`, `line_item_value`, `analysis_run`, `metric_value`, `validation_item`) hanno tutte `tenant_id`, RLS abilitata e forzata con la policy `tenant_isolation` (USING e WITH CHECK), nessun privilegio a PUBLIC e, per `forge_app`, solo `SELECT, INSERT`. Le chiavi esterne composte `(tenant_id, entity_id, …)` legano ogni riga al tenant e all'entity del padre: un'analisi non può mescolare snapshot di entity o tenant diversi. Tutte tranne `fiscal_period` sono **immutabili**: trigger `BEFORE UPDATE OR DELETE` (per riga) e `BEFORE TRUNCATE` chiamano `forge_reject_record_mutation()` e rifiutano DML e TRUNCATE di chiunque, proprietario e superuser compresi, **finché i trigger restano attivi**: il proprietario (`forge_owner`) può disattivarli o eliminarli e il superuser può aggirarli con `session_replication_role`, e `content_hash` è uno SHA-256 senza chiave che chi riscrive i valori può ricalcolare. Il rischio residuo è lo stesso dell'audit (F-02 di M1) e si chiude con HMAC a chiave esterna o ancoraggio WORM (prerequisito beta, review M3.1 F-04). Una correzione è una nuova versione, un ricalcolo una nuova analisi. Non esiste ancora una procedura di cancellazione (offboarding, retention, GDPR): va progettata come funzione dell'owner, verbalizzata, prima del primo dato reale (review M3.1 F-05). Deviazioni dallo schema originario (D-M3-4): lineage in `metric_value.inputs` invece di `lineage_edge`; nuove tabelle `analysis_run` e `validation_item`.

### `document_correction` (append-only, M3.4)
`(id, tenant_id, entity_id, document_id, seq, column_kind ∈ {current, comparative}, canonical_code, value numeric(20,2) NULL, reason, created_by, created_at)` — migrazione `0008`. `seq` è l'ordine delle correzioni del documento (`UNIQUE (tenant_id, document_id, seq)`), assegnato sotto il lock del documento: l'ordine non dipende dall'orologio (review M3.4 F-02). Una correzione manuale di una voce di un documento in revisione, con motivazione obbligatoria (3–500 caratteri dopo `btrim`; l'API rimuove anche i caratteri di formato e bidirezionali). `value` NULL rimuove la voce. Il valore effettivo di una voce è l'ultima correzione per `seq`, altrimenti il valore estratto; l'estrazione resta immutabile. RLS forzata con `tenant_isolation`; `forge_app` ha `SELECT` e `INSERT` solo sulle colonne scritte dall'API (`created_at` è del DB). UPDATE, DELETE e TRUNCATE rifiutati da `forge_reject_record_mutation()`. Il trigger `forge_check_correction_insert` accetta l'inserimento solo se il documento è `needs_review` o `needs_confirmation`, letto con `FOR SHARE`, anche nelle sessioni senza tenant (proprietario, superuser); in una sessione applicativa una riga di un altro tenant è lasciata al WITH CHECK della RLS, che la rifiuta, e `created_by` deve essere `app.user_id`. Chiave esterna composta `(tenant_id, entity_id, document_id)` verso `source_document`.

**Conferma (M3.4).** `forge_check_document_update` (migrazione `0008`) rifiuta il passaggio a `confirmed` se non esiste uno `statement_snapshot` con `source_document_id` uguale al documento: conferma e snapshot nascono nella stessa transazione, a documento bloccato. Viceversa l'indice unico parziale `statement_snapshot (tenant_id, source_document_id)` e il trigger `forge_check_snapshot_document` ammettono un solo snapshot per documento, e solo per un documento `needs_confirmation` della stessa entity (review M3.4 F-05).

### `fiscal_period`
`(id, tenant_id, entity_id, start_date, end_date, created_at)` — `UNIQUE (tenant_id, entity_id, end_date)`; durata massima < 24 mesi (primo esercizio lungo). L'esercizio **non** è vincolato al `fiscal_year_end` corrente dell'entity: un esercizio breve è proprio ciò che produce un cambio di chiusura (il motore lo segnala con V-07). È invece rifiutato (422) un periodo che si sovrappone a un altro periodo diverso della stessa entity; l'assegnazione di periodo e versione è serializzata con un lock sulla riga dell'entity.

### `statement_snapshot` (immutabile)
`(id, tenant_id, entity_id, fiscal_period_id, version int ≥ 1, schema ∈ {ordinario, abbreviato, micro}, complete, source_kind ∈ {manual, excel, xbrl, pdf}, source_document_id NULL, content_hash, confirmed_by, confirmed_at)` — creato alla conferma; `UNIQUE (tenant_id, fiscal_period_id, version)`. È scritto solo se il motore non trova errori bloccanti di validazione sul prospetto. `content_hash` è lo SHA-256 del JSON canonico del contenuto (entity, periodo, schema, completezza, origine, valori e comparativo come stringhe a 2 decimali) ed è riverificato a ogni lettura per l'analisi. `source_kind = manual` è l'input JSON strutturato, esposto **solo** in sviluppo e test; la FK verso `source_document` arriva con M3.2.

### `line_item_value` (immutabile)
`(tenant_id, entity_id, snapshot_id, column_kind ∈ {current, comparative}, canonical_code, value numeric(20,2), source_ref jsonb NULL)` — PK `(snapshot_id, column_kind, canonical_code)`. `comparative` è la colonna N-1 come pubblicata nel bilancio dell'anno N (verifica V-08). `source_ref` (M3.4, migrazione `0008`) è il lineage del valore confermato: `{document_id, extraction_run_id}` più la cella (`sheet`, `cell`) o il concetto (`concept`, `context`) dell'estrazione, oppure `correction_id` se il valore viene da una correzione; NULL per gli snapshot `manual`. L'API lo espone in `GET /snapshots/{id}` come `sources`.

### `analysis_run` (immutabile)
`(id, tenant_id, entity_id, current_snapshot_id, prior_snapshot_id NULL, parameters jsonb, parameters_hash, formula_set, formula_set_digest, engine_sources_sha256, blocked, created_by, created_at)` — tutto ciò che serve a riprodurre un calcolo: parametri completi (JSON canonico e hash), formula set, digest del registry e impronta dei sorgenti del motore (`FINGERPRINTS.json`). Anche un'analisi bloccata da errori di validazione viene registrata (`blocked = true`).

### `canonical_account` (globale)
`(code, parent_code, label_it, label_en, statement ∈ {SP_attivo, SP_passivo, CE}, nature ∈ {debit, credit}, scheme_availability text[], sort_order)` — albero dello schema civilistico (artt. 2424–2425 c.c.) con indicazione delle voci disponibili in abbreviato/micro.

### `taxonomy_concept` / `taxonomy_mapping` (globali)
Concetti della tassonomia XBRL PCI (per versione) e mapping verso `canonical_account`.

### `formula_set` / `formula_definition` (globali, versionate)
`formula_set(id, version semver, released_at, changelog)`; `formula_definition(formula_set_id, metric_code, expression_ref, description_it, inputs text[], unit ∈ {eur, ratio, pct, days})`. L'espressione è **codice nel repository** (riferimento al simbolo + hash del sorgente), non una stringa eseguibile nel DB.

### `metric_value` (immutabile, M3.1)
| Colonna | Tipo | Note |
|---|---|---|
| tenant_id | uuid | |
| analysis_id | uuid | FK `(tenant_id, analysis_id)` → `analysis_run` |
| metric_id | text | ID del registry del formula set (es. `PFN`, `EBITDA`); PK `(analysis_id, metric_id)` |
| status | text | `ok`/`warning`/`not_computable` |
| value_exact | text NULL | Valore esatto del motore (Decimal, mai arrotondato); NULL se e solo se `not_computable` |
| value | numeric(28,10) NULL | Forma interrogabile del valore (arrotondamento half-even a 10 decimali); NULL se il valore non rientra in numeric(28,10) |
| unit | text | `eur`/`ratio`/`multiple`/`days`/`months` |
| variants | jsonb | Varianti nominate applicate |
| reasons | jsonb | Motivazioni (`code`, `message`) per `warning` e `not_computable` |
| inputs | jsonb | Lineage: `ref`, esercizio e valore di ogni input (D-M3-4) |

Il valore esatto è la fonte di verità: la colonna `numeric(28,10)` è solo un ausilio alle query e non può troncare risultati con più di 18 cifre intere. I parametri sono salvati in forma canonica (decimali normalizzati: `0.22` e `0.220` danno lo stesso `parameters_hash`); lo zero negativo è normalizzato a `0.00` prima dell'hash e della scrittura.

### `validation_item` (immutabile, M3.1)
`(tenant_id, analysis_id, ordinal, code V-xx, severity ∈ {error, warning}, statement ∈ {current, prior}, message ≤ 500, refs jsonb)` — report anomalie dell'analisi, PK `(analysis_id, ordinal)`.

### `lineage_edge`
`(tenant_id, child_fact_id, parent_type ∈ {metric_value, line_item_value, projection_value, assumption}, parent_ref, weight numeric NULL)` — grafo di provenienza navigabile fino a `extracted_item.source_ref`.

### `scenario` / `scenario_run` / `projection_value`
- `scenario(id, tenant_id, entity_id, name, kind ∈ {base, pessimistic, optimistic, stress, custom}, base_snapshot_id, assumptions jsonb, created_by, status ∈ {draft, approved})`
- `scenario_run(id, tenant_id, scenario_id, formula_set_version, assumptions_hash, horizon_months, ran_at)`
- `projection_value(scenario_run_id, tenant_id, line_code, period date, value numeric(20,2))`

### `debt_instrument` / `debt_schedule_row`
Finanziamenti con piano di ammortamento (`type ∈ {french, italian, bullet, custom}`, tasso fisso/variabile, spread, preammortamento) e righe `(due_date, principal, interest, residual)` — input essenziale del DSCR.

### `report`
`(id, tenant_id, entity_id, kind, format ∈ {pdf, xlsx}, storage_key, sha256, formula_set_version, includes_ai_narrative bool, generated_by, generated_at)`.

## 6bis. Tabelle — Financial Intelligence (M2b) — pianificato M2b.1

> **Pianificato M2b.1** (specifica normativa `docs/RULES_rs-1.0.0.md`, proposta `docs/M2B_PROPOSAL.md` §5); la migrazione `0010` è prevista nell'incremento M2b.4 (`0009` è il lease dei job di M3). Nessuna di queste tabelle esiste ancora.

Regole comuni, come per le tabelle di §6 (M3.1):
- tutte le tabelle hanno `tenant_id` e RLS abilitata e forzata (`tenant_isolation`, USING e WITH CHECK);
- per `forge_app` solo `SELECT, INSERT`;
- immutabilità con `forge_reject_record_mutation()` (BEFORE UPDATE OR DELETE e BEFORE TRUNCATE);
- test ISO-01…04 nella stessa modifica;
- su `analysis_run` si aggiunge `UNIQUE (tenant_id, entity_id, id)`, per le chiavi esterne composte.

Tutti i valori esatti sono testo (`value_exact`), con la stessa regola di `metric_value`.

### `rule_policy` (immutabile, pianificato)
`(id, tenant_id, entity_id NULL, name, version int ≥ 1, rule_set, sector_label NULL, rules jsonb, content_hash, created_by, created_at)`

- `UNIQUE (tenant_id, name, version)`: una modifica crea una nuova versione.
- `entity_id` NULL = policy di tenant. Una policy di entity non si usa per un'altra entity (422 `policy_entity_mismatch`, RULES §12.1.4), ma solo se l'utente può leggere l'entity della policy; altrimenti 404 `policy_not_found`.
- Accesso (RULES §12.1.8): creazione delle policy di tenant da owner o admin, di quelle di entity con scrittura sull'entity; una policy di entity è visibile solo a chi legge l'entity, e gli elenchi omettono le altre.
- **Mappatura con la forma API** (RULES §12.2, verifica V-14): `name`, `rule_set` e `sector_label` sono colonne; l'oggetto `rules` della forma API è salvato **così com'è** nella colonna `rules`, in forma canonica (chiavi ordinate, valori come stringhe decimali), con `enabled`, `severity` (`info`/`attention`/`significant`), `parameters` e `subjects` per regola e la `provenance` annidata in ogni parametro. Non c'è una colonna separata per la provenienza. `content_hash` = SHA-256 del JSON canonico di `{rule_set, sector_label, rules}`.
- `provenance.kind` ∈ {`client_policy`, `sector_reference`, `professional_judgement`}. Un vincolo `CHECK` (con `jsonb_path_exists` sui `kind` annidati) e la validazione dell'API rifiutano `forge_illustrative`, riservato alla policy illustrativa di sistema, che non è una riga di questa tabella (RULES §12.2, AR-17).
- Testi liberi (RULES §12.1.7, §12.2, §14.5): `name` (3–80 caratteri), `provenance.source` (3–500) e `sector_label` (2–120 o NULL) sono salvati in forma NFKC, senza caratteri di controllo, di formato o bidirezionali, e controllati contro i termini vietati.

### `intelligence_run` (immutabile, pianificato)
`(id, tenant_id, kind ∈ {trend, entity_comparison, decomposition, alert_evaluation}, request jsonb, request_hash, rule_set, rule_set_digest, intelligence_sources_sha256, formula_set, policy_id NULL, policy_version NULL, policy_key NULL, policy_hash NULL, disabled_rules jsonb, results_hash, created_by, created_at)`

- `request` è la richiesta canonica di RULES §5.5 (`kind`, `analysis_ids`, `metrics`, `decompositions`, `reference_entity_id`, `policy`, `disabled_rules`); `request_hash` è lo SHA-256 della sua forma canonica.
- `policy_key = 'forge-illustrative@rs-1.0.0'` per la policy illustrativa, in alternativa a `policy_id`/`policy_version`. Per `alert_evaluation` serve esattamente una delle due forme (`CHECK`).
- `disabled_rules` contiene le regole disattivate, nell'ordine del registry (RULES §12.1.6).
- `results_hash` = SHA-256 del JSON canonico di valori e valutazioni, nell'ordine canonico di RULES §16.6.

### `intelligence_run_input` (immutabile, pianificato)
`(tenant_id, run_id, ordinal, analysis_id, entity_id, role ∈ {series_period, group_member, group_reference})`

- PK `(run_id, ordinal)`.
- FK `(tenant_id, entity_id, analysis_id)` → `analysis_run`.
- La lettura dell'esecuzione richiede la lettura su **tutte** le entity di queste righe, altrimenti 404. La creazione richiede la lettura (altrimenti 404) e la scrittura (altrimenti 403) su tutte. L'elenco delle esecuzioni di un'entity omette quelle con almeno un'entity non leggibile (RULES §8).

### `intelligence_value` (immutabile, pianificato)
`(tenant_id, run_id, result_id, entity_id, analysis_id, period_end, status ∈ {ok, warning, not_computable}, value_exact text NULL, value numeric(28,10) NULL, unit ∈ {eur, ratio, multiple, days, months, count}, reasons jsonb, inputs jsonb)`

- PK `(run_id, result_id, analysis_id)`; `analysis_id` è sempre valorizzato. Esempi di `result_id`: `DELTA_REL:ROE`, `DUPONT5.TAX_BURDEN`, `SHAPLEY.DUPONT3.EM`, `BRIDGE:CE.B.7`, `TREND.SLOPE:ROE`, `CMP.VALUE:ROE@<entity_id>`, `CMP.MEDIAN:ROE`.
- Attribuzione (RULES §15.1, verifica V-03), che rende unica la chiave: `TREND.*` all'ultima analisi della serie; `CMP.VALUE` e `CMP.DIFF_REF` all'analisi dell'entity `e`, il cui `entity_id` è anche nel suffisso `@<entity_id>`; `CMP.MEDIAN` all'analisi dell'entity di riferimento (ruolo `group_reference`); gli altri risultati all'esercizio *t*.
- `reasons`: oggetti `{code, source, ref, message}`, con `ref` array di token canonici (RULES §4.5).
- `inputs`: riferimenti `{kind, analysis_id, metric_id | result_id, value_exact}` (RULES §15.1).

### `rule_evaluation` (immutabile, pianificato)
`(tenant_id, run_id, ordinal, rule_id, rule_version, subject NULL, entity_id, analysis_id, period_end, outcome ∈ {triggered, not_triggered, not_evaluable}, severity NULL, inputs jsonb, derived jsonb, parameters jsonb, reasons jsonb, template_id, message_it)`

- PK `(run_id, ordinal)`, nell'ordine di RULES §15.2.
- `CHECK ((outcome = 'triggered') = (severity IS NOT NULL))`.
- Si registrano **tutte** le valutazioni delle regole attive, non solo quelle che scattano.
- `parameters` porta valore, unità, provenienza e `illustrative` (RULES §13.1).

Percorso del lineage: `rule_evaluation.inputs` → `metric_value` → `metric_value.inputs` → `line_item_value.source_ref`.

## 7. Indici e prestazioni

- Indice `(tenant_id, …)` su ogni tabella di dominio; le policy RLS sono progettate per sfruttarlo.
- `metric_value (tenant_id, entity_id, metric_code, period_label)`.
- `audit_event (tenant_id, id)`; partizionamento per mese oltre 50M righe [I].
- `ai_interaction (tenant_id, created_at)` per reporting costi.

## 8. Retention e cancellazione

| Dato | Retention [I, da validare con legale] | Cancellazione |
|---|---|---|
| Documenti originali e snapshot confermati | Durata contratto + 10 anni (o minore su richiesta cliente) | Crypto-shredding: distruzione chiave KMS del tenant |
| Audit log | 10 anni | Non cancellabile durante retention |
| Conversazioni AI | 24 mesi, configurabile | Cancellazione su richiesta utente |
| Payload integrali verso LLM | Non conservati (solo hash); opt-in per debug con TTL 30 gg | Automatica |
| Dati personali utenti | Durata account + 12 mesi | Diritto alla cancellazione GDPR, salvo obblighi |

## 9. Migrazioni

- Alembic, una migrazione per PR, sempre con `downgrade` testato.
- Migrazioni distruttive (drop column/table) in due fasi (deprecazione → rimozione) e solo con approvazione.
- Ogni nuova tabella con `tenant_id` deve includere le policy RLS **nella stessa migrazione** (check automatico in CI).

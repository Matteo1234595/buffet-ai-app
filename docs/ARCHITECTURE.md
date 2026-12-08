# ARCHITECTURE — Forge OS

| Versione | 0.1 (bozza per approvazione) | Data | 2026-12-04 |
|---|---|---|---|

Convenzione: **[F]** fatto · **[I]** ipotesi · **[O]** opinione/raccomandazione.

---

## 1. Principi architetturali

1. **Determinismo prima dell'AI.** Ogni numero finanziario è calcolato da codice deterministico; l'AI estrae, classifica, spiega, orchestra.
2. **Tenant isolation by default.** Il contesto tenant è obbligatorio in ogni richiesta, ogni query, ogni job, ogni chiamata AI. Doppia barriera: applicazione + Row-Level Security.
3. **Monolite modulare, confini da microservizio.** Moduli con API interne esplicite; nessun accesso diretto alle tabelle di un altro modulo. L'estrazione in servizi avviene solo con evidenza di necessità (scala, team, isolamento).
4. **Tutto è tracciato.** Audit log append-only e registro delle interazioni AI sono parte del dominio, non logging accessorio.
5. **Human-in-the-loop sulle azioni.** Gli agenti AI producono *proposte*; l'esecuzione di qualsiasi azione con effetti esterni o su dati confermati richiede approvazione umana.
6. **Minime dipendenze, tutte verificate.** Ogni libreria passa una scheda di verifica (licenza, manutenzione, CVE, alternative).
7. **Provider-agnostic dove conta.** L'accesso ai modelli passa da un `ai_gateway` interno; i calcoli non dipendono mai dal provider.

## 2. Vista di contesto (C4 — livello 1)

```
            ┌──────────────────────┐      ┌───────────────────────┐
 Utenti ───▶│  Forge Web App       │      │ Identity Provider     │
 (studio,   │  (Next.js)           │◀────▶│ (OIDC, MFA)           │
  PMI, CFO) └─────────┬────────────┘      └───────────────────────┘
                      │ HTTPS (JWT)
            ┌─────────▼────────────────────────────────────────────┐
            │                 FORGE OS BACKEND                     │
            │  (FastAPI, monolite modulare, worker asincroni)      │
            └───┬───────────────┬──────────────────┬───────────────┘
                │               │                  │
      ┌─────────▼───┐   ┌───────▼────────┐  ┌──────▼─────────────────┐
      │ PostgreSQL  │   │ Object Storage │  │ LLM Provider           │
      │ (RLS)       │   │ (S3-compat.,   │  │ (Claude via API o      │
      │             │   │  SSE-KMS)      │  │  Vertex/Bedrock UE)    │
      └─────────────┘   └────────────────┘  └────────────────────────┘
```

Sistemi esterni **non** integrati in v1: gestionali/ERP, open banking (PSD2), banche dati camerali (ingestione solo via file caricati dall'utente).

## 3. Vista dei container e moduli (C4 — livello 2/3)

```
backend/
├── platform/                 ◀── FORGE CORE ENGINE
│   ├── identity/             tenant, utenti, membership, ruoli, sessioni
│   ├── authz/                policy engine (RBAC + scoping per entity)
│   ├── audit/                audit log hash-chained, export
│   ├── storage/              documenti immutabili, hash, antimalware
│   ├── jobs/                 coda Postgres (SKIP LOCKED), retry, idempotenza
│   ├── ai_gateway/           unico punto di accesso ai modelli: routing,
│   │                         budget, metering, redazione, registro interazioni
│   ├── approvals/            richieste di approvazione umana (action proposals)
│   └── observability/        logging strutturato, tracing OTel, metriche
│
├── finance/                  ◀── FORGE AI CFO (dominio)
│   ├── ingestion/            parser XBRL, Excel, PDF→estrazione AI
│   ├── canonical/            modello contabile canonico (schema c.c.)
│   ├── validation/           quadrature, coerenze, report anomalie
│   ├── engine/               ◀── FINANCIAL ENGINE (puro, deterministico)
│   │   ├── reclass/          riclassificazioni
│   │   ├── metrics/          indicatori, PFN, EBITDA, DSCR
│   │   ├── cashflow/         rendiconto indiretto
│   │   ├── forecast/         proiezioni driver-based
│   │   ├── scenarios/        stress test, sensitivity
│   │   └── lineage/          grafo di provenienza dei valori
│   ├── reporting/            PDF/XLSX
│   └── assistant/            agente AI CFO: tool, prompt, policy
│
├── agents/                   ◀── FUTURI AGENTI (stessa interfaccia)
│   ├── analyst/  cmo/  coo/  sales/  legal/
│
└── api/                      router HTTP v1, schemi, error model
```

**Regola di dipendenza (verificata in CI con import-linter [dipendenza da verificare]):**
`api → finance/agents → platform`; `finance.engine` **non importa nulla** di I/O, rete, DB o AI (funzioni pure su strutture dati). `platform` non importa da `finance`/`agents`.

## 4. Flussi principali

### 4.1 Ingestione e validazione (asincrona)

```
Upload ─▶ storage (hash SHA-256, antimalware, immutabile)
       ─▶ job ingest(document_id, tenant_id)
            ├─ XBRL  → parser deterministico → mapping tassonomia PCI → canonical
            ├─ Excel → template parser | mapping assistito (AI propone, utente conferma)
            └─ PDF   → estrazione testo/tabelle → ai_gateway (estrazione strutturata
                       con citazione pagina) → canonical (stato: estratto)
       ─▶ validation (quadrature, subtotali, utile SP=CE, comparativo)
            ├─ OK  → stato validato_auto → richiesta conferma utente
            └─ KO  → report anomalie → correzione manuale/riestrazione
       ─▶ conferma utente → stato confermato (snapshot immutabile, versione)
       ─▶ engine.compute(snapshot, formula_set_version) → metric_values + lineage
```

**Implementazione M3.2 (Excel con template Forge).**
- Upload: `POST /api/v1/entities/{id}/documents`, corpo = il file `.xlsx` (`Content-Type` del formato, nome in `X-Forge-Filename`), senza multipart e quindi senza nuove dipendenze. Ordine dei controlli: autorizzazione in scrittura sull'entity (prima di leggere il corpo), tipo e nome, limite di 20 MB, controllo del contenitore (`forge.ingestion.xlsx`: central directory letta dal record finale prima di `zipfile`, voci, dimensioni reali, rapporto di compressione, cifratura, nomi, content type in allow-list, tipi di relazione attivi o esterni, collegamenti esterni; metadati del pacchetto con limiti propri di byte ed elementi; XML solo tramite `safe_xml`, che rifiuta qualunque DTD e limita profondità ed elementi). Il controllo gira **prima** di qualunque transazione, al massimo 4 alla volta per processo (oltre 10 s di attesa: 503 `busy`). Un file rifiutato non lascia traccia se non il rifiuto (422 con `code`) e, per i codici che suggeriscono un attacco, l'evento `security.upload_refused`; uno accettato è scritto nello storage locale (`FORGE_DOCUMENT_STORAGE_DIR`, chiave generata dal server, permessi 0600, scrittura esclusiva), registrato come `uploaded` con un job `document.extract` nella stessa transazione e un evento `document.upload` (202).
- Estrazione: il worker (`make worker`, ruolo `forge_worker`) rilegge il file verificandone lo SHA-256, legge il template (`forge.ingestion.excel_template`, valori esatti in `Decimal`, mai arrotondati, limite di righe e di tempo) e: con errori di contenuto → `rejected` con le celle in errore; altrimenti voci estratte con `source_ref` (foglio e cella) e report di validazione del motore → `needs_confirmation` o, con errori bloccanti, `needs_review`. Ogni errore di parsing, anche inatteso (`internal_error`), porta a uno stato finale; un oggetto alterato o mancante è un incidente (`storage_integrity`), mentre uno storage non leggibile o un errore del DB fanno ritentare il job. Evento `document.extract` con attore `system`.
**Implementazione M3.3 (XBRL, tassonomia PCI 2018-11-04).** Stesso endpoint, tipo scelto dal `Content-Type` (`application/xml`, `text/xml`, `application/xbrl+xml`; estensione `.xbrl` o `.xml`). Al caricamento il documento intero è verificato in streaming senza albero (`safe_xml.scan`: ben formato, nessuna DTD, radice `xbrli:xbrl`, limiti di 5 MiB, elementi, attributi e namespace, scadenza); al più 20 documenti in attesa per tenant (429). Nel job `forge.ingestion.xbrl` legge schema dall'entry point, contesti, unità in euro e fatti monetari dei prospetti, riconoscendo i concetti per nome con la tabella derivata `forge.ingestion.pci_2018_11_04` (nessun file della tassonomia nel repo né caricato a runtime). Voci estratte con `source_ref = {concept, context}`, `extraction_run.method = xbrl`, snapshot con `source_kind = xbrl`. Regole e residui: `docs/XBRL_PCI.md`. I due parser condividono i tipi di `forge.ingestion.parsed` (`ParsedStatement`, `Issue`, `DocumentRejectedError`, `Deadline`).
**Implementazione M3.4 (revisione e conferma, `forge.ingestion.review`).** Il documento in `needs_review` o `needs_confirmation` si rivede con `GET /documents/{id}`: voci effettive in ordine di prospetto, valore estratto e origine (cella o concetto), correzioni, report anomalie del motore (V-01…V-09). Una correzione (`POST /documents/{id}/corrections`, accesso in scrittura all'entity) imposta, aggiunge o rimuove una voce con motivazione obbligatoria. È una riga append-only di `document_correction`, mai una modifica dell'estrazione, ed è registrata in audit (`document.correct`) con valore precedente e nuovo. Dopo ogni correzione il motore rivalida il prospetto effettivo e lo stato passa tra `needs_review` e `needs_confirmation`. La conferma (`POST …/confirm`, solo da `needs_confirmation`) presenta il `review.token` della revisione mostrata all'utente (SHA-256 di estrazione, voci effettive e correzioni; se nel frattempo il prospetto è cambiato → 409 `review_changed`), blocca la riga del documento, crea lo snapshot con il lineage di ogni valore (`line_item_value.source_ref`) e porta il documento a `confirmed` nella stessa transazione (`document.confirm`, `snapshot.create`). Il rifiuto (`POST …/reject`) è definitivo e richiede una motivazione (`document.reject`). Ogni scrittura blocca prima il documento: correzione, conferma e rifiuto non si sovrappongono. Le analisi accettano solo snapshot: un documento non confermato non è analizzabile. Stati sbagliati → 409 con `code` (`not_under_review`, `not_confirmable`, `no_change`, `too_many_corrections`, `review_changed`); se il motore trova errori bloccanti alla conferma il documento torna a `needs_review`; esercizio già confermato → 422 `period_conflict`. Intestazioni (esercizio, schema) non correggibili: si rifiuta e si ricarica.
- Limite globale del corpo delle richieste (1 MiB per il JSON, 20 MB per l'upload), applicato prima che un handler legga il corpo (review M3.1 F-08).

### 4.2 Domanda all'assistente AI CFO

```
Utente ─▶ assistant.ask(question, context={entity, fiscal_year, scenario})
  1. authz: l'utente può vedere l'entity?               (deny → 403, audit)
  2. ai_gateway: budget tenant disponibile?             (no → degradazione/blocco)
  3. Loop tool-use gestito da noi (manual loop):
       modello ⇄ tool deterministici read-only:
         get_metric(name, year, scenario) → valore + fact_id
         get_line_item(code, year)        → valore + source_ref
         explain_formula(metric)          → formula versionata
         run_what_if(params)              → crea scenario *bozza* (proposta)
  4. Post-validazione: ogni numero nella risposta deve corrispondere a un
     fact_id restituito dai tool nella stessa interazione (numeric grounding check).
     Numeri non ancorati → risposta bloccata o riformulata senza numeri.
  5. Persistenza ai_interaction (modello, token, costo, tool call, fact citati).
  6. Risposta in streaming con citazioni cliccabili.
```

Il **numeric grounding check** è un controllo deterministico lato server: estrae i valori numerici dalla risposta, li normalizza (formato italiano, %, migliaia) e li confronta con i valori restituiti dai tool (inclusi derivati banali dichiarati, es. differenze tra due fatti calcolate da un tool `compute_delta`). È il principale presidio contro le allucinazioni numeriche.

## 5. Architettura degli agenti AI (runtime di prodotto)

### 5.1 Modello di agente

Ogni agente Forge (CFO, Analyst, CMO, …) è un **modulo di dominio** che espone:

| Elemento | Descrizione |
|---|---|
| `AgentSpec` | nome, versione, system prompt versionato, modello di default, effort, budget per interazione |
| `Toolset` | tool tipizzati (JSON Schema, `strict: true`), ciascuno con livello: `read`, `propose`, `act` |
| `Policy` | regole di autorizzazione per tool e per ruolo utente; tool `act` sempre dietro `approvals` |
| `EvalSuite` | dataset di valutazione e soglie minime per il rilascio |

### 5.2 Coordinamento (Forge Core Engine — Orchestrator)

```
                    ┌───────────────────────────────┐
  richiesta utente ▶│ Orchestrator (deterministico) │
                    │ - routing per intento/modulo  │
                    │ - contesto tenant & permessi  │
                    │ - budget e limiti di passi    │
                    └──────┬───────────┬────────────┘
                           │           │
                ┌──────────▼──┐   ┌────▼─────────┐
                │ Agente CFO  │   │ Agente       │   (futuro)
                │ tool finance│   │ Analyst      │
                └──────┬──────┘   └────┬─────────┘
                       │               │
                       ▼               ▼
              ┌────────────────────────────────────┐
              │ Enterprise Memory (fatti tipizzati │
              │ con provenienza, per tenant)       │
              └────────────────────────────────────┘
```

Regole di coordinamento [O]:
1. **Niente comunicazione libera agente→agente.** Gli agenti collaborano solo tramite tool tipizzati esposti dall'orchestrator (es. il CMO chiama `finance.get_margin_by_channel`, non "chiede" al CFO in linguaggio naturale). Questo rende i flussi testabili e auditabili.
2. **Limiti duri**: max passi di tool-use per interazione (es. 12), max token, timeout; superamento → risposta parziale dichiarata.
3. **Livelli di autonomia**: L0 solo lettura (v1), L1 proposta (scenari, bozze), L2 azione con approvazione (futuro: es. invio report via email), L3 azione autonoma (non previsto).
4. **Enterprise Memory** non è una "memoria conversazionale" opaca: è un archivio di **fatti tipizzati con provenienza** (es. "politica di incasso clienti: 60 gg — fonte: utente X, data"). Nessun fatto entra in memoria senza fonte; l'utente può vederli e cancellarli.

### 5.3 Scelta del pattern di integrazione LLM (ADR-007)

Si usa **Claude Messages API con tool use e loop gestito da Forge** (non Managed Agents) perché [F: skill claude-api]:
- il loop manuale è raccomandato quando servono approvazione umana, logging personalizzato, esecuzione condizionale;
- Managed Agents è in beta e non è attualmente idoneo a Zero Data Retention;
- tutti i tool del CFO sono funzioni nostre su dati nostri: non serve una sandbox ospitata.

Parametri di riferimento (da validare con eval prima di M6):
- Modello di default per assistente e analisi narrativa: `claude-opus-5-5` (effort da tarare per route; default del modello `medium`).
- Classificazione/mapping ad alto volume: candidati `claude-haiku-5-5` o `claude-sonnet-5-5` **solo se l'eval dimostra qualità equivalente**.
- Prompt caching sul prefisso stabile (system + definizioni tool + contesto entity).
- Structured outputs (`output_config.format`) per l'estrazione PDF.
- Gestione `stop_reason: "refusal"` e fallback server-side dove disponibile.

## 6. API

| Aspetto | Scelta |
|---|---|
| Stile | REST JSON, risorse annidate per tenant implicito (dal token) |
| Versioning | Prefisso `/api/v1`; breaking change → v2 con periodo di deprecazione ≥ 6 mesi |
| Contratto | OpenAPI 3.1 generato da FastAPI, verificato in CI (diff di contratto) |
| Errori | RFC 9457 (Problem Details) con `trace_id` |
| Paginazione | Cursor-based |
| Idempotenza | Header `Idempotency-Key` su POST che creano risorse o job |
| Asincronia | `202 Accepted` + risorsa `jobs/{id}`; aggiornamenti via SSE |
| Rate limiting | Per utente e per tenant; separato per endpoint AI |
| Streaming AI | Server-Sent Events |

Endpoint principali v1 (indicativi):

```
POST   /api/v1/entities                         crea azienda analizzata
GET    /api/v1/entities/{id}
POST   /api/v1/entities/{id}/documents          upload (multipart) → job
GET    /api/v1/documents/{id}                   stato, anomalie
POST   /api/v1/documents/{id}/corrections       correzione con motivazione (M3.4)
POST   /api/v1/documents/{id}/confirm           conferma utente (crea snapshot)
POST   /api/v1/documents/{id}/reject            rifiuto definitivo con motivazione (M3.4)
GET    /api/v1/documents/excel-template         modello Excel da compilare (M3.4)
GET    /api/v1/entities/{id}/statements?year=   prospetti canonici
GET    /api/v1/entities/{id}/reclassifications?year=&type=
GET    /api/v1/entities/{id}/metrics?year=&scenario=
GET    /api/v1/metrics/{fact_id}/lineage         provenienza completa
POST   /api/v1/entities/{id}/scenarios           crea scenario
POST   /api/v1/scenarios/{id}/run                calcolo forecast/stress
POST   /api/v1/entities/{id}/reports             genera report → job
POST   /api/v1/assistant/conversations           nuova conversazione
POST   /api/v1/assistant/conversations/{id}/messages   (SSE)
GET    /api/v1/audit-events                      (Admin/Auditor)
GET    /api/v1/usage                             consumi AI per tenant
```

## 7. Autenticazione e autorizzazione

**Autenticazione.** OIDC Authorization Code + PKCE verso IdP esterno (D-08). Il backend valida JWT (firma, `iss`, `aud`, `exp`), non conserva password. MFA obbligatoria per Owner/Admin. Sessioni brevi (access token 15 min) con refresh rotation.

**Autorizzazione.** RBAC a due livelli:

| Ruolo (tenant) | Permessi |
|---|---|
| Owner | Tutto, incluso billing, cancellazione tenant, gestione ruoli |
| Admin | Gestione utenti/entity, lettura audit |
| Analyst | Upload, conferma dati, scenari, report, assistente sulle entity assegnate |
| Viewer | Sola lettura sulle entity assegnate |
| External Auditor | Sola lettura + audit log, a tempo |

Scoping per entity: tabella `entity_membership` (`read`/`write`). **Decisione M1:** l'enforcement per entity avviene a livello applicativo (`platform.entities.service.access_level`, deny-by-default, test ISO-09). A livello DB resta la RLS sul tenant: un errore applicativo può al più esporre entity dello **stesso** tenant, mai di altri tenant. Una RLS per entity verrà rivalutata quando ci saranno dati finanziari (M2/M3), dato il costo sulle query di aggregazione.

Permessi implementati in M1 (`platform/authz/roles.py`): Owner e Admin hanno tutti i permessi; Analyst ha `tenant.read` ed `entity.create` (accede in scrittura alle entity che crea); Viewer ha `tenant.read`; External Auditor ha `tenant.read`, `entity.read_all` e `audit.read`. Ogni diniego produce un evento `authz.denied`.

**Contesto tenant (implementato in M1, ADR-013).** Il token verificato identifica l'**utente** (`sub`), non il tenant: un utente può appartenere a più tenant (es. un commercialista con più studi o clienti). Il client indica il tenant attivo con l'header `X-Forge-Tenant`. Il server lo accetta **solo** dopo aver verificato lato server una membership attiva e non scaduta, tramite la funzione `forge_current_user_memberships()` (SECURITY DEFINER, legata ad `app.user_id`). Tenant inesistente, malformato o di cui l'utente non è membro producono tutti **404**, così non si rivela l'esistenza della risorsa. Il `tenant_id` usato dalle query proviene quindi sempre dal contesto autenticato e verificato, mai da un parametro accettato senza controllo.

Ogni transazione esegue `set_config('app.tenant_id', $1, true)`, con semantica `SET LOCAL`, e le policy RLS filtrano su quel valore. Il ruolo DB applicativo `forge_app` non possiede le tabelle e non ha `BYPASSRLS`. Le sole operazioni che devono attraversare i tenant sono incapsulate in tre funzioni SECURITY DEFINER con `search_path` fisso:
- `forge_upsert_user` (eseguibile da `forge_app`): provisioning dell'utente al login per l'identità (issuer, subject) (migrazione 0005, ADR-015 §6.3);
- `forge_current_user_memberships()` (eseguibile da `forge_app`): elenco delle membership dell'utente legato alla transazione (`app.user_id`), mai di un altro utente;
- `forge_claim_job` (eseguibile **solo** dal ruolo `forge_worker`, mai dall'API): claim dei job con `SKIP LOCKED`. Il job viene poi elaborato dentro la transazione del **suo** tenant.

**Limite strutturale (review M1, F-04):** la RLS si basa su GUC impostati dall'applicazione. Una SQL injection nel processo API potrebbe impostarli liberamente. Per questo tutto l'SQL è parametrizzato (bandit in CI) e ogni identificatore SQL dinamico proviene da costanti di modulo.

**Tetto per ruolo sull'accesso alle entity (review M1, F-01):** viewer ed external auditor hanno al massimo `read`, qualunque sia il grant in `entity_membership`. Il tetto si applica a ogni lettura, quindi anche dopo un declassamento.

**MFA.** Per Owner e Admin il token deve asserire l'MFA, altrimenti la risposta è 403. La lettura dei claim è configurabile per IdP (ADR-015 §6.2): claim MFA (`FORGE_OIDC_MFA_CLAIM`, default `amr`, lista o stringa) con i valori ammessi `FORGE_MFA_AMR_VALUES` (default `mfa`); in alternativa `acr` tra `FORGE_OIDC_ACR_VALUES` (vuoto di default: `acr` ignorato). I claim registrati (`iss`, `sub`, `aud`, `exp`, `iat`, `nbf`, `jti`, `acr`) non sono rimappabili. Dinieghi MFA, token rifiutati e tentativi su tenant non propri vengono registrati sul logger `forge.security`. In produzione il controllo non è disattivabile (guardia di configurazione).

**Verifica token.** Il backend valida firma, `iss`, `aud`, `exp`, `iat` e `sub`, con 30 s di tolleranza. L'utente è identificato dalla coppia (issuer, `sub`), mai dal solo `sub`; email e nome arrivano dai claim configurati (`FORGE_OIDC_EMAIL_CLAIM`, `FORGE_OIDC_NAME_CLAIM`) e sono scartati se non sono stringhe o superano 320/200 caratteri. Sono ammessi solo algoritmi asimmetrici (RS256/ES256): `HS*` e `none` sono rifiutati. In produzione le chiavi arrivano da JWKS via https; una chiave statica da file è ammessa solo con `FORGE_ENV` development o test.

## 7.1 Frontend (implementato in M1, esteso in M3)
- **Next.js 16 / React 19**, tutte le pagine sono client component. Il browser parla solo con l'origine del frontend e le chiamate `/api/v1/*` vengono inoltrate al backend (`rewrites`): l'API non ha bisogno di aprire il CORS.
- **Login.**
  - Produzione: OIDC Authorization Code + PKCE con `oidc-client-ts`. Non è ancora verificato contro un IdP reale (D-08).
  - Sviluppo locale: token di sviluppo incollato, attivo solo con `NEXT_PUBLIC_FORGE_AUTH_MODE=dev` e **rifiutato nelle build di produzione**; un banner lo dichiara.
- **Token.** Tenuti solo in `sessionStorage`, mai in `localStorage` o in cookie.
- **Nessuna logica di calcolo né di autorizzazione lato client.** I controlli in UI, per esempio nascondere il form a chi non ha il permesso, sono solo ergonomia: decide sempre l'API.
- **Header.** `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`. La CSP con nonce è rinviata a M7 (richiede middleware) ed è prerequisito della beta: da M3 la UI mostra testo derivato dai file caricati (nome, etichette, posizioni), oggi senza sink XSS (nessun `dangerouslySetInnerHTML`, `innerHTML` o `eval`), ma il token sta in `sessionStorage` (review M3 chiusura F-09).
- **Pagine M3.4.** Azienda (`/t/{tenant}/entities/{entity}`): upload, download del modello Excel, documenti con stato, prospetti confermati. Documento (`/t/{tenant}/documents/{id}`): segnalazioni dell'estrazione, report anomalie, voci per esercizio con importi allineati (cifre tabulari) e origine, form di correzione (importi in formato italiano), storico delle correzioni, conferma e rifiuto. Durante l'estrazione le pagine si aggiornano ogni 2 secondi (al massimo 5 minuti). Nessun testo dell'API è interpretato come HTML.
- **Design system "carta di lavoro vidimata"** (`DESIGN.md` è la fonte; redesign del 2026-12-08). Token e componenti in `globals.css`; componenti React condivisi in `src/app/ui.tsx`: `PageHeader` (percorso in `nav aria-label="Percorso"`, titolo, stato, metadati in `dl`), `Panel`, `StatusBadge`, `Seal` (sigillo dello snapshot confermato: l'unico elemento enfatico), `Skeleton`. La pagina dell'azienda è una coda di lavoro (prima i documenti da correggere e da confermare). La pagina del documento ha due colonne da 1100 px (prospetto a sinistra, pannello di revisione fisso a destra), segni a margine ✓ Δ + ! con legenda, totali (`total` = voce non foglia del piano, dall'API) con doppia riga, "Vai alla voce" dal report anomalie, schede per esercizio navigabili con le frecce. Sotto i 640 px codice, origine e azione passano dentro la cella della voce, senza scorrimento orizzontale. `prefers-reduced-motion` rispettato.
- **Design v2 "strumento di verifica"** (2026-12-08, `DESIGN.md` v2). `Shell` con rail scura di navigazione (organizzazioni, aziende e, dentro un'azienda, Documenti e Analisi; sotto i 1024 px diventa un pannello a scomparsa fuori dall'ordine di tabulazione quando è chiuso), barra di comando con ⌘K/Ctrl+K e badge dell'ambiente di sviluppo. Tema chiaro e scuro (`data-theme` su `html`, preferenza di sistema come default, scelta salvata in `localStorage` con chiave `forge-theme`: solo una preferenza di visualizzazione, nessun dato). Palette dei comandi (`palette.tsx`): dialogo modale con combobox e listbox ARIA, voci di navigazione dalla `Shell` e azioni della pagina registrate con `usePaletteItems` (le voci del prospetto, gli indicatori dell'analisi). Icone disegnate per il progetto (`icons.tsx`, sempre `aria-hidden`). Pagina del documento: barra "Stato della verifica" (una tacca per voce nell'ordine del prospetto: estratta, corretta, aggiunta, citata in anomalia, con riepilogo testuale), sigillo con animazione di timbro alla conferma e link "Apri le analisi". Dopo un 409 `review_changed` le correzioni registrate nel frattempo sono evidenziate e la conferma va ripetuta (review M3 chiusura F-09).
- **Pagina delle analisi** (`/t/{tenant}/entities/{entity}/analysis`). Esecuzione su uno snapshot confermato, con esercizio precedente facoltativo (il menu propone solo esercizi che terminano prima di quello analizzato; la contiguità è verificata dal motore, V-09). Quattro indicatori di sintesi e tabelle per famiglia con stato `ok`/`not_computable` e motivazioni. Ogni indicatore apre la scheda "Origine": formula del formula set, varianti, input con il loro valore; un input che è un altro indicatore si apre nella stessa scheda (con "Indietro"), una voce del prospetto mostra la sua origine dallo snapshot (`sources`: concetto e contesto XBRL, foglio e cella Excel, oppure correzione) e il link al documento. **Il client non calcola**: valori e input arrivano dall'API come stringhe decimali e sono solo formattati (arrotondamento sulla stringa, senza aritmetica in virgola mobile).

## 7.2 Financial Engine (M2)

- Pacchetto `forge.finance.engine`: funzioni pure su `Decimal` (precisione 28, `ROUND_HALF_EVEN`), nessun I/O, rete, DB, orologio o casualità. Il contratto import-linter "Financial engine is pure" lo verifica in CI insieme a un test statico anti-`float`.
- Ingresso: `Statement` (codici del piano canonico `chart.py`, regole di risoluzione esplicite: voce assente in un prospetto completo dello schema = 0, voce fuori schema = sconosciuta) e `AnalysisParameters` (ogni scelta di policy è una variante nominata).
- Uscita: `Analysis` con report di validazione V-01…V-09 e un `MetricResult` per ciascun ID del registry (valore o `not_computable` motivato, varianti, input con lineage, `formula_set` e digest).
- Le identità contabili (CIN = PN + PFN, quadratura di cassa del rendiconto ricostruito) sono verificate a ogni calcolo: una violazione è un bug e interrompe l'elaborazione.
- Persistenza (M3.1): `forge.finance.persistence` (livello tra `api` e `platform`, contratto import-linter) salva snapshot immutabili dei prospetti confermati e le analisi con parametri, formula set, digest e impronta dei sorgenti, così che ogni calcolo sia riproducibile. Il motore resta l'unico validatore: uno snapshot è scritto solo senza errori bloccanti. Il valore esatto di ogni indicatore è conservato come testo, con la forma `numeric(28,10)` per le query (DATABASE_SCHEMA §6).
- API (M3.1): `GET/POST /api/v1/entities/{id}/snapshots`, `GET /api/v1/snapshots/{id}`, `GET/POST /api/v1/entities/{id}/analyses`, `GET /api/v1/analyses/{id}`. Lettura con accesso in lettura all'entity, creazione con accesso in scrittura; risorse invisibili → 404; creazioni e rifiuti in audit. Il `POST` degli snapshot accetta un JSON strutturato (`source_kind = manual`) ed è registrato **solo** negli ambienti `development` e `test`: in staging e produzione gli snapshot nasceranno dalla conferma di un documento caricato (M3.2+).

## 8. Infrastruttura (ipotesi D-07: AWS eu-south-1)

| Componente | Servizio [I] | Note |
|---|---|---|
| Compute API/worker | Container (ECS Fargate) | 2 task API + 1–2 worker in v1 |
| Database | RDS PostgreSQL 16 Multi-AZ | Backup PITR 35 gg, cifratura KMS |
| Storage documenti | S3 con SSE-KMS, Object Lock (compliance mode) per originali | Prefisso per tenant |
| Segreti | Secrets Manager | Nessun segreto in repo o in variabili di build |
| Edge | CloudFront + WAF | Rate limiting, regole OWASP |
| IaC | Terraform | Stato remoto cifrato |
| Osservabilità | OpenTelemetry → backend da scegliere (CloudWatch/Grafana) | |
| Ambienti | `dev` (locale, docker compose), `staging`, `prod` — account cloud separati | |

Ambiente di sviluppo locale: Docker Compose con Postgres 16; **solo dati sintetici**.

## 9. Scalabilità ed evoluzione

| Soglia [I] | Intervento |
|---|---|
| > 500 tenant o > 50 job/min | Coda dedicata (SQS) al posto di Postgres |
| Cliente Enterprise/banca | Database dedicato per tenant (stesso schema, stessa codebase), chiavi KMS dedicate |
| > 5 sviluppatori su moduli diversi | Valutare estrazione di `ingestion` e `ai_gateway` come servizi |
| Espansione UE | Tassonomie XBRL/ESEF e schemi nazionali come plugin di `ingestion` + `canonical` |

## 10. Architecture Decision Records (sintesi)

| ADR | Decisione | Alternative considerate | Trade-off |
|---|---|---|---|
| 001 | Monolite modulare | Microservizi; serverless puro | + velocità, − scalabilità indipendente (rimandata) |
| 002 | Python/FastAPI | TypeScript/NestJS; Java/Spring | + ecosistema dati/finanza, `Decimal`; − tipizzazione meno rigida (mitigata da mypy strict, pydantic) |
| 003 | Next.js | SvelteKit; Vue | + talent pool; − complessità SSR (si usa principalmente client-side) |
| 004 | PostgreSQL | MySQL; NoSQL | + RLS, JSONB, transazioni, maturità |
| 005 | Shared schema + RLS | Schema per tenant; DB per tenant | + costo e operatività; − blast radius (mitigato da RLS + test) |
| 006 | Engine puro con Decimal | Pandas/NumPy float | + esattezza; − performance (irrilevante a questi volumi) |
| 007 | Messages API + loop manuale | Managed Agents; framework agentici di terze parti | + controllo, audit, ZDR-eligibility; − più codice nostro |
| 008 | Residenza inferenza: **aperta** | Claude API first-party (`inference_geo` `us`/`global`); Vertex AI (`eu`); Bedrock regioni UE | Prezzi e disponibilità feature differiscono tra piattaforme [F: skill claude-api]; decisione D-04 |
| 009 | Coda su Postgres | Redis/Celery; SQS | + zero dipendenze; − throughput (sufficiente in v1) |
| 010 | Cloud UE | Multi-cloud | + semplicità; − lock-in (mitigato da container + Terraform) |
| 011 | IdP esterno | Auth fatta in casa | + sicurezza; − costo per MAU |
| 012 | Audit hash-chain in Postgres | Servizio di ledger esterno (QLDB-like) | + semplicità; − immutabilità "forte" (mitigata da export periodico su storage WORM) |
| 013 | Tenant attivo via header `X-Forge-Tenant` verificato con la membership lato server (M1) | `tenant_id` come claim del token (richiede un token per tenant e accoppia l'IdP al modello dati) | + multi-tenant per utente, IdP indipendente; − serve una lookup di membership per richiesta (economica, indicizzata) |
| 014 | Funzioni SECURITY DEFINER per le sole operazioni cross-tenant (M1) | Ruolo applicativo con `BYPASSRLS`; seconda connessione privilegiata | + superficie minima e auditabile (3 funzioni); − logica in SQL da mantenere con test dedicati |
| 015 | Identity provider (D-08): analisi comparativa in [`adr/ADR-015-identity-provider.md`](adr/ADR-015-identity-provider.md) | Vedi ADR | Architettura a basso lock-in: backend dipendente solo da discovery OIDC, JWKS e mappatura dei claim; nessuna attivazione a pagamento senza approvazione |
| 016 | Motore finanziario guidato da contratto (M2): piano canonico, tipi e specifica normativa `FORMULAS_fs-1.1.0.md` scritti prima del codice; verifica con implementazione di riferimento indipendente (`Fraction`) e golden dataset | Test scritti dallo stesso autore del motore; fogli di calcolo manuali | + errori di interpretazione intercettati da due letture indipendenti; − costo di mantenere due implementazioni (la seconda solo nei test) |

## 11. Dipendenze da verificare prima dell'adozione

Nessuna dipendenza è installata in questa fase. Candidati (da sottoporre a scheda di verifica in M1–M4):

| Area | Candidato | Licenza attesa | Note |
|---|---|---|---|
| Web framework | FastAPI, pydantic v2, uvicorn | MIT/BSD | Standard de facto |
| DB | SQLAlchemy 2, Alembic, psycopg 3 | MIT/LGPL | Migrazioni versionate |
| XBRL | Arelle | Apache 2.0 | Processore XBRL open-source di riferimento; valutare peso e superficie |
| Excel | openpyxl | MIT | Lettura/scrittura XLSX |
| PDF | pypdf, pdfplumber | BSD/MIT | Estrazione testo/tabelle pre-AI |
| Report PDF | WeasyPrint o ReportLab | BSD | Valutare |
| LLM | `anthropic` SDK ufficiale | MIT | Unico SDK LLM ammesso in v1 |
| Test | pytest, hypothesis, coverage | MIT/MPL | Property-based test sul motore |
| Qualità | ruff, mypy, import-linter, bandit, pip-audit | MIT/Apache | CI |
| Frontend | Next.js, React, TypeScript, Playwright | MIT/Apache | |

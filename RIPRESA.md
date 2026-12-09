# RIPRESA — Stato del progetto e istruzioni per riprendere il lavoro

> Leggere questo file all'inizio di ogni sessione. Aggiornarlo alla fine di ogni sessione.

## Stato corrente

| Campo | Valore |
|---|---|
| Data ultimo aggiornamento | 2026-12-08 |
| Milestone corrente | **M2b — Financial Intelligence** (approvata nel mandato del 2026-12-08, `docs/M2B_PROPOSAL.md`): M2b.0 e M2b.1 chiuse, golden M2b.3 fatti per i valori; prossimo M2b.2. **M3 chiusa il 2026-12-08** (10/10, perimetro di sviluppo locale). **M2** resta aperta (10/12, manca la revisione professionale delle definizioni). M1 chiusa nel perimetro di sviluppo locale |
| Branch di lavoro | `claude/forge-os-architecture-10fv8d` |
| Codice applicativo | `backend/` (FastAPI + PostgreSQL 16 con RLS), `frontend/` (Next.js), `scripts/`, CI GitHub Actions |
| Codice preesistente | archiviato in `legacy/` (D-10 approvata) |
| Dipendenze installate | Python (`backend/pyproject.toml`) e npm (`frontend/package-lock.json`), tutte pinnate e approvate; schede in `docs/dependencies.md` |
| Risorse cloud create | Nessuna |
| Spese sostenute | Nessuna |

## Exit criteria M1 (ROADMAP §2)
| Criterio | Stato | Evidenza |
|---|---|---|
| Test di isolamento verdi per ogni tabella con `tenant_id` | ✅ | `tests/test_isolation_sql.py` (ISO-01…04, 10), `test_isolation_api.py` (ISO-05 generato dall'OpenAPI, ISO-09), `test_jobs.py` (ISO-06) |
| Query senza `app.tenant_id` falliscono | ✅ | ISO-02 |
| Audit hash chain verificabile; UPDATE/DELETE/TRUNCATE falliscono | ✅ | `test_audit.py`, `test_audit_chain_unit.py` (hypothesis), endpoint `/audit-events/verify` |
| Copertura ≥ 80% su `platform` | ✅ | 95% su platform, 96% globale (92 test) |
| La CI blocca un commit con un segreto di test | ✅ | `tests/test_secret_scan.py` + step "Secret scan" nel workflow; job `backend` e `frontend` verdi su GitHub (verificati via API check-runs su e31fdd4) |
| Security review indipendente su authz/RLS (SECURITY §10) | ✅ con rischi residui | `docs/security-reviews/M1-2026-12-05.md`: 20 problemi trovati, 14 corretti (incluso l'unico di gravità alta, F-01), 6 in backlog motivato. Migrazione `0002` |
| Ogni dipendenza ha scheda approvata | ✅ | Python e npm approvate il 2026-12-05 |
| Frontend minimale (login, selezione tenant, lista entity) | ✅ | `frontend/`; E2E Playwright verdi in locale (`frontend/e2e/flows.spec.ts`). Login OIDC implementato ma non verificato con un IdP reale (D-08) |

## Cosa è stato fatto (sessione 2026-12-05)
1. Registrata l'approvazione di M0 e l'avvio di M1. Prototipo spostato in `legacy/`.
2. Backend `forge` (Python 3.12+, mypy strict):
   - `platform/identity`: verifica JWT con JWKS in produzione o chiave statica solo in dev/test; HS* e `none` rifiutati; provisioning utenti.
   - `platform/authz`: ruoli, matrice dei permessi, `TenantContext`; MFA obbligatoria per owner/admin tramite `amr`.
   - `platform/audit`: hash chain per tenant, verifica, payload canonici.
   - `platform/jobs`: coda Postgres con claim definer, elaborazione nel tenant del job, retry e backoff.
   - `platform/entities`: CRUD e scoping per entity.
   - `platform/observability`: request id e log JSON con allow-list. I log non contengono mai messaggi di eccezione.
   - `api`: rotte v1, errori RFC 9457, security header, CORS opzionale.
3. Migrazione `0001`:
   - ruoli `forge_owner`/`forge_app`/`forge_definer`;
   - RLS ENABLED+FORCED su tutte le tabelle tenant;
   - 3 funzioni SECURITY DEFINER;
   - trigger anti-mutazione sull'audit;
   - downgrade testato.
4. Tooling:
   - `Makefile`, `docker-compose.yml`, `.env.example` (senza valori), `.gitignore`;
   - `scripts/secret_scan.py`;
   - generatore di token di sviluppo;
   - workflow CI.
5. Documentazione: ARCHITECTURE §7 e ADR-013/014, DATABASE_SCHEMA §2/§2.1 e tabelle audit/job, CLAUDE.md §6, `docs/dependencies.md`, README.

## Sessione 2026-12-05 (seconda parte)
1. Il fondatore ha approvato psycopg, cryptography e cffi.
2. Schede npm del frontend preparate (`docs/dependencies.md` §6).
3. Creata `docs/traceability.csv`.
4. Security review indipendente (agente distinto, in sola lettura). Il verdetto era "approvare con correzioni"; correzioni applicate:
   - migrazione `0002_security_hardening`: trigger di concatenamento dell'audit, membership legate ad `app.user_id`, nuovo ruolo `forge_worker` per il claim dei job, EXECUTE revocato a PUBLIC di default;
   - tetto per ruolo sull'accesso alle entity;
   - `FORGE_ENV` obbligatoria e MFA di default solo con `mfa`;
   - redazione dei log di uvicorn;
   - header di sicurezza anche sui 500, HSTS, docs OpenAPI solo in development;
   - scanner dei segreti esteso all'intero repository e con nuovi pattern;
   - log di sicurezza `forge.security`.

## Sessione 2026-12-05 (terza parte)
1. Il fondatore ha scritto "procedi e mostrami anche anteprima": registrato come approvazione delle dipendenze npm e presa d'atto dei rischi residui della review.
2. Frontend Next.js:
   - login di sviluppo, attivo solo in locale e dichiarato da un banner;
   - login OIDC con PKCE;
   - selezione e creazione dell'organizzazione;
   - elenco e creazione delle aziende, con chiusura esercizio obbligatoria e nessun default silenzioso.
3. E2E Playwright verdi; screenshot di anteprima consegnati (rigenerabili con `FORGE_SCREENSHOT_DIR=… make e2e`).
4. Job CI `frontend`: npm ci, audit, type check, build.

## Decisioni prese in M1 (da confermare dal fondatore)
- **ADR-013**: il tenant attivo arriva dall'header `X-Forge-Tenant`, verificato lato server sulla membership. Il token identifica l'utente, non il tenant.
- **ADR-014**: le operazioni cross-tenant passano solo da 3 funzioni SECURITY DEFINER; nessun ruolo applicativo ha BYPASSRLS.
- Scoping per entity applicato a livello applicativo. La RLS per entity sarà rivalutata in M2/M3.

## Sessione 2026-12-05 (quarta parte) — mandato esecutivo
1. Il fondatore ha chiuso M1 nel perimetro locale collaudato e autorizzato M2, gli E2E in CI e l'analisi D-08 (senza attivare servizi a pagamento).
2. `fiscal_year_end` obbligatorio: campo richiesto in `EntityCreate`, nessun fallback nel service, migrazione `0003` che rimuove il default del DB. Le righe esistenti conservano il valore (nessuna riscrittura). Test di regressione `test_fiscal_year_end_is_mandatory_without_default`.

## Sessione 2026-12-06 — motore `fs-1.1.0`
1. Implementato il motore finanziario (`backend/src/forge/finance/engine/`) con team di agenti: Engine Engineer (motore), Test Engineer (riferimento indipendente e golden, senza leggere il motore), Reviewer (review indipendente), Researcher (ADR-015). L'orchestrator ha scritto specifica e contratto, integrato e committato.
2. Review indipendente del motore: `docs/security-reviews/M2-engine-2026-12-06.md`, 16 rilievi (1 alto). Tutti corretti tranne R-10 (validazione professionale, soggetta a spesa) e R-13 (parziale). Le correzioni hanno prodotto la specifica `fs-1.1.0`; `fs-1.0.0` non è mai stata rilasciata.
3. Decisioni metodologiche prese in autonomia, reversibili, da validare con un professionista: `QUASI_EQUITY` e CIN senza deduzione dei finanziamenti soci (R-01), tolleranza di quadratura 0 (A-01), parametri dell'esercizio precedente per leasing e intragruppo (R-06), separazione di V-08, rimozione delle riserve di rivalutazione da `MAY_BE_NEGATIVE` (C-04).
4. Verifica autonoma del piano dei conti contro il codice civile: rilievi C-01…C-03 (bassa gravità) tracciati come `xfail` stretti.
5. Piattaforma: F-17 (durata massima dei token), F-18 (PATCH entity), migrazione `0004` (data di chiusura esercizio valida).
6. ADR-015 (IdP) in stato "Proposta": raccomandazione Keycloak in locale e CI, Zitadel Cloud nel pilota (spesa da autorizzare), uscita su Keycloak.
7. Creato `FORGE_STATUS.md`.
8. Nota operativa: la suite di test reimposta le password dei ruoli globali; dopo `make test`, rieseguire `db_bootstrap` sul DB di sviluppo (TD-01).

## Sessione 2026-12-07 — identità (issuer, subject)
1. Ambiente ricostruito da zero su una macchina nuova: clone del branch, `make install` su Python 3.12, Postgres 16 nativo (Homebrew; Docker non era attivo), `make db-bootstrap`, `make migrate`. `make check` verde prima di ogni modifica (566 test), una volta neutralizzata la variabile della chiave statica esportata dal `.env` locale: `test_config` dipendeva dall'ambiente, ora è ermetico.
2. Implementati ADR-015 §6.2 e §6.3, indipendenti dalla scelta dell'IdP (chiude TD-02):
   - migrazione `0005`: tabella `app_user_identity` con chiave (issuer, subject), RLS forzata e nessun accesso dal runtime; `forge_upsert_user` con `p_issuer`; `app_user.idp_subject` deprecato; downgrade che rifiuta i dati non rappresentabili;
   - mappatura dei claim (`ClaimMapping`): `FORGE_OIDC_MFA_CLAIM`, `FORGE_OIDC_ACR_VALUES`, `FORGE_OIDC_EMAIL_CLAIM`, `FORGE_OIDC_NAME_CLAIM` con `FORGE_MFA_AMR_VALUES`; default identici al comportamento precedente.
3. Security review indipendente (agente distinto, sola lettura): `docs/security-reviews/M2-identity-2026-12-07.md`, 8 rilievi (nessuno alto, I-01 medio). Corretti I-01…I-04, I-07, I-08; I-05 e I-06 documentati.
4. **Nota operativa:** la 0005 su un database **con utenti** richiede `FORGE_MIGRATION_BACKFILL_ISSUER` uguale, carattere per carattere, all'`iss` dei loro token. Non viene mai dedotta da `FORGE_OIDC_ISSUER`.
5. Test: 615 superati, 3 `xfail` stretti, copertura 98% globale e 96% su `platform`.

## Sessione 2026-12-07 (seconda parte) — M3.1
1. Proposta M3 (`docs/M3_PROPOSAL.md`) approvata dal fondatore ("Approve, start M3.1"): D-M3-1, D-M3-2, D-M3-3 come raccomandato; D-M3-4 presa d'atto.
2. M3.1 implementato:
   - migrazione `0006`: `fiscal_period`, `statement_snapshot`, `line_item_value`, `analysis_run`, `metric_value`, `validation_item`, con RLS forzata, FK composte su tenant ed entity, solo `SELECT, INSERT` al runtime e trigger di immutabilità;
   - `forge.finance.persistence`: snapshot versionati scritti solo senza errori bloccanti, `content_hash` riverificato a ogni analisi; analisi riproducibili (parametri canonici, formula set, digest, impronta dei sorgenti); valore esatto conservato come testo accanto a `numeric(28,10)`;
   - API snapshot e analisi; l'input JSON strutturato (`source_kind = manual`) esiste solo in `development` e `test`.
3. Scelta tecnica rispetto alla proposta: l'esercizio non è legato al `fiscal_year_end` corrente (GD-08 ha un esercizio breve dopo un cambio di chiusura); si rifiuta la sovrapposizione tra periodi. Annotata in M3_PROPOSAL §5 e DATABASE_SCHEMA §6.
4. Security review indipendente: `docs/security-reviews/M3.1-statements-analyses-2026-12-07.md`, esito "approvabile con correzioni", 10 rilievi (F-01 medio: lo zero negativo produceva un falso allarme di integrità permanente). Corretti F-01, F-02, F-03, F-06 (in parte), F-07, F-09, F-10; F-04, F-05, F-08 registrati (TD-09, TD-10).
5. Parità golden: i 16 dataset attraversano API e database senza differenze (scarto ≤ 1e-9, stesso report di validazione).
6. Test: 664 superati, 3 `xfail` stretti; isolamento 31; copertura 98% globale, 97% su `platform`, 99% sul motore, 98% su `finance.persistence` e route finance. `make check` verde; DB di sviluppo ri-inizializzato (TD-01) e portato alla `0006`.

## Sessione 2026-12-07 (terza parte) — M3.2
1. Avvio approvato dal fondatore ("Start M3.2").
2. M3.2 implementato, senza nuove dipendenze:
   - migrazione `0007`: `source_document` (transizioni di stato imposte da trigger, stati finali bloccati, nessuna cancellazione), `extraction_run` ed `extracted_item` immutabili e scritti solo da `forge_worker`, FK da `statement_snapshot.source_document_id`;
   - `forge.ingestion`: `safe_xml`, controllo del contenitore `.xlsx` (record finale, allow-list dei content type, deny-list delle relazioni, limiti di byte ed elementi), modello `forge-bilancio-v1` con lettore esatto e generatore (`docs/EXCEL_TEMPLATE.md`), storage locale con chiavi del server e SHA-256;
   - upload con il corpo grezzo (niente multipart), controllo fuori dalla transazione e limitato in concorrenza, job `document.extract` nel worker (`make worker`), lista e dettaglio dei documenti;
   - limite del corpo per tutte le richieste e `limit` sugli snapshot (review M3.1 F-08, chiude TD-10).
3. **Nota tecnica:** il middleware del limite del corpo è aggiunto per primo, cioè è il più interno. `BaseHTTPMiddleware` avvolge in un ExceptionGroup le eccezioni sollevate da `receive`, e FastAPI rilancia solo le `HTTPException` lette dal corpo (le altre diventano 400).
4. Security review indipendente: `docs/security-reviews/M3.2-upload-excel-2026-12-07.md`, esito "approvabile con correzioni" con 9 rilievi (F-01 e F-02 medi: costo del controllo all'upload ed eccezioni dei parser non gestite). Tutti corretti con test di regressione; i residui sono TD-11, TD-12 e TD-04 esteso.
5. Test: 762 superati, 3 `xfail` stretti; isolamento 34; copertura 97% globale. `make check` verde; DB di sviluppo ri-inizializzato (TD-01) e portato alla `0007`. CI GitHub su `c7b223f`: backend, frontend ed e2e verdi.

## Sessione 2026-12-07/08 — M3.3 (XBRL)
1. Avvio da parte del fondatore ("Start M3.3"). Verifica di D-M3-2: il Registro Imprese richiede ancora la tassonomia PCI 2018-11-04 (istanza XBRL, non iXBRL). Il pacchetto ufficiale (SHA-256 in `docs/XBRL_PCI.md`) è stato scaricato solo in una cartella temporanea, fuori dal repo. **Nessuna licenza trovata**. Il fondatore ha scelto "Download and verify", poi "Mapping table only": nel repo c'è solo la tabella derivata.
2. Implementazione, senza nuove dipendenze:
   - `forge.ingestion.xbrl` (parser) e `pci_2018_11_04` (179 concetti mappati, 70 dettagli, 4 senza equivalente);
   - tipi comuni in `forge.ingestion.parsed`;
   - upload con `Content-Type` XML ed estensione `.xbrl`/`.xml`, `safe_xml.scan` all'upload;
   - `source_ref = {concept, context}`, snapshot con `source_kind = xbrl`;
   - nessuna migrazione.
3. Fixture: 7 istanze sintetiche scritte da un agente che non ha letto il parser né la tabella. 7/7 al 100% dei valori, anche attraverso upload e job. Spuntati i criteri di uscita XBRL ed Excel (2/10).
4. Security review indipendente: `docs/security-reviews/M3.3-xbrl-2026-12-07.md`, esito "approvabile con correzioni", 9 rilievi (F-01 memoria del job, F-02 un periodo successivo spostava l'esercizio). F-01…F-08 sono stati corretti con test di regressione, compresi F-03…F-05 rinviabili. I residui sono in TD-04 (deduplicazione, equità della coda) e TD-07 C-05 (5-ter senza ripartizione).
5. Test: 843 superati, 3 `xfail` stretti; copertura 97% globale, 99% su `xbrl`. `make check` verde; DB di sviluppo ri-inizializzato (TD-01). CI GitHub su `c687119`: backend, frontend ed e2e verdi.

## Sessione 2026-12-08 — M3.4 (revisione e conferma)
1. Avvio da parte del fondatore ("Start M3.4"), poi mandato di autonomia completa con team di agenti e revisione della grafica (registro approvazioni).
2. Implementazione, senza nuove dipendenze: migrazione `0008` (`document_correction` append-only con sequenza, `line_item_value.source_ref`, conferma solo con snapshot e viceversa), `forge.ingestion.review`, route di correzione, conferma (con token della revisione) e rifiuto, download del modello Excel, pagine azienda e documento nel frontend. Verificato nel browser integrato il percorso upload XBRL → revisione → correzione della ripartizione 5-ter → conferma → snapshot.
3. Security review indipendente: `docs/security-reviews/M3.4-review-confirm-2026-12-08.md`, "approvabile con correzioni", 9 rilievi (F-01 conferma non legata alla revisione vista). F-01…F-05 e la parte frontend di F-08 corretti con test di regressione; F-06/F-07 in TD-09, TD-04, TD-12.
4. Test: 866 superati, 3 `xfail`; copertura 98% globale, `ingestion` 92–99%. `make check` verde; DB di sviluppo ri-inizializzato e `0008` riapplicata. Criteri M3: 7/10.
5. Team di agenti: review di sicurezza, direzione di design (`DESIGN.md`), audit dei test sui file malevoli (piano in M3.5), proposta M2b (`docs/M2B_PROPOSAL.md`).

## Sessione 2026-12-08 (seconda parte) — redesign dell'interfaccia
1. Nel mandato di autonomia: design system "carta di lavoro vidimata" (`DESIGN.md`) applicato a login, organizzazioni, aziende, azienda (coda di lavoro) e documento (revisione a due colonne, segni a margine, totali a doppia riga, sigillo dello snapshot, "Vai alla voce", layout mobile). Componenti condivisi in `frontend/src/app/ui.tsx`; `ReviewLineOut.total` nell'API. Nessuna nuova dipendenza.
2. Verificato nel browser integrato a 1440 px e 375 px (nessuno scorrimento orizzontale). Review UI indipendente (agente distinto): 2 rilievi bloccanti di accessibilità e 8 da correggere, tutti corretti e riverificati nel browser (focus, annunci, contrasto della scheda, pannello scorrevole); P2 applicati salvo il breadcrumb nella barra superiore (regole morte rimosse).
4. **M3.5 avviato**: test dei file malformati o malevoli completati (criterio spuntato, M3 8/10); decisione sui concetti XBRL sconosciuti documentata in `XBRL_PCI.md`. Restano l'E2E completo nella CI e la security review di chiusura di M3. Playwright non ha i browser installati in locale (il download richiede autorizzazione): l'E2E si verifica nella CI.
3. Nota sul DB di sviluppo: un documento confermato prima della riapplicazione di `0008` ha perso la sua correzione (la tabella è stata ricreata) e mostra di nuovo l'errore V-02; è un residuo del downgrade, non un difetto del prodotto.

## Sessione 2026-12-08 (terza parte) — chiusura M3, design v2, M2b.0
1. Richiesta del fondatore: "procedi con i prossimi step" e piattaforma "graficamente moderna e innovativa".
2. **Design v2 "strumento di verifica"** (`DESIGN.md` v2):
   - rail scura con contesto dell'azienda e barra di comando con palette ⌘K;
   - tema chiaro e scuro, icone disegnate per il progetto;
   - barra "Stato della verifica" e sigillo con timbro;
   - **pagina delle analisi** con scheda "Origine" fino al concetto XBRL o alla cella Excel.
   Nessuna nuova dipendenza. Verificato nel browser integrato a 1440 e 375 px.
   Review UI indipendente: 2 P0 e 6 P1 corretti (dialog nativo, contrasti sulla rail, focus del menu mobile e della palette, titoli per pagina, barra di verifica). I P2 sono applicati salvo i gruppi ARIA della palette e il thead fisso fuori dalla revisione.
3. **E2E-01b in CI.** Il job e2e avvia anche il worker. Il test copre: XBRL sintetico → V-02 → correzione → conferma → analisi → origine → documento. Il flusso è stato verificato prima a mano nel browser. Corretto anche il selettore di E2E-01a, che aveva fatto fallire la CI di `dadcf5a`.
4. **Chiusura di M3.**
   - Security review di M3 nel suo insieme (`M3-closing`): 9 rilievi.
   - Corretti: F-01 (al massimo 10 organizzazioni per utente), F-02 (migrazione `0009`: lease dei job e worker che sopravvive agli errori del DB), F-05, F-06 e F-09b.
   - Registrati: F-03 e F-04 (TD-13), F-07 (D-M3-5), F-08 (TD-04), F-09a (CSP).
   - Review delle correzioni (`M3-closing-fixes`): S-01, S-06, S-07 e S-08 corretti; i residui sono in TD-04 e TD-12; "M3 si può chiudere".
   - Criteri M3 10/10.
5. **M2b.0.**
   - `docs/RULES_rs-1.0.0.md`: 19 regole, DuPont e Shapley, FR-INT-01…08.
   - Review indipendente (`M2b0-rules-spec-review`): "approvabile con correzioni", con R-01 e R-02 alti e R-03…R-12 medi. Gli esempi numerici sono tutti riprodotti.
   - Specifica v1.1: l'autore ha recepito R-01…R-30 (tabella §19). AR-20, AR-21 e AR-22 restano aperte per scelta dichiarata.
   - La migrazione M2b diventa `0010`, perché `0009` è il lease dei job.
   - Verifica di un agente distinto (`M2b0-rules-spec-recheck`): R-01…R-30 risolti salvo R-02 parziale; tutti i messaggi ricostruiti carattere per carattere; esempi numerici esatti. Ci sono 3 rilievi medi (V-01 ordine delle motivazioni su più esercizi, V-02 `ref` di TREND e CMP, V-03 attribuzione dei risultati TREND e CMP) e 8 bassi. Verdetto: **M2b.1 non può ancora iniziare**.
   - Specifica v1.2: l'autore ha recepito V-01…V-18 (§20).
   - Verifica mirata dello stesso agente distinto (`M2b0-rules-spec-recheck2`): nessun rilievo alto o medio; R-02 è chiuso. Verdetto: **M2b.1 può iniziare**. **M2b.0 è chiusa.**
   - V2-04 è corretto: la nota di precedenza di `M2B_PROPOSAL` vale solo per i dettagli tecnici.
   - Restano aperti:
     - V2-01 (`variants` delle analisi bloccate nella mediana), da chiudere prima del riferimento di GI-07 (M2b.3);
     - V2-02 (ordine dei controlli, 404 prima dei 422 che leggono le analisi), da chiudere prima di M2b.4;
     - V2-03 (`consigli` contro «Consiglio di amministrazione»), da chiudere prima di M2b.2;
     - V2-05 e V2-06 (Info).
6. Gate: `make check` verde (886 superati, 3 xfail, copertura 98%); DB di sviluppo ri-inizializzato con `0009`.
7. CI GitHub su `9daeaf2`: backend, frontend ed e2e verdi. La prima esecuzione su `de3428d` era fallita per un selettore ambiguo di E2E-01b e per `tail -100`; entrambi sono corretti. Gli E2E sono stati verificati anche in locale con il Chromium già installato, senza scaricare browser.

## Sessione 2026-12-09 — M2b.1 e golden M2b.3
1. **M2b.1 chiusa.**
   - Pacchetto puro `forge.finance.intelligence`: comparabilità, confronti tra esercizi, trend, confronto tra aziende, DuPont, ROI, ponti dell'EBITDA, Shapley. Contiene anche richieste canoniche e `results_hash`.
   - Copertura 100%; test di purezza ad allowlist esteso anche al motore.
   - Review `M2b1-package-review`: approvabile con correzioni, 2 rilievi medi (P-01, robustezza delle richieste; P-02, letture solo nel codice). Correzioni verificate da `M2b1-package-fixes`: "M2b.1 può essere chiusa".
2. **M2b.3 golden, parte dei valori.**
   - Riferimento in `Fraction` scritto solo dalla specifica da un agente distinto, con i dataset GI-01…GI-08 (`tests/finance/golden_intelligence/`).
   - Primo confronto: 1.223 righe uguali su 1.232. Le 9 differenze venivano da una lacuna della specifica (C-05), ora chiusa: oggi 1.232 su 1.232.
   - Le valutazioni delle regole saranno confrontate in M2b.2.
   - I fixture sono `synthetic_view`: FI-03 (riproduzione dal motore) resta da fare.
3. **Specifica v1.3**: §21 con i chiarimenti C-01…C-13.
4. **Gate**: `make check` verde (1.260 superati, 7 saltati per M2b.2, 3 xfail, copertura 98%); DB di sviluppo ri-inizializzato.
5. **Residui assegnati**:
   - prima di M2b.2: F-02 (purezza e impronta sui sottopacchetti), V2-03;
   - prima di M2b.4: lookup e presenza dei 72 indicatori nel loader (P-04), V2-02, F-03 completato;
   - F-04 e F-05 (Info).
6. **Valutazione economica data al fondatore** (stima, non dato di mercato):
   - oggi è un asset tecnico, con un valore di mercato basso senza clienti;
   - il differenziale reale è il motore deterministico con lineage;
   - il rischio principale è la distribuzione;
   - per arrivare a "milioni" servono indicativamente 200–500 studi o 600–1.200 PMI paganti.

## Sessione 2026-12-09 (seconda parte): pronto da presentare
1. **Il fondatore vuole guadagnare subito.** Valutazione onesta data: nessun prodotto garantisce guadagni rapidi e certi. Proposta: vendere subito il **check-up finanziario come servizio** e far crescere la piattaforma con i primi clienti.
2. **Report di check-up stampabile** (`…/analysis/report`, "Crea il report", "Scarica il PDF" con la stampa del browser):
   - copertina con sigillo, sintesi, indicatori per famiglia, verifica del prospetto, appendice sull'origine, avvertenze;
   - 11 pagine A4 sull'azienda di prova;
   - E2E-01b lo apre e ne controlla titolo e avvertenze.
3. **Sito pubblico su `/`** (brand Forge, `DESIGN.md` §10):
   - hero con l'interfaccia vera;
   - tracciato dell'origine come momento firma;
   - offerta di check-up con l'anteprima del report;
   - domande, `/privacy` segnaposto.
   Nessuna dipendenza, font o immagine esterna; nessun cliente, testimonianza o certificazione inventati.
4. **Verifiche.** Controlli di layout del kit taste a 1440, 1024, 768 e 390 senza rilievi; copy-lint pulito; review del movimento approvata. E2E locali 3/3; `make check` verde.

## Decisioni pendenti
- **Per presentare e vendere il check-up** (fondatore):
  - email di contatto reale (`NEXT_PUBLIC_CONTACT_EMAIL`, oggi `contatti@forge.example`);
  - prezzi;
  - informativa privacy e testo delle avvertenze verificati da un legale o da un commercialista;
  - dominio e hosting per pubblicare il sito (spesa, deployment pubblico);
  - autorizzazione a trattare in locale i bilanci reali dei clienti che li forniscono, con lettera d'incarico;
  - 5–10 contatti a cui proporre il check-up.
- **Pilota minimo** (proposto il 2026-12-09, in attesa di risposta): cambiare l'ordine delle milestone per arrivare prima a un pilota pagante.
  - M2b completa, report esportabile, M7 ridotto all'indispensabile per i dati reali; M4, M5b e M6 dopo il pilota.
  - In parallelo, a carico del fondatore: revisione professionale, IdP, cloud UE, contratti e DPA, 3–5 studi pilota.
- **D-M3-5, doppio controllo sulla conferma** (review M3 chiusura F-07):
  - oggi chi corregge può anche confermare (accesso in scrittura all'entity);
  - da valutare prima della beta un'opzione per tenant «chi corregge non conferma», oppure un permesso `document.confirm`.
- **Ambiguità della specifica M2b.0 (AR-01…AR-19)**: la review raccomanda di accettarle salvo AR-07 (termini vietati) e AR-18; restano da validare con la revisione professionale le soglie illustrative e il perimetro di FAT-01 (AR-01, AR-02, AR-12).
- **Licenza della tassonomia XBRL PCI** (azione del fondatore): chiedere a XBRL Italia una conferma scritta delle condizioni d'uso prima di qualunque uso commerciale.
- D-01…D-12 (MASTER_PLAN §8): restano valide le ipotesi di default. Le decisioni bloccanti arrivano con M4 (D-04) e M7 (D-07 cloud).
- **D-08 / ADR-015 (IdP)**: approvare account di prova, piano Zitadel (~100 $/mese stimati, prezzo da verificare), DPA, presa d'atto della licenza AGPL, scheda dell'immagine Keycloak. Nessuna attivazione senza approvazione.
- **Revisione professionale delle definizioni** (FORMULAS_fs-1.1.0 §13, review R-10, piano dei conti C-01…C-03): incarico a un dottore commercialista o revisore legale. È un exit criterion di M2 e richiede spesa.

## Prossimi passi
1. **M2b.0**:
   - chiusa (specifica v1.2 verificata); restano V2-01…V2-03 da chiudere negli incrementi indicati;
   - fatto M2b.1; prossimo: **M2b.2…M2b.5** (`docs/M2B_PROPOSAL.md` §9.1), con i golden GI-01…08 scritti da un agente indipendente dall'implementazione.
2. **Prima di qualunque dato reale** (residui di M3):
   - D-M3-3 (antimalware);
   - TD-13 (parser isolato, ruolo `forge_worker` ridotto);
   - TD-04 (quote, equità della coda);
   - TD-09, TD-11, TD-12;
   - la CSP.
3. Chiarire nella prossima versione della specifica le ambiguità residue (A-16, A-23…A-27: precedenza dei motivi di non calcolabilità, riga abbreviata assente con figli presenti).
4. Multi-issuer e cambio di IdP (ADR-015 §6.4–6.5, TD-08) dopo la scelta dell'IdP, con review indipendente; rimozione di `app_user.idp_subject`.
5. Mantenere `FORGE_STATUS.md`, `docs/traceability.csv` e `CHANGELOG.md` a ogni sessione.

## Come riprendere
1. `git checkout claude/forge-os-architecture-10fv8d && git pull`
2. Leggere `RIPRESA.md` → `CLAUDE.md` → `MASTER_PLAN.md` → documento della milestone corrente.
3. Ambiente: `make install`. Per i test serve un Postgres 16 con superuser raggiungibile via `FORGE_TEST_ADMIN_DATABASE_URL`, default `postgresql:///postgres` via socket locale. Poi `make check`.
4. Verificare in "Decisioni pendenti" se ci sono risposte nuove del fondatore.
5. Non iniziare una nuova milestone se non risulta approvata in questo file.

## Registro approvazioni
| Data | Oggetto | Decisione | Note |
|---|---|---|---|
| 2026-12-05 | M0 — pacchetto documentale | approvata | Risposta "procedi" |
| 2026-12-05 | Avvio M1 — Platform Skeleton | approvato | "Sì, avvia M1"; sviluppo solo locale, nessuna spesa né risorsa cloud |
| 2026-12-05 | Dipendenze Python dirette di M1 | approvate in blocco | fastapi, uvicorn, pydantic, sqlalchemy, alembic, psycopg, pyjwt, pytest, hypothesis, httpx, coverage, ruff, mypy, import-linter, bandit, pip-audit |
| 2026-12-05 | D-10 archiviazione prototipo | approvata (default) | Spostato in `legacy/` |
| 2026-12-05 | Presa d'atto psycopg (LGPL), cryptography, cffi | approvata | "approvo dipendenze e procedi" |
| 2026-12-05 | Security review indipendente M1 | autorizzata | Implicita in "procedi" |
| 2026-12-05 | Dipendenze npm frontend (§6 dependencies.md) | approvate | "procedi e mostrami anche anteprima" |
| 2026-12-05 | Rischi residui della security review M1 | presa d'atto | Stessa risposta; ancoraggio dell'audit come prerequisito della beta |
| 2026-12-05 | Chiusura M1 | approvata | Perimetro di sviluppo locale collaudato; verifiche di produzione aperte |
| 2026-12-05 | Avvio M2 — Financial Engine | approvato | Mandato "Autorizzazione esecutiva e sviluppo avanzato" |
| 2026-12-05 | `fiscal_year_end` obbligatorio nell'API | approvato | Migrazione `0003` senza riscrittura dati |
| 2026-12-05 | E2E nella CI GitHub | autorizzato | Stesso mandato |
| 2026-12-05 | Autonomia su decisioni tecniche ordinarie e reversibili | concessa | Restano soggetti ad autorizzazione: spese, servizi a pagamento, deployment pubblici, dati reali, modifiche irreversibili, cambi strategici, software non verificabile, nuovi rischi di sicurezza significativi, operazioni esterne con responsabilità |
| 2026-12-06 | Decisioni metodologiche `fs-1.1.0` (R-01, A-01, R-06, V-08, C-04) | prese in autonomia | Tecniche e reversibili; soggette a validazione professionale |
| 2026-12-07 | Ripresa sessione: commit e push sul branch di lavoro | autorizzati | Messaggio del fondatore; mandato del 2026-12-05 confermato con gli stessi limiti |
| 2026-12-07 | Proposta M3 (`docs/M3_PROPOSAL.md`): D-M3-1 avvio senza chiusura formale di M2, D-M3-2 download della tassonomia XBRL PCI, D-M3-3 politica antimalware provvisoria, D-M3-4 presa d'atto | approvate | Risposta "Approve, start M3.1"; M2 resta aperta fino all'avvio della revisione professionale |
| 2026-12-07 | Avvio M3.2 (upload, storage locale, job, modello Excel) | approvato | Risposta "Start M3.2"; nessuna nuova dipendenza; review indipendente eseguita |
| 2026-12-07 | Avvio M3.3 (parser XBRL, mappatura PCI, istanze sintetiche) | approvato | Risposta "Start M3.3" |
| 2026-12-07 | D-M3-2, verifica: download della tassonomia PCI 2018-11-04 in una cartella temporanea, fuori dal repo | approvato | Risposta "Download and verify (Recommended)" |
| 2026-12-07 | D-M3-2, licenza non trovata: nel repo solo la tabella derivata concetto → codice canonico, con fonte, versione e SHA-256; conferma scritta di XBRL Italia a carico del fondatore prima dell'uso commerciale | approvato | Risposta "Mapping table only (Recommended)" |
| 2026-12-07 | Identità (issuer, subject) e mappatura dei claim (ADR-015 §6.2–6.3) | presa in autonomia | Primo dei prossimi passi; nessuna spesa né servizio esterno; review indipendente eseguita |
| 2026-12-08 | Avvio M3.4 (revisione, correzioni con motivazione, conferma che crea lo snapshot, report anomalie, interfaccia) | approvato | Risposta "Start M3.4"; nessuna nuova dipendenza; review indipendente eseguita |
| 2026-12-08 | Mandato di autonomia completa: proseguire fino al completamento, team di agenti, deleghe sulle scelte, revisione della grafica dell'applicativo | approvato | Messaggio del fondatore ("procedi completamente in autonomia … ti delego tutte le scelte … sistema anche la parte di graphic design"). Limiti invariati di CLAUDE.md §4bis: nessuna spesa, servizio a pagamento, deployment pubblico, dato reale o dipendenza nuova senza scheda e approvazione esplicita; i controlli di sicurezza restano obbligatori |

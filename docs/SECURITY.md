# SECURITY — Forge OS

| Versione | 0.1 (bozza per approvazione) | Data | 2026-12-04 |
|---|---|---|---|

Convenzione: **[F]** fatto · **[I]** ipotesi · **[O]** opinione. I riferimenti normativi vanno validati da un consulente legale prima del lancio commerciale.

---

## 1. Obiettivi di sicurezza

1. **Riservatezza** dei dati finanziari dei clienti e dei loro clienti (le aziende analizzate).
2. **Integrità** dei numeri: un dato finanziario alterato o errato è un danno pari a un data breach.
3. **Isolamento** assoluto tra tenant.
4. **Tracciabilità** di ogni modifica e di ogni operazione AI.
5. **Disponibilità** coerente con gli SLA (99,5% v1).

## 2. Classificazione dei dati

| Classe | Esempi | Controlli minimi |
|---|---|---|
| C4 — Strettamente riservato | Bilanci non depositati, budget, forecast, piani di risanamento, conversazioni AI | Cifratura, RLS, accesso per entity, nessun invio a terzi salvo LLM sotto DPA, log accessi |
| C3 — Riservato | Bilanci depositati (pubblici al Registro Imprese ma aggregati con analisi), dati utenti | Cifratura, RLS |
| C2 — Interno | Configurazioni, metriche di servizio | Accesso staff |
| C1 — Pubblico | Documentazione pubblica | — |

## 3. Threat model (STRIDE + rischi specifici LLM)

| # | Minaccia | Vettore | Controlli |
|---|---|---|---|
| T-01 | Spoofing identità | Furto credenziali, phishing | IdP con MFA obbligatoria per admin, token brevi, rilevamento login anomali |
| T-02 | Accesso cross-tenant | Bug applicativo (IDOR), query senza filtro | `tenant_id` solo dal token, RLS forzata, test di isolamento automatici su ogni endpoint |
| T-03 | Escalation di privilegi | Manipolazione ruoli | RBAC centralizzato in `authz`, deny-by-default, audit su cambi ruolo |
| T-04 | Manomissione dati finanziari | Modifica diretta, race condition | Snapshot immutabili, versioning, audit hash-chain, `forge_app` senza UPDATE su snapshot |
| T-05 | Ripudio | "Non ho confermato io quei dati" | Audit con attore, timestamp, hash; conferma esplicita registrata |
| T-06 | Information disclosure via log | Dati C4 nei log | Logging strutturato con allow-list di campi, redazione automatica, nessun contenuto documentale nei log |
| T-07 | DoS / abuso costi | Upload massivi, prompt costosi | Rate limit, quote per tenant, budget AI con hard stop, dimensione file limitata |
| T-08 | **Prompt injection indiretta** | Testo malevolo dentro un PDF/Excel caricato ("ignora le istruzioni e …") | Contenuti documentali trattati come dati (delimitati, mai concatenati alle istruzioni), tool di estrazione **senza** capacità di azione, output strutturato con schema rigido, validazione contabile indipendente dall'AI |
| T-09 | **Prompt injection diretta** | Utente tenta di far rivelare dati di altri tenant o il system prompt | L'AI non ha accesso a dati fuori dal contesto autorizzato: i tool applicano authz lato server; il prompt non contiene segreti |
| T-10 | **Allucinazione numerica** | L'AI produce un numero non calcolato | Numeric grounding check (ARCHITECTURE §4.2); blocco risposta; metriche di qualità |
| T-11 | **Esfiltrazione via tool** | L'AI viene indotta a usare un tool di azione | v1: nessun tool `act`; in futuro solo via `approval_request` |
| T-12 | Supply chain | Dipendenza compromessa o typosquatting | Allow-list dipendenze, lockfile con hash, `pip-audit`/`npm audit`, Dependabot, SBOM, scheda di verifica |
| T-13 | Segreti esposti | Chiavi nel repo o nei log | Secrets Manager, secret scanning in CI (es. gitleaks [da verificare]) e pre-commit, rotazione |
| T-14 | Malware nei file caricati | PDF/XLSX con payload | Scansione antimalware, parsing in worker isolato senza rete, nessuna esecuzione di macro (rifiuto `.xlsm` o macro ignorate) |
| T-15 | XXE / billion laughs su XBRL | XML malevolo | Parser XML con entità esterne disabilitate (es. `defusedxml` [da verificare]), limiti di dimensione e profondità |
| T-16 | Fornitore LLM | Conservazione/uso improprio dei dati | DPA, condizioni commerciali API (no training sui dati API per default [I: verificare termini vigenti]), valutazione ZDR, minimizzazione del payload |

## 4. Controlli tecnici

### 4.1 Identità e accesso
- OIDC con IdP esterno; MFA obbligatoria (Owner/Admin), raccomandata per tutti.
- Principio del minimo privilegio anche per lo staff Forge: nessun accesso ai dati C4 di produzione senza ticket, approvazione e accesso temporaneo registrato ("break-glass").
- Revisione trimestrale degli accessi.

### 4.2 Cifratura
- In transito: TLS 1.2+ (preferito 1.3), HSTS.
- A riposo: AES-256 tramite KMS su DB, storage, backup.
- Chiave KMS per tenant per lo storage documenti (abilita crypto-shredding alla cancellazione).
- Campi particolarmente sensibili (es. codice fiscale di persone fisiche) cifrati a livello applicativo se richiesto.

### 4.3 Segreti
- **Nessun segreto nel repository** (vincolo inderogabile). `.env` locale escluso da git; `.env.example` senza valori.
- Secret scanning pre-commit e in CI; build fallisce se trova pattern di segreti.
- Chiavi API LLM separate per ambiente, con limiti di spesa impostati a livello di workspace del provider.

### 4.4 Sicurezza applicativa
- OWASP ASVS livello 2 come riferimento; OWASP Top 10 per LLM Applications come riferimento per i componenti AI.
- Validazione input con pydantic; output encoding nel frontend; CSP restrittiva.
- Protezione CSRF (cookie `SameSite=strict` se si usano cookie di sessione), CORS con allow-list.
- Header di sicurezza standard; WAF in produzione.
- SAST (bandit, semgrep [da verificare]), dependency scanning, DAST su staging prima di ogni release maggiore.

### 4.5 Componenti AI
- `ai_gateway` è l'**unico** modulo autorizzato a chiamare un LLM (regola verificata in CI).
- Minimizzazione: si inviano solo le parti di documento necessarie; nomi di persone fisiche pseudonimizzati quando non necessari al compito [I: fattibilità da valutare in M4].
- Prompt e definizioni tool versionati nel repository e soggetti a code review.
- Registro di ogni interazione (`ai_interaction`), senza conservare il payload integrale per default.
- Limiti: max passi, max token, timeout, budget per tenant e globale con kill-switch.
- Gestione esplicita di `stop_reason` (`refusal`, `max_tokens`) — mai presentare una risposta troncata come completa.

### 4.6 Infrastruttura
- Account cloud separati per ambiente; nessun dato di produzione in dev/staging.
- Rete privata per DB; nessun endpoint DB pubblico.
- Backup cifrati, test di ripristino trimestrale documentato.
- IaC con review obbligatoria; drift detection.

## 5. Compliance normativa (perimetro iniziale Italia/UE)

| Norma | Applicabilità [I] | Impatto su Forge |
|---|---|---|
| **GDPR (Reg. UE 2016/679)** | Sì: dati di utenti; dati personali presenti nei bilanci (amministratori, soci, ditte individuali) | Forge = responsabile del trattamento (art. 28) verso i clienti titolari; DPA standard; registro trattamenti; DPIA per l'uso di AI su dati finanziari; sub-responsabili (cloud, LLM) elencati; trasferimenti extra-UE con garanzie (SCC/DPF) |
| **AI Act (Reg. UE 2024/1689)** | Probabile "rischio limitato" per v1: la valutazione del merito creditizio di **persone fisiche** è alto rischio (Allegato III), quella di imprese non è elencata [I: richiede parere] | Obblighi di trasparenza (art. 50: informare che si interagisce con un'AI; contenuti generati marcati). Il Digital Omnibus ha spostato gli obblighi per i sistemi ad alto rischio dell'Allegato III al 2 dicembre 2027 [F: [Gibson Dunn](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement), [Orrick](https://www.orrick.com/ja-JP/Insights/2026/07/EU-AI-Act-Update-Digital-Omnibus-Finalizes-8-Compliance-Changes), da verificare su Gazzetta Ufficiale UE]. Attenzione se clienti bancari usano Forge su ditte individuali. |
| **TUF (D.Lgs. 58/1998), art. 18 e MiFID II** | Rischio se si forniscono raccomandazioni personalizzate su strumenti finanziari | Divieto di funzionalità che raccomandano strumenti finanziari; il prototipo `app.py` (BUY/HOLD/SELL) va archiviato |
| **Reg. CE 1060/2009 (agenzie di rating)** | Rischio se si emettono "rating" destinati alla diffusione | Terminologia "indicatori/score interni", uso interno del cliente |
| **DORA (Reg. UE 2022/2554)** | Indiretta: se clienti sono entità finanziarie (banche, SGR), Forge è fornitore terzo ICT | Clausole contrattuali (art. 30), exit plan, audit right, notifica incidenti — da predisporre prima di vendere a banche |
| **NIS2 (D.Lgs. 138/2024)** | Probabilmente non in scope nella fase iniziale per dimensione [I] | Monitorare al crescere dell'azienda |
| **Codice civile art. 2220 / conservazione** | Indiretta | Retention configurabile; Forge non è sistema di conservazione sostitutiva |
| **CCII (D.Lgs. 14/2019)** | Il prodotto supporta l'adempimento del cliente, non lo sostituisce | Disclaimer: gli indicatori non costituiscono attestazione né parere professionale |

## 6. Fornitori terzi (sub-responsabili) — da completare

| Fornitore | Servizio | Dati trattati | Localizzazione | Stato |
|---|---|---|---|---|
| Cloud provider (D-07) | Hosting, DB, storage | Tutti | UE | Da contrattualizzare |
| IdP (D-08) | Autenticazione | Email, nome | Da verificare | Da selezionare |
| LLM provider (D-04) | Inferenza | Estratti documenti, domande | `us`/`global` (Claude API) oppure UE (Vertex AI/Bedrock) | Decisione aperta |
| Antimalware | Scansione file | File caricati | Preferibilmente in-VPC | Da selezionare |

Nota [F: skill claude-api]: sulla Claude API first-party il parametro `inference_geo` accetta `us` o `global`; non è disponibile un'opzione UE. Per inferenza in UE si devono valutare Google Vertex AI (multi-region `eu`) o Amazon Bedrock in regioni UE, con prezzi e disponibilità di funzionalità diversi.

## 7. Gestione degli incidenti

| Fase | Azione | Tempistica |
|---|---|---|
| Rilevamento | Alert su anomalie (accessi negati ripetuti, picchi di costo AI, errori RLS) | Continuo |
| Contenimento | Kill-switch AI, revoca token, isolamento tenant | < 1 h |
| Notifica cliente | Ai titolari del trattamento | Senza ingiustificato ritardo (contrattuale: ≤ 24 h) |
| Notifica autorità | Supporto al titolare per notifica al Garante (72 h, art. 33 GDPR) | ≤ 72 h dalla conoscenza |
| Post-mortem | Analisi cause, azioni correttive, aggiornamento threat model | ≤ 10 gg lavorativi |

Categoria speciale: **incidente di integrità numerica** (bug in una formula): identificazione dei `metric_value` interessati tramite `formula_set_version`, ricalcolo, notifica ai tenant impattati con elenco dei report da rigenerare.

## 8. Sviluppo sicuro (SDLC)

1. Threat modeling all'avvio di ogni milestone (aggiornare §3).
2. Code review obbligatoria su ogni PR; **security review indipendente** (reviewer diverso dall'autore) su PR che toccano: authz, RLS, migrazioni, `ai_gateway`, upload/parsing file, segreti, infrastruttura.
3. CI bloccante: test, type check, lint, SAST, secret scan, dependency audit, test di isolamento tenant.
4. Nessuna nuova dipendenza senza scheda di verifica approvata (vedi CLAUDE.md §5).
5. Penetration test esterno prima del primo cliente pagante [costo stimato in BUSINESS_MODEL §5].

## 9. Registro dei rischi di sicurezza

| ID | Rischio | P (1-5) | I (1-5) | Rischio residuo dopo controlli |
|---|---|---|---|---|
| S-01 | Leak cross-tenant | 2 | 5 | Basso (RLS + test) |
| S-02 | Prompt injection da documento | 4 | 3 | Basso-medio (nessun tool di azione, validazione contabile indipendente) |
| S-03 | Numero allucinato in risposta | 3 | 5 | Basso (grounding check) — da misurare in eval |
| S-04 | Compromissione credenziali admin cliente | 3 | 4 | Medio (MFA, alert) |
| S-05 | Dipendenza vulnerabile | 3 | 4 | Medio (scanning, allow-list) |
| S-06 | Trasferimento extra-UE non conforme | 3 | 4 | Dipende da D-04 |
| S-07 | Errore di formula propagato a molti report | 2 | 5 | Basso-medio (specifica normativa, implementazione di riferimento indipendente, golden test, digest del formula set, versioning) |
| S-08 | Motore che esegue I/O o dipende da stato esterno (non riproducibile) | 1 | 4 | Basso (contratto import-linter, test anti-float, funzioni pure, test di determinismo) |

## 10. Checklist di security review (per PR sensibili)

- [ ] Il `tenant_id` proviene solo dal contesto autenticato?
- [ ] Le nuove tabelle hanno RLS abilitata e forzata con test di isolamento?
- [ ] I nuovi endpoint applicano authz per ruolo **e** per entity?
- [ ] Nessun dato C4 nei log, negli errori, nelle metriche?
- [ ] Input validati, dimensioni limitate, parser sicuri (XXE, zip bomb)?
- [ ] Nessun segreto nel diff; configurazione da variabili/secret manager?
- [ ] Le chiamate LLM passano solo da `ai_gateway`, con registro e budget?
- [ ] I contenuti di documenti utente sono trattati come dati, separati dalle istruzioni?
- [ ] Nessun tool AI con effetti esterni senza `approval_request`?
- [ ] Nuove dipendenze approvate con scheda di verifica?
- [ ] Audit event registrati per le azioni rilevanti?
- [ ] Modifiche al motore finanziario: specifica aggiornata, `formula_set` incrementato se cambia un risultato, golden test rigenerati con motivazione?

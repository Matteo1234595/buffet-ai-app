# ADR-015 — Identity provider (decisione D-08)

| Campo | Valore |
|---|---|
| Stato | **Proposta — in attesa di approvazione del fondatore** |
| Data | 2026-12-06 |
| Decisione | D-08 (MASTER_PLAN §8) |
| Autore | Agente security architect (ricerca); integrazione a cura dell'orchestrator |
| Ambito | Scelta dell'IdP per sviluppo, pilota e produzione; architettura a basso lock-in |
| Fuori ambito | Creazione di account, attivazione di servizi, spese, firma di DPA (tutto su approvazione, §9) |

**Legenda.** [F] fatto verificato su fonte citata · [I] ipotesi o stima nostra · [O] opinione · [V] da verificare (fonte secondaria, dato discordante o pagina ufficiale non letta). Prezzi in valuta del listino, IVA esclusa, consultati il **2026-12-06**. In questa sessione la lettura diretta delle pagine dei fornitori era bloccata dalla rete: i prezzi vengono dagli estratti del motore di ricerca delle pagine ufficiali o da fonti terze. **Ogni prezzo va riconfermato sul listino prima della firma** (§9).

## 1. Contesto e requisiti pesati

Stato attuale [F, codice]: il backend verifica access token OIDC via JWKS (`FORGE_OIDC_ISSUER`, `FORGE_OIDC_AUDIENCE`, `FORGE_OIDC_JWKS_URL`; solo RS256/ES256; durata massima 1 h) e richiede l'MFA leggendo il claim `amr` (`FORGE_MFA_AMR_VALUES`). Il tenant attivo arriva dall'header `X-Forge-Tenant`, verificato sulle membership (ADR-013): l'IdP **non** deve emettere claim di tenant. Il frontend usa `oidc-client-ts` (Authorization Code + PKCE). `app_user` è indicizzata solo per `idp_subject` UNIQUE (migrazione `0001_core_platform`), senza issuer. **Aggiornamento 2026-12-07:** §6.2 e §6.3 sono implementati (migrazione `0005`, `ClaimMapping`); vedi la nota di stato in §6.

| # | Requisito | Peso | Note |
|---|---|---|---|
| R1 | Residenza dati UE, GDPR, catena dei sub-responsabili | 20 | **Knock-out** se la regione UE non è garantita |
| R2 | Basso lock-in (standard, export, open source) | 15 | Export utenti con hash, uscita documentata |
| R3 | Costo totale nei 3 scenari (licenza + infrastruttura + operatività) | 15 | **Knock-out** se il pilota supera 3.000 €/anno [I] |
| R4 | Federazione enterprise SAML/OIDC e modello B2B (organizzazioni) | 15 | Clienti grandi con Entra ID/Okta/ADFS |
| R5 | MFA, passkey, `amr`/`acr` nell'access token | 10 | Il backend legge l'access token, non l'ID token |
| R6 | Onere operativo e di sicurezza a carico nostro | 10 | Team ridotto, nessuna reperibilità oggi [I] |
| R7 | SCIM (provisioning) | 5 | Previsto dopo M7 |
| R8 | Maturità, certificazioni, ecosistema | 10 | ISO 27001 / SOC 2 utili nelle vendite enterprise |

## 2. Fatti rilevanti per candidato

- **Keycloak** (self-hosted, Apache-2.0, progetto CNCF) [F S9]: passkey integrate nel login dalla 26.4 (2025-09); organizzazioni dalla 26 con dominio email opzionale dalla 26.4; API SCIM *preview* nella 26.7, **supportata nella 26.8** (2026-10). Brokering SAML/OIDC nativo. Mapper `amr` e livelli `acr` configurabili [V: comportamento sull'access token da provare].
- **Zitadel** (Cloud e self-hosted; sede CH) [F S5–S7]: Cloud Free 0 $ (100 DAU, 3 IdP), **Pro 100 $/mese** (25.000 DAU, 3 IdP esterni inclusi, dominio personalizzato), Enterprise su preventivo. Il DAU mensile è la somma dei DAU giornalieri; gli IdP si pagano se attivati, in media mensile. Regioni US, **UE (GCP europe-west3)**, CH, AU; scegliere la regione **richiede Pro**. Dalla v3 (2025) il codice è **AGPL-3.0**, con licenza commerciale opzionale. Organizzazioni native, IdP per organizzazione, passkey. Prezzo di eccedenza DAU/IdP non letto sul listino [V]: una fonte terza indica 50 $ ogni 2.500 DAU [V S8]. Access token opachi per default; il formato JWT si imposta per applicazione [V].
- **Authentik** (self-hosted) [F S10]: open source senza limiti di utenti; Enterprise **5 $/utente interno/mese + 0,02 $/utente esterno/mese**; Enterprise Plus da 20.000 $/anno. Licenza del core [V]. Modello B2B multi-organizzazione debole [O].
- **Ory** [S11]: Network Production a 70 $/mese o 770 $/anno [V: fonti discordanti], aDAU 0,07–0,14 $ [V]. La SSO B2B nei piani standard è solo OIDC; SAML nel piano Enterprise [V]. Il self-hosting (Kratos/Hydra/Polis) richiede più componenti.
- **Auth0 (Okta)** [S1–S4]: Free fino a 25.000 MAU, 5 organizzazioni, 1 connessione enterprise [V]; B2B Essentials da **150 $/mese** (500 MAU, 3 connessioni enterprise) [F S1]; fasce 2.500 MAU = 700 $, 10.000 = 2.100 $, 20.000 = 3.800 $ [V, fonte terza]; connessione aggiuntiva 100 $/mese fino a 30 [V]; B2B Professional da 800 $/mese con 5 connessioni [F S2]. Regione UE: Francoforte con failover a Dublino; il supporto può accedere ai dati dall'estero [F S4, forum ufficiale]. **`amr` solo nell'ID token**: per l'access token serve una Action con claim custom, e lo stato MFA si perde al refresh [F S3].
- **Okta Customer Identity** [S12]: prodotto base Enterprise **3.000 $/mese**, contratto annuale, MAU come add-on [V].
- **Microsoft Entra External ID** [F S13]: core gratuito fino a **50.000 MAU**; add-on premium (SMS e altri) senza fascia gratuita. Federazione SAML/WS-Fed nei tenant esterni (stato *preview* da verificare) [V]. Nessun modello di organizzazioni B2B, SCIM in ingresso assente [V].
- **AWS Cognito** [F S14]: Essentials con 10.000 MAU gratuiti, poi **0,015 $/MAU**; Lite 0,0055 $/MAU; Plus senza fascia gratuita. Utenti federati SAML/OIDC: 50 MAU gratuiti, poi **0,015 $/MAU**. Passkey solo da Essentials. Niente `amr` nell'access token (serve una Lambda di pre-token) [V]. Gli hash delle password non sono esportabili [F, noto].
- **Google Identity Platform** [S15]: Tier 1 gratuito fino a 49.999 MAU; Tier 2 (SAML/OIDC) gratuito fino a 49–50 MAU, poi 0,015 $/MAU [V: soglia discordante]. **Nessuna scelta della località dei dati** (issue pubblica aperta) [V]. **Knock-out R1.**
- **Opzione UE — Cloud-IAM** (FR, Keycloak gestito) [S16]: Freemium fino a 100 utenti (sconsigliato in produzione; possibile hosting AWS) [V]; piani a pagamento da circa 110 €/mese su Scaleway [V] o da 225 €/mese [V]; regioni UE su Scaleway/Outscale; ISO 27001:2022 dichiarata sul marketplace Scaleway, SOC 2 «certified soon» [V]. Ha lo stesso formato di export di Keycloak.

## 3. Matrice di valutazione (punteggi 1–5; media pesata su 5)

| Candidato | R1 | R2 | R3 | R4 | R5 | R6 | R7 | R8 | **Media** | Motivazione sintetica |
|---|---|---|---|---|---|---|---|---|---|---|
| Zitadel Cloud (UE) | 4 | 4 | 5 | 5 | 5 | 5 | 3 | 3 | **4,35** | Organizzazioni e passkey native, 100 $/mese; sub-responsabile GCP; si può uscire verso self-hosted |
| Zitadel self-hosted | 5 | 5 | 4 | 5 | 5 | 2 | 3 | 3 | **4,25** | Come Cloud, ma operatività interamente nostra; AGPL richiede approvazione (CLAUDE.md §5) |
| Keycloak self-hosted | 5 | 5 | 4 | 4 | 4 | 2 | 3 | 5 | **4,20** | Standard de facto, Apache-2.0, export completo; nessun self-service SSO per l'admin cliente |
| Cloud-IAM (Keycloak gestito UE) | 5 | 5 | 3 | 4 | 4 | 4 | 3 | 3 | **4,05** | Portabilità di Keycloak senza operatività nostra; fornitore piccolo, prezzi [V] |
| Authentik self-hosted | 5 | 4 | 4 | 3 | 4 | 2 | 3 | 3 | **3,70** | Economico, orientato al workforce più che al CIAM B2B |
| Auth0 | 3 | 2 | 2 | 5 | 4 | 5 | 4 | 5 | **3,55** | Miglior B2B self-service; costo per connessione e `amr` solo via Action |
| Okta Customer Identity | 3 | 2 | 1 | 5 | 5 | 5 | 5 | 5 | 3,55 | **Escluso**: 36.000 $/anno già nel pilota (knock-out R3) |
| AWS Cognito | 4 | 1 | 5 | 3 | 3 | 5 | 1 | 5 | **3,50** | Molto economico e già nel cloud D-07; lock-in alto (hash non esportabili, claim proprietari) |
| Entra External ID | 3 | 2 | 5 | 3 | 3 | 5 | 1 | 5 | **3,45** | Gratuito fino a 50k MAU; federazione e B2B immaturi nei tenant esterni [V] |
| Ory self-hosted | 5 | 4 | 4 | 2 | 4 | 1 | 1 | 4 | **3,45** | Molti componenti; SAML solo tramite Polis/Enterprise [V] |
| Ory Network | 3 | 3 | 3 | 2 | 4 | 5 | 2 | 4 | **3,20** | SAML solo Enterprise [V]; regione UE [V] |
| Google Identity Platform | 1 | 3 | 5 | 3 | 2 | 5 | 1 | 4 | 3,00 | **Escluso**: nessuna residenza UE configurabile (knock-out R1) [V] |

I punteggi sono [O], calcolati sui fatti del §2. Lo scarto tra i primi quattro (4,05–4,35) è piccolo: la decisione dipende da quanta operatività il fondatore accetta di sostenere (R6) e dai sub-responsabili che accetta (R1).

## 4. Stime di costo per scenario

**Ipotesi [I].**
- **Pilota**: 50 MAU, 5 tenant, nessuna SSO.
- **Crescita**: 2.000 MAU, 150 tenant, 5 connessioni SSO, 500 MAU federati.
- **Scala**: 20.000 MAU, 1.000 tenant, 30 connessioni SSO, 6.000 MAU federati.

Calcoli comuni:
- DAU-giorno al mese = MAU × 35% × 21 giorni lavorativi: circa 370 / 14.700 / 147.000.
- Self-hosted su AWS eu-south-1 (D-07): container gestiti più Postgres; Postgres in HA da «Crescita» in poi.
- Operatività a 600 €/giornata (patch CVE, aggiornamenti, backup, monitoraggio, gestione delle connessioni SSO). Avvio una tantum di 5–8 giornate (3.000–4.800 €).

| Candidato (USD o EUR come da listino, al mese) | Pilota | Crescita | Scala |
|---|---|---|---|
| Zitadel Cloud Pro, regione UE | **100 $** (Pro obbligatorio per la regione) [F S5–S6] | 100 $ + 2 IdP oltre i 3 inclusi [V]; stima ≤ 300 $ [I] | 100 $ + eccedenza di ~122.000 DAU ≈ 2.440 $ [V S8] + 27 IdP [V]; da confrontare con un preventivo Enterprise |
| Keycloak / Zitadel self-hosted | infra ~80 € + ops 0,5 gg (300 €) ≈ **380 €** [I] | infra ~300 € + ops 2 gg ≈ **1.500 €** [I] | infra ~700 € + ops 4 gg ≈ **3.100 €** [I] |
| Cloud-IAM (Keycloak gestito UE) | 0 € (Freemium, sconsigliato in produzione) / ~110–225 € [V] | preventivo [V]; stima 300–700 € [I] | preventivo [V]; stima ≥ 1.500 € [I] |
| Authentik self-hosted | ≈ 380 € (come Keycloak) [I] | ≈ 1.500 € + 40 $ di licenza esterni, opzionale [F S10] | ≈ 3.100 € + 400 $ di licenza, opzionale [F S10] |
| Auth0 B2B Essentials | 0 $ (Free) [V] | 700 $ + 2×100 $ = **900 $** [V] | 3.800 $ + 27×100 $ = **6.500 $**; al limite di 30 connessioni, quindi preventivo Enterprise probabile [V/I] |
| Okta Customer Identity | ≥ 3.000 $ [V] | ≥ 3.000 $ + MAU [V] | ≥ 3.000 $ + MAU [V] |
| Entra External ID | 0 $ [F S13] | 0 $ (+ SMS se usati) | 0 $ (≤ 50.000 MAU) |
| AWS Cognito Essentials | 0 $ | 450 × 0,015 = **6,75 $** [F S14] | 4.000 × 0,015 + 5.950 × 0,015 = **149,25 $** [F S14] |
| Google Identity Platform | 0 $ | ~6,75 $ [V] | ~89 $ [V] |
| Ory Network | 70 $ o 770 $/anno [V] | preventivo Enterprise per SAML [V] | preventivo Enterprise [V] |

**Lettura [O].** Nel pilota la soluzione gestita più economica e conforme a R1 è Zitadel Cloud Pro, a 1.200 $/anno. Il self-hosting costa in cassa di meno di quanto costa in tempo. Nella crescita Zitadel Cloud resta di un ordine di grandezza sotto Auth0 (~300 $ contro 900 $ al mese). In scala Cognito ed Entra sono i più economici in cassa, ma il lock-in è alto e il modello B2B debole. Zitadel e Keycloak gestiti convergono su 1.500–3.000 al mese, da validare con preventivi.

## 5. Analisi del lock-in

| Dimensione | Keycloak (self/gestito) | Zitadel | Auth0 / Okta | Cognito | Entra External ID |
|---|---|---|---|---|---|
| Token OIDC standard (JWT, JWKS, discovery) | Sì | Sì, se l'access token è impostato su JWT [V] | Sì; `amr` via Action [F S3] | Sì; claim proprietari (`cognito:*`) | Sì; claim v1/v2 diversi [V] |
| Export utenti con hash password | Sì (DB e export del realm) | Sì, via API/DB su self-hosted; su Cloud [V] | Solo tramite richiesta al supporto [V] | **No** | **No** [V] |
| Passkey | Esportabili dal DB, ma legate all'RP ID (dominio) | [V] | No [V] | No | No |
| TOTP / MFA | Segreti nel DB, migrabili | [V] | Ri-registrazione | Ri-registrazione | Ri-registrazione |
| Connessioni SAML dei clienti | Da riconfigurare se cambiano entityID/ACS | Idem | Idem | Idem | Idem |

**Conseguenze [I].**
- Un cambio di IdP verso o da un SaaS chiuso comporta, nel caso peggiore, il **reset delle password** (o la migrazione «lazy» al primo login), la **ri-registrazione di MFA e passkey** e la **ri-configurazione di ogni connessione SAML** presso il cliente.
- Mitigazione: l'IdP pubblicato fin dal primo giorno su un **dominio nostro** (es. `auth.<dominio-forge>`). Il dominio è RP ID per le passkey e host per issuer e metadata SAML.
- Mitigazione: **metadata SAML per URL** presso i clienti.
- Mitigazione: preferire IdP open source, il cui DB resta leggibile anche dopo l'uscita.

## 6. Architettura a basso lock-in (vincolante a prescindere dal fornitore)

> **Stato di attuazione (2026-12-07).** Indipendente dalla scelta del fornitore, quindi realizzato senza attendere l'approvazione di questo ADR:
> - §6.2 mappatura dei claim: **implementata** (`forge.platform.identity.tokens.ClaimMapping`; variabili `FORGE_OIDC_MFA_CLAIM`, `FORGE_MFA_AMR_VALUES`, `FORGE_OIDC_ACR_VALUES`, `FORGE_OIDC_EMAIL_CLAIM`, `FORGE_OIDC_NAME_CLAIM`). I test usano token sintetici con la forma dei claim di ciascun candidato; il test di contratto con un IdP reale resta da fare (D-08) e deve verificare anche che (a) una richiesta con `acr_values` alto e sola password non produca quell'`acr` nel token e (b) `amr`/`acr` restino corretti dopo il refresh (review I-05). `amr` è accettato solo come array (RFC 8176); un claim con namespace può essere anche una stringa. Il claim MFA non può essere un claim di profilo OIDC e `pwd`, `pin`, `kba` non valgono come MFA (review I-03, I-04).
> - §6.3 identità = (issuer, subject): **implementata** con la migrazione `0005` (tabella `app_user_identity`, `forge_upsert_user(p_new_id, p_issuer, p_subject, p_email, p_name)`, backfill con la variabile dedicata `FORGE_MIGRATION_BACKFILL_ISSUER`, mai con l'issuer di runtime). `app_user.idp_subject` è deprecato (non più scritto né univoco) e sarà rimosso in una migrazione successiva. Security review: `docs/security-reviews/M2-identity-2026-12-07.md`.
> - §6.4 più issuer e §6.5 cambio di IdP: **da fare**. Oggi la configurazione ammette un solo issuer.

1. **Il backend conosce solo OIDC.** Discovery (`/.well-known/openid-configuration`), JWKS, `iss`, `aud` e una **mappatura dei claim** configurabile. Nessun SDK dell'IdP nel backend né nel frontend: `oidc-client-ts` resta generico. Nessuna chiamata all'API di gestione dell'IdP nel percorso delle richieste.
2. **Mappatura dei claim** (modifica proposta alla configurazione, oggi c'è solo `FORGE_MFA_AMR_VALUES`):
   - `FORGE_OIDC_MFA_CLAIM`: default `amr`; per Auth0 un claim con namespace impostato da Action;
   - `FORGE_MFA_AMR_VALUES`: es. `mfa,otp,hwk,swk` secondo l'IdP;
   - `FORGE_OIDC_ACR_VALUES`, opzionale: es. livello LoA di Keycloak, in alternativa ad `amr`;
   - `FORGE_OIDC_EMAIL_CLAIM` e `FORGE_OIDC_NAME_CLAIM`.
   I valori per IdP vanno nella documentazione, non nel codice. Un test di contratto per ogni IdP supportato verifica che un login con MFA produca un access token accettato e uno senza MFA un 403.
3. **Identità = (issuer, subject).** Lo schema attuale indicizza `app_user` solo per `idp_subject`: due IdP potrebbero emettere lo stesso `sub` e un cambio di IdP orfanerebbe gli utenti. **Modifica di schema raccomandata** (PR sensibile: migrazione e funzione SECURITY DEFINER, quindi security review §10):
   - nuova tabella `app_user_identity(user_id → app_user.id, issuer text, subject text, created_at, last_seen_at)` con `UNIQUE(issuer, subject)`;
   - `forge_upsert_user` riceve `p_issuer`;
   - backfill delle righe esistenti con l'issuer corrente;
   - `app_user.idp_subject` deprecato e poi rimosso.
   `app_user.id` resta l'unica chiave usata da membership, audit e RLS: un cambio di IdP non tocca i dati di dominio.
4. **Più issuer durante una migrazione.** La configurazione accetta un elenco chiuso di provider `{issuer, audience, jwks_url, claim mapping}`, ciascuno legato alla propria JWKS. Il JWKS non viene mai scelto a partire dal `iss` del token se l'issuer non è nella lista.
5. **Cambio di IdP senza perdita di dati:**
   - import degli utenti nel nuovo IdP preservando gli hash dove l'export lo consente;
   - al primo login il backend collega (issuer_nuovo, sub_nuovo) all'`app_user` esistente tramite una **tabella di corrispondenza preparata offline** (vecchio sub → nuovo sub, oppure email verificata dal nuovo IdP, solo durante la finestra di migrazione e con audit);
   - **mai collegamento automatico per email a regime**, per il rischio di account takeover;
   - le membership restano invariate;
   - a fine finestra si rimuove il vecchio issuer.
6. **Il tenant resta fuori dall'IdP** (ADR-013). Le organizzazioni dell'IdP servono solo per l'instradamento SSO (home realm discovery per dominio) e per le policy MFA, mai per l'autorizzazione.

## 7. Raccomandazione

**(a) Sviluppo e pilota.**
- **Sviluppo e CI**: **Keycloak 26.x locale** in docker compose (profilo opzionale), come «IdP di conformità» per i test E2E del login OIDC reale e per i test di contratto sui claim. Costo 0, nessun account, Apache-2.0 (licenza ammessa). Prima serve la scheda di verifica dell'immagine (CLAUDE.md §5). Il token di sviluppo attuale resta per i test unitari.
- **Pilota**: **Zitadel Cloud Pro, regione UE (europe-west3)**, istanza su dominio Forge, ~**100 $/mese**, più un'istanza di staging se inclusa nel piano [V].
- **Alternativa con zero nuovi fornitori**: Keycloak self-hosted nell'account AWS di D-07, ~380 €/mese tutto incluso [I] e maggiore onere di sicurezza.

**(b) Produzione.**
- Proseguire con **Zitadel Cloud**. Passare a Enterprise o al self-hosting (AGPL o licenza commerciale) quando l'eccedenza di DAU o di IdP supera il preventivo Enterprise (indicativamente oltre ~10.000 MAU [I]).
- **Uscita sempre pronta verso Keycloak**: self-hosted o gestito UE tramite Cloud-IAM. L'architettura del §6 e i test di contratto in CI la garantiscono.
- Auth0 resta l'opzione di riserva solo se un cliente enterprise richiede SSO self-service e certificazioni non coperte da Zitadel. Il costo previsto è di ~6.500 $/mese in scala.

**Percorso di migrazione.**
1. M1/M2: modifiche del §6 (identità per issuer, mappatura dei claim, multi-issuer) e Keycloak in CI.
2. M7, su approvazione: account e DPA Zitadel, configurazione dell'istanza UE e test di contratto.
3. Pilota con utenti `FORGE-TEST-` e poi con i design partner.
4. Revisione a 2.000 MAU o alla 5ª connessione SSO, con preventivi Zitadel Enterprise e Cloud-IAM.
5. Eventuale uscita: import in Keycloak, finestra multi-issuer, riconfigurazione SAML coordinata con i clienti.

## 8. Rischi

| ID | Rischio | Mitigazione |
|---|---|---|
| IDP-1 | L'IdP è un punto unico di guasto (SLA Pro 99,5% o 99,95%) [V] | Sessioni brevi già previste; pagina di stato; valutare Enterprise (SLA più alto) in produzione |
| IDP-2 | Cambi di licenza o prezzo del fornitore (Zitadel → AGPL nel 2025) [F S7] | Uscita verso Keycloak testata in CI; contratti annuali con prezzo bloccato |
| IDP-3 | Sub-responsabili extra-UE (GCP per Zitadel; capogruppo USA per Auth0, Microsoft, AWS, Google) | DPA, elenco dei sub-responsabili, TIA, regione UE; preferire fornitori con sede UE/CH |
| IDP-4 | Access token opachi o senza `amr` (Zitadel per default [V], Auth0 [F S3], Cognito [V]) | Requisito di JWT con MFA nell'access token; test di contratto; MFA non ricavata dall'ID token |
| IDP-5 | Stato MFA perso al refresh token (Auth0) [F S3] | Test sul refresh; ri-autenticazione per le azioni Owner/Admin |
| IDP-6 | Self-hosting con patch CVE non tempestive | Solo con un responsabile ops e SLA interno di patch; altrimenti servizio gestito |
| IDP-7 | Account takeover tramite collegamento automatico per email | Vietato a regime (§6.5); claim `email_verified` obbligatorio; audit |
| IDP-8 | Onboarding SSO manuale per ogni cliente enterprise (Keycloak) | Automazione via Admin API in un tool interno; Zitadel offre IdP per organizzazione |
| IDP-9 | Prezzi [V] non confermati dal listino ufficiale | Riconferma con calcolatore o preventivo prima della firma (§9) |

## 9. Azioni che richiedono l'approvazione del fondatore

1. Approvazione di questo ADR: Zitadel come IdP primario e Keycloak come IdP di conformità e di uscita.
2. **Creazione di account** presso qualsiasi fornitore, anche gratuiti (Zitadel Cloud, Cloud-IAM, Auth0…).
3. **Sottoscrizione di piani a pagamento**: Zitadel Pro ~100 $/mese (~1.200 $/anno), staging, eventuali IdP aggiuntivi, upgrade a Enterprise e contratti annuali; metodo di pagamento.
4. **Firma del DPA** con il fornitore, accettazione dei sub-responsabili (incluso Google Cloud), eventuale TIA, aggiornamento del registro dei trattamenti (art. 30 GDPR) e dell'informativa privacy.
5. Scelta della regione dei dati (UE europe-west3 oppure CH).
6. **Spesa di hosting** per Keycloak/Zitadel self-hosted (risorse AWS, backup, monitoraggio) se si sceglie l'alternativa.
7. Approvazione della licenza **AGPL-3.0** se si adotta Zitadel self-hosted (fuori dall'elenco ammesso in CLAUDE.md §5). Scheda di verifica per l'immagine Keycloak.
8. Dominio e DNS di autenticazione (`auth.<dominio>`), se il dominio va acquistato; provider SMTP/SMS per verifiche e OTP, se a pagamento.
9. Prima connessione SSO con l'IdP di un cliente reale, che porta dati aziendali reali in produzione.

Senza autorizzazione dedicata (decisione tecnica reversibile, §4bis): le modifiche del §6, da sottoporre a security review indipendente perché toccano migrazioni, SECURITY DEFINER e authn, e Keycloak locale in CI.

## 10. Fonti (consultate il 2026-12-06)

- S1 Auth0 pricing — https://auth0.com/pricing ; fasce MAU di terze parti: https://ssojet.com/blog/auth0-free-tier-limits [V]
- S2 Auth0, «Whatever you are building…» — https://auth0.com/blog/whatever-you-are-building-auth0-has-a-plan
- S3 `amr` e access token — https://community.auth0.com/t/if-amr-claim-is-only-available-in-the-id-token-how-can-i-validate-the-access-token-to-check-for-mfa/187062 ; https://auth0.com/docs/secure/tokens/json-web-tokens/create-custom-claims
- S4 Regione UE Auth0 — https://community.auth0.com/t/data-center-for-eu-region/150928
- S5 Zitadel pricing e billing — https://zitadel.com/pricing ; https://zitadel.com/docs/legal/service-description/billing
- S6 Regioni Zitadel Cloud — https://help.zitadel.com/where-is-zitadel-cloud-data-stored
- S7 Licenza AGPL Zitadel — https://zitadel.com/blog/apache-to-agpl
- S8 Eccedenza Zitadel (terza parte) — https://skycloak.io/solutions/vs-zitadel/ [V]
- S9 Keycloak — https://www.keycloak.org/2026/10/keycloak-2680-released ; https://www.keycloak.org/2025/09/keycloak-2640-released
- S10 Authentik pricing — https://goauthentik.io/pricing
- S11 Ory pricing — https://www.ory.com/pricing ; https://skycloak.io/blog/ory-pricing-explained/ [V]
- S12 Okta pricing — https://www.okta.com/pricing [V]
- S13 Entra External ID — https://learn.microsoft.com/en-gb/entra/external-id/external-identities-pricing ; https://learn.microsoft.com/en-us/entra/external-id/direct-federation-overview
- S14 Cognito — https://aws.amazon.com/cognito/pricing/ ; https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-sign-in-feature-plans.html
- S15 Google Identity Platform — https://cloud.google.com/identity-platform/pricing ; https://issuetracker.google.com/issues/322471351 [V]
- S16 Cloud-IAM — https://cloud-iam.com/pricing ; https://european-alternatives.eu/product/cloud-iam ; https://www.scaleway.com/en/marketplace/catalog/cloud-iam/ [V]

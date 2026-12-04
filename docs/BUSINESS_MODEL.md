# BUSINESS_MODEL — Forge OS / Forge AI CFO

| Versione | 0.1 (bozza per approvazione) | Data | 2026-12-04 |
|---|---|---|---|

Convenzione: **[F]** fatto con fonte · **[I]** ipotesi · **[O]** opinione. Tutti i numeri di questo documento sono **stime di pianificazione**, non previsioni: vanno ricalibrati con dati reali da M6 in poi. Cambio di riferimento [I]: 1 USD = 0,92 EUR.

---

## 1. Modello di ricavo

SaaS in abbonamento (mensile/annuale, sconto annuale 15–17%), prezzato per **numero di aziende analizzate** (entity) e non per utente: è l'unità che riflette il valore per un commercialista e il costo per Forge (documenti, AI, storage). Consumo AI incluso entro soglie con *fair use*; eccedenze a consumo o blocco, a scelta del cliente.

### 1.1 Listino proposto [I/O]

| Piano | Target | Entity incluse | Utenti | Prezzo mensile (annuale) | Inclusi AI/mese |
|---|---|---|---|---|---|
| **Starter** | Imprenditore PMI | 1 | 2 | €89 (€890/anno) | 5 estrazioni PDF, 150 domande |
| **Professional** | CFO / PMI strutturata | 3 | 5 | €249 (€2.490/anno) | 15 estrazioni, 500 domande |
| **Advisor** | Studio commercialista / advisor | 25 | 10 | €590 (€5.900/anno) | 75 estrazioni, 1.500 domande |
| **Advisor Plus** | Studio medio-grande | 100 | 25 | €1.490 (€14.900/anno) | 300 estrazioni, 5.000 domande |
| **Enterprise** | Banche, confidi, gruppi | custom | custom | da €25.000/anno | DB dedicato, SSO, SLA 99,9%, clausole DORA |

Razionale [O]:
- Fathom (riferimento per advisor) si colloca a ~$67/mese (portfolio) e ~$450/mese (Pro) [F: aggregatori, vedi PRODUCT_SPEC §3]; Forge Advisor a €590 è giustificato solo se fornisce forecast, DSCR prospettico e assistente verificabile — da validare con i design partner.
- FP&A mid-market parte da ~$18k/anno (Cube) a $24–74k (Datarails, Pigment): Professional/Advisor costano da 3 a 30 volte meno, coerenti con PMI < €20M di fatturato.
- **Prezzi da testare** con 3–5 design partner prima del listino pubblico (ROADMAP M8).

### 1.2 Ricavi accessori (v2+)
- Report "pronto banca" a consumo (€49–99/report).
- Revisione umana del dossier da partner professionisti (revenue share; attenzione a conflitti d'interesse, §7).
- API per software house/gestionali (licenza OEM).

## 2. Costo AI per operazione (COGS variabile)

Prezzi API di riferimento [F: skill `claude-api`, cache aggiornata 2026-11-03; prezzi first-party Anthropic, da riverificare sulla pagina prezzi ufficiale prima della pianificazione finanziaria definitiva]:

| Modello | Input $/MTok | Output $/MTok | Cache read $/MTok | Note |
|---|---|---|---|---|
| `claude-opus-5-5` | 4,00 | 20,00 | 0,20 | Default raccomandato |
| `claude-sonnet-5-5` | 2,00 | 10,00 | 0,10 | Candidato per volumi alti se l'eval lo consente |
| `claude-haiku-5-5` | 0,10 | 0,50 | — | Prompt ≤ 100K token; classificazioni semplici |

Moltiplicatori [F: skill `claude-api`]: scrittura cache 1,25× (TTL 5 min) o 2× (TTL 1 h); Batch API −50% (asincrona); `inference_geo: "us"` 1,1×. Prezzi su Vertex AI / Bedrock (opzione UE, D-04) **differenti e da verificare**.

### 2.1 Stima per operazione (Opus 5.5, ipotesi di token [I])

| Operazione | Input (token) | Output + thinking (token) | Costo stimato | Note |
|---|---|---|---|---|
| Estrazione bilancio PDF 30 pp. | 60.000 | 15.000 | $0,24 + $0,30 = **$0,54** (~€0,50) | Con Batch API (non urgente) ~€0,25 |
| Mapping Excel libero | 15.000 | 3.000 | $0,06 + $0,06 = **$0,12** | |
| Domanda all'assistente | 3.000 nuovi + 25.000 in cache | 3.500 | $0,012 + $0,005 + $0,07 = **~$0,09** | Il costo è dominato dall'output |
| Commento narrativo report | 30.000 | 6.000 | $0,12 + $0,12 = **$0,24** | |

Con Sonnet 5.5 i costi si dimezzano circa; la scelta si fa **solo** su evidenza di eval (qualità equivalente), non a priori.

### 2.2 Costo AI mensile per tenant (uso pieno delle soglie incluse, Opus 5.5)

| Piano | Calcolo | Costo AI/mese | % del canone |
|---|---|---|---|
| Starter | 5×0,50 + 150×0,083 + 2×0,22 | ≈ €15,4 | 17% ⚠ |
| Professional | 15×0,50 + 500×0,083 + 6×0,22 | ≈ €50 | 20% ⚠ |
| Advisor | 75×0,50 + 1.500×0,083 + 25×0,22 | ≈ €168 | 28% ⚠ |
| Advisor Plus | 300×0,50 + 5.000×0,083 + 100×0,22 | ≈ €587 | 39% ⚠ |

**Lettura [O].** A soglie piene il costo AI supera il target NFR-13 (≤ 8% del canone). Tuttavia l'uso medio reale nei SaaS è tipicamente una frazione delle soglie (ipotesi di pianificazione: 25–35%). A utilizzo medio 30%: Starter 5%, Professional 6%, Advisor 8,5%, Advisor Plus 12%. Azioni previste:
1. Batch API per estrazioni non urgenti (−50%).
2. Prompt caching aggressivo del contesto entity (già incluso sopra per le domande).
3. Eval comparativa Opus/Sonnet per route: se Sonnet 5.5 regge su estrazione e Q&A, costi −50%.
4. Ridurre le soglie di Advisor Plus o introdurre eccedenze a consumo.
5. Monitoraggio margine per tenant (`usage_ledger`) con alert sotto il 70% di margine lordo.

## 3. Costi infrastrutturali (fissi)

Stima mensile per fase [I: listini cloud da verificare; ipotesi AWS eu-south-1]:

| Voce | Sviluppo (M1–M6) | Beta (≤ 30 tenant) | Crescita (≤ 300 tenant) |
|---|---|---|---|
| Compute (container API + worker) | €0 (locale) – €80 | €250 | €900 |
| PostgreSQL gestito (Multi-AZ da beta) | €0 – €60 | €350 | €1.000 |
| Storage + backup | €5 | €30 | €200 |
| Rete, WAF, CDN, DNS | €0 | €80 | €300 |
| Osservabilità (log, metriche, tracing) | €0 | €100 | €400 |
| Identity Provider | €0 (free tier) | €0 – €150 | €500 – €1.500 |
| Antimalware, secret manager, KMS | €0 | €50 | €150 |
| CI/CD (GitHub Actions) | €0 – €40 | €50 | €150 |
| **Totale infrastruttura** | **€0 – €285** | **≈ €900 – €1.050** | **≈ €3.600 – €4.600** |
| Uso API AI in sviluppo/test (eval inclusi) | €100 – €400 | €300 | in COGS |

## 4. Unit economics (scenario base, utilizzo medio AI 30%)

Ipotesi mix in fase di crescita [I]: 300 tenant = 120 Starter, 90 Professional, 75 Advisor, 15 Advisor Plus.

| Voce | Valore mensile |
|---|---|
| MRR | 120×89 + 90×249 + 75×590 + 15×1.490 = **€99.690** (ARR ≈ €1,2M) |
| COGS AI (30% delle soglie) | 120×4,6 + 90×15 + 75×50 + 15×176 ≈ **€8.300** |
| COGS infrastruttura | ≈ €4.600 |
| Supporto e onboarding (quota COGS) [I] | ≈ €6.000 |
| **Margine lordo** | ≈ **€80.800 (81%)** — target SaaS ≥ 75% |

Metriche da misurare dalla beta: CAC per canale, payback (target < 12 mesi), churn mensile (target < 2%), NRR (target > 105% via upgrade Advisor → Advisor Plus).

## 5. Costi una tantum e di compliance (12 mesi) [I]

| Voce | Stima |
|---|---|
| Parere legale (TUF, rating, AI Act, contratti, DPA, termini d'uso) | €8.000 – €20.000 |
| DPIA e privacy setup (consulente) | €3.000 – €8.000 |
| Validazione professionale formule (commercialista/revisore esterno) | €3.000 – €8.000 |
| Penetration test esterno (pre-lancio) | €8.000 – €15.000 |
| Assicurazione RC professionale/cyber | €3.000 – €8.000/anno |
| ISO/IEC 27001 (dal 2° anno, richiesta da banche) | €20.000 – €40.000 |
| Licenze dataset benchmark settoriali (v2) | da quotare |

## 6. Go-to-market (sintesi)

1. **Design partner (M8):** 3–5 studi commercialisti, uso gratuito 3 mesi in cambio di feedback strutturato e consenso esplicito all'uso di dati reali sotto DPA.
2. **Canale primario:** commercialisti e advisor (un contratto = 25–100 aziende). Associazioni di categoria, ordini territoriali, formazione accreditata (crediti formativi) come leva di fiducia.
3. **Canale secondario:** PMI dirette con contenuti su adeguati assetti, DSCR e rapporto con la banca.
4. **Enterprise (2028):** confidi e banche territoriali — richiede ISO 27001, clausole DORA, DB dedicato.

## 7. Conflitti di interesse e rischi di modello

| Tema | Rischio | Presidio |
|---|---|---|
| Forge suggerisce servizi di partner (es. advisory, credito) | Conflitto d'interesse; potenziale intermediazione | Nessuna segnalazione commerciale nell'assistente; eventuale marketplace separato e dichiarato |
| Fatturazione a consumo AI | Incentivo a far "consumare" di più | Soglie incluse generose, report trasparente dei consumi |
| Dati aggregati per benchmark | Uso di dati dei clienti a vantaggio di terzi | Solo con consenso contrattuale, aggregazione con soglie minime (k-anonimity), opt-out |
| Dipendenza da un unico LLM | Aumenti di prezzo, cambi di termini | `ai_gateway`, eval multi-modello, AI fuori dal percorso critico dei calcoli |

## 8. Scenari economici a 24 mesi [I]

| Scenario | Tenant paganti a 24 mesi | ARR | Ipotesi chiave |
|---|---|---|---|
| Pessimistico | 40 | ≈ €150k | Ciclo di vendita lungo sui commercialisti, forte risposta degli incumbent |
| Base | 150 | ≈ €600k | 2–3 partnership di canale, churn < 2% |
| Ottimistico | 400 | ≈ €1,6M | Partnership con software house/gestionale o rete di studi |

La burn rate dipende da D-03 e D-05 (team e budget); in assenza di questi dati non si stima il fabbisogno di capitale.

# FORGE OS — MASTER PLAN

| Campo | Valore |
|---|---|
| Documento | Master Plan (documento guida) |
| Versione | 0.1 — bozza per approvazione |
| Data | 2026-12-04 |
| Stato | **APPROVATO** (M0, 2026-12-05). M1 chiusa nel perimetro locale; **M2 Financial Engine in corso**. Stato operativo dettagliato in `FORGE_STATUS.md` |
| Owner | CTO / Lead Architect (Claude Code) — approvatore: fondatore Forge Company |

> Convenzione usata in tutti i documenti: **[F]** = fatto verificato (con fonte), **[I]** = ipotesi da validare, **[O]** = opinione/raccomandazione del CTO.

---

## 1. Executive Summary

**Cosa costruiamo.** Forge OS è una piattaforma SaaS B2B multi-tenant, AI-native, che integra dati contabili, analisi e decisioni aziendali tramite agenti AI specializzati. Il primo modulo commerciale è **Forge AI CFO**: ingestione di bilanci (XBRL, Excel, PDF), riclassificazione, indicatori deterministici (PFN, EBITDA, DSCR, liquidità, solvibilità, redditività), forecast di cassa, budget, stress test e un assistente AI le cui risposte sono **sempre ancorate a numeri calcolati dal motore e tracciabili fino al documento sorgente**.

**Tesi di prodotto [O].** Il mercato italiano dell'analisi di bilancio per PMI è servito da strumenti maturi ma "a report" (TeamSystem Check Up Impresa, Bilancio&Crisi, Genya CFO) e, a livello internazionale, da FP&A costose per mid-market (Datarails, Cube, Pigment, Abacum). Lo spazio libero è un **"CFO aumentato" verificabile**: motore deterministico certificabile + AI che spiega, interroga e simula, con audit trail completo. Il differenziale non è l'AI in sé (commodity), ma **affidabilità del dato, tracciabilità e conformità normativa italiana** (art. 2086 c.c., Codice della Crisi, prassi bancaria).

**Principio architetturale cardine [O].** *L'LLM non calcola mai un numero finanziario.* L'LLM estrae (con validazione contabile e conferma umana), classifica, spiega e orchestra; tutti i numeri sono prodotti da un **Financial Engine deterministico**, testato, versionato e con lineage completo.

**Stato attuale del repository [F].** Il repo `buffet-ai-app` contiene un prototipo Streamlit (`app.py`, ~60 righe) che scarica dati da Yahoo Finance e produce raccomandazioni BUY/HOLD/SELL. **Non è riutilizzabile** come base di Forge OS e presenta un rischio regolamentare (vedi §6). Si propone di archiviarlo in `legacy/`.

**Decisione richiesta.** Approvazione di: (a) perimetro e architettura, (b) stack tecnologico, (c) roadmap M1–M8, (d) le 12 decisioni aperte elencate in §8. Fino ad approvazione non viene scritto codice applicativo.

---

## 2. Mappa documentale

| Documento | Contenuto | Percorso |
|---|---|---|
| MASTER_PLAN.md | Visione, decisioni, rischi, governance (questo file) | `/` |
| CLAUDE.md | Regole operative per Claude Code nel repo | `/` |
| RIPRESA.md | Stato di avanzamento e istruzioni di ripresa sessione | `/` |
| FORGE_STATUS.md | Stato operativo: milestone, funzionalità reali, test, debito tecnico, rischi, costi, prontezza commerciale | `/` |
| CHANGELOG.md | Registro delle modifiche per milestone e formula set | `/` |
| FORMULAS_fs-1.0.0.md | Specifica normativa del motore finanziario | `docs/` |
| PRODUCT_SPEC.md | Requisiti funzionali e non funzionali, concorrenza, personas | `docs/` |
| ARCHITECTURE.md | Architettura, componenti, agenti, ADR | `docs/` |
| DATABASE_SCHEMA.md | Modello dati, RLS, isolamento tenant | `docs/` |
| SECURITY.md | Threat model, controlli, compliance (GDPR, AI Act, DORA) | `docs/` |
| FINANCIAL_ENGINE.md | Definizioni contabili, formule, lineage, validazioni | `docs/` |
| BUSINESS_MODEL.md | Pricing, unit economics, costi API e infrastruttura | `docs/` |
| ROADMAP.md | Milestone verificabili con exit criteria | `docs/` |
| SKILLS_MAP.md | Inventario skill/plugin/subagent, gap, team di agenti di sviluppo | `docs/` |
| TEST_PLAN.md | Strategia di test, golden dataset, eval AI | `docs/` |

---

## 3. Visione di lungo periodo e sequenza di sviluppo

```
2027 H1                2027 H2                      2028+
┌──────────────┐      ┌──────────────────────┐     ┌──────────────────────────┐
│ Forge Core   │      │ Forge AI Analyst     │     │ Forge AI CMO / Sales     │
│ Engine       │ ───▶ │ Forge Automation Eng.│ ──▶ │ Forge AI COO / Legal     │
│ Forge AI CFO │      │ Enterprise Memory v1 │     │ Marketplace integrazioni │
└──────────────┘      └──────────────────────┘     └──────────────────────────┘
```

**Razionale della sequenza [O].**
1. **CFO prima di tutto**: il dato finanziario è il "sistema nervoso" di ogni altro agente (il CMO senza margini per canale, o il Sales senza DSO, producono raccomandazioni deboli). È anche il dominio con la *willingness to pay* più verificabile (commercialisti, CFO di PMI, advisor).
2. **Core Engine nasce insieme al CFO**, non prima: costruire una "piattaforma" astratta senza un modulo che la stressi è il modo più comune di bruciare 12 mesi.
3. **Legal e COO per ultimi**: rischio professionale e regolamentare più alto, dati meno strutturati.

---

## 4. Perimetro della Prima Release (Forge AI CFO v1)

**In scope** — vedi `docs/PRODUCT_SPEC.md` per i requisiti dettagliati:
- Ingestione XBRL (tassonomia italiana PCI), Excel (template Forge + mapping assistito), PDF (estrazione AI con validazione e conferma).
- Modello contabile canonico (schema civilistico artt. 2424–2425 c.c., ordinario/abbreviato/micro).
- Riclassificazioni: SP finanziario, SP funzionale, CE a valore aggiunto, CE a margine di contribuzione (con input utente).
- Indicatori: redditività, liquidità, solvibilità, PFN (definizioni multiple dichiarate), EBITDA, DSCR (prospettico 12 mesi).
- Rendiconto finanziario indiretto (schema OIC 10).
- Forecast cash flow 12–36 mesi, budget, stress test, sensitivity.
- Report esportabili (PDF/XLSX) con appendice di lineage.
- Assistente AI con citazioni verificabili.

**Fuori scope v1 [O]** (da non promettere commercialmente): integrazione diretta con gestionali/ERP, open banking, consolidato di gruppo, bilanci IAS/IFRS, raccomandazioni d'investimento, "rating" pubblicabili, qualsiasi azione esterna automatica (email, pagamenti, invii a banche).

---

## 5. Decisioni architetturali principali (sintesi)

Dettaglio e alternative in `docs/ARCHITECTURE.md` §10 (ADR).

| # | Decisione | Scelta raccomandata [O] | Motivazione sintetica |
|---|---|---|---|
| ADR-001 | Stile architetturale | **Monolite modulare** (moduli con confini netti) | Team piccolo; microservizi prematuri moltiplicano costi e superficie d'attacco |
| ADR-002 | Backend | **Python 3.12+ / FastAPI** | Ecosistema finanziario/dati, `Decimal`, parsing XBRL/Excel/PDF |
| ADR-003 | Frontend | **TypeScript / Next.js (React)** | Standard di mercato, talent pool |
| ADR-004 | Database | **PostgreSQL 16 + Row-Level Security** | Isolamento tenant a livello DB, transazionalità, audit |
| ADR-005 | Isolamento tenant | Shared schema + `tenant_id` + RLS; opzione DB dedicato per Enterprise | Miglior rapporto costo/sicurezza nella fase iniziale |
| ADR-006 | Calcoli finanziari | Motore deterministico puro, `Decimal`, formule versionate | Riproducibilità, auditabilità, testabilità |
| ADR-007 | AI provider | **Claude API (Messages API + tool use, loop gestito da noi)** | Human-in-the-loop, audit completo, controllo costi |
| ADR-008 | Residenza dati inferenza | **Da decidere** (vedi §8, D-04) | Claude API first-party offre `inference_geo` solo `us`/`global` [F: skill claude-api, platform-availability]; per elaborazione UE servono Vertex AI (multi-region `eu`) o Amazon Bedrock regioni UE |
| ADR-009 | Code asincrone | PostgreSQL (`SELECT … FOR UPDATE SKIP LOCKED`) | Nessuna dipendenza aggiuntiva finché il volume lo consente |
| ADR-010 | Hosting | Cloud UE (Milano o Francoforte), IaC | GDPR, aspettative clienti italiani, banche |
| ADR-011 | Autenticazione | OIDC con IdP gestito o Keycloak; MFA obbligatoria | Non costruire auth in casa |
| ADR-012 | Audit | Log append-only con hash chain + registro interazioni AI | Tracciabilità richiesta dagli standard del progetto |

---

## 6. Rischi principali

Scala: Probabilità (P) e Impatto (I) da 1 a 5. Registro completo in `docs/SECURITY.md` §9 e `docs/ROADMAP.md` §6.

| # | Rischio | P | I | Mitigazione |
|---|---|---|---|---|
| R-01 | **Errore numerico in un indicatore** usato dal cliente per decisioni (es. richiesta di credito, valutazione continuità) | 3 | 5 | Motore deterministico, golden test, doppio controllo identità contabili, disclaimer, versioning formule, nessun numero generato dall'LLM |
| R-02 | **Estrazione PDF errata** non rilevata | 4 | 5 | Quadrature obbligatorie (Attivo=Passivo, utile SP=CE), soglie di confidenza, conferma umana prima dell'analisi, citazione pagina |
| R-03 | **Data leak cross-tenant** | 2 | 5 | RLS Postgres, test automatici di isolamento in CI, chiavi di storage per tenant, review di sicurezza indipendente |
| R-04 | **Riserva di attività (TUF art. 18)**: raccomandazioni personalizzate su strumenti finanziari = consulenza in materia di investimenti | 2 (oggi 4 col prototipo) | 5 | Escludere raccomandazioni su strumenti finanziari; archiviare `app.py` (output BUY/SELL); parere legale prima del lancio |
| R-05 | **"Rating" percepito come rating del credito** (Reg. CE 1060/2009 per rating destinati alla diffusione) | 2 | 4 | Terminologia "indicatori/score interno", nessuna diffusione a terzi, parere legale |
| R-06 | **Residenza dati / trasferimenti extra-UE** su inferenza AI | 3 | 4 | Decisione D-04; DPA con fornitori; pseudonimizzazione dove possibile |
| R-07 | **Costi API fuori controllo** (prompt lunghi, loop agentici) | 3 | 3 | Budget per tenant, caching dei prompt, metering per chiamata, kill-switch, alert |
| R-08 | **Concorrenza incumbent** (TeamSystem, Wolters Kluwer) con distribuzione capillare sui commercialisti | 4 | 4 | Posizionamento su verificabilità + AI conversazionale + forecast; canale partner; nicchia advisor/CFO a tempo |
| R-09 | **Dipendenza da un singolo fornitore LLM** | 3 | 3 | Strato di astrazione `ai_gateway`, eval set per confrontare modelli, AI non nel percorso critico dei calcoli |
| R-10 | **Scope creep** verso 9 agenti contemporaneamente | 4 | 4 | Gate di roadmap: nessun nuovo agente prima di product-market fit del CFO |

---

## 7. Governance del progetto e gate di approvazione umana

| Azione | Richiede approvazione esplicita del fondatore |
|---|---|
| Avvio di ogni milestone | Sì (sulla base degli exit criteria della precedente) |
| Aggiunta di una dipendenza software esterna | Sì, con scheda di verifica (licenza, manutenzione, CVE) — vedi CLAUDE.md |
| Creazione di risorse cloud a pagamento | Sì |
| Deployment pubblico (anche beta) | Sì |
| Uso di dati reali di clienti | Sì + DPA firmato + DPIA completata |
| Comunicazioni esterne (email, post, contatti) | Sì |
| Spese di qualsiasi importo | Sì |
| Merge su `main` | Sì (PR con review) |

**Separazione dei ruoli [O].** La security review viene eseguita da un agente/reviewer distinto da quello che ha implementato il codice (vedi `docs/SKILLS_MAP.md` §5), con checklist in `docs/SECURITY.md` §10.

---

## 8. Decisioni aperte (input richiesto al fondatore)

Le seguenti informazioni mancano e **condizionano** il piano. Dove non fornite, i documenti usano le ipotesi [I] indicate.

| ID | Domanda | Ipotesi di lavoro [I] | Impatto se diversa |
|---|---|---|---|
| D-01 | Mercato iniziale | Italia, poi UE (ES, FR) | Tassonomie XBRL, normativa, lingua |
| D-02 | Segmento cliente primario | Commercialisti/advisor che servono PMI (B2B2B), poi PMI dirette | Pricing, UX multi-azienda, canale |
| D-03 | Budget disponibile per 12 mesi (sviluppo + infrastruttura + legale) | €150–300k | Velocità, team, certificazioni |
| D-04 | Requisito di elaborazione AI esclusivamente in UE | Sì, richiesto dai clienti finanziari | Scelta provider (Claude API vs Vertex/Bedrock UE), prezzo |
| D-05 | Composizione del team (sviluppatori umani oltre a Claude Code) | 1 fondatore + Claude Code + 1 sviluppatore full-stack da M3 | Durata milestone |
| D-06 | Esistenza della società Forge Company (P.IVA, sede) | Da costituire / costituita | Contratti, DPA, account cloud |
| D-07 | Cloud provider preferito | AWS eu-south-1 (Milano) | IaC, costi, servizi gestiti |
| D-08 | IdP | Gestito (es. Auth0/WorkOS/Zitadel Cloud) vs Keycloak self-hosted | Costo vs controllo — analisi comparativa in `docs/adr/ADR-015-identity-provider.md` (2026-12-05); attivazione soggetta ad approvazione |
| D-09 | Design partner disponibili | 3–5 studi commercialisti | Validazione, dati di test consentiti |
| D-10 | Destino del prototipo `app.py` | Archiviazione in `legacy/` | Rischio regolamentare (R-04) |
| D-11 | Nome del repository | Mantenere `buffet-ai-app` fino a M1, poi rinominare `forge-os` | Nessuno tecnico |
| D-12 | Lingua UI | Italiano v1, inglese v1.1 | i18n da M1 comunque |

---

## 9. Prossimi passi (subordinati ad approvazione)

1. Approvazione del presente piano e risposta alle decisioni D-01…D-12.
2. Avvio **M1 — Platform Skeleton** (vedi `docs/ROADMAP.md`): struttura monorepo, CI, schema core, RLS, test di isolamento, audit log.
3. Parallelamente: richiesta di parere legale su R-04/R-05 e redazione DPIA preliminare.

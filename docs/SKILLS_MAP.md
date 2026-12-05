# SKILLS_MAP — Competenze, strumenti e team di agenti di sviluppo

| Versione | 0.2 | Data | 2026-12-05 |
|---|---|---|---|

Inventario dell'ambiente Claude Code rilevato in sessione il 2026-12-04. L'ambiente è un container cloud effimero: skill e plugin disponibili possono cambiare tra sessioni. **Nessuna skill, plugin o dipendenza è stata installata.**

---

## 1. Ambiente tecnico rilevato [F]

| Strumento | Versione | Uso in Forge OS |
|---|---|---|
| Python | 3.13 | Backend (target runtime 3.12+) |
| Node.js | 22 | Frontend |
| PostgreSQL client/server | 16 | DB locale per sviluppo e test RLS |
| Docker | 29 | Docker Compose locale |
| Chromium + Playwright | preinstallati | Test E2E, screenshot |
| `gh` CLI | preconfigurato (solo REST) | Operazioni GitHub sul repo autorizzato |
| Git | — | Branch di lavoro `claude/forge-os-architecture-10fv8d` |

Accesso GitHub limitato al repository `matteo1234595/buffet-ai-app`. Rete in uscita filtrata da proxy: molti connettori MCP risultano non raggiungibili (vedi §3).

## 2. Skill disponibili e rilevanza

### 2.1 Rilevanti — da usare
| Skill | Uso previsto | Milestone |
|---|---|---|
| `claude-api` | Integrazione Claude (modelli, prezzi, caching, tool use, structured outputs, refusal) — riferimento obbligatorio per `ai_gateway` | M4, M6 |
| `engineering:architecture`, `engineering:system-design` | Revisione ADR e design dei moduli | M1+ |
| `engineering:testing-strategy` | Evoluzione TEST_PLAN | M1+ |
| `engineering:code-review`, `code-review` | Review delle PR | Tutte |
| `security-review` | **Security review indipendente** (eseguita da agente distinto dall'autore) | Tutte |
| `simplify` | Pulizia qualità codice post-implementazione | Tutte |
| `engineering:documentation` | Manutenzione documentazione | Tutte |
| `engineering:deploy-checklist`, `engineering:incident-response`, `operations:runbook` | Preparazione rilascio, runbook | M7 |
| `finance:financial-statements`, `finance:reconciliation`, `finance:variance-analysis` | Supporto metodologico (prospetti, riconciliazione, scostamenti) | M2, M5 |
| `data:validate-data`, `data:statistical-analysis` | Qualità dati, analisi eval | M3–M6 |
| `anthropic-skills:xlsx`, `anthropic-skills:pdf`, `anthropic-skills:docx` | Generazione fixture sintetiche (XLSX/PDF) e report di esempio | M2–M6 |
| `legal:compliance-check`, `legal:legal-risk-assessment` | Pre-analisi di compliance **a supporto** (non sostituisce il parere legale) | M7 |
| `product-management:write-spec`, `competitive-brief`, `sprint-planning` | Spec di dettaglio, aggiornamento concorrenza, pianificazione | Tutte |
| `dataviz`, `data:create-viz` | Grafici nei report e nella UI | M6 |
| `design:accessibility-review`, `design:ux-copy` | WCAG 2.1 AA, microcopy italiano | M6–M7 |

### 2.2 Non rilevanti per Forge OS v1
Video (videodb, arcads, ai-video-editor, video-cleanup), e-commerce (Alura/Etsy, Wix), gaming (Unity), SEO/marketing contenuti (searchfit-seo, postiz, marketing:*), cap table/VC (carta-*), ricerca biomedica (bio-research), CRM/marketing automation (activecampaign, lusha, common-room), audio (ElevenLabs). Potenzialmente utili **dopo** il lancio per le attività commerciali (es. `marketing:*`, `lusha:prospect`) — l'uso richiede autorizzazione per qualsiasi comunicazione esterna.

Nota: alcuni plugin (es. `carta-cap-table`) iniettano istruzioni di sessione che ne impongono l'uso: non sono pertinenti a questo progetto e vengono ignorati.

### 2.3 Subagent disponibili
| Subagent | Uso |
|---|---|
| `Plan` | Piani di implementazione per milestone |
| `Explore` | Ricerca nel codice su codebase cresciuta |
| `general-purpose` | Task multi-step |
| `claude-code-guide` | Domande su Claude Code / Agent SDK |
| `nimble:nimble-researcher`, `nimble:nimble-analyst` | Ricerca concorrenza (se la rete lo consente) |

Regola (aggiornata 2026-12-05): il mandato esecutivo autorizza team di agenti, subagent e parallelizzazione, con l'obiettivo della qualità e non del numero di agenti. Restano vincolanti: indipendenza tra autore e revisore, nessun commit da parte dei subagent (integra e committa solo l'orchestrator dopo i gate), nessuna azione esterna.

## 3. Connettori MCP

| Stato | Connettori | Implicazione |
|---|---|---|
| Connessi | Google Drive, Canva, Claude Docs, claude-artifacts, Gmail/Calendar (plugin small-business), desktop-commander, browser-use, pdf-viewer | **Gmail/Calendar non vanno usati** senza autorizzazione esplicita (nessuna comunicazione esterna) |
| Non connessi (proxy 403 / config) | GitHub MCP, Linear, Datadog (richiede auth), Snowflake, Databricks, daloopa, bigdata.com, … | Non necessari in v1; GitHub si usa via `gh api` |

## 4. Competenze mancanti (gap analysis)

| Gap | Criticità | Come colmarlo | Note |
|---|---|---|---|
| Parsing XBRL tassonomia italiana PCI | Alta | Valutare **Arelle** (Apache 2.0) o parser dedicato su lxml/defusedxml; studio della tassonomia vigente (fonte: XBRL Italia) | Nessuna installazione prima della scheda di verifica |
| Principi contabili OIC e prassi italiana (riclassificazioni, CCII, CNDCEC) | Alta | Revisore/commercialista esterno; documentazione in FINANCIAL_ENGINE | La skill `finance:*` è generica, non italiana |
| Estrazione tabelle da PDF | Alta | pdfplumber/pypdf + estrazione AI strutturata; eval set | |
| Normativa (TUF, AI Act, GDPR, DORA) | Alta | Consulente legale | Le skill legal sono supporto, non parere |
| Design UX finanziaria | Media | Designer freelance o design system esistente | |
| Operazioni cloud/SRE | Media | IaC Terraform + runbook; supporto esterno a M7 | |
| Penetration testing | Media | Fornitore esterno certificato | Requisito di indipendenza |

**Skill custom da creare (proposta, dopo approvazione):** `.claude/skills/forge-financial-formula` (procedura per aggiungere/modificare una formula: definizione, golden test, bump versione, changelog) e `.claude/skills/forge-new-table` (migrazione con RLS + test di isolamento). Riducono la variabilità tra sessioni.

## 5. Team di agenti di sviluppo e coordinamento

Struttura proposta di ruoli (implementabili come subagent `.claude/agents/*.md` previa approvazione):

| Ruolo | Responsabilità | Non può |
|---|---|---|
| **CTO / Orchestrator** (sessione principale) | Pianificazione, decomposizione task, integrazione, aggiornamento RIPRESA.md | Approvare i propri gate di sicurezza |
| **Platform Engineer** | `platform/*`, migrazioni, RLS, auth, jobs | Modificare formule finanziarie |
| **Financial Engine Engineer** | `finance/engine`, golden test, FINANCIAL_ENGINE.md | Toccare I/O, DB, AI dal modulo engine |
| **AI Engineer** | `ai_gateway`, prompt, tool, eval | Introdurre tool `act` senza approvals |
| **Frontend Engineer** | `frontend/`, accessibilità, E2E | Logica di calcolo lato client |
| **Test Engineer** | Fixture sintetiche, suite di isolamento, eval harness | Modificare i risultati attesi senza motivazione approvata |
| **Security Reviewer** (indipendente) | Review con checklist SECURITY §10, threat model | Rivedere codice scritto da sé stesso |
| **Docs Steward** | Coerenza documentazione, ADR, changelog | — |

**Protocollo di coordinamento**
1. Ogni task nasce da una user story con ID requisito (`FR-*`/`NFR-*`).
2. L'orchestrator assegna il task a un ruolo; un task = un branch/PR piccolo e verificabile.
3. Handoff tramite artefatti scritti (PR description, ADR, test), non tramite contesto implicito.
4. PR sensibili → Security Reviewer distinto; esito registrato nella PR.
5. Chiusura milestone → verifica exit criteria + aggiornamento RIPRESA.md + approvazione fondatore.

## 6. Risorse verificate in sessione (2026-12-05) [F]

"Verificata" significa usata con esito osservato in questa sessione, non solo elencata.

| Risorsa | Esito | Uso |
|---|---|---|
| Subagent `general-purpose` (in background, paralleli) | ✅ funziona | Security review M1; implementazione motore; implementazione di riferimento e golden dataset; ricerca D-08 |
| WebSearch dai subagent | ✅ funziona | Ricerca prezzi e funzionalità IdP (D-08), con fonti e data di accesso |
| `gh api` REST: `commits/<sha>/check-runs` | ✅ funziona | Verifica dei risultati di GitHub Actions dopo ogni push |
| `gh api` REST: `actions/*` (run, log) | ❌ 403 dal proxy | I log dei job non sono leggibili; si legge solo esito e nome del job |
| PostgreSQL 16 locale (`pg_ctlcluster`) | ✅ funziona | Test RLS, isolamento, migrazioni |
| Chromium + Playwright 1.63 preinstallati | ✅ funziona | E2E locali e screenshot |
| Docker / Docker Compose | non verificato in sessione | Previsto per sviluppo locale (`make db-up`) |
| Connettori MCP (GitHub, Linear, Datadog, ecc.) | ❌ quasi tutti non raggiungibili (proxy 403 o autorizzazione mancante) | Non necessari; nessun uso di Gmail/Calendar |
| Skill `security-review`, `code-review` | disponibili; la review M1 è stata eseguita da subagent dedicato con checklist SECURITY §10 | Review indipendenti |

### 6.1 Organizzazione applicata in M2
| Ruolo | Agente | Vincoli di indipendenza |
|---|---|---|
| CTO / Orchestrator | sessione principale | Definisce il contratto (`chart.py`, `model.py`, `FORMULAS_fs-1.0.0.md`), integra, esegue i gate, committa |
| Financial Engine Engineer | subagent | Non legge i golden test né l'implementazione di riferimento |
| Test Engineer | subagent | Legge solo il contratto e la specifica; scrive un'implementazione di riferimento con `Fraction` (aritmetica diversa da quella del motore) e i golden dataset |
| Security Architect (ricerca) | subagent | Solo ricerca e un file ADR; nessuna registrazione a servizi |
| Reviewer indipendente | subagent distinto, dopo l'integrazione | Non ha scritto il codice che rivede |

# PRODUCT_SPEC — Forge OS / Forge AI CFO

| Versione | 0.1 (bozza per approvazione) | Data | 2026-12-04 |
|---|---|---|---|

Convenzione: **[F]** fatto con fonte · **[I]** ipotesi · **[O]** opinione.

---

## 1. Problema

1. **Le PMI italiane non hanno un CFO.** Il controllo di gestione è spesso delegato al commercialista, che produce il bilancio d'esercizio ma raramente analisi prospettiche (cash flow forecast, DSCR a 12 mesi, stress test).
2. **Obbligo di "adeguati assetti" (art. 2086 c.c.)** e Codice della Crisi d'Impresa (D.Lgs. 14/2019 e s.m.i.): l'imprenditore in forma societaria deve dotarsi di assetti idonei a rilevare tempestivamente la crisi e verificare la sostenibilità dei debiti almeno per i 12 mesi successivi [F, normativa; dettagli operativi da validare con consulente legale].
3. **Il rapporto banca-impresa è guidato da indicatori** (PFN/EBITDA, DSCR, ICR, Z-Score) che l'imprenditore spesso non conosce prima dell'incontro con la banca [F: Il Sole 24 Ore NT+ Fisco, "Bilancio post deposito"].
4. **Gli strumenti esistenti sono "a report"**: producono PDF di indici ma non permettono domande, simulazioni o spiegazioni contestuali; gli strumenti FP&A internazionali costano da decine di migliaia di dollari l'anno.

## 2. Personas e segmenti

| Persona | Contesto | Job-to-be-done | Bisogni impliciti |
|---|---|---|---|
| **P1 — Commercialista / advisor** (segmento primario [I]) | Studio con 50–500 clienti società di capitali | Offrire consulenza a valore (rating, crisi, budget) senza aumentare ore | Multi-azienda, white-label report, responsabilità professionale, tracciabilità |
| **P2 — Imprenditore PMI** | Fatturato €2–50M, nessun CFO | Capire se ha liquidità, se la banca gli darà credito, cosa succede se un cliente non paga | Linguaggio semplice, risposte rapide, riservatezza |
| **P3 — CFO / controller di PMI o mid-market** | Ha Excel e un gestionale | Forecast, budget, stress test più veloci e documentati | Integrazione Excel, versioning scenari, export |
| **P4 — Temporary CFO / advisor M&A / private banker** | Analizza molte aziende target | Due diligence finanziaria rapida e verificabile | Lineage, confronti, normalizzazioni |

Dimensione del mercato indirizzabile [F, con caveat]: società di capitali registrate a fine 2025 ≈ **1,97 milioni** (stock Movimprese/InfoCamere); PMI società di capitali attive ≈ **217.800** nel 2025 secondo definizione dimensionale UE (analisi riportata da Teleborsa, 30/11/2026). Il secondo dato è il più rilevante per il segmento P2/P3. Il numero di commercialisti iscritti all'Albo (≈120.000 [I, da verificare su CNDCEC]) è la base del segmento P1.

## 3. Studio della concorrenza

### 3.1 Panorama

| Player | Segmento | Proposta | Prezzo indicativo | Fonte |
|---|---|---|---|---|
| **TeamSystem Check Up Impresa** | Commercialisti/PMI Italia | Indici automatici, indicatori di crisi CNDCEC incl. DSCR, rating MORE, benchmark, cloud; versioni PRO e PRO ESG | Non pubblicato (preventivo) | [teamsystem.com](https://www.teamsystem.com/store/adempimenti/check-up-impresa), [flyer funzionalità](https://www.teamsystem.com/media/files/1298_TS_FLYER_LEGGERO_CheckUpImpresa_funzionalita_2024[16].pdf) |
| **Bilancio&Crisi (MySolution)** | Commercialisti Italia | Import XBRL/Excel, riclassificazione, rating MCC, indici CNDCEC, EM-Score, AI integrata (novità 2026) | n.d. | [mysolution.it](https://www.mysolution.it/fisco/informazioni/news/2026/09/24/bilanciocrisi-da-oggi-lanalisi-dimpresa-diventa-consulenza/) |
| **Genya CFO (Wolters Kluwer)** | Commercialisti/PMI Italia | Analisi di bilancio automatizzate, DSCR, monitoraggio rating bancario | n.d. | [Wolters Kluwer](https://assets.contenthub.wolterskluwer.com/api/public/content/2721426-software-genya-cfo-51148ff5ac) |
| **Libra / Suite finanziaria Camere di Commercio** | PMI Italia | Rating Fondo di Garanzia PMI (MCC), check-up | Spesso gratuito per le imprese iscritte | [ptpo.camcom.it](https://www.ptpo.camcom.it/doc/news/comunica/2025/libra/presentazione.pdf) |
| **Kit Excel adeguati assetti** | Professionisti | Budget di cassa 12 mesi, DSCR, segnali di crisi | Basso costo | [fiscoetasse.com](https://www.fiscoetasse.com/BusinessCenter/scheda/53702-kit-adeguati-assetti-pmi-in-excel.html) |
| **Agicap** | PMI EU | Cash management, forecast di tesoreria, connessione bancaria | Su preventivo; Capterra indica a partire da ~$24.000/anno (dato in conflitto con altre fonti) | [Capterra](https://www.capterra.com/p/196637/Agicap/), [checkthat.ai](https://checkthat.ai/brands/agicap/pricing) |
| **Fathom** | Advisor/commercialisti (AU/UK/US) | Reporting e KPI multi-azienda, forecast | Portfolio ~$67/mese (100 aziende), Pro ~$450/mese (dati aggregatori, nov. 2026) | [fathomhq.com/pricing](https://fathomhq.com/pricing), [toolradar](https://toolradar.com/tools/fathom-hq/pricing) |
| **Datarails** | FP&A mid-market, Excel-native | Consolidamento, budget, AI | ~$24–27k/anno (stima terzi) | [Datarails compare](https://www.datarails.com/compare/), [Rework](https://resources.rework.com/tools/fpa-planning/best-datarails-alternatives) |
| **Cube** | FP&A mid-market | Spreadsheet-native planning | Da ~$1.500/mese | [Rework AI tools 2026](https://resources.rework.com/tools/ai-tools/best-ai-tools-for-finance-teams-2026) |
| **Pigment / Anaplan** | Enterprise | Modelli di pianificazione | Mediana ~$74k/anno (Pigment, stima terzi) | [Datarails compare](https://www.datarails.com/compare/) |
| **Abacum** | Scale-up VC-backed | FP&A AI-native | Mediana ~$37k/anno (stima terzi) | [Rework](https://resources.rework.com/tools/fpa-planning/best-datarails-alternatives) |

**Nota metodologica [F].** I prezzi FP&A internazionali provengono da aggregatori e siti di vendor concorrenti, spesso in conflitto tra loro: vanno trattati come ordini di grandezza, non come listini.

### 3.2 Mappa di posizionamento

```
                     Profondità analitica / prospettica
                                  ▲
           Pigment, Anaplan ●     │      ● Datarails, Cube, Abacum
                                  │
                                  │        ★ FORGE AI CFO (target)
                                  │
   Mid/Enterprise ◀───────────────┼───────────────▶ PMI / Commercialisti
                                  │
                       Agicap ●   │   ● Genya CFO
                                  │   ● Check Up Impresa, Bilancio&Crisi
                        Fathom ●  │   ● Libra, Kit Excel
                                  ▼
                     Analisi storica / reportistica
```

### 3.3 Conclusioni competitive [O]

1. **Gli incumbent italiani competono su compliance e distribuzione**, non su UX e conversazione. Battere TeamSystem sul canale commercialisti è difficile frontalmente; è più realistico **integrarsi nel loro flusso** (import XBRL depositato, export verso i loro strumenti) e vincere sulla qualità dell'analisi prospettica.
2. **Gli FP&A internazionali non coprono la normativa italiana** (schema civilistico, CCII, prassi bancaria italiana) e hanno prezzi fuori portata per PMI sotto €20M.
3. **La differenziazione sostenibile** è nella combinazione: (a) motore deterministico con lineage dichiarato, (b) AI che spiega e risponde con citazioni, (c) scenari/stress test immediati, (d) prezzo da software professionale, non da FP&A enterprise.
4. **Rischio**: Bilancio&Crisi ha già annunciato AI integrata (set. 2026). La finestra di differenziazione "AI" si chiude in 12–24 mesi; la differenziazione su verificabilità e forecast resta.

## 4. Value proposition

> **"Il CFO della tua azienda, verificabile riga per riga."**
> Carica il bilancio, ottieni in minuti riclassificazioni, PFN, EBITDA, DSCR e un forecast di cassa; chiedi all'assistente *perché* e *cosa succede se* — ogni risposta mostra da quale voce di quale documento proviene il numero.

## 5. Requisiti funzionali — Forge AI CFO v1

Priorità MoSCoW. ID stabili, referenziati da test e roadmap.

### 5.1 Gestione account e tenant
| ID | Requisito | Priorità |
|---|---|---|
| FR-ACC-01 | Creazione organizzazione (tenant) con utente owner | M |
| FR-ACC-02 | Invito utenti con ruoli (Owner, Admin, Analyst, Viewer, External Auditor read-only) | M |
| FR-ACC-03 | Gestione di più **aziende analizzate** (entity) per tenant (es. clienti dello studio) | M |
| FR-ACC-04 | Permessi per singola entity (l'analista vede solo le aziende assegnate) | S |
| FR-ACC-05 | MFA obbligatoria per ruoli Owner/Admin | M |
| FR-ACC-06 | SSO SAML/OIDC per piani Enterprise | C |

### 5.2 Ingestione documenti
| ID | Requisito | Priorità |
|---|---|---|
| FR-ING-01 | Upload XBRL (istanza bilancio depositato, tassonomia PCI italiana); parsing deterministico | M |
| FR-ING-02 | Upload Excel con template Forge; parsing deterministico | M |
| FR-ING-03 | Upload Excel libero con **mapping assistito** (AI propone, utente conferma) | S |
| FR-ING-04 | Upload PDF bilancio (ordinario/abbreviato/micro); estrazione AI con citazione di pagina per ogni voce | M |
| FR-ING-05 | Rilevamento automatico tipo schema (ordinario 2424/2425, abbreviato 2435-bis, micro 2435-ter) | M |
| FR-ING-06 | Gestione multi-esercizio (almeno 3 anni) e comparativo dell'esercizio precedente | M |
| FR-ING-07 | Conservazione documento originale immutabile con hash SHA-256 | M |
| FR-ING-08 | Limiti: PDF ≤ 50 MB / 200 pagine; Excel ≤ 20 MB; scansione antimalware | M |

### 5.3 Validazione e riconciliazione
| ID | Requisito | Priorità |
|---|---|---|
| FR-VAL-01 | Quadratura Totale Attivo = Totale Passivo (tolleranza 0 su XBRL/Excel; ≤ €1 per arrotondamenti PDF, configurabile) | M |
| FR-VAL-02 | Coerenza utile/perdita: voce A.IX SP = voce 21 CE | M |
| FR-VAL-03 | Coerenza subtotali (somma figli = padre) per ogni nodo dello schema | M |
| FR-VAL-04 | Coerenza comparativo: anno N-1 nel bilancio N = anno N-1 depositato (se presente) con evidenza delle riclassifiche | S |
| FR-VAL-05 | Stato documento: `estratto → validato_auto → confermato_utente`; **nessuna analisi su dati non confermati** | M |
| FR-VAL-06 | Report di validazione con ogni anomalia, severità e voce coinvolta | M |
| FR-VAL-07 | Dati mancanti (es. scomposizione debiti in bilancio abbreviato) → richiesta esplicita all'utente, **mai stima silenziosa** | M |

### 5.4 Riclassificazione e indicatori
| ID | Requisito | Priorità |
|---|---|---|
| FR-FIN-01 | SP riclassificato finanziario (liquidità/esigibilità) | M |
| FR-FIN-02 | SP riclassificato funzionale (CIN, capitale investito operativo, PFN) | M |
| FR-FIN-03 | CE a valore aggiunto (VA, EBITDA/MOL, EBIT) | M |
| FR-FIN-04 | CE a margine di contribuzione (con classificazione costi fissi/variabili fornita dall'utente) | S |
| FR-FIN-05 | Indici di redditività (ROE, ROI, ROS, ROA, rotazione capitale investito) | M |
| FR-FIN-06 | Indici di liquidità (current ratio, quick ratio, DSO, DPO, DIO, ciclo di cassa) | M |
| FR-FIN-07 | Indici di solidità/solvibilità (leverage, PFN/EBITDA, PFN/PN, copertura immobilizzazioni, ICR) | M |
| FR-FIN-08 | PFN con definizioni selezionabili e dichiarate nel report | M |
| FR-FIN-09 | DSCR prospettico a 12 mesi (approccio budget di tesoreria) e storico | M |
| FR-FIN-10 | Rendiconto finanziario indiretto (OIC 10) | M |
| FR-FIN-11 | Ogni indicatore espone formula, versione, input e lineage fino al documento | M |
| FR-FIN-12 | Benchmark di settore (ATECO) | W (v2, richiede dataset licenziato) |

### 5.5 Pianificazione e simulazione
| ID | Requisito | Priorità |
|---|---|---|
| FR-PLN-01 | Forecast di cassa mensile 12–36 mesi da driver (crescita ricavi, margini, DSO/DPO/DIO, capex, piano di ammortamento debiti) | M |
| FR-PLN-02 | Budget annuale (CE, SP, cassa) coerente a tre prospetti | M |
| FR-PLN-03 | Scenari multipli (base/pessimistico/ottimistico + custom) con versioning | M |
| FR-PLN-04 | Stress test parametrici (−X% ricavi, +Y gg DSO, +Z bp tassi, perdita cliente principale) | M |
| FR-PLN-05 | Analisi di sensitività (tornado, tabella a due vie) su DSCR, cassa minima, PFN/EBITDA | M |
| FR-PLN-06 | Consuntivo vs budget (variance analysis) | S |
| FR-PLN-07 | Piano di ammortamento finanziamenti (francese, italiano, bullet, preammortamento) | M |

### 5.6 Reporting
| ID | Requisito | Priorità |
|---|---|---|
| FR-REP-01 | Report PDF di analisi di bilancio con appendice metodologica e lineage | M |
| FR-REP-02 | Export XLSX di tutti i prospetti con formule leggibili | M |
| FR-REP-03 | Commento narrativo generato da AI, **marcato come tale**, con ogni numero linkato al fatto calcolato | S |
| FR-REP-04 | White-label (logo studio) | S |
| FR-REP-05 | Report "pronto banca" (dossier per richiesta affidamento) | C |

### 5.7 Assistente AI CFO
| ID | Requisito | Priorità |
|---|---|---|
| FR-AI-01 | Chat contestuale per entity/esercizio/scenario | M |
| FR-AI-02 | Ogni numero nella risposta proviene da un tool del Financial Engine; risposta con citazioni cliccabili (fatto → voce → documento → pagina/cella) | M |
| FR-AI-03 | Se il dato non è disponibile, l'assistente lo dichiara; non stima né inventa | M |
| FR-AI-04 | L'assistente può **proporre** scenari what-if; l'esecuzione crea uno scenario separato, mai modifica dati confermati | M |
| FR-AI-05 | Distinzione esplicita fatti / ipotesi / opinioni nella risposta | M |
| FR-AI-06 | Nessuna raccomandazione su strumenti finanziari (azioni, obbligazioni, fondi) | M |
| FR-AI-07 | Registro completo dell'interazione (vedi DATABASE_SCHEMA `ai_interaction`) | M |
| FR-AI-08 | Feedback utente (corretto/errato) sulla risposta | S |

### 5.8 Financial Intelligence (M2b)
Specifica normativa: `docs/RULES_rs-1.0.0.md` (rule set `rs-1.0.0`, compatibile con `fs-1.1.0`). Pacchetto puro `forge.finance.intelligence`, sopra le analisi salvate; nessuna chiamata LLM; approvazione in `docs/M2B_PROPOSAL.md` (D-M2b-1…D-M2b-5).

| ID | Requisito | Priorità |
|---|---|---|
| FR-INT-01 | Confronto tra esercizi consecutivi della stessa entity: variazione assoluta e relativa di ogni indicatore, con verifica di comparabilità (formula set, varianti, parametri, durata del periodo, versione del bilancio precedente) e `not_computable` motivato, mai confronti silenziosi | M |
| FR-INT-02 | Trend su 3 o più esercizi consecutivi: pendenza ai minimi quadrati sull'indice dell'esercizio e numero di peggioramenti consecutivi secondo una direzione di lettura dichiarata; nessuna proiezione | M |
| FR-INT-03 | Confronto tra entity dello stesso tenant: affiancamento, differenza rispetto a un'entity di riferimento scelta dall'utente, mediana del gruppo; creazione con permesso di scrittura e lettura con permesso di lettura su **ogni** entity coinvolta (senza lettura 404, con sola lettura 403 alla creazione); elenchi senza le esecuzioni che coinvolgono entity non leggibili; nessun punteggio né graduatoria, né nell'API né nella UI | M |
| FR-INT-04 | Scomposizione delle variazioni: ROE DuPont a 3 e 5 fattori dal lineage di ROE e ROA, ROI = ROS × rotazione del CIN, ponte dell'EBITDA per voce (residuo esattamente zero), ponte volume/margine; attribuzione additiva con valore di Shapley e residuo salvato e verificato | M |
| FR-INT-05 | Regole di deterioramento e anomalia del rule set versionato `rs-1.0.0` (livello, condizioni di fatto, deterioramento, coerenza) con esiti `triggered`/`not_triggered`/`not_evaluable`, motivazioni ordinate, digest, impronta dei sorgenti e golden test indipendenti | M |
| FR-INT-06 | Policy di soglie versionate e immutabili per tenant o entity, complete per ogni regola, con provenienza obbligatoria di ogni parametro; nessuna soglia nel codice; policy illustrativa selezionabile solo esplicitamente e sempre marcata; nessuna policy di default. Policy di tenant create da owner o admin, policy di entity da chi ha scrittura sull'entity; una policy di entity è invisibile (404) a chi non legge l'entity; testi liberi del cliente validati e mostrati come tali | M |
| FR-INT-07 | Valutazioni ed esecuzioni persistite e riproducibili: ogni valutazione (anche non scattata o non valutabile) con regola e versione, parametri con provenienza, severità, template, messaggio e lineage fino a `metric_value` e alla voce del documento | M |
| FR-INT-08 | Spiegazioni deterministiche da template versionati, senza LLM, con soli valori calcolati e formattazione italiana deterministica; linguaggio di fatto, nessun giudizio di insolvenza, crisi d'impresa, rating o merito creditizio, nessuna raccomandazione (test dei termini vietati) | M |

## 6. Requisiti non funzionali

| ID | Categoria | Requisito | Target misurabile |
|---|---|---|---|
| NFR-01 | Correttezza | Indicatori deterministici identici a calcolo di riferimento | 100% su golden dataset; tolleranza 0 (Decimal) |
| NFR-02 | Accuratezza estrazione PDF | Voci correttamente estratte dopo validazione automatica, prima della conferma umana | ≥ 98% per voce (target v1), ≥ 99,5% (v1.x); misurato su eval set sintetico |
| NFR-03 | Riproducibilità | Stesso input + stessa versione formule → stesso output, bit-identico | 100% |
| NFR-04 | Isolamento | Zero accessi cross-tenant | Test automatici in CI su ogni endpoint |
| NFR-05 | Performance | Calcolo indicatori per un esercizio | p95 < 2 s |
| NFR-06 | Performance | Estrazione PDF 30 pagine | p95 < 3 min (asincrona con stato) |
| NFR-07 | Performance | Prima risposta assistente (streaming) | p95 time-to-first-token < 5 s |
| NFR-08 | Disponibilità | Uptime servizio (escluse manutenzioni annunciate) | 99,5% v1; 99,9% Enterprise |
| NFR-09 | Durabilità | RPO / RTO | RPO ≤ 15 min, RTO ≤ 4 h |
| NFR-10 | Sicurezza | Cifratura in transito e a riposo | TLS 1.2+; AES-256 a riposo |
| NFR-11 | Privacy | Residenza dati applicativi | UE |
| NFR-12 | Auditabilità | Ogni modifica a dati finanziari e ogni chiamata AI tracciata | 100%, conservazione ≥ 10 anni [I: allineamento art. 2220 c.c., da validare] |
| NFR-13 | Costi | Costo AI per tenant attivo/mese | ≤ 8% del canone (vedi BUSINESS_MODEL) |
| NFR-14 | Accessibilità | UI | WCAG 2.1 AA |
| NFR-15 | Localizzazione | Lingue e formati | IT v1, EN v1.1; formati numerici locale |
| NFR-16 | Osservabilità | Log strutturati, tracing, metriche | OpenTelemetry su tutti i servizi |
| NFR-17 | Manutenibilità | Copertura test | ≥ 95% righe sul Financial Engine; ≥ 80% globale |

## 7. Esplicitamente escluso (anti-requisiti)

- Il sistema **non** esegue pagamenti, bonifici, invii a banche o enti, email a terzi.
- Il sistema **non** fornisce raccomandazioni di investimento o giudizi di merito creditizio destinati a terzi.
- Il sistema **non** presenta come calcolato un dato stimato dall'AI.
- Il sistema **non** utilizza i dati di un tenant per addestrare modelli o per benchmark di altri tenant senza consenso contrattuale esplicito e aggregazione anonima.

## 8. Metriche di successo del prodotto (v1)

| Metrica | Target 6 mesi dal lancio beta [I] |
|---|---|
| Tempo da upload XBRL a report completo | < 5 minuti |
| Tasso di correzione manuale su estrazione PDF | < 2% delle voci |
| Risposte AI con citazione verificata | 100% di quelle contenenti numeri |
| Retention mensile design partner | ≥ 80% |
| NPS design partner | ≥ 40 |

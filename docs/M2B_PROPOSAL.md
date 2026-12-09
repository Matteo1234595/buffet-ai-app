# Proposta di avvio M2b — Financial Intelligence Engine

| Campo | Valore |
|---|---|
| Data | 2026-12-08 |
| Stato | **Approvata nell'ambito del mandato di autonomia del fondatore (2026-12-08, RIPRESA.md)** con le raccomandazioni del §10. Avvio dopo M3.5. D-M2b-5 (revisione professionale) resta un'azione del fondatore prima di qualunque uso commerciale |
| Autore | CTO / orchestrator (Claude Code), bozza dell'agente architetto |
| Riferimenti | ROADMAP §2bis M2b, PRODUCT_SPEC §5 e §7, FINANCIAL_ENGINE §1 e §9, FORMULAS_fs-1.1.0, DATABASE_SCHEMA §6, TEST_PLAN §3–4, SECURITY §10 |

> Convenzione: **[F]** fatto verificato · **[I]** ipotesi da validare · **[O]** raccomandazione.

> **Nota (2026-12-08, verifica V-14).** Dove questa proposta e `docs/RULES_rs-1.0.0.md` divergono **su dettagli tecnici** (schemi, codici, ordinamenti, formati), **prevale la specifica**, che è il documento normativo. Le decisioni del fondatore D-M2b-1…D-M2b-5, il perimetro approvato e i non obiettivi restano vincolanti: una specifica che li modificasse richiede una nuova approvazione (verifica V2-04). In particolare:
> - tolleranza `1e-20 × max(1, M)`, non `1e-20` assoluto (RULES §2.8, §10.3; qui §4 e §9.2);
> - termini vietati a inizio di parola, sulle sole forme verbali di «vendere» e «acquistare», con l'elenco esteso di RULES §14.5 (qui §7 cita i prefissi `acquist-` e `vend-`);
> - EBT o EBIT pari a zero → `not_computable` [`zero_denominator`]; negativi → `warning` [`sign_not_interpretable`] (RULES §9.2; qui §4.4);
> - colonne di `rule_policy` (DATABASE_SCHEMA §6bis, colonna `rules` con la provenienza annidata; qui §5);
> - codici di errore, schema della richiesta e autorizzazioni sulle policy (RULES §5.5, §5.6, §8, §12.1.8; qui §6);
> - nessun conteggio o punteggio nemmeno nella UI (RULES §15.2; qui §9.2).

## 1. Sintesi e decisione

Oggi Forge calcola e salva un'analisi per volta: 72 indicatori su uno snapshot confermato, con lineage fino alla cella o al concetto XBRL [F: M3.1–M3.4]. Non sa dire come cambia un'azienda da un anno all'altro, perché cambia, né come si confronta con le altre aziende dello stesso cliente. M2b aggiunge questo livello **sopra le analisi salvate**:
- confronti tra esercizi e tra aziende;
- trend;
- scomposizione delle variazioni;
- regole di deterioramento e anomalia, versionate, con soglie dichiarate dal cliente.

Ogni alert è riproducibile da dati, regola e parametri, e non contiene giudizi di insolvenza, rating o raccomandazioni.

**Costo stimato:** 0 €. Nessuna risorsa cloud, nessun servizio di terzi, nessuna chiamata LLM, nessuna nuova dipendenza.

## 2. Punto di partenza

| Prerequisito (ROADMAP: M2b dipende da M2) | Stato |
|---|---|
| Motore `fs-1.1.0` puro, Decimal, 72 ID, varianti dichiarate, golden indipendenti | ✅ [F] |
| `analysis_run` e `metric_value` immutabili, con valore esatto, varianti, motivazioni e `inputs` (lineage) | ✅ [F: migrazione 0006] |
| Snapshot confermati da Excel e XBRL con `line_item_value.source_ref` | ✅ [F: M3.4] |
| Chiusura M3 (security review, E2E) | ⏳ M3.5 |
| Revisione professionale delle definizioni | ⏳ 🔒 spesa |

[O] Avviare M2b dopo M3.5, senza attendere la chiusura formale di M2, per la stessa ragione di D-M3-1: la revisione professionale non dipende dal codice. Le regole di M2b entrano nello stesso incarico di revisione (D-M2b-5).

## 3. Perimetro

### 3.1 Incluso

I requisiti FR-INT sono **nuovi**: si aggiungono a PRODUCT_SPEC §5 (sezione "Financial Intelligence") e a `traceability.csv` nell'incremento M2b.0.

| # | Blocco | Requisiti |
|---|---|---|
| B1 | **Confronto tra esercizi** della stessa entity: valori, variazione assoluta e relativa; verifica di comparabilità (formula set, varianti, parametri, durata del periodo) | FR-INT-01, FR-FIN-11 |
| B2 | **Trend** su 3 o più esercizi: sequenza delle variazioni, pendenza ai minimi quadrati sull'indice dell'esercizio, numero di peggioramenti consecutivi | FR-INT-02 |
| B3 | **Confronto tra entity dello stesso tenant**: affiancamento, differenza rispetto a un'entity di riferimento scelta dall'utente, mediana del gruppo selezionato. Nessun punteggio, nessuna graduatoria | FR-INT-03 |
| B4 | **Scomposizione delle variazioni**: ROE DuPont a 3 e 5 fattori, ROI = ROS × rotazione del CIN, ponte dell'EBITDA per voce, ponte volume/margine | FR-INT-04 |
| B5 | **Regole di deterioramento e anomalia** `rs-1.0.0`, specificate in `docs/RULES_rs-1.0.0.md` **prima del codice** | FR-INT-05, FR-INT-08 |
| B6 | **Policy di soglie** versionate per tenant o entity, con etichetta di settore facoltativa e provenienza di ogni parametro | FR-INT-06 |
| B7 | **Alert persistiti** con lineage, parametri, severità e spiegazione da template | FR-INT-07 |
| B8 | **UI** di trend, scomposizioni, alert ("perché") e policy | Traccia design system |

Catalogo indicativo di `rs-1.0.0` (lo fissa la specifica normativa):

| Famiglia | Regole | Parametri |
|---|---|---|
| Livello | CURRENT_RATIO, EQUITY_RATIO, ICR, DSCR sotto il minimo; PFN_EBITDA sopra il massimo; CASH_RUNWAY sotto *n* mesi | soglia per regola |
| Condizioni di fatto | patrimonio netto negativo; EBITDA ≤ 0; flusso operativo negativo; utile positivo con flusso operativo negativo | nessuno (fatti contabili, non soglie) |
| Deterioramento | perdite in *k* esercizi consecutivi; peggioramento di un indicatore per *k* esercizi; variazione oltre una soglia; calo dell'EBITDA margin oltre *p* punti | *k*, soglie, direzione di lettura dichiarata per indicatore |
| Anomalie di coerenza | crediti commerciali o rimanenze che crescono più dei ricavi oltre *p* punti; DSO, DIO o DPO che variano oltre *n* giorni | *p*, *n* |

### 3.2 Escluso (e dove va)

| Escluso | Motivo | Dove |
|---|---|---|
| Benchmark di settore con dati esterni (FR-FIN-12) | Richiede un dataset licenziato | v2 |
| Indici di allerta CNDCEC con soglie settoriali, Z-Score, EM-Score, rating MCC, qualunque punteggio sintetico | Modelli di scoring o rating: anti-requisito (PRODUCT_SPEC §7); servono il parere legale M7 e la revisione professionale | Da rivalutare dopo M7 |
| Anomaly detection statistica o ML, CAGR | Solo regole esplicite; il CAGR richiede potenze frazionarie, non verificabili dal riferimento esatto in `Fraction` | — |
| Alert prospettici (DSCR forward, forecast) e consuntivo vs budget (FR-PLN-06) | Servono le proiezioni | M5 |
| Notifiche email/push, valutazione automatica alla conferma di uno snapshot | Azioni esterne; workflow fuori v1 | M7 / Automation |
| Spiegazione AI degli alert, export nei report | L'assistente userà gli alert strutturati | M6 |
| Confronti tra tenant o aggregati anonimi | Vietati senza consenso contrattuale (PRODUCT_SPEC §7) | — |

## 4. Architettura

Nuovo pacchetto **puro** `forge.finance.intelligence`, che importa solo `forge.finance.engine` (tipi, registry, contesto Decimal, `Resolver`). Stesso contratto import-linter del motore (niente platform, api, DB, I/O, orologio) e stessi controlli di purezza (`float`, moduli vietati). Il formula set `fs-1.1.0` **non cambia**: nessun file di `engine/` viene modificato e `FINGERPRINTS.json` resta invariato.

```
POST …/intelligence-runs {kind, analysis_ids, richiesta, policy}
  └─ persistence: carica analysis_run + metric_value (value_exact) + snapshot → AnalysisView (immutabile)
       └─ intelligence.evaluate(views, request, policy) -> IntelligenceResult   [pura, Decimal]
            ├─ series:    allineamento per esercizio, comparabilità
            ├─ compare:   variazioni, trend, confronto tra entity
            ├─ decompose: DuPont, ponti, attribuzione Shapley
            └─ rules:     registry rs-1.0.0, valutazione, template IT
  └─ intelligence_run + intelligence_value + rule_evaluation (immutabili) + audit
```

Scelte [O]:
1. **Nessuna aritmetica in SQL.** Il calcolo parte da `metric_value.value_exact`, mai dalla colonna `numeric(28,10)`, che resta un ausilio alle query.
2. **Rule set versionato come un formula set.** `RULE_SET = "rs-1.0.0"`; `RULE_SET_DIGEST` è lo SHA-256 del JSON canonico del registry; `intelligence/FINGERPRINTS.json` con l'impronta dei sorgenti e un test equivalente a FE-13. `rs-1.0.0` dichiara i formula set compatibili (`fs-1.1.0`); un'analisi con formula set incompatibile → 422.
3. **Comparabilità esplicita.** Ogni confronto e ogni regola è `not_computable` / `not_evaluable` con motivazione se: varianti diverse (`variant_mismatch`); analisi bloccata (`analysis_blocked`); flussi su periodi di durata diversa (`period_length_differs`); base non positiva per una variazione relativa (`non_positive_base`). Parametri diversi nel lineage (es. `param:vat_rate`) → `warning` `parameter_differs`. Le reason del motore si propagano.
4. **DuPont coerente con il ROE mostrato.** Le basi (medie di `EQUITY` e `TOTAL_ASSETS`, `param:period_days`) si leggono dal lineage di ROE e ROA della stessa analisi (in `Analysis.results` ci sono solo i valori dell'esercizio corrente). Tre fattori: NET_INCOME/REVENUE × REVENUE_ann/avg(TA) × avg(TA)/avg(E). Cinque fattori: NI/EBT × EBT/EBIT × EBIT/REVENUE × rotazione × moltiplicatore. Il prodotto deve riprodurre il ROE salvato entro 1e-20, altrimenti è un bug. EBIT o EBT ≤ 0 → `warning` `sign_not_interpretable`.
5. **Attribuzione additiva esatta, metodo dichiarato: valore di Shapley** (simmetrica, indipendente dall'ordine, ammette fattori negativi). φᵢ = Σ_{S⊆N∖{i}} |S|!(n−|S|−1)!/n! · [f(S∪{i}) − f(S)], con f che usa i valori dell'esercizio N per i fattori in S e quelli di N−1 per gli altri. Il residuo Δ − Σφᵢ si salva e deve stare entro 1e-20. Ponte volume/margine: ΔEBITDA = ΔR·(m₀+m₁)/2 + Δm·(R₀+R₁)/2. Il ponte per voce dell'EBITDA è una somma di variazioni di voci canoniche risolte con il `Resolver`: residuo **esattamente zero**.
6. **Nessuna soglia nel codice delle regole.** I valori arrivano solo dalla policy. La policy illustrativa `forge-illustrative@rs-1.0.0` è definita nella specifica, si sceglie esplicitamente (mai di default) e ogni suo parametro porta `illustrative = true`.
7. **Spiegazione da template, senza LLM.** Template italiani versionati per regola; numeri formattati in modo deterministico (half-even, formato italiano); ogni alert cita valori, esercizio, regola e versione, soglia e provenienza; nessun dato C4 nei log.

## 5. Modello dati (migrazione `0010`; `0009` è stata usata dal lease dei job alla chiusura di M3)

Tutte le tabelle: `tenant_id`, RLS abilitata e forzata (`tenant_isolation`, USING e WITH CHECK); per `forge_app` solo `SELECT, INSERT`; immutabilità con `forge_reject_record_mutation()`; test ISO-01…04 nella stessa modifica. Su `analysis_run` si aggiunge `UNIQUE (tenant_id, entity_id, id)` per le chiavi esterne composte.

| Tabella | Contenuto | Note |
|---|---|---|
| `rule_policy` | nome, versione, `rule_set`, `entity_id` NULL (policy di tenant), `sector_label` NULL (testo dichiarato dal cliente), `parameters` jsonb (per regola: attiva, severità, valori come stringhe decimali), `provenance` jsonb (per parametro: `client_policy`, `sector_reference`, `professional_judgement`; fonte ≤ 500 caratteri), `content_hash`, chi e quando | `UNIQUE (tenant_id, name, version)`; una modifica crea una nuova versione |
| `intelligence_run` | `kind` ∈ {trend, entity_comparison, decomposition, alert_evaluation}, richiesta canonica e hash, `rule_set`, digest, impronta dei sorgenti, `formula_set`, policy (id o chiave illustrativa) e hash, `results_hash`, chi e quando | riproducibilità |
| `intelligence_run_input` | `ordinal`, `analysis_id`, `entity_id`, ruolo (esercizio o entity del gruppo) | FK `(tenant_id, entity_id, analysis_id)` → `analysis_run` |
| `intelligence_value` | `result_id` (es. `DELTA_REL:ROE`, `DUPONT5.TAX_BURDEN`, `SHAPLEY.DUPONT3.EM`, `BRIDGE:CE.B.7`, `RESIDUAL`), entity, esercizio, stato, `value_exact`, `value` numeric(28,10), unità, `reasons`, `inputs` (lineage verso `(analysis_id, metric_id)`) | come `metric_value` |
| `rule_evaluation` | `rule_id`, `rule_version`, entity, esercizio, esito ∈ {triggered, not_triggered, not_evaluable}, severità (solo se triggered), `inputs` con `analysis_id`, `metric_id`, periodo e valore esatto, `parameters` con valore, unità e provenienza, `reasons`, `template_id`, `message_it` | si registrano **tutte** le valutazioni, non solo gli alert |

Percorso del lineage: `rule_evaluation.inputs` → `metric_value` → `metric_value.inputs` → `line_item_value.source_ref`, fino alla cella o al concetto.

## 6. API (v1, RFC 9457)

| Metodo e percorso | Accesso | Note |
|---|---|---|
| `POST /api/v1/intelligence-runs` | scrittura su **ogni** entity coinvolta | `kind`, `analysis_ids` (massimo 10 esercizi o 20 entity), opzioni; `alert_evaluation` richiede `policy` esplicita (422 se assente); 422 per `formula_set_mismatch`, esercizi duplicati o non consecutivi dove richiesto |
| `GET /api/v1/intelligence-runs/{id}` | lettura su **ogni** entity dell'esecuzione | valori, scomposizioni, valutazioni, lineage |
| `GET /api/v1/entities/{id}/intelligence-runs` | lettura | elenco paginato |
| `POST /api/v1/rule-policies` · `POST …/{id}/versions` | owner/admin per le policy di tenant; scrittura sull'entity per le policy di entity | provenienza obbligatoria per ogni parametro |
| `GET /api/v1/rule-policies[/{id}]` · `GET /api/v1/rule-sets/rs-1.0.0` | lettura | registry con motivazioni e policy illustrativa |

Eventi di audit `rule_policy.create` e `intelligence.run` con id e hash, mai valori. Risorsa invisibile → 404 (ADR-013).

## 7. Sicurezza (PR sensibile: review §10 obbligatoria)

| Minaccia | Controllo |
|---|---|
| Confronto tra tenant | RLS su ogni tabella; FK composte con `tenant_id`; ISO-03/04/05 estesi |
| Analista che vede un'entity non assegnata tramite un confronto | lettura solo con accesso a **tutte** le entity di `intelligence_run_input`, altrimenti 404; ISO-09 esteso |
| Alterazione di alert o policy | righe immutabili; `content_hash` e `results_hash`; stesso rischio residuo di TD-09 |
| Output letto come giudizio | template revisionati; test dei termini vietati (insolvenza, crisi d'impresa, default, rating, merito creditizio, fallimento, raccomand-, acquist-, vend-) su template e registry; nessun punteggio aggregato |
| Abuso computazionale | limiti sul numero di analisi per esecuzione; quote in TD-04 |

## 8. Dipendenze

[O] **Nessuna nuova dipendenza.** Bastano `decimal` e il motore; il riferimento golden usa `fractions` della libreria standard.

## 9. Piano di lavoro, test ed exit criteria

### 9.1 Incrementi (ciascuno con CI verde, documentazione e commit propri)

| # | Incremento | Durata [I] |
|---|---|---|
| M2b.0 | `docs/RULES_rs-1.0.0.md` normativo (comparabilità, trend, scomposizioni, Shapley, regole, parametri, template, codici di esito), FR-INT in PRODUCT_SPEC, DATABASE_SCHEMA, TEST_PLAN; review della specifica da un agente distinto | 2–3 giorni |
| M2b.1 | Pacchetto puro: `AnalysisView`, comparabilità, confronti, trend, scomposizioni; contratto import-linter, purezza, impronta; test unitari e property-based (additività, simmetria, determinismo) | 4–5 giorni |
| M2b.2 | Registry `rs-1.0.0`, valutazione delle regole, policy illustrativa, template; test dei termini vietati e di monotonia rispetto alle soglie | 3–4 giorni |
| M2b.3 | Golden GI-01…GI-08 (serie di 3–4 esercizi per entity sintetiche `FORGE-TEST-`, più un gruppo di confronto); riferimento indipendente in `Fraction` scritto **solo dalla specifica** da un agente che non legge il pacchetto; `generate_expected --check` | 3–4 giorni, in parallelo a M2b.1–2 |
| M2b.4 | Migrazione 0010, persistenza, API, audit, isolamento, parità attraverso API e DB, riproducibilità; security review indipendente | 4–5 giorni |
| M2b.5 | UI (trend, scomposizioni, alert con "perché" e lineage, editor di policy con provenienza), E2E, chiusura | 3–5 giorni |

Totale stimato **3–4 settimane**.

### 9.2 Exit criteria (ROADMAP M2b, resi verificabili)

- [ ] `RULES_rs-1.0.0.md` committato prima del codice; ogni regola ha motivazione, input, parametri con dominio, condizioni di `not_evaluable` e template.
- [ ] Golden: su GI-01…GI-08, per ogni regola × entity × esercizio, stesso esito e stesse reason del riferimento; valori e scomposizioni con scarto ≤ 1e-9.
- [ ] Riproducibilità: rieseguire un'esecuzione salvata (stesse analisi, stessa versione di policy) dà lo stesso `results_hash`; una nuova versione della policy non altera le esecuzioni precedenti.
- [ ] Ogni valutazione salvata ha regola e versione, digest, parametri con provenienza, severità e template; il lineage di ogni input raggiunge un `metric_value` esistente e da lì `line_item_value` (test sul 100% delle valutazioni golden).
- [ ] Nessuna soglia universale: nessun valore di soglia nei sorgenti delle regole (test AST); valutazione senza policy → 422; alert da policy illustrativa marcati.
- [x] Additività: residuo Shapley ≤ 1e-20 (property-based); ponte per voce con residuo zero esatto. (M2b.1, `tests/finance/intelligence/test_properties.py`)
- [ ] Nessun giudizio di insolvenza, rating o raccomandazione: test dei termini vietati verde; nessun punteggio, conteggio per severità né graduatoria nell'API e nella UI (M2b.5; RULES §15.2).
- [ ] Isolamento verde per ogni nuova tabella; ISO-05 e ISO-09 sulle nuove route; confronto tra entity negato senza accesso a tutte.
- [x] Copertura ≥ 95% sul pacchetto; nessun `float`; test dell'impronta verde. (M2b.1: copertura 100% di righe e rami; test di purezza ad allowlist; `FINGERPRINTS.json`)
- [ ] E2E: analisi di 3 esercizi → trend → policy → alert → "perché" → lineage fino alla cella.
- [ ] Security review indipendente con checklist §10.

## 10. Decisioni

| ID | Decisione | Esito (mandato del 2026-12-08) |
|---|---|---|
| D-M2b-1 | Avvio di M2b dopo M3.5, senza chiudere formalmente M2 | Sì |
| D-M2b-2 | Distribuire una policy **illustrativa**: valori scelti per test e dimostrazione, dichiarati non provenienti da norme o studi, selezionabili solo esplicitamente e sempre marcati | Sì |
| D-M2b-3 | Includere la UI (M2b.5) | Sì |
| D-M2b-4 | Scelte tecniche: rule set separato con `fs-1.1.0` invariato; fattori DuPont definiti in `rs` e non come nuovi indicatori; attribuzione Shapley; nuove tabelle del §5 | Presa d'atto (reversibile) |
| D-M2b-5 | Regole e testi degli alert inclusi nel perimetro della revisione professionale già pendente; nessun uso commerciale prima | Sì; l'incarico resta un'azione del fondatore (spesa) |

## 11. Rischi

| Rischio | Livello | Mitigazione |
|---|---|---|
| Alert letto come segnale di crisi o insolvenza (CCII, adeguati assetti) | Alto | Linguaggio di fatto, termini vietati testati, nessun punteggio, parere legale M7, revisione professionale |
| Soglie illustrative prese per norme | Medio | Selezione esplicita, provenienza in ogni alert, avviso in UI |
| Basi DuPont legate alla forma di `metric_value.inputs` | Medio | Contratto nella specifica, test di contratto; un nuovo formula set richiede una dichiarazione di compatibilità in `rs` |
| Arrotondamenti Decimal nell'attribuzione | Basso | Residuo salvato e verificato; riferimento esatto |
| Confronti non omogenei (varianti, parametri, esercizi brevi) | Medio | Esiti `not_computable` / `warning` con reason, mai confronti silenziosi |
| Perimetro che si allarga (benchmark, notifiche, scoring) | Medio | Esclusioni del §3.2; ogni aggiunta richiede una nuova approvazione |

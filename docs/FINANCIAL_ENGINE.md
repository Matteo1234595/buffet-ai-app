# FINANCIAL_ENGINE — Forge AI CFO

| Versione | 0.2 (M2 in corso) | Data | 2026-12-05 |
|---|---|---|---|
| Formula set iniziale | `fs-1.0.0` — specifica normativa in [`FORMULAS_fs-1.1.0.md`](FORMULAS_fs-1.1.0.md) | Owner | Financial Engine module |

Convenzione: **[F]** fatto · **[I]** ipotesi · **[O]** opinione. Tutte le definizioni vanno validate da un revisore/dottore commercialista prima del rilascio commerciale (vedi §10).

**Gerarchia dei documenti.** Questo documento descrive principi, metodologie e motivazioni. Le formule esatte, le condizioni di `not_computable`, le varianti e gli ID degli indicatori di fs-1.0.0 sono in `FORMULAS_fs-1.1.0.md`, che prevale in caso di differenza. Il codice (`backend/src/forge/finance/engine/`) implementa quella specifica; un'implementazione di riferimento indipendente la verifica sui golden dataset (TEST_PLAN §3).

**Metodologie e convenzioni (sintesi).**
- Segni: le voci sono memorizzate come esposte negli schemi civilistici (costi positivi); l'aritmetica è nei pesi del piano canonico (`chart.py`). PFN positiva = indebitamento netto.
- Riclassificazioni: SP finanziario (liquidità/esigibilità), SP funzionale (CIN = PN + PFN, identità verificata a ogni calcolo), CE a valore aggiunto. Il CE a costo del venduto **non** è ricostruibile dallo schema civilistico per natura (servono i costi per destinazione dalla contabilità analitica): rinviato all'ingestione di dati gestionali, dichiarato come non disponibile.
- Rendiconto finanziario: ricostruzione indiretta da due SP e un CE con quadratura di cassa obbligatoria (FORMULAS §7); se il bilancio depositato contiene il rendiconto, quello prevale (M3).
- **OIC vs IFRS**: fs-1.1.0 copre bilanci OIC/codice civile. Per gli IFRS (IAS 1, IFRS 16) serve una mappatura dedicata: leasing già in bilancio, schemi non vincolati, OCI. Fuori perimetro fino a una decisione esplicita.
- Indicatori di valore (WACC, EVA, FCFF, FCFE): il motore non stima il costo del capitale; usa parametri dichiarati dall'utente, riportati in ogni risultato.

---

## 1. Principi non negoziabili

1. **Deterministico e puro.** Il motore è un insieme di funzioni pure: stessi input + stessa versione formule → stesso output. Nessun I/O, nessuna rete, nessuna AI, nessun orologio di sistema.
2. **Aritmetica decimale.** `decimal.Decimal` con contesto esplicito (precisione 28, arrotondamento `ROUND_HALF_EVEN` per calcoli intermedi; presentazione a 2 decimali per importi). `float` vietato nel modulo (verificato con lint/test).
3. **Nessun dato inventato.** Se un input manca, l'indicatore restituisce `status = not_computable` con motivazione; non si usano stime silenziose né valori di default non dichiarati.
4. **Definizioni dichiarate e varianti esplicite.** Dove la prassi non è univoca (PFN, EBITDA, DSCR) il motore implementa varianti nominate; il report dichiara quella utilizzata.
5. **Versioning.** Ogni formula appartiene a un `formula_set` semver. Modifica che cambia un risultato = nuova versione minor/major + changelog + golden test aggiornati con motivazione.
6. **Lineage completo.** Ogni valore calcolato registra i fatti da cui deriva fino alla voce del documento sorgente (pagina/cella/concetto XBRL).
7. **Divisione per zero e segni.** Gestione esplicita: denominatore zero o negativo dove economicamente privo di senso → `not_computable` o `warning` con motivazione (es. ROE con patrimonio netto negativo).

## 2. Modello contabile canonico

Base: schemi del codice civile — Stato patrimoniale art. 2424, Conto economico art. 2425, bilancio abbreviato art. 2435-bis, micro-imprese art. 2435-ter [F]. Il piano canonico (`canonical_account`) replica la struttura gerarchica con codici stabili:

```
SP.A        Crediti verso soci per versamenti ancora dovuti
SP.B        Immobilizzazioni
SP.B.I      Immateriali        (B.I.1 … B.I.7)
SP.B.II     Materiali          (B.II.1 … B.II.5)
SP.B.III    Finanziarie        (B.III.1 … B.III.4)
SP.C        Attivo circolante
SP.C.I      Rimanenze
SP.C.II     Crediti            (con separazione entro/oltre 12 mesi)
SP.C.III    Attività finanziarie che non costituiscono immobilizzazioni
SP.C.IV     Disponibilità liquide
SP.D        Ratei e risconti attivi
SP.P.A      Patrimonio netto   (A.I … A.X)
SP.P.B      Fondi per rischi e oneri
SP.P.C      TFR
SP.P.D      Debiti             (D.1 obbligazioni … D.14 altri; entro/oltre 12 mesi)
SP.P.E      Ratei e risconti passivi
CE.A        Valore della produzione (A.1 … A.5)
CE.B        Costi della produzione  (B.6 … B.14)
CE.C        Proventi e oneri finanziari
CE.D        Rettifiche di valore di attività e passività finanziarie
CE.20/21    Imposte / Utile (perdita) dell'esercizio
```

**Criticità strutturale da gestire [F/O].** Nel bilancio **abbreviato** lo stato patrimoniale può esporre i debiti in forma aggregata (senza la ripartizione per natura D.1–D.14), con la sola separazione degli importi esigibili oltre l'esercizio. Di conseguenza **PFN e DSCR non sono calcolabili dal solo schema abbreviato**: servono la nota integrativa o un input dell'utente (es. debiti verso banche, finanziamenti soci). Il motore marca questi casi come `not_computable` e il prodotto chiede il dato mancante (FR-VAL-07). Lo stesso vale per voci CE aggregabili negli schemi semplificati.

## 3. Validazioni contabili (pre-calcolo)

| Codice | Controllo | Tolleranza | Esito se fallisce |
|---|---|---|---|
| V-01 | Totale attivo = Totale passivo | 0 (XBRL/Excel); ≤ €1 (PDF, arrotondamenti all'unità) | Blocco |
| V-02 | Somma figli = nodo padre, per ogni nodo | come V-01 | Blocco con indicazione voce |
| V-03 | Utile SP (A.IX) = Utile CE (21) | 0 | Blocco |
| V-04 | Valore produzione − Costi produzione = Differenza A−B dichiarata | come V-01 | Blocco |
| V-05 | Segni coerenti con natura (es. fondi ammortamento non negativi) | — | Warning |
| V-06 | Comparativo N-1 coerente con bilancio N-1 confermato | 0 | Warning con evidenza riclassifiche |
| V-07 | Esercizio di durata ≠ 12 mesi | — | Warning; indici annualizzati marcati |
| V-08 | Valori anomali (es. DSO > 365 gg, rimanenze negative) | — | Warning |

## 4. Riclassificazioni

### 4.1 Stato patrimoniale — criterio finanziario (liquidità/esigibilità)

| Aggregato | Composizione (codici canonici) |
|---|---|
| Liquidità immediate | C.IV |
| Liquidità differite | C.II entro 12m + C.III + D (ratei e risconti attivi a breve [I: per convenzione]) |
| Disponibilità | C.I |
| **Attivo corrente** | somma dei tre precedenti |
| Immobilizzazioni nette | B.I + B.II + B.III + C.II oltre 12m + A (crediti verso soci) [variante dichiarata] |
| Passività correnti | D entro 12m + E (ratei e risconti passivi) + quota fondi a breve [se disponibile] |
| Passività consolidate | D oltre 12m + B (fondi) + C (TFR) |
| Patrimonio netto | P.A (al netto di crediti verso soci per versamenti dovuti, variante dichiarata) |

### 4.2 Stato patrimoniale — criterio funzionale (pertinenza gestionale)

```
Capitale circolante netto operativo (CCNO) =
    Crediti commerciali (C.II.1 + C.II.2–4 commerciali) + Rimanenze (C.I) + Altri crediti operativi
  − Debiti verso fornitori (D.7) − Acconti (D.6) − Debiti tributari/previdenziali operativi (D.12, D.13)
  − Altri debiti operativi (D.14) ± Ratei e risconti operativi
Capitale investito netto operativo (CIN) = Immobilizzazioni operative + CCNO − Fondi operativi − TFR
Fonti: Patrimonio netto + PFN  (quadratura obbligatoria: CIN = PN + PFN)
```

La classificazione "operativo/finanziario" di alcune voci (es. crediti/debiti verso controllate, D.14) è una **scelta di policy** parametrica e dichiarata.

### 4.3 Conto economico a valore aggiunto

```
Ricavi delle vendite e prestazioni (A.1)
+ Variazione rimanenze prodotti (A.2) + Variazione lavori in corso (A.3) + Incrementi immobilizzazioni (A.4)
= Valore della produzione operativa
− Materie prime (B.6) ± Variazione rimanenze materie (B.11) − Servizi (B.7) − Godimento beni di terzi (B.8)
− Oneri diversi di gestione (B.14) + Altri ricavi e proventi (A.5)    [variante: A.5 e B.14 inclusi/esclusi]
= VALORE AGGIUNTO
− Costo del personale (B.9)
= EBITDA (MOL)
− Ammortamenti e svalutazioni (B.10) − Accantonamenti (B.12, B.13)
= EBIT (Reddito operativo caratteristico)
± Gestione finanziaria (C) ± Rettifiche (D)
= Risultato ante imposte
− Imposte (20)
= Utile (perdita) netto (21)
```

Nota [F]: con il D.Lgs. 139/2015 l'area straordinaria (ex sezione E) è stata eliminata dallo schema di CE; eventuali componenti non ricorrenti vanno identificati dalla nota integrativa o da input utente per l'**EBITDA adjusted**.

### 4.4 Conto economico a margine di contribuzione
Richiede la classificazione dei costi in fissi/variabili, non desumibile dal bilancio civilistico: input esplicito dell'utente per voce o percentuale. Senza input → `not_computable`.

## 5. Indicatori — definizioni `fs-1.1.0` (sintesi; la fonte normativa è `docs/FORMULAS_fs-1.1.0.md`)

> Elenco storico della v0.1. L'elenco completo e normativo (incluse le estensioni del mandato 2026-12-05: ROIC, NOPAT, margini, cash ratio, cash runway, D/A, WACC, EVA, FCFF, FCFE, spread ROIC–WACC, produttività) è in `FORMULAS_fs-1.1.0.md` §8. In particolare PFN_PN è stato rinominato `PFN_EQUITY`.

Notazione: medie = (valore inizio + valore fine)/2 quando sono disponibili due esercizi, altrimenti valore di fine esercizio (variante dichiarata). Giorni anno = 365.

### 5.1 Redditività
| Codice | Formula | Note |
|---|---|---|
| ROE | Utile netto / PN medio | `not_computable` se PN ≤ 0 |
| ROI | EBIT / CIN medio | Variante: capitale investito totale |
| ROS | EBIT / Ricavi (A.1) | |
| ROA | EBIT / Totale attivo medio | |
| ASSET_TURNOVER | Ricavi / CIN medio | |
| EBITDA_MARGIN | EBITDA / Ricavi | |

### 5.2 Liquidità e capitale circolante
| Codice | Formula |
|---|---|
| CURRENT_RATIO | Attivo corrente / Passività correnti |
| QUICK_RATIO | (Liquidità immediate + differite) / Passività correnti |
| DSO | Crediti commerciali / (Ricavi × (1 + aliquota IVA media)) × 365 — **l'aliquota IVA è parametro dichiarato** (i crediti includono IVA, i ricavi no) |
| DPO | Debiti verso fornitori / ((B.6 + B.7 + B.8) × (1 + IVA)) × 365 |
| DIO | Rimanenze / (B.6 ± B.11) × 365 [variante su costo del venduto se disponibile] |
| CASH_CONVERSION_CYCLE | DSO + DIO − DPO |

### 5.3 Solidità e solvibilità
| Codice | Formula |
|---|---|
| LEVERAGE | Totale attivo / PN |
| DEBT_EQUITY | Debiti finanziari / PN |
| PFN_EBITDA | PFN / EBITDA (`warning` se EBITDA ≤ 0) |
| PFN_PN | PFN / PN |
| ICR | EBIT / Oneri finanziari (C.17) |
| EBITDA_INTEREST_COVER | EBITDA / Oneri finanziari |
| FIXED_ASSET_COVERAGE | (PN + Passività consolidate) / Immobilizzazioni nette |
| EQUITY_RATIO | PN / Totale attivo |

### 5.4 Posizione Finanziaria Netta — varianti

```
PFN = Debiti finanziari − Liquidità − Attività finanziarie correnti prontamente liquidabili
```

| Variante | Debiti finanziari inclusi | Note |
|---|---|---|
| `pfn_bank_practice` (default) | D.1 obbligazioni, D.2 convertibili, D.4 debiti verso banche, D.5 altri finanziatori | Finanziamenti soci (D.3) esclusi |
| `pfn_incl_shareholder_loans` | Default + D.3 finanziamenti soci | Utile quando i soci sono creditori "veri" |
| `pfn_incl_leases` | Default + debito residuo leasing (da nota integrativa, input) | I leasing in bilancio OIC sono contabilizzati con metodo patrimoniale; il debito residuo è in nota integrativa |
| `pfn_incl_intragroup` | Default + debiti finanziari verso controllate/collegate/controllanti (D.9–D.11 per quota finanziaria) | Classificazione da input |

Sottrazioni: C.IV disponibilità liquide; C.III attività finanziarie non immobilizzate **solo se** marcate come prontamente liquidabili (input/policy). PFN positiva = indebitamento netto (convenzione bancaria italiana, dichiarata nel report).

### 5.5 EBITDA — varianti
| Variante | Definizione |
|---|---|
| `ebitda_reported` (default) | Differenza A−B + B.10 + B.12 + B.13 |
| `ebitda_core` | Default − A.5 (altri ricavi) + B.14 (oneri diversi) quando contengono componenti non caratteristici (input) |
| `ebitda_adjusted` | Default ± componenti non ricorrenti identificati dall'utente, ciascuno con nota e lineage |

### 5.6 DSCR (Debt Service Coverage Ratio)

Definizione generale:

```
DSCR(periodo) = Flussi di cassa disponibili per il servizio del debito / Servizio del debito
Servizio del debito = quote capitale in scadenza + interessi nel periodo
```

| Variante | Numeratore | Uso |
|---|---|---|
| `dscr_forward_12m_budget` (default per adeguati assetti) | Flusso di cassa operativo prospettico 12 mesi da budget di tesoreria (incassi − pagamenti operativi − imposte − capex non differibili), disponibilità liquide iniziali come variante dichiarata | Allineato all'approccio prospettico raccomandato dal CNDCEC per la verifica della sostenibilità dei debiti [I: verificare il documento CNDCEC vigente] |
| `dscr_historical` | Flusso di cassa operativo storico (dal rendiconto indiretto) − capex | Analisi storica |
| `dscr_bank_simplified` | EBITDA − imposte − Δ CCNO − capex di mantenimento | Prassi bancaria semplificata |

Input obbligatori: piano di ammortamento dei finanziamenti (`debt_instrument`); senza di esso il DSCR è `not_computable` (il bilancio non riporta le quote capitale in scadenza per singolo finanziamento). Soglia di lettura: DSCR < 1 indica flussi insufficienti al servizio del debito nel periodo; il prodotto **non** formula giudizi di insolvenza.

## 6. Rendiconto finanziario (metodo indiretto, OIC 10)

```
Utile (perdita) d'esercizio
+ Imposte, interessi, (dividendi), plus/minusvalenze           → Utile ante imposte, interessi …
+ Rettifiche non monetarie: accantonamenti, ammortamenti, svalutazioni
± Variazioni del capitale circolante netto (rimanenze, crediti, debiti fornitori, ratei/risconti, altro)
− Interessi pagati, imposte pagate, utilizzo fondi
= A) Flusso finanziario dell'attività operativa
B) Flusso dell'attività di investimento (immobilizzazioni: investimenti/disinvestimenti)
C) Flusso dell'attività di finanziamento (mezzi di terzi, mezzi propri)
Δ Disponibilità liquide = A + B + C   → quadratura con C.IV(N) − C.IV(N-1)   [Blocco se non quadra]
```

Da due SP e un CE il rendiconto è **ricostruibile solo per approssimazione** (es. investimenti lordi vs ammortamenti, alienazioni): le ipotesi di ricostruzione sono dichiarate e la quadratura di cassa è obbligatoria. Se il bilancio include il rendiconto (obbligatorio per il bilancio ordinario), si privilegia quello depositato e si confronta con la ricostruzione.

## 7. Forecast, budget, scenari

### 7.1 Modello driver-based a tre prospetti
Proiezione mensile (12–36 mesi) con integrità a tre prospetti: CE → SP → cassa, con quadratura SP a ogni periodo (vincolo bloccante).

| Driver | Esempi |
|---|---|
| Ricavi | Crescita % annua, stagionalità mensile (12 pesi che sommano a 1) |
| Costi | % sui ricavi (variabili), importi fissi indicizzati |
| Personale | Organico × costo medio, mensilità aggiuntive (13ª/14ª) |
| Capitale circolante | DSO, DPO, DIO target |
| Investimenti | Capex per mese, vita utile → ammortamenti |
| Debito | Piani di ammortamento, nuove linee, tassi (fisso o Euribor + spread) |
| Fiscale | Aliquote IRES/IRAP parametriche [I: semplificazione — base imponibile ≈ risultato ante imposte con rettifiche dichiarate], calendario acconti/saldi |
| IVA | Aliquota media, periodicità liquidazione |

### 7.2 Stress test (deterministici, parametrici)
| Codice | Shock |
|---|---|
| ST-01 | Ricavi −10/−20/−30% |
| ST-02 | DSO +30/+60 giorni |
| ST-03 | Tassi +100/+200/+300 bp sul debito variabile |
| ST-04 | Perdita del primo cliente (quota % ricavi da input) |
| ST-05 | Aumento costo materie prime +X% |
| ST-06 | Combinato (definito dall'utente) |

Output: cassa minima e mese in cui si verifica, DSCR 12 mesi, PFN/EBITDA, eventuale fabbisogno finanziario.

### 7.3 Analisi di sensitività
- **Tornado**: variazione dell'output (DSCR, cassa minima) per ±Δ di ciascun driver, a parità degli altri.
- **Tabella a due vie**: es. crescita ricavi × DSO.
- **Break-even**: valore del driver che porta DSCR = 1 o cassa minima = 0 (ricerca per bisezione deterministica con tolleranza dichiarata).

I numeri dei forecast sono **proiezioni basate su ipotesi**, sempre presentati con l'elenco delle ipotesi e mai come fatti.

## 8. Lineage

```
metric_value(DSCR_12M, scenario S, run R)
 ├── projection_value(operating_cash_flow, 2027-01 … 2027-12)
 │    └── assumption(DSO = 75, fonte: utente U, 2026-12-04)
 │    └── line_item_value(CE.A.1, FY2025) ── extracted_item ── source_ref{pdf p.4}
 └── debt_schedule_row(…)
```

API: `GET /metrics/{fact_id}/lineage` restituisce il grafo; il report PDF include un'appendice con la tracciabilità degli indicatori principali.

## 9. Ruolo dell'AI rispetto al motore

| Attività | AI | Motore |
|---|---|---|
| Lettura PDF e proposta valori per voce | ✔ (con citazione pagina) | — |
| Verifica quadrature | — | ✔ |
| Mapping colonne Excel libero | ✔ propone | — (utente conferma) |
| Calcolo di qualsiasi indicatore/proiezione | ✘ | ✔ |
| Spiegazione di un indicatore, confronto tra anni | ✔ usando fatti del motore | ✔ fornisce i fatti |
| Proposta di scenario what-if | ✔ propone parametri | ✔ calcola |
| Giudizio sulla "salute" dell'azienda | ✔ come opinione marcata, con fatti citati | — |

## 10. Validazione professionale e governance delle formule

- Revisione delle definizioni `fs-1.1.0` da parte di un dottore commercialista/revisore legale **esterno** prima del rilascio beta (costo in BUSINESS_MODEL §5).
- Golden dataset sintetici costruiti a mano con risultati attesi calcolati indipendentemente (foglio di calcolo di riferimento revisionato), vedi TEST_PLAN §3.
- Ogni modifica a una formula: PR dedicata, changelog, aggiornamento golden test motivato, approvazione del fondatore.

## 11. Financial Intelligence Engine (`rs-1.0.0`, M2b)

La fonte normativa è [`RULES_rs-1.0.0.md`](RULES_rs-1.0.0.md) (v1.3), che prevale su questa sintesi. Il pacchetto `backend/src/forge/finance/intelligence/` (incremento M2b.1) lavora **solo sopra analisi già salvate** di `fs-1.1.0`: non legge prospetti e non ricalcola indicatori del motore.

**Purezza.** Stesse regole del motore: solo `Decimal` nel contesto del motore (precisione 28, `ROUND_HALF_EVEN`), nessun `float`, nessun I/O, rete, DB od orologio. Due contratti import-linter in `backend/pyproject.toml` ("Financial intelligence is pure…" e "…reads the engine only through its public types"): il pacchetto importa dal motore solo `model`, `registry` e `_decimal`. Il test di purezza (`tests/finance/unit/test_purity.py`) copre entrambi i pacchetti con un **elenco ammesso** di import (stdlib pura, il pacchetto stesso e, per l'intelligence, i tre moduli pubblici del motore) e vieta `float`, `open`, `print`, `input`, `eval`, `exec`, `compile`, `__import__`, `getcontext`/`setcontext` e gli attributi `now`, `today`, `utcnow`, `fromtimestamp`.

**Moduli.**

| Modulo | Contenuto (sezione RULES) |
|---|---|
| `view.py` | `AnalysisView` immutabile da un `Analysis` in memoria o dalle righe di `metric_value` (`value_exact` letto con `Decimal(testo)`); compatibilità del formula set con digest registrato (§3.1, §3.3) |
| `lineage.py` | Contratto del lineage: basi medie di ROE/ROA, voci del ponte dell'EBITDA (§3.4); violazione → `InvariantViolation` |
| `reasons.py` | Codici, messaggi, `ref` canonici, filtro di precedenza, regola unica di ordinamento e deduplicazione (§4.3–§4.7) |
| `comparability.py`, `tables.py` | Classi `flow`/`stock`/`normalized`, durata equivalente, varianti, chiusura transitiva dei parametri di metodo, versione del precedente, direzioni di lettura (§5.2–§5.4, §11) |
| `request.py`, `errors.py` | Schema canonico della richiesta, `request_hash`, serie e gruppi, codici di errore tipizzati con lo stato RFC 9457 dichiarato (§5.1, §5.5, §5.6) |
| `deltas.py`, `trend.py`, `comparison.py` | Variazioni (§6), pendenza OLS e peggioramenti consecutivi (§7), confronto tra entity senza punteggi né graduatorie (§8) |
| `decomposition.py`, `shapley.py` | DuPont 3 e 5 fattori, ROI, ponte per voce con residuo esattamente zero, ponte volume/margine, attribuzione di Shapley con residuo verificato (§9–§10) |
| `output.py`, `run.py`, `registry.py` | Schema di `intelligence_value`, ordine canonico e `results_hash` (§15.1, §16.6); punto d'ingresso `execute`; `RULE_SET_DIGEST` (§16.1) |

**Impronta.** `FINGERPRINTS.json` del pacchetto contiene lo SHA-256 dei sorgenti e `RULE_SET_DIGEST`, verificati da `tests/finance/intelligence/test_fingerprint.py` con lo stesso algoritmo di FE-13. In M2b.1 il digest copre le parti del registry già implementate (codici e messaggi, formato dei `ref`, classi, direzioni, `METHOD_PARAMS`, input dichiarati, formula set compatibili, tolleranza, famiglie di risultati); M2b.2 aggiunge regole, template, nomi, policy illustrativa, formattazione e termini vietati, e quindi cambia il digest (`rs-1.0.0` non è ancora rilasciato).

**Validazione della richiesta** (review M2b.1, P-01, P-03). `parse_request` accetta un corpo JSON di qualunque tipo e non solleva mai eccezioni non gestite: un corpo che non è un oggetto, o senza `kind` testuale, dà 422 `unknown_kind`. Gli identificativi (`analysis_ids`, `reference_entity_id`, `policy.key`) sono non vuoti, lunghi al massimo 128 code point e senza caratteri di controllo, di formato o bidirezionali (categorie Unicode C*, U+2028, U+2029), come i testi liberi di RULES §12.2; `policy.id` è un UUID e `policy.version` un intero in 1…2³¹−1. Le liste sono limitate prima di esaminarne gli elementi (10 o 20 analisi, 72 indicatori, 5 scomposizioni) e i loro elementi devono essere stringhe, quindi strutture annidate sono rifiutate. Gli errori di forma sono sempre 422; il 404 resta per le risorse ben formate ma inesistenti o invisibili. `AnalysisView` rifiuta un'analisi bloccata con risultati diversi da `not_computable` (P-04).

**Letture della specifica.** L'unico elenco normativo è RULES §21 (C-01…C-13); le letture non scritte lì non sono normative e vanno aggiunte a §21 prima del codice (review M2b.1, P-02).

**Non ancora disponibile.** `alert_evaluation` (regole, policy, template, termini vietati: M2b.2) è validata come richiesta ma non eseguita (`NotImplementedError` dichiarato); golden GI-01…GI-08 (M2b.3); persistenza, API e audit (M2b.4); UI (M2b.5).

**Limiti noti (review `M2b1-package-fixes`).**
- `_exact` usa `Decimal(text)`, che accetta anche `_` e spazi: non cambiano il valore, e `value_exact` è scritto dal motore con `format(value, "f")`.
- La coerenza tra la chiave di `lookup` e `view.analysis_id` va verificata nel loader di M2b.4, insieme alla presenza di tutti i 72 indicatori.

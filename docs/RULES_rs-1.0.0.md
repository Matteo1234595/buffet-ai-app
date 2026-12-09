# RULES rs-1.0.0 — Specifica normativa del Financial Intelligence Engine

| Versione spec | 1.3 | Data | 2026-12-09 |
|---|---|---|---|
| Rule set | `rs-1.0.0` | Stato | Normativa per M2b; review indipendente `docs/security-reviews/M2b0-rules-spec-review-2026-12-08.md` (§19) e verifica `docs/security-reviews/M2b0-rules-spec-recheck-2026-12-08.md` (§20) recepite; **non validata** da un professionista abilitato (D-M2b-5) |
| Formula set compatibili | `fs-1.1.0` | Pacchetto | `backend/src/forge/finance/intelligence/` (da scrivere **dopo** questo documento) |

**Storia.** Versione 1.0 (bozza M2b.0, 2026-12-08), mai implementata. La versione 1.1 recepisce la review indipendente R-01…R-30 e le raccomandazioni sulle ambiguità AR-01…AR-19. La versione 1.2 recepisce la verifica indipendente della 1.1 (V-01…V-18). La versione 1.3 chiarisce i punti emersi dal confronto tra il pacchetto (M2b.1) e il riferimento indipendente dei golden (M2b.3), §21. Il rule set resta `rs-1.0.0`, perché non è mai stato rilasciato. Mappa rilievo → sezione in §19 (review) e §20 (verifica).

**Origine.** Questo documento attua `docs/M2B_PROPOSAL.md` (approvata il 2026-12-08, D-M2b-1…D-M2b-5) e copre i requisiti FR-INT-01…FR-INT-08 di PRODUCT_SPEC §5.8:
- confronti tra esercizi (FR-INT-01), trend (FR-INT-02) e confronto tra entity (FR-INT-03);
- scomposizioni DuPont, ponti e attribuzione di Shapley (FR-INT-04);
- regole `rs-1.0.0` (FR-INT-05) e policy di soglie (FR-INT-06);
- valutazioni persistite (FR-INT-07) e linguaggio di fatto senza LLM (FR-INT-08).

Questo documento, **con le appendici A e B**, è il contratto unico tra l'implementazione (`forge.finance.intelligence`) e l'implementazione di riferimento indipendente in `Fraction` dei golden GI-01…GI-08 (M2b.3). L'agente dei golden deve poter riprodurre ogni valore, esito, motivazione e messaggio leggendo solo questo documento e i fixture (§16.4). Se codice e documento divergono, il codice è sbagliato. Ogni modifica che cambia un esito, un valore, una motivazione o un testo richiede un nuovo rule set (§16).

Convenzione (come `FORMULAS_fs-1.1.0.md`):
- [F] fatto normativo o matematico;
- [P] scelta di policy del prodotto, dichiarata nei risultati;
- [L] limite noto;
- [I] valore illustrativo (D-M2b-2), non derivato da norme, principi contabili o studi.

---

## 1. Scopo e perimetro

1. Il Financial Intelligence Engine lavora **solo sopra analisi già salvate** di `fs-1.1.0` (`analysis_run` + `metric_value`), costruite su snapshot confermati (FR-VAL-05). Non legge documenti e non ricalcola gli indicatori del motore. Non modifica `fs-1.1.0` né il `FINGERPRINTS.json` del motore.
2. Produce quattro tipi di esecuzione (`intelligence_run.kind`):
   - `trend`: variazioni tra esercizi consecutivi (§6, con `T ≥ 2`) e trend (§7, con `T ≥ 3`) di una entity;
   - `entity_comparison`: affiancamento di entity dello stesso tenant (§8);
   - `decomposition`: DuPont, ROI, ponti dell'EBITDA e attribuzione di Shapley (§9–§10);
   - `alert_evaluation`: valutazione delle regole `rs-1.0.0` (§13) con una policy esplicita (§12).
3. Ogni numero è calcolato in modo deterministico da questo documento, a partire da valori del motore. **L'LLM non calcola, non sceglie soglie e non scrive i messaggi** (CLAUDE.md §2.3). I messaggi sono template (§14, appendice B).
4. Nessun output è un giudizio. Sono esclusi:
   - insolvenza, crisi d'impresa, rating, merito creditizio;
   - punteggi aggregati e graduatorie;
   - raccomandazioni di investimento o su strumenti finanziari (PRODUCT_SPEC §7, CLAUDE.md §2.12).

   Vedi §17.

## 2. Aritmetica e convenzioni generali

1. Solo `decimal.Decimal`, nel contesto del motore (`forge.finance.engine._decimal.engine_context()`):
   - precisione 28, `ROUND_HALF_EVEN`;
   - trap su `InvalidOperation`, `DivisionByZero` e `Overflow`.

   `float` è vietato e non si fa aritmetica in SQL.
2. **Lettura degli input** [F]: ogni valore del motore si legge da `metric_value.value_exact`, o dal valore dell'`InputRef` del lineage, con `Decimal(testo)`, che è esatto. La colonna `metric_value.value` (`numeric(28,10)`) **non** si usa mai nei calcoli.
3. **Nessun arrotondamento nei risultati.** Valori derivati, confronti con le soglie e scomposizioni usano il valore Decimal del calcolo. L'arrotondamento esiste solo nella presentazione dei messaggi (§14.3), mai nei confronti.
4. **Ordine delle operazioni.** Le formule si valutano da sinistra a destra come scritte, e le somme di più termini nell'ordine indicato. L'ordine è normativo perché determina `results_hash` (riproducibilità bit a bit, NFR-03).
5. **Unità.** Valgono le unità del motore (`eur`, `ratio`, `multiple`, `days`, `months`) più `count` (numero intero di esercizi o di variazioni).
   - Le variazioni assolute (`DELTA_ABS`, `CMP.DIFF_REF`, `BRIDGE`, `VOLMARGIN`) e la pendenza `TREND.SLOPE` hanno l'unità dell'indicatore `M`. Per la pendenza la grandezza si intende "per esercizio", ma l'unità salvata resta quella di `M`.
   - Le variazioni relative sono `ratio` (0,25 = 25%).
6. **Canonicalizzazione** [F, come il motore]: ogni valore calcolato è sommato a `Decimal(0)` prima di essere salvato o presentato (`valore + 0`), così lo zero negativo (`-0.00`) diventa `0.00`. L'esponente non cambia: `0E-9` resta `0E-9` ed è numericamente zero.
7. **Parametri di policy**: testo decimale finito, al massimo 4 decimali, nel dominio dichiarato dalla regola (§13); `k` è intero. Un parametro fuori dominio è un errore di creazione della policy (422), mai un esito di valutazione.
8. **Tolleranze di identità** [P] (AR-03 accettata). Dove questo documento richiede che due espressioni coincidano (DuPont, ROI, Shapley, ponte volume/margine), la differenza ammessa è `TOL(M) = 10^-20 × max(1, M)`. `M` è la scala indicata nella sezione; §10.3.5 aggiunge gli scarti delle identità.
   - Oltre la tolleranza il pacchetto solleva `InvariantViolation`: è un bug e nessun risultato viene salvato.
   - Il ponte per voce dell'EBITDA ha tolleranza **zero** (§9.4).

## 3. Input

### 3.1 Vista di un'analisi (`AnalysisView`, immutabile)

Per ogni `analysis_id` della richiesta la persistenza carica, dopo i controlli di accesso:

| Campo | Fonte | Uso |
|---|---|---|
| `analysis_id`, `entity_id` | `analysis_run` | lineage, `ref` (§4.5) |
| `formula_set`, `formula_set_digest` | `analysis_run` | compatibilità (§3.3) |
| `blocked` | `analysis_run` | `analysis_blocked` (§4.4) |
| `current_snapshot_id`, `prior_snapshot_id` (eventualmente NULL) | `analysis_run` | `prior_snapshot_differs` (§5.4) |
| `period_start`, `period_end` | `fiscal_period` dello snapshot corrente | serie, durata |
| `period_days`, `is_twelve_months` | calcolati dalle date come in `fs-1.1.0` §1.5 (`Statement.period_days`, `Statement.is_twelve_months`) | durata equivalente (§5.3) |
| `results[metric_id]` | `metric_value`: `status`, `value_exact`, `unit`, `variants`, `reasons` (`code`, `message`), `inputs` (`ref`, `period`, `value`) | valori, varianti, motivazioni, lineage |

`AnalysisView` non contiene valori di prospetto. L'unico accesso a voci canoniche passa dal **lineage** già salvato dal motore (§3.4, §9.4).

### 3.2 Indicatori usati (per ID di `fs-1.1.0`)

| Sezione | ID del motore letti |
|---|---|
| §6–§8 confronti e trend | qualunque ID di `fs-1.1.0` §10 richiesto dall'utente |
| §9.1–§9.2 DuPont | `ROE`, `ROA`, `NET_MARGIN`, `EBIT_MARGIN`, `NET_INCOME`, `PRE_TAX_INCOME`, `EBIT`, `REVENUE` e il lineage di `ROE` e `ROA` |
| §9.3 ROI | `ROI`, `ROS`, `ASSET_TURNOVER` |
| §9.4 ponte per voce | `EBITDA` e il lineage di `EBITDA`, `VALUE_ADDED`, `PRODUCTION_VALUE_OPERATING`, `EXTERNAL_COSTS` |
| §9.5 volume/margine | `EBITDA`, `REVENUE`, `EBITDA_MARGIN` |
| §13 regole | input e soggetti dell'appendice A.1 (solo quelli) |

### 3.3 Compatibilità del formula set

`rs-1.0.0` dichiara compatibile **solo** `fs-1.1.0`. Il registry di `rs` registra, per ogni formula set compatibile, l'etichetta e il digest (`FORMULA_SET_DIGEST` di `forge.finance.engine.registry` per `fs-1.1.0`). Un'analisi con un altro `formula_set`, o con un `formula_set_digest` diverso da quello registrato (V-16), fa rifiutare la richiesta (422 `formula_set_mismatch`), senza risultati. Un nuovo formula set richiede una nuova versione del rule set con una dichiarazione di compatibilità (§16).

### 3.4 Contratto del lineage [F per `fs-1.1.0`]

Il motore registra il lineage come descritto in `fs-1.1.0` §9 e in `_calc.Calc`. Per `ROE` e `ROA` in stato `ok` o `warning`, `inputs` contiene esattamente queste voci, in quest'ordine, tutte con valore non nullo:

| Indicatore | Voci di `inputs` (ref, period) |
|---|---|
| `ROE` | (`NET_INCOME`, current); (`EQUITY`, current); (`EQUITY`, prior) **solo** se `variants.average = avg_two_point`; (`param:period_days`, current) |
| `ROA` | (`EBIT`, current); (`TOTAL_ASSETS`, current); (`TOTAL_ASSETS`, prior) **solo** se `variants.average = avg_two_point`; (`param:period_days`, current) |

Per i quattro aggregati seguenti, gli `inputs` del periodo `current` sono i valori risolti delle voci (`fs-1.1.0` §2):
- `PRODUCTION_VALUE_OPERATING`: `CE.A.1`…`CE.A.4`;
- `EXTERNAL_COSTS`: `CE.B.6`, `CE.B.11`, `CE.B.7`, `CE.B.8`;
- `VALUE_ADDED`: `PRODUCTION_VALUE_OPERATING`, `CE.A.5`, `EXTERNAL_COSTS`, `CE.B.14`;
- `EBITDA`: `VALUE_ADDED`, `CE.B.9`, più `CE.A.5` e `CE.B.14` per `ebitda_core`, più `param:ebitda_adjustments[i]` per `ebitda_adjusted`.

Un indicatore usabile (`ok`/`warning`) che non rispetta il contratto fa sollevare `InvariantViolation`: è un bug o un formula set non compatibile, mai un esito `not_computable`.

Due test di contratto (M2b.1) lo verificano sui golden del motore GD-01…GD-16:
- la forma del lineage;
- l'uguaglianza delle voci lette dal lineage con quelle restituite dal `Resolver` (AR-06).

## 4. Stati, esiti e motivazioni

### 4.1 Valori derivati (`intelligence_value`)

`status` ∈ {`ok`, `warning`, `not_computable`}, con lo stesso significato del motore:
- `warning`: valore calcolato, con lettura da fare con cautela;
- `not_computable`: nessun valore (`value_exact` NULL) e almeno una motivazione bloccante.

### 4.2 Valutazioni di regola (`rule_evaluation`)

`outcome` ∈ {`triggered`, `not_triggered`, `not_evaluable`}.
- `severity` è presente **solo** se l'esito è `triggered` e vale quella fissata dalla policy per la regola (§12.2).
- Un esito `triggered` o `not_triggered` può avere motivazioni di tipo avviso (W in §4.3).
- `not_evaluable` ha almeno una motivazione bloccante (B).
- **Mai** un default al posto di un input mancante: un input non disponibile produce `not_evaluable`, non `not_triggered`.

### 4.3 Codici di motivazione

Ogni motivazione è `{code, source, ref, message}`:
- `source` ∈ {`intelligence`, `engine`};
- `ref` è un elenco ordinato di token (§4.5);
- `message` è il testo italiano fisso del registry, senza valori né dati C4.

Le motivazioni del motore si copiano **identiche** (`code` e `message`), con `source = engine` e lo stesso `ref` della motivazione `rs` che le introduce, subito dopo di essa. La motivazione che introduce è `input_not_computable` oppure `input_warning`.

| Codice | Tipo | Quando | `ref` | Messaggio (registry) |
|---|---|---|---|---|
| `insufficient_history` | B | mancano esercizi precedenti necessari nella serie richiesta | `[analysis:<a_t>]` | "La serie richiesta non contiene abbastanza esercizi precedenti consecutivi." |
| `analysis_blocked` | B | un'analisi usata ha `blocked = true` | `[analysis:<a>]` | "L'analisi dell'esercizio ha errori bloccanti di validazione: nessun valore è disponibile." |
| `variant_mismatch` | B | `variants` dell'indicatore diverse tra le analisi confrontate (§5.4) | token `metric:` delle analisi confrontate | "Le varianti di calcolo dell'indicatore differiscono tra gli esercizi o le aziende confrontati." |
| `period_length_differs` | B | indicatore di classe `flow` su periodi di durata non equivalente (§5.3) | token `metric:` delle analisi confrontate | "I periodi confrontati hanno durata diversa: i flussi non sono confrontabili." |
| `input_not_computable` | B | l'indicatore del motore è `not_computable` | `[metric:<M>@<a>]` | "Dato di input non calcolabile dal motore." (seguito dalle motivazioni del motore) |
| `input_not_interpretable` | B | input con l'avviso del motore `negative_denominator` (oggi solo `PFN_EBITDA`): il valore non entra in alcuna operazione di `rs` | `[metric:<M>@<a>]` | "Il valore dell'indicatore è calcolato ma non è interpretabile come multiplo." |
| `non_positive_base` | B | base di una variazione relativa ≤ 0 | `[metric:<M>@<a_{t−1}>]` | "La base della variazione relativa non è positiva." |
| `zero_denominator` | B | denominatore nullo di un fattore DuPont (§9.2) | `[metric:<PRE_TAX_INCOME o EBIT>@<a>]` | "Un denominatore della scomposizione è pari a zero." |
| `insufficient_members` | B | meno di 2 valori per la mediana (§8) | `[]` | "Meno di due aziende del gruppo hanno un valore calcolabile." |
| `parameter_differs` | W | parametri di metodo diversi tra le analisi confrontate (§5.4) | token `metric:` delle analisi, poi token `param:` dei parametri diversi in ordine alfabetico | "I parametri di metodo dichiarati per il calcolo differiscono tra le analisi confrontate." |
| `prior_snapshot_differs` | W | `prior_snapshot_id` dell'analisi *t* non NULL e diverso dal `current_snapshot_id` dell'analisi *t−1* | `[analysis:<a_t>]` | "L'analisi dell'esercizio usa una versione del bilancio precedente diversa da quella dell'analisi di quell'esercizio." |
| `input_warning` | W | input con stato `warning` nel motore (es. `annualized`, `negative_equity`), escluso `negative_denominator` | `[metric:<M>@<a>]` | "L'indicatore di input ha un avviso del motore." (seguito dalle motivazioni del motore) |
| `sign_not_interpretable` | W | EBT o EBIT negativi in DuPont a 5 fattori (§9.2) | `[metric:<PRE_TAX_INCOME o EBIT>@<a>]` | "Utile ante imposte o EBIT negativi: i fattori sono calcolati ma il loro significato economico non è quello abituale." |
| `members_excluded` | W | mediana calcolata escludendo membri senza valore | token `entity:` degli esclusi, nell'ordine della richiesta (V-02) | "Alcune aziende del gruppo non hanno un valore calcolabile e sono escluse dalla mediana." |
| `period_differs` | W | confronto tra entity con date di fine esercizio diverse (§8) | token `entity:` interessati, nell'ordine della richiesta (§4.7) | "Le aziende confrontate hanno esercizi con date di chiusura diverse." |
| `illustrative_policy` | W | valutazione con la policy `forge-illustrative@rs-1.0.0` ed esito diverso da `not_evaluable` (§12.3) | `[]` | "Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi." |

[P] Il codice `rs` per un input non calcolabile è `input_not_computable`, per non confondersi con il `missing_input` del motore, che può seguirlo come motivazione `engine` (review R-30).

### 4.4 Ordine delle motivazioni [P, normativo]

Diversamente da `fs-1.1.0` §12 (dove l'ordine non è normato, A-16), in `rs-1.0.0` l'**elenco ordinato** delle motivazioni fa parte del risultato ed è confrontato dai golden.

1. `insufficient_history`: se presente, è l'unica motivazione. Mancando l'esercizio precedente non si esegue nessun altro controllo, nemmeno sulle analisi bloccate (review R-03). **Eccezione dichiarata** (V-04): nelle regole iterative DET-01 e DET-02 vale l'ordine dei passi della procedura (§13.4). Per esempio, DET-01 con `t = 0` e `a_0` bloccata dà `analysis_blocked`, perché il primo passo esamina `a_0` stessa.
2. `analysis_blocked`: una per analisi bloccata. Se presente, nessun'altra motivazione bloccante.
3. Altrimenti si raccolgono **tutte** le motivazioni bloccanti, senza fermarsi alla prima. Codici, in ordine di rango:
   1. `variant_mismatch`;
   2. `period_length_differs`;
   3. `input_not_computable`, con le motivazioni del motore;
   4. `input_not_interpretable`;
   5. `non_positive_base`;
   6. `zero_denominator`;
   7. `insufficient_members`.
4. Avvisi, solo se l'esito non è bloccato. Codici, in ordine di rango:
   1. `parameter_differs`;
   2. `prior_snapshot_differs`;
   3. `input_warning`, con le motivazioni del motore;
   4. `sign_not_interpretable`;
   5. `members_excluded`;
   6. `period_differs`;
   7. `illustrative_policy`.
5. **Regola unica di ordinamento** (verifica V-01). Vale per ogni risultato e ogni valutazione, anche quelli che coinvolgono più esercizi o più entity, **senza altre eccezioni** oltre a quella del punto 1. §7, §8, §10.2 e DET-02 la applicano. Le motivazioni `rs` si ordinano per la chiave:
   1. **codice**: rango nell'elenco del punto 2, 3 o 4;
   2. **input**: posizione, nell'elenco degli input dichiarati del risultato o della regola (§4.6), dell'indicatore del primo token `metric:` del `ref`. Le motivazioni senza token `metric:` hanno posizione 0: `analysis_blocked`, `insufficient_history`, `prior_snapshot_differs`, `members_excluded`, `period_differs`, `insufficient_members`, `illustrative_policy`;
   3. **ordine cronologico**: la tupla delle posizioni delle analisi dei token del `ref`, confrontata lessicograficamente. La posizione è l'indice nella serie (in ordine cronologico) oppure, nei confronti tra entity, l'indice nella richiesta.

   Le motivazioni del motore (`source = engine`) non hanno una chiave propria: seguono subito, nel loro ordine nel `metric_value`, la motivazione `rs` che le introduce. L'unica eccezione è `CMP.VALUE` (§4.7).
6. **Deduplicazione** (review R-02): si rimuovono le motivazioni con la stessa quaterna (`code`, `source`, `ref`, `message`), conservando la prima dopo l'ordinamento. Motivazioni con `ref` diverso restano distinte, ad esempio `input_not_computable` di ROE in *t−1* e in *t*. Una motivazione `engine` è rimossa insieme alla motivazione `rs` che la introduce.

**Esempio E-04 (V-01).** Serie `a_2023` (posizione 0), `a_2024` (posizione 1).

(a) Valori bloccanti, `SHAPLEY.DUPONT3.NM` per il 2024:
- `NET_MARGIN` non è calcolabile nel 2023: ricavi negativi, motivo del motore `non_positive_denominator` con messaggio "Indicatore non significativo: i ricavi è negativo.";
- `ROE` non è calcolabile nel 2024: motivo del motore "Indicatore non significativo: il patrimonio netto medio è negativo.".

Input dichiarati (§4.6): `ROE` (0), `ROA` (1), `NET_MARGIN` (2), `REVENUE` (3). Elenco risultante:
1. `input_not_computable` [`metric:ROE@<a_2024>`];
2. engine `non_positive_denominator` [`metric:ROE@<a_2024>`];
3. `input_not_computable` [`metric:NET_MARGIN@<a_2023>`];
4. engine `non_positive_denominator` [`metric:NET_MARGIN@<a_2023>`].

L'input prevale sull'ordine cronologico: ROE del 2024 precede NET_MARGIN del 2023.

(b) Avvisi, `SHAPLEY.DUPONT5.INTEREST_BURDEN` per il 2024: EBT ed EBIT negativi in entrambi gli esercizi; `prior_snapshot_id` di `a_2024` diverso dallo snapshot corrente di `a_2023`. Input dichiarati: … `PRE_TAX_INCOME` (4), `EBIT` (5). Elenco risultante:
1. `prior_snapshot_differs` [`analysis:<a_2024>`];
2. `sign_not_interpretable` [`metric:PRE_TAX_INCOME@<a_2023>`];
3. `sign_not_interpretable` [`metric:PRE_TAX_INCOME@<a_2024>`];
4. `sign_not_interpretable` [`metric:EBIT@<a_2023>`];
5. `sign_not_interpretable` [`metric:EBIT@<a_2024>`].

### 4.5 Formato canonico di `ref` (review R-02)

`ref` è un array JSON di stringhe; può essere vuoto solo per `insufficient_members` e `illustrative_policy`. Token ammessi:

| Token | Significato |
|---|---|
| `metric:<metric_id>@<analysis_id>` | un indicatore del motore in un'analisi |
| `result:<result_id>@<analysis_id>` | un valore derivato di `rs` attribuito all'esercizio di quell'analisi |
| `analysis:<analysis_id>` | un'analisi nel suo insieme |
| `entity:<entity_id>` | un'entity del gruppo di confronto |
| `param:<nome>` | un parametro del motore (nome come nel lineage, senza il prefisso `param:` ripetuto, es. `param:vat_rate`) |

Gli identificativi sono UUID in forma minuscola con trattini; nei fixture sono le stringhe dichiarate dal fixture (§16.4).

Dentro un `ref` l'ordine dei token è:
1. i token `metric:`, `analysis:` ed `entity:` in ordine cronologico (serie) o nell'ordine della richiesta (confronti tra entity, compreso `CMP.DIFF_REF`);
2. poi i token `param:`, in ordine alfabetico.

### 4.6 Input dichiarati per tipo di risultato (chiave "input" di §4.4.5)

| Risultati | Input dichiarati, in ordine (posizione da 0) |
|---|---|
| `DELTA_*:M`, `TREND.*:M`, `CMP.*:M` | `M` |
| `DUPONT3.*`, `SHAPLEY.DUPONT3.*` | `ROE`, `ROA`, `NET_MARGIN`, `REVENUE` |
| `DUPONT5.*`, `SHAPLEY.DUPONT5.*` | `ROE`, `ROA`, `NET_MARGIN`, `REVENUE`, `PRE_TAX_INCOME`, `EBIT`, `EBIT_MARGIN` |
| `ROI2.*`, `SHAPLEY.ROI2.*` | `ROI`, `ROS`, `ASSET_TURNOVER` |
| `BRIDGE:*`, `BRIDGE.RESIDUAL` | `EBITDA` |
| `VOLMARGIN.*` | `EBITDA`, `REVENUE`, `EBITDA_MARGIN` |
| valutazioni di regola | appendice A.2, compresi gli input ausiliari (in coda) |

### 4.7 `ref` e numero delle motivazioni nei risultati multi-esercizio e di gruppo (V-02)

Notazione: `m(x)` = `metric:M@<x>`; `a_i` è la posizione nella serie; `e`, `r` e i membri sono analisi del gruppo, nell'ordine della richiesta; `r` è l'analisi dell'entity di riferimento.

| Risultato | Codice | Quante motivazioni | `ref` |
|---|---|---|---|
| `DELTA_*:M` (coppia `a_{t−1}`, `a_t`) | `insufficient_history` | — (non esiste: `t ≥ 1`) | — |
| | `analysis_blocked` | una per analisi bloccata | `[analysis:a]` |
| | `variant_mismatch`, `period_length_differs` | una | `[m(a_{t−1}), m(a_t)]` |
| | `input_not_computable`, `input_not_interpretable`, `input_warning` | una per analisi interessata | `[m(a)]` |
| | `non_positive_base` | una | `[m(a_{t−1})]` |
| | `parameter_differs` | una | `[m(a_{t−1}), m(a_t), param:…]` |
| | `prior_snapshot_differs` | una | `[analysis:a_t]` |
| `TREND.SLOPE:M`, `TREND.WORSENING_RUN:M` | `insufficient_history` (`T = 2`) | una | `[analysis:a_{T−1}]` |
| | tutti gli altri | unione delle motivazioni di `DELTA_ABS:M` di **tutte** le coppie `t = 1…T−1` (con le motivazioni del motore), filtrata con §4.4.2–4 (solo `analysis_blocked`, oppure solo bloccanti, oppure solo avvisi; §7), deduplicata (§4.4.6) e ordinata (§4.4.5) | come in `DELTA_*` |
| `VOLMARGIN.*` (coppia `a_{t−1}`, `a_t`) | `variant_mismatch`, `period_length_differs`, `parameter_differs` | una **per ogni input dichiarato** (§4.6: `EBITDA`, `REVENUE`, `EBITDA_MARGIN`) per cui il controllo di §5.3–§5.4 fallisce; `period_length_differs` riguarda i flussi (`EBITDA`, `REVENUE`), `variant_mismatch` gli input con chiave `ebitda` (`EBITDA`, `EBITDA_MARGIN`) (§21, C-05) | `[m(a_{t−1}), m(a_t)]` dell'input, come in `DELTA_*` |
| | le altre | come in `DELTA_*`, per ogni input dichiarato | come in `DELTA_*` |
| `CMP.VALUE:M@e` | motivazioni del motore | le stesse del `metric_value`, nello stesso ordine, copiate senza motivazione `rs` che le introduca (unica eccezione a §4.4.5) | `[m(e)]` |
| `CMP.DIFF_REF:M@e` | `analysis_blocked` | una per analisi bloccata (`e`, `r`) | `[analysis:x]` |
| | `variant_mismatch`, `period_length_differs` | una | `[m(e), m(r)]` in ordine di richiesta |
| | `input_not_computable`, `input_not_interpretable`, `input_warning` | una per analisi interessata | `[m(x)]` |
| | `parameter_differs` | una | `[m(e), m(r)]` in ordine di richiesta, poi `param:…` |
| | `period_differs` | una | `[entity:e, entity:r]` in ordine di richiesta |
| `CMP.MEDIAN:M` | `analysis_blocked` | una, solo se `r` è bloccata (vedi sotto) | `[analysis:r]` |
| | `variant_mismatch`, `period_length_differs` | una per **membro** `x ≠ r`, esclusi compresi, le cui `variants` (o la cui classe di durata, §5.3) differiscono da quelle di `r`; le `variants` dei membri bloccati non si confrontano (non hanno valori) | `[m(x), m(r)]` in ordine di richiesta |
| | `insufficient_members` | una | `[]` |
| | `members_excluded` | una | token `entity:` dei membri esclusi (bloccati, non calcolabili o non interpretabili), in ordine di richiesta |
| | `parameter_differs` | una per membro incluso `x ≠ r` con parametri di metodo diversi da `r` | `[m(x), m(r)]` in ordine di richiesta, poi `param:…` |
| | `input_warning` | una per membro incluso con avviso del motore | `[m(x)]` |
| | `period_differs` | una, se le `period_end` dei membri (tutti) non sono uguali | token `entity:` di tutti i membri, in ordine di richiesta |

Nella mediana i membri bloccati o senza valore non producono `analysis_blocked` né `input_not_computable`: sono esclusi e compaiono solo in `members_excluded`. Fa eccezione l'analisi di riferimento `r`: se è bloccata, `CMP.MEDIAN:M` è `not_computable` con la sola motivazione `analysis_blocked` [`analysis:r`], perché senza le `variants` di `r` la comparabilità del gruppo non è verificabile. Se `r` è solo `not_computable` per `M`, le sue `variants` esistono: `r` è esclusa dalla mediana (`members_excluded`) e resta il termine dei confronti.

## 5. Serie e comparabilità

### 5.1 Serie di un'entity

Una serie è l'elenco delle analisi di **una sola** entity indicate nella richiesta, ordinate per `period_end` crescente: `S = (a_0, …, a_{T−1})`, con `1 ≤ T ≤ 10`.

Le richieste seguenti sono rifiutate con 422, senza risultati:
- due analisi dello stesso esercizio (`duplicate_period`);
- entity diverse in un `trend`, una `decomposition` o un'`alert_evaluation` (`mixed_entities`);
- esercizi non consecutivi, cioè `a_i.period_end + 1 giorno ≠ a_{i+1}.period_start` (`non_consecutive_periods`);
- un `trend` con `T < 2` (`insufficient_periods`). Una `decomposition` con `T = 1` è ammessa: produce le scomposizioni dell'esercizio (§9.1–§9.3), mentre ponti e attribuzioni (§9.4, §9.5, §10), che richiedono una coppia, non hanno righe.

L'elenco completo dei codici di errore della richiesta è in §5.6 e lo schema canonico della richiesta in §5.5.

### 5.2 Classi degli indicatori [P]

| Classe | ID | Confronto tra periodi di durata diversa |
|---|---|---|
| `flow` | `REVENUE PRODUCTION_VALUE_OPERATING EXTERNAL_COSTS VALUE_ADDED EBITDA EBIT INTEREST_EXPENSE PRE_TAX_INCOME NET_INCOME D_AND_A NOPAT CF_OPERATING CF_INVESTING CF_FINANCING CF_NET_CHANGE CF_CASH_RECONCILIATION_DIFF FCFF FCFE` | `not_computable` `period_length_differs` |
| `stock` | gli ID in EUR di `fs-1.1.0` §5–§6 (`TOTAL_ASSETS` … `CIN`) | confrontabili |
| `normalized` | tutti gli altri (rapporti, multipli, giorni, mesi, `EVA` annualizzato) | confrontabili; gli avvisi `annualized` del motore diventano `input_warning` |

### 5.3 Durata equivalente

Ogni analisi ha una **classe di durata**:
- `12m` se `is_twelve_months = true` (un esercizio di 365 e uno di 366 giorni sono nella stessa classe, AR-13);
- altrimenti `d<period_days>` (es. `d184`).

Due analisi hanno durata equivalente se e solo se hanno la stessa classe. La relazione è transitiva (V-02), quindi una serie è omogenea se lo sono le coppie consecutive. Un periodo di 365 giorni che non è di 12 mesi (classe `d365`) non è equivalente a un esercizio di 12 mesi.

Se la durata non è equivalente, per gli indicatori `flow` ogni confronto è `not_computable` o `not_evaluable` con `period_length_differs`.

### 5.4 Varianti, parametri e versione del precedente

**`variant_mismatch`** [P]: la mappa `variants` dell'indicatore deve essere **identica** (chiavi e valori) nelle analisi confrontate.
- Vale anche per `average` (`closing_only` contro `avg_two_point`, AR-04).
- [L] (review R-18, AR-20): le chiavi di variante sono statiche per indicatore nel registry del motore. Per esempio `DSCR` porta `ebitda` e `pfn` anche nella variante `dscr_historical`, che non li usa. Due DSCR storici con `ebitda` diversi sono quindi trattati come non confrontabili: è una scelta prudente e dichiarata.

**`parameter_differs`** (review R-05). Per ogni analisi confrontata si costruisce la mappa dei **parametri di metodo** dell'indicatore `M`:
1. Si parte dagli `inputs` di `M`.
2. Per ogni `ref` che è un ID di `fs-1.1.0` con `period = current`, si aggiungono ricorsivamente gli `inputs` del `metric_value` di quell'ID nella stessa analisi (chiusura transitiva, ogni ID visitato una volta).
3. Si raccolgono le voci `param:<nome>` con `period = current` e `<nome>` nell'insieme `METHOD_PARAMS` = {`vat_rate`, `nopat_tax_rate`, `cost_of_equity`, `capm.risk_free`, `capm.beta`, `capm.market_risk_premium`, `capm.additional_premium`, `cost_of_debt`, `wacc_tax_rate`, `target_debt_weight`}.

Una voce `param:<nome>` con valore nullo (il motore la registra anche quando il parametro manca, `missing_parameter`) è trattata come **assente** (V-09). Le due mappe differiscono se un nome è presente in una sola o se i valori non sono numericamente uguali (`0.22` = `0.220`). Sono esclusi gli importi propri di ciascun esercizio (`lease_debt`, `prior_*`, `intragroup_financial_debt`, `debt_service.*`, `maintenance_capex`, `ebitda_adjustments[i]`) e `param:period_days`, coperto da §5.3.

[L] Gli `inputs` con `period = prior` non sono seguiti, perché il motore salva solo i risultati dell'esercizio corrente (AR-22).

**`prior_snapshot_differs`**: si verifica per ogni coppia di esercizi consecutivi *t−1*, *t* usata da un risultato tra esercizi. Se `prior_snapshot_id` dell'analisi *t* è NULL non c'è avviso (review R-15). Se *t−1* è `avg_two_point`, la differenza emerge come `variant_mismatch` su `average` negli indicatori che usano le medie. Se entrambe le analisi sono `closing_only` non emerge nulla, ma il confronto è omogeneo (V-15).

### 5.5 Schema canonico della richiesta (V-11)

La richiesta di `POST /api/v1/intelligence-runs` è un oggetto JSON con questi campi:

| Campo | `trend` | `decomposition` | `entity_comparison` | `alert_evaluation` |
|---|---|---|---|---|
| `kind` | `"trend"` | `"decomposition"` | `"entity_comparison"` | `"alert_evaluation"` |
| `analysis_ids` | 2–10, una entity | 1–10, una entity | 2–20, entity diverse | 1–10, una entity |
| `metrics` | 1–72 ID di `fs-1.1.0`, senza duplicati | — | 1–72 ID di `fs-1.1.0`, senza duplicati | — |
| `decompositions` | — | sottoinsieme non vuoto di `DUPONT3`, `DUPONT5`, `ROI2`, `BRIDGE`, `VOLMARGIN` | — | — |
| `reference_entity_id` | — | — | obbligatorio, una delle entity del gruppo (V-17) | — |
| `policy` | — | — | — | `{"id": "<uuid>", "version": <int>}` oppure `{"key": "forge-illustrative@rs-1.0.0"}` |

Un campo non previsto per il `kind` è un errore (`unexpected_field`).

**Forma canonica** (base di `request_hash` e di `intelligence_run.request`):
- JSON con chiavi ordinate, separatori compatti, UTF-8 e UUID minuscoli;
- `analysis_ids` ordinati per `period_end` crescente in una serie; nell'ordine della richiesta in `entity_comparison`, dove l'ordine determina l'ordine di output;
- `metrics` nell'ordine della richiesta;
- `decompositions` nell'ordine fisso della tabella;
- per `alert_evaluation`, si aggiunge `disabled_rules` (§12.1.6) calcolato dalla policy.

Esempi:

```json
{"kind": "trend", "analysis_ids": ["<a_2022>", "<a_2023>", "<a_2024>"], "metrics": ["ROE", "EBITDA_MARGIN"]}
{"kind": "decomposition", "analysis_ids": ["<a_2023>", "<a_2024>"], "decompositions": ["DUPONT3", "DUPONT5", "BRIDGE"]}
{"kind": "entity_comparison", "analysis_ids": ["<a_alfa>", "<a_beta>", "<a_gamma>"], "metrics": ["ROE"], "reference_entity_id": "<beta>"}
{"kind": "alert_evaluation", "analysis_ids": ["<a_2021>", "<a_2022>", "<a_2023>", "<a_2024>"], "policy": {"key": "forge-illustrative@rs-1.0.0"}}
```

**Parametri dei fixture.** `analyses[].parameters` dei fixture (§16.4) è la forma canonica di `analysis_run.parameters` scritta dalla persistenza di M3.1 (`forge.finance.persistence`, decimali normalizzati). Il riferimento in `Fraction` non la usa per i calcoli: i parametri che servono si leggono dal lineage (§5.4).

### 5.6 Errori della richiesta e della policy (V-05)

Errori in formato RFC 9457. Il campo `type` termina con il codice indicato; nessun valore di dati compare nel dettaglio.

**Richiesta di esecuzione (`POST /intelligence-runs`)**

| Codice | Stato | Quando |
|---|---|---|
| `analysis_not_found` | 404 | un `analysis_id` non esiste, o appartiene a un'entity che l'utente non può leggere (§8) |
| `entity_write_forbidden` | 403 | l'utente legge tutte le entity coinvolte ma non ha scrittura su almeno una |
| `unknown_kind` | 422 | `kind` non ammesso |
| `unexpected_field`, `missing_field` | 422 | campo non previsto o mancante per il `kind` |
| `formula_set_mismatch` | 422 | etichetta o digest del formula set non compatibili (§3.3) |
| `too_many_analyses` | 422 | più di 10 analisi (serie) o di 20 (gruppo) |
| `insufficient_periods` | 422 | `trend` con meno di 2 analisi, `alert_evaluation` o `decomposition` con 0 analisi |
| `group_too_small` | 422 | `entity_comparison` con meno di 2 analisi |
| `duplicate_period` | 422 | due analisi dello stesso esercizio |
| `mixed_entities` | 422 | entity diverse in una serie |
| `non_consecutive_periods` | 422 | esercizi non consecutivi |
| `duplicate_entity` | 422 | due analisi della stessa entity in un gruppo |
| `reference_entity_invalid` | 422 | `reference_entity_id` assente o non nel gruppo |
| `metric_not_allowed` | 422 | ID non presente in `fs-1.1.0`, o duplicato in `metrics` |
| `decomposition_not_allowed` | 422 | scomposizione sconosciuta, duplicata o elenco vuoto |
| `policy_required` | 422 | `alert_evaluation` senza `policy` |
| `policy_not_found` | 404 | policy inesistente o non visibile all'utente (§12.1.8) |
| `policy_entity_mismatch` | 422 | policy di un'altra entity, visibile all'utente (§12.1.4) |
| `rule_set_mismatch` | 422 | policy con `rule_set` diverso da `rs-1.0.0` |

**Creazione di una policy o di una nuova versione (`POST /rule-policies`, `POST …/{id}/versions`)**

| Codice | Stato | Quando |
|---|---|---|
| `policy_forbidden` | 403 / 404 | policy di tenant senza ruolo owner o admin (403); policy di entity senza scrittura (403) o senza lettura (404) sull'entity |
| `rule_set_mismatch` | 422 | `rule_set` diverso da `rs-1.0.0` |
| `policy_incomplete` | 422 | manca una regola di `rs-1.0.0`, oppure `severity` o un parametro di una regola attiva |
| `unknown_rule` | 422 | regola non presente in `rs-1.0.0` |
| `invalid_severity` | 422 | severità fuori da `info`, `attention`, `significant` |
| `parameter_out_of_domain` | 422 | valore non decimale, non finito, con più di 4 decimali, fuori dal dominio della regola, `k` non intero |
| `subject_not_allowed`, `duplicate_subject` | 422 | soggetto non ammesso dalla regola (A.1) o ripetuto; `subjects` vuoto |
| `provenance_not_allowed` | 422 | `kind` di provenienza sconosciuto o `forge_illustrative` |
| `invalid_provenance_source` | 422 | `source` non conforme (§12.2) |
| `invalid_sector_label` | 422 | `sector_label` non conforme (§12.2) |
| `invalid_policy_name` | 422 | nome non conforme (§12.1.7) |

## 6. Confronto tra esercizi (FR-INT-01)

Richiede `T ≥ 2`. Per ogni indicatore `M` richiesto e ogni *t* = 1…T−1, con `V_t` il valore di `M` nell'analisi `a_t`:

| ID risultato | Formula | Unità | `not_computable` |
|---|---|---|---|
| `DELTA_ABS:M` | `V_t − V_{t−1}` | unità di `M` | `analysis_blocked`, `variant_mismatch`, `period_length_differs`, `input_not_computable`, `input_not_interpretable` |
| `DELTA_REL:M` | `(V_t − V_{t−1}) / V_{t−1}` | `ratio` | come sopra; inoltre `V_{t−1} ≤ 0` → `non_positive_base` |

- Avvisi: `parameter_differs`, `prior_snapshot_differs`, `input_warning` di `M` in *t−1* o *t*.
- Il risultato è attribuito all'entity della serie e all'esercizio *t* (`analysis_id` e `period_end` di `a_t`). `ref` e numero delle motivazioni: §4.7.
- Un valore `PFN_EBITDA` con l'avviso `negative_denominator` del motore rende `not_computable` [`input_not_interpretable`] ogni variazione che lo coinvolge (review R-13).

**Esempio E-06.** `FORGE-TEST-Alfa`: ROE 2023 = `0.2`, ROE 2024 = `0.225`. Entrambi `ok`, `average = avg_two_point`, esercizi di 12 mesi.
- `DELTA_ABS:ROE` (2024) = `0.025`, `ok`.
- `DELTA_REL:ROE` (2024) = `0.025 / 0.2` = `0.125`, `ok`.
- Se ROE 2023 fosse `-0.05`: `DELTA_ABS:ROE` = `0.275`; `DELTA_REL:ROE` `not_computable` [`non_positive_base` (`metric:ROE@<a_2023>`)].

## 7. Trend (FR-INT-02)

Indice dell'esercizio `t = 0…T−1`. Con `T = 2` i risultati `TREND.*` sono `not_computable` [`insufficient_history`] e le variazioni di §6 restano calcolate (review R-14).

| ID risultato | Formula | Unità |
|---|---|---|
| `TREND.SLOPE:M` | pendenza ai minimi quadrati di `V_t` su `t`: `b = 6 × Σ_{t=0}^{T−1} (2t − T + 1) × V_t / (T × (T² − 1))` | unità di `M` (per esercizio) |
| `TREND.WORSENING_RUN:M` | numero di variazioni consecutive, a ritroso da `t = T−1`, con `DELTA_ABS:M` peggiorativo secondo la direzione di §11; si ferma alla prima variazione non peggiorativa | `count` |

Note normative:
- [F] La formula è la pendenza OLS `Σ(t − t̄)(V_t − V̄) / Σ(t − t̄)²`, con `t̄ = (T−1)/2` e `Σ(t − t̄)² = T(T²−1)/12`. I coefficienti `(2t − T + 1)` sono interi, quindi c'è una sola divisione. La somma si calcola per `t` crescente e il prodotto `6 × somma` precede la divisione per l'intero `T × (T² − 1)`.
- `TREND.SLOPE:M` è `not_computable` se:
  - uno qualunque dei `V_t` è `not_computable` (`input_not_computable`) o non interpretabile (`input_not_interpretable`);
  - una qualunque coppia consecutiva ha `variant_mismatch`;
  - per i `flow`, due analisi qualunque della serie non hanno durata equivalente.

  `analysis_blocked` segue §4.4.
- `TREND.WORSENING_RUN:M` esiste solo per gli `M` di §11 ed è `not_computable` se una delle variazioni della serie lo è.
- **Motivazioni** (V-01, V-02): per entrambi i risultati si uniscono le motivazioni di `DELTA_ABS:M` di tutte le coppie `t = 1…T−1` e si applicano all'unione i punti 2–4 di §4.4: se c'è almeno un `analysis_blocked` restano solo quelli; altrimenti, se c'è almeno una motivazione bloccante, restano tutte le bloccanti e nessun avviso; altrimenti restano gli avvisi. Il risultato è deduplicato (§4.4.6) e ordinato con la regola unica (§4.4.5). Poiché la classe di durata e l'uguaglianza delle varianti sono transitive (§5.3, §5.4), i controlli sulle coppie consecutive equivalgono a quelli su tutta la serie. Con `T = 2` la sola motivazione è `insufficient_history` [`analysis:a_1`] (§4.7).
- **Attribuzione** (V-03): `TREND.*` è attribuito all'entity della serie e all'ultima analisi `a_{T−1}` (`analysis_id`, `period_end`).
- [L] Il CAGR è escluso (M2B_PROPOSAL §3.2): richiede potenze frazionarie non verificabili in `Fraction`.

**Esempio E-07.** ROE 2022, 2023, 2024 = `0.20`, `0.18`, `0.15` (T = 3).
- Coefficienti `(2t − 2)` = -2, 0, 2; somma = `-0.40 + 0 + 0.30 = -0.10`.
- `TREND.SLOPE:ROE` = `6 × (-0.10) / (3 × 8)` = `-0.025` (-2,50 punti percentuali per esercizio), `ok`.
- `TREND.WORSENING_RUN:ROE` = `2`: per il ROE è favorevole il valore più alto, e -0.02 e -0.03 sono entrambe peggiorative.

Con T = 4 e valori `0.12, 0.10, 0.08, 0.07`: coefficienti -3, -1, 1, 3; somma `-0.36 − 0.10 + 0.08 + 0.21 = -0.17`; `b = 6 × (-0.17) / 60 = -0.017`.

## 8. Confronto tra entity (FR-INT-03)

**Richiesta** (§5.5): `2 ≤ n ≤ 20` analisi di entity **diverse** dello stesso tenant, una per entity (altrimenti 422 `duplicate_entity`). Il campo `reference_entity_id` indica l'entity di riferimento, scelta dall'utente nel gruppo: è obbligatorio e non ha default (V-17). In questo documento l'analisi dell'entity di riferimento è indicata con `r`.

**Accesso** (review R-19, verifica V-06, M2B_PROPOSAL §6):
- la creazione (`POST`) richiede la lettura su **ogni** entity coinvolta, altrimenti 404 `analysis_not_found` (non si rivela l'esistenza di analisi altrui), e la scrittura su ognuna, altrimenti 403 `entity_write_forbidden`;
- la lettura (`GET /intelligence-runs/{id}`) richiede la lettura su **ogni** entity dell'esecuzione, altrimenti 404;
- l'elenco `GET /entities/{id}/intelligence-runs` restituisce solo le esecuzioni in cui l'utente può leggere **tutte** le entity di `intelligence_run_input`; le altre sono omesse senza indicazione.

| ID risultato | Formula | Unità | `not_computable` |
|---|---|---|---|
| `CMP.VALUE:M@<entity_id>` | `V_e`: copia del valore del motore, con il suo stato e le sue motivazioni (`source = engine`, `ref` = [`metric:M@<a_e>`]) | unità di `M` | come il motore |
| `CMP.DIFF_REF:M@<entity_id>` | `V_e − V_r` per ogni `e ≠ r` | unità di `M` | `analysis_blocked`; `variant_mismatch` rispetto a `r`; `period_length_differs` (`flow`) rispetto a `r`; `input_not_computable` o `input_not_interpretable` di `e` o di `r` |
| `CMP.MEDIAN:M` | mediana dei `V_e` disponibili del gruppo, `r` compresa. Con `m` valori ordinati `x_1 ≤ … ≤ x_m`: `x_{(m+1)/2}` se `m` è dispari, `(x_{m/2} + x_{m/2+1}) / 2` se è pari | unità di `M` | `variant_mismatch` se le `variants` di `M` di un membro differiscono da quelle di `r`; `period_length_differs` (`flow`) se la classe di durata di un membro differisce da quella di `r`; `m < 2` → `insufficient_members` |

Il suffisso `@<entity_id>` è l'`entity_id` (UUID minuscolo, o la stringa del fixture) dell'entity `e` (V-03).

**Attribuzione** (V-03):
- `CMP.VALUE:M@e` e `CMP.DIFF_REF:M@e` sono attribuiti all'entity `e`, alla sua analisi e al suo `period_end`;
- `CMP.MEDIAN:M` è attribuito all'entity di riferimento, alla sua analisi `r` e al suo `period_end`.

Avvisi:
- `members_excluded`, sulla mediana, per i membri esclusi perché bloccati, `not_computable` o non interpretabili;
- `period_differs` (review R-19):
  - su `CMP.DIFF_REF:M@e` se `e` e `r` hanno `period_end` diverse;
  - su `CMP.MEDIAN:M` se le `period_end` dei membri non sono tutte uguali;
- `parameter_differs` e `input_warning`.

Il numero delle motivazioni e i loro `ref` sono in §4.7; l'ordine è la regola unica di §4.4.5.

[P] **Nessun punteggio, nessuna graduatoria, nessun ordinamento** delle entity nell'output: l'elenco è restituito nell'ordine della richiesta.

**Esempio E-08.** Gruppo in ordine di richiesta: Alfa, Beta (riferimento), Gamma, Delta. Valori di ROE:
- Alfa `0.10`;
- Beta `0.18`;
- Gamma `0.05`;
- Delta `not_computable` (`non_positive_denominator` del motore).

Stesse varianti e stessa chiusura. `<alfa>`, `<delta>`, … indicano gli `entity_id`.
- `CMP.DIFF_REF:ROE@<alfa>` = `-0.08`; `CMP.DIFF_REF:ROE@<gamma>` = `-0.13`.
- `CMP.DIFF_REF:ROE@<delta>` è `not_computable` [`input_not_computable` (`metric:ROE@<a_delta>`), engine `non_positive_denominator` (stesso `ref`)].
- `CMP.VALUE:ROE@<delta>` è `not_computable` con la sola motivazione del motore `non_positive_denominator` [`metric:ROE@<a_delta>`].
- `CMP.MEDIAN:ROE` = `0.10` (`m = 3`), `warning` [`members_excluded` ([`entity:<delta>`])], attribuito a Beta.
- Con un quinto membro Epsilon `0.20`: `m = 4`, mediana `(0.10 + 0.18) / 2 = 0.14`.

## 9. Scomposizioni (FR-INT-04)

Ogni scomposizione è calcolata per ogni esercizio della serie; le attribuzioni delle variazioni (§10) per ogni coppia di esercizi consecutivi. I fattori DuPont **non** sono nuovi indicatori del motore (D-M2b-4): sono risultati `intelligence_value`.

### 9.1 DuPont a 3 fattori

Dalla vista dell'analisi `a` (un esercizio).

**Requisiti**: `ROE` e `ROA` in stato `ok` o `warning`; `NET_MARGIN` e `REVENUE` disponibili. Altrimenti ogni fattore è `not_computable` [`input_not_computable`, con `ref` all'indicatore e le motivazioni del motore], nell'ordine `ROE`, `ROA`, `NET_MARGIN`, `REVENUE`. Un'analisi bloccata dà `analysis_blocked`.

**Basi dal lineage (§3.4)**:
- `avg(E) = (E_prior + E_current) / 2` se `ROE.variants.average = avg_two_point`, altrimenti `E_current`;
- `avg(TA)` si ricava allo stesso modo dal lineage di `ROA`;
- l'ordine è `(prior + current) / 2`, come nel motore.

**Annualizzazione (da `ROA`, review R-04)**: `ann = true` se `ROA.reasons` contiene `annualized`; in quel caso `days` = valore di `param:period_days` di `ROA`.
- [F] `ROE` e `ROA` della stessa analisi hanno la stessa annualizzazione e lo stesso `param:period_days`; se differiscono → `InvariantViolation`.

| ID risultato | Formula | Unità |
|---|---|---|
| `DUPONT3.NM` | `NET_MARGIN` (= `NET_INCOME / REVENUE` del motore) | ratio |
| `DUPONT3.AT` | `REVENUE / avg(TA)`; se `ann`: `REVENUE × 365 / days / avg(TA)` | multiple |
| `DUPONT3.EM` | `avg(TA) / avg(E)` | multiple |
| `DUPONT3.CHECK` | `DUPONT3.NM × DUPONT3.AT × DUPONT3.EM − ROE` | ratio |

[F] Identità: `NM × AT × EM = (NI/R) × (R·A/avg(TA)) × (avg(TA)/avg(E)) = NI·A/avg(E) = ROE`, con `A = 365/days` se annualizzato, altrimenti 1.
- Vincolo: `|DUPONT3.CHECK| ≤ TOL(|ROE|)` (§2.8), altrimenti `InvariantViolation`.
- `REVENUE > 0` è garantito dalla disponibilità di `NET_MARGIN`, `avg(TA) > 0` da `ROA`, `avg(E) > 0` da `ROE`.

**Motivazioni per fattore** (review R-04, normativo; per ogni riga l'ordine è quello indicato):

| Risultato | Motivazioni (se le condizioni ricorrono) |
|---|---|
| `DUPONT3.NM`, `DUPONT5.EBIT_MARGIN` | `input_warning` dell'indicatore copiato (`NET_MARGIN`, `EBIT_MARGIN`) |
| `DUPONT3.AT`, `DUPONT5.AT` | `input_warning` di `ROA` (es. `annualized`) |
| `DUPONT3.EM`, `DUPONT5.EM` | nessuna: le medie non sono annualizzate |
| `DUPONT5.TAX_BURDEN` | `sign_not_interpretable` (`PRE_TAX_INCOME`) se EBT < 0 |
| `DUPONT5.INTEREST_BURDEN` | `sign_not_interpretable` (`PRE_TAX_INCOME`) se EBT < 0; poi `sign_not_interpretable` (`EBIT`) se EBIT < 0 |
| `DUPONT3.CHECK`, `DUPONT5.CHECK` | `input_warning` di `ROE` |

### 9.2 DuPont a 5 fattori

Requisiti di §9.1, più `PRE_TAX_INCOME` (EBT), `EBIT` ed `EBIT_MARGIN` disponibili. Gli input mancanti si elencano in quest'ordine: `ROE`, `ROA`, `NET_MARGIN`, `REVENUE`, `PRE_TAX_INCOME`, `EBIT`, `EBIT_MARGIN`.

| ID risultato | Formula | Unità |
|---|---|---|
| `DUPONT5.TAX_BURDEN` | `NET_INCOME / PRE_TAX_INCOME` | ratio |
| `DUPONT5.INTEREST_BURDEN` | `PRE_TAX_INCOME / EBIT` | ratio |
| `DUPONT5.EBIT_MARGIN` | `EBIT_MARGIN` (= `EBIT / REVENUE` del motore) | ratio |
| `DUPONT5.AT` | come `DUPONT3.AT` | multiple |
| `DUPONT5.EM` | come `DUPONT3.EM` | multiple |
| `DUPONT5.CHECK` | prodotto dei cinque fattori, da sinistra a destra, `− ROE` | ratio |

- `PRE_TAX_INCOME = 0` o `EBIT = 0` → tutti e cinque i fattori sono `not_computable` [`zero_denominator`, prima per `PRE_TAX_INCOME` poi per `EBIT`].
- `PRE_TAX_INCOME < 0` o `EBIT < 0` → i valori sono calcolati, con stato `warning` [`sign_not_interpretable`] sui fattori indicati in §9.1. Per esempio, con EBT e utile entrambi negativi il "carico fiscale" è positivo ma non è un'aliquota.
- Vincolo: `|DUPONT5.CHECK| ≤ TOL(|ROE|)`.

**Esempio E-09a (12 mesi, medie a due punti).** `FORGE-TEST-Alfa`:

| | 2023 | 2024 |
|---|---|---|
| `NET_INCOME` | 80000.00 | 90000.00 |
| `PRE_TAX_INCOME` | 100000.00 | 112500.00 |
| `EBIT` | 125000.00 | 150000.00 |
| `REVENUE` | 1000000.00 | 1200000.00 |
| `TOTAL_ASSETS` (prior; current) dal lineage di `ROA` | 700000.00; 900000.00 | 900000.00; 1100000.00 |
| `EQUITY` (prior; current) dal lineage di `ROE` | 420000.00; 380000.00 | 380000.00; 420000.00 |
| `ROE` | 0.2 | 0.225 |
| `ROA` | 0.15625 | 0.15 |

Risultati: `avg(TA)` = 800000 nel 2023 e 1000000 nel 2024; `avg(E)` = 400000 in entrambi gli esercizi.

| Fattore | 2023 | 2024 |
|---|---|---|
| `DUPONT3.NM` | 0.08 | 0.075 |
| `DUPONT3.AT` | 1.25 | 1.2 |
| `DUPONT3.EM` | 2 | 2.5 |
| `DUPONT3.CHECK` | 0 | 0 |
| `DUPONT5.TAX_BURDEN` | 0.8 | 0.8 |
| `DUPONT5.INTEREST_BURDEN` | 0.8 | 0.75 |
| `DUPONT5.EBIT_MARGIN` | 0.125 | 0.125 |
| `DUPONT5.AT`, `DUPONT5.EM` | 1.25, 2 | 1.2, 2.5 |

Tutti `ok`. Verifica: 0,8 × 0,8 × 0,125 × 1,25 × 2 = 0,2; 0,8 × 0,75 × 0,125 × 1,2 × 2,5 = 0,225.

**Esempio E-09b (esercizio breve).** Esercizio 2024-07-01…2024-12-31 (`period_days` = 184; `ROA` e `ROE` con `annualized`), `REVENUE` = 600000.00, `avg(TA)` = 1000000.
- `DUPONT3.AT` = `600000 × 365 / 184 / 1000000` = `1.190217391304347826086956522`, stato `warning` [`input_warning` (`metric:ROA@<a>`), engine `annualized` (`metric:ROA@<a>`)].
- `DUPONT3.EM` è `ok`, senza motivazioni.
- `DUPONT3.CHECK` è `warning` [`input_warning` (`metric:ROE@<a>`), engine `annualized`].

### 9.3 ROI = ROS × rotazione del CIN

| ID risultato | Formula | Unità |
|---|---|---|
| `ROI2.ROS` | `ROS` del motore | ratio |
| `ROI2.CIN_TURNOVER` | `ASSET_TURNOVER` del motore (`REVENUE_ann / avg(CIN)`, `fs-1.1.0` §8.1) | multiple |
| `ROI2.CHECK` | `ROI2.ROS × ROI2.CIN_TURNOVER − ROI` | ratio |

- Requisiti: `ROI`, `ROS` e `ASSET_TURNOVER` disponibili, in quest'ordine; altrimenti `not_computable` [`input_not_computable`].
- Motivazioni: `ROI2.CIN_TURNOVER` porta `input_warning` di `ASSET_TURNOVER`; `ROI2.CHECK` porta `input_warning` di `ROI`.
- Vincolo: `|ROI2.CHECK| ≤ TOL(|ROI|)`. [F] `(EBIT/R) × (R·A/avg(CIN)) = EBIT·A/avg(CIN)`.

### 9.4 Ponte dell'EBITDA per voce

Si calcola per una coppia consecutiva (*t−1*, *t*):
- con la stessa variante `ebitda`, altrimenti tutto è `not_computable` [`variant_mismatch`];
- con durata equivalente, altrimenti [`period_length_differs`].

Le voci si leggono dal lineage di `PRODUCTION_VALUE_OPERATING`, `EXTERNAL_COSTS`, `VALUE_ADDED` ed `EBITDA` di ciascuna analisi (§3.4). Sono i valori risolti dal `Resolver` del motore sullo snapshot confermato, senza nuovo accesso ai prospetti (AR-06).

Pesi (dall'aritmetica di `fs-1.1.0` §4):

| Variante | Voci con peso +1 | Voci con peso -1 | Altro |
|---|---|---|---|
| `ebitda_reported` | `CE.A.1 CE.A.2 CE.A.3 CE.A.4 CE.A.5` | `CE.B.6 CE.B.7 CE.B.8 CE.B.9 CE.B.11 CE.B.14` | — |
| `ebitda_core` | `CE.A.1 CE.A.2 CE.A.3 CE.A.4` | `CE.B.6 CE.B.7 CE.B.8 CE.B.9 CE.B.11` | — |
| `ebitda_adjusted` | come `reported` | come `reported` | `ADJUSTMENTS = Σ param:ebitda_adjustments[i]` (somma per indice crescente) con peso +1 |

| ID risultato | Formula | Unità |
|---|---|---|
| `BRIDGE:<codice>` | `w × (X_t − X_{t−1})` per ogni voce, nell'ordine della tabella (prima le voci +1, poi le -1), canonicalizzato (§2.6) | eur |
| `BRIDGE:ADJUSTMENTS` | `ADJ_t − ADJ_{t−1}` (solo `ebitda_adjusted`) | eur |
| `BRIDGE.RESIDUAL` | `(EBITDA_t − EBITDA_{t−1}) − Σ BRIDGE:*`, con la somma nell'ordine della tabella | eur |

[F] Tutti i valori hanno al massimo 2 decimali e `|v| < 10^18` (`fs-1.1.0` §1.11): somme e differenze sono **esatte** a precisione 28.
- `BRIDGE.RESIDUAL` deve essere **esattamente** `0`, altrimenti `InvariantViolation`.
- Se `EBITDA` è `not_computable` in uno dei due esercizi, tutto è `not_computable` [`input_not_computable`]: nessun ponte parziale.
- Il segno di `CE.B.11` segue `fs-1.1.0` §1.3: positivo = diminuzione delle rimanenze = costo.

**Esempio E-09c.** Variante `ebitda_reported`, 2023 → 2024 (A.3 e A.4 sono 0 in entrambi gli esercizi):

| Voce | 2023 | 2024 | `BRIDGE` |
|---|---|---|---|
| `CE.A.1` | 1000000.00 | 1200000.00 | 200000.00 |
| `CE.A.2` | 0.00 | 10000.00 | 10000.00 |
| `CE.A.3`, `CE.A.4` | 0.00 | 0.00 | 0.00, 0.00 |
| `CE.A.5` | 20000.00 | 15000.00 | -5000.00 |
| `CE.B.6` | 400000.00 | 500000.00 | -100000.00 |
| `CE.B.7` | 200000.00 | 230000.00 | -30000.00 |
| `CE.B.8` | 50000.00 | 50000.00 | 0.00 (`-1 × 0.00` = `-0.00`, canonicalizzato in `0.00`) |
| `CE.B.9` | 250000.00 | 280000.00 | -30000.00 |
| `CE.B.11` | -10000.00 | 5000.00 | -15000.00 |
| `CE.B.14` | 10000.00 | 12000.00 | -2000.00 |
| `EBITDA` | 120000.00 | 148000.00 | Δ = 28000.00 |

Σ `BRIDGE` = 28000.00; `BRIDGE.RESIDUAL` = `0.00`.

### 9.5 Ponte volume/margine dell'EBITDA

Con `R` = `REVENUE` e `m` = `EBITDA_MARGIN` (= `EBITDA / REVENUE` del motore), stessa variante `ebitda` e durata equivalente:

| ID risultato | Formula | Unità |
|---|---|---|
| `VOLMARGIN.VOLUME` | `(R_t − R_{t−1}) × (m_{t−1} + m_t) / 2` | eur |
| `VOLMARGIN.MARGIN` | `(m_t − m_{t−1}) × (R_{t−1} + R_t) / 2` | eur |
| `VOLMARGIN.RESIDUAL` | `(EBITDA_t − EBITDA_{t−1}) − (VOLUME + MARGIN)` | eur |

[F] È l'attribuzione di Shapley a 2 fattori di `f(R, m) = R × m` (§10.6), in forma chiusa: `ΔR·(m₀+m₁)/2 + Δm·(R₀+R₁)/2 = R₁m₁ − R₀m₀`.

Il residuo non è zero perché `m` è un quoziente arrotondato a 28 cifre. Vincolo: `|RESIDUAL| ≤ TOL(M)`, con `M = max(|EBITDA_{t−1}|, |EBITDA_t|, |R_t × m_{t−1}|, |R_{t−1} × m_t|)`.

Requisiti, in ordine: `EBITDA`, `REVENUE` ed `EBITDA_MARGIN` disponibili in entrambi gli esercizi (quindi `REVENUE > 0`); altrimenti `not_computable` [`input_not_computable`].

**Esempio E-09d** (dati di E-09c):
- `m_2023` = `0.12`; `m_2024` = `0.1233333333333333333333333333`.
- `VOLMARGIN.VOLUME` = `24333.33333333333333333333333`.
- `VOLMARGIN.MARGIN` = `3666.666666666666666666666630`.
- `VOLMARGIN.RESIDUAL` = `4E-23`, entro `TOL(148000)` = `1.48E-15`.
- Presentazione: volume `+24.333 €`, margine `+3.667 €`.

## 10. Attribuzione di Shapley della variazione di un indicatore

### 10.1 Definizione [F]

Sia `V = f(x_1, …, x_n) = x_1 × x_2 × … × x_n` (prodotto da sinistra a destra) un indicatore scomposto in fattori (§9.1–§9.3). `x⁰` sono i fattori dell'esercizio *t−1*, `x¹` quelli di *t*.

Per ogni sottoinsieme `S ⊆ N = {1…n}`, `x^S` è il vettore con `x_j = x¹_j` se `j ∈ S`, altrimenti `x⁰_j`, e `v(S) = f(x^S)`. Il contributo del fattore `i` è

`φ_i = Σ_{S ⊆ N∖{i}} |S|! (n − |S| − 1)! / n! × [v(S ∪ {i}) − v(S)]`.

### 10.2 Calcolo Decimal normativo

1. `c(s) = s! × (n − s − 1)!` è un intero esatto; anche `n!` lo è.
2. Per ogni `i`, nell'ordine dei fattori:
   - si parte da `acc = 0`;
   - per `mask` da `0` a `2^n − 1` crescente, saltando le maschere con il bit `i` acceso: `S = {j : bit j di mask acceso}` (bit 0 = primo fattore) e `acc = acc + c(|S|) × (v(S ∪ {i}) − v(S))`;
   - infine `φ_i = acc / n!` (una sola divisione), canonicalizzato (§2.6).
3. `v(S)` è il prodotto dei fattori nell'ordine dichiarato.
4. Variazione obiettivo: `Δ = V_t − V_{t−1}`, dove `V` è il valore **del motore** (`ROE` o `ROI`).
5. `SHAPLEY.<scomposizione>.RESIDUAL = Δ − (φ_1 + … + φ_n)`, con la somma nell'ordine dei fattori.

ID dei risultati, ciascuno con il proprio `RESIDUAL`:
- `SHAPLEY.DUPONT3.{NM,AT,EM}`;
- `SHAPLEY.DUPONT5.{TAX_BURDEN,INTEREST_BURDEN,EBIT_MARGIN,AT,EM}`;
- `SHAPLEY.ROI2.{ROS,CIN_TURNOVER}`.

Il ponte volume/margine usa gli ID di §9.5.

**Requisiti e motivazioni**:
- I fattori della scomposizione devono essere calcolabili in **entrambi** gli esercizi, e le `variants` degli indicatori di base (`ROE` e `ROA`, oppure `ROI`, `ROS` e `ASSET_TURNOVER`) devono coincidere (§5.4).
- Altrimenti ogni `φ_i` e il residuo sono `not_computable`. Le motivazioni sono l'unione delle motivazioni bloccanti dei fattori in *t−1* e in *t* (§9.1–§9.3) e della coppia (§5.3, §5.4), deduplicata (§4.4.6) e ordinata con la regola unica di §4.4.5: codice, poi input dichiarato (§4.6), poi esercizio. Esempio E-04 (a).
- Ogni `φ_i` porta gli avvisi di coppia (`parameter_differs` degli indicatori di base, `prior_snapshot_differs`) e gli avvisi del fattore `i` in *t−1* e in *t* (§9.1), ordinati con la stessa regola. Esempio E-04 (b).
- `RESIDUAL` porta solo gli avvisi di coppia.
- Fattori negativi o nulli sono ammessi: il prodotto è definito.

### 10.3 Proprietà e schizzo di dimostrazione [F]

1. **Equivalenza con la media sulle permutazioni.** Per un ordine `π` dei fattori, il contributo marginale di `i` è `v(P_i^π ∪ {i}) − v(P_i^π)`, dove `P_i^π` sono i fattori che precedono `i`. Gli ordini in cui `P_i^π = S` sono `|S|!(n−|S|−1)!` su `n!`, quindi `φ_i` è la media dei contributi marginali su **tutti** gli `n!` ordini.
2. **Indipendenza dall'ordine (simmetria).** Per il punto 1, `φ_i` non dipende da un ordine di introduzione dei fattori, e rinominare i fattori permuta i `φ_i` allo stesso modo (anonimato). L'ordine di §10.2 serve solo a rendere bit-identico il calcolo Decimal e non cambia il valore esatto.
3. **Efficienza (residuo esatto = 0).** Per ogni ordine `π` la somma dei contributi marginali è telescopica: `Σ_i [v(P_i^π ∪ {i}) − v(P_i^π)] = v(N) − v(∅)`. Mediando sugli `n!` ordini si ottiene `Σ_i φ_i = v(N) − v(∅) = f(x¹) − f(x⁰)`. Poiché in aritmetica razionale `f(x¹) = V_t` e `f(x⁰) = V_{t−1}` esattamente (identità di §9), il residuo esatto è **0**.
4. **Fattore nullo (dummy).** Se `x⁰_i = x¹_i`, ogni differenza `v(S ∪ {i}) − v(S)` è zero e quindi `φ_i = 0`.
5. **Residuo Decimal** (review R-17). Le fonti di scarto sono:
   - ogni `v(S)` ha un errore relativo dell'ordine di `(n−1) × 5·10^-28`;
   - i pesi `c(s)` sono esatti e c'è una sola divisione finale;
   - si aggiungono gli scarti delle identità di §9 nei due esercizi, perché `Δ` usa i valori del motore.

   Vincolo: `|RESIDUAL| ≤ TOL(M) + |CHECK_{t−1}| + |CHECK_t|`, con `M = max(|V_{t−1}|, |V_t|, max_S |v(S)|)` e `CHECK` il risultato `DUPONT3.CHECK`, `DUPONT5.CHECK` o `ROI2.CHECK` della scomposizione. Oltre il vincolo → `InvariantViolation`.

### 10.4 Esempio E-10a — DuPont a 3 fattori (dati di E-09a)

`x⁰ = (0.08, 1.25, 2)`, `x¹ = (0.075, 1.2, 2.5)`, `n = 3`; `c(0) = 2`, `c(1) = 1`, `c(2) = 2`, `n! = 6`; `Δ = 0.225 − 0.2 = 0.025`.

| ID | Valore Decimal | Valore esatto (`Fraction`) | Presentazione |
|---|---|---|---|
| `SHAPLEY.DUPONT3.NM` | `-0.01377083333333333333333333333` | -661/48000 | -1,38 punti percentuali |
| `SHAPLEY.DUPONT3.AT` | `-0.008708333333333333333333333333` | -209/24000 | -0,87 punti percentuali |
| `SHAPLEY.DUPONT3.EM` | `0.04747916666666666666666666667` | 2279/48000 | +4,75 punti percentuali |
| `SHAPLEY.DUPONT3.RESIDUAL` | `-1E-29` | 0 | — |

La somma dei contributi esatti è 1/40 = 0,025. Il ROE sale di 2,50 punti: la leva patrimoniale (EM) contribuisce per +4,75, margine netto e rotazione per -1,38 e -0,87.

### 10.5 Esempio E-10b — DuPont a 5 fattori (dati di E-09a)

`x⁰ = (0.8, 0.8, 0.125, 1.25, 2)`, `x¹ = (0.8, 0.75, 0.125, 1.2, 2.5)`, `n = 5`.

| ID | Valore Decimal | Esatto |
|---|---|---|
| `SHAPLEY.DUPONT5.TAX_BURDEN` | `0E-9`, numericamente 0 (fattore invariato, §10.3.4) | 0 |
| `SHAPLEY.DUPONT5.INTEREST_BURDEN` | `-0.01377083333333333333333333333` | -661/48000 |
| `SHAPLEY.DUPONT5.EBIT_MARGIN` | `0E-9`, numericamente 0 | 0 |
| `SHAPLEY.DUPONT5.AT` | `-0.008708333333333333333333333333` | -209/24000 |
| `SHAPLEY.DUPONT5.EM` | `0.04747916666666666666666666667` | 2279/48000 |
| `SHAPLEY.DUPONT5.RESIDUAL` | `-1E-29` | 0 |

Il calo del margine netto di E-10a è attribuito interamente all'incidenza degli oneri finanziari (EBT/EBIT da 0,80 a 0,75), perché carico fiscale ed EBIT margin non cambiano. I golden confrontano i valori numericamente.

### 10.6 Esempio E-10c — 2 fattori

Il ponte volume/margine di E-09d è la forma chiusa di Shapley con `n = 2`, `c(0) = c(1) = 1` e `n! = 2`: `φ_R = [(R₁·m₀ − R₀·m₀) + (R₁·m₁ − R₀·m₁)] / 2`, cioè l'algoritmo di §10.2 (differenze di prodotti).

Il calcolo normativo del ponte resta quello di §9.5, che moltiplica prima la differenza `(R₁ − R₀)`. L'ordine delle operazioni è diverso, quindi a 28 cifre le due forme possono differire nell'ultima cifra: §9.5 dà `24333.33333333333333333333333`, la forma di §10.2 dà `24333.33333333333333333333335` (V-12).

## 11. Direzione di lettura degli indicatori [P]

Serve a `TREND.WORSENING_RUN`, `DET-02` e `DET-03`. È una **convenzione di lettura dichiarata**, non un giudizio (AR-02): "peggiorativo" significa solo "nel verso indicato in tabella". Gli indicatori non elencati non hanno direzione e non sono ammessi in quelle funzioni.

| Direzione | ID |
|---|---|
| `higher_is_favourable` | `ROE ROI ROA ROIC ROS EBITDA_MARGIN EBIT_MARGIN NET_MARGIN CURRENT_RATIO QUICK_RATIO CASH_RATIO EQUITY_RATIO ICR EBITDA_INTEREST_COVER DSCR CASH_RUNWAY REVENUE VALUE_ADDED EBITDA EBIT EQUITY` |
| `lower_is_favourable` | `PFN_EBITDA PFN_EQUITY LEVERAGE DEBT_EQUITY DSO DIO CASH_CONVERSION_CYCLE FIN_DEBT PFN` |

Una variazione `Δ = V_t − V_{t−1}` è **peggiorativa** se `Δ < 0` per `higher_is_favourable`, oppure `Δ > 0` per `lower_is_favourable`; `Δ = 0` non è mai peggiorativa. Un valore `PFN_EBITDA` con `negative_denominator` rende la variazione non valutabile [`input_not_interpretable`]. `DPO` è escluso (AR-02).

## 12. Policy di soglie (FR-INT-06)

### 12.1 Principi

1. **Nessuna soglia nel codice delle regole**, verificato da un test AST in M2b.2: i valori arrivano solo dalla policy.
2. Ogni `alert_evaluation` richiede una policy **esplicita**, altrimenti 422 `policy_required`. Non esiste una policy di default. La policy si indica in uno di due modi:
   - id e versione di una `rule_policy` del tenant;
   - la chiave `forge-illustrative@rs-1.0.0`.
3. Una policy è immutabile: una modifica crea una nuova versione (`rule_policy`, `UNIQUE (tenant_id, name, version)`). Le esecuzioni salvate restano legate alla versione usata: `intelligence_run` registra id, versione e hash della policy.
4. Una policy di tenant (`entity_id` NULL) o di entity si sceglie per id; non c'è ereditarietà né fusione tra policy. Una policy di entity usata per un'altra entity → 422 `policy_entity_mismatch` (review R-20), **solo** se l'utente può leggere l'entity della policy; altrimenti 404 `policy_not_found` (punto 8, V-06).
5. La policy deve essere **completa**: contiene ogni regola di `rs-1.0.0` con `enabled` (true/false) e, per le regole attive, `severity` e tutti i parametri richiesti. Una policy incompleta o con regole sconosciute → 422 alla creazione (`policy_incomplete`, `unknown_rule`; elenco completo in §5.6).
6. Le regole disattivate non producono `rule_evaluation`. Il loro elenco, nell'ordine del registry, è salvato nella richiesta canonica dell'esecuzione, restituito dall'API (`disabled_rules`) e mostrato in UI (AR-08).
7. **Nome della policy** (review R-21), validato alla creazione (422 `invalid_policy_name` se non conforme):
   - normalizzazione NFKC, 3–80 caratteri;
   - nessun carattere di controllo, di formato o bidirezionale;
   - controllo dei termini vietati di §14.5.
8. **Autorizzazioni e visibilità** (V-06; M2B_PROPOSAL §6; ADR-013: una risorsa invisibile dà 404, mai 403 o 422):
   - creare una policy di tenant (`entity_id` NULL) o una sua nuova versione: ruolo owner o admin del tenant, altrimenti 403 `policy_forbidden`;
   - creare una policy di entity o una sua nuova versione: scrittura sull'entity; con la sola lettura → 403 `policy_forbidden`; senza lettura → 404;
   - leggere o usare una policy di tenant: ogni membro del tenant; la policy illustrativa: ogni utente autenticato;
   - leggere o usare una policy di entity: lettura sull'entity della policy. Per gli altri utenti la policy **non esiste**: `GET /rule-policies/{id}` e una `alert_evaluation` che la indica rispondono 404 `policy_not_found`, senza distinguere tra policy inesistente e invisibile;
   - `GET /rule-policies` elenca solo le policy di tenant e quelle delle entity che l'utente può leggere, senza indicare le altre;
   - ordine dei controlli in `POST /intelligence-runs` con `alert_evaluation`: lettura delle analisi (404 `analysis_not_found`), scrittura sull'entity (403 `entity_write_forbidden`), esistenza e visibilità della policy (404 `policy_not_found`), coerenza con l'entity (422 `policy_entity_mismatch`), `rule_set` (422 `rule_set_mismatch`). Le validazioni di forma della richiesta (422 di §5.6) non usano dati di altre entity e precedono questi controlli.

### 12.2 Struttura

```json
{
  "rule_set": "rs-1.0.0",
  "sector_label": null,
  "rules": {
    "LIV-01": {
      "enabled": true,
      "severity": "attention",
      "parameters": {
        "min": {"value": "1.20", "provenance": {"kind": "client_policy", "source": "Delibera interna del 2026"}}
      }
    },
    "DET-02": {
      "enabled": true,
      "severity": "attention",
      "subjects": [
        {"metric": "ROE", "parameters": {"k": {"value": "3", "provenance": {"kind": "professional_judgement", "source": "Indicazione del revisore dello studio"}}}}
      ]
    }
  }
}
```

- **Severità.** `severity` ∈ {`info`, `attention`, `significant`}, con etichette italiane "Informativa", "Attenzione" e "Rilevante" (AR-09).
  - La severità è una scelta del cliente: non deriva dal valore e non si somma tra regole (nessun punteggio).
  - La UI dichiara chi l'ha scelta (nome della policy).
- **Provenienza.** `provenance.kind` ∈ {`client_policy`, `sector_reference`, `professional_judgement`} per le policy dei tenant; `source` è obbligatorio (testo libero, punto successivo).
  - `forge_illustrative` è riservato alla policy illustrativa (AR-17).
  - API e vincolo `CHECK` sul database lo rifiutano in `rule_policy`.
- **Testi liberi del cliente** (V-07): `provenance.source` (obbligatorio, 3–500 caratteri) e `sector_label` (`null` oppure 2–120 caratteri) sono validati alla creazione come il nome della policy (§12.1.7):
  - normalizzazione NFKC; si salva la forma normalizzata e la lunghezza si conta su di essa, in code point;
  - nessun carattere di controllo (categoria Unicode Cc), di formato (Cf, compresi i bidirezionali U+202A…U+202E, U+2066…U+2069 e U+200B…U+200F), né U+2028 e U+2029;
  - controllo dei termini vietati di §14.5 (es. «rating interno banca» è rifiutato);
  - errori 422 `invalid_provenance_source` e `invalid_sector_label` (§5.6).

  Anche validati, restano **testo del cliente**: la UI li mostra con l'etichetta "Testo del cliente", tra virgolette e separati dal messaggio di Forge. `message_it` non li contiene mai: la coda (§14.1) usa solo il nome della policy e l'etichetta del `kind`.
- **Soggetti.** Le regole con soggetto (`DET-02`, `DET-03`) hanno `subjects`: un elenco non vuoto, senza duplicati, di indicatori ammessi dalla regola (appendice A.1), ognuno con i propri parametri. Le valutazioni seguono l'ordine di `subjects`.

### 12.3 Policy illustrativa `forge-illustrative@rs-1.0.0` [I]

Valori scelti **per test e dimostrazione** (D-M2b-2). Non derivano da norme, principi contabili OIC, prassi bancaria documentata o studi, e non sono differenziati per settore (AR-01). Anche la **severità** di ogni regola, comprese quelle di fatto FAT-01…FAT-04, è una scelta illustrativa di Forge (review R-07).

Come è marcata:
- Ogni parametro ha `illustrative = true` e `provenance = {kind: forge_illustrative, source: "Valore illustrativo Forge per test e dimostrazione; non deriva da norme, principi contabili o studi."}`.
- Ogni valutazione con esito diverso da `not_evaluable` porta la motivazione `illustrative_policy` e il suffisso del messaggio (§14.1).
- La UI la marca sempre.

| Regola | Attiva | Severità | Parametri |
|---|---|---|---|
| LIV-01 | sì | attention | `min` = 1.00 |
| LIV-02 | sì | attention | `min` = 0.10 |
| LIV-03 | sì | attention | `min` = 1.50 |
| LIV-04 | sì | attention | `min` = 1.00 |
| LIV-05 | sì | attention | `max` = 4.00 |
| LIV-06 | sì | attention | `min_months` = 12 |
| FAT-01 | sì | significant | — |
| FAT-02 | sì | attention | — |
| FAT-03 | sì | attention | — |
| FAT-04 | sì | info | — |
| DET-01 | sì | attention | `k` = 2 |
| DET-02 | sì | attention | `subjects`: ROE `k` = 3; EBITDA_MARGIN `k` = 3; CURRENT_RATIO `k` = 3 |
| DET-03 | sì | attention | `subjects`: REVENUE `p` = 0.20; EBITDA `p` = 0.30 |
| DET-04 | sì | info | `p` = 0.03 |
| COE-01 | sì | info | `p` = 0.20 |
| COE-02 | sì | info | `p` = 0.20 |
| COE-03 | sì | info | `n` = 30 |
| COE-04 | sì | info | `n` = 30 |
| COE-05 | sì | info | `n` = 30 |

## 13. Regole `rs-1.0.0` (FR-INT-05)

### 13.1 Schema comune

Ogni regola del registry ha:
- `id`, `version` (intero, 1 in `rs-1.0.0`), `name_it` (appendice A.2);
- `family` (`level`, `fact`, `deterioration`, `consistency`);
- `inputs` (ID del motore ed esercizi, *t* o *t−1*, in ordine), `parameters` (nome, unità, dominio), soggetti ammessi;
- definizione, template (appendice B), `introduced_in = rs-1.0.0`.

**Valutazione.** Per ogni regola attiva, per ogni soggetto (se previsto) e per ogni analisi `a_t` della serie in ordine cronologico, si produce **una** `rule_evaluation`. Procedura comune per le regole non iterative (tutte tranne DET-01 e DET-02):

1. Se la regola usa *t−1* e `t = 0` → `not_evaluable` [`insufficient_history`] (§4.4.1).
2. `analysis_blocked` (§4.4.2).
3. Controlli bloccanti nell'ordine di §4.4.3, sugli input nell'ordine dell'appendice A.2.
4. Calcolo dei valori derivati e confronto **esatto** con i parametri.
5. Avvisi (§4.4.4); con la policy illustrativa si aggiunge `illustrative_policy` a ogni esito diverso da `not_evaluable` (review R-23).
6. Messaggio dal template (§14, appendice B).

Le regole iterative DET-01 e DET-02 sostituiscono i passi 1–4 con la propria procedura (§13.4); i passi 5 e 6 valgono anche per loro. L'ordine delle motivazioni è sempre quello di §4.4.5.

**Convenzione di confronto** [P] per le regole **con parametri** (LIV, DET, COE; review R-16): il parametro è il **valore limite ammesso**.
- Regole di minimo: scattano se `valore < min`.
- Regole di massimo: scattano se `valore > max`.
- Regole di variazione: scattano se l'entità della variazione sfavorevole è `> p` (o `> n`).
- Per queste regole l'uguaglianza con il parametro non fa mai scattare la regola.

Le regole di fatto (FAT) hanno una propria condizione, che può includere l'uguaglianza (FAT-02: `EBITDA ≤ 0`).

Conseguenza verificata dai test di monotonia (M2b.2): se una regola di minimo scatta con soglia `s`, scatta con ogni `s' > s`; se una regola di massimo scatta con `s`, scatta con ogni `s' < s`.

**Output** (`rule_evaluation`, §15.2):
- `inputs`: per ogni input `analysis_id`, `metric_id`, `period_end`, `status`, `value_exact`; solo quelli effettivamente letti, **senza ripetizioni** (un indicatore di un'analisi compare una volta), ordinati per posizione dell'indicatore in A.2 e poi in ordine cronologico (V-10);
- `derived`: valori derivati con il loro ID e `value_exact`, presenti **solo** se l'esito è `triggered` o `not_triggered`; con `not_evaluable` l'elenco è vuoto, anche se alcuni derivati erano stati calcolati prima del blocco (V-10);
- `parameters`: nome, valore, unità, provenienza e `illustrative`;
- `reasons`, `template_id`, `message_it`.

### 13.2 Regole di livello

Input: un indicatore dell'esercizio *t*; nessun confronto tra esercizi e nessun valore derivato. Sono ammesse tutte le severità; quelle illustrative sono in §12.3.

| ID | Input | Parametro (unità, dominio) | Scatta se | Note sugli input |
|---|---|---|---|---|
| LIV-01 | `CURRENT_RATIO` | `min` (multiple, `0 < min ≤ 10`) | `CURRENT_RATIO < min` | |
| LIV-02 | `EQUITY_RATIO` | `min` (ratio, `-1 ≤ min ≤ 1`) | `EQUITY_RATIO < min` | l'avviso `negative_equity` del motore diventa `input_warning` e la regola si valuta |
| LIV-03 | `ICR` | `min` (multiple, `0 < min ≤ 100`) | `ICR < min` | `ICR` `not_computable` (es. `zero_denominator` con oneri finanziari nulli) → `not_evaluable` (AR-05) |
| LIV-04 | `DSCR` | `min` (multiple, `0 < min ≤ 10`) | `DSCR < min` | la variante `dscr` è citata nel messaggio; `missing_parameter` e `requires_forecast_module` del motore → `not_evaluable` |
| LIV-05 | `PFN_EBITDA` | `max` (multiple, `0 < max ≤ 50`) | `PFN_EBITDA > max` | l'avviso `negative_denominator` → `not_evaluable` [`input_not_interpretable`]; un valore negativo con EBITDA positivo (liquidità netta) si valuta e non scatta |
| LIV-06 | `CASH_RUNWAY` | `min_months` (months, `0 < min_months ≤ 120`) | `CASH_RUNWAY < min_months` | `not_burning_cash` e `non_positive_cash` del motore → `not_evaluable` (AR-05) |

**Esempi** (policy illustrativa, esercizio chiuso il 31/12/2024, `a` = `<a_2024>`). I messaggi completi sono nell'appendice B.4.

| # | Input (stato motore) | Esito | `reasons`: `code` (`ref`), in ordine |
|---|---|---|---|
| L1 | `CURRENT_RATIO` = 0.9375 (ok) | triggered, attention | `illustrative_policy` ([]) |
| L2 | `CURRENT_RATIO` = 1 (ok) | not_triggered | `illustrative_policy` |
| L3 | `CURRENT_RATIO` not_computable (engine `non_positive_denominator`) | not_evaluable | `input_not_computable` (`metric:CURRENT_RATIO@<a>`); engine `non_positive_denominator` (stesso `ref`) |
| L4 | `EQUITY_RATIO` = -0.05 (warning `negative_equity`) | triggered, attention | `input_warning` (`metric:EQUITY_RATIO@<a>`); engine `negative_equity`; `illustrative_policy` |
| L5 | `ICR` = 1.25 (ok) | triggered, attention | `illustrative_policy` |
| L6 | `DSCR` = 0.8 (ok, `dscr_historical`) | triggered, attention | `illustrative_policy` |
| L7 | `PFN_EBITDA` = 4.5 (ok) | triggered, attention | `illustrative_policy` |
| L8 | `PFN_EBITDA` = -0.8 (ok) | not_triggered | `illustrative_policy` |
| L9 | `PFN_EBITDA` = -2.5 (warning `negative_denominator`) | not_evaluable | `input_not_interpretable` (`metric:PFN_EBITDA@<a>`) |
| L10 | `CASH_RUNWAY` = 7.5 (ok) | triggered, attention | `illustrative_policy` |
| L11 | `CASH_RUNWAY` not_computable (engine `not_burning_cash`) | not_evaluable | `input_not_computable` (`metric:CASH_RUNWAY@<a>`); engine `not_burning_cash` |

### 13.3 Regole sulle condizioni di fatto

Non hanno parametri: sono fatti contabili calcolati dal motore, non soglie. La severità viene dalla policy; con la policy illustrativa è una scelta illustrativa di Forge (R-07).

| ID | Input | Scatta se | Note |
|---|---|---|---|
| FAT-01 | `EQUITY` (*t*) | `EQUITY < 0` | [L] non verifica gli artt. 2446–2447 c.c. (AR-12); il limite è mostrato anche in UI |
| FAT-02 | `EBITDA` (*t*) | `EBITDA ≤ 0` | variante `ebitda` citata nel messaggio |
| FAT-03 | `CF_OPERATING` (*t*) | `CF_OPERATING < 0` | `requires_prior_period` del motore → `not_evaluable` |
| FAT-04 | `NET_INCOME`, `CF_OPERATING` (*t*) | `NET_INCOME > 0` **e** `CF_OPERATING < 0` | entrambi gli input sono sempre letti |

**Esempi** (policy illustrativa; messaggi completi nell'appendice B.4):

| # | Input | Esito | `reasons` |
|---|---|---|---|
| F1 | `EQUITY` = -42000.00 | triggered, significant | `illustrative_policy` |
| F2 | `EQUITY` = 0.00 | not_triggered | `illustrative_policy` |
| F3 | `EBITDA` = 0.00 (`ebitda_reported`) | triggered, attention | `illustrative_policy` |
| F4 | `CF_OPERATING` = -15000.00 | triggered, attention | `illustrative_policy` |
| F5 | `CF_OPERATING` not_computable (engine `requires_prior_period`) | not_evaluable | `input_not_computable`; engine `requires_prior_period` |
| F6 | `NET_INCOME` = 50000.00, `CF_OPERATING` = -15000.00 | triggered, info | `illustrative_policy` |
| F7 | `NET_INCOME` = 0.00, `CF_OPERATING` = -15000.00 | not_triggered | `illustrative_policy` |

### 13.4 Regole di deterioramento

#### DET-01 — Perdite in *k* esercizi consecutivi

- Input: `NET_INCOME` di `a_t, a_{t−1}, …`. Parametro `k` (count, intero, `2 ≤ k ≤ 10`).
- Procedura iterativa, che determina l'esito appena possibile. Per `j = 0, 1, …, k−1`, con `s = t − j`:
  1. se `s < 0` → `not_evaluable` [`insufficient_history`];
  2. se `a_s` è bloccata → `not_evaluable` [`analysis_blocked`];
  3. se `NET_INCOME` di `a_s` è `not_computable` → `not_evaluable` [`input_not_computable` + motore];
  4. se `NET_INCOME_s ≥ 0` → `not_triggered` (esercizio di interruzione: `s`);
  5. altrimenti (perdita) si prosegue.

  Se tutti i `k` esercizi sono in perdita → `triggered`.
- [P] La durata non è controllata: la regola legge solo il segno dell'utile, non la sua misura.
- Derivato `DET-01.RUN` (count): numero di perdite consecutive esaminate. Esiste **solo** se l'esito è `triggered` o `not_triggered` (review R-23).
- `inputs`: i `NET_INCOME` letti, in ordine cronologico.

**Esempio** (`k` = 2): `NET_INCOME` 2021 = 30000.00, 2022 = -10000.00, 2023 = -25000.00, 2024 = 5000.00.

| Esercizio | Esito | `DET-01.RUN` | Nota |
|---|---|---|---|
| 2021 | not_triggered | 0 | utile ≥ 0: esito determinato senza esercizi precedenti |
| 2022 | not_triggered | 1 | interruzione nel 2021 |
| 2023 | triggered, attention | 2 | perdite nel 2022 e nel 2023 |
| 2024 | not_triggered | 0 | interruzione nel 2024 |

Con una serie che inizia nel 2022: 2022 → `not_evaluable` [`insufficient_history` (`analysis:<a_2022>`)], senza `DET-01.RUN`. Se in quella serie `a_2022` fosse bloccata, il passo 2 con `j = 0` precede il passo 1 con `j = 1`: 2022 → `not_evaluable` [`analysis_blocked` (`analysis:<a_2022>`)] (eccezione dichiarata di §4.4.1, V-04).

#### DET-02 — Peggioramento di un indicatore per *k* variazioni consecutive

- Soggetti: indicatori di §11. Parametro per soggetto `k` (count, `2 ≤ k ≤ 9`).
- Procedura iterativa. Per `j = 0…k−1` si esamina la variazione `(a_{t−j−1}, a_{t−j})`:
  1. se `t − j − 1 < 0` → `not_evaluable` [`insufficient_history`];
  2. se la coppia ha motivazioni bloccanti (§4.4: `analysis_blocked`, `variant_mismatch`, `period_length_differs` per i `flow`, `input_not_computable`, `input_not_interpretable`) → `not_evaluable`;
  3. se la variazione non è peggiorativa (§11) → `not_triggered`; questa è la variazione di interruzione;
  4. altrimenti si prosegue.

  Se tutte le `k` variazioni sono peggiorative → `triggered`.
- Motivazioni (V-01):
  - `not_evaluable` al passo 1: `insufficient_history` [`analysis:<a_t>`];
  - `not_evaluable` al passo 2: le motivazioni bloccanti della coppia in cui la procedura si ferma, nella forma di §4.7 per `DELTA_*`;
  - `triggered` o `not_triggered`: gli avvisi di tutte le coppie esaminate (nessuna ha motivazioni bloccanti, altrimenti la procedura si sarebbe fermata), nella forma di §4.7, uniti, deduplicati (§4.4.6) e ordinati con la regola unica di §4.4.5. L'input dichiarato è uno solo (`M`), quindi dentro ogni codice l'ordine è cronologico (dalla coppia meno recente alla più recente), poi `illustrative_policy` (§13.1 passo 5).
- `inputs`: i valori di `M` letti, **senza ripetizioni** (`M@t−j−1` è comune a due coppie), in ordine cronologico (V-10).
- Derivati: `DELTA_ABS:M` delle coppie esaminate, in ordine cronologico, **solo** se l'esito è `triggered` o `not_triggered` (V-10).

**Esempio** (ROE, `k` = 3; analisi tutte `avg_two_point`): 2021 `0.12`, 2022 `0.10`, 2023 `0.08`, 2024 `0.07`.

| Esercizio | Esito | Nota |
|---|---|---|
| 2021 | not_evaluable [`insufficient_history`] | nessuna variazione |
| 2022 | not_evaluable [`insufficient_history`] | una sola variazione peggiorativa (-0.02) |
| 2023 | not_evaluable [`insufficient_history`] | due variazioni peggiorative |
| 2024 | triggered, attention | tre variazioni peggiorative |

Se ROE 2024 fosse `0.08`, la prima variazione esaminata (Δ = 0) non sarebbe peggiorativa → `not_triggered`, interruzione 2023 → 2024 (appendice B.4).

#### DET-03 — Variazione relativa sfavorevole oltre una soglia

- Soggetti:
  - `higher_is_favourable`: `REVENUE VALUE_ADDED EBITDA EBIT EQUITY`;
  - `lower_is_favourable`: `FIN_DEBT PFN`.

  Parametro per soggetto `p` (ratio, `0 < p ≤ 10`).
- Input: `M` in *t−1* e *t*. Derivato `DELTA_REL:M = (V_t − V_{t−1}) / V_{t−1}` (§6).
- Bloccanti: `insufficient_history` (`t = 0`), `analysis_blocked`, `variant_mismatch`, `period_length_differs` (classe `flow`), `input_not_computable`, `non_positive_base` (`V_{t−1} ≤ 0`, AR-11).
- Scatta se `−DELTA_REL > p` (`higher_is_favourable`) oppure se `DELTA_REL > p` (`lower_is_favourable`).

**Esempio** (REVENUE, `p` = 0.20): 2023 = 1000000.00, 2024 = 750000.00, entrambi di 12 mesi.
- `DELTA_REL:REVENUE` = `-0.25`; poiché 0.25 > 0.20 → triggered, attention.
- Se il 2024 fosse un esercizio di 184 giorni: `not_evaluable` [`period_length_differs`].
- Con il soggetto `PFN` e PFN 2023 = -50000.00 (liquidità netta): `not_evaluable` [`non_positive_base`].
- Con il soggetto `PFN` (`p` = 0.20), PFN 2023 = 400000.00 e 2024 = 520000.00: `DELTA_REL` = `0.3` > 0.20 → triggered (verso `lower_is_favourable`).

#### DET-04 — Calo dell'EBITDA margin oltre *p* punti

- Input: `EBITDA_MARGIN` in *t−1* e *t*. Parametro `p` (ratio in frazione: 0.03 = 3 punti percentuali; `0 < p ≤ 1`).
- Derivato `DET-04.DECLINE = EBITDA_MARGIN_{t−1} − EBITDA_MARGIN_t`.
- Bloccanti: `insufficient_history`, `analysis_blocked`, `variant_mismatch` (variante `ebitda`), `input_not_computable`. Classe `normalized`: la durata non blocca.
- Scatta se `DET-04.DECLINE > p`.

**Esempio** (`p` = 0.03): `EBITDA_MARGIN` 2023 = 0.12, 2024 = 0.085. `DET-04.DECLINE` = `0.035` > 0.03 → triggered, info.

### 13.5 Regole di coerenza

#### COE-01 / COE-02 — Crediti commerciali o rimanenze che crescono più dei ricavi

| ID | Input (*t−1*, *t*), in ordine |
|---|---|
| COE-01 | `TRADE_RECEIVABLES`, `REVENUE`; ausiliario: lineage di `DSO` (solo per `parameter_differs`) |
| COE-02 | `INVENTORIES`, `REVENUE` |

- Parametro `p` (ratio, `0 < p ≤ 10`; 0.20 = 20 punti percentuali).
- Derivati, in ordine di calcolo:
  - `g_X = (X_t − X_{t−1}) / X_{t−1}`;
  - `g_R = (REVENUE_t − REVENUE_{t−1}) / REVENUE_{t−1}`;
  - `GAP = g_X − g_R`.
- Bloccanti:
  - `insufficient_history`, `analysis_blocked`;
  - `variant_mismatch`, su ciascun input;
  - `period_length_differs`, su `REVENUE`;
  - `input_not_computable`;
  - `non_positive_base`, una motivazione per input, se `X_{t−1} ≤ 0` e/o `REVENUE_{t−1} ≤ 0`.
- Scatta se `GAP > p`.
- [L] `TRADE_RECEIVABLES` include l'IVA e la quota oltre l'esercizio (`fs-1.1.0` §13), `REVENUE` no. Il confronto tra tassi di crescita è indipendente dall'IVA solo se l'aliquota media è costante.
- **COE-01, avviso IVA** (review R-05, AR-18 modificata): si confrontano le voci `param:vat_rate` del lineage di `DSO` di `a_{t−1}` e `a_t`. Se sono diverse, o presenti in una sola delle due analisi, si aggiunge `parameter_differs` con `ref` = [`metric:DSO@<a_{t−1}>`, `metric:DSO@<a_t>`, `param:vat_rate`]. Se `DSO` è `not_computable` in entrambe senza `vat_rate`, non c'è avviso: il lineage non dice nulla sull'IVA. L'ausiliario non blocca mai la regola.

**Esempi** (`p` = 0.20): REVENUE 2023 = 1000000.00, 2024 = 1050000.00 (`g_R` = 0.05).
- COE-01: `TRADE_RECEIVABLES` da 200000.00 a 260000.00. `g_X` = 0.3, `GAP` = 0.25 > 0.20 → triggered, info.
- COE-02: `INVENTORIES` da 150000.00 a 165000.00. `g_X` = 0.1, `GAP` = 0.05 → not_triggered.

#### COE-03 / COE-04 / COE-05 — Variazione dei giorni medi oltre *n* giorni

| ID | Input (*t−1*, *t*) |
|---|---|
| COE-03 | `DSO` |
| COE-04 | `DIO` |
| COE-05 | `DPO` |

- Parametro `n` (days, `0 < n ≤ 365`). Derivato `DELTA_ABS:<M>` = `V_t − V_{t−1}`.
- Bloccanti: `insufficient_history`, `analysis_blocked`, `variant_mismatch`, `input_not_computable`. Classe `normalized`: il motore usa `DAYS_FACTOR`.
- Scatta se `|DELTA_ABS| > n`, in entrambe le direzioni: è un'anomalia di coerenza, non un peggioramento.
- Avviso tipico: `parameter_differs` se `param:vat_rate` cambia tra gli esercizi (DSO, DPO).

**Esempi** (`n` = 30):
- COE-03: DSO da 60 a 95.5. `DELTA_ABS` = 35.5 → triggered, info.
- COE-04: DIO da 40 a 45. `DELTA_ABS` = 5 → not_triggered.
- COE-05: DPO da 90 a 58, con `param:vat_rate` 0.22 nel 2023 e 0.10 nel 2024. `DELTA_ABS` = -32 → triggered, info. `reasons` = [`parameter_differs` ([`metric:DPO@<a_2023>`, `metric:DPO@<a_2024>`, `param:vat_rate`]), `illustrative_policy`].
- COE-05 con `DPO` 2024 `not_computable` per costi per materie, servizi e godimento di beni di terzi nulli: `not_evaluable` [`input_not_computable`; engine `zero_denominator`]. Il messaggio del motore copiato è "Indicatore non calcolabile: gli acquisti è pari a zero." (vedi §14.5 per il controllo dei termini).

## 14. Messaggi da template (FR-INT-08)

### 14.1 Composizione di `message_it` (review R-01)

`message_it = PREFISSO + TESTA + CORPO + CODA + SUFFISSO`, concatenati senza separatori aggiuntivi:

| Parte | Testo esatto | Quando |
|---|---|---|
| PREFISSO | `[{rule_id} v{rule_version} · {rule_set}] ` (il punto è U+00B7) | sempre |
| TESTA | `Esercizio chiuso il {fine_esercizio}. ` | sempre |
| CORPO | template dell'appendice B per regola ed esito; per `not_evaluable` il template comune B.3 | sempre |
| CODA | ` Parametro dalla policy {policy_ref} ({provenienza}).` | **solo** per regole con parametri (LIV, DET, COE) ed esito `triggered` o `not_triggered`; mai per FAT né per `not_evaluable` |
| SUFFISSO | ` Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` | se e solo se tra le motivazioni c'è `illustrative_policy` |

- `{policy_ref}`: `forge-illustrative@rs-1.0.0` per la policy illustrativa; per una policy di tenant `«{nome}» versione {version}`, con il nome validato in §12.1.7.
- `{provenienza}`: etichetta del `kind` del parametro usato (ogni valutazione usa un solo parametro):
  - `client_policy` → "policy del cliente";
  - `sector_reference` → "riferimento di settore dichiarato dal cliente";
  - `professional_judgement` → "giudizio professionale";
  - `forge_illustrative` → "valore illustrativo Forge".
- `template_id` = `<rule_id>.<outcome>.v<rule_version>`; per `not_evaluable` = `common.not_evaluable.v1`.

### 14.2 Segnaposto (review R-06)

Sono ammessi **solo**:
- valori calcolati dal motore o da questo documento;
- parametri della policy;
- metadati dell'analisi (data di fine esercizio, nome della variante) e della policy.

Non c'è testo libero generato, né dati di altre entity. I nomi degli indicatori sono il `name_it` del registry di `fs-1.1.0` (appendice A.1), usati invariati.

| Segnaposto | Contenuto | Forma (§14.3) | Segno |
|---|---|---|---|
| `{fine_esercizio}`, `{data}`, `{data_prec}` | `period_end` dell'analisi | data | — |
| `{nome}`, `{nome_x}`, `{nome_ricavi}`, `{nome_utile}`, `{nome_flusso}` | `name_it` di A.1 | testo | — |
| `{valore}`, `{valore_prec}`, `{valore_utile}`, `{valore_flusso}`, `{valore_interruzione}` | valore del motore | unità dell'indicatore | solo meno |
| `{soglia}` | parametro | unità del parametro | solo meno |
| `{soglia_pp}` | parametro `p` × 100 | punti, 2 decimali | nessuno |
| `{k}` | parametro `k` | count | — |
| `{variazione_rel}` | `DELTA_REL` | ratio (%) | sempre |
| `{variazione}` | `DELTA_ABS` | unità dell'indicatore | sempre |
| `{calo_pp}` | `DET-04.DECLINE` × 100 | punti, 2 decimali | nessuno (> 0 quando scatta) |
| `{variazione_pp}` | `(m_t − m_{t−1})` × 100 | punti, 2 decimali | sempre |
| `{g_x}`, `{g_r}` | `g_X`, `g_R` | ratio (%) | sempre |
| `{gap_pp}` | `GAP` × 100 | punti, 2 decimali | sempre |
| `{elenco}` | voci `gg/mm/aaaa: valore` in ordine cronologico, separate da `; ` | data e unità dell'indicatore | solo meno |
| `{variante_dscr}`, `{variante_ebitda}` | valore della chiave di variante (`dscr_historical`, …) | testo | — |
| `{nome_regola}` | `name_it` della regola (A.2) | testo | — |
| `{motivi}` | §14.4 | testo | — |

"Sempre": `+` se il valore presentato è > 0, `-` se < 0, nessun segno se è 0. "Solo meno": `-` se < 0, altrimenti nessun segno. "Nessuno": valore assoluto, senza segno. Il segno si decide sul valore **già arrotondato e canonicalizzato**, quindi un valore che si arrotonda a zero si presenta come `0,00`, senza segno.

### 14.3 Formattazione deterministica dei numeri

Procedura:
1. Arrotondamento `ROUND_HALF_EVEN` con `quantize`, in un contesto locale di precisione 40, solo per la presentazione.
2. Canonicalizzazione `+ 0`.
3. Separatore decimale `,`, separatore delle migliaia `.`, segno meno ASCII `-`, segno più `+`.

| Forma | Regola | Esempio |
|---|---|---|
| ratio (%) | `× 100`, 2 decimali, suffisso `%` | 0.9375 → `93,75%` |
| punti | `× 100`, 2 decimali, senza suffisso (il template dice "punti percentuali" o "punti") | 0.035 → `3,50` |
| multiple | 2 decimali, suffisso `x` | 0.9375 → `0,94x` |
| days | 1 decimale, suffisso ` giorni` | 95.5 → `95,5 giorni` |
| months | 1 decimale, suffisso ` mesi` | 12 → `12,0 mesi` |
| eur | 0 decimali, suffisso ` €` | -42000.00 → `-42.000 €`; -0.00 → `0 €` |
| count | intero, senza separatori | `3` |
| data | `gg/mm/aaaa` | `31/12/2024` |

**Disambiguazione.** Ogni regola con parametri dichiara la coppia confrontata (appendice B.2, colonna "Coppia"). Se i due valori esatti, in valore assoluto, sono diversi ma la loro forma presentata coincide, entrambi si ripresentano con decimali crescenti (+1 alla volta, fino a 10 decimali nella forma) finché le forme differiscono. Esempio: `CURRENT_RATIO` = 0.9999 e `min` = 1.00 danno `0,9999x` e `1,0000x`. Se coincidono ancora a 10 decimali si presentano a 10 decimali. L'esito dipende sempre dal confronto esatto, mai dalla forma presentata.

### 14.4 Template comune di `not_evaluable` (appendice B.3)

CORPO = `La regola «{nome_regola}» non è valutabile. Motivi: {motivi}.`, con un'eccezione:
- `{motivi}` è il concatenamento dei `message` delle motivazioni bloccanti, nell'ordine di §4.4, comprese quelle copiate dal motore, separati da uno spazio;
- poiché ogni `message` termina con un punto, il `.` finale del CORPO non si aggiunge se `{motivi}` termina già con `.`.

### 14.5 Termini vietati (review R-08, R-22; AR-07 modificata)

Un test (M2b.2) controlla:
- i **testi italiani** del registry di `rs-1.0.0`: nomi e definizioni delle regole, template, messaggi delle motivazioni `rs`, etichette di severità e di provenienza;
- i nomi degli indicatori di A.1;
- i nomi delle policy, i `provenance.source` e i `sector_label` (alla creazione, §12.1.7, §12.2);
- tutti i `message_it` dei golden, **esclusi** i segmenti copiati dai messaggi del motore.

Prima del controllo il testo è normalizzato:
1. Unicode NFKC;
2. apostrofi tipografici (U+2018, U+2019, U+02BC) → `'`;
3. minuscole;
4. rimozione delle didascalie civilistiche ammesse, elencate in A.3.

Espressioni vietate, sempre a inizio di parola:
- `\binsolvenz`, `\binsolvent`, `\bcrisi d'impresa`, `\bdefault\b`, `\brating\b`, `\bmerito creditizio`, `\bfalliment`;
- `\braccomand`, `\bconsigli`, `\bsuggeri`;
- `\ballerta`, `\ballarm`, `\bcontinuità aziendale`, `\bsolvibil`, `\bdissest`;
- forme verbali e operative: `\bvend(ere|o|i|e|a|ete|ono|iamo)\b`, `\bvendita di\b`, `\bacquist(are|o|a|ate|ano|iamo|ino)\b`;
- `\bstrument\w* finanziar`;
- lessico del punteggio e del giudizio (V-08): `\bcrisi\b`, `\bpunteggi(o)?\b`, `\bscor(e|ing)\b`, `\bgraduatori`, `\bclassific(a|he)\b`, `\baffidabil`, `\bbancabil`, `\binvestir`.

Forme escluse di proposito, perché colpirebbero testi legittimi: `giudizi` (l'etichetta di provenienza «giudizio professionale»), `invest` («capitale investito» nei nomi di `ROI` e `ROIC`), `punteggi` senza fine di parola («punteggiatura») e `classific` senza fine di parola («classificazione» delle voci di bilancio). `\bcrisi\b` comprende anche «crisi d'impresa».

Restano ammessi i sostantivi contabili ("vendite", "acquisti") e i codici macchina: un ID del motore come `CF_OPERATING` contiene `RATING`, ma solo come sottostringa.

**Messaggi del motore esclusi** (review R-08): i messaggi delle motivazioni `engine` sono testo normativo di `fs-1.1.0`. Si possono cambiare solo con un nuovo formula set, e sono fatti descrittivi già sottoposti alla review del motore. Per questo:
- sono esclusi dal test di `rs`;
- il codice del motore non viene modificato.

Il caso noto è il messaggio di `DPO` con denominatore nullo ("gli acquisti"), coperto dal golden GI-05. Un test separato elenca i messaggi del motore che contengono termini dell'elenco: oggi nessuno, perché "acquisti" è un sostantivo ammesso. Una nuova occorrenza va valutata al prossimo formula set.

## 15. Schema di output

### 15.1 `intelligence_value` (review R-24)

Campi:
- `result_id`, `entity_id`, `analysis_id`, `period_end`: attribuzione secondo la tabella seguente (V-03);
- `status`, `value_exact` (testo, NULL se `not_computable`), `unit`;
- `reasons[]` (§4.3, §4.5);
- `inputs[]`: ogni elemento è `{kind: "metric", analysis_id, metric_id, value_exact}` oppure `{kind: "result", analysis_id, result_id, value_exact}`, nell'ordine di lettura, senza ripetizioni. Per `TREND.*` i valori di `M` della serie in ordine cronologico; per `CMP.DIFF_REF:M@e` `m(e)` poi `m(r)`; per `CMP.MEDIAN:M` i valori dei membri inclusi, nell'ordine della richiesta.

**Attribuzione** (V-03):

| Risultati | `entity_id` | `analysis_id` e `period_end` | Forma di `result_id` |
|---|---|---|---|
| `DELTA_*`, `BRIDGE*`, `VOLMARGIN.*`, `SHAPLEY.*` | entity della serie | esercizio *t* della coppia | `DELTA_ABS:M`, `BRIDGE:<codice>`, … |
| `DUPONT3.*`, `DUPONT5.*`, `ROI2.*` | entity della serie | l'esercizio scomposto | `DUPONT3.NM`, … |
| `TREND.*` | entity della serie | ultima analisi `a_{T−1}` | `TREND.SLOPE:M` |
| `CMP.VALUE`, `CMP.DIFF_REF` | entity `e` | analisi di `e` | `CMP.VALUE:M@<entity_id>` |
| `CMP.MEDIAN` | entity di riferimento | analisi `r` | `CMP.MEDIAN:M` |

`analysis_id` non è mai NULL. In un'esecuzione la coppia (`result_id`, `analysis_id`) è unica: con `run_id` è la chiave primaria di `intelligence_value` (DATABASE_SCHEMA §6bis).

Esempio (`SHAPLEY.DUPONT3.EM`, E-10a):

```json
{
  "result_id": "SHAPLEY.DUPONT3.EM",
  "entity_id": "<alfa>",
  "analysis_id": "<a_2024>",
  "period_end": "2024-12-31",
  "status": "ok",
  "value_exact": "0.04747916666666666666666666667",
  "unit": "ratio",
  "reasons": [],
  "inputs": [
    {"kind": "metric", "analysis_id": "<a_2023>", "metric_id": "ROE", "value_exact": "0.2"},
    {"kind": "metric", "analysis_id": "<a_2024>", "metric_id": "ROE", "value_exact": "0.225"},
    {"kind": "result", "analysis_id": "<a_2023>", "result_id": "DUPONT3.NM", "value_exact": "0.08"},
    {"kind": "result", "analysis_id": "<a_2023>", "result_id": "DUPONT3.AT", "value_exact": "1.25"},
    {"kind": "result", "analysis_id": "<a_2023>", "result_id": "DUPONT3.EM", "value_exact": "2"},
    {"kind": "result", "analysis_id": "<a_2024>", "result_id": "DUPONT3.NM", "value_exact": "0.075"},
    {"kind": "result", "analysis_id": "<a_2024>", "result_id": "DUPONT3.AT", "value_exact": "1.2"},
    {"kind": "result", "analysis_id": "<a_2024>", "result_id": "DUPONT3.EM", "value_exact": "2.5"}
  ]
}
```

`inputs` di un φ_i: i due valori di `V` del motore, poi tutti i fattori di *t−1* e di *t*, perché `v(S)` li usa tutti.

### 15.2 `rule_evaluation`

```json
{
  "rule_id": "LIV-01",
  "rule_version": 1,
  "rule_set": "rs-1.0.0",
  "subject": null,
  "entity_id": "<alfa>",
  "analysis_id": "<a_2024>",
  "period_end": "2024-12-31",
  "outcome": "triggered",
  "severity": "attention",
  "inputs": [{"analysis_id": "<a_2024>", "metric_id": "CURRENT_RATIO", "period_end": "2024-12-31", "status": "ok", "value_exact": "0.9375"}],
  "derived": [],
  "parameters": [{"name": "min", "value": "1.00", "unit": "multiple", "illustrative": true,
                  "provenance": {"kind": "forge_illustrative", "source": "Valore illustrativo Forge per test e dimostrazione; non deriva da norme, principi contabili o studi."}}],
  "reasons": [{"code": "illustrative_policy", "source": "intelligence", "ref": [],
               "message": "Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi."}],
  "template_id": "LIV-01.triggered.v1",
  "message_it": "[LIV-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di disponibilità (current ratio): 0,94x, inferiore al minimo di 1,00x. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi."
}
```

`subject` è l'ID dell'indicatore per DET-02 e DET-03, altrimenti `null`.

Ordine delle valutazioni in un'esecuzione:
1. regole nell'ordine del registry (LIV-01…LIV-06, FAT-01…FAT-04, DET-01…DET-04, COE-01…COE-05);
2. soggetti nell'ordine della policy;
3. esercizi in ordine cronologico.

Nessun campo aggregato (conteggi per severità o per esito, punteggi) nell'output dell'API. L'esecuzione espone `disabled_rules` (§12.1.6).

**Anche la UI** (V-18, criterio di accettazione di M2b.5) non mostra conteggi o totali di valutazioni per severità o per esito, indicatori sintetici, colori o icone riassuntivi di un'entity o di un'esecuzione, e non ordina entity o valutazioni per severità. Le valutazioni si elencano nell'ordine sopra; i filtri per regola, esito o severità sono ammessi, senza conteggi.

Lineage completo: `rule_evaluation.inputs` → `metric_value (analysis_id, metric_id)` → `metric_value.inputs` → `line_item_value.source_ref` (cella o concetto XBRL).

## 16. Versionamento, impronta e golden test

1. `RULE_SET = "rs-1.0.0"`. `RULE_SET_DIGEST` è lo SHA-256 del JSON canonico (chiavi ordinate) del registry, che comprende:
   - le regole: id, versione, nomi, famiglia, input, parametri con unità e dominio, soggetti ammessi, definizione testuale, template;
   - i codici di motivazione con i messaggi e il formato dei `ref`;
   - le tabelle delle classi (§5.2), delle direzioni (§11) e dei nomi (A.1), `METHOD_PARAMS` (§5.4);
   - i formula set compatibili, la policy illustrativa, le regole di formattazione (§14.3) e l'elenco dei termini vietati (§14.5).
2. `backend/src/forge/finance/intelligence/FINGERPRINTS.json` contiene lo SHA-256 dei sorgenti del pacchetto e del digest, con un test equivalente a FE-13. Aggiornare l'impronta **senza** cambiare `RULE_SET` è ammesso solo per modifiche che non cambiano alcun risultato, dimostrate dai golden invariati e motivate nel commit.
3. **Bump di versione.** Ogni modifica del registry cambia il digest e richiede una nuova versione:
   - **MAJOR** (`rs-2.0.0`):
     - a parità di analisi e policy può cambiare un esito, un valore, l'ordine o il `ref` delle motivazioni, o il dominio di un parametro;
     - viene rimossa una regola;
     - cambia la tabella delle direzioni, delle classi o di `METHOD_PARAMS`.
   - **MINOR** (`rs-1.1.0`):
     - nuova regola, nuovo soggetto ammesso, nuova scomposizione, nuovo formula set compatibile;
     - cambia il testo di un template, di un nome o di un messaggio: cambiano `message_it` e quindi `results_hash`, non gli esiti.

     La `version` della regola modificata aumenta di 1.
   - **PATCH**: non si usa per il registry.

   Per ogni bump: prima questo documento (nuovo file `RULES_rs-<x>.md`), poi il codice; CHANGELOG; golden rigenerati dal riferimento indipendente, con motivazione.
4. **Fixture dei golden** (review R-12). Ogni GI-xx è un file JSON congelato e versionato in `backend/tests/finance/golden_intelligence/fixtures/GI-xx.json` (accanto ai golden del motore; gli attesi in `expected/`), con:
   - `fixture`, `formula_set`;
   - `analyses[]`: ognuna con `analysis_id`, `entity_id`, `period_start`, `period_end`, `blocked`, `current_snapshot_id`, `prior_snapshot_id`, `parameters` (forma canonica di `analysis_run.parameters`, §5.5) e `results`; ogni risultato ha `status`, `value_exact`, `unit`, `variants`, `reasons` (`code`, `message`) e `inputs` (`ref`, `period`, `value`), come in `metric_value`;
   - `requests[]`: le richieste di esecuzione, nella forma canonica di §5.5, ognuna con un `request_id` del fixture;
   - `policies[]`: le policy dei tenant usate, in forma §12.2 con `name` e `version`.

   Gli identificativi sono stringhe `FORGE-TEST-GIxx-…`.

   I fixture si generano **una volta** dai prospetti sintetici con il motore `fs-1.1.0` e si congelano; i prospetti sono nello stesso file (`statements`). Un test di M2b.3 riesegue il motore sui prospetti e verifica che i risultati coincidano con quelli congelati, campo per campo. Fixture costruiti a mano (es. analisi bloccate o casi di contratto) sono marcati `"synthetic_view": true` e il test li salta. Il riferimento in `Fraction` legge **solo** i fixture e questo documento.
5. **Golden GI-01…GI-08** (M2b.3, entity sintetiche `FORGE-TEST-`). Il riferimento in `Fraction` è scritto **solo** da questo documento, da un agente che non legge il pacchetto.

   Il confronto riguarda:
   - per ogni regola × soggetto × entity × esercizio: stesso `outcome`, stessa `severity`, **stessa sequenza** di (`code`, `source`, `ref`, `message`) delle motivazioni, stesso `message_it`;
   - per ogni `intelligence_value`: stesso `status`, stessa sequenza di motivazioni e `|valore − riferimento| ≤ 1e-9`.

   I dataset evitano valori a meno di `1e-20` da una soglia o da un punto di arrotondamento della presentazione. Sono ammessi solo i casi di uguaglianza esatta rappresentabile in Decimal senza arrotondamento: per esempio `CURRENT_RATIO` = `1` con attivo e passivo correnti uguali, ma non `1/3` (review R-27, AR-15).

   Copertura minima:

| Golden | Contenuto |
|---|---|
| GI-01 | serie di 4 esercizi di 12 mesi: tutte le regole con esiti misti; trend; DuPont 3/5, ROI2, Shapley a 3, 5 e 2 fattori; VOLMARGIN; LIV-06 con valore |
| GI-02 | esercizio breve nella serie: `annualized`, `period_length_differs`, DuPont annualizzato (E-09b); esercizi di 12 mesi di 365 e 366 giorni (equivalenti) |
| GI-03 | varianti diverse (`variant_mismatch`, compreso `average` e DSCR con `ebitda` diverso, AR-20) e parametri di metodo diversi (`parameter_differs`, anche transitivo, es. `nopat_tax_rate` su `ROIC`; COE-01 con `vat_rate` dal lineage di `DSO`, anche con `vat_rate` nullo in un esercizio, trattato come assente, V-09) |
| GI-04 | analisi bloccata nella serie (`analysis_blocked`), anche con `t = 0` (prevale `insufficient_history` nelle regole non iterative; DET-01 con `t = 0` e `a_0` bloccata dà `analysis_blocked`, V-04); `prior_snapshot_differs` e `prior_snapshot_id` NULL |
| GI-05 | schema abbreviato: indicatori `not_computable` del motore propagati; DSCR con `missing_parameter` e `dscr_forward_12m_budget` (`requires_forecast_module`); ICR con oneri finanziari nulli; DPO con denominatore nullo (messaggio del motore "gli acquisti") |
| GI-06 | EBT ed EBIT negativi (`sign_not_interpretable`), denominatori nulli (`zero_denominator`), ponti dell'EBITDA nelle tre varianti, con `-0.00` canonicalizzato |
| GI-07 | gruppo di 5 entity: membro `not_computable`, mediana pari e dispari, esercizi con chiusure diverse (`period_differs`), attribuzione di `CMP.*` (§15.1), riferimento `not_computable` (escluso dalla mediana) |
| GI-08 | valori esattamente sulle soglie (l'uguaglianza non scatta), disambiguazione della presentazione, policy di cliente contro illustrativa, regole disattivate (`disabled_rules`), `PFN_EBITDA` con `negative_denominator` in LIV-05, DELTA e TREND; DET-03 su soggetti `lower_is_favourable` |

6. **Riproducibilità**: rieseguire un'esecuzione (stesse analisi, stessa versione di policy, stesso `RULE_SET`) produce lo stesso `results_hash`. È lo SHA-256 del JSON canonico (chiavi ordinate, separatori compatti, UTF-8 senza escape dei caratteri non ASCII) dell'oggetto `{"evaluations": […], "values": […]}` (V-10):
   - `values`: le righe `intelligence_value` nella forma di §15.1, ordinate per:
     1. famiglia, nell'ordine `DELTA_ABS`, `DELTA_REL`, `TREND.SLOPE`, `TREND.WORSENING_RUN`, `CMP.VALUE`, `CMP.DIFF_REF`, `CMP.MEDIAN`, `DUPONT3`, `DUPONT5`, `ROI2`, `BRIDGE`, `VOLMARGIN`, `SHAPLEY.DUPONT3`, `SHAPLEY.DUPONT5`, `SHAPLEY.ROI2`;
     2. posizione dell'indicatore `M` in `metrics` della richiesta (0 per i risultati senza `M`);
     3. posizione della componente nell'ordine delle tabelle di §9 e degli ID di §10.2 (per `BRIDGE`: voci nell'ordine della tabella dei pesi, poi `ADJUSTMENTS`, poi `RESIDUAL`; ogni `RESIDUAL` o `CHECK` per ultimo);
     4. posizione dell'analisi di attribuzione (§15.1): indice nella serie oppure nella richiesta;
   - `evaluations`: le `rule_evaluation` nella forma di §15.2, nell'ordine di §15.2.

## 17. Non obiettivi

- **Nessuna previsione**: niente forecast, budget, DSCR prospettico né estrapolazione del trend. La pendenza di §7 descrive il passato e non si proietta (M5).
- **Nessuna raccomandazione** su strumenti finanziari (azioni, obbligazioni, fondi) né su azioni da intraprendere; nessun consiglio di investimento (CLAUDE.md §2.12, FR-AI-06).
- **Nessun calcolo o testo da LLM**: valori, esiti e messaggi sono deterministici. L'assistente (M6) potrà solo citare valutazioni salvate.
- **Nessun giudizio** di insolvenza, crisi d'impresa, continuità aziendale o merito creditizio. Sono esclusi gli indici di allerta CNDCEC, lo Z-Score, l'EM-Score, il rating MCC e qualunque verifica degli artt. 2446–2447 o 2086 c.c.
- **Nessun punteggio, aggregato o graduatoria** tra regole o tra entity, né nell'API né nella UI (§15.2, V-18).
- Sono esclusi anche (M2B_PROPOSAL §3.2):
  - benchmark esterni di settore (FR-FIN-12);
  - anomaly detection statistica o ML e CAGR;
  - confronti tra tenant;
  - notifiche e valutazione automatica alla conferma di uno snapshot.
- Nessuna modifica dei valori di `fs-1.1.0` e nessuna correzione dei dati: un input non disponibile resta tale.

## 18. Ambiguità aperte

Ogni AR riporta l'esito della review indipendente del 2026-12-08. "Accettata" significa che la scelta provvisoria è normativa per `rs-1.0.0`. Restano aperte per la revisione professionale (D-M2b-5) o per il parere legale M7 dove indicato.

| ID | Ambiguità | Scelta in `rs-1.0.0` | Esito della review e risoluzione | Chi decide in via definitiva |
|---|---|---|---|---|
| AR-01 | Valori della policy illustrativa (§12.3): nessuna norma o principio OIC li fissa, la prassi bancaria non è documentata nel repository, non sono differenziati per settore | Valori illustrativi marcati in ogni parametro e messaggio; mai usati senza scelta esplicita | **Accettata**, con estensione della marcatura alla severità (`illustrative_policy` su ogni esito valutato, R-07, §12.3) | Revisione professionale |
| AR-02 | Tabella delle direzioni (§11): un current ratio molto alto o una PFN negativa non sono necessariamente "favorevoli"; DPO escluso | Convenzione di lettura dichiarata, solo per DET-02, DET-03 e `WORSENING_RUN` | **Accettata** | Revisione professionale |
| AR-03 | La tolleranza assoluta 1e-20 della proposta non è raggiungibile a precisione 28 per importi in euro grandi | `1e-20 × max(1, M)` (§2.8) | **Accettata**; il vincolo Shapley include gli scarti CHECK (R-17, §10.3.5) | — (chiusa) |
| AR-04 | Variante `average` diversa nella prima coppia di una serie rende `not_computable` i confronti di ROE, ROI, ROA, ROIC e delle scomposizioni | `variant_mismatch` rigoroso | **Accettata**; la UI spiega che la prima coppia richiede un'analisi con esercizio precedente (M2b.5) | — (chiusa) |
| AR-05 | Motivi del motore che impediscono la valutazione: `not_burning_cash` (CASH_RUNWAY non definita perché i flussi non sono negativi), `zero_denominator` per ICR con oneri finanziari nulli e `non_positive_cash` (disponibilità liquide non positive: condizione **sfavorevole**, review R-26) | `not_evaluable` con la motivazione del motore, senza deduzioni fuori dal motore | **Accettata**, testo corretto su `non_positive_cash`; una regola di fatto "disponibilità liquide non positive" è candidata per `rs-1.1.0` (AR-21) | — (chiusa per rs-1.0.0) |
| AR-06 | La proposta (§4.5) parla di voci "risolte con il `Resolver`"; la specifica le legge dal lineage salvato | Lettura dal lineage | **Accettata**, con test di contratto contro il `Resolver` su GD-01…GD-16 (§3.4) | — (chiusa) |
| AR-07 | I prefissi vietati `acquist` e `vend` colpivano termini contabili legittimi; il confronto per sottostringa colpiva ID del motore | — | **Modificata**: controllo a inizio parola sulle sole forme verbali e operative, più `strument* finanziar*`, con elenco ammesso di didascalie civilistiche (A.3), normalizzazione NFKC e apostrofi; messaggi del motore esclusi con motivazione (§14.5, R-08, R-22) | Parere legale M7 |
| AR-08 | Regole disattivate: nessuna `rule_evaluation` | Nessuna riga | **Accettata**; elenco `disabled_rules` nell'output e in UI (§12.1.6) | — (chiusa) |
| AR-09 | Le etichette di severità ("Informativa", "Attenzione", "Rilevante") possono essere lette come giudizi | Etichette neutre scelte dal cliente | **Accettata in via provvisoria**; la UI dichiara chi ha scelto la severità (§12.2) | Parere legale M7 |
| AR-10 | Confronto tra entity con date di chiusura diverse; mediana con esclusione dichiarata dei membri senza valore | Come §8 | **Accettata**; ambito di `period_differs` precisato (R-19, §8) | — (chiusa) |
| AR-11 | DET-03 non valuta transizioni da base negativa o nulla | `non_positive_base` | **Accettata**; variante assoluta da valutare in `rs-1.1.0` | Revisione professionale |
| AR-12 | FAT-01 non verifica gli artt. 2446–2447 c.c. né il patrimonio netto lordo dei crediti verso soci (`EQUITY` include SP.A, `fs-1.1.0` §13); FAT-02 include EBITDA = 0 | Fatti contabili con convenzioni dichiarate (`< 0`, `≤ 0`) | **Accettata**; il limite è mostrato anche in UI (§13.3) | Revisione professionale e parere legale M7 |
| AR-13 | Esercizi di 12 mesi di 365 e 366 giorni equivalenti; esercizi brevi solo con avvisi sugli indicatori annualizzati | Come §5.3 | **Accettata**; caso aggiunto a GI-02 (R-12) | — (chiusa) |
| AR-14 | `prior_snapshot_differs` è solo un avviso | Avviso | **Accettata**; caso NULL definito (R-15, §5.4) | — (chiusa) |
| AR-15 | Valori vicini a una soglia o a un punto di arrotondamento possono dare esiti o testi diversi tra Decimal e `Fraction` | I golden evitano questi casi | **Accettata** con la precisazione di R-27: solo uguaglianze esatte rappresentabili in Decimal senza arrotondamento (§16.5) | — (chiusa) |
| AR-16 | Trend di indicatori `normalized` su serie con esercizi annualizzati e non | Calcolato con `input_warning` | **Accettata** | Revisione professionale |
| AR-17 | Provenienza `forge_illustrative` aggiunta alle tre della proposta | Quarto valore riservato | **Accettata**, con vincolo DB (`CHECK`) e API che lo rifiutano nelle policy dei tenant (§12.2) | — (chiusa) |
| AR-18 | COE-01 confronta crediti (con IVA, incluse quote oltre l'esercizio) e ricavi (senza IVA): una variazione dell'aliquota media altera il divario | — | **Modificata** (R-05): `vat_rate` letto dal lineage di `DSO` delle due analisi come input ausiliario non bloccante; `parameter_differs` se diverso o presente in una sola (§13.5) | Revisione professionale (effetto dell'IVA) |
| AR-19 | Una `alert_evaluation` riguarda una sola entity | Una entity per esecuzione | **Accettata** | — (chiusa) |
| AR-20 | Chiavi di variante statiche per indicatore nel registry del motore (es. DSCR storico con `ebitda` e `pfn`): confronti rifiutati anche quando la chiave non è usata (review R-18) | Confronto dell'intera mappa `variants` [L] | Nuova (review); scelta prudente | Revisione al prossimo formula set |
| AR-21 | Disponibilità liquide non positive non hanno una regola propria: con `non_positive_cash` LIV-06 è solo `not_evaluable` (review R-26) | Nessuna regola in `rs-1.0.0` | Nuova (review); candidata per `rs-1.1.0` | Fondatore / revisione professionale |
| AR-22 | La chiusura transitiva dei parametri (§5.4) non segue gli input del periodo `prior`, perché il motore salva solo i risultati dell'esercizio corrente | [L] dichiarato | Nuova (revisione 1.1) | Revisione della specifica |
| AR-23 | Il controllo dei termini vietati sui testi liberi del cliente (`provenance.source`, `sector_label`, nome della policy) può rifiutare testi legittimi (es. una delibera che cita il «rating» di un fornitore) | Controllo applicato; il testo resta comunque marcato come «Testo del cliente» | Nuova (revisione 1.2, V-07) | Parere legale M7 |
| AR-24 | Mediana di un gruppo con l'analisi di riferimento bloccata: la comparabilità non è verificabile | `CMP.MEDIAN` `not_computable` [`analysis_blocked`] (§4.7) | Nuova (revisione 1.2, V-02) | Revisione della specifica |

## 19. Recepimento della review indipendente (2026-12-08)

| Rilievo | Risoluzione | Sezione |
|---|---|---|
| R-01 | Composizione esatta di `message_it`, regola della coda, segnaposto, template completi per regola × esito, nomi italiani di tutti gli ID ammessi dal registry | §14.1–§14.4, appendici A e B |
| R-02 | Formato canonico di `ref` (array di token), `ref` delle motivazioni del motore, deduplicazione sulla quaterna con `message`. Giudicato parziale dalla verifica; completato nella 1.2 (V-02) | §4.3, §4.4.6, §4.5, §4.7 |
| R-03 | `insufficient_history` prima di `analysis_blocked`, ovunque | §4.4, §13.1, GI-04 |
| R-04 | Tabella normativa fattore → motivazioni; annualizzazione da `ROA`; E-09b corretto | §9.1, §9.2, §10.2 |
| R-05 | Chiusura transitiva e `METHOD_PARAMS`; COE-01 con `vat_rate` dal lineage di `DSO` | §5.4, §13.5, AR-18 |
| R-06 | Canonicalizzazione `+ 0`, segni e zero per segnaposto, `{variazione_pp}` definito, disambiguazione oltre 10 decimali | §2.6, §14.2, §14.3 |
| R-07 | Motivazione `illustrative_policy` su ogni esito valutato con la policy illustrativa, anche FAT | §4.3, §12.3, §14.1 |
| R-08 | Messaggi del motore esclusi dal test con motivazione; caso DPO in GI-05; codice del motore invariato | §14.5, §16.5 |
| R-09 | Nomi dal registry di `fs-1.1.0`: `REVENUE` = "Ricavi delle vendite e delle prestazioni" (didascalia civilistica esatta della voce A.1) | A.1 |
| R-10 | `CURRENT_RATIO` = "Indice di disponibilità (current ratio)", come nel registry | A.1, A.2 |
| R-11 | Template `not_triggered` di DET-02 riscritto con la variazione di interruzione | B.2 |
| R-12 | Fixture JSON congelati con test di riproduzione dal motore; copertura GI estesa | §16.4, §16.5 |
| R-13 | `input_not_interpretable` per `negative_denominator` in DELTA, TREND, CMP | §4.3, §6, §7, §8 |
| R-14 | `T ≥ 2` per §6, `T ≥ 3` per §7, con `TREND.*` `not_computable` | §1.2, §5.1, §7 |
| R-15 | `prior_snapshot_id` NULL: nessun avviso | §5.4 |
| R-16 | Regola dell'uguaglianza limitata alle regole con parametri | §13.1 |
| R-17 | Vincolo Shapley `TOL(M) + |CHECK_{t−1}| + |CHECK_t|` | §10.3.5 |
| R-18 | Accettata come [L], AR-20 | §5.4 |
| R-19 | POST con scrittura e GET con lettura su ogni entity; ambito di `period_differs` | §8; PRODUCT_SPEC FR-INT-03 |
| R-20 | 422 `policy_entity_mismatch` | §12.1.4 |
| R-21 | Nome della policy validato alla creazione | §12.1.7, §14.5 |
| R-22 | Elenco esteso e normalizzazione NFKC e apostrofi | §14.5 |
| R-23 | `illustrative_policy` su ogni esito non `not_evaluable`; `DET-01.RUN` solo se l'esito è determinato | §13.1, §13.4 |
| R-24 | Esempio e schema di `intelligence_value` completi; unità di `TREND.SLOPE` | §2.5, §15.1 |
| R-25 | Presentazione in §10.4 allineata a §14.3 | §10.4 |
| R-26 | Testo di AR-05 corretto; AR-21 | §18 |
| R-27 | Uguaglianze esatte rappresentabili in Decimal | §16.5, AR-15 |
| R-28 | `traceability.csv`: virgolette sulla riga FE-M1, stato `not_started` per le righe M2b | `docs/traceability.csv` |
| R-29 | Tabelle pianificate in DATABASE_SCHEMA §6bis e piano GI in TEST_PLAN §2.2 e §3bis | `docs/DATABASE_SCHEMA.md`, `docs/TEST_PLAN.md` |
| R-30 | Codice `rs` rinominato `input_not_computable` | §4.3 |

## 20. Recepimento della verifica indipendente (2026-12-08)

La verifica della revisione 1.1 (`docs/security-reviews/M2b0-rules-spec-recheck-2026-12-08.md`) giudica risolti R-01 e R-03…R-30 e parziale R-02, completato qui con V-02. Tutti i numeri nuovi o modificati sono ricalcolati con `Decimal` a precisione 28.

| Rilievo | Severità | Risoluzione | Sezione |
|---|---|---|---|
| V-01 | Media | Regola unica di ordinamento delle motivazioni (codice, input dichiarato, ordine cronologico o di richiesta), senza eccezioni oltre alle regole iterative; input dichiarati per tipo di risultato; esempio E-04 con due esercizi e due codici. §7, §10.2 e DET-02 rinviano alla regola; tolto «dalla più recente alla meno recente» | §4.4.5, §4.6, E-04, §7, §10.2, §13.4 (DET-02) |
| V-02 | Media | Tabella codice → numero → `ref` per `DELTA_*`, `TREND.*`, `CMP.VALUE`, `CMP.DIFF_REF`, `CMP.MEDIAN`; `insufficient_history` con `T = 2` su `a_{T−1}`; `TREND.*` ereditano l'unione deduplicata delle motivazioni delle coppie; `CMP.VALUE` copia le motivazioni del motore con `ref` = [`metric:M@<a_e>`] (unica eccezione dichiarata); `members_excluded` e `period_differs` nell'ordine della richiesta; membri esclusi nella mediana; riferimento bloccato (AR-24) | §4.3, §4.4.5, §4.5, §4.7, §7, §8 |
| V-03 | Media | Attribuzione: `TREND.*` all'ultima analisi `a_{T−1}`; `CMP.VALUE` e `CMP.DIFF_REF` all'entity `e` e alla sua analisi, con suffisso `@<entity_id>`; `CMP.MEDIAN` all'entity e all'analisi di riferimento. `analysis_id` mai NULL; (`run_id`, `result_id`, `analysis_id`) resta chiave primaria, con la nota in DATABASE_SCHEMA | §7, §8, §15.1; DATABASE_SCHEMA §6bis |
| V-04 | Bassa | Eccezione dichiarata per DET-01 e DET-02 (ordine della procedura); esempio DET-01 con `t = 0` bloccata; caso in GI-04 | §4.4.1, §13.1, §13.4, §16.5; TEST_PLAN GI-04 |
| V-05 | Bassa | Elenco dei codici di errore (RFC 9457) della richiesta e della policy | §5.6, §12.1 |
| V-06 | Bassa | Chi crea, vede e usa le policy; 404 `policy_not_found` prima di 422 `policy_entity_mismatch`; ordine dei controlli; POST di confronto con sola lettura → 403, senza lettura → 404; filtro degli elenchi | §8, §12.1.4, §12.1.8; FR-INT-03, FR-INT-06; TEST_PLAN FI-10, FI-11 |
| V-07 | Bassa | `provenance.source` e `sector_label`: NFKC, lunghezze, divieto di caratteri di controllo, di formato e bidirezionali, termini vietati; in UI come «Testo del cliente», mai in `message_it` (AR-23) | §12.2, §14.5 |
| V-08 | Bassa | Termini aggiunti: `crisi`, `punteggio`, `score`/`scoring`, `graduatori-`, `classifica`, `affidabil-`, `bancabil-`, `investir-`; collisioni escluse dichiarate (`giudizi`, `invest`, «punteggiatura», «classificazione»). Controllo rieseguito: nessuna occorrenza nei testi `rs` | §14.5 |
| V-09 | Bassa | `param:<nome>` con valore nullo = assente; caso in GI-03 | §5.4, §16.5; TEST_PLAN GI-03 |
| V-10 | Bassa | `inputs` senza ripetizioni (ordine A.2, poi cronologico); `derived` vuoti con `not_evaluable`; ordine canonico dei valori in `results_hash` | §13.1, §13.4 (DET-02), §16.6 |
| V-11 | Bassa | Schema canonico della richiesta per i quattro `kind`, con esempi; `parameters` dei fixture = forma canonica di `analysis_run.parameters` | §5.5, §16.4 |
| V-12 | Info | Formula di §10.6 scritta come differenze di prodotti, cioè il calcolo che dà `…335` | §10.6 |
| V-13 | Info | `-` ASCII in tutti i valori letterali (45 sostituzioni, compresa la presentazione di E-07); il segno «−» resta negli operatori delle formule | §6, §7, §9.4, §10.4, §13.2–§13.5, §14.3 |
| V-14 | Info | Nota in M2B_PROPOSAL: la specifica prevale (tolleranza, termini vietati, EBT/EBIT); mappatura tra forma API della policy e colonne | M2B_PROPOSAL §4, §7, §9; DATABASE_SCHEMA §6bis |
| V-15 | Info | Frase sul precedente corretta (`closing_only` in entrambe: nessun avviso) | §5.4 |
| V-16 | Info | Controllo del `formula_set_digest` contro quello registrato per `fs-1.1.0` (422 `formula_set_mismatch`) | §3.3, §5.6 |
| V-17 | Info | Entity di riferimento rinominata `reference_entity_id` (analisi `r`), obbligatoria e senza default | §5.5, §8 |
| V-18 | Info | Divieto di aggregati esteso alla UI; criterio di accettazione di M2b.5 | §15.2, §17; TEST_PLAN FI-12 |

---

## 21. Chiarimenti dal confronto con il riferimento indipendente (2026-12-09)

Il pacchetto (M2b.1) e il riferimento in `Fraction` dei golden (M2b.3) sono stati scritti da agenti distinti, ciascuno solo da questa specifica. Sui dataset GI-01…GI-08 coincidono su 1.223 righe di `intelligence_value` su 1.232 (stesso stato, valore entro `1e-9`, stessa sequenza di motivazioni). Le 9 righe divergenti nascono tutte da C-05. I chiarimenti seguenti sono normativi; C-01…C-04 e C-06…C-13 fissano letture su cui le due implementazioni già coincidono o che la review indipendente del pacchetto (`docs/security-reviews/M2b1-package-review-2026-12-09.md`, P-02) ha chiesto di rendere esplicite.

| ID | Sezione | Chiarimento |
|---|---|---|
| C-01 | §5.4, §4.7 | `variant_mismatch` si verifica quando nessuna delle due analisi è bloccata, anche se il valore dell'indicatore non è calcolabile in una di esse: una coppia può avere sia `variant_mismatch` sia `input_not_computable`. |
| C-02 | §8, §4.7 | `period_differs` della mediana considera tutti i membri, esclusi e bloccati compresi; il `ref` li elenca tutti in ordine di richiesta. |
| C-03 | §9.2 | `NET_INCOME`, usato in `TAX_BURDEN`, è letto solo come valore e non è un input dichiarato: non porta motivazioni proprie. Se non è disponibile, `ROE` non è calcolabile e `DUPONT5.*` è già `not_computable` con `input_not_computable` su `ROE`. |
| C-04 | §9.4 | Con `variant_mismatch` sulla coppia, le righe `BRIDGE:<voce>` sono quelle della variante `ebitda` dell'esercizio più recente `a_t`, tutte `not_computable`. |
| C-05 | §9.5, §4.6, §4.7 | Nei ponti volume/margine i controlli di comparabilità della coppia si applicano a **ogni input dichiarato** (§4.6), con una motivazione per input (riga `VOLMARGIN.*` di §4.7). Esempio: con durate diverse, `period_length_differs` compare due volte, su `EBITDA` e su `REVENUE`, ordinate secondo §4.4.5. |
| C-06 | §16.6.3 | La posizione delle righe `BRIDGE:<voce>` segue l'ordine della tabella della variante `ebitda_reported` (le voci delle altre varianti ne sono una sottosequenza), poi `BRIDGE:ADJUSTMENTS`, poi `BRIDGE.RESIDUAL`. |
| C-07 | §8, §4.7 | Nella mediana la classe di durata si confronta per ogni membro `x ≠ r`, **esclusi e bloccati compresi**, come dice la riga `CMP.MEDIAN:M` di §4.7: la durata è nota anche per un'analisi bloccata, che è soltanto senza valori. Un membro di durata diversa rende quindi la mediana `not_computable` (`period_length_differs`) anche se è escluso: il gruppo richiesto non è omogeneo e l'utente deve correggere la richiesta. Le `variants` dei membri bloccati invece non si confrontano. |
| C-08 | §9.2 | Se `PRE_TAX_INCOME` o `EBIT` è zero, i fattori `INTEREST_BURDEN` o `TAX_BURDEN` non sono definiti: tutti i `DUPONT5.*`, compreso `DUPONT5.CHECK`, e gli `SHAPLEY.DUPONT5.*` sono `not_computable` con `zero_denominator` (§9.2, §4.3), con `ref` sull'input a zero. |
| C-09 | §9.4, §9.5, §4.6 | `BRIDGE:*`, `BRIDGE.RESIDUAL` e `VOLMARGIN.*` portano anche gli avvisi della coppia, come `DELTA_*`: `prior_snapshot_differs` [`analysis:a_t`] e `input_warning` per ogni input dichiarato con avviso del motore. |
| C-10 | §5.5, §5.6 | Richieste malformate, con i codici di §5.6, **mai** con 404:<br>• corpo che non è un oggetto, `kind` assente o non testuale → `unknown_kind`;<br>• elemento di `analysis_ids` non valido (C-11) → `missing_field`;<br>• `reference_entity_id` non valido → `reference_entity_invalid`;<br>• `policy` nulla, non oggetto o con `key`, `id` o `version` non validi → `policy_required`; `policy` senza `id` o `version` → `missing_field`;<br>• oltre 72 `metrics` → `metric_not_allowed`; oltre 5 `decompositions` → `decomposition_not_allowed`.<br>Soltanto una `key` ben formata ma sconosciuta dà 404 `policy_not_found`. I controlli vanno in quest'ordine:<br>1. il numero **massimo** di elementi, prima dei singoli elementi: 11 identificativi non validi danno `too_many_analyses`;<br>2. la validità dei singoli elementi;<br>3. il numero **minimo** di analisi (`insufficient_periods`): `trend` con un solo identificativo non valido dà `missing_field`;<br>4. i campi nell'ordine di §5.5;<br>5. per ultimi i controlli sui dati delle analisi (§5.6). |
| C-11 | §5.5 | Identificativi (`analysis_ids`, `reference_entity_id`, `policy.key`): testo non vuoto, al massimo 128 code point, senza caratteri Unicode di categoria C (controllo, formato e bidi compresi) né U+2028 e U+2029, senza normalizzazione. `policy.id` è un UUID; `policy.version` è un intero (non booleano) tra 1 e 2³¹−1. Gli elementi delle liste devono essere testi, quindi le strutture annidate sono rifiutate. |
| C-12 | §15.1 | `inputs` di un risultato elenca, in ordine di lettura, ogni valore del motore o valore derivato che il risultato legge, con `value_exact` nullo se non disponibile. |
| C-13 | §16 | Fino a M2b.2, `RULE_SET_DIGEST` copre solo le parti implementate in M2b.1. Cambierà quando entreranno regole, template, nomi, policy illustrativa, formattazione e termini vietati: `rs-1.0.0` non è ancora rilasciato. |

**Elenco unico delle letture.** Le letture dell'implementazione non scritte qui non sono normative. Ogni nuova lettura va aggiunta a questa tabella prima del codice (review M2b.1, P-02).

## Appendice A — Nomi (normativa)

### A.1 Nomi italiani degli indicatori ammessi come input o soggetto

Il nome è il `name_it` del registry di `fs-1.1.0` (`backend/src/forge/finance/engine/registry.py`), usato **invariato** in `{nome}`, `{nome_x}`, `{nome_ricavi}`, `{nome_utile}` e `{nome_flusso}`. Un cambio del `name_it` nel motore richiede un nuovo formula set e una nuova versione MINOR di `rs`.

| ID | `name_it` | Unità | Uso in `rs-1.0.0` |
|---|---|---|---|
| `CASH_CONVERSION_CYCLE` | Ciclo di conversione della cassa | days | DET-02 |
| `CASH_RATIO` | Indice di liquidità immediata (cash ratio) | multiple | DET-02 |
| `CASH_RUNWAY` | Autonomia di cassa | months | LIV-06, DET-02 |
| `CF_OPERATING` | Flusso di cassa della gestione operativa | eur | FAT-03, FAT-04 |
| `CURRENT_RATIO` | Indice di disponibilità (current ratio) | multiple | LIV-01, DET-02 |
| `DEBT_EQUITY` | Rapporto debiti finanziari / patrimonio netto | multiple | DET-02 |
| `DIO` | Giorni medi di giacenza delle rimanenze (DIO) | days | COE-04, DET-02 |
| `DPO` | Giorni medi di pagamento ai fornitori (DPO) | days | COE-05 |
| `DSCR` | Indice di copertura del servizio del debito (DSCR) | multiple | LIV-04, DET-02 |
| `DSO` | Giorni medi di incasso dai clienti (DSO) | days | COE-03, DET-02, ausiliario di COE-01 |
| `EBIT` | Risultato operativo (EBIT) | eur | DET-02, DET-03 |
| `EBIT_MARGIN` | EBIT margin | ratio | DET-02 |
| `EBITDA` | Margine operativo lordo (EBITDA) | eur | FAT-02, DET-02, DET-03 |
| `EBITDA_INTEREST_COVER` | Copertura degli oneri finanziari con l'EBITDA | multiple | DET-02 |
| `EBITDA_MARGIN` | EBITDA margin | ratio | DET-02, DET-04 |
| `EQUITY` | Patrimonio netto | eur | FAT-01, DET-02, DET-03 |
| `EQUITY_RATIO` | Indice di autonomia finanziaria | ratio | LIV-02, DET-02 |
| `FIN_DEBT` | Debiti finanziari | eur | DET-02, DET-03 |
| `ICR` | Copertura degli oneri finanziari (ICR) | multiple | LIV-03, DET-02 |
| `INVENTORIES` | Rimanenze | eur | COE-02 |
| `LEVERAGE` | Leva finanziaria | multiple | DET-02 |
| `NET_INCOME` | Utile (perdita) dell'esercizio | eur | FAT-04, DET-01 |
| `NET_MARGIN` | Margine netto | ratio | DET-02 |
| `PFN` | Posizione finanziaria netta | eur | DET-02, DET-03 |
| `PFN_EBITDA` | PFN / EBITDA | multiple | LIV-05, DET-02 |
| `PFN_EQUITY` | PFN / patrimonio netto | multiple | DET-02 |
| `QUICK_RATIO` | Indice di liquidità (quick ratio) | multiple | DET-02 |
| `REVENUE` | Ricavi delle vendite e delle prestazioni | eur | DET-02, DET-03, COE-01, COE-02 |
| `ROA` | Redditività dell'attivo (ROA) | ratio | DET-02 |
| `ROE` | Redditività del capitale proprio (ROE) | ratio | DET-02 |
| `ROI` | Redditività del capitale investito (ROI) | ratio | DET-02 |
| `ROIC` | Rendimento del capitale investito al netto delle imposte (ROIC) | ratio | DET-02 |
| `ROS` | Redditività delle vendite (ROS) | ratio | DET-02 |
| `TRADE_RECEIVABLES` | Crediti commerciali | eur | COE-01 |
| `VALUE_ADDED` | Valore aggiunto | eur | DET-02, DET-03 |

### A.2 Nomi delle regole e ordine degli input

| ID | `name_it` della regola | Input, nell'ordine di controllo |
|---|---|---|
| LIV-01 | Indice di disponibilità sotto il minimo | `CURRENT_RATIO`@t |
| LIV-02 | Indice di autonomia finanziaria sotto il minimo | `EQUITY_RATIO`@t |
| LIV-03 | Copertura degli oneri finanziari sotto il minimo | `ICR`@t |
| LIV-04 | Copertura del servizio del debito sotto il minimo | `DSCR`@t |
| LIV-05 | PFN / EBITDA sopra il massimo | `PFN_EBITDA`@t |
| LIV-06 | Autonomia di cassa sotto il minimo | `CASH_RUNWAY`@t |
| FAT-01 | Patrimonio netto negativo | `EQUITY`@t |
| FAT-02 | EBITDA non positivo | `EBITDA`@t |
| FAT-03 | Flusso di cassa della gestione operativa negativo | `CF_OPERATING`@t |
| FAT-04 | Utile positivo con flusso di cassa della gestione operativa negativo | `NET_INCOME`@t, `CF_OPERATING`@t |
| DET-01 | Perdite in esercizi consecutivi | `NET_INCOME`@t, @t−1, … (iterativa) |
| DET-02 | Peggioramento in variazioni consecutive | `M`@t−1, `M`@t, poi le coppie precedenti (iterativa) |
| DET-03 | Variazione relativa sfavorevole oltre il limite | `M`@t−1, `M`@t |
| DET-04 | Calo dell'EBITDA margin oltre il limite | `EBITDA_MARGIN`@t−1, `EBITDA_MARGIN`@t |
| COE-01 | Crediti commerciali in crescita più dei ricavi | `TRADE_RECEIVABLES`@t−1, @t, `REVENUE`@t−1, @t; ausiliario `DSO`@t−1, @t |
| COE-02 | Rimanenze in crescita più dei ricavi | `INVENTORIES`@t−1, @t, `REVENUE`@t−1, @t |
| COE-03 | Variazione dei giorni medi di incasso oltre il limite | `DSO`@t−1, `DSO`@t |
| COE-04 | Variazione dei giorni medi di giacenza oltre il limite | `DIO`@t−1, `DIO`@t |
| COE-05 | Variazione dei giorni medi di pagamento oltre il limite | `DPO`@t−1, `DPO`@t |

### A.3 Didascalie civilistiche ammesse nel controllo dei termini

Testi rimossi prima del controllo di §14.5, confrontati in minuscolo dopo la normalizzazione. Oggi l'elenco ha una sola voce, che le espressioni vietate non colpirebbero comunque: è mantenuta perché le future didascalie siano dichiarate.
- "ricavi delle vendite e delle prestazioni" (art. 2425 c.c., voce A.1)

## Appendice B — Template dei messaggi (normativa)

### B.1 Struttura

Ogni messaggio è `PREFISSO + TESTA + CORPO + CODA + SUFFISSO` (§14.1). La tabella B.2 dà il CORPO per regola ed esito: il testo è esatto, compresa la punteggiatura, con i segnaposto di §14.2.

### B.2 CORPO per regola ed esito

| Regola | `triggered` | `not_triggered` | Coppia (disambiguazione) |
|---|---|---|---|
| LIV-01, LIV-02, LIV-03, LIV-06 | `{nome}: {valore}, inferiore al minimo di {soglia}.` | `{nome}: {valore}, non inferiore al minimo di {soglia}.` | `{valore}`, `{soglia}` |
| LIV-04 | `{nome}, variante {variante_dscr}: {valore}, inferiore al minimo di {soglia}.` | `{nome}, variante {variante_dscr}: {valore}, non inferiore al minimo di {soglia}.` | `{valore}`, `{soglia}` |
| LIV-05 | `{nome}: {valore}, superiore al massimo di {soglia}.` | `{nome}: {valore}, non superiore al massimo di {soglia}.` | `{valore}`, `{soglia}` |
| FAT-01 | `{nome}: {valore}, valore negativo.` | `{nome}: {valore}, valore non negativo.` | — |
| FAT-02 | `{nome}, variante {variante_ebitda}: {valore}, valore non positivo.` | `{nome}, variante {variante_ebitda}: {valore}, valore positivo.` | — |
| FAT-03 | `{nome} (rendiconto ricostruito, OIC 10, metodo indiretto): {valore}, valore negativo.` | `{nome} (rendiconto ricostruito, OIC 10, metodo indiretto): {valore}, valore non negativo.` | — |
| FAT-04 | `{nome_utile}: {valore_utile}, positivo; {nome_flusso} (rendiconto ricostruito): {valore_flusso}, negativo.` | `{nome_utile}: {valore_utile}; {nome_flusso} (rendiconto ricostruito): {valore_flusso}. La combinazione di utile positivo e flusso negativo non si verifica.` | — |
| DET-01 | `{nome}: perdita in {k} esercizi consecutivi ({elenco}).` | `{nome}: non risultano {k} esercizi consecutivi in perdita fino a questo esercizio; l'esercizio chiuso il {data} non è in perdita ({valore_interruzione}).` | — |
| DET-02 | `{nome}: peggioramento, nel verso dichiarato dal rule set, in {k} variazioni consecutive ({elenco}).` | `{nome}: le ultime {k} variazioni non sono tutte peggiorative; la variazione dal {data_prec} al {data} non lo è ({valore_prec} → {valore}).` | — |
| DET-03 | `{nome}: variazione del {variazione_rel} rispetto all'esercizio precedente ({valore_prec} → {valore}); la variazione sfavorevole supera il limite di {soglia}.` | `{nome}: variazione del {variazione_rel} rispetto all'esercizio precedente ({valore_prec} → {valore}); la variazione non supera, nel verso sfavorevole, il limite di {soglia}.` | `|DELTA_REL|` come ratio, `{soglia}` |
| DET-04 | `{nome}: calo di {calo_pp} punti percentuali ({valore_prec} → {valore}), oltre il limite di {soglia_pp} punti.` | `{nome}: variazione di {variazione_pp} punti percentuali ({valore_prec} → {valore}), entro il limite di {soglia_pp} punti di calo.` | `{calo_pp}` o `|{variazione_pp}|`, `{soglia_pp}` |
| COE-01, COE-02 | `{nome_x}: {g_x}; {nome_ricavi}: {g_r}. La differenza di {gap_pp} punti percentuali supera il limite di {soglia_pp} punti.` | `{nome_x}: {g_x}; {nome_ricavi}: {g_r}. La differenza di {gap_pp} punti percentuali non supera il limite di {soglia_pp} punti.` | `|{gap_pp}|`, `{soglia_pp}` |
| COE-03, COE-04, COE-05 | `{nome}: da {valore_prec} a {valore} ({variazione}), variazione superiore a {soglia}.` | `{nome}: da {valore_prec} a {valore} ({variazione}), variazione non superiore a {soglia}.` | `|{variazione}|`, `{soglia}` |

Precisazioni:
- **DET-01, `not_triggered`**: `{data}` e `{valore_interruzione}` si riferiscono all'esercizio di interruzione (`NET_INCOME ≥ 0`).
- **DET-01, `triggered`**: `{elenco}` contiene i `k` esercizi in perdita.
- **DET-02, `triggered`**: `{elenco}` contiene i `k+1` valori; in `not_triggered` i segnaposto si riferiscono alla variazione di interruzione.
- **DET-03, `{soglia}`**: è `p` in forma ratio (%).
- **COE**: `{nome_ricavi}` è il nome di `REVENUE`; `{soglia}` in giorni per COE-03…05.

### B.3 CORPO comune di `not_evaluable`

`La regola «{nome_regola}» non è valutabile. Motivi: {motivi}` seguito da `.` solo se `{motivi}` non termina già con `.` (§14.4). Nessuna CODA; nessun SUFFISSO.

### B.4 Messaggi completi degli esempi

`TAIL` = ` Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge).` e `SUF` = ` Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` sono scritti per esteso dove compaiono.

| # | `message_it` |
|---|---|
| L1 | `[LIV-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di disponibilità (current ratio): 0,94x, inferiore al minimo di 1,00x. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L2 | `[LIV-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di disponibilità (current ratio): 1,00x, non inferiore al minimo di 1,00x. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L3 | `[LIV-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Indice di disponibilità sotto il minimo» non è valutabile. Motivi: Dato di input non calcolabile dal motore. Indicatore non significativo: le passività correnti è negativo.` |
| L4 | `[LIV-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di autonomia finanziaria: -5,00%, inferiore al minimo di 10,00%. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L5 | `[LIV-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Copertura degli oneri finanziari (ICR): 1,25x, inferiore al minimo di 1,50x. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L6 | `[LIV-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Indice di copertura del servizio del debito (DSCR), variante dscr_historical: 0,80x, inferiore al minimo di 1,00x. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L7 | `[LIV-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. PFN / EBITDA: 4,50x, superiore al massimo di 4,00x. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L8 | `[LIV-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. PFN / EBITDA: -0,80x, non superiore al massimo di 4,00x. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L9 | `[LIV-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «PFN / EBITDA sopra il massimo» non è valutabile. Motivi: Il valore dell'indicatore è calcolato ma non è interpretabile come multiplo.` |
| L10 | `[LIV-06 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Autonomia di cassa: 7,5 mesi, inferiore al minimo di 12,0 mesi. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| L11 | `[LIV-06 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Autonomia di cassa sotto il minimo» non è valutabile. Motivi: Dato di input non calcolabile dal motore. Nel periodo i flussi operativi al netto degli investimenti non sono negativi: l'autonomia di cassa non è definita.` |
| F1 | `[FAT-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Patrimonio netto: -42.000 €, valore negativo. Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| F2 | `[FAT-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Patrimonio netto: 0 €, valore non negativo. Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| F3 | `[FAT-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Margine operativo lordo (EBITDA), variante ebitda_reported: 0 €, valore non positivo. Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| F4 | `[FAT-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Flusso di cassa della gestione operativa (rendiconto ricostruito, OIC 10, metodo indiretto): -15.000 €, valore negativo. Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| F5 | `[FAT-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Flusso di cassa della gestione operativa negativo» non è valutabile. Motivi: Dato di input non calcolabile dal motore. Il calcolo richiede il bilancio dell'esercizio precedente.` |
| F6 | `[FAT-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Utile (perdita) dell'esercizio: 50.000 €, positivo; Flusso di cassa della gestione operativa (rendiconto ricostruito): -15.000 €, negativo. Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| F7 | `[FAT-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Utile (perdita) dell'esercizio: 0 €; Flusso di cassa della gestione operativa (rendiconto ricostruito): -15.000 €. La combinazione di utile positivo e flusso negativo non si verifica. Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| DET-01 (2023) | `[DET-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2023. Utile (perdita) dell'esercizio: perdita in 2 esercizi consecutivi (31/12/2022: -10.000 €; 31/12/2023: -25.000 €). Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| DET-01 (2022) | `[DET-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2022. Utile (perdita) dell'esercizio: non risultano 2 esercizi consecutivi in perdita fino a questo esercizio; l'esercizio chiuso il 31/12/2021 non è in perdita (30.000 €). Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| DET-02 (2024) | `[DET-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Redditività del capitale proprio (ROE): peggioramento, nel verso dichiarato dal rule set, in 3 variazioni consecutive (31/12/2021: 12,00%; 31/12/2022: 10,00%; 31/12/2023: 8,00%; 31/12/2024: 7,00%). Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| DET-02 (ROE 2024 = 0.08) | `[DET-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Redditività del capitale proprio (ROE): le ultime 3 variazioni non sono tutte peggiorative; la variazione dal 31/12/2023 al 31/12/2024 non lo è (8,00% → 8,00%). Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| DET-03 | `[DET-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Ricavi delle vendite e delle prestazioni: variazione del -25,00% rispetto all'esercizio precedente (1.000.000 € → 750.000 €); la variazione sfavorevole supera il limite di 20,00%. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| DET-04 | `[DET-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. EBITDA margin: calo di 3,50 punti percentuali (12,00% → 8,50%), oltre il limite di 3,00 punti. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| COE-01 | `[COE-01 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Crediti commerciali: +30,00%; Ricavi delle vendite e delle prestazioni: +5,00%. La differenza di +25,00 punti percentuali supera il limite di 20,00 punti. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| COE-02 | `[COE-02 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Rimanenze: +10,00%; Ricavi delle vendite e delle prestazioni: +5,00%. La differenza di +5,00 punti percentuali non supera il limite di 20,00 punti. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| COE-03 | `[COE-03 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Giorni medi di incasso dai clienti (DSO): da 60,0 giorni a 95,5 giorni (+35,5 giorni), variazione superiore a 30,0 giorni. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| COE-04 | `[COE-04 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Giorni medi di giacenza delle rimanenze (DIO): da 40,0 giorni a 45,0 giorni (+5,0 giorni), variazione non superiore a 30,0 giorni. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| COE-05 | `[COE-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. Giorni medi di pagamento ai fornitori (DPO): da 90,0 giorni a 58,0 giorni (-32,0 giorni), variazione superiore a 30,0 giorni. Parametro dalla policy forge-illustrative@rs-1.0.0 (valore illustrativo Forge). Policy illustrativa Forge: soglie e severità non derivano da norme, principi contabili o studi.` |
| COE-05 (DPO nc) | `[COE-05 v1 · rs-1.0.0] Esercizio chiuso il 31/12/2024. La regola «Variazione dei giorni medi di pagamento oltre il limite» non è valutabile. Motivi: Dato di input non calcolabile dal motore. Indicatore non calcolabile: gli acquisti è pari a zero.` |

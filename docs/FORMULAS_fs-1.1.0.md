# FORMULAS fs-1.0.0 — Specifica normativa del Financial Engine

| Versione spec | 1.0 | Data | 2026-12-05 |
|---|---|---|---|
| Formula set | `fs-1.0.0` | Stato | Normativa per M2; **non validata** da un professionista abilitato (FINANCIAL_ENGINE §10) |

Questo documento è il **contratto unico** tra l'implementazione (`backend/src/forge/finance/engine/`) e l'implementazione di riferimento indipendente usata dai golden test (`backend/tests/finance/golden/`). Se codice e documento divergono, il codice è sbagliato. Ogni modifica che cambia un risultato richiede un nuovo formula set (FINANCIAL_ENGINE §1.5).

Tipi: `backend/src/forge/finance/engine/model.py`. Piano dei conti canonico: `backend/src/forge/finance/engine/chart.py`.

Convenzione: [F] fatto normativo · [P] scelta di policy (dichiarata nei risultati) · [L] limite noto.

---

## 1. Aritmetica e convenzioni generali

1. Solo `decimal.Decimal`, contesto locale esplicito: precisione 28, `ROUND_HALF_EVEN`. Nessun arrotondamento dei risultati nel motore (la presentazione arrotonda). `float` vietato.
2. Rapporti in **frazione** (`Unit.RATIO`: 0,1234 = 12,34%). Coperture e leve in `Unit.MULTIPLE`. Giorni in `Unit.DAYS`. Importi in `Unit.EUR`.
3. Segni [F]: ogni voce è memorizzata **come esposta nello schema** (costi, interessi, imposte, svalutazioni positivi). L'aritmetica dello schema è nei pesi del grafo (`CE.AB = CE.A − CE.B`). B.11 positivo = diminuzione delle rimanenze di materie (costo).
4. PFN positiva = indebitamento netto (convenzione bancaria italiana) [P].
5. Periodo: `period_days = fine − inizio + 1`. `DAYS_FACTOR = 365` se l'esercizio è di 12 mesi (`Statement.is_twelve_months`), altrimenti `period_days` [P].
6. **Annualizzazione** [P]: negli indicatori che rapportano un flusso a una consistenza (ROE, ROI, ROA, ROIC, ASSET_TURNOVER, WORKING_CAPITAL_TURNOVER, EVA) se l'esercizio non è di 12 mesi il flusso è moltiplicato per `365 / period_days` e lo stato è `warning` con reason `annualized`.
7. **Medie** [P]: `avg(X) = (X_prior + X_current) / 2` se è fornito l'esercizio precedente; variante `average = "avg_two_point"`. Senza esercizio precedente: `avg(X) = X_current`, variante `average = "closing_only"`. Se l'esercizio precedente è fornito ma `X_prior` non è calcolabile → `not_computable` (reason `missing_prior_value`).
8. **Propagazione**: se un input di una formula è `not_computable`, il risultato è `not_computable` con reason `missing_input` (e il riferimento all'input). Le reason `warning` degli input non si propagano.
9. **Denominatori**: denominatore = 0 → `not_computable`, reason `zero_denominator`. Denominatore < 0 dove indicato "≤ 0 → nc" → `not_computable`, reason `non_positive_denominator`.
10. Ogni `MetricResult` riporta `variants` con le chiavi pertinenti tra: `pfn`, `ebitda`, `average`, `dscr`, `c3`, `wacc_weights`, `cost_of_equity`.

## 2. Risoluzione dei valori di un prospetto

`resolve(code)` per un `Statement`:

1. se `code` è in `values` → quel valore;
2. altrimenti, se il nodo ha figli e **tutti** i figli sono risolvibili → somma pesata dei figli;
3. altrimenti, se `code ∈ SCHEMA_LINES[schema]` e `complete = True` → 0;
4. altrimenti → **sconosciuto** (mai zero).

I nodi memo (`SP.C.II.OLTRE`, `SP.P.D.OLTRE`) si risolvono con le stesse regole.

Definizioni ricorrenti:
- `CII_ENTRO = SP.C.II − SP.C.II.OLTRE`; `CII_OLTRE = SP.C.II.OLTRE`
- `D_ENTRO = SP.P.D − SP.P.D.OLTRE`; `D_OLTRE = SP.P.D.OLTRE`
- `D_AND_A = CE.B.10 − CE.B.10.d` (ammortamenti e svalutazioni delle immobilizzazioni; vale anche nello schema abbreviato, dove a–c sono raggruppate)

## 3. Validazioni (eseguite su corrente e, se fornito, precedente)

Tolleranza `TOL`: 0 per `xbrl`, `excel`, `manual`; 1 € per `pdf`.

| Codice | Controllo | Severità |
|---|---|---|
| V-01 | `|SP.TOT_ATTIVO − SP.TOT_PASSIVO| ≤ TOL` (se entrambi risolvibili; se uno non lo è → errore "totali non determinabili") | error |
| V-02 | Per ogni nodo con valore fornito in `values`, con figli tutti risolvibili, escluso `CE.AB`: `|fornito − Σ pesata figli| ≤ TOL`. Un item per nodo, `refs=(code,)` | error |
| V-03 | Se entrambi risolvibili: `SP.P.A.IX = CE.21` (tolleranza 0) | error |
| V-04 | Se `CE.AB` è fornito: `|CE.AB − (CE.A − CE.B)| ≤ TOL` | error |
| V-05 | Ogni codice fornito in `values` che non è in `MAY_BE_NEGATIVE` e vale < 0. Un item per codice | warning |
| V-06 | Se corrente ha `comparative` ed è fornito il precedente: per ogni codice presente in `comparative` e risolvibile nel precedente con valore diverso → un item con tutti i codici in `refs` | warning |
| V-07 | Esercizio non di 12 mesi | warning |
| V-08 | Dopo il calcolo: DSO, DPO o DIO > 365 (un item per indicatore); `SP.C.IV < 0` | warning |
| V-09 | Esercizio precedente fornito e `prior.period_end + 1 giorno ≠ current.period_start` | error |

Se il report contiene almeno un `error` (su qualunque prospetto) **nessun valore è calcolato**: tutti i risultati sono `not_computable` con reason `validation_failed`.

## 4. Aggregati di conto economico (riclassificazione a valore aggiunto)

| ID | Formula | Unità |
|---|---|---|
| REVENUE | `CE.A.1` | EUR |
| PRODUCTION_VALUE_OPERATING | `CE.A.1 + CE.A.2 + CE.A.3 + CE.A.4` | EUR |
| EXTERNAL_COSTS | `CE.B.6 + CE.B.11 + CE.B.7 + CE.B.8` | EUR |
| VALUE_ADDED | `PRODUCTION_VALUE_OPERATING + CE.A.5 − EXTERNAL_COSTS − CE.B.14` | EUR |
| EBITDA | variante `ebitda`: `ebitda_reported` = `VALUE_ADDED − CE.B.9` (≡ `CE.AB + CE.B.10 + CE.B.12 + CE.B.13`); `ebitda_core` = reported `− CE.A.5 + CE.B.14`; `ebitda_adjusted` = reported `+ Σ adjustments.amount` (nc con reason `missing_parameter` se la lista è vuota) | EUR |
| EBIT | `CE.AB` | EUR |
| INTEREST_EXPENSE | `CE.C.17` | EUR |
| PRE_TAX_INCOME | `CE.PRE_TAX` | EUR |
| NET_INCOME | `CE.21` | EUR |
| D_AND_A | `CE.B.10 − CE.B.10.d` | EUR |
| NOPAT | `EBIT × (1 − nopat_tax_rate)`; nc `missing_parameter` se `nopat_tax_rate` assente; nc `invalid_parameter` se fuori da [0, 1] | EUR |

[L] EBIT include A.5 e B.14 (risultato della differenza A−B). L'area straordinaria non esiste più dal D.Lgs. 139/2015 [F].

## 5. Stato patrimoniale — criterio finanziario

| ID | Formula |
|---|---|
| TOTAL_ASSETS | `SP.TOT_ATTIVO` |
| LIQ_IMMEDIATE | `SP.C.IV` |
| LIQ_DEFERRED | `CII_ENTRO + SP.C.III + SP.D` [P: ratei e risconti attivi a breve] |
| INVENTORIES | `SP.C.I` |
| CURRENT_ASSETS | `LIQ_IMMEDIATE + LIQ_DEFERRED + INVENTORIES` |
| NET_FIXED_ASSETS | `SP.B + CII_OLTRE + SP.A` [P: crediti verso soci tra le immobilizzazioni] |
| CURRENT_LIABILITIES | `D_ENTRO + SP.P.E` [L: quota a breve dei fondi non disponibile] |
| NONCURRENT_LIABILITIES | `D_OLTRE + SP.P.B + SP.P.C` |
| EQUITY | `SP.P.A` [P: lordo dei crediti verso soci] |
| CCN | `CURRENT_ASSETS − CURRENT_LIABILITIES` |

Tutte in EUR. Quadrature implicite: `CURRENT_ASSETS + NET_FIXED_ASSETS = TOTAL_ASSETS`; `CURRENT_LIABILITIES + NONCURRENT_LIABILITIES + EQUITY = SP.TOT_PASSIVO`.

## 6. Stato patrimoniale — criterio funzionale e PFN

Indicatori di variante: `SH = 1` se `pfn_variant = pfn_incl_shareholder_loans`, altrimenti 0; `LS = 1` se `pfn_incl_leases`; `IG = 1` se `pfn_incl_intragroup`; `C3 = 1` se `c3_readily_liquid`.

| ID | Formula |
|---|---|
| CASH | `SP.C.IV` |
| CURRENT_FIN_ASSETS | `C3 × SP.C.III` |
| FIN_DEBT | `SP.P.D.1 + SP.P.D.2 + SP.P.D.4 + SP.P.D.5 + SH × SP.P.D.3 + LS × lease_debt + IG × intragroup_financial_debt` |
| PFN | `FIN_DEBT − CASH − CURRENT_FIN_ASSETS` |
| TRADE_RECEIVABLES | `SP.C.II.1` |
| TRADE_PAYABLES | `SP.P.D.7` |
| OPERATING_PAYABLES | `SP.P.D.6 + SP.P.D.7 + SP.P.D.8 + SP.P.D.9 + SP.P.D.10 + SP.P.D.11 + SP.P.D.11bis + SP.P.D.12 + SP.P.D.13 + SP.P.D.14 − IG × intragroup_financial_debt` |
| CCNO | `SP.C.I + SP.C.II + SP.D − OPERATING_PAYABLES − SP.P.E` |
| CIN | `SP.A + SP.B + CCNO + (1 − C3) × SP.C.III − SP.P.B − SP.P.C − (1 − SH) × SP.P.D.3 + LS × lease_debt` |

Regole:
- `pfn_incl_leases` senza `lease_debt` o `pfn_incl_intragroup` senza `intragroup_financial_debt` → FIN_DEBT, PFN, OPERATING_PAYABLES (solo IG), CCNO (solo IG), CIN nc con reason `missing_parameter`. `intragroup_financial_debt` > `D.9 + D.10 + D.11 + D.11bis` o < 0, oppure `lease_debt` < 0 → nc `invalid_parameter`.
- **Identità obbligatoria** `CIN = EQUITY + PFN` (esatta). Se non è rispettata il motore solleva un errore interno (bug), non restituisce valori.
- [P] Con la variante di default i finanziamenti soci (D.3) non sono in PFN e sono dedotti nel CIN; le partite intragruppo D.9–D.11-bis sono operative; C.III è nel CIN salvo `c3_readily_liquid`; i crediti immobilizzati B.III.2 restano nel CIN.
- [P] `pfn_incl_leases`: il debito residuo dei leasing (OIC, metodo patrimoniale) entra in PFN e, per coerenza, un pari valore implicito dei beni in leasing entra nel CIN.
- [L] Schema abbreviato: i debiti sono aggregati, quindi FIN_DEBT, PFN, OPERATING_PAYABLES, CCNO, CIN, TRADE_RECEIVABLES, TRADE_PAYABLES risultano non risolvibili salvo dettaglio fornito (nota integrativa o input, con `SourceRef`).

## 7. Rendiconto finanziario indiretto ricostruito (OIC 10, approssimazione dichiarata)

Richiede l'esercizio precedente (altrimenti tutti nc con reason `requires_prior_period`). `Δ(X) = X_current − X_prior`.

| ID | Formula |
|---|---|
| CF_OPERATING | `CE.21 + D_AND_A + (CE.D.19 − CE.D.18) + Δ(SP.P.B) + Δ(SP.P.C) − Δ(SP.C.I) − Δ(SP.C.II) − Δ(SP.D) + Δ(D_NONFIN) + Δ(SP.P.E)` |
| CF_INVESTING | `− Δ(SP.B) − D_AND_A − (CE.D.19 − CE.D.18) − Δ(SP.C.III)` |
| CF_FINANCING | `Δ(D_FIN) + (Δ(SP.P.A) − CE.21) − Δ(SP.A)` |
| CF_NET_CHANGE | `CF_OPERATING + CF_INVESTING + CF_FINANCING` |
| CF_CASH_RECONCILIATION_DIFF | `Δ(SP.C.IV) − CF_NET_CHANGE` (deve essere 0) |

con `D_FIN = SP.P.D.1 + SP.P.D.2 + SP.P.D.3 + SP.P.D.4 + SP.P.D.5` e `D_NONFIN = SP.P.D − D_FIN` (classificazione OIC 10, indipendente dalla variante PFN).

- La quadratura vale per costruzione quando V-01 è rispettata su entrambi gli esercizi. Se `CF_CASH_RECONCILIATION_DIFF ≠ 0` il motore solleva un errore interno (bug).
- [L] Imposte e interessi pagati sono assorbiti nelle variazioni di debiti e ratei; rivalutazioni, conferimenti in natura e operazioni straordinarie appaiono come investimento e come movimento di patrimonio netto; le svalutazioni dei crediti (B.10.d) sono nella variazione dei crediti. Se il bilancio depositato contiene il rendiconto, il prodotto lo privilegia e confronta (fuori da fs-1.0.0).

## 8. Indicatori

Per ogni riga: formula, condizioni di `not_computable` (oltre alle regole generali §1.8–1.9), unità.

### 8.1 Redditività
| ID | Formula | nc / warning | Unità |
|---|---|---|---|
| ROE | `NET_INCOME_ann / avg(EQUITY)` | avg(EQUITY) ≤ 0 → nc | RATIO |
| ROI | `EBIT_ann / avg(CIN)` | avg(CIN) ≤ 0 → nc | RATIO |
| ROA | `EBIT_ann / avg(TOTAL_ASSETS)` | ≤ 0 → nc | RATIO |
| ROIC | `NOPAT_ann / avg(CIN)` | avg(CIN) ≤ 0 → nc | RATIO |
| ROS | `EBIT / REVENUE` | REVENUE ≤ 0 → nc | RATIO |
| EBITDA_MARGIN | `EBITDA / REVENUE` | REVENUE ≤ 0 → nc | RATIO |
| EBIT_MARGIN | `EBIT / REVENUE` | REVENUE ≤ 0 → nc | RATIO |
| NET_MARGIN | `NET_INCOME / REVENUE` | REVENUE ≤ 0 → nc | RATIO |
| ASSET_TURNOVER | `REVENUE_ann / avg(CIN)` | avg(CIN) ≤ 0 → nc | MULTIPLE |
| CASH_CONVERSION | `CF_OPERATING / EBITDA` | EBITDA ≤ 0 → nc | RATIO |

`X_ann = X × 365 / period_days` se l'esercizio non è di 12 mesi (§1.6), altrimenti `X`.

### 8.2 Liquidità e capitale circolante
| ID | Formula | nc / warning | Unità |
|---|---|---|---|
| CURRENT_RATIO | `CURRENT_ASSETS / CURRENT_LIABILITIES` | den ≤ 0 → nc | MULTIPLE |
| QUICK_RATIO | `(LIQ_IMMEDIATE + LIQ_DEFERRED) / CURRENT_LIABILITIES` | den ≤ 0 → nc | MULTIPLE |
| CASH_RATIO | `LIQ_IMMEDIATE / CURRENT_LIABILITIES` | den ≤ 0 → nc | MULTIPLE |
| DSO | `TRADE_RECEIVABLES / (REVENUE × (1 + vat_rate)) × DAYS_FACTOR` | `vat_rate` assente → nc `missing_parameter`; fuori da [0, 1] → nc `invalid_parameter`; REVENUE ≤ 0 → nc | DAYS |
| DPO | `TRADE_PAYABLES / ((CE.B.6 + CE.B.7 + CE.B.8) × (1 + vat_rate)) × DAYS_FACTOR` | come DSO; den ≤ 0 → nc | DAYS |
| DIO | `INVENTORIES / (CE.B.6 + CE.B.11) × DAYS_FACTOR` | den ≤ 0 → nc | DAYS |
| CASH_CONVERSION_CYCLE | `DSO + DIO − DPO` | | DAYS |
| CASH_RUNWAY | `LIQ_IMMEDIATE / MONTHLY_BURN` con `MONTHLY_BURN = −(CF_OPERATING + CF_INVESTING) / (period_days × 12 / 365)` | `CF_OPERATING + CF_INVESTING ≥ 0` → nc reason `not_burning_cash`; variante `runway = "historical_burn"` | MONTHS |

[L] DSO, DPO, DIO usano consistenze di fine esercizio; DIO usa tutte le rimanenze (C.I) rispetto ai consumi di materie, quindi è indicativo nelle aziende con prodotti finiti rilevanti.

### 8.3 Solidità, solvibilità e servizio del debito
| ID | Formula | nc / warning | Unità |
|---|---|---|---|
| LEVERAGE | `TOTAL_ASSETS / EQUITY` | EQUITY ≤ 0 → nc | MULTIPLE |
| DEBT_EQUITY | `FIN_DEBT / EQUITY` | EQUITY ≤ 0 → nc | MULTIPLE |
| DEBT_ASSETS | `FIN_DEBT / TOTAL_ASSETS` | den ≤ 0 → nc | RATIO |
| EQUITY_RATIO | `EQUITY / TOTAL_ASSETS` | den ≤ 0 → nc; EQUITY < 0 → warning `negative_equity` | RATIO |
| PFN_EBITDA | `PFN / EBITDA` | EBITDA = 0 → nc; EBITDA < 0 → **warning** `negative_denominator` (valore calcolato, non interpretabile come multiplo) | MULTIPLE |
| PFN_EQUITY | `PFN / EQUITY` | EQUITY ≤ 0 → nc | MULTIPLE |
| ICR | `EBIT / INTEREST_EXPENSE` | den ≤ 0 → nc | MULTIPLE |
| EBITDA_INTEREST_COVER | `EBITDA / INTEREST_EXPENSE` | den ≤ 0 → nc | MULTIPLE |
| FIXED_ASSET_COVERAGE | `(EQUITY + NONCURRENT_LIABILITIES) / NET_FIXED_ASSETS` | den ≤ 0 → nc | MULTIPLE |
| DSCR | numeratore per variante / `(debt_service.principal + debt_service.interest)` | `debt_service` assente → nc `missing_parameter`; den ≤ 0 → nc | MULTIPLE |

Numeratori DSCR:
- `dscr_historical` (default): `CF_OPERATING + CF_INVESTING` (flusso operativo storico al netto degli investimenti netti).
- `dscr_bank_simplified`: `EBITDA − CE.20 − Δ(CCNO) − maintenance_capex` (nc `missing_parameter` senza `maintenance_capex`; richiede l'esercizio precedente).
- `dscr_forward_12m_budget`: nc con reason `requires_forecast_module` (budget di tesoreria non ancora disponibile in fs-1.0.0).

Il prodotto non formula giudizi di insolvenza; DSCR < 1 indica flussi del periodo insufficienti al servizio del debito del periodo.

### 8.4 Efficienza
| ID | Formula | nc | Unità |
|---|---|---|---|
| WORKING_CAPITAL_TURNOVER | `REVENUE_ann / avg(CCNO)` | avg(CCNO) ≤ 0 → nc | MULTIPLE |
| VALUE_ADDED_PER_PERSONNEL_COST | `VALUE_ADDED / CE.B.9` | den ≤ 0 → nc | MULTIPLE |

### 8.5 Valore
| ID | Formula | nc | Unità |
|---|---|---|---|
| COST_OF_EQUITY | `cost_of_equity` se fornito (variante `cost_of_equity = "user_input"`); altrimenti `risk_free + beta × market_risk_premium + additional_premium` (variante `"capm"`) | nessuno dei due → nc `missing_parameter` | RATIO |
| WACC | `wE × COST_OF_EQUITY + wD × cost_of_debt × (1 − wacc_tax_rate)`; pesi `book` (default): `wD = FIN_DEBT / (FIN_DEBT + EQUITY)`, `wE = 1 − wD`; pesi `target`: `wD = target_debt_weight` | `cost_of_debt` o `wacc_tax_rate` assenti → nc; pesi book con EQUITY ≤ 0 o `FIN_DEBT + EQUITY ≤ 0` → nc; FIN_DEBT < 0 → nc `invalid_parameter`; `target_debt_weight` o `wacc_tax_rate` fuori da [0, 1] → nc `invalid_parameter` | RATIO |
| ROIC_WACC_SPREAD | `ROIC − WACC` | | RATIO |
| EVA | `NOPAT_ann − WACC × avg(CIN)` | avg(CIN) ≤ 0 → nc | EUR |
| FCFF | `NOPAT − Δ(CIN)` | richiede l'esercizio precedente | EUR |
| FCFE | `FCFF − INTEREST_EXPENSE × (1 − nopat_tax_rate) + Δ(FIN_DEBT)` | richiede l'esercizio precedente | EUR |

[L] Il motore non stima il costo del capitale: i parametri sono input dichiarati dall'utente e riportati nel risultato. FCFF ricavato da `NOPAT − ΔCIN` include nel ΔCIN gli effetti di rivalutazioni e delle voci non operative presenti nel CIN secondo la variante PFN scelta.

## 9. Lineage

Ogni `MetricResult.inputs` elenca i riferimenti diretti (codici canonici o ID di altri risultati) con periodo e valore. Il percorso fino al documento sorgente si ricostruisce da `Statement.sources`. I parametri utente usati sono elencati come `InputRef(ref="param:<nome>", ...)`.

## 10. Registry e digest

Il registry associa a ogni ID: nome italiano, categoria, unità, formula testuale, definizione e spiegazione per l'utente, condizioni di validità, `introduced_in = "fs-1.0.0"`. `formula_set_digest` = SHA-256 della serializzazione JSON canonica (chiavi ordinate) del registry: cambia se cambia qualunque definizione (FE-13).

Insieme degli ID di fs-1.0.0 (tutti sempre presenti in `Analysis.results`):

```
REVENUE PRODUCTION_VALUE_OPERATING EXTERNAL_COSTS VALUE_ADDED EBITDA EBIT INTEREST_EXPENSE
PRE_TAX_INCOME NET_INCOME D_AND_A NOPAT
TOTAL_ASSETS LIQ_IMMEDIATE LIQ_DEFERRED INVENTORIES CURRENT_ASSETS NET_FIXED_ASSETS
CURRENT_LIABILITIES NONCURRENT_LIABILITIES EQUITY CCN
CASH CURRENT_FIN_ASSETS FIN_DEBT PFN TRADE_RECEIVABLES TRADE_PAYABLES OPERATING_PAYABLES CCNO CIN
CF_OPERATING CF_INVESTING CF_FINANCING CF_NET_CHANGE CF_CASH_RECONCILIATION_DIFF
ROE ROI ROA ROIC ROS EBITDA_MARGIN EBIT_MARGIN NET_MARGIN ASSET_TURNOVER CASH_CONVERSION
CURRENT_RATIO QUICK_RATIO CASH_RATIO DSO DPO DIO CASH_CONVERSION_CYCLE CASH_RUNWAY
LEVERAGE DEBT_EQUITY DEBT_ASSETS EQUITY_RATIO PFN_EBITDA PFN_EQUITY ICR EBITDA_INTEREST_COVER
FIXED_ASSET_COVERAGE DSCR
WORKING_CAPITAL_TURNOVER VALUE_ADDED_PER_PERSONNEL_COST
COST_OF_EQUITY WACC ROIC_WACC_SPREAD EVA FCFF FCFE
```

## 11. OIC e IFRS

fs-1.0.0 è definito per bilanci redatti secondo il codice civile e i principi OIC. Bilanci IFRS (IAS 1) hanno schemi diversi (nessuno schema obbligatorio di voci; leasing IFRS 16 già in bilancio, quindi `pfn_incl_leases` non si applica; area finanziaria e "other comprehensive income"): il loro trattamento richiede una mappatura dedicata ed è fuori dal perimetro di fs-1.0.0 [L].

## 12. Golden test

Confronto tra motore e implementazione di riferimento: per ogni ID, stesso `status` e, se il valore è presente, `|motore − riferimento| ≤ 1e-9`. Per i risultati `warning` si confronta anche l'insieme dei `code` delle reason (`annualized`, `negative_equity`, `negative_denominator`). Per i `not_computable` le reason non sono confrontate (l'ordine di precedenza tra cause concorrenti non è normato). Si confrontano inoltre i codici e le severità delle validazioni.

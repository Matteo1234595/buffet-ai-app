# Golden test del Financial Engine (fs-1.1.0)

Verifica del motore (`forge.finance.engine.analysis.analyze`) contro un'**implementazione di
riferimento indipendente** (`reference.py`) su dataset sintetici (`datasets/GD-*.json`),
secondo `docs/FORMULAS_fs-1.1.0.md` §12 e TEST_PLAN §3. La cartella contiene anche il test
indipendente del piano dei conti contro il codice civile (`test_chart_civil_code.py`, review R-07).

Regola di indipendenza (CLAUDE.md §3): `reference.py` è scritto solo dalla specifica e dai
moduli di contratto `chart.py` e `model.py`; non importa né copia nulla dal motore. Chi
modifica il motore non modifica questa cartella e viceversa.

## File

| File | Contenuto |
|---|---|
| `reference.py` | Implementazione di riferimento: risoluzione (§2), validazioni V-01…V-09 (§3), aggregati (§4–6), rendiconto (§7), tutti gli indicatori (§8), varianti, annualizzazione, medie, stati e reason di warning. Aritmetica esatta con `fractions.Fraction` (nessun arrotondamento). Contiene anche il caricamento JSON → `Statement`/`AnalysisParameters`. |
| `generate_expected.py` | Scrive (o verifica con `--check`) i risultati attesi dentro ogni dataset. Deterministico. |
| `test_golden.py` | Harness pytest (nessun Postgres). |
| `test_chart_civil_code.py` | Verifica indipendente di `chart.py` contro artt. 2424, 2425, 2435-bis, 2435-ter c.c. (sezione "Verifica del piano dei conti"). |
| `datasets/GD-01.json` … `GD-16.json` | Dataset sintetici (`entity_ref = FORGE-TEST-GD-xx`). |

## Comandi (da `backend/`)

```
.venv/bin/python -m pytest tests/finance/golden -q            # golden test
.venv/bin/python -m tests.finance.golden.generate_expected    # rigenera gli attesi
.venv/bin/python -m tests.finance.golden.generate_expected --check
```

Rigenerare gli attesi è ammesso solo se cambia la specifica (nuovo formula set) o se si
corregge un errore della reference: la PR deve motivare ogni differenza (CLAUDE.md §3).

## Cosa verifica `test_golden.py`

1. `test_dataset_inventory`: GD-01…GD-16 presenti, `formula_set = "fs-1.1.0"`, `entity_ref` con
   prefisso `FORGE-TEST-`.
2. `test_reference_reproduces_stored_expected`: gli attesi salvati coincidono con la reference
   (attesi non obsoleti).
3. `test_reference_matches_hand_computed_gd01`: la reference coincide **esattamente** con i
   valori calcolati a mano (sezione "Verifica manuale GD-01").
4. `test_engine_matches_golden` (un caso per dataset × set di parametri), regole §12:
   - `Analysis.formula_set == "fs-1.1.0"` (costante scritta nel test, non importata dal motore);
   - il motore restituisce **esattamente** l'insieme di ID di §10;
   - per ogni ID stesso `status`;
   - se l'atteso ha un valore: `|motore − atteso| ≤ 1e-9` (confronto esatto in `Fraction`);
     se l'atteso non ha valore il motore non deve restituirne;
   - per i `warning`: stesso insieme di `code` delle reason;
   - per i `not_computable` le reason **non** sono confrontate (§12);
   - validazioni: terne (`code`, `severity`, `statement`) uguali come multiinsiemi (§12 di
     fs-1.1.0; in fs-1.0.0 `statement` non era confrontato).

   Se `forge.finance.engine.analysis` non è importabile il test **fallisce** con un messaggio
   esplicito (`pytest.fail`), non viene mai saltato.
5. `test_chart_civil_code.py`: piano dei conti contro il codice civile (sezione "Verifica del
   piano dei conti"); i rilievi aperti sono `xfail(strict=True)`.

## Schema JSON dei dataset

```jsonc
{
  "dataset_id": "GD-01",                 // = nome del file
  "title": "…", "description": "…",      // italiano
  "coverage": ["…"],                     // casi coperti (documentazione)
  "formula_set": "fs-1.1.0",
  "current": <Statement>,                // esercizio analizzato
  "prior": <Statement> | null,           // esercizio precedente (opzionale)
  "parameter_sets": [
    {
      "name": "base",                    // univoco nel dataset
      "description": "…",
      "parameters": <AnalysisParameters>,
      "expected": <Expected>             // scritto da generate_expected.py
    }
  ]
}
```

`<Statement>` (campi di `model.Statement`; importi **stringhe decimali**, mai numeri JSON):

```jsonc
{
  "entity_ref": "FORGE-TEST-GD-01",
  "period_start": "2025-01-01", "period_end": "2025-12-31",   // ISO 8601
  "schema": "ordinario" | "abbreviato" | "micro",
  "source_kind": "xbrl" | "excel" | "pdf" | "manual",
  "complete": true,
  "values": {"CE.A.1": "18450320.55", "SP.TOT_ATTIVO": "18661852.25", …},  // codici canonici
  "comparative": {"CE.A.1": "17120450.10"} | null              // opzionale (V-06)
}
```

`<AnalysisParameters>`: chiavi di `model.AnalysisParameters`; le assenti assumono il default del
modello. Decimali come stringhe; `null` = assente. Chiavi sconosciute → errore del loader.
`capm.additional_premium` è **obbligatorio** (fs-1.1.0, R-12: lo zero va dichiarato).

```jsonc
{
  "pfn_variant": "pfn_bank_practice", "c3_readily_liquid": false,
  "lease_debt": "640000.00", "intragroup_financial_debt": "450000.00",
  "prior_lease_debt": "450000.00", "prior_intragroup_financial_debt": "250000.00",
  "ebitda_variant": "ebitda_adjusted",
  "ebitda_adjustments": [{"label": "…", "amount": "185000.00", "note": "…"}],
  "vat_rate": "0.22", "nopat_tax_rate": "0.24",
  "cost_of_equity": "0.1050",
  "capm": {"risk_free": "0.0320", "beta": "1.15", "market_risk_premium": "0.0550",
           "additional_premium": "0.0200"},
  "cost_of_debt": "0.0480", "wacc_tax_rate": "0.24", "target_debt_weight": "0.45",
  "dscr_variant": "dscr_bank_simplified",
  "debt_service": {"principal": "610000.00", "interest": "284300.20"},
  "maintenance_capex": "520000.00"
}
```

`<Expected>`:

```jsonc
{
  "validation": [{"code": "V-07", "severity": "warning", "statement": "current"}],  // confrontato
  "results": {                                   // tutti e soli gli ID di §10
    "ROE": {"status": "warning", "value": "0.250124831219", "warnings": ["annualized"]},
    "PFN": {"status": "ok", "value": "3624408.850000000000"},
    "DSO": {"status": "not_computable", "value": null, "nc_reason": "missing_parameter"}
  }
}
```

**Rappresentazione dei valori attesi**: stringa decimale con **12 cifre decimali** ottenuta
dalla frazione esatta con arrotondamento half-even; l'errore di rappresentazione è
≤ 5·10⁻¹³, trascurabile rispetto alla tolleranza 1e-9. `nc_reason` è solo informativo (prima
causa rilevata dalla reference; §12 non lo confronta).

## Copertura dei dataset

| Dataset | Profilo | Copertura principale |
|---|---|---|
| GD-01 | Manifatturiero, ordinario XBRL, dettaglio completo, con precedente | Totali e sottototali forniti (V-02, V-04, nodo memo `SP.C.II.OLTRE`), comparativo coerente (nessun V-06), medie a due punti, rendiconto ricostruito, B.11 e C.17-bis negativi, D.18/D.19, B.10.d escluso da D_AND_A. Set `no_parameters`: tutti gli indicatori che richiedono parametri `not_computable`. |
| GD-02 | Commerciale all'ingrosso, Excel | Merci e rimanenze rilevanti (B.11 negativo, DIO), comparativo riclassificato → **V-06** warning con calcolo eseguito. |
| GD-03 | Servizi, immobilizzazioni minime, **senza precedente** | Medie `closing_only`, rendiconto/FCFF/FCFE/DSCR storico/CASH_RUNWAY `not_computable` (`requires_prior_period`), esercizio 2024 bisestile di 12 mesi (366 giorni ma DAYS_FACTOR 365, nessuna annualizzazione), nessuna rimanenza (DIO = 0), `c3_readily_liquid`, COE `user_input` che prevale sul CAPM. |
| GD-04 | Start-up in perdita | EBITDA negativo → PFN_EBITDA **warning `negative_denominator`**, CASH_CONVERSION nc; **CASH_RUNWAY** calcolato; DSO > 365 → **V-08(b)**; aumento di capitale; PFN negativa (cassa netta); CE.20 negativo; `pfn_incl_shareholder_loans`; QUASI_EQUITY con la variante di default. |
| GD-05 | Patrimonio netto negativo | ROE, LEVERAGE, DEBT_EQUITY, PFN_EQUITY, WACC a pesi di bilancio nc; EQUITY_RATIO **warning `negative_equity`**; EBIT negativo (ICR negativo); WACC con `target_debt_weight`; B.10.c, D.19. |
| GD-06 | **Abbreviato** (art. 2435-bis), PDF | Debiti aggregati → FIN_DEBT, PFN, QUASI_EQUITY, OPERATING_PAYABLES, CCNO, CIN, TRADE_RECEIVABLES, TRADE_PAYABLES e derivati nc; CF_INVESTING calcolato, CF_OPERATING nc; fonte PDF che **quadra esattamente** (TOL = 0); WACC con pesi target senza FIN_DEBT. |
| GD-07 | **Micro** (art. 2435-ter) | Righe dell'abbreviato, senza precedente, debiti aggregati, CE.B.14 negativo → **V-05** warning non bloccante. |
| GD-08 | **Esercizio breve** (275 giorni) | **V-07**; warning `annualized` su ROE, ROI, ROA, ROIC, ASSET_TURNOVER, WORKING_CAPITAL_TURNOVER, EVA, PFN_EBITDA e (ereditato) ROIC_WACC_SPREAD; DAYS_FACTOR = 275; precedente di 12 mesi che termina il 31/03; `dscr_bank_simplified`. |
| GD-09 | Varianti (7 set di parametri) | Tutte le varianti PFN (`bank_practice`, `incl_shareholder_loans`, `incl_leases`, `incl_intragroup`), `c3_readily_liquid`, EBITDA `reported`/`core`/`adjusted` (rettifiche positive e negative), DSCR `historical`/`bank_simplified`/`forward_12m_budget`, WACC book/target, COE CAPM/`user_input`; parametri mancanti (`lease_debt`, lista rettifiche vuota, `maintenance_capex`, `debt_service`) e non validi (intragruppo > D.9+D.10+D.11+D.11bis, IVA 1,22, aliquota NOPAT negativa, peso target 1,2, leasing negativo, aliquota WACC 1,5). |
| GD-10 | **Errori deliberati** | V-03 (corrente), V-02 (corrente), V-01 (precedente squadrato di 500 €), V-09 (buco di un giorno), più V-05 e V-07 (precedente di 364 giorni) → tutti i risultati `not_computable` (`validation_failed`). |
| GD-11 | Prospetto **incompleto** (`complete = false`) | Regola 4 di §2 (assente = sconosciuto, mai zero), V-02 saltata sui nodi con figli non risolvibili, V-04 su aggregati forniti, termini a coefficiente nullo (A-07), WACC target senza FIN_DEBT. |
| GD-12 | Cassa negativa nel precedente, zero nel corrente | **V-08(a)** e V-05 sul precedente senza blocco (calcolo eseguito); corrente con C.IV = 0 che brucia cassa → **CASH_RUNWAY nc `non_positive_cash`** (confine ≤ 0), nessun V-08 a cassa zero; CASH_RATIO = 0. |
| GD-13 | PDF squadrato di **1 €** | Fonte PDF, solo foglie: attivo 1 € sopra il passivo → **V-01 errore** (TOL = 0, R-04); cassa negativa su entrambi i prospetti → V-05 e **V-08(a) anche con validazione bloccante**, su corrente e precedente (R-08); tutti i risultati `validation_failed`. |
| GD-14 | Leasing e intragruppo, 7 set | `pfn_incl_leases`/`pfn_incl_intragroup` **con** `prior_lease_debt`/`prior_intragroup_financial_debt` (ROI, ROIC, ASSET_TURNOVER, EVA, WCT, FCFF, FCFE, DSCR bancario calcolati) e **senza** (nc, mai riuso del valore corrente); parametro del precedente non valido (leasing negativo, intragruppo oltre D.9+D.10+D.11+D.11bis del precedente); variante di default che ignora i parametri forniti. |
| GD-15 | Esercizio breve (184 giorni), 3 set | **PFN_EBITDA** su EBITDA annualizzato con `annualized`; **ROIC_WACC_SPREAD** `warning annualized`; EBITDA rettificato negativo → PFN_EBITDA con `annualized` + `negative_denominator`; senza parametri WACC lo spread è nc (nc prevale). |
| GD-16 | Finanziamento soci nuovo (D.3 da 100k a 400k, in cassa), 2 set | Variante di default: **QUASI_EQUITY** = D.3, CIN non ridotto, identità CIN = EQUITY + QUASI_EQUITY + PFN; CIN, ROI, ROIC, FCFF **identici** con `pfn_incl_shareholder_loans` (QUASI_EQUITY = 0, D.3 in PFN); FCFE differisce di ΔD.3 = 300.000 (R-01). |

## Verifica manuale GD-01 (validazione della reference, fs-1.1.0)

Calcolo a mano, dai valori del file (`base`, esercizio 2025, precedente 2024), indipendente dal
codice; i valori sono anche asseriti esattamente da `test_reference_matches_hand_computed_gd01`.

**EBITDA** (variante `ebitda_reported`)
- PRODUCTION_VALUE_OPERATING = A.1 + A.2 + A.3 + A.4 = 18.450.320,55 + 215.400,00 + 0 + 120.000,00 = 18.785.720,55
- EXTERNAL_COSTS = B.6 + B.11 + B.7 + B.8 = 7.820.410,30 − 95.300,10 + 3.410.225,80 + 412.000,00 = 11.547.336,00
- VALUE_ADDED = 18.785.720,55 + A.5 310.250,40 − 11.547.336,00 − B.14 148.900,25 = 7.399.734,70
- B.9 = 2.850.300,00 + 905.120,45 + 198.400,20 + 42.300,00 = 3.996.120,65
- **EBITDA = 7.399.734,70 − 3.996.120,65 = 3.403.614,05**
- controllo: CE.AB + B.10 + B.12 + B.13 = 2.183.163,30 + 1.190.450,75 + 30.000,00 + 0 = 3.403.614,05 ✓

**EBIT** = CE.A − CE.B = 19.095.970,95 − 16.912.807,65 = **2.183.163,30** (= CE.AB fornito, V-04 ok).
D_AND_A = B.10 − B.10.d = (185.000,00 + 960.450,75 + 45.000,00) − 45.000,00 = 1.145.450,75.

**PFN** (`pfn_bank_practice`, C.III non liquidabile)
- FIN_DEBT = D.1 + D.2 + D.4 + D.5 = 0 + 0 + (1.850.000,00 + 3.400.000,00) + 120.000,00 = 5.370.000,00
- CASH = C.IV = 1.743.240,75 + 2.350,40 = 1.745.591,15; CURRENT_FIN_ASSETS = 0
- **PFN = 5.370.000,00 − 1.745.591,15 = 3.624.408,85**

**QUASI_EQUITY** (variante di default, SH = 0) = D.3 = **300.000,00** (entrambi gli esercizi)

**CIN** (fs-1.1.0: D.3 non è più dedotto)
- OPERATING_PAYABLES = D.6 + D.7 + D.12 + D.13 + D.14 = 85.000,00 + 3.650.400,25 + 245.300,00 + 168.200,00 + 410.500,00 = 4.559.400,25
- CCNO = C.I 3.060.950,00 + C.II 4.533.200,80 + D 48.300,00 − 4.559.400,25 − E 62.000,00 = 3.021.050,55
- **CIN** = A 0 + B 9.123.810,30 + 3.021.050,55 + C.III 150.000,00 − P.B 215.000,00 − P.C 1.045.300,00 = **11.034.560,85**
- identità: EQUITY + QUASI_EQUITY + PFN = 7.110.152,00 + 300.000,00 + 3.624.408,85 = 11.034.560,85 ✓
- CIN 2024 (stesso procedimento) = 8.957.320,50 + 2.746.999,50 + 150.000,00 − 190.000,00 − 990.400,00 = 10.673.920,00 (= 6.103.868,95 + 300.000,00 + 4.270.051,05 ✓)

**ROE** = 1.306.283,05 / ((6.103.868,95 + 7.110.152,00) / 2) = 1.306.283,05 / 6.607.010,475 = **0,197711666…**

**ROI** = 2.183.163,30 / ((10.673.920,00 + 11.034.560,85) / 2) = 2.183.163,30 / 10.854.240,425 = **0,201134599…** (fs-1.0.0: 0,206851768…, con CIN ridotti di D.3)

**DSO** = 4.210.500,80 / (18.450.320,55 × 1,22) × 365 = 4.210.500,80 / 22.509.391,071 × 365 = **68,2751828…** giorni

**CF_OPERATING**
- ΔP.B = 25.000,00; ΔP.C = 54.900,00; ΔC.I = 310.700,10; ΔC.II = 266.000,40; ΔD = 4.200,00; ΔP.E = 4.000,00
- D_FIN 2025 = 300.000 + 5.250.000 + 120.000 = 5.670.000,00; 2024 = 300.000 + 5.970.000 + 135.000 = 6.405.000,00 → ΔD_FIN = −735.000,00
- ΔSP.P.D = 10.229.400,25 − 10.661.550,80 = −432.150,55 → ΔD_NONFIN = 302.849,45
- **CF_OPERATING** = 1.306.283,05 + 1.145.450,75 + (15.000,00 − 0) + 25.000,00 + 54.900,00 − 310.700,10 − 266.000,40 − 4.200,00 + 302.849,45 + 4.000,00 = **2.272.582,75**
- CF_INVESTING = −166.489,80 − 1.145.450,75 − 15.000,00 − 0 = −1.326.940,55; CF_FINANCING = −735.000,00 + (1.006.283,05 − 1.306.283,05) − 0 = −1.035.000,00 (dividendi 300.000)
- quadratura: 2.272.582,75 − 1.326.940,55 − 1.035.000,00 = −89.357,80 = ΔC.IV (1.745.591,15 − 1.834.948,95) ✓

## fs-1.1.0 changes (motivazione degli attesi modificati)

Gli attesi sono stati rigenerati con la reference aggiornata a `docs/FORMULAS_fs-1.1.0.md`
**solo dalla specifica** (CLAUDE.md §3): nessun punto è stato adattato al comportamento
osservato del motore. Modifiche della reference: nuovo ID `QUASI_EQUITY` (§6, R-01); CIN senza
deduzione di D.3 e identità `CIN = EQUITY + QUASI_EQUITY + PFN` verificata su corrente e
precedente; tolleranza zero per tutte le fonti (§3, R-04); V-08 suddiviso in (a) cassa negativa
pre-calcolo su entrambi i prospetti anche con errori bloccanti e (b) DSO/DPO/DIO > 365
post-calcolo solo sul corrente (R-08); parametri `prior_lease_debt` e
`prior_intragroup_financial_debt` per il prospetto precedente (R-06); PFN_EBITDA su EBITDA
annualizzato con `annualized` (R-05); ROIC_WACC_SPREAD eredita `annualized` da ROIC e
CASH_RUNWAY nc `non_positive_cash` se `LIQ_IMMEDIATE ≤ 0` (R-09); `capm.additional_premium`
obbligatorio nel loader (R-12). Nessuna validazione dei GD-01…GD-11 è cambiata (le
attribuzioni a `statement` erano già quelle normate; ora sono confrontate).

Differenze per dataset rispetto agli attesi fs-1.0.0 (tutti gli altri valori invariati):

| Dataset / set | ID modificati | Motivazione |
|---|---|---|
| tutti | `QUASI_EQUITY` (nuovo) | Nuovo ID di §10: `(1 − SH) × D.3`. Vale 0 se non c'è D.3 (GD-02, GD-03, GD-05, GD-08) o con `pfn_incl_shareholder_loans` (GD-04 `shareholder_loans`, GD-09 `shareholder_loans_core_c3`); nc `missing_input` dove D.3 è ignoto (debiti aggregati: GD-06, GD-07; prospetto incompleto: GD-11); `validation_failed` in GD-10. |
| GD-01 `base` | CIN 10.734.560,85 → 11.034.560,85; ROI, ROIC, ASSET_TURNOVER, EVA, ROIC_WACC_SPREAD | D.3 = 300.000 non è più dedotto dal CIN (R-01) in nessuno dei due esercizi: avg(CIN) cresce di 300.000, quindi i rapporti su avg(CIN) scendono (ROI 0,20685 → 0,20113, vedi verifica manuale) ed EVA scende di WACC × 300.000; lo spread segue ROIC. FCFF/FCFE invariati perché D.3 è costante (ΔCIN invariato). |
| GD-01 `no_parameters` | CIN, ROI, ASSET_TURNOVER | Come sopra (gli altri ID dipendenti sono nc per parametri mancanti). |
| GD-04 `base` | CIN 136.050,50 → 636.050,50; ROI −85,03 → −3,37; ROIC −64,62 → −2,56; ASSET_TURNOVER 8,84 → 0,35; ROIC_WACC_SPREAD; EVA | Il finanziamento soci di 500.000 dedotto dal CIN lo riduceva quasi a zero: i multipli fs-1.0.0 erano il caso patologico descritto in R-01. FCFF/FCFE invariati (D.3 costante). |
| GD-06 (entrambi i set) | TOTAL_ASSETS, LIQ_IMMEDIATE, CASH, CURRENT_ASSETS, NET_FIXED_ASSETS, CCN, CF_INVESTING, ROA, CURRENT_RATIO, QUICK_RATIO, CASH_RATIO, LEVERAGE, EQUITY_RATIO, FIXED_ASSET_COVERAGE | Con TOL = 0 il dataset squadrato di 1 € sarebbe bloccato da V-01 e V-02: i **dati** sono stati corretti perché quadrino (SP.B 198.201 → 198.200, C.IV 123.468 → 123.470, totale attivo 934.969 → 934.970) e gli ID che ne dipendono cambiano di conseguenza (scarti di 1–2 €). Il caso "PDF squadrato di 1 €" è ora GD-13 con esito V-01 errore. |
| GD-08 (entrambi i set) | PFN_EBITDA 1,922121… `ok` → 1,448173… `warning [annualized]`; ROIC_WACC_SPREAD stesso valore, `ok` → `warning [annualized]` | R-05: il denominatore è EBITDA × 365/275 (nuovo valore = vecchio × 275/365); R-09/§1.6: lo spread eredita `annualized` da ROIC. |
| GD-09 `defaults` | CIN +900.000; ROI, ROIC, ASSET_TURNOVER, EVA, ROIC_WACC_SPREAD; **FCFF e FCFE −100.000** | D.3 (900.000 nel 2025, 800.000 nel 2024) non riduce più il CIN. Il nuovo finanziamento soci di 100.000 entrava in fs-1.0.0 nel flusso di cassa libero (ΔCIN più basso di 100.000): ora ΔCIN lo include e FCFF/FCFE scendono di 100.000 (R-01). |
| GD-09 `leases_adjusted_bank_dscr`, `intragroup_target_forward` | CIN +900.000 | Come sopra; ROI/ROIC/ASSET_TURNOVER/EVA/FCFF/FCFE restano nc perché questi set non forniscono i parametri del precedente (coperti da GD-14). |
| GD-12…GD-16 | nuovi | Vedi "Copertura dei dataset". |

## Verifica del piano dei conti (`test_chart_civil_code.py`, R-07)

Il test trascrive **dalla legge** (artt. 2424, 2425 c.c. dopo il D.Lgs. 139/2015, art.
2435-bis c. 2 e 3, art. 2435-ter) l'elenco delle voci, i rapporti padre/figlio, i pesi (A − B;
C = 15 + 16 − 17 ± 17-bis; D = 18 − 19; risultato prima delle imposte = A − B ± C ± D;
21 = risultato prima delle imposte − 20), la separazione entro/oltre per C.II e D con i nodi memo
fuori dai totali, le voci che possono essere negative e le righe degli schemi abbreviato e
micro, e li confronta con `chart.py` (che condivide solo la convenzione dei codici). Verifica
anche numericamente l'aritmetica dei totali con due assegnazioni di valori. Esito: struttura,
pesi, split entro/oltre, nodi memo, righe dell'ordinario e dello stato patrimoniale abbreviato
**coincidono con la legge**. Rilievi (ognuno è un test `xfail(strict=True)` che afferma ciò che
la legge richiede; diventa un fallimento se `chart.py` cambia, imponendo l'aggiornamento):

- **C-01 (bassa)** Art. 2425 C.16 a)–d), D.18 a)–d), D.19 a)–d): il piano dei conti li tiene come
  voci uniche, mentre dettaglia B.9 a)–e) e B.10 a)–d). Nessun effetto sulle formule di
  fs-1.1.0; perdita di dettaglio in ingestione XBRL.
- **C-02 (bassa)** Art. 2424 B.III.2: per i crediti immobilizzati va indicata separatamente la
  quota esigibile entro l'esercizio successivo; il piano non ha split `.E`/`.O`. Nessun effetto
  oggi (B.III.2 resta nel CIN), ma impedisce di classificare a breve la quota entro.
- **C-03 (bassa)** Art. 2435-bis c. 3: i raggruppamenti ammessi A2+A3, B9(c)–(e), C16(b)+(c) non
  hanno un codice canonico, e B.9 a) e b) (non raggruppabili) non sono righe dell'abbreviato
  (lo è solo B.9 totale). Un abbreviato che espone il dettaglio va mappato sui totali. Correlato
  ad A-23.
- **C-04 (bassa)** `MAY_BE_NEGATIVE` contiene `SP.P.A.III` (riserve di rivalutazione), che non può
  essere negativa: un valore negativo non produce V-05. Tutte le voci che possono
  legittimamente essere negative sono invece presenti. **Corretto in fs-1.1.0** prima del rilascio: `SP.P.A.III` è stato rimosso da `MAY_BE_NEGATIVE` e il test non è più `xfail`.
- Informativo (non un difetto del piano): OIC 14 prevede in C.III la voce "attività finanziarie
  per la gestione accentrata della tesoreria" (cash pooling), assente dall'art. 2424 e quindi dal
  piano; rilevante per la variante intragruppo (review R-10).

La trascrizione della legge è da far rivedere da un professionista abilitato insieme al piano
dei conti (FINANCIAL_ENGINE §10).

## Ambiguità della specifica e interpretazione adottata

Punti emersi nella trascrizione di fs-1.0.0 (A-01…A-22) e di fs-1.1.0 (A-23…A-27); i marcatori
`[A-nn]` compaiono in `reference.py`. Stato: **risolta** = la specifica fs-1.1.0 la chiude;
**aperta** = interpretazione della reference ancora da normare.

- **A-01 Tolleranza PDF vs identità esatte — risolta** (§3: TOL = 0 per tutte le fonti; §6–§7:
  identità esatte). *Correzione (R-04):* la versione fs-1.0.0 di questo README affermava che il
  motore sollevasse un errore come la reference su un PDF squadrato entro 1 €; era **falso**: il
  motore accettava lo scarto e restituiva CIN ≠ PN + PFN e CF_CASH_RECONCILIATION_DIFF = 1 con
  stato `ok`, e nessun dataset lo esercitava. Ora GD-13 fissa l'esito (V-01 errore, nessun
  valore) e GD-06 quadra esattamente.
- **A-02 EBITDA reported, due formule — aperta (ridotta).** Con TOL = 0 le due formule coincidono
  quando CE.AB è fornito e validato; resta la diversa disponibilità quando alcune voci sono
  ignote (GD-11: CE.AB noto, VALUE_ADDED no). La reference usa `VALUE_ADDED − CE.B.9`.
- **A-03 V-02 su foglie e aggregati senza dettaglio — risolta** (§3, precisazioni: solo nodi con
  figli; l'errore su aggregato senza foglie in un ordinario completo è voluto).
- **A-04 V-04 con CE.A o CE.B non risolvibili — risolta** (§3: nessun item).
- **A-05 Attribuzione di V-06 e V-09 — risolta** (§3: al prospetto `current`; un item V-06 con
  tutti i codici in `refs`) e ora confrontata dal golden (§12). Confronto V-06 esatto; codici non
  risolvibili nel precedente ignorati.
- **A-06 Ambito di V-08 — risolta** (§3: V-08(a) e (b)); GD-12, GD-13, GD-04.
- **A-07 Termini con coefficiente di variante nullo — risolta** (§9: non sono input). Applicata
  anche a `QUASI_EQUITY = (1 − SH) × D.3`: con `pfn_incl_shareholder_loans` vale 0 anche se D.3
  è ignoto.
- **A-08 Parametri puntuali e esercizio precedente — risolta** (§6, R-06: parametri `prior_*`,
  mai riuso del valore corrente). Nota di processo (R-13): in fs-1.0.0 la reference era stata
  riallineata al motore dopo averne visto il comportamento; in fs-1.1.0 è scritta dalla
  specifica e GD-14 copre i casi con e senza parametri del precedente e con parametro del
  precedente non valido (validato con le voci D.9–D.11-bis del precedente).
- **A-09 Parametri non usati dalla variante — aperta.** Ignorati e non validati nel dominio
  (GD-14 `default_ignores_prior_parameters`). I limiti di §1.11 (R-02) valgono comunque alla
  costruzione degli oggetti: nessun dataset li viola (un loader che li violasse fallirebbe
  prima del calcolo).
- **A-10 Annualizzazione ed esercizi bisestili — risolta** (§1.6 elenco esplicito, §8.2
  CASH_RUNWAY con `period_days` effettivi). Lo stato `annualized` si applica solo ai valori
  calcolati (nc prevale).
- **A-11 ROIC_WACC_SPREAD in esercizio breve — risolta** (§1.6: eredita `annualized`); GD-08, GD-15.
- **A-12 COST_OF_EQUITY con entrambi gli input — risolta** ("se fornito" prevale; GD-03).
- **A-13 Condizioni del WACC — risolta** (§8.5 le lega ai pesi `book`).
- **A-14 Nodi memo nello schema abbreviato — aperta.** Se assenti in un prospetto completo valgono
  0 anche con foglie `.O` fornite (caso particolare di A-23). Non esercitato.
- **A-15 V-01 con totali non determinabili — confermata** (§3: errore).
- **A-16 Precedenza e codici delle cause di nc — aperta.** §12 continua a non confrontarle; R-13
  suggerisce di confrontare almeno `requires_prior_period`, `missing_parameter`,
  `invalid_parameter`: richiede prima una regola di precedenza in specifica. `nc_reason` negli
  attesi resta informativo.
- **A-17 Validazioni sul precedente — risolta** (§3, precisazioni).
- **A-18 Letture letterali — parzialmente risolta.** ASSET_TURNOVER su CIN dichiarato in §8.1;
  TRADE_RECEIVABLES con quota oltre elencato in §13 tra le scelte da validare; DIO con
  `B.6 + B.11 ≤ 0` nc confermato.
- **A-19 CASH_RUNWAY con liquidità negativa — risolta** (§8.2 `non_positive_cash`, confine
  incluso: GD-12 con cassa zero).
- **A-20 Rendiconto parziale — risolta** (§7: ID calcolati indipendentemente; GD-06).
- **A-21 Esercizio che inizia il 29 febbraio — aperta**, non esercitata (stessa semantica di
  `Statement.is_twelve_months`).
- **A-22 Elementi non confrontati dal golden — aperta.** `variants`, `inputs` (lineage, ora più
  normato in §9: `param:period_days`, una voce per rettifica EBITDA), `unit`, messaggi e `refs`
  non sono in §12: restano ai test unitari del motore.
- **A-23 (nuova) Regola 3 di §2 e figli forniti.** Una riga di schema con figli (abbreviato:
  `SP.C.IV`, `SP.B.II`, `CE.B.9`, i nodi memo…) assente in un prospetto completo vale 0 anche
  se alcuni figli sono forniti ma non tutti risolvibili (es. `SP.C.IV.1` fornito senza
  `SP.C.IV`: C.IV = 0). Di solito V-01 o V-03 lo intercettano, con un messaggio fuorviante.
  Proposta: la regola 3 non si applica a nodi con discendenti forniti. Non esercitato.
- **A-24 (nuova) PFN_EBITDA con EBITDA negativo in esercizio breve.** Interpretazione: entrambe
  le reason (`annualized`, `negative_denominator`); GD-15.
- **A-25 (nuova) V-08(a) sul valore risolto.** Il controllo usa `SP.C.IV` risolto (fornito o
  somma dei figli o zero di schema); se è sconosciuto nessun item.
- **A-26 (nuova) Identità sul precedente.** La reference verifica `CIN = EQUITY +
  QUASI_EQUITY + PFN` e la quadratura anche sul prospetto precedente (la specifica non
  distingue).
- **A-27 (nuova) Ordine delle cause di CASH_RUNWAY.** Con cassa ≤ 0 e flusso non negativo la
  reference riporta `non_positive_cash`; non confrontato (§12).

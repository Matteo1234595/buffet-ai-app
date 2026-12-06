# Golden test del Financial Engine (fs-1.0.0)

Verifica del motore (`forge.finance.engine.analysis.analyze`) contro un'**implementazione di
riferimento indipendente** (`reference.py`) su dataset sintetici (`datasets/GD-*.json`),
secondo `docs/FORMULAS_fs-1.0.0.md` §12 e TEST_PLAN §3.

Regola di indipendenza (CLAUDE.md §3): `reference.py` è scritto solo dalla specifica e dai
moduli di contratto `chart.py` e `model.py`; non importa né copia nulla dal motore. Chi
modifica il motore non modifica questa cartella e viceversa.

## File

| File | Contenuto |
|---|---|
| `reference.py` | Implementazione di riferimento: risoluzione (§2), validazioni V-01…V-09 (§3), aggregati (§4–6), rendiconto (§7), tutti gli indicatori (§8), varianti, annualizzazione, medie, stati e reason di warning. Aritmetica esatta con `fractions.Fraction` (nessun arrotondamento). Contiene anche il caricamento JSON → `Statement`/`AnalysisParameters`. |
| `generate_expected.py` | Scrive (o verifica con `--check`) i risultati attesi dentro ogni dataset. Deterministico. |
| `test_golden.py` | Harness pytest (nessun Postgres). |
| `datasets/GD-01.json` … `GD-11.json` | Dataset sintetici (`entity_ref = FORGE-TEST-GD-xx`). |

## Comandi (da `backend/`)

```
.venv/bin/python -m pytest tests/finance/golden -q            # golden test
.venv/bin/python -m tests.finance.golden.generate_expected    # rigenera gli attesi
.venv/bin/python -m tests.finance.golden.generate_expected --check
```

Rigenerare gli attesi è ammesso solo se cambia la specifica (nuovo formula set) o se si
corregge un errore della reference: la PR deve motivare ogni differenza (CLAUDE.md §3).

## Cosa verifica `test_golden.py`

1. `test_dataset_inventory`: GD-01…GD-11 presenti, `entity_ref` con prefisso `FORGE-TEST-`.
2. `test_reference_reproduces_stored_expected`: gli attesi salvati coincidono con la reference
   (attesi non obsoleti).
3. `test_reference_matches_hand_computed_gd01`: la reference coincide **esattamente** con i
   valori calcolati a mano (sezione "Verifica manuale GD-01").
4. `test_engine_matches_golden` (un caso per dataset × set di parametri), regole §12:
   - il motore restituisce **esattamente** l'insieme di ID di §10;
   - per ogni ID stesso `status`;
   - se l'atteso ha un valore: `|motore − atteso| ≤ 1e-9` (confronto esatto in `Fraction`);
     se l'atteso non ha valore il motore non deve restituirne;
   - per i `warning`: stesso insieme di `code` delle reason;
   - per i `not_computable` le reason **non** sono confrontate (§12);
   - validazioni: coppie (`code`, `severity`) uguali come multiinsiemi (l'attribuzione a
     `statement` non è confrontata, vedi A-05).

   Se `forge.finance.engine.analysis` non è importabile il test **fallisce** con un messaggio
   esplicito (`pytest.fail`), non viene mai saltato.

## Schema JSON dei dataset

```jsonc
{
  "dataset_id": "GD-01",                 // = nome del file
  "title": "…", "description": "…",      // italiano
  "coverage": ["…"],                     // casi coperti (documentazione)
  "formula_set": "fs-1.0.0",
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
modello. Decimali come stringhe; `null` = assente.

```jsonc
{
  "pfn_variant": "pfn_bank_practice", "c3_readily_liquid": false,
  "lease_debt": "640000.00", "intragroup_financial_debt": "450000.00",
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
  "validation": [{"code": "V-07", "severity": "warning", "statement": "current"}],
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
| GD-04 | Start-up in perdita | EBITDA negativo → PFN_EBITDA **warning `negative_denominator`**, CASH_CONVERSION nc; **CASH_RUNWAY** calcolato; DSO > 365 → **V-08**; aumento di capitale; PFN negativa (cassa netta); CE.20 negativo; `pfn_incl_shareholder_loans`. |
| GD-05 | Patrimonio netto negativo | ROE, LEVERAGE, DEBT_EQUITY, PFN_EQUITY, WACC a pesi di bilancio nc; EQUITY_RATIO **warning `negative_equity`**; EBIT negativo (ICR negativo); WACC con `target_debt_weight`; B.10.c, D.19. |
| GD-06 | **Abbreviato** (art. 2435-bis), PDF | Debiti aggregati → FIN_DEBT, PFN, OPERATING_PAYABLES, CCNO, CIN, TRADE_RECEIVABLES, TRADE_PAYABLES e derivati nc; CF_INVESTING calcolato, CF_OPERATING nc; tolleranza PDF di 1 € su V-01 (attivo 1 € sotto il passivo) e V-02 (`SP.B` 1 € sopra la somma); WACC con pesi target senza FIN_DEBT. |
| GD-07 | **Micro** (art. 2435-ter) | Righe dell'abbreviato, senza precedente, debiti aggregati, CE.B.14 negativo → **V-05** warning non bloccante. |
| GD-08 | **Esercizio breve** (275 giorni) | **V-07**; warning `annualized` su ROE, ROI, ROA, ROIC, ASSET_TURNOVER, WORKING_CAPITAL_TURNOVER, EVA; DAYS_FACTOR = 275; precedente di 12 mesi che termina il 31/03; `dscr_bank_simplified`. |
| GD-09 | Varianti (7 set di parametri) | Tutte le varianti PFN (`bank_practice`, `incl_shareholder_loans`, `incl_leases`, `incl_intragroup`), `c3_readily_liquid`, EBITDA `reported`/`core`/`adjusted` (rettifiche positive e negative), DSCR `historical`/`bank_simplified`/`forward_12m_budget`, WACC book/target, COE CAPM/`user_input`; parametri mancanti (`lease_debt`, lista rettifiche vuota, `maintenance_capex`, `debt_service`) e non validi (intragruppo > D.9+D.10+D.11+D.11bis, IVA 1,22, aliquota NOPAT negativa, peso target 1,2, leasing negativo, aliquota WACC 1,5). |
| GD-10 | **Errori deliberati** | V-03 (corrente), V-02 (corrente), V-01 (precedente squadrato di 500 €), V-09 (buco di un giorno), più V-05 e V-07 (precedente di 364 giorni) → tutti i risultati `not_computable` (`validation_failed`). |
| GD-11 | Prospetto **incompleto** (`complete = false`) | Regola 4 di §2 (assente = sconosciuto, mai zero), V-02 saltata sui nodi con figli non risolvibili, V-04 su aggregati forniti, termini a coefficiente nullo (A-07), WACC target senza FIN_DEBT. |

## Verifica manuale GD-01 (validazione della reference)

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

**CIN**
- OPERATING_PAYABLES = D.6 + D.7 + D.12 + D.13 + D.14 = 85.000,00 + 3.650.400,25 + 245.300,00 + 168.200,00 + 410.500,00 = 4.559.400,25
- CCNO = C.I 3.060.950,00 + C.II 4.533.200,80 + D 48.300,00 − 4.559.400,25 − E 62.000,00 = 3.021.050,55
- **CIN** = A 0 + B 9.123.810,30 + 3.021.050,55 + C.III 150.000,00 − P.B 215.000,00 − P.C 1.045.300,00 − D.3 300.000,00 = **10.734.560,85**
- identità: EQUITY + PFN = 7.110.152,00 + 3.624.408,85 = 10.734.560,85 ✓
- CIN 2024 (stesso procedimento) = 8.957.320,50 + 2.746.999,50 + 150.000,00 − 190.000,00 − 990.400,00 − 300.000,00 = 10.373.920,00 (= 6.103.868,95 + 4.270.051,05 ✓)

**ROE** = 1.306.283,05 / ((6.103.868,95 + 7.110.152,00) / 2) = 1.306.283,05 / 6.607.010,475 = **0,197711666…**

**ROI** = 2.183.163,30 / ((10.373.920,00 + 10.734.560,85) / 2) = 2.183.163,30 / 10.554.240,425 = **0,206851768…**

**DSO** = 4.210.500,80 / (18.450.320,55 × 1,22) × 365 = 4.210.500,80 / 22.509.391,071 × 365 = **68,2751828…** giorni

**CF_OPERATING**
- ΔP.B = 25.000,00; ΔP.C = 54.900,00; ΔC.I = 310.700,10; ΔC.II = 266.000,40; ΔD = 4.200,00; ΔP.E = 4.000,00
- D_FIN 2025 = 300.000 + 5.250.000 + 120.000 = 5.670.000,00; 2024 = 300.000 + 5.970.000 + 135.000 = 6.405.000,00 → ΔD_FIN = −735.000,00
- ΔSP.P.D = 10.229.400,25 − 10.661.550,80 = −432.150,55 → ΔD_NONFIN = 302.849,45
- **CF_OPERATING** = 1.306.283,05 + 1.145.450,75 + (15.000,00 − 0) + 25.000,00 + 54.900,00 − 310.700,10 − 266.000,40 − 4.200,00 + 302.849,45 + 4.000,00 = **2.272.582,75**
- CF_INVESTING = −166.489,80 − 1.145.450,75 − 15.000,00 − 0 = −1.326.940,55; CF_FINANCING = −735.000,00 + (1.006.283,05 − 1.306.283,05) − 0 = −1.035.000,00 (dividendi 300.000)
- quadratura: 2.272.582,75 − 1.326.940,55 − 1.035.000,00 = −89.357,80 = ΔC.IV (1.745.591,15 − 1.834.948,95) ✓

## Ambiguità della specifica e interpretazione adottata

Punti di `FORMULAS_fs-1.0.0.md` non univoci o contraddittori emersi nella trascrizione; i
marcatori `[A-nn]` compaiono nel codice di `reference.py`. Da chiudere con un aggiornamento
della specifica (nuova versione dello spec o errata di fs-1.0.0).

- **A-01 (contraddizione) Tolleranza PDF vs identità esatte.** Con `source_kind = pdf`
  V-01/V-02/V-04 accettano differenze fino a 1 €, ma §6 impone `CIN = EQUITY + PFN` *esatta* e
  §7 `CF_CASH_RECONCILIATION_DIFF = 0`, pena errore interno. Un PDF con dettaglio dei debiti
  squadrato di ≤ 1 € passa le validazioni e fa sollevare un errore al motore. Interpretazione:
  la reference solleva `AssertionError` come il motore; i dataset non contengono questo caso
  (GD-06 squadra di 1 € solo dove PFN/CIN/CF_NET_CHANGE sono nc). Va normato (identità entro
  TOL, o differenza esposta come voce di quadratura).
- **A-02 EBITDA reported, due formule.** `VALUE_ADDED − CE.B.9` e `CE.AB + B.10 + B.12 + B.13`
  sono equivalenti solo se `CE.AB = CE.A − CE.B` esattamente: differiscono con CE.AB fornito e
  tolleranza PDF, e hanno disponibilità diversa se alcune voci sono ignote (GD-11: CE.AB noto,
  VALUE_ADDED no). Adottata la prima (normativa), la seconda è letta come commento.
- **A-03 V-02 sulle foglie e sugli aggregati senza dettaglio.** "Ogni nodo con valore fornito,
  con figli tutti risolvibili": per una foglia la condizione è vacuamente vera con somma 0.
  Interpretazione: solo nodi con almeno un figlio. Conseguenza letterale non risolta: in un
  prospetto ordinario `complete = true` un aggregato fornito senza le sue foglie dà V-02 errore
  (le foglie assenti valgono 0). V-02 si applica anche ai nodi memo e a CE.21/CE.PRE_TAX.
- **A-04 V-04 con CE.A o CE.B non risolvibili.** Non specificato: controllo saltato (come
  V-03 "se entrambi risolvibili").
- **A-05 Attribuzione di V-06 e V-09.** Controlli tra due prospetti: attribuiti a
  `statement = "current"`; V-06 è un solo item; confronto esatto (tolleranza 0, "valore
  diverso"); codici non risolvibili nel precedente ignorati; `comparative` vuoto = assente.
  Il golden non confronta `statement`.
- **A-06 Ambito di V-08.** "Dopo il calcolo": eseguita solo se non ci sono errori bloccanti
  (altrimenti non c'è calcolo) e solo sul corrente; soglia stretta `> 365`; `SP.C.IV < 0` sul
  valore risolto del corrente (una cassa negativa fornita come foglia produce anche V-05).
  Nessun dataset ha cassa negativa.
- **A-07 Termini con coefficiente di variante nullo.** `C3 × C.III`, `(1 − C3) × C.III`,
  `SH × D.3`, `(1 − SH) × D.3`, `LS × lease_debt`, `IG × …`: se il coefficiente è 0 la voce non
  è un input (una C.III ignota non rende nc `CURRENT_FIN_ASSETS` con `c3_readily_liquid =
  false`). Coperto da GD-11.
- **A-08 Parametri puntuali e esercizio precedente.** `lease_debt` e
  `intragroup_financial_debt` sono consistenze alla data di chiusura corrente, ma servono anche
  per `X_prior` (avg(CIN) in ROI/ROIC/ASSET_TURNOVER/EVA, ΔCIN in FCFF, ΔFIN_DEBT in FCFE,
  ΔCCNO in DSCR bancario con variante intragruppo). La specifica tace. Interpretazione: **non
  disponibili per il precedente** → i valori del precedente che dipendono dalla variante sono nc
  (medie → `missing_prior_value`, Δ → nc). Nota di trasparenza: la prima stesura applicava lo
  stesso valore a entrambi gli esercizi; il golden ha mostrato che il motore non lo fa e la
  reference è stata allineata perché riusare il saldo corrente per l'anno precedente sarebbe un
  dato inventato (CLAUDE.md §2.2). Conseguenza: con `pfn_incl_leases`/`pfn_incl_intragroup` e
  un precedente fornito ROI, ROIC, ASSET_TURNOVER, EVA, FCFF, FCFE (e WCT con intragruppo) non
  sono mai calcolabili. Proposta: parametri distinti per il precedente. Coperto da GD-09.
- **A-09 Parametri non usati dalla variante scelta.** Ignorati e non validati (es.
  `lease_debt` negativo con `pfn_bank_practice`, rettifiche EBITDA con `ebitda_reported`,
  `maintenance_capex` con `dscr_historical`). Nessun controllo di dominio è previsto per
  `cost_of_equity`, `cost_of_debt`, input CAPM, `maintenance_capex`, componenti di
  `debt_service` (solo la somma deve essere > 0) e importi delle rettifiche.
- **A-10 Annualizzazione ed esercizi bisestili.** Fattore `365 / period_days` solo per gli ID di
  §1.6; un esercizio di 12 mesi di 366 giorni non è annualizzato e usa DAYS_FACTOR = 365 (GD-03);
  CASH_RUNWAY usa sempre `period_days × 12 / 365`. Lo stato `warning annualized` si applica
  solo quando il valore è calcolato (nc prevale).
- **A-11 ROIC_WACC_SPREAD in esercizio breve.** Usa ROIC annualizzato ma, per §1.8 (le reason
  warning non si propagano), è `ok` senza `annualized`; EVA invece è nella lista di §1.6 ed è
  `warning`.
- **A-12 COST_OF_EQUITY con entrambi gli input.** Se sono forniti sia `cost_of_equity` sia
  `capm`, prevale `cost_of_equity` (variante `user_input`), come da "se fornito" (GD-03).
- **A-13 Condizioni del WACC.** EQUITY ≤ 0, FIN_DEBT + EQUITY ≤ 0 e FIN_DEBT < 0
  (`invalid_parameter`) valgono solo con pesi di bilancio: con `target_debt_weight` FIN_DEBT ed
  EQUITY non sono input, quindi il WACC è calcolabile anche con PFN non disponibile (GD-05,
  GD-06, GD-11). Con pesi target `wE = 1 − wD`. "Assenti → nc" letto come `missing_parameter`.
- **A-14 Nodi memo nello schema abbreviato.** `SP.C.II.OLTRE` e `SP.P.D.OLTRE` sono righe
  dell'abbreviato: se assenti in un prospetto completo valgono 0 anche quando alcune foglie
  `.O` sono fornite (la regola 2 fallisce, la regola 3 dà 0). Applicato alla lettera; non
  esercitato dai dataset.
- **A-15 V-01 con totali non determinabili.** Un prospetto incompleto senza totali forniti è
  sempre bloccato ("totali non determinabili" è `error`). GD-11 fornisce i totali per poter
  calcolare.
- **A-16 Precedenza e codici delle cause di nc.** Non normati (§12 non li confronta). La
  reference usa: `requires_prior_period` senza precedente, `missing_prior_value` per le medie,
  `missing_input` per Δ con valore del precedente ignoto, `missing_parameter` per
  `debt_service`/`maintenance_capex`/`lease_debt` assenti.
- **A-17 Validazioni sul precedente.** "Eseguite su corrente e precedente": V-01…V-05 e V-07
  anche sul precedente (GD-10: V-07 sul precedente di 364 giorni); V-08 solo sul corrente.
- **A-18 Letture letterali da confermare.** TRADE_RECEIVABLES = C.II.1 include la quota oltre
  l'esercizio (mentre LIQ_DEFERRED usa solo l'entro); ASSET_TURNOVER è rapportato al CIN medio,
  non al totale attivo come suggerisce il nome; DIO con `B.6 + B.11 ≤ 0` è nc.
- **A-19 CASH_RUNWAY con liquidità negativa.** Darebbe mesi negativi; non normato, nessun
  dataset lo esercita.
- **A-20 Rendiconto parziale.** Nello schema abbreviato CF_INVESTING è calcolabile mentre
  CF_OPERATING/CF_FINANCING no (D_FIN ignoto); la specifica non dice se il rendiconto debba
  essere calcolato "tutto o niente". Interpretazione: per ID (GD-06).
- **A-21 Esercizio che inizia il 29 febbraio.** È di 12 mesi se termina il 28 febbraio
  dell'anno successivo (stessa semantica di `Statement.is_twelve_months`); non esercitato.
- **A-22 Elementi non confrontati dal golden.** `variants`, `inputs` (lineage), `unit`,
  messaggi e `refs` delle validazioni: §12 non li include; restano da coprire con test unitari.

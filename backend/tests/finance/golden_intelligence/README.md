# Golden GI-01…GI-08: riferimento indipendente di `rs-1.0.0` (M2b.3)

Riferimento in `Fraction` esatta del Financial Intelligence Engine. È scritto **solo** da
`docs/RULES_rs-1.0.0.md` (v1.2) e `docs/FORMULAS_fs-1.1.0.md` (RULES §16.5, CLAUDE.md §3).
Non importa né legge il pacchetto `forge.finance.intelligence` né i suoi test. Legge solo i
fixture congelati di questa cartella.

## File

| File | Contenuto |
|---|---|
| `reference.py` | Riferimento: comparabilità (§5), variazioni (§6), trend (§7), confronto tra entity (§8), DuPont 3/5, ROI2, ponti dell'EBITDA (§9), Shapley (§10), direzioni (§11), policy illustrativa e del cliente (§12), le 19 regole (§13), messaggi (§14, appendice B), motivazioni, `ref` e il loro ordine (§4), ordine canonico dei valori (§16.6) |
| `build_fixtures.py` | Costruisce i fixture `fixtures/GI-xx.json` da prospetti sintetici. Emula `fs-1.1.0` in `Decimal` (precisione 28, ROUND_HALF_EVEN) con il lineage di RULES §3.4 e i messaggi del motore. `--check` fallisce se un fixture non è aggiornato |
| `generate_expected.py` | Scrive `expected/GI-xx.json` dal riferimento. `--check` fallisce se un file non è aggiornato (stesse convenzioni di `tests/finance/golden/`) |
| `fixtures/GI-01.json` … `GI-08.json` | Fixture congelati: forma di RULES §16.4, richieste nella forma canonica di §5.5 |
| `expected/GI-01.json` … `GI-08.json` | Risultati attesi per ogni richiesta |
| `test_reference_examples.py` | Il riferimento contro tutti gli esempi della specifica: E-04 (a, b), E-06, E-07 (T = 3 e T = 4), E-08 (con e senza Epsilon), E-09a/b/c/d, E-10a/b/c, L1…L11, F1…F7, DET-01 (anche serie dal 2022 e `a_0` bloccata), DET-02 (anche ROE 2024 = 0.08), DET-03 (anche 184 giorni, PFN -50000, PFN 400000 → 520000), DET-04, COE-01…COE-05 (anche DPO non calcolabile), ogni `message_it` di B.4 e l'esempio di §15.2 |
| `test_golden_intelligence.py` | Inventario (8 fixture, prefisso `FORGE-TEST-`, `fs-1.1.0`, i quattro tipi di richiesta), fixture e attesi aggiornati, coerenza di stati, motivazioni ed esiti, `value` entro 1e-9 da `value_fraction`, termini vietati di §14.5 nei `message_it` (segmenti del motore esclusi) |

## Comandi (da `backend/`)

```
.venv/bin/python -m pytest tests/finance/golden_intelligence -q
.venv/bin/python -m tests.finance.golden_intelligence.build_fixtures [--check]
.venv/bin/python -m tests.finance.golden_intelligence.generate_expected [--check]
```

Se si modifica il riferimento o un dataset, si rigenerano prima i fixture, poi gli attesi, e
si motiva la modifica nella PR (CLAUDE.md §3).

## Forma degli attesi

Ogni file contiene `fixture`, `rule_set`, `formula_set` e `runs[]`, uno per richiesta, nello
stesso ordine:

- `trend`, `decomposition`, `entity_comparison`: `values[]`, cioè le righe
  `intelligence_value` di §15.1 nell'ordine di §16.6. Ogni riga ha `result_id`, `entity_id`,
  `analysis_id`, `period_end`, `status`, `value`, `value_fraction`, `unit` e `reasons`
  (`code`, `source`, `ref`, `message`). `value` è il decimale esatto oppure, se non termina,
  ROUND_HALF_EVEN a 40 cifre. `value_fraction` è il razionale esatto `p/q`.
- `alert_evaluation`: `disabled_rules` ed `evaluations[]` nella forma e nell'ordine di §15.2,
  compresi `inputs`, `derived` (con `value_fraction`), `parameters`, `template_id` e
  `message_it`.

## Confronto (per l'harness dell'orchestrator, RULES §16.5)

- **Valori**: per ogni riga, stesso `result_id`, `analysis_id` e `status`; stessa sequenza
  di (`code`, `source`, `ref`, `message`); se c'è un valore,
  `|valore − Fraction(value_fraction)| ≤ 1e-9`. Conviene confrontare anche l'ordine delle
  righe (§16.6).
- **Valutazioni**: per ogni regola × soggetto × esercizio, stesso `outcome`, stessa
  `severity`, stessa sequenza di motivazioni, stesso `message_it` e stesso `disabled_rules`.
- `inputs`, `derived`, `parameters` e `template_id` sono attesi esatti secondo la specifica,
  ma §16.5 non li elenca tra i campi del confronto: l'harness può confrontarli come
  informativi. I `derived` vanno confrontati con la tolleranza dei valori.

## Note sui fixture

- **Viste sintetiche.** Tutti i fixture hanno `"synthetic_view": true` e nessun campo
  `statements`: sono costruiti da `build_fixtures.py`, che emula il motore senza importarlo.
  Il test FI-03 (riesecuzione del motore sui prospetti, §16.4) quindi non si applica: li salta
  tutti. I valori delle viste seguono le formule di `fs-1.1.0`, ma **non sono riprodotti dal
  motore**. Se serve la riproduzione, i fixture vanno rigenerati dal motore con i prospetti
  ed è il riferimento a dover confermare gli attesi.
- **Percorso.** §16.4 colloca i fixture in `backend/tests/finance/intelligence/golden/fixtures/`.
  Qui stanno in `backend/tests/finance/golden_intelligence/fixtures/`, perché la consegna di
  M2b.3 chiede questa cartella e vieta di leggere `backend/tests/finance/intelligence/` per
  mantenere l'indipendenza. Lo spostamento è una decisione dell'orchestrator.
- **Guardie (AR-15).** Il riferimento rifiuta (`SpecError`) i dataset con un valore a meno di
  `1e-12` da una soglia o da un punto di arrotondamento della presentazione senza esserci
  esattamente sopra. Rifiuta anche quelli con identità violate (`InvariantViolation`: ponte con
  residuo non nullo, CHECK fuori da `TOL`, EBITDA diverso dalla somma delle voci). Il margine
  di `1e-12` è più ampio del `1e-20` di §16.5, quindi più prudente.
- **Uguaglianze esatte.** Le uguaglianze compaiono solo dove sono rappresentabili esattamente,
  per esempio GI-08 2023 con `CURRENT_RATIO` = 1, ICR = 1.5 e calo dell'EBITDA margin = 0.03.

## Copertura

| GI | Contenuto (campo `coverage` del fixture) |
|---|---|
| GI-01 | ALFA 2021–2024, 12 mesi: le 19 regole con la policy illustrativa ed esiti misti; DELTA e TREND (T = 4 e T = 2); DuPont 3/5 con i dati di E-09a; ROI2; Shapley a 3, 5 e 2 fattori; BRIDGE con `-0.00`; VOLMARGIN; LIV-06 con valore |
| GI-02 | Esercizi di 365 e 366 giorni equivalenti; esercizio breve di 181 giorni (`annualized`, `period_length_differs`, DuPont annualizzato); esercizio a cavallo d'anno successivo |
| GI-03 | `average` closing_only contro avg_two_point; `ebitda` reported contro core (BRIDGE, VOLMARGIN, PFN_EBITDA, DSCR con chiave `ebitda` diversa, AR-20); `nopat_tax_rate` transitivo su ROIC; `vat_rate` uguale (`0.22`/`0.220`), nullo (V-09) e diverso (COE-01 dal lineage di DSO) |
| GI-04 | `a_0` bloccata (prevale `insufficient_history`, DET-01 dà `analysis_blocked`, V-04); `prior_snapshot_id` NULL; `prior_snapshot_differs`; TREND bloccato e con avvisi |
| GI-05 | Schema abbreviato: `missing_input` propagati; DSCR con `missing_parameter` e `requires_forecast_module`; ICR con oneri nulli; DPO con acquisti nulli |
| GI-06 | EBT ed EBIT negativi (`sign_not_interpretable`); EBT = 0 ed EBIT = 0 (`zero_denominator`); BRIDGE nelle varianti reported, core e adjusted (ADJUSTMENTS); `non_positive_base`; PFN_EBITDA `negative_denominator` |
| GI-07 | Gruppo di 5 entity più una bloccata: ROE come E-08 (mediana pari 0.14); mediana dispari; `period_differs`; `variant_mismatch`; `input_not_interpretable`; `parameter_differs`; riferimento non calcolabile (C2), membro bloccato (C3), riferimento bloccato (C4, AR-24) |
| GI-08 | Valori esattamente sulle soglie; disambiguazione (0,9999x contro 1,0000x; 1,4999x contro 1,5000x); policy del cliente (tre provenienze, FAT-04, COE-02 e COE-05 disattivate) contro illustrativa; PFN_EBITDA `negative_denominator` in LIV-05, DELTA, TREND e DET-02; DET-03 su PFN e FIN_DEBT (`lower_is_favourable`) |

## Ambiguità della specifica e letture scelte

Ogni lettura è marcata nel codice con `[AMB-xx]`, quando ha un punto preciso.

| ID | Sezione | Problema | Lettura scelta |
|---|---|---|---|
| AMB-01 | §5.4, §4.7 | Non è detto se `variant_mismatch` si verifichi anche quando uno dei due valori è `not_computable`. Le `variants` esistono comunque nel `metric_value`, e per la mediana §4.7 lo dice in modo esplicito | Le `variants` si confrontano sempre (tranne che per le analisi bloccate). Una coppia può portare insieme `variant_mismatch` e `input_not_computable` (GI-03 DSCR, GI-05 DSCR) |
| AMB-07 | §8, §4.7 | `period_differs` sulla mediana: "le `period_end` dei membri (tutti)". Non è detto se contino anche i membri esclusi o bloccati | Contano tutti i membri, esclusi e bloccati compresi; il `ref` li elenca tutti nell'ordine della richiesta (GI-07 C1, dove Delta è escluso) |
| AMB-10 | §9.2, §4.6 | `TAX_BURDEN = NET_INCOME / PRE_TAX_INCOME` usa `NET_INCOME`, che non è tra gli input dichiarati di DUPONT5 (§4.6; E-04 b). Non è definito che cosa accada se `NET_INCOME` ha avvisi o non è calcolabile | `NET_INCOME` si legge solo come valore, senza propagarne le motivazioni. Se non fosse calcolabile il riferimento si ferma (`SpecError`); nessun dataset ha questo caso. La specifica dovrebbe dichiararlo |
| AMB-11 | §9.4 | Con `variant_mismatch` tra `a_{t−1}` e `a_t`, non è detto quali righe `BRIDGE:<voce>` esistano, visto che l'insieme delle voci dipende dalla variante | Le voci sono quelle della variante di `a_t` (l'analisi di attribuzione), tutte `not_computable` (GI-03 2023) |
| AMB-12 | §9.5 | I requisiti di VOLMARGIN (stessa variante, durata equivalente) non hanno una riga in §4.7 che fissi numero e `ref` delle motivazioni | Controlli di coppia generici (§5.3, §5.4) su ogni input dichiarato (`EBITDA`, `REVENUE`, `EBITDA_MARGIN`). Ne segue una motivazione per indicatore: `period_length_differs` due volte (EBITDA, REVENUE), `variant_mismatch` due volte (EBITDA, EBITDA_MARGIN) |
| AMB-13 | §16.6 punto 3 | Per `BRIDGE` l'ordine delle componenti è "l'ordine della tabella dei pesi", ma la tabella dipende dalla variante, e il punto 3 non dice se la posizione sia l'indice nella tabella della variante | La posizione è quella della voce nella tabella di `ebitda_reported`. L'elenco di `ebitda_core` ne è una sottosequenza, quindi l'ordine relativo non cambia. Poi `ADJUSTMENTS`, poi `RESIDUAL`. Con un ordinamento stabile le due letture producono le stesse righe |

Punti verificati e **non** ambigui, segnalati perché un'implementazione potrebbe sbagliarli:

- §4.4.5: le motivazioni del motore seguono la motivazione `rs` che le introduce. In
  `CMP.VALUE` sono copiate senza motivazione `rs` (§4.7).
- §13.4: la procedura di DET-02 determina l'esito appena possibile. Con `k` = 2, nel 2023
  di GI-08 (CURRENT_RATIO 1,00x → 1,00x) l'esito è `not_triggered`, non
  `insufficient_history`, perché la prima variazione esaminata non è peggiorativa.
- §14.3: la disambiguazione porta **entrambi** i numeri allo stesso numero di decimali
  (GI-08: «0,9999x, inferiore al minimo di 1,0000x»).
- §8 e AR-24: con il riferimento bloccato la mediana è `not_computable` con il solo
  `analysis_blocked` [`analysis:r`] (GI-07 C4).

## Limiti noti

- Il riferimento non rifà la validazione della richiesta e della policy di §5.6 (codici
  422/404/403). Solleva `RequestError` solo per i casi che incontra (gruppo troppo piccolo,
  scomposizione non ammessa, analisi o policy assente). FI-10 resta ai test del pacchetto.
- `results_hash` e `request_hash` (§16.6, §5.5) non sono calcolati: sono coperti da FI-05.

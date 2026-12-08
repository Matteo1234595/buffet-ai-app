# Seconda verifica indipendente: revisione 1.2 di `docs/RULES_rs-1.0.0.md` (rs-1.0.0)

- **Data:** 2026-12-08
- **Revisore:** agente distinto dall'autore (CLAUDE.md §4bis). È lo stesso revisore della verifica precedente (`M2b0-rules-spec-recheck-2026-12-08.md`) e non ha scritto la specifica né le modifiche della 1.2.
- **Oggetto:**
  - versione 1.2 di `docs/RULES_rs-1.0.0.md`, che dichiara risolti V-01…V-18 (§20);
  - modifiche collegate in `docs/M2B_PROPOSAL.md`, `docs/PRODUCT_SPEC.md` §5.8, `docs/DATABASE_SCHEMA.md` §6bis, `docs/TEST_PLAN.md` §2.2 e §3bis, `docs/traceability.csv`.
- **Fonti di confronto:** codice del motore (`registry.py`, `reasons.py`, `indicators.py`, `_calc.py`, `analysis.py`) e `CLAUDE.md`.
- **Metodo:**
  - La tabella di §20 non è stata presa per buona: ogni rilievo è stato verificato sul testo.
  - Ho ricostruito a mano, con le sole regole di §4.4–§4.7, le motivazioni ordinate e i `ref` di E-04, di due casi TREND, di due casi `CMP.VALUE` e di un caso `CMP.MEDIAN`.
  - Ho rieseguito con Python `-I` gli script della verifica precedente:
    - ricalcolo `Decimal` (precisione 28, `ROUND_HALF_EVEN`) e `Fraction` di tutti gli esempi;
    - costruzione indipendente dei 30 messaggi di B.4 e di quello di §15.2;
    - confronto AST dei nomi di A.1 con `registry.py`;
    - termini vietati con l'elenco nuovo.
  - Gli script sono solo nello scratchpad di sessione. Non è stato modificato alcun file oltre a questo.
  - Nei file letti non c'è testo rivolto agli agenti.

## 1. V-01, V-02, V-03 e R-02: verifica sul testo

### Regola unica (§4.4.5) e tabelle (§4.6, §4.7)

La chiave di ordinamento è definita senza lacune:
1. rango del codice;
2. posizione dell'input dichiarato del primo token `metric:` (0 per i codici senza `metric:`);
3. tupla delle posizioni delle analisi.

Le motivazioni del motore seguono la motivazione che le introduce. La deduplicazione avviene dopo l'ordinamento.

Ho cercato pareggi possibili e non ne ho trovati. Le motivazioni che non contengono `metric:` hanno codici propri, quindi non si mescolano con le altre. Ogni motivazione per input (COE-01, FAT-04, DuPont) ha una posizione diversa. In `CMP.MEDIAN` ogni membro dà una tupla diversa.

§7, §10.2 e DET-02 rinviano alla regola. La formula «dalla più recente alla meno recente» è stata eliminata.

### Casi ricostruiti

**E-04 (a)**, `SHAPLEY.DUPONT3.NM` 2024, con NET_MARGIN non calcolabile nel 2023 e ROE non calcolabile nel 2024. Input: ROE 0, ROA 1, NM 2, REVENUE 3. Si ottiene:
1. `input_not_computable` [`metric:ROE@<a_2024>`];
2. il relativo motivo del motore;
3. `input_not_computable` [`metric:NET_MARGIN@<a_2023>`];
4. il relativo motivo del motore.

Coincide con la specifica. Anche i messaggi del motore citati coincidono con `indicators.py`: «i ricavi», «il patrimonio netto medio».

**E-04 (b)**, `SHAPLEY.DUPONT5.INTEREST_BURDEN` 2024:
1. `prior_snapshot_differs` [`analysis:<a_2024>`];
2. `sign_not_interpretable` PTI@2023;
3. `sign_not_interpretable` PTI@2024;
4. `sign_not_interpretable` EBIT@2023;
5. `sign_not_interpretable` EBIT@2024.

Coincide con la specifica. Rango 2 prima di 4; poi input 4 prima di 5; poi ordine cronologico.

**TREND, caso bloccante** (costruito dal revisore): ROE con T = 3.
- Dati: `a_0` non calcolabile (motore `non_positive_denominator`); `a_2` con `average` diverso da `a_1`; `prior_snapshot_id` di `a_2` diverso dallo snapshot corrente di `a_1`.
- Unione delle motivazioni di `DELTA_ABS`:
  - coppia (0,1): `input_not_computable` [m(a_0)] + motore;
  - coppia (1,2): `variant_mismatch` [m(a_1), m(a_2)] e l'avviso `prior_snapshot_differs`.
- Filtro di §4.4.2–4: restano solo le bloccanti.
- Ordine: `variant_mismatch` [`metric:ROE@a_1`, `metric:ROE@a_2`], poi `input_not_computable` [`metric:ROE@a_0`], poi il motore.
- Stato `not_computable`, attribuito ad `a_2` (§7, §15.1).

Il risultato è univoco.

**TREND, caso con avvisi:**
- Dati: T = 3; `a_1` con `annualized` (esercizio breve, ROE di classe `normalized`); `a_2` con `prior_snapshot_differs`.
- L'unione contiene `input_warning` [m(a_1)] in due coppie; la deduplicazione lo riduce a uno.
- Esito: [`prior_snapshot_differs` [`analysis:a_2`], `input_warning` [`metric:ROE@a_1`], motore `annualized` [`metric:ROE@a_1`]], stato `warning`.

Il risultato è univoco.

**`CMP.VALUE`:**
- E-08, `@<delta>`: solo il motore `non_positive_denominator` [`metric:ROE@<a_delta>`], come nella specifica.
- Membro con `annualized`: `warning` con il solo motore `annualized` [`metric:ROE@<a_e>`], senza `input_warning`. È l'eccezione dichiarata in §4.4.5 e §4.7.

**`CMP.MEDIAN`** (costruito dal revisore):
- Ordine di richiesta: Alfa 0.10, Beta 0.18 (riferimento `r`), Gamma bloccata, Delta non calcolabile, Epsilon 0.20 con `annualized` e chiusura al 30/06. Varianti uguali.
- Inclusi Alfa, Beta ed Epsilon (m = 3): mediana 0.18, attribuita a Beta.
- Motivazioni:
  1. `input_warning` [`metric:ROE@<a_eps>`] + motore `annualized`;
  2. `members_excluded` [`entity:<gamma>`, `entity:<delta>`];
  3. `period_differs` [i cinque `entity:` in ordine di richiesta].

Il risultato è univoco. Anche il caso «`r` non calcolabile» (esclusa, ma termine dei confronti) è definito.

### Attribuzione (V-03)

La tabella di §15.1 copre ogni famiglia di risultati. `analysis_id` non è mai NULL, e la coppia (`result_id`, `analysis_id`) è unica anche per `CMP.*`, perché il suffisso è `@<entity_id>` e la mediana è attribuita a `r`. È coerente con la PK di DATABASE_SCHEMA §6bis. L'ordine di §16.6 per `results_hash` è completo.

**Esito.** V-01, V-02 e V-03 sono **risolti**; R-02 è **risolto**. I residui sono minori: V2-01 (Bassa) e V2-05 (Info).

## 2. V-04…V-11 (Bassa)

| Rilievo | Stato | Nota |
|---|---|---|
| V-04 | Risolto | Eccezione in §4.4.1; esempio DET-01 con `t = 0` bloccata; caso in GI-04 (specifica e TEST_PLAN). |
| V-05 | Risolto | Elenco completo di §5.6. Va precisato l'ordine rispetto ai controlli di accesso (V2-02). |
| V-06 | Risolto | §8, §12.1.4, §12.1.8: 404 prima di 422; 403 con sola lettura; elenchi filtrati. Allineati FR-INT-03, FR-INT-06 e FI-11. |
| V-07 | Risolto | §12.2: NFKC, lunghezze, Cc/Cf, termini vietati, «Testo del cliente», mai in `message_it`. Restano falsi positivi frequenti (V2-03). |
| V-08 | Risolto | Elenco esteso. La scansione con le 27 espressioni non trova occorrenze nei testi `rs`, nelle etichette né nei 30 messaggi. Le collisioni escluse sono dichiarate e corrette. |
| V-09 | Risolto | §5.4: un valore nullo vale come assente; caso in GI-03. |
| V-10 | Risolto | §13.1 e DET-02: input senza ripetizioni, `derived` vuoti con `not_evaluable`; ordine canonico in §16.6. |
| V-11 | Risolto | §5.5: schema e forma canonica per i quattro `kind`; parametri dei fixture definiti. Manca il campo del digest nei fixture (V2-06). |

V-12…V-18 (Info): tutti risolti nel testo.

## 3. Numeri nuovi o modificati

- **E-08:** `CMP.DIFF_REF` Alfa = `-0.08`, Gamma = `-0.13`; mediana a 3 = `0.10`; con Epsilon = `(0.10 + 0.18) / 2 = 0.14`. Ricalcolati: corretti.
- **E-10c / §10.6:** la formula ora scritta, `[(R₁·m₀ − R₀·m₀) + (R₁·m₁ − R₀·m₁)] / 2`, cioè l'algoritmo di §10.2, dà `24333.33333333333333333333335`; la forma di §9.5 dà `…333`. Corretto (V-12 chiuso).
- Tutti gli altri esempi sono ricalcolati e invariati: E-06, E-07 (anche OLS esatta), E-09a…d, E-10a/b (incluse le frazioni esatte), DET-01…DET-04, COE-01…COE-05.

## 4. Sostituzioni del segno meno (V-13)

- I 30 messaggi di B.4 e quello di §15.2, costruiti in modo indipendente dai template, coincidono ancora **carattere per carattere**.
- Tutti i 38 valori di controllo (risultati degli esempi e valori letterali) sono presenti nel testo con il `-` ASCII.
- I «−» Unicode rimasti stanno solo in operatori e indici delle formule (`V_t − V_{t−1}`, `a_{T−1}`, `*t−1*`) e in una somma mista di E-07 (`-0.36 − 0.10 + …`), con risultato invariato.
- Il file precedente non è disponibile, quindi non ho potuto contare le 45 sostituzioni una per una. Nessun numero e nessun messaggio risulta alterato.

## 5. Modifiche a `docs/M2B_PROPOSAL.md`

- **Nota di precedenza.** Aggiunta in testa. Elenca solo divergenze tecniche già accettate dalle review: tolleranza relativa (AR-03), termini vietati (AR-07), EBT/EBIT = 0, colonne della policy, codici di errore, divieto di aggregati in UI.
- **Criterio di §9.2 esteso alla UI.** È una **restrizione** coerente con D-M2b-3 (UI inclusa) e con PRODUCT_SPEC §7 (nessuno scoring).
- **Decisioni approvate.** D-M2b-1…D-M2b-5 e il perimetro di §3 non cambiano.
  - L'unico allentamento è la tolleranza: da `1e-20` assoluta a relativa. È tecnicamente necessario e già accettato (AR-03).
  - La clausola però è generale («dove divergono, prevale la specifica»): potrebbe essere letta come autorizzazione a scavalcare con la specifica anche le decisioni del fondatore (V2-04).

## 6. Coerenza dei documenti collegati

- **DATABASE_SCHEMA §6bis:**
  - un'unica colonna `rules` con la provenienza annidata, `content_hash` su `{rule_set, sector_label, rules}`;
  - `CHECK` con `jsonb_path_exists` a due argomenti, funzione immutabile e quindi ammessa;
  - PK `(run_id, result_id, analysis_id)` con `analysis_id` sempre valorizzato;
  - ruoli `group_reference`;
  - creazione 404/403 e lettura 404.

  Tutto coerente con la specifica.
- **PRODUCT_SPEC:** FR-INT-03 (404/403, elenchi filtrati, nessun aggregato in UI) e FR-INT-06 (autorizzazioni, visibilità, testi del cliente) sono coerenti.
- **TEST_PLAN:** GI-03, GI-04 e GI-07 sono aggiornati. FI-10 copre i codici di §5.6 e il digest; FI-11 copre 404/403, elenchi e visibilità delle policy; FI-12 copre l'assenza di aggregati in UI e il «Testo del cliente». FI-05 copre `request_hash` canonico. Tutto coerente.
- **traceability.csv:** 56 righe, tutte con 6 campi; FR-INT-01…08 `not_started`; riferimenti a §4.7, §5.5, §5.6, FI-05, FI-10, FI-11, FI-12; migrazione `0010`. Coerente.
- **Motore:** il `FORMULA_SET_DIGEST` citato in §3.3 esiste in `registry.py` ed è salvato in `analysis_run.formula_set_digest`. I 35 nomi di A.1 coincidono ancora con il registry.

## 7. AR-23 e AR-24

- **AR-23** (falsi positivi dei termini vietati sui testi del cliente): accettabile come scelta aperta, con il parere M7 come decisore. Il caso più frequente va però risolto subito: «Delibera del Consiglio di amministrazione» è rifiutata da `\bconsigli` (V2-03).
- **AR-24** (mediana con `r` bloccata → `not_computable` [`analysis_blocked`]): la scelta prudente è accettabile. La motivazione scritta però è inesatta: un'analisi bloccata **ha** le `variants` (V2-01).

## Rilievi

| ID | Severità | Posizione | Problema | Cosa fare |
|---|---|---|---|---|
| V2-01 | Bassa | §4.7 (`CMP.MEDIAN`), AR-24 | Il testo dice che «le `variants` dei membri bloccati non si confrontano (non hanno valori)» e che, con `r` bloccata, mancano «le `variants` di `r`». Nel motore un'analisi bloccata salva per ogni indicatore un risultato `not_computable` [`validation_failed`] **con** `variants` (`_calc.blocked` → `variants_for`). Inoltre non è detto se per un membro bloccato si confronti la **classe di durata** (`period_length_differs`), che esiste comunque. Due implementazioni possono divergere su GI-07 con un indicatore `flow`. | Correggere la motivazione di AR-24 (per esempio: «i dati di un'analisi bloccata non sono affidabili»). Dichiarare che i membri bloccati non partecipano né al confronto delle varianti né a quello della durata, oppure il contrario, e aggiungere il caso a GI-07. |
| V2-02 | Bassa | §12.1.8 ultimo punto, §5.6, §8 | «Le validazioni di forma della richiesta (422 di §5.6) … precedono questi controlli» può far leggere *tutti* i 422 di §5.6 come precedenti al 404 `analysis_not_found`. Alcuni però dipendono dai dati delle analisi: `formula_set_mismatch`, `duplicate_period`, `mixed_entities`, `non_consecutive_periods`, `duplicate_entity`, `reference_entity_invalid`. Se precedono il controllo di accesso, rivelano qualcosa (entity, esercizio) di analisi di entity non leggibili dello stesso tenant (ADR-013). | Dividere in due gruppi. (1) Controlli sul solo corpo della richiesta: `unknown_kind`, campi, conteggi, `metric_not_allowed`, `decomposition_not_allowed`, `policy_required`. (2) Dopo 404 e 403, i 422 che leggono le analisi. Aggiungere il caso a FI-11. |
| V2-03 | Bassa | §14.5 applicato a `provenance.source` e `sector_label` (§12.2), AR-23 | `\bconsigli` rifiuta testi comuni e legittimi come «Delibera del Consiglio di amministrazione del …» o «Linee guida del consiglio direttivo». È probabilmente la fonte più frequente di una policy di cliente. | Aggiungere ad A.3 (o a un elenco proprio dei testi del cliente) le didascalie societarie «consiglio di amministrazione», «consiglio direttivo» e «consiglio di sorveglianza». Coprire il caso in FI-08 e FI-10. |
| V2-04 | Bassa | `docs/M2B_PROPOSAL.md`, nota iniziale | La clausola «dove divergono, prevale la specifica» non ha limiti: in futuro una revisione della specifica potrebbe scavalcare una decisione approvata dal fondatore (§10, perimetro di §3) senza nuova approvazione (CLAUDE.md §1, §4bis). Oggi le divergenze elencate sono solo tecniche. | Limitare la precedenza ai dettagli tecnici e dichiarare che le decisioni D-M2b-1…5 e le esclusioni di §3.2 restano vincolanti; una divergenza su di esse richiede l'approvazione del fondatore. |
| V2-05 | Info | §10.2 «Requisiti e motivazioni» | Per i φ non calcolabili §10.2 parla di «unione delle motivazioni bloccanti», senza ripetere il filtro di §4.4.2 (solo `analysis_blocked` se presente), che §7 invece cita esplicitamente. La regola generale di §4.4 lo impone comunque. | Aggiungere «filtrata con §4.4.2–4», come in §7. |
| V2-06 | Info | §16.4 | Il controllo del digest (§3.3, V-16) usa `formula_set_digest` dell'analisi, ma i fixture elencano solo `formula_set` a livello di file e non il digest per analisi. | Aggiungere `formula_set_digest` ad `analyses[]` dei fixture. |

Totale: 0 Alta, 0 Media, 4 Bassa, 2 Info.

## Stato dei rilievi precedenti

- R-01…R-30: **tutti risolti** (R-02 passa da Parziale a Risolto).
- V-01…V-18: **tutti risolti**. I residui sono minori: V2-01 (dettaglio di V-02) e V2-02/V2-03 (dettagli di V-05/V-07).

## Verdetto

**M2b.1 può iniziare.** I rilievi bloccanti della verifica precedente (V-01, V-02, V-03) sono chiusi nel testo:
- con le sole regole della specifica si ottengono sequenze di motivazioni e `ref` univoche per E-04, TREND, `CMP.VALUE` e `CMP.MEDIAN`;
- l'attribuzione dei risultati è completa;
- messaggi e numeri sono invariati e corretti.

Non ci sono rilievi Alta o Media. V2-01 e V2-05 vanno corretti nel documento prima di scrivere il riferimento in `Fraction` di GI-07 (M2b.3). V2-02, V2-03 e V2-06 vanno chiusi prima di M2b.4. V2-04 è una correzione della proposta, da fare quando conviene.

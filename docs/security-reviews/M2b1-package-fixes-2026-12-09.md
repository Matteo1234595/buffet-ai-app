# Verifica delle correzioni M2b.1 — pacchetto `forge.finance.intelligence` (rs-1.0.0)

- **Data:** 2026-12-09
- **Revisore:** agente distinto dall'autore (CLAUDE.md §4bis). È lo stesso revisore di `M2b1-package-review-2026-12-09.md`. Non ha scritto né le correzioni né la §21 della specifica.
- **Oggetto:**
  - correzioni di P-01, P-03, P-04 (solo il controllo sulle analisi bloccate) e P-05: test di purezza a elenco ammesso, esteso anche al motore;
  - modifica C-05: `VOLMARGIN` controlla ogni input dichiarato;
  - `docs/RULES_rs-1.0.0.md` v1.3, §21 (C-01…C-13), che rende normative le letture dell'autore (P-02);
  - harness di confronto `backend/tests/finance/golden_intelligence/test_package_matches_reference.py`, letto ed eseguito senza modifiche.
- **Metodo:**
  - **Suite:** `pytest tests/finance/intelligence tests/finance/unit/test_purity.py tests/finance/golden_intelligence/test_package_matches_reference.py` → **315 passati, 7 saltati**. I 7 saltati sono le richieste `alert_evaluation`, rimandate a M2b.2 ed elencate dall'harness. `lint-imports` → 5 contratti rispettati.
  - **P-01:** riesecuzione delle richieste ostili della prima review, più 60 casi nuovi:
    - corpo `null`, numero o stringa;
    - `kind` non testuale o con NUL;
    - identificativi vuoti, da 128 e 129 code point, da 10 MB;
    - surrogati isolati, NUL, U+2028, ZWJ, caratteri bidirezionali, ad uso privato o non assegnati;
    - liste da 10⁶ elementi, annidamento a 900 livelli;
    - ogni forma di `policy` (nulla, vuota, `key` più `id`, UUID con `\n`, `version` booleana, 0, 2³¹, float, 10⁴⁰⁰⁰).
  - **P-05:** copia del pacchetto nello scratchpad; violazioni iniettate in una copia di `trend.py` e passate al rilevatore del test (`_violations`). Il pacchetto non è stato toccato.
  - **C-05:** il vecchio `pair_groups`, ricostruito dalla prima review, è confrontato con il nuovo dopo `finalize`:
    - 15.000 coppie `DELTA` casuali (5 indicatori; stati ok, warning, not_computable e `negative_denominator`; analisi bloccate; esercizi brevi; varianti e `vat_rate` diversi; `prior_snapshot_id` vario);
    - 300 coppie `BRIDGE`.
  - **§21:** confronto riga per riga con il codice.
  - Script solo nello scratchpad di sessione. Nessun file del repository modificato oltre a questo; nessun comando git di scrittura; nessuna azione esterna. Nei file letti non c'è testo rivolto agli agenti.

## 1. Esito per punto

1. **P-01.** Nessuna richiesta solleva un'eccezione diversa da `RequestError`. Nessun errore di forma è 404. L'unico 404 è una `key` ben formata ma diversa da `forge-illustrative@rs-1.0.0`, come prevede C-10. I limiti si applicano prima della scansione degli elementi, quindi 10⁶ identificativi danno subito `too_many_analyses`. Tutti i valori che entrano nella richiesta canonica (ID, `reference_entity_id`, `policy.key`, `policy.id`) sono ora validati. Ne segue che anche un surrogato isolato, che prima avrebbe rotto la codifica UTF-8 di `canonical_json`, è rifiutato in ingresso.
2. **§21.** C-01…C-13 corrispondono al codice:
   - C-01: `variant_groups` non guarda lo stato del valore;
   - C-02 e C-07: `_median_groups`;
   - C-03: `NET_INCOME` letto con `required`, non dichiarato;
   - C-04 e C-06: `bridge_weights` della variante di `a_t` e `BRIDGE_ITEMS`;
   - C-05 e C-09: `pair_groups` per input dichiarato;
   - C-08: `zero_denominator` in `FactorSet.blocking`, quindi anche Shapley;
   - C-10 e C-11: `request.py`;
   - C-12: `inputs`;
   - C-13: digest.

   Restano solo nel codice due letture minori (F-03). La tabella è spezzata in due da una riga vuota (F-01).
3. **P-05.** Il test a elenco ammesso intercetta tutto ciò che è stato chiesto: `import urllib.request`, `from urllib import request`, `import logging`, `open(...)`, `print(...)`, `datetime.now()`, `date.today()` e anche un `import socket` dentro una funzione. Non intercetta le elusioni deliberate (`__builtins__['open']`, `getattr(..., 'now')`), la modifica di `decimal.DefaultContext` né un `float` implicito da `int / int` (F-04). Il test scandisce solo i file al primo livello (F-02).
4. **C-05.** Su `DELTA` e `BRIDGE` i risultati non cambiano: 15.000 e 300 casi, tutti identici dopo `finalize`. Con un solo input dichiarato il nuovo `pair_groups` produce lo stesso multinsieme di motivazioni del vecchio. Su `VOLMARGIN` l'output è conforme a C-05. Esempio (esercizio breve, variante diversa): `variant_mismatch` su `EBITDA` e su `EBITDA_MARGIN`, poi `period_length_differs` su `EBITDA` e su `REVENUE`, nell'ordine di §4.4.5. L'harness dei golden coincide su tutte le righe confrontate.
5. **Novità introdotte.** Nessun rilievo di severità Alta o Media; i dettagli sono in §3.

## 2. Stato dei rilievi della review

| ID | Severità | Stato | Verifica |
|---|---|---|---|
| P-01 | Media | ✅ Risolto | `parse_request` accetta un corpo di qualunque tipo. Gli identificativi sono limitati a 1–128 code point, senza categoria Unicode C né U+2028/U+2029. `policy.id` deve essere un UUID; `policy.version` un intero tra 1 e 2³¹−1, non booleano; `key` deve essere quella illustrativa. Test dedicati (`test_request.py`, righe 298–401) |
| P-02 | Media | ✅ Risolto | RULES v1.3 §21 (C-01…C-13) è l'elenco unico. Docstring del pacchetto e `request.py` rimandano a §21. Il confronto con il riferimento indipendente coincide. Restano F-01 (forma) e F-03 (due letture residue) |
| P-03 | Bassa | ✅ Risolto | Gli errori di forma sono 422 (`missing_field`, `policy_required`, `reference_entity_invalid`, `unknown_kind`); `policy: null` → `policy_required`; test `test_shape_errors_are_never_404` |
| P-04 | Bassa | 🟡 Parziale | Fatto: un'analisi bloccata con un risultato non `not_computable` → `ValueError` (test in `test_view.py`). Classificazione delle parti mancanti in §4 |
| P-05 | Bassa | ✅ Risolto | Elenco ammesso di import (stdlib pura e moduli del pacchetto; per l'intelligence i tre moduli pubblici del motore), applicato a motore e intelligence. Vietati come nomi `open`, `print`, `input`, `eval`, `exec`, `compile`, `__import__`, `breakpoint`, `float`, `getcontext`, `setcontext`; come attributi `now`, `today`, `utcnow`, `fromtimestamp`. Residui: F-02 e F-04 |
| P-06 | Info | ⏳ Aperto (M2b.4) | `alert_evaluation` solleva ancora `NotImplementedError`: in M2b.4 non va esposta prima che M2b.2 sia integrato |
| P-07 | Info | ⏳ Aperto (M2b.2) | Digest parziale, ora normato da C-13; la review di M2b.2 deve verificarne la copertura completa (§16.1) |
| P-08 | Info | ✔ Accettato | La regola dei 12 mesi resta riscritta, con il test parametrico contro il motore |

## 3. Nuovi rilievi

| ID | Severità | Dove | Problema | Cosa fare |
|---|---|---|---|---|
| F-01 | Bassa | `docs/RULES_rs-1.0.0.md` §21 (riga vuota tra C-09 e C-10); `docs/FINANCIAL_ENGINE.md` §11 | **La tabella normativa è spezzata.** La riga vuota prima di C-10 chiude la tabella: C-10…C-13 restano righe senza intestazione e in Markdown non sono più una tabella. FINANCIAL_ENGINE §11 cita ancora "C-01…C-09" come elenco normativo. | Togliere la riga vuota; correggere in "C-01…C-13". È una correzione di forma: nessun bump. |
| F-02 | Bassa | `tests/finance/unit/test_purity.py` (`directory.glob("*.py")`), `tests/finance/unit/test_fingerprint.py` (`sources_sha256`) | **Purezza e impronta coprono solo i file al primo livello.** Un sottopacchetto (es. `intelligence/rules/` in M2b.2) sfuggirebbe sia al test a elenco ammesso sia a `FINGERPRINTS.json`. Una modifica lì non richiederebbe di aggiornare l'impronta, contro §16.2. Il contratto import-linter copre invece i sottopacchetti. | Prima di M2b.2: scansione ricorsiva (`rglob`, escluso `__pycache__`) nel test di purezza. Per l'impronta: percorso relativo come nome e ordine per percorso, documentati nella docstring. Per non cambiare l'impronta di `fs-1.1.0`, applicare la modifica solo al pacchetto intelligence, oppure aggiungere un test che vieti i sottopacchetti. |
| F-03 | Bassa | `request.py` (`_analysis_ids`, ordine dei controlli); RULES §21 C-10 | **Due letture restano solo nel codice.** (a) C-10 dice che il controllo del numero di elementi precede quello dei singoli elementi. Il codice lo fa per il massimo, ma controlla il minimo **dopo** la validità degli elementi: `trend` con `["\x00"]` dà `missing_field`, non `insufficient_periods`. (b) L'ordine dei controlli tra campi (`analysis_ids`, poi `metrics`, `decompositions`, `reference_entity_id`, `policy`) e dei controlli sui dati (`analysis_not_found`, `formula_set_mismatch`, entity, periodi, riferimento) non è in §21. Inoltre `analysis_ids` non lista → `missing_field`. Nessun impatto su valori o motivazioni: cambia solo quale codice si ottiene con più errori insieme. | Scrivere in C-10 l'ordine effettivo (massimo, elementi, minimo; ordine dei campi; ordine dei controlli sui dati), oppure dichiararlo non normativo. I test di FI-10 non devono fissare un ordine che la specifica non dichiara. |
| F-04 | Info | `tests/finance/unit/test_purity.py`; `_arith.context()` | **Residui del rilevatore.** Non intercetta: `float` implicito da `int / int` passato a `Decimal`; `__builtins__[...]`; `getattr(x, "now")`; la modifica di `decimal.DefaultContext`. Non è adottata la trap `FloatOperation`, che non cambierebbe alcun risultato. Il codice attuale è pulito; le elusioni deliberate restano compito della review. | Aggiungere `__builtins__` e `DefaultContext` ai nomi vietati; valutare `FloatOperation` tra le trap del contesto dell'intelligence (la §2.1 chiede il contesto del motore: la trap aggiuntiva va dichiarata in §21). |
| F-05 | Info | `request.py` (`_is_identifier`) | L'esclusione della categoria Unicode C dipende dalla versione del database Unicode di Python: un code point non assegnato (Cn), oggi rifiutato, può diventare valido con un aggiornamento di Python. Non tocca gli UUID né i risultati. | Nessuna azione; se in M2b.4 l'API accetterà solo UUID, la questione decade. |

## 4. Parti mancanti di P-04: classificazione

| Controllo | Classificazione | Motivo |
|---|---|---|
| Chiave della mappa di `lookup` uguale a `view.analysis_id` | **Necessario prima di M2b.4** | `lookup` è il punto in cui gli ID autorizzati dall'API diventano le viste calcolate. Se la persistenza costruisse la mappa in modo incoerente, un ID verificato per l'utente potrebbe produrre i risultati di un'altra analisi, anche di un'altra entity, senza alcun errore. Il controllo costa una riga e chiude il confine di autorizzazione. |
| Presenza di tutti i 72 ID | Accettabile come limite noto (consigliato nel loader di M2b.4) | La persistenza (`persistence/analyses.py`) scrive sempre tutte le righe del motore nella stessa transazione, e un ID mancante produce un `InvariantViolation` appena è usato: un errore rumoroso, mai un risultato sbagliato. |
| Coerenza di `result.formula_set` con la vista | Accettabile | `from_stored` ricava il formula set dalla riga dell'analisi, quindi il controllo sarebbe tautologico; la compatibilità di etichetta e digest è già verificata da `check_compatible`. |
| Regex stretta in `_exact` | Accettabile come limite noto | `value_exact` è scritto da `format(value, "f")` in `persistence/codec.py`. `Decimal` tollera in più solo `_` e spazi, che non cambiano il valore numerico; la finitezza è verificata. Da dichiarare in FINANCIAL_ENGINE §11 come limite. |

## 5. Checklist SECURITY §10 (voci applicabili)

| Voce | Esito | Nota |
|---|---|---|
| Nessun dato C4 in log, errori, metriche | ✔ | Errori con il solo codice; i nuovi `ValueError` hanno testi fissi |
| Input validati, dimensioni limitate, parser sicuri | ✔ / ◐ | La richiesta è ora delimitata in tipi, lunghezze, numero di elementi e caratteri (P-01). Il controllo della chiave in `lookup` va fatto prima di M2b.4 (§4) |
| Nessun segreto nel diff | ✔ | — |
| Chiamate LLM solo da `ai_gateway` | ✔ | Nessuna |
| Nuove dipendenze con scheda di verifica | ✔ | Nessuna: `unicodedata` è stdlib ed è nell'elenco ammesso |
| Motore finanziario: specifica, versione, golden | ✔ | Motore invariato (il test di purezza esteso non ne modifica i sorgenti). RULES v1.3 senza bump, ammesso perché `rs-1.0.0` non è rilasciato. Harness dei golden verde su tutte le righe confrontate |

## 6. Verdetto

**M2b.1 può essere chiusa.** Le correzioni sono efficaci e non c'è alcun rilievo aperto di severità Alta o Media. Condizioni:

- F-01 (forma della §21 e rimando in FINANCIAL_ENGINE), da sistemare nel commit di chiusura;
- F-02 prima che M2b.2 introduca sottopacchetti;
- il controllo della chiave in `lookup` (§4) prima di M2b.4.

F-03, F-04 e F-05 si possono pianificare.

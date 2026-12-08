# Verifica indipendente della revisione 1.1 di `docs/RULES_rs-1.0.0.md` (rs-1.0.0)

- **Data:** 2026-12-08
- **Revisore:** agente distinto dall'autore (CLAUDE.md §4bis); non ha scritto né la specifica né la prima review
- **Oggetto:** versione 1.1 di `docs/RULES_rs-1.0.0.md`, che dichiara di recepire la review `docs/security-reviews/M2b0-rules-spec-review-2026-12-08.md` (R-01…R-30, AR-01…AR-19). Documenti collegati: `docs/M2B_PROPOSAL.md`, `docs/PRODUCT_SPEC.md` §5.8, `docs/DATABASE_SCHEMA.md` §6bis, `docs/TEST_PLAN.md` §2.2 e §3bis, `docs/traceability.csv`
- **Fonti di confronto:** codice del motore (`backend/src/forge/finance/engine/registry.py`, `reasons.py`, `indicators.py`, `aggregates.py`, `_calc.py`), `CLAUDE.md`
- **Metodo:**
  - Lettura completa della specifica. La tabella di §19 dell'autore non è stata presa per buona: ogni rilievo è stato verificato sul testo.
  - Ricalcolo di tutti gli esempi numerici con Python `-I`, `Decimal` a precisione 28 e `ROUND_HALF_EVEN`, e con `Fraction` per i valori esatti.
  - Costruzione indipendente dei 30 messaggi di B.4 e del `message_it` di §15.2, usando solo §14 e le appendici A e B. Il confronto con la specifica è carattere per carattere.
  - Confronto automatico (AST) dei nomi di A.1 con `registry.py`.
  - Esecuzione delle espressioni vietate di §14.5, con la normalizzazione dichiarata, sui testi della specifica e sulle stringhe del motore.
  - Gli script sono stati scritti solo nello scratchpad di sessione. Non è stato modificato alcun file oltre a questo.

## Verifiche con esito positivo

1. **Messaggi (R-01).** Ho costruito dai soli template tutti i 30 messaggi di B.4 (L1…L11, F1…F7, DET-01 ×2, DET-02 ×2, DET-03, DET-04, COE-01…COE-05, COE-05 non valutabile) e il `message_it` di §15.2. Tutti coincidono **carattere per carattere** con la specifica, compresi `·` U+00B7, `«»`, `→`, `€`, i separatori, i segni e il punto finale di B.3. Prefisso, testa, coda, suffisso, segnaposto, segni, arrotondamento e disambiguazione sono definiti senza lacune per le regole. Per i messaggi, due implementazioni indipendenti producono lo stesso testo.
2. **Nomi italiani (A.1).** I 35 `name_it` di A.1 coincidono esattamente con `registry.py`, apostrofi ASCII compresi. Coincidono anche le unità. Ogni ID della tabella delle direzioni (§11) è presente in A.1.
3. **Messaggi del motore citati.** I testi copiati in L3, L11, F5 e COE-05 coincidono con `reasons.py` e con le descrizioni passate da `indicators.py`: «le passività correnti», «gli acquisti», `not_burning_cash`, `requires_prior_period`. `negative_denominator` è emesso solo da `PFN_EBITDA`, come dichiara §4.3.
4. **Esempi numerici.** Sono riprodotti esattamente E-06, E-07 (coincide con la pendenza OLS in `Fraction`: −1/40 e −17/1000), E-08 e E-09a (fattori, medie e verifiche). Sono riprodotti esattamente anche:
   - E-09b: `1.190217391304347826086956522` = 219/184 a 28 cifre; `period_days` = 184;
   - E-09c: EBITDA 120000 → 148000; somma dei ponti 28000.00; `-0.00` canonicalizzato;
   - E-09d: `m_2024`, VOLUME, MARGIN, RESIDUAL = `4E-23`; TOL = 1,48E-15;
   - E-10a ed E-10b: tutti i φ a 28 cifre, residuo `-1E-29`, `0E-9` per i fattori invariati, frazioni esatte −661/48000, −209/24000, 2279/48000;
   - DET-01…DET-04, COE-01…COE-05.

   Per E-10c vedi V-12.
5. **Contratto del lineage (§3.4).** L'ordine degli `inputs` di ROE e ROA corrisponde a `_calc.Calc`: valore, `avg` (corrente, poi precedente), `annualize` (`param:period_days`). Corrisponde anche il lineage degli aggregati dell'EBITDA, variante `ebitda_core` compresa. I parametri di `METHOD_PARAMS` esistono tutti nel motore con quei nomi (`unit_interval`/`param`).
6. **Ordine `insufficient_history` → `analysis_blocked`.** È coerente in §4.4.1, §13.1 passi 1–2, DET-02 e GI-04 (eccezione di DET-01 in V-04).
7. **T ≥ 2 / T ≥ 3.** §1.2, §5.1, §6 e §7 sono coerenti tra loro e con FR-INT-02 («3 o più esercizi»).
8. **Marcatore illustrativo.** È coerente in §4.3, §4.4.4 (ultimo avviso), §12.3, §13.1 passo 5, §14.1 (suffisso se e solo se la motivazione è presente) e B.3 (assente per `not_evaluable`). Gli esempi L, F, DET e COE lo applicano in modo uniforme.
9. **Documenti collegati.**
   - `traceability.csv`: 6 campi su ogni riga, compresa FE-M1; righe FR-INT-01…08 con lo stato `not_started`, che appartiene al vocabolario del file; migrazione `0010`.
   - DATABASE_SCHEMA §6bis e M2B_PROPOSAL §5: `0010` per M2b, `0009` = lease dei job, coerente con `backend/migrations/versions/0009_job_lease.py`.
   - DATABASE_SCHEMA: vincolo `CHECK` su severità ed esito, `forge_illustrative` rifiutato, `disabled_rules`.
   - FR-INT-03: creazione con scrittura e lettura su ogni entity.
   - TEST_PLAN: GI-01…GI-08 allineati a §16.5; FI-01…FI-11.
10. **Raccomandazioni AR-01…AR-19.** Tutte recepite come raccomandato (§18): AR-07 e AR-18 modificate, le altre accettate con le precisazioni richieste. Nuove AR-20…AR-22 dichiarate.
11. **Testo rivolto agli agenti.** Nei file letti non ho trovato istruzioni rivolte al revisore o ad agenti, né caratteri invisibili o bidirezionali (ricerca su U+200B…U+200F, U+202A…U+202E, U+2066…U+2069, U+FEFF e tag Unicode).

## Rilievi

| ID | Severità | Posizione | Problema | Cosa fare |
|---|---|---|---|---|
| V-01 | Media | §4.4.3–4, §7 «Avvisi», DET-02 «Avvisi», §10.2 «Requisiti e motivazioni» | **L'ordine delle motivazioni nei risultati che coinvolgono più esercizi non è univoco**, e i golden confrontano la sequenza. §4.4 ordina prima per codice, poi per input dichiarato, poi in ordine cronologico. Le sezioni particolari lo contraddicono o lo lasciano aperto. **DET-02** ordina gli avvisi «dalla più recente alla meno recente»: non dice se dentro ogni codice o coppia per coppia. **§10.2** elenca i bloccanti dei φ «in ordine cronologico (t−1, poi t) e per fattore», cioè prima per esercizio. Primo esempio: `NET_MARGIN` non calcolabile in t−1 e `ROE` non calcolabile in t. Secondo §10.2 si ottiene [NM@t−1, ROE@t]; secondo §4.4.3, che segue l'ordine degli input ROE, ROA, NM, REVENUE, si ottiene [ROE@t, NM@t−1]. Secondo esempio: per `SHAPLEY.DUPONT5.INTEREST_BURDEN` con EBT ed EBIT negativi nei due esercizi, «avvisi del fattore i in t−1 e in t» ammette due ordini: [EBT@t−1, EBIT@t−1, EBT@t, EBIT@t] oppure [EBT@t−1, EBT@t, EBIT@t−1, EBIT@t]. | Una regola sola, scritta in §4.4: ordine per codice, poi ordine degli input della formula o della regola, poi ordine cronologico. Le eccezioni vanno dichiarate come tali; per DET-02 dire se l'ordine inverso vale dentro ogni codice. Allineare §7, DET-02 e §10.2. Aggiungere un esempio con due esercizi e due codici. |
| V-02 | Media | §4.3, §4.5, §7, §8 | **`ref` e numero delle motivazioni non definiti per alcuni risultati** (residuo di R-02). (a) `TREND.SLOPE`/`TREND.WORSENING_RUN`: non è detto se `variant_mismatch` è una motivazione per coppia o una sola con tutti i token. Non è detto quali token porta `period_length_differs` («due analisi qualunque»), né a quale `a_t` punta `insufficient_history` con T = 2. Non è detto quali motivazioni eredita `WORSENING_RUN` dalle variazioni non calcolabili. (b) `CMP.MEDIAN`: per `variant_mismatch`, `period_length_differs` e `parameter_differs` non è detto quali membri compaiono, né se compaiono gli esclusi. (c) `CMP.VALUE`: copia le motivazioni del motore senza una motivazione `rs` che le introduca, quindi il loro `ref` non è definito, mentre §4.5 ammette `[]` solo per due codici. (d) **Contraddizione:** per `members_excluded` §4.3 prescrive l'«ordine crescente di `entity_id`», mentre §4.5 prescrive «l'ordine della richiesta (`CMP.MEDIAN`)». Il primo contrasta anche con §8 [P] («nessun ordinamento delle entity»). | Per ogni risultato multi-esercizio e di gruppo, una tabella `codice → ref` con un esempio. Scegliere l'ordine della richiesta per `members_excluded`. Per `CMP.VALUE`, indicare `ref` = [`metric:<M>@<a_e>`] sulle motivazioni copiate. |
| V-03 | Media | §15.1, §7, §8; DATABASE_SCHEMA §6bis (PK di `intelligence_value`) | **Attribuzione non definita** di `entity_id`, `analysis_id` e `period_end` per `TREND.*` e per tutti i `CMP.*`. §15.1 e la PK `(run_id, result_id, analysis_id)` richiedono un'analisi; `CMP.MEDIAN` non ha un'analisi naturale. Non è definita neanche la forma di `@e` in `CMP.VALUE:M@e` e `CMP.DIFF_REF:M@e`: `entity_id`? E-08 usa i nomi. Il riferimento in `Fraction` non saprebbe a quale riga confrontare questi valori. | Per esempio: `TREND.*` attribuiti a `a_{T−1}`; `CMP.VALUE`/`CMP.DIFF_REF` all'analisi di `e`, con `@<entity_id>`; `CMP.MEDIAN` all'analisi dell'entity di riferimento, oppure `analysis_id` NULL con una PK diversa. Aggiornare §15.1 e DATABASE_SCHEMA §6bis. |
| V-04 | Bassa | DET-01 contro §4.4.1, GI-04, TEST_PLAN GI-04 | DET-01 con `t = 0` e `a_0` bloccata: la procedura iterativa dà `analysis_blocked` (passo 2 con j = 0) prima di arrivare a `s < 0`. GI-04 dice «anche con `t = 0` (prevale `insufficient_history`)» senza eccezioni, e §4.4.1 dice «nemmeno sulle analisi bloccate». Chi scrive i golden può leggere le due regole in modo diverso. | Dichiarare che per le regole iterative (DET-01, DET-02) vale l'ordine della procedura. Aggiungere a GI-04 il caso DET-01 con `t = 0` bloccata e l'esito atteso. |
| V-05 | Bassa | §5.1, §8, §12.1 | Sono nominati solo alcuni codici 422: `formula_set_mismatch`, `duplicate_period`, `mixed_entities`, `non_consecutive_periods`, `insufficient_periods`, `duplicate_entity`, `policy_entity_mismatch`, `invalid_policy_name`. Senza codice restano: policy assente; policy incompleta; regola sconosciuta; parametro fuori dominio o con più di 4 decimali; soggetti duplicati o non ammessi; provenienza `forge_illustrative` in una policy di tenant; `source` fuori lunghezza; T > 10 o n > 20; entity di riferimento assente o fuori dal gruppo; indicatore non ammesso; `rule_set` della policy diverso. FI-10 li testa. | Elencare i codici (o i `type` RFC 9457) in §12.1 e §5.1, prima di M2b.4. |
| V-06 | Bassa | §8, §12.1.4; M2B_PROPOSAL §6 | Autorizzazioni incomplete. (a) La specifica non dice chi crea e chi usa le policy (la proposta: owner/admin per quelle di tenant, scrittura sull'entity per quelle di entity), né chi può vedere una policy di entity. (b) `policy_entity_mismatch` (422) su una policy di un'entity che l'utente non vede rivela che la policy esiste. Servirebbe un 404 prima del controllo di coerenza (ADR-013, ISO-05). (c) `POST` di confronto con sola lettura su un'entity: 403 o 404? (d) `GET /entities/{id}/intelligence-runs` deve escludere le esecuzioni che coinvolgono entity non leggibili; oggi solo `GET` per id è normato. | Aggiungere a §8 e §12.1 le regole: visibilità della policy secondo l'entity, 404 prima del 422, filtro dell'elenco. Coprirle in FI-10 e FI-11. Va chiuso prima di M2b.4. |
| V-07 | Bassa | §12.2 (`provenance.source`, `sector_label`) | Testi liberi del tenant mostrati accanto agli alert («La UI dichiara chi l'ha scelta», «provenienza in ogni alert») senza la validazione applicata al nome (§12.1.7): niente NFKC, niente divieto di caratteri di controllo o bidirezionali, niente termini vietati. Un `source` come «rating interno banca» comparirebbe accanto a un alert di Forge. | Applicare a `source` e `sector_label` almeno NFKC e il divieto di caratteri di controllo, di formato e bidirezionali. Per i termini vietati: applicare il controllo, oppure presentare il testo in UI come «testo del cliente». |
| V-08 | Bassa | §14.5 | L'elenco non contiene ancora il lessico del punteggio e del giudizio che §1.4 e §17 escludono: `crisi` da sola (c'è solo `crisi d'impresa`), `punteggi`, `score`/`scoring`, `graduatori`, `classific`, `affidabil`, `bancabil`, `investir`. Oggi i template sono puliti: la mia scansione non trova occorrenze. Il rilievo serve per le versioni future. Attenzione: `giudizi` collide con l'etichetta «giudizio professionale» e `invest` con i nomi di ROI e ROIC, quindi non vanno aggiunti in quella forma. | Estendere l'elenco con le forme indicate. Registrare in A.3 le eventuali collisioni ammesse. |
| V-09 | Bassa | §5.4, COE-01 (avviso IVA) | `Calc.param` registra `param:<nome>` **anche con valore nullo** quando il parametro manca (`missing_parameter`). Non è definito come si confronta una voce presente con valore nullo: «presente in una sola» o «valori diversi»? Il caso tipico è `vat_rate` assente in un esercizio, con DSO non calcolabile, mentre COE-01 resta valutabile. | Definire: voce con valore nullo = assente. In alternativa, dichiarare che `null` è diverso da ogni valore. Aggiungere il caso a GI-03. |
| V-10 | Bassa | §13.1 «Output», DET-02, §16.6 | Dettagli di output che entrano in `results_hash`: non sono confrontati dai golden, ma servono alla riproducibilità tra versioni e alla persistenza. (a) DET-02: gli `inputs` leggono `M@t−1` in due coppie; non è detto se si ripete e in che ordine (DET-01 dichiara l'ordine cronologico, DET-02 no). (b) DET-02 `not_evaluable`: i `derived` delle coppie già esaminate ci sono? `DET-01.RUN` invece è dichiarato assente. (c) L'ordine delle righe `intelligence_value` nel JSON canonico di §16.6 non è definito: §15.2 ordina solo le valutazioni. | Definire: input senza ripetizioni in ordine cronologico; `derived` assenti se l'esito è `not_evaluable`; ordine dei valori (per esempio per tipo di risultato, poi indicatore, poi esercizio, poi entity nell'ordine della richiesta). |
| V-11 | Bassa | §16.4 (`requests[]`), §3, M2B_PROPOSAL §6 | Lo schema canonico della richiesta non è definito nella specifica: `kind`, `analysis_ids`, indicatori richiesti, entity di riferimento, policy (id e versione o chiave), scomposizioni richieste. Questo vale anche per `analyses[].parameters` dei fixture. Servono ai fixture condivisi tra i due agenti e a `request_hash`. | Aggiungere uno schema JSON della richiesta e dei parametri dei fixture, con un esempio per ogni `kind`. |
| V-12 | Info | §10.6 | La formula mostrata `φ_R = [(R₁−R₀)·m₀ + (R₁−R₀)·m₁] / 2`, calcolata in Decimal, dà `24333.33333333333333333333333`, cioè lo stesso valore di §9.5. Il valore `…335` deriva dall'algoritmo di §10.2, che calcola differenze di prodotti `R₁m₀ − R₀m₀`. La conclusione («le due forme possono differire nell'ultima cifra») è corretta, ma la formula citata non è quella che produce `…335`. | Scrivere `[(R₁·m₀ − R₀·m₀) + (R₁·m₁ − R₀·m₁)] / 2` (calcolo di §10.2). |
| V-13 | Info | E-06, E-07, E-08, §13.2–§13.4 (valori in `code`) | Valori letterali con il meno Unicode «−» dentro backtick (es. `−0.05`, `−42000.00`). Nella presentazione di E-07 compare anche «(−2,50 punti percentuali per esercizio)», mentre §14.3 prescrive il `-` ASCII. Un `Decimal("−0.05")` copiato dalla specifica solleva un'eccezione. | Usare il `-` ASCII nei valori letterali e nelle presentazioni. Il «−» resta nelle formule. |
| V-14 | Info | M2B_PROPOSAL §4.4–4.5, §7, §9.2; DATABASE_SCHEMA §6bis | La proposta mantiene punti superati dalla specifica: tolleranza assoluta 1e-20 (anche negli exit criteria), prefissi vietati `acquist-` e `vend-`, «EBIT o EBT ≤ 0 → warning» (la specifica: = 0 → `zero_denominator`). DATABASE_SCHEMA separa `parameters` e `provenance` di `rule_policy`, mentre §12.2 annida la provenienza nel parametro. | Annotare nella proposta che RULES prevale e rinviare ai paragrafi della specifica. Dichiarare la mappatura tra la forma API (§12.2) e le colonne. |
| V-15 | Info | §5.4 (R-15) | «L'assenza del precedente emerge come `variant_mismatch` su `average`» vale solo se *t−1* è `avg_two_point`. Se entrambe le analisi sono `closing_only` non emerge nulla. Il confronto è comunque omogeneo. | Correggere la frase. |
| V-16 | Info | §3.1, §3.3 | `formula_set_digest` è caricato nella vista, ma nessun controllo lo usa: la compatibilità guarda solo l'etichetta `fs-1.1.0`. | Valutare il confronto del digest con quello di `fs-1.1.0` (422 `formula_set_mismatch`). |
| V-17 | Info | §8 | `ref` indica sia il campo delle motivazioni sia l'entity di riferimento (es. «`ref` = [`entity:<e>`, `entity:<ref>`]»): si confondono facilmente. | Rinominare l'entity di riferimento (es. `reference_entity_id`). |
| V-18 | Info | §15.2, §17 | Il divieto di aggregati (conteggi per severità, punteggi) vale solo per l'API. La UI (M2b.5) potrebbe contare gli alert per severità e creare di fatto un punteggio. | Estendere il divieto alla UI e indicarlo nei criteri di M2b.5. |

## Stato dei rilievi R-01…R-30

| Rilievo | Stato | Verifica |
|---|---|---|
| R-01 | Risolto | §14.1–§14.4 e appendici A e B complete. I 30 messaggi di B.4 e quello di §15.2 sono riprodotti carattere per carattere dai soli template. |
| R-02 | **Parziale** | Formato dei token, `ref` delle motivazioni del motore e deduplicazione sulla quaterna sono definiti. Restano V-01 (ordine) e V-02 (`ref` dei risultati multi-esercizio e di gruppo; contraddizione su `members_excluded`). |
| R-03 | Risolto | §4.4.1, §13.1 e GI-04 sono allineati. Il caso iterativo di DET-01 va precisato (V-04). |
| R-04 | Risolto | Tabella fattore → motivazioni; annualizzazione da `ROA`; E-09b ricalcolato e corretto. L'ordine degli avvisi nei φ è in V-01. |
| R-05 | Risolto | Chiusura transitiva, `METHOD_PARAMS` verificato sul motore, COE-01 con `vat_rate` dal lineage di DSO. Il caso del valore nullo è in V-09. |
| R-06 | Risolto | §2.6, tabella dei segnaposto con segno, zero senza segno, `{variazione_pp}`, disambiguazione fino a 10 decimali. |
| R-07 | Risolto | `illustrative_policy` su ogni esito valutato, FAT compresi; suffisso fisso. |
| R-08 | Risolto | Messaggi del motore esclusi con motivazione; caso DPO in GI-05. Verificato: nessun messaggio di `reasons.py` contiene termini vietati. |
| R-09 | Risolto | `REVENUE` = «Ricavi delle vendite e delle prestazioni», didascalia esatta della voce A.1 (art. 2425 c.c.) e `name_it` del registry. |
| R-10 | Risolto | «Indice di disponibilità (current ratio)» contro «Indice di liquidità (quick ratio)», come nel registry. |
| R-11 | Risolto | Template `not_triggered` di DET-02 con la variazione di interruzione; esempio verificato. |
| R-12 | Risolto | Fixture congelati, test di riproduzione dal motore, copertura GI estesa con tutti i casi richiesti. Manca lo schema della richiesta (V-11, nuovo). |
| R-13 | Risolto | `input_not_interpretable` in §4.3, §6, §7, §8, §11 e LIV-05. |
| R-14 | Risolto | T ≥ 2 per §6, T ≥ 3 per §7, `TREND.*` `not_computable` con T = 2. |
| R-15 | Risolto | NULL → nessun avviso. Una frase va corretta (V-15). |
| R-16 | Risolto | §13.1 limita la regola dell'uguaglianza alle regole con parametri; FAT-02 è esplicita. |
| R-17 | Risolto | §10.3.5: `TOL(M) + |CHECK_{t−1}| + |CHECK_t|`; FI-04 lo richiama. |
| R-18 | Risolto | Accettato come [L], AR-20. |
| R-19 | Risolto | POST con scrittura e GET con lettura su ogni entity (§8, FR-INT-03); ambito di `period_differs` definito. Residui di autorizzazione in V-06. |
| R-20 | Risolto | 422 `policy_entity_mismatch`. Possibile rivelazione dell'esistenza della policy (V-06). |
| R-21 | Risolto | §12.1.7: NFKC, lunghezza, caratteri vietati, termini vietati. |
| R-22 | Risolto | Elenco esteso, normalizzazione NFKC e apostrofi. Ulteriori estensioni in V-08. |
| R-23 | Risolto | `illustrative_policy` su ogni esito non `not_evaluable`; `DET-01.RUN` solo a esito determinato. |
| R-24 | Risolto | Esempio di §15.1 completo; unità di `TREND.SLOPE` in §2.5. L'attribuzione di TREND e CMP è in V-03 (nuovo). |
| R-25 | Risolto | §10.4 allineato a §14.3. Il meno Unicode resta altrove (V-13). |
| R-26 | Risolto | AR-05 corretto; AR-21. |
| R-27 | Risolto | §16.5 e AR-15. |
| R-28 | Risolto | Riga FE-M1 con 6 campi; stato `not_started`. Verificato con `csv`. |
| R-29 | Risolto | DATABASE_SCHEMA §6bis, TEST_PLAN §2.2 e §3bis. |
| R-30 | Risolto | Codice `rs` rinominato `input_not_computable`. |

Totale: **29 risolti, 1 parziale (R-02), 0 non risolti.**

## Raccomandazioni AR-01…AR-19

Tutte recepite (§18). AR-07 e AR-18 sono state modificate come raccomandato; le altre sono accettate con le precisazioni richieste (R-07, R-17, R-26, R-15, R-27, vincolo `CHECK` per AR-17, `disabled_rules` per AR-08, limiti mostrati in UI per AR-04, AR-09 e AR-12). AR-09 e AR-12 restano in attesa del parere legale M7, come dichiarato.

## Conformità (CLAUDE.md §2.3, §2.12; PRODUCT_SPEC §7)

- **Nessun giudizio.** Nessun percorso della specifica produce un giudizio di insolvenza, crisi, rating, merito creditizio o un consiglio di investimento:
  - gli esiti sono fatti o confronti con un limite scelto dal cliente;
  - i template dicono «nel verso dichiarato dal rule set»;
  - non ci sono punteggi né graduatorie (vedi V-18 per la UI);
  - le occorrenze dei termini vietati stanno solo nelle sezioni che li elencano.

  La mia scansione con le espressioni di §14.5 non trova termini vietati nei template, nei nomi delle regole e degli indicatori, nei messaggi delle motivazioni né nelle etichette.
- **Nessun numero da LLM.** Valori, esiti e messaggi sono deterministici (§1.3, §17). L'assistente M6 potrà solo citare valutazioni salvate.
- **Fuori perimetro `rs` (informativo).** Alcuni testi descrittivi del registry del motore contengono parole dell'elenco: per esempio «vendere il magazzino», «quanto acquista», «non è un giudizio di insolvenza» e le didascalie civilistiche «Strumenti finanziari derivati». Non entrano nei messaggi di `rs`. Se in futuro venissero mostrati negli alert, andrebbero trattati come A.3.

## Verdetto

**M2b.1 non può ancora iniziare.** Non ci sono rilievi Alta e R-01 è risolto: i messaggi delle regole sono riproducibili. Restano però aperti tre rilievi Media, dello stesso tipo di R-02, che la prima review chiedeva di chiudere prima di M2b.1–M2b.3:
- **V-01**: ordine delle motivazioni nei risultati che coinvolgono più esercizi;
- **V-02**: `ref` e numero delle motivazioni di TREND, CMP e `CMP.VALUE`, con la contraddizione su `members_excluded`;
- **V-03**: attribuzione di TREND e CMP a entity, analisi ed esercizio.

Senza queste regole, il pacchetto e il riferimento indipendente in `Fraction` possono produrre sequenze di motivazioni e chiavi di risultato diverse su GI-01, GI-03, GI-06 e GI-07.

Le correzioni sono solo documentali e circoscritte (§4.4, §4.3/§4.5, §7, §8, §10.2, §15.1, DATABASE_SCHEMA §6bis). Dopo una verifica mirata di queste correzioni, M2b.1 può iniziare. I rilievi Bassa e Info possono entrare nella stessa revisione. V-05, V-06 e V-11 vanno chiusi al più tardi prima di M2b.4 (API, autorizzazioni, fixture).

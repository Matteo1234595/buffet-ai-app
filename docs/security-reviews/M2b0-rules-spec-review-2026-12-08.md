# Review indipendente: specifica M2b.0, `docs/RULES_rs-1.0.0.md` (rs-1.0.0)

- **Data:** 2026-12-08
- **Revisore:** agente revisore distinto dall'autore della specifica (CLAUDE.md §4bis)
- **Oggetto:** `docs/RULES_rs-1.0.0.md`, `docs/PRODUCT_SPEC.md` §5.8 (FR-INT-01…08), `docs/traceability.csv` (righe M2b)
- **Fonti normative:** `docs/FORMULAS_fs-1.1.0.md`, `docs/M2B_PROPOSAL.md`, `CLAUDE.md`, codice del motore (`backend/src/forge/finance/engine/`)
- **Metodo:** lettura completa; ricalcolo di ogni esempio con Python `-I`, `Decimal` a precisione 28 (`ROUND_HALF_EVEN`) e `Fraction` per i valori esatti. Nessun file modificato dal revisore.

## Verifiche con esito positivo

1. **Riferimenti.** Ogni ID di indicatore, codice di voce, unità e variante citato esiste in `registry.py`, `chart.py` e fs-1.1.0 §10.
2. **Lineage (§3.4).** Conforme al codice: ordine degli input di ROE/ROA, media `(prior + current) / 2`, annualizzazione `flow × 365 / days` prima della divisione, lineage di EBITDA e degli aggregati con le rettifiche.
3. **Esempi numerici.** Tutti riprodotti cifra per cifra: E-06, E-07 (la pendenza con coefficienti 2t−T+1 coincide con i minimi quadrati), E-08, E-09a/b/c/d, E-10a/b/c, le regole DET-03, DET-04, COE-01…05 e la formattazione dei messaggi.
4. **Matematica di DuPont, ponti e Shapley.** Identità esatte; definizione di Shapley, efficienza e fattore nullo corrette; ordine di calcolo di §10.2 deterministico (bit-identico).
5. **`traceability.csv`, riga 18 (FE-M1).** Confermato: 8 campi invece di 6 (descrizione con virgole non tra virgolette). Difetto preesistente (commit e31fdd4).

## Rilievi

| ID | Severità | Posizione | Problema | Correzione raccomandata |
|---|---|---|---|---|
| R-01 | Alta | §13.2, §13.3, DET-04, COE, §14.1 | I golden confrontano `message_it` esattamente, ma i template non sono completi: esempi troncati per LIV e FAT; template not_triggered di DET-04 e COE che iniziano con "…"; coda «fissato dalla policy» solo «dove pertinente»; nomi italiani definiti per 3 indicatori su molti. L'agente dei golden non può riprodurre i testi senza leggere il codice. | Appendice normativa con ogni template (regola × esito), la tabella dei nomi italiani di tutti gli ID ammessi e la regola esatta della coda sulla policy. |
| R-02 | Alta | §4.3, §4.4.5, §15.2 | Formato di `ref` non definito; le motivazioni del motore non hanno `ref`. La deduplicazione su (`code`, `source`, `ref`) può fondere motivazioni distinte (es. `missing_input` di ROE in t−1 e in t). | `ref` canonico (es. `"<metric_id>@<analysis_id>"`); per le motivazioni del motore il `ref` della motivazione che le introduce; elenco ordinato per `members_excluded`; `null` per `illustrative_threshold`. |
| R-03 | Media | §4.4.1-2 contro §13.1 passi 1-2; DET-02 | Con t = 0 e analisi bloccata §4.4 dà `analysis_blocked`, §13.1 `insufficient_history`. | Un solo ordine (consigliato `insufficient_history` prima); allineare §4.4; caso in GI-04. |
| R-04 | Media | §9.1, §9.2, E-09b, §10.2 | Non è definito a quali fattori DuPont si attaccano gli avvisi (`input_warning` di ROE e/o ROA, `sign_not_interpretable`). E-09b non coerente con §9.1. | Tabella normativa fattore → motivazioni, nell'ordine; correggere E-09b. |
| R-05 | Media | §5.4, §4.3, COE-01, COE-05, AR-18 | `parameter_differs` guarda solo il lineage diretto: non vede `nopat_tax_rate` su ROIC/EVA; la mitigazione dell'AR-18 su COE-01 non può scattare; i parametri per esercizio generano rumore. | Chiusura transitiva del lineage, solo parametri di metodo (elenco nella specifica); per COE-01 leggere `vat_rate` dal lineage di DSO, o togliere la mitigazione dall'AR-18. |
| R-06 | Media | §14.2, E-09c | Formattazione incompleta: zero negativo (`-0.00`) non canonicalizzato come nel motore; segno delle variazioni nulle; segnaposto con segno non elencati (`{variazione_pp}` non definito); disambiguazione oltre i 10 decimali. | Canonicalizzare con `+ 0`; definire segno e zero per unità; elencare i segnaposto con unità e segno. |
| R-07 | Media | §12.3, §13.3, §4.3 | Con la policy illustrativa la severità di FAT-01/FAT-04 è scelta da Forge ma l'esito non porta un marcatore illustrativo. | Avviso `illustrative_policy` (o `illustrative_threshold` esteso) su ogni esito valutato con `forge-illustrative`. |
| R-08 | Media | §14.4, `indicators.py`, `reasons.py` | Il messaggio del motore per DPO con denominatore ≤ 0 contiene «acquisti» e finisce in `message_it` (COE-05): il test dei termini vietati fallirebbe. | Escludere i messaggi del motore dal test con motivazione, oppure cambiare il testo del motore secondo le procedure fs; coprire il caso con un golden. |
| R-09 | Media | §14.1, DET-03 | L'etichetta di REVENUE «ricavi delle prestazioni e dei servizi caratteristici» è inesatta (la voce A.1 comprende le vendite). | «ricavi (voce A.1 del conto economico)». |
| R-10 | Media | LIV-01 | «Indice di liquidità corrente» per CURRENT_RATIO si confonde con QUICK_RATIO («indice di liquidità»). | «Indice di disponibilità (current ratio)»; allineare i nomi al registry. |
| R-11 | Media | DET-02, template not_triggered | «nessun peggioramento in tutte le ultime {k} variazioni» è inesatto. | Es.: «le ultime {k} variazioni non sono tutte peggiorative: la variazione {data_prec} → {data} non lo è ({valori})». |
| R-12 | Media | §16.4 | Formato dei fixture di input (`AnalysisView`) non definito; mancano casi nella copertura dei golden (ROI2 con Shapley, VOLMARGIN, DET-03 su soggetti `lower_is_favourable`, 365/366 giorni, regole disattivate, DSCR forward e `missing_parameter`, LIV-06, ICR con oneri nulli, t = 0 con analisi bloccata, DPO con denominatore nullo). | Fixture JSON congelati e versionati, più un test che il motore li riproduce; estendere la tabella GI. |
| R-13 | Bassa | §6, §7, §11 | PFN_EBITDA con `negative_denominator`: non chiaro se DELTA e WORSENING_RUN siano calcolabili. | `not_computable` con `input_not_interpretable`, dichiarato. |
| R-14 | Bassa | §1.2 contro §7 | Una richiesta `trend` con T = 2 è rifiutata per intero, anche per le variazioni calcolabili. | Rifiutare solo TREND.*, o dichiarare T ≥ 2 per §6 e T ≥ 3 per §7. |
| R-15 | Bassa | §5.4, §4.3 | `prior_snapshot_differs` con `prior_snapshot_id` NULL non definito. | NULL → nessun avviso (emerge come `variant_mismatch`), o codice dedicato. |
| R-16 | Bassa | §13.1 contro FAT-02 | «L'uguaglianza non fa mai scattare una regola» contraddice FAT-02 (EBITDA ≤ 0). | Limitare la frase alle regole con parametri. |
| R-17 | Bassa | §10.3.5, §9.1 | Il residuo Shapley include gli scarti CHECK dei due esercizi: può superare TOL(M) senza difetti. | Vincolo TOL(M) + abs(CHECK_{t−1}) + abs(CHECK_t), o 3 × TOL(M). |
| R-18 | Bassa | `registry.py` (DSCR), §5.4 | Le varianti sono statiche per indicatore: DSCR storico porta `ebitda` e `pfn` anche se non li usa. | Accettare dichiarandolo [L], o confrontare solo le chiavi pertinenti. |
| R-19 | Bassa | §8, FR-INT-03 contro M2B_PROPOSAL §6 | Specifica: lettura su tutte le entity; proposta: scrittura per il POST. Ambito di `period_differs` non definito. | POST con scrittura su ogni entity, GET con lettura; dire su quali risultati compare `period_differs`. |
| R-20 | Bassa | §12.1.4 | Non vietato usare la policy di un'entity per valutarne un'altra. | 422 `policy_entity_mismatch`. |
| R-21 | Bassa | §14.1 | Il nome della policy (testo libero del tenant) entra in `message_it` senza controllo dei termini vietati. | Validare il nome alla creazione, oppure citare solo id e versione. |
| R-22 | Bassa | §14.4 | Elenco dei termini vietati parziale (es. «allerta», «allarme», «continuità aziendale», «solvibil», «dissesto», «consigli», «suggeri»); manca la normalizzazione Unicode degli apostrofi. | Estendere l'elenco; normalizzare (NFKC, apostrofi) prima del controllo. |
| R-23 | Bassa | §13.1 passo 5, DET-01 | «Parametro usato» ambiguo quando l'esito si determina prima di usare `k`; esistenza di `DET-01.RUN` per not_evaluable non definita. | `illustrative_threshold` su ogni esito non `not_evaluable` delle regole con parametri; RUN solo se l'esito è determinato. |
| R-24 | Bassa | §15.1 | Esempio incompleto: input di `SHAPLEY.DUPONT3.EM`, `entity_id`, `analysis_id`, `result_id`; unità di `TREND.SLOPE` assente da §2.5. | Completare esempio e schema; unità di SLOPE = unità di M. |
| R-25 | Bassa | §10.4 | «−» Unicode e «p.p.» contro §14.2 (`-` ASCII, «punti percentuali»). | Allineare a §14.2. |
| R-26 | Bassa | AR-05, LIV-06 | L'AR-05 presenta `non_positive_cash` come condizione favorevole: è l'opposto. | Correggere il testo; valutare in rs-1.1.0 una regola di fatto «disponibilità liquide non positive». |
| R-27 | Bassa | AR-15, §16.4 | «Salvo uguaglianze esatte»: un'uguaglianza in `Fraction` può non esserlo in Decimal. | «Uguaglianze esatte rappresentabili in Decimal senza arrotondamento». |
| R-28 | Bassa | `traceability.csv` r. 18 e righe M2b | Riga 18 con 8 campi (preesistente); stato «specificato» fuori dal vocabolario del file (`covered`, `partial`, `not_started`). | Virgolette sulla descrizione della riga 18; usare `not_started`. |
| R-29 | Info | M2B_PROPOSAL §9.1 | M2b.0 prevede anche DATABASE_SCHEMA e TEST_PLAN: non aggiornati. | Completarli o dichiararne il rinvio. |
| R-30 | Info | §4.3, `reasons.py` | `missing_input` esiste in rs e nel motore; i messaggi accostati si ripetono. | Accettabile; eventualmente `input_not_computable` per rs. |

## Conformità

Nei template e nei nomi non ci sono parole che equivalgano a rating, merito creditizio, consigli di investimento o su strumenti finanziari (le occorrenze stanno solo nelle sezioni che elencano i divieti). La policy illustrativa è marcata (`[I]`, provenienza `forge_illustrative`, suffisso fisso) e non è presentata come giudizio professionale. Restano aperti R-07, R-08, R-09 e R-21.

## Raccomandazioni sulle ambiguità AR-01…AR-19

- **AR-01:** accettare; estendere la marcatura illustrativa alla severità (R-07).
- **AR-02:** accettare.
- **AR-03:** accettare `1e-20 × max(1, M)`; vincolo Shapley con gli scarti CHECK (R-17).
- **AR-04:** accettare l'applicazione rigorosa; in UI spiegare che la prima coppia richiede un'analisi con esercizio precedente.
- **AR-05:** accettare `not_evaluable`; correggere il testo su `non_positive_cash` (R-26).
- **AR-06:** accettare la lettura dal lineage, con test di contratto contro il `Resolver` sui golden GD-01…GD-16.
- **AR-07:** cambiare: controllo a inizio parola su forme verbali e operative (`\bvend(ere|i|a|ete|ita di)`, `\bacquist(are|a|ate)`, «strument* finanziar*») con elenco ammesso di didascalie civilistiche; «ricavi (voce A.1)» (R-09); risolvere il messaggio DPO (R-08).
- **AR-08:** accettare; l'elenco delle regole disattivate deve comparire nell'output e in UI.
- **AR-09:** accettare in via provvisoria (parere M7); in UI dichiarare chi ha scelto la severità.
- **AR-10:** accettare; precisare l'ambito di `period_differs` (R-19).
- **AR-11:** accettare `non_positive_base`; in rs-1.1.0 valutare una variante assoluta.
- **AR-12:** accettare; il limite «non è una verifica degli artt. 2446–2447» va mostrato anche in UI.
- **AR-13:** accettare; aggiungere il caso ai golden (R-12).
- **AR-14:** accettare come avviso; definire il caso NULL (R-15).
- **AR-15:** accettare con la precisazione di R-27.
- **AR-16:** accettare, con `input_warning`.
- **AR-17:** accettare, con vincolo DB e API che impedisca `forge_illustrative` nelle policy dei tenant.
- **AR-18:** cambiare (R-05).
- **AR-19:** accettare.

## Verdetto

**Approvabile con correzioni.** La matematica è corretta e tutti gli esempi sono riprodotti esattamente. Prima di M2b.1–M2b.3 vanno risolti R-01 e R-02 (Alta) e R-03…R-12 (Media): senza template completi, nomi degli indicatori e formato dei `ref`, i golden indipendenti GI-01…GI-08 non sono realizzabili come prescritto. Le correzioni Bassa e Info possono confluire nella stessa revisione del documento, prima del codice.

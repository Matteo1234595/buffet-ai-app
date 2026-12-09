# Review indipendente M2b.1 — pacchetto `forge.finance.intelligence` (rs-1.0.0)

- **Data:** 2026-12-09
- **Revisore:** agente distinto dall'autore (CLAUDE.md §4bis). Non ha scritto il pacchetto, i test né le modifiche alla documentazione.
- **Oggetto** (working tree non committato):
  - pacchetto puro `backend/src/forge/finance/intelligence/`: 17 moduli e `FINGERPRINTS.json`;
  - test `backend/tests/finance/intelligence/`;
  - modifiche a `backend/pyproject.toml` (due contratti import-linter, package data), `backend/tests/finance/unit/test_purity.py`, `docs/FINANCIAL_ENGINE.md` §11, `docs/traceability.csv`, `docs/TEST_PLAN.md`.
  - Fuori perimetro: `backend/tests/finance/golden_intelligence/` (lavoro di un altro agente).
- **Fonte normativa:** `docs/RULES_rs-1.0.0.md` v1.2, §2–§11, §15.1, §16; perimetro da `docs/M2B_PROPOSAL.md` §9.1 (M2b.1).
- **Metodo:**
  - lettura completa di tutti i moduli e confronto con la specifica, sezione per sezione; lettura dei test, con attenzione a cosa asseriscono (numeri della specifica o semplice riesecuzione);
  - suite pura eseguita: `pytest tests/finance/intelligence tests/finance/unit/test_purity.py` → **181 passati**; `lint-imports` → 5 contratti rispettati; copertura misurata con `coverage --branch`: **100%** (1290 istruzioni, 348 rami, 3 `pragma: no cover` giustificati);
  - script di prova solo nello scratchpad di sessione, con casi limite: zero negativo, base nulla e negativa, analisi bloccate (in mezzo alla serie, come riferimento, come membro escluso), `T = 2` e `T = 3`, esercizi brevi in serie, varianti diverse nel ponte, gruppi con riferimento non calcolabile, parametri di metodo diversi su analisi reali del motore, dimensioni massime (trend 10 × 72, gruppo 20 × 72, scomposizioni su 10 esercizi: tutte sotto 0,1 s), richieste ostili (corpo non oggetto, tipi errati, liste di 10⁶ elementi, annidamento profondo, stringhe da 10 MB, NUL e caratteri bidirezionali);
  - nessun file del repository modificato oltre a questo; nessun comando git di scrittura; nessuna azione esterna.
  - Nei file letti non c'è testo rivolto agli agenti.

## 1. Esito sintetico

L'implementazione è **fedele alla specifica** in tutte le sezioni verificate. Non ho trovato valori, stati, motivazioni o ordini diversi da quelli normati.

- **§2 Aritmetica.** Ogni calcolo avviene in `engine_context()` (copia locale), con canonicalizzazione `+ 0` e senza arrotondamenti. Nessun `float`, nemmeno implicito: nessuna divisione vera tra interi e nessun `Decimal(float)`; `from_stored` rifiuta valori non testuali. `TOL(M)` è conforme ad AR-03.
- **§3 Vista e compatibilità.** Il digest di `fs-1.1.0` è congelato nel pacchetto e un test verifica che coincida con quello del motore. Il contratto del lineage è verificato su GD-01…GD-16 e contro il `Resolver`.
- **§4 Motivazioni.**
  - Il filtro di precedenza, la regola unica di ordinamento (codice, input dichiarato, tupla cronologica) e la deduplicazione sulla quaterna sono corretti.
  - Le motivazioni del motore seguono quella che le introduce e sono rimosse con essa.
  - E-04 (a) e (b) sono riprodotti esattamente.
  - Ho verificato a mano l'indipendenza dall'ordine di raccolta.
- **§5 Comparabilità.**
  - La classe di durata replica `is_twelve_months` del motore (test parametrico).
  - Varianti confrontate sull'intera mappa; chiusura transitiva dei parametri solo sul periodo corrente; parametro nullo trattato come assente.
  - `prior_snapshot_id` NULL non genera avvisi.
  - Prove sul motore reale: `vat_rate` diverso su `DSO` e `nopat_tax_rate` diverso su `ROIC` producono `parameter_differs` con i token `param:` in ordine alfabetico.
- **§6–§7 Variazioni e trend.** E-06 ed E-07 (anche con `T = 4`) sono riprodotti. Con `-0.00` come base si ottiene `non_positive_base`. Con `T = 2` c'è il solo `insufficient_history` su `a_1`. Un'analisi bloccata in mezzo alla serie dà un solo `analysis_blocked`, deduplicato, su `DELTA` e `TREND`.
- **§8 Confronto tra entity.**
  - E-08 riprodotto, con mediana dispari e pari. L'output segue l'ordine della richiesta, senza punteggi né ordinamenti.
  - `members_excluded` elenca gli esclusi nell'ordine della richiesta.
  - Con il riferimento bloccato si ottiene il solo `analysis_blocked` su `r`; con il riferimento non calcolabile, `r` è escluso ma resta il termine del confronto.
- **§9–§10 Scomposizioni e Shapley.**
  - E-09a, E-09b (`1.190217391304347826086956522`), E-09c (residuo `0.00` esatto, `-0.00` canonicalizzato), E-09d (`4E-23`), E-10a, E-10b ed E-10c (le due forme, V-12) sono asseriti con i valori della specifica.
  - Il residuo Shapley è salvato e confrontato con il vincolo di §10.3.5.
- **§11 Direzioni.** Tabella identica alla specifica (21 + 9 ID, DPO escluso). `Δ = 0` non è mai peggiorativo.
- **§15.1 e §16.6.** Attribuzione, forma di `inputs` (esempio di §15.1 verificato campo per campo), ordine canonico e `results_hash` sono conformi.
- **Purezza.** Nessun I/O, orologio, casualità o LLM. Gli import sono solo stdlib pura (`decimal`, `json`, `hashlib`, `re`, `datetime.date`, …) e motore (`model`, `registry`, `_decimal`). L'import di `_decimal` è giustificato: §2.1 nomina proprio `forge.finance.engine._decimal.engine_context()`.
  - I contratti import-linter sono efficaci, perché `include_external_packages = true` e i divieti sono transitivi.
  - Le dipendenze consentite (`model` → `chart`, `registry`, `_decimal`) non raggiungono DB, piattaforma o I/O.
  - Nessuna soglia nel codice: le sole costanti numeriche vengono dalla specifica (tolleranza 1E-20, limiti 10/20, `T ≥ 3`).
- **Giudizi.** Nessun giudizio, rating o raccomandazione: i messaggi sono quelli del registry di §4.3.
- **Test.** Sono di buona qualità:
  - gli esempi asseriscono i numeri e le sequenze (`code`, `source`, `ref`) della specifica, non la semplice riesecuzione dell'implementazione;
  - i generatori dei property test non sono degeneri (fino a 5 fattori in [-10, 10] con 4 decimali, importi fino a 1e14, tre varianti dell'EBITDA con rettifiche, DuPont con segni misti);
  - la copertura al 100% non nasconde asserzioni deboli: le asserzioni su valori e motivazioni sono esplicite.

Le correzioni richieste riguardano la **robustezza della validazione della richiesta** prima dell'esposizione via API (P-01) e il **trasferimento nella specifica delle letture dell'autore**: oggi vivono solo nelle docstring, mentre la specifica è il contratto unico con il riferimento indipendente di M2b.3 (P-02).

## 2. Rilievi

| ID | Severità | Dove | Problema | Cosa fare |
|---|---|---|---|---|
| P-01 | Media | `request.py` (`parse_request`, `_analysis_ids`, `_policy`) | **La validazione della richiesta non regge un input ostile**, e sarà esposta dall'API in M2b.4. (a) Un corpo che non è un oggetto (lista, stringa, `null`) solleva `AttributeError` (`raw.get`), quindi un 500 non gestito. (b) `analysis_ids`, `reference_entity_id` e `policy.id` non hanno limiti di lunghezza né di formato. Sono accettati `""`, NUL (`\x00`), caratteri bidirezionali (U+202E) e stringhe da 10 MB, che finiscono nella richiesta canonica e in `request_hash`; in persistenza un NUL o un non-UUID causerebbe un errore del driver (500). (c) `policy.key` accetta qualunque stringa; `policy.version` accetta valori negativi, zero e interi enormi (fino al limite di cifre di `json`). Ogni campo ha un tipo verificato e le liste hanno un limite di lunghezza; il costo resta lineare anche con 10⁶ elementi. | Prima di M2b.4: (a) `if not isinstance(raw, Mapping)` → errore 422 tipizzato; (b) identificativi validati come UUID canonici, con lunghezza e insieme di caratteri limitati per gli ID dei fixture (es. `FORGE-TEST-[A-Za-z0-9-]{1,64}`, ammessi solo fuori produzione), altrimenti 422; (c) `key` diverso da `forge-illustrative@rs-1.0.0` → `policy_not_found`, `version` intero in `1…2³¹−1`. Test per ciascun caso. |
| P-02 | Media | `__init__.py` (letture 1–6), `request.py` (ordine dei controlli e codici per tipi errati), `run.py`; `RULES_rs-1.0.0.md` | **Le letture dell'autore non sono nella specifica**, che resta il contratto unico con il riferimento in `Fraction` di M2b.3 (RULES, introduzione e §16.4–§16.5). Alcune cambiano stato e sequenza delle motivazioni, che i golden confrontano: #2 numero e ID delle righe `BRIDGE` di una coppia con varianti diverse; #3 avvisi `parameter_differs` e `input_warning` su `BRIDGE` e `VOLMARGIN` (non elencati in §9.4, §9.5 e §4.7); #4 `period_length_differs` dei membri bloccati nella mediana (verificato: un membro bloccato, già escluso, con esercizio breve rende `CMP.MEDIAN` di un `flow` `not_computable`); #5 `DUPONT5.CHECK` `not_computable` con EBT o EBIT nulli. Un riferimento scritto solo dalla v1.2 può scegliere diversamente, e allineare poi uno all'altro erode l'indipendenza (come in M2 R-13). Sono letture coerenti con il testo e prudenti: le approvo nel merito (§3). Le letture sono anche elencate in modo incoerente: 6 nella docstring del pacchetto, 5 in FINANCIAL_ENGINE §11, 2 in `request.py`, 1 in `run.py`. | Errata **RULES v1.3** (nessun bump: `rs-1.0.0` non è rilasciato) con le nove letture rese normative, ognuna con una riga in §18 (AR-25…). Va fatta **prima** che l'agente dei golden scriva il riferimento, e comunicata all'agente di `golden_intelligence`. Un solo elenco numerato in specifica; docstring e FINANCIAL_ENGINE rimandano a quello. |
| P-03 | Bassa | `request.py` (`_analysis_ids`, `_policy`, `parse_request`) | **Codici d'errore incoerenti per gli errori di forma.** Un ID non stringa dà 404 `analysis_not_found`; `policy.id` o `version` di tipo errato danno 404 `policy_not_found`; `analysis_ids` presente ma non lista dà `missing_field`; `"policy": null` dà `missing_field` invece di `policy_required`. §12.1.8 dice che le validazioni di forma sono 422 e precedono i controlli d'accesso, e per ADR-013 il 404 indica una risorsa invisibile. Non c'è fuga di informazioni, perché nessun dato viene consultato. | Nell'errata di P-02 normare il codice per i tipi errati (es. un nuovo `invalid_field` 422, oppure `missing_field`/`unexpected_field`), con `policy: null` → `policy_required`; aggiornare i test di FI-10. |
| P-04 | Bassa | `view.py` (`AnalysisView.__post_init__`, `from_stored`), `request.py` (`lookup`) | **Invarianti della vista non verificati.** Non si controlla che un'analisi `blocked` abbia ogni risultato `not_computable`, che siano presenti tutti i 72 ID, che `result.formula_set` coincida con quello della vista e che i valori del lineage siano finiti (solo in `from_analysis`). Verificato: una vista bloccata con valori produce `CMP.VALUE` `ok` con valore e senza motivazioni. I fattori DuPont e le variazioni sono invece protetti da `analysis_blocked`. `lookup` non verifica che la chiave della mappa coincida con `view.analysis_id`. `_exact` accetta `"1_000"` e spazi, perché `Decimal` li tollera. Il motore e la persistenza attuali non producono questi casi: è difesa in profondità per il percorso `from_stored` di M2b.4. | Controlli in `__post_init__` (bloccata ⇒ tutto `not_computable`; insieme degli ID = registry; `formula_set` coerente; lineage finito) e in `lookup` (chiave = `analysis_id`); in `_exact`, forma decimale stretta (regex). Test. |
| P-05 | Bassa | `pyproject.toml` (contratti), `tests/finance/unit/test_purity.py` | **I controlli di purezza sono elenchi di divieti.** Né il contratto né il rilevatore AST colgono: i builtin `open`, `print`, `input`, `eval`, `exec`, `__import__`; `datetime.now()` e `date.today()`; moduli stdlib di rete o I/O (`urllib`, `http`, `ssl`, `smtplib`, `sqlite3`, `shutil`, `tempfile`, `logging`, `sys`, `importlib`, `uuid`); pacchetti installati come dipendenze transitive (`requests`, `urllib3`, `httpcore`, `anyio`); un `float` implicito da divisione tra interi (`int / int`). Il codice attuale è pulito. Lo stesso limite vale per il motore (preesistente). | Test con **elenco ammesso** degli import del pacchetto (stdlib pura più `forge.finance.intelligence` e i tre moduli del motore); divieto AST dei builtin e degli attributi `now`, `today`, `utcnow`, `getcontext`, `setcontext`; aggiungere al contratto i moduli citati. Valutare la trap `FloatOperation` nel contesto: non cambia alcun risultato. |
| P-06 | Info | `run.py` | `alert_evaluation` è validata ma solleva `NotImplementedError`, come dichiarato. Se l'API di M2b.4 arrivasse prima di M2b.2, quel `kind` darebbe un 500. | In M2b.4 non esporre `alert_evaluation` finché M2b.2 non è integrato, oppure mapparlo su un errore esplicito. |
| P-07 | Info | `registry.py`, `FINGERPRINTS.json` | Lettura #6: `RULE_SET_DIGEST` copre solo le parti del registry già implementate. È ammissibile perché `rs-1.0.0` non è rilasciato. L'impronta usa lo stesso algoritmo di FE-13: verificato, la funzione `sources_sha256` è riusata dal test del motore. | La review di M2b.2 deve verificare che il digest copra tutto l'elenco di §16.1 e che `FINGERPRINTS.json` sia aggiornato. |
| P-08 | Info | `view.py` (`_is_twelve_months`) | La regola dei 12 mesi è riscritta invece di essere riusata dal motore. Un test parametrico la confronta con `Statement`, quindi il rischio è contenuto. | Mantenere il test; in alternativa esporre dal motore una funzione pura sulle date. |

Nessun rilievo di severità Alta.

## 3. Le nove letture dell'autore

| # | Lettura | Coerente con la specifica | Prudente | Note |
|---|---|---|---|---|
| 1 | `inputs` con tutti i valori letti, `value_exact` nullo se non disponibile | Sì: §15.1 non lo esclude e gli `inputs` non sono confrontati dai golden | Sì | Da normare (P-02) |
| 2 | Righe `BRIDGE` di una coppia non calcolabile secondo la variante di `a_t` | Sì: la specifica non definisce le righe con varianti diverse | Sì: tutto `not_computable` [`variant_mismatch`] | Cambia numero e ID delle righe: da normare |
| 3 | `BRIDGE` e `VOLMARGIN` verificano varianti, durata e parametri su `EBITDA`, con avvisi di coppia e `input_warning` degli input dichiarati | Sì: è coerente con §6 e §10.2 | Sì: più avvisi, nessun valore in più | Cambia le motivazioni: da normare |
| 4 | Durata confrontata anche per i membri bloccati della mediana | Sì: è la lettura letterale di §4.7, che esenta solo le `variants` | Sì, ma severa: un membro già escluso può bloccare la mediana | Da confermare in specifica |
| 5 | `DUPONT5.CHECK` `not_computable` con EBT o EBIT nulli | Sì: il CHECK non esiste senza fattori | Sì | Da normare |
| 6 | Digest parziale fino a M2b.2 | Sì, finché il rule set non è rilasciato | — | P-07 |
| 7 | Ordine fisso dei controlli della richiesta | La specifica fissa i codici, non l'ordine: la scelta è legittima | Sì | I 422 dipendenti dai dati vengono dopo il caricamento delle viste, che la persistenza fa dopo i controlli d'accesso: conforme a §12.1.8 |
| 8 | Tipi errati mappati sul codice del campo | In parte: 404 per errori di forma | Non ci sono fughe di informazioni, ma la semantica è impropria | P-03 |
| 9 | `alert_evaluation` validata e non eseguita | Sì, è dichiarato | Sì: nessun risultato vuoto silenzioso | P-06 |

## 4. Checklist SECURITY §10

| Voce | Esito | Nota |
|---|---|---|
| `tenant_id` solo dal contesto autenticato | n/a | Pacchetto puro, nessun accesso a tenant o DB (M2b.4) |
| Nuove tabelle con RLS forzata e test di isolamento | n/a | Nessuna tabella (migrazione 0010 in M2b.4) |
| Nuovi endpoint con authz per ruolo e per entity | n/a | Nessun endpoint |
| Nessun dato C4 in log, errori, metriche | ✔ | `RequestError` porta solo il codice; i messaggi di `InvariantViolation` e `ValueError` sono testi fissi; nessun log |
| Input validati, dimensioni limitate, parser sicuri | ◐ | Liste limitate e tipi verificati; corpo non oggetto e identificativi senza limiti (P-01, P-03); vista non vincolata del tutto (P-04) |
| Nessun segreto nel diff | ✔ | Nessun segreto; solo ID `FORGE-TEST-` nei test |
| Chiamate LLM solo da `ai_gateway` | ✔ | Nessuna chiamata LLM; i testi sono quelli del registry |
| Contenuti utente trattati come dati | n/a | Nessun documento utente |
| Nessun tool AI con effetti esterni | n/a | — |
| Nuove dipendenze con scheda di verifica | ✔ | Nessuna nuova dipendenza (`hypothesis` era già pinnata) |
| Audit event per le azioni rilevanti | n/a | In M2b.4 |
| Motore finanziario: specifica aggiornata, versione, golden | ✔ / ◐ | Motore non modificato (`fs-1.1.0` intatto); specifica `rs-1.0.0` v1.2 scritta prima del codice; impronta del pacchetto presente (FI-09); golden GI in M2b.3, con il prerequisito P-02 |

## 5. Verdetto

**Approvabile con correzioni.** Il calcolo è corretto e deterministico, la purezza è rispettata e i test sono solidi. Prima di M2b.4 vanno chiusi P-01 (validazione della richiesta) e, prima che il riferimento dei golden sia scritto, P-02 (letture rese normative in RULES v1.3). P-03…P-05 possono essere pianificati con M2b.2–M2b.4.

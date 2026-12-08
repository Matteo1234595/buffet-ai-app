# Modello Excel Forge per il bilancio (`forge-bilancio-v1`)

Il modello serve a caricare un bilancio civilistico in Forge senza ambiguità. È un file `.xlsx` con un solo foglio da leggere, `Bilancio`, e un prospetto per file: la colonna dell'esercizio e, se presente, quella dell'esercizio precedente così come pubblicata nello stesso bilancio (comparativo).

Un modello vuoto, o compilato a partire da dati sintetici, si genera con `forge.ingestion.excel_template.build_workbook`. Dall'interfaccia (pagina dell'azienda, "Scarica il modello Excel") o da `GET /api/v1/documents/excel-template` (utente autenticato con un tenant; file `forge-bilancio-v1.xlsx`, M3.4).

## Struttura del foglio `Bilancio`

| Cella | Contenuto | Regola |
|---|---|---|
| B1 | `forge-bilancio-v1` | Identificativo del modello, esatto |
| B3 | Inizio esercizio | Testo `AAAA-MM-GG` (es. `2024-01-01`) oppure data di Excel |
| B4 | Fine esercizio | Come B3; durata inferiore a 24 mesi |
| B5 | Schema | `ordinario`, `abbreviato` o `micro` |
| B6 | Bilancio completo | `sì` o `no` (accettati anche `si`, `TRUE`/`FALSE`, `vero`/`falso`) |
| A9 e seguenti | Codice della voce | Codice del piano canonico (es. `SP.C.IV`, `CE.A.1`), una riga per voce, senza duplicati |
| B9 e seguenti | Descrizione | Testo libero, solo per la visualizzazione |
| C9 e seguenti | Importo dell'esercizio | Numero con al massimo 2 decimali |
| D9 e seguenti | Importo dell'esercizio precedente | Facoltativo; numero con al massimo 2 decimali |

Le righe vuote sono ignorate; sono lette al massimo 2.000 righe di voci. Le altre colonne e gli altri fogli non sono letti.

**Bilancio completo:** in un prospetto dichiarato completo una voce dello schema che manca vale zero, come consente la legge per le voci di importo nullo (art. 2423-ter c.c.). In un prospetto non completo una voce mancante è sconosciuta: gli indicatori che ne hanno bisogno risultano non calcolabili, mai stimati.

## Cosa viene rifiutato

Il file intero, al caricamento (errore immediato, nulla viene salvato):

- non è un `.xlsx` valido, oppure è cifrato, troncato, danneggiato o supera 20 MB;
- contiene macro, oggetti incorporati, controlli ActiveX, collegamenti a file o indirizzi esterni, connessioni dati, componenti aggiuntivi web o modelli di dati;
- contiene parti che il modello non prevede (`unsupported_part`), per esempio grafici o tabelle pivot. Sono ammessi fogli, stili, tema, commenti, tabelle, immagini PNG, JPEG e GIF, proprietà del documento, etichette di riservatezza e impostazioni di stampa;
- presenta strutture anomale: troppe parti, rapporto di compressione sospetto, nomi di percorso non validi, metadati troppo grandi, DTD o entità XML.

Se troppi file sono in verifica nello stesso momento, il caricamento risponde 503 (`busy`) e va ripetuto. Se l'organizzazione ha già 20 documenti in attesa di estrazione (Excel o XBRL), risponde 429 (`too_many_pending`).

Il contenuto, durante l'estrazione (il documento passa a `rejected` e il report indica la cella):

| Codice | Significato |
|---|---|
| `template_version` | B1 non contiene l'identificativo del modello |
| `period_invalid` | Data non leggibile, fine precedente all'inizio o esercizio di 24 mesi o più |
| `schema_invalid`, `complete_invalid` | Valore non ammesso in B5 o B6 |
| `code_unknown`, `code_duplicate`, `code_missing` | Codice inesistente, ripetuto o assente su una riga con importi |
| `value_not_numeric` | Testo in una cella di importo, oppure un numero scritto con caratteri diversi dalle cifre `0-9`, dal punto e dall'esponente |
| `value_precision` | Più di 2 decimali. Il valore **non** viene arrotondato: Excel può conservare `0,30000000000000004` dove si vede `0,30`. Va corretto nel file |
| `value_out_of_range` | Importo pari o superiore a 10^18 in valore assoluto |
| `formula_without_value`, `cell_error` | Formula senza risultato salvato, cella in errore (`#DIV/0!` …) |

Il documento è rifiutato anche se il foglio è danneggiato o contiene costrutti non ammessi (gli stessi codici del caricamento, per esempio `corrupt_archive`, `xml_dtd`, `bad_shared_string`). `internal_error` e `statement_invalid` indicano un difetto di Forge, non del file, e vanno segnalati.

Una formula con il risultato salvato è accettata e segnalata come avviso (`formula_cached_value`): si usa il valore calcolato da Excel.

Superato il controllo di contenuto, il motore verifica quadrature e coerenze (V-01…V-08). Il documento passa a `needs_confirmation`, oppure a `needs_review` se ci sono errori bloccanti. Nessun dato è usato per le analisi prima della conferma: le voci si correggono in revisione, con motivazione, e solo la conferma crea lo snapshot analizzabile (M3.4, `docs/ARCHITECTURE.md` §4.1).

I messaggi riportano codici e posizioni, mai importi.

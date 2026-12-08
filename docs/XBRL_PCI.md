# Bilanci XBRL — tassonomia PCI 2018-11-04 (M3.3)

Forge legge le istanze XBRL dei bilanci d'esercizio depositati al Registro Imprese, redatte con la tassonomia **PCI 2018-11-04** (principi contabili italiani), che è ancora quella richiesta per i depositi. Codice: `forge.ingestion.xbrl` (parser) e `forge.ingestion.pci_2018_11_04` (tabella dei concetti); il caricamento passa dallo stesso endpoint del modello Excel.

## Caricamento

- `POST /api/v1/entities/{id}/documents` con il file come corpo, `Content-Type` `application/xml`, `text/xml` o `application/xbrl+xml`, nome in `X-Forge-Filename` con estensione `.xbrl` o `.xml`.
- Al caricamento il documento intero è verificato in streaming, senza costruire l'albero (`safe_xml.scan`): XML ben formato, nessuna DTD, radice `xbrli:xbrl`, entro i limiti del job. Rifiuti: `xml_dtd`, `xml_malformed`, `xml_limits`, `not_xbrl`, `too_large`, `parse_timeout`. L'iXBRL (XHTML) non è supportato ed è rifiutato come `not_xbrl`.
- Limiti: 5 MiB (le istanze depositate stanno sotto 1 MB), 150.000 elementi, profondità 64, 64 attributi per elemento, 1.000 dichiarazioni di namespace, 50.000 fatti, 2.000 contesti, 200 unità, 10 secondi (controllati anche durante il parse). Al più 20 documenti in attesa di estrazione per tenant (429 `too_many_pending`).
- L'istanza è letta nel job di estrazione (`document.extract`).

## Regole di lettura

| Aspetto | Regola |
|---|---|
| Struttura | Contesti, unità, `schemaRef` e fatti sono figli della radice (la PCI non ha tuple): un fatto annidato → `fact_nested`, contesti o unità altrove non esistono. Id di contesti e unità solo nomi ASCII (`context_invalid`, `unit_invalid`; id di unità duplicati → `unit_invalid`). Fatti di altre versioni della tassonomia → `taxonomy_unsupported`. Un concetto dei prospetti scritto con maiuscole diverse → `concept_unknown` (errore, mai ignorato). Tutti i fatti letti appartengono alla stessa entità (`entity_mixed`). Concetti di Stato patrimoniale solo su istanti, di Conto economico solo su durate (`period_type_invalid`). |
| Schema | Dall'unico `link:schemaRef`, nome del file di entry point: `itcc-ci-ese-2018-11-04.xsd` ordinario, `-abb-` abbreviato, `-micr-` micro. Il consolidato (`-cons-`) è rifiutato (`consolidated_not_supported`); altre tassonomie o versioni, o più `schemaRef`, sono rifiutate (`taxonomy_unsupported`). |
| Esercizio | Il contesto di durata con la data di fine più recente tra quelli usati dai fatti dei prospetti; Stato patrimoniale alla sua data di fine. Nessuna durata → `period_missing`; 24 mesi o più → `period_invalid`. Due durate con la stessa fine, o qualunque durata diversa dall'esercizio e dal comparativo → `period_ambiguous`: un fatto in un periodo successivo non può spostare l'esercizio. Colonna corrente tutta a zero → `no_statement_facts`; Stato patrimoniale nel comparativo ma non alla fine dell'esercizio → `period_ambiguous`. |
| Comparativo | La durata che termina il giorno prima dell'inizio dell'esercizio (meno di 24 mesi) e lo Stato patrimoniale a quella data. |
| Altri contesti | Contesti con `segment` o `scenario` (dimensioni), `forever` o istanti ad altre date: il fatto è ignorato e segnalato come avviso `context_ignored` con l'id del contesto. |
| Unità | Solo un'unità con un'unica `measure` `EUR` il cui prefisso è dichiarato **solo** come `http://www.xbrl.org/2003/iso4217` nel documento. Altrimenti `unit_not_eur` (errore): un prefisso ridefinito altrove rende l'unità non riconosciuta, mai indovinata. |
| Importi | Numero decimale esatto (niente notazione esponenziale, virgole o spazi), al più 2 decimali effettivi, meno di 10^18 in valore assoluto. L'attributo `decimals` è una dichiarazione di precisione, non un ordine di arrotondare: Forge non arrotonda mai. Errori: `value_not_numeric`, `value_precision`, `value_out_of_range`. Fatti `xsi:nil="true"` senza contenuto ignorati; con un contenuto, o con un `xsi:nil` non booleano → `value_not_numeric`. |
| Duplicati | Lo stesso concetto nello stesso periodo con valori diversi → `fact_inconsistent` (errore); con lo stesso valore è accettato. |
| Completezza | Un prospetto depositato è completo: le voci di importo zero possono essere omesse (art. 2423-ter c.c.), quindi una voce dello schema assente vale zero. |
| Altri contenuti | Dati anagrafici, nota integrativa, rendiconto finanziario e qualunque concetto fuori dalla tabella sono ignorati. La tassonomia non è mai caricata: i concetti sono riconosciuti per nome nel namespace `http://www.infocamere.it/itnn/fr/itcc/ci/2018-11-04`. Scelta deliberata (M3.5): un deposito reale contiene centinaia di concetti validi della nota integrativa che non hanno una voce nel prospetto, quindi un concetto sconosciuto non è un errore. Una voce di prospetto mancante non passa inosservata: i totali sono mappati, e la somma dei figli presenti che non torna con il totale emerge come errore V-02/V-03 del motore in revisione (test `test_unknown_concepts_are_skipped_and_missing_lines_surface`). |

Gli errori portano il documento in `rejected`, con codice e posizione (concetto o contesto), mai valori. Gli avvisi restano visibili nell'estrazione; le voci estratte hanno `source_ref = {"concept": "itcc-ci:<nome>", "context": "<id>"}`.

## Tabella dei concetti

`forge.ingestion.pci_2018_11_04` classifica ognuno dei 253 concetti monetari delle tabelle di Stato patrimoniale e Conto economico (ordinario, abbreviato, micro):

- `MAPPED` (179): concetto → codice del piano canonico (`chart.py`), uno a uno. Segni come in bilancio: costi, svalutazioni, interessi e imposte positivi.
- `DETAIL` (70): dettaglio più fine del piano canonico il cui totale è mappato (scadenze dei crediti immobilizzati, TD-07 C-02; componenti di C.15–C.17, D.18–D.19 e 20; singole riserve dentro A.VI; sottovoci dei raggruppamenti dell'abbreviato). Ignorato: il valore arriva dal totale.
- `UNMAPPED` (4): voci senza equivalente canonico che cambiano un totale. Se non nulle generano l'avviso `concept_unmapped`; il totale depositato resta, e la validazione del motore (V-02) segnala la differenza.

**Residui noti.**
- **Imposte anticipate (C.II.5-ter):** la tassonomia ne riporta solo il totale, senza la ripartizione entro/oltre che il piano canonico prevede per lo schema ordinario. In un ordinario con 5-ter non nullo l'avviso `breakdown_missing` accompagna l'errore bloccante V-02 del motore: il documento va in `needs_review` e la ripartizione si inserisce nella revisione: due correzioni `SP.C.II.5ter.E` e `SP.C.II.5ter.O` con motivazione (es. dalla nota integrativa), dopo le quali V-02 si risolve e il documento si può confermare (M3.4, `test_review.py::test_xbrl_deferred_tax_split_is_entered_in_review`). Registrato come TD-07 C-05.
- **Immobilizzazioni materiali destinate alla vendita, attività finanziarie per la gestione accentrata della tesoreria, perdita ripianata nell'esercizio:** nessuna voce canonica (`concept_unmapped`).
- **Abbreviato, A.2 + A.3 in un'unica voce:** nessuna voce canonica che li unisca (`concept_unmapped`); il totale A resta.

## Fonte e licenza della tassonomia

| Campo | Valore |
|---|---|
| Pacchetto | `PCI-2018-11-04.zip` da `https://it.xbrl.org/wp-content/uploads/sites/5/2018/11/PCI-2018-11-04.zip` |
| Dimensione | 427.462 byte |
| SHA-256 | `c24b86375529469ca0be9a06b231fbb05da18df99fa36a1db2e587ab51e2f0f1` |
| Consultato | 2026-12-07 |
| Licenza | **Nessuna licenza trovata** (sito di XBRL Italia, Registro Imprese, file del pacchetto). |

Decisione del fondatore (2026-12-07, D-M3-2): nel repository c'è **solo** la tabella derivata nome del concetto → codice canonico, con fonte, versione e hash. Nessun file della tassonomia, etichetta o linkbase è copiato; le istanze di test usano solo nomi di concetti. **Prima dell'uso commerciale** il fondatore chiede a XBRL Italia una conferma scritta delle condizioni d'uso (azione aperta in FORGE_STATUS).

## Test

- `backend/tests/fixtures/xbrl/`: istanze sintetiche scritte da un agente che non ha letto il parser né la tabella, a partire dalla tassonomia e dal piano canonico, con i valori attesi (`*.expected.json`). Criterio di uscita M3.3: 100% dei valori attesi su almeno 6 istanze (ordinario, abbreviato, micro, esercizio breve, comparativo, voci mancanti).
- `backend/tests/test_xbrl.py`: regole e casi ostili (DTD, iXBRL, consolidato, tassonomia sconosciuta, unità non EUR o con prefisso ridefinito, contesti dimensionali, precisione, fatti incoerenti, limiti, timeout, avvisi), upload e job.

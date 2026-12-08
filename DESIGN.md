# DESIGN.md — Design system di Forge OS (AI CFO)

Fonte unica delle scelte visive dell'interfaccia. Implementazione: `frontend/src/app/globals.css` (token come custom property, tema chiaro e scuro), componenti condivisi in `frontend/src/app/ui.tsx`, `Shell.tsx`, `icons.tsx`. Nessuna libreria di componenti, nessun font o asset esterno (privacy e CSP futura). Versione 2 del 2026-12-08, su richiesta del fondatore di un'interfaccia "moderna e innovativa"; sostituisce la direzione "carta di lavoro vidimata" della mattina, di cui conserva segni a margine, totali a doppia riga e sigillo.

## 1. Pubblico e tono
Il commercialista che rivede i bilanci di 25–100 aziende; il CFO o l'imprenditore che legge i risultati. Il lavoro: verificare voce per voce un bilancio estratto, correggerlo con motivazione, confermarlo, leggerne l'analisi sapendo da dove viene ogni numero. Registro professionale, preciso, calmo. Nessuna "magia AI": l'innovazione è nella verificabilità.

## 2. Concetto: "strumento di verifica"
Forge trasforma un bilancio in uno strumento di misura tarato: si vede subito cosa è verificato, cosa è stato corretto, cosa non torna, e ogni numero dell'analisi si risale fino alla cella o al concetto XBRL.

Tre segni distintivi, tutti funzionali:
1. **Barra di verifica** (pagina del documento): una tacca per ogni voce del prospetto, nell'ordine del piano dei conti, colorata per stato (estratta, corretta, aggiunta, in anomalia); i totali sono tacche più alte. Mostra a colpo d'occhio dove sono i problemi. Accompagnata da conteggi testuali; per i lettori di schermo è un'immagine con descrizione riassuntiva.
2. **Esploratore dell'origine** (pagina delle analisi): ogni indicatore si apre in un pannello laterale con formula, input e, per le voci di bilancio, l'origine nello snapshot confermato (concetto e contesto XBRL o cella Excel, oppure la correzione che l'ha impostata) con il link al documento. Gli input che sono altri indicatori si aprono a loro volta.
3. **Il sigillo**: lo snapshot confermato è un timbro (`3px double`, accento) con id, versione e data. Unico elemento enfatico; alla conferma compare con un breve movimento "a timbro".

Restano dalla v1: segni a margine `✓ Δ + !` con legenda, totali con doppia riga, riferimenti in monospazio solo per identificatori reali, verbi di registro ("Registra correzione", "Conferma e crea lo snapshot", "Esegui analisi").

## 3. Token
Chiaro (predefinito) e scuro (`prefers-color-scheme` o scelta esplicita salvata nel browser, `data-theme` su `<html>`).
```
chiaro: --canvas #f3f4f6  --surface #fff  --surface-2 #f8f9fb  --rule #e2e5ea  --rule-strong #c7ccd4
        --field-border #8a919c  --ink #0f1729  --ink-2 #475161  --ink-3 #687080
        --accent #2847d0  --accent-hover #1f39ab  --accent-tint #eaeefc  --on-accent #fff
        --ok #0b7350/#e3f4ec  --warn #8f5200/#fdf2dc  --danger #b42318/#fdecea  --corrected #fff6e5
        --rail #0f1729  --rail-ink #b8c0cc  --rail-ink-strong #fff  --rail-hover #1b2539
        --rail-accent #8ea7ff (focus e pagina corrente sulla barra scura, in entrambi i temi: ≥ 6,6:1)
scuro:  --canvas #0b111c  --surface #111a28  --surface-2 #0e1623  --rule #223047  --rule-strong #33445f
        --field-border #6b7a92  --ink #e6ebf2  --ink-2 #a9b4c3  --ink-3 #8a96a8
        --accent #8ea7ff  --accent-hover #aabdff  --accent-tint #1a2547  --on-accent #0b111c
        --ok #57d3a4/#0f2a22  --warn #f2b75a/#2b2112  --danger #ff8f85/#2e1517  --corrected #272012
        --rail #070c14
```
Contrasti verificati: testo ≥ 4,5:1 su `--surface` e `--canvas` in entrambi i temi; bordi dei campi, scheda selezionata, anello di focus e segno della pagina corrente sulla barra scura ≥ 3:1. Il tema salvato è applicato prima del primo disegno da uno script costante nel layout.
Tipografia: `system-ui` (SF Pro, Segoe UI, Roboto) per tutto, cifre tabulari ovunque; monospazio solo per identificatori. h1 28/34 600, tracking −0,02 em; h2 15/22 600; testo 14/20; etichette 13/18; numeri chiave 26/32 600.
Spaziatura 4·8·12·16·24·32·48. Raggi gerarchici: 12 pannelli, 8 controlli, 6 badge (mai a pillola), 4 codici. Ombra solo per pannelli (`0 1px 2px` a bassa opacità) e per elementi sopra la pagina (palette, pannello laterale).

## 4. Struttura
- **Barra laterale** scura da 240 px (≥ 1024 px): marchio, navigazione per contesto (Organizzazioni; Aziende dell'organizzazione; per l'azienda aperta Documenti e Analisi), in fondo tema e uscita. Sotto 1024 px diventa un pannello che si apre dal pulsante menu della barra superiore.
- **Barra superiore** sottile e fissa: ricerca "Cerca o vai a…" con ⌘K / Ctrl+K, avviso dell'ambiente di sviluppo come badge.
- **Contenuto** fino a 1280 px: intestazione di pagina con percorso (`nav aria-label="Percorso"`), titolo, stato, metadati; poi pannelli.

## 5. Componenti
Pannelli con intestazione e tabelle a tutta larghezza; tabelle numeriche con intestazione fissa, cifre tabulari, totali a doppia riga, righe corrette su fondo `--corrected`; badge di stato con punto (stati) o senza (ruoli); notifiche con bordo sinistro; scheletri di caricamento; stati vuoti che indicano l'azione successiva. **Palette comandi** (`role="dialog"`, combobox con lista): navigazione e azioni della pagina (vai a una voce, apri un indicatore); frecce, Invio, Esc; il focus torna all'elemento di partenza. **Pannello laterale** (`<dialog>` nativo aperto con `showModal`: la pagina dietro è inerte) per l'esploratore dell'origine, chiuso con Esc, con il pulsante o con un clic fuori; il focus torna all'elemento di partenza o, se è sparito, alla ricerca. Con palette, pannello laterale o menu mobile aperti la pagina dietro è inerte e non scorre. Ogni pagina ha il proprio titolo (`<title>` da `PageHeader`). Barra di verifica: gli stati differiscono anche per forma (estratta bassa, corretta media, aggiunta contornata, in anomalia piena). Indicatori di sintesi in un'unica striscia con divisori, non in schede. Icone SVG disegnate nel progetto (tratto 1,75, `aria-hidden`), mai emoji.

## 6. Movimento
Solo in risposta a un'azione: comparsa della palette e del pannello laterale (160–200 ms, ease-out), timbro del sigillo alla conferma (240 ms), lampeggio della riga raggiunta. Transizioni dei controlli 120 ms. Con `prefers-reduced-motion` nessun movimento: gli stati finali compaiono direttamente.

## 7. Pagine
1. **Organizzazioni** e **Aziende**: elenco e creazione.
2. **Azienda**: coda di lavoro dei documenti (prima i documenti da correggere e da confermare), caricamento, prospetti confermati con sigillo piccolo, accesso alle analisi.
3. **Documento**: barra di verifica, report anomalie con "Vai alla voce", prospetto con segni a margine e schede per esercizio, pannello di revisione fisso a destra (≥ 1100 px), sigillo quando confermato.
4. **Analisi**: scelta dello snapshot corrente e del precedente, esecuzione, indicatori per famiglia (redditività, liquidità, solidità, efficienza, flussi, valore) con valore, unità e stato; non calcolabili con il motivo; ogni indicatore apre l'esploratore dell'origine. I valori sono quelli del motore: il frontend li formatta, non li calcola.

## 8. Da evitare
Etichette maiuscole spaziate, badge a pillola, stringhe unite da " · ", sfumature e vetro decorativi, schede identiche con la stessa ombra, monospazio fuori dagli identificatori, emoji come icone, colore come unico portatore di significato, verde o blu come decorazione, numeri calcolati nel browser.

## 9. Riferimenti
WCAG 2.2 AA; regole UX della libreria UI/UX Pro Max (focus, bersagli ≥ 24 px e 44 px su mobile, movimento ridotto, nessuno scorrimento orizzontale a 375 px).

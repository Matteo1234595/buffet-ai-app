# DESIGN.md — Design system di Forge OS (AI CFO)

Fonte unica delle scelte visive dell'interfaccia. Implementazione: `frontend/src/app/globals.css` (token come custom property, nessuna libreria, nessun font esterno). Direzione decisa il 2026-12-08 (mandato di autonomia del fondatore, traccia "Design system premium" della ROADMAP).

## 1. Pubblico e tono
Il commercialista che rivede i bilanci di 25–100 aziende, il CFO o l'imprenditore che legge i risultati. Il lavoro: verificare voce per voce un bilancio estratto, correggerlo con motivazione, confermarlo. Registro professionale: preciso, impersonale, calmo. Serio, mai "magia AI".

## 2. Concetto: "carta di lavoro vidimata"
Dalla carta di lavoro del revisore: ogni voce porta un segno a margine, il prospetto confermato riceve un sigillo. Ogni numero è visibilmente *in esame* o *confermato*, e la sua origine è sempre a un colpo d'occhio.

Segni distintivi:
1. **Colonna dei segni a margine** (28 px, prima del codice): `✓` estratta dalla fonte, `Δ` corretta, `+` aggiunta in revisione, `!` citata in un'anomalia. Testo nascosto per i lettori di schermo e legenda di una riga sopra la tabella.
2. **Riferimenti di lavoro** in monospazio: cella (`Bilancio!C14`) o concetto XBRL, codici, id degli snapshot. Il monospazio è solo per identificatori reali.
3. **Il sigillo**: lo snapshot confermato è un timbro (`3px double`, raggio 6 px, inchiostro blu) con id, versione e data di conferma. È l'unico elemento enfatico dell'app.
4. **Totali con doppia riga**: le voci di totale (nodi del piano con componenti, flag `total` dell'API) hanno `border-bottom: 3px double` e peso 600, come nei prospetti contabili.
5. **Voce dei testi**: verbi di registro ("Registra correzione", "Conferma e crea lo snapshot", "Vai alla voce"). Niente punti esclamativi né enfasi sull'AI. Il prodotto usa i propri termini: "Confermato", non "Vidimato".

## 3. Token
```
--paper:#f2f4f1  --surface:#fff  --surface-sunk:#f7f8f6
--rule:#d5dbd3  --rule-strong:#b4bcb2  --field-border:#878f86 (3,3:1)
--ink:#14202b (14,9:1)  --ink-2:#4b5560 (6,9:1)  --ink-3:#69727b (4,9:1, placeholder)
--accent:#1e3f8f (9,7:1)  --accent-hover:#173374  --accent-tint:#e9eef9  --seal:var(--accent)
--ok:#1c6b3f / --ok-bg:#e4f2e9   --warn:#8a5300 / --warn-bg:#fdf1d8
--danger:#a3221f / --danger-bg:#fbe9e7   --info:var(--accent) / --info-bg:var(--accent-tint)
--neutral-bg:#eceee9  --corrected-bg:#fff7e6
--font-text: system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif
--font-display: Charter,"Iowan Old Style","Palatino Linotype",Cambria,Georgia,serif   (solo h1)
--font-mono: ui-monospace,"SF Mono","Cascadia Mono",Menlo,Consolas,monospace
Tipografia (dimensione/interlinea): 12/16 meta · 13/18 tabelle ed etichette · 14/20 testo · 16/22 h2 (600) · 26/32 h1 display (600, -0,01em); h1 mobile 22/28
Spaziature: --s1 4 · --s2 8 · --s3 12 · --s4 16 · --s5 24 · --s6 32 · --s7 48 (px)
Raggi: --r-sm 4px (badge, code, input) · --r-md 6px (pulsanti, pannelli, sigillo)
Ombra: --shadow-pop 0 4px 16px rgb(20 32 43/.12) solo per popover e pannello laterale; i pannelli usano bordi
Focus: 2px solid var(--accent), offset 2px su ogni elemento interattivo (:focus-visible)
```
`font-variant-numeric: tabular-nums` sul `body`. Tema scuro rinviato: ogni valore è già un token.

## 4. Struttura
- **Barra superiore** (non navigazione laterale: le tabelle hanno bisogno della larghezza): 52 px, superficie, bordo inferiore, 3 px di accento in alto; a sinistra "Forge OS" e "AI CFO"; al centro (≥768 px) il percorso; a destra "Esci" come pulsante leggero. Il banner dell'ambiente di sviluppo resta sotto la barra, a tutta larghezza, senza chiusura.
- `main` largo al massimo 1240 px, margini 32 px (16 px sotto 640 px). Login in un pannello di 440 px.
- **Intestazione di pagina**: breadcrumb (13 px, separatori "/", ultimo elemento `aria-current`); riga del titolo con badge di stato e azione principale a destra (va a capo su mobile); metadati in una griglia `<dl class="meta">`, non in una stringa unita da " · ".

## 5. Componenti
- **Pulsanti**: 36 px (area di tocco ≥44 px su mobile), raggio 6, 14 px 600. Primario accento; secondario superficie con bordo; pericolo `--danger`; `.small` 28 px 13 px; disabilitato `--neutral-bg` e `--ink-3`, senza opacità. Hover 120 ms ease-out, `scale(.98)` alla pressione.
- **Campi**: 36 px, bordo `--field-border`, raggio 4; etichette 13 px 600 con iniziale maiuscola; errore con bordo `--danger` e messaggio collegato da `aria-describedby`; importi allineati a destra con cifre tabulari.
- **Pannelli** (`section.panel`): superficie, bordo, raggio 6; intestazione con h2 ed eventuale conteggio o azione, padding 12/16, riga inferiore.
- **Tabelle**: intestazioni 12 px 600 in minuscolo con iniziale maiuscola, `--ink-2`, su `--surface-sunk`; righe 36 px con filetto e hover. `table.numeric` dentro `.table-scroll` con intestazione fissa (`position: sticky`); importi a destra, cifre tabulari, segno "−"; riga corretta su `--corrected-bg` con "estratto: …" in 12 px. Sotto 640 px l'origine va su una seconda riga sotto la voce.
- **Badge** di stato: raggio 4 (timbri, non pillole), 12 px 600, punto di 6 px. Caricato neutro; in estrazione info con punto pulsante (statico con movimento ridotto); da correggere pericolo; da confermare avviso; confermato ok con ✓; rifiutato neutro con bordo tratteggiato.
- **Avvisi** (`.notice`, `.warn`, `.error`, `.info`): fondo tinto, bordo sinistro di 3 px nel colore di stato, raggio 4.
- **Schede**: controllo segmentato con `role="tab"` e frecce da tastiera.
- **Stati**: vuoto = una frase e l'azione successiva; caricamento = scheletro di 4 righe, nessuno spinner; errore = cosa è fallito e cosa fare.

## 6. Movimento
Solo in risposta a un'azione: pulsanti 120 ms; la riga raggiunta con "Vai alla voce" o appena corretta lampeggia in `--accent-tint` per 600 ms; il pannello laterale non si anima. Con `prefers-reduced-motion` tutto è istantaneo.

## 7. Pagine
1. **Revisione del documento**: a ≥1100 px due colonne, tabella e "Pannello di revisione" fisso di 360 px (conteggio anomalie, form di correzione, conferma o rifiuto). "Correggi" compila il pannello e porta il focus sull'importo. Su mobile: anomalie, tabella, form, decisione.
2. **Colonna dei segni e rimando dalle anomalie**: ogni anomalia ha "Vai alla voce" (cambia scheda, scorre alla riga, la evidenzia).
3. **Il sigillo** nell'intestazione del documento confermato e, in piccolo, nei prospetti confermati dell'azienda. Il pulsante di conferma dichiara la conseguenza e, con errori bloccanti, mostra quanti ne restano.
4. **Barra e intestazione** su tutte le pagine, con percorso Studi / Aziende / azienda / file.
5. **Pagina dell'azienda come coda di lavoro**: documenti ordinati per stato (da correggere e da confermare per primi), stato come prima colonna, caricamento compatto con il modello Excel come azione secondaria.

## 8. Da evitare
Etichette maiuscole spaziate, badge a pillola, stringhe unite da " · ", schede identiche con ombra, monospazio o serif fuori da identificatori e h1, sfumature, verde o blu usati come decorazione.

## 9. Riferimenti
Analizzati come livello di esecuzione, senza copiarne elementi: TeamSystem Check Up Impresa, Bilancio&Crisi, Fathom, Datarails, Agicap, Linear (densità delle righe). Lo spazio che Forge occupa: la prova voce per voce dell'origine di ogni numero e la revisione umana registrata.

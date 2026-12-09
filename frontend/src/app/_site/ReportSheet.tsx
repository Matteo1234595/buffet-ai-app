import { Icon } from "../icons";

/*
 * The first page of the printable "Check-up finanziario" (analysis/report/page.tsx), redrawn in
 * HTML/CSS as an A4 sheet for the landing. It does not import report.css: its styles live in
 * site.css under `.site .s-a4`, sized in container units so the page keeps its proportions at any
 * width. Synthetic FORGE-TEST figures, consistent with the rest of the page:
 *   REVENUE 2.431.500; EBITDA 277.190 (11,4 %); NET_INCOME 148.320 (6,1 % of revenue);
 *   PFN 512.800 (1,85x EBITDA); CURRENT_RATIO 1,42x; ROE 12,7 %; 71 of 72 computed (DSO nc).
 *   Conto economico: 2.468.900 - 1.512.400 = 956.500; 956.500 - 679.310 = 277.190.
 */

const KPIS = [
  { name: "Ricavi", value: "2.431.500 €" },
  { name: "EBITDA", value: "277.190 €" },
  { name: "Margine EBITDA", value: "11,4 %" },
  { name: "Utile netto", value: "148.320 €" },
  { name: "Posizione finanziaria netta", value: "512.800 €" },
  { name: "PFN/EBITDA", value: "1,85×" },
  { name: "Indice di liquidità corrente", value: "1,42×" },
  { name: "ROE", value: "12,7 %" },
];

const ROWS = [
  { name: "Ricavi", formula: "CE.A.1", value: "2.431.500 €" },
  { name: "Valore della produzione operativa", formula: "CE.A.1 + CE.A.2 + CE.A.3 + CE.A.4", value: "2.468.900 €" },
  { name: "Costi esterni", formula: "CE.B.6 + CE.B.11 + CE.B.7 + CE.B.8", value: "1.512.400 €" },
  { name: "Valore aggiunto", formula: "PRODUCTION_VALUE_OPERATING + CE.A.5 − EXTERNAL_COSTS − CE.B.14", value: "956.500 €" },
  { name: "EBITDA", formula: "VALUE_ADDED − CE.B.9", value: "277.190 €" },
];

export function ReportSheet() {
  return (
    <div
      className="s-a4-stack"
      role="img"
      aria-label="Prima pagina del report di prova, in formato A4: Check-up finanziario di FORGE-TEST Officine Rossi S.r.l., esercizio 2025, con il sigillo del prospetto confermato versione 1. Sintesi: ricavi 2.431.500 euro, EBITDA 277.190 euro, margine EBITDA 11,4 %, utile netto 148.320 euro, posizione finanziaria netta 512.800 euro, PFN/EBITDA 1,85, indice di liquidità corrente 1,42, ROE 12,7 %. Pagina 1 di 11."
    >
      <div className="s-a4 s-a4--back" aria-hidden="true" />
      <div className="s-a4" aria-hidden="true">
        <div className="a4-page">
          <div className="a4-cover">
            <div className="a4-brand">
              <span className="a4-mark">
                <Icon name="logo" size={20} />
              </span>
              <span>
                Forge <span className="a4-sub">AI CFO</span>
              </span>
            </div>
            <div className="a4-main">
              <div>
                <p className="a4-h1">Check-up finanziario</p>
                <p className="a4-company">FORGE-TEST Officine Rossi S.r.l.</p>
                <p className="a4-ids">
                  <span>Forma giuridica S.r.l.</span>
                  <span>ATECO 25.62.00</span>
                </p>
              </div>
              <div className="a4-seal">
                <strong>Prospetto confermato</strong>
                <span>Versione 1</span>
                <span>
                  Snapshot <code>7f3a2c41</code>, 9 dic 2026
                </span>
              </div>
            </div>
            <dl className="a4-meta">
              <div>
                <dt>Esercizio</dt>
                <dd>1 gennaio 2025 – 31 dicembre 2025</dd>
              </div>
              <div>
                <dt>Analisi del</dt>
                <dd>9 dicembre 2026</dd>
              </div>
              <div>
                <dt>Confronto</dt>
                <dd>Con l&apos;esercizio 2024</dd>
              </div>
              <div>
                <dt>Formule</dt>
                <dd>fs-1.1.0</dd>
              </div>
              <div>
                <dt>Indicatori calcolati</dt>
                <dd>71 su 72</dd>
              </div>
            </dl>
            <p className="a4-note">
              Analisi descrittiva dei dati del bilancio confermato. Non è consulenza finanziaria, né un
              giudizio sul merito di credito, né un&apos;attestazione.
            </p>
          </div>

          <p className="a4-h2">Sintesi</p>
          <dl className="a4-kpis">
            {KPIS.map((k) => (
              <div key={k.name}>
                <dt>{k.name}</dt>
                <dd>{k.value}</dd>
              </div>
            ))}
          </dl>
          <p className="a4-muted">Valori calcolati dal motore Forge sul prospetto confermato.</p>

          <p className="a4-h2">Indicatori per famiglia</p>
          <p className="a4-h3">Conto economico</p>
          <div className="a4-table">
            <div className="a4-tr a4-th">
              <span>Indicatore e formula</span>
              <span>Valore</span>
              <span>Stato</span>
            </div>
            {ROWS.map((r) => (
              <div className="a4-tr" key={r.name}>
                <span>
                  {r.name}
                  <span className="a4-formula">{r.formula}</span>
                </span>
                <span className="a4-num">{r.value}</span>
                <span className="a4-ok">Calcolato</span>
              </div>
            ))}
          </div>

          <div className="a4-foot">
            <span>Forge AI CFO, check-up finanziario</span>
            <span>Pagina 1 di 11</span>
          </div>
        </div>
      </div>
    </div>
  );
}

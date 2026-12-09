import { Icon } from "../icons";

/*
 * The hero picture: an HTML re-creation of Forge's document review page (DESIGN.md §2.1 and §7.3)
 * with synthetic FORGE-TEST data. It is a picture, so it is one role="img" with a summary; the
 * markup mirrors the real page (rail, command bar, verification bar, statement with margin marks,
 * review panel) at a smaller scale.
 *
 * The figures add up: the five receivables shown sum to the SP.C.II total (1.298.300,00), and the
 * bar holds 64 ticks = 62 extracted + 2 added, as the counts say. The deferred-tax split
 * (SP.C.II.5ter.E/O) is the real case of docs/XBRL_PCI.md: the PCI taxonomy has no entro/oltre
 * breakdown, so the reviewer adds it with a reason.
 */

const TOTAL_TICKS = [5, 14, 22, 31, 33, 40, 47, 55, 63];
const ADDED_TICKS = [27, 28];
const TICKS = Array.from({ length: 64 }, (_, i) => ({
  total: TOTAL_TICKS.includes(i),
  added: ADDED_TICKS.includes(i),
}));

type Row = {
  mark: "x" | "a";
  code: string;
  label: string;
  amount: string;
  origin: string;
  total?: boolean;
};

const ROWS: Row[] = [
  {
    mark: "x",
    code: "SP.C.II.1.E",
    label: "Crediti verso clienti, entro l'esercizio",
    amount: "1.183.900,00",
    origin: "itcc-ci:CreditiVersoClientiEsigibiliEntroEsercizioSuccessivo",
  },
  {
    mark: "x",
    code: "SP.C.II.5bis.E",
    label: "Crediti tributari, entro l'esercizio",
    amount: "64.250,00",
    origin: "itcc-ci:CreditiCreditiTributariEsigibiliEntroEsercizioSuccessivo",
  },
  {
    mark: "a",
    code: "SP.C.II.5ter.E",
    label: "Imposte anticipate, entro l'esercizio",
    amount: "18.400,00",
    origin: "aggiunta in revisione",
  },
  {
    mark: "a",
    code: "SP.C.II.5ter.O",
    label: "Imposte anticipate, oltre l'esercizio",
    amount: "9.600,00",
    origin: "aggiunta in revisione",
  },
  {
    mark: "x",
    code: "SP.C.II.5quater.E",
    label: "Crediti verso altri, entro l'esercizio",
    amount: "22.150,00",
    origin: "itcc-ci:CreditiVersoAltriEsigibiliEntroEsercizioSuccessivo",
  },
  {
    mark: "x",
    code: "SP.C.II",
    label: "Crediti (attivo circolante)",
    amount: "1.298.300,00",
    origin: "itcc-ci:TotaleCrediti",
    total: true,
  },
  {
    mark: "x",
    code: "SP.C.IV.1",
    label: "Depositi bancari e postali",
    amount: "402.780,00",
    origin: "itcc-ci:DisponibilitaLiquideDepositiBancariPostali",
  },
];

const SUMMARY =
  "Schermata di revisione di Forge con dati di prova: il bilancio XBRL 2025 di FORGE-TEST Officine Rossi S.r.l., " +
  "64 voci verificate (62 estratte dalla fonte, 2 aggiunte in revisione, nessuna in anomalia), " +
  "la ripartizione delle imposte anticipate aggiunta con la motivazione e il pulsante per confermare lo snapshot.";

export function HeroFrame() {
  return (
    <div className="fx stage stage--fade-b" role="img" aria-label={SUMMARY}>
      <div className="fx-rail" aria-hidden="true">
        <div className="fx-brand">
          <span className="fx-mark">
            <Icon name="logo" size={14} />
          </span>
          <span>
            Forge <small>AI CFO</small>
          </span>
        </div>
        <div className="fx-group">Organizzazione</div>
        <div className="fx-link">
          <Icon name="building" size={14} />
          <span>Studio FORGE-TEST</span>
        </div>
        <div className="fx-group">Azienda</div>
        <div className="fx-link">
          <Icon name="companies" size={14} />
          <span>Officine Rossi</span>
        </div>
        <div className="fx-link fx-sub is-current">
          <Icon name="documents" size={14} />
          <span>Documenti</span>
        </div>
        <div className="fx-link fx-sub">
          <Icon name="analysis" size={14} />
          <span>Analisi</span>
        </div>
      </div>

      <div className="fx-main" aria-hidden="true">
        <div className="fx-bar">
          <span className="fx-search">
            <Icon name="search" size={14} />
            <span className="fx-search-label">Cerca o vai a…</span>
            <span className="fx-kbd">⌘K</span>
          </span>
        </div>

        <div className="fx-page">
          <div className="fx-crumbs">
            <span>Aziende</span>
            <span>FORGE-TEST Officine Rossi S.r.l.</span>
            <span className="is-here">Bilancio 2025</span>
          </div>
          <div className="fx-title">
            <span className="fx-h">Officine-Rossi_2025.xbrl</span>
            <span className="fx-badge is-warn">Da confermare</span>
          </div>

          <div className="fx-grid">
            <div className="fx-col">
              <div className="fx-panel">
                <div className="fx-panel-head">
                  <span>Stato della verifica</span>
                  <span className="fx-count">64 voci, esercizio 2025</span>
                </div>
                <div className="fx-panel-body">
                  <div className="fx-ticks">
                    {TICKS.map((t, i) => (
                      <i
                        key={i}
                        className={`${t.total ? "is-total" : ""}${t.added ? " is-added" : ""}`}
                        style={{ "--i": i } as React.CSSProperties}
                      />
                    ))}
                  </div>
                  <div className="fx-stats">
                    <span>
                      <b>62</b> estratte
                    </span>
                    <span>
                      <b>0</b> corrette
                    </span>
                    <span>
                      <b>2</b> aggiunte
                    </span>
                    <span>
                      <b>0</b> in anomalia
                    </span>
                  </div>
                </div>
              </div>

              <div className="fx-panel">
                <div className="fx-panel-head">
                  <span>Stato patrimoniale</span>
                  <span className="fx-legend">
                    <b className="m-x">✓</b> estratta <b className="m-a">+</b> aggiunta
                  </span>
                </div>
                <div className="fx-table">
                  <div className="fx-tr fx-th">
                    <span />
                    <span className="fx-c-code">Codice</span>
                    <span>Voce</span>
                    <span className="fx-num">Importo</span>
                    <span className="fx-c-origin">Origine</span>
                  </div>
                  {ROWS.map((r) => (
                    <div
                      key={r.code}
                      className={`fx-tr${r.mark === "a" ? " is-added" : ""}${r.total ? " is-total" : ""}`}
                    >
                      <span className={`fx-m m-${r.mark}`}>{r.mark === "a" ? "+" : "✓"}</span>
                      <span className="fx-c-code fx-mono">{r.code}</span>
                      <span className="fx-voce">{r.label}</span>
                      <span className="fx-num">{r.amount}</span>
                      <span className={`fx-c-origin${r.mark === "a" ? "" : " fx-mono"}`}>{r.origin}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="fx-aside">
              <div className="fx-panel">
                <div className="fx-panel-head">
                  <span>Pannello di revisione</span>
                </div>
                <div className="fx-panel-body">
                  <div className="fx-counts">
                    <span className="fx-badge">0 errori bloccanti</span>
                    <span className="fx-badge">0 avvisi</span>
                  </div>
                  <div className="fx-field">
                    <span className="fx-label">Codice della voce</span>
                    <span className="fx-input fx-mono">SP.C.II.5ter.O</span>
                  </div>
                  <div className="fx-field">
                    <span className="fx-label">Importo</span>
                    <span className="fx-input fx-amount">9.600,00</span>
                  </div>
                  <div className="fx-field">
                    <span className="fx-label">Motivazione</span>
                    <span className="fx-input">ripartizione dalla nota integrativa</span>
                  </div>
                  <span className="fx-button is-secondary">Registra correzione</span>
                </div>
                <div className="fx-panel-body fx-decide">
                  <span className="fx-hint">La conferma crea lo snapshot immutabile.</span>
                  <span className="fx-button">Conferma e crea lo snapshot</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

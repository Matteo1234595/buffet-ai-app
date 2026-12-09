import type { Metadata, Viewport } from "next";
import Link from "next/link";
import { Icon } from "./icons";
import { ACCESS_HREF, CHECKUP_HREF } from "./_site/contact";
import { HeroFrame } from "./_site/HeroFrame";
import { OriginExplorer } from "./_site/OriginExplorer";
import { ReportSheet } from "./_site/ReportSheet";
import { SiteHeader } from "./_site/SiteHeader";
import "./site.css";

/*
 * Public landing of Forge AI CFO (DESIGN.md §10, "Sito pubblico"). A server component: the only
 * client parts are the header menu and the origin explorer. Every figure on the page is either a
 * product fact (docs/PRODUCT_SPEC.md, FORGE_STATUS.md, docs/FORMULAS_fs-1.1.0.md) or synthetic
 * FORGE-TEST data inside a product picture. No customers, quotes, prices or certifications.
 */

const TITLE = "Forge AI CFO: analisi di bilancio verificabile per PMI e commercialisti";
const DESCRIPTION =
  "Carichi il bilancio XBRL depositato o il modello Excel: Forge lo controlla, tu correggi e confermi, il motore calcola 72 indicatori e mostra l'origine di ogni numero. In fase pilota.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  openGraph: {
    type: "website",
    locale: "it_IT",
    siteName: "Forge OS",
    title: TITLE,
    description: DESCRIPTION,
  },
  twitter: { card: "summary", title: TITLE, description: DESCRIPTION },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3f4f6" },
    { media: "(prefers-color-scheme: dark)", color: "#0b111c" },
  ],
};

/** The h1 rises word by word out of its own masks once on load (site.css, `.s-w`). */
function Rising({ text }: { text: string }) {
  const words = text.split(" ");
  return (
    <>
      {words.map((w, i) => (
        <span key={i}>
          <span className="s-w">
            <span style={{ "--i": i } as React.CSSProperties}>{w}</span>
          </span>
          {i < words.length - 1 ? " " : null}
        </span>
      ))}
    </>
  );
}

const FAMILIES = [
  { name: "Redditività", items: "ROE, ROI, ROS, margine EBITDA, margine netto" },
  { name: "Liquidità e circolante", items: "Indice corrente, DSO, DPO, ciclo di cassa" },
  { name: "Solidità e debito", items: "PFN/EBITDA, copertura degli interessi, DSCR" },
  { name: "Efficienza", items: "Rotazione del circolante, valore aggiunto sul costo del personale" },
  { name: "Flussi di cassa", items: "Rendiconto indiretto con quadratura della cassa" },
];

const METRICS = [
  { name: "ROE", id: "ROE", value: "12,7 %", ok: true },
  { name: "Margine EBITDA", id: "EBITDA_MARGIN", value: "11,4 %", ok: true },
  { name: "Margine netto", id: "NET_MARGIN", value: "6,1 %", ok: true },
  { name: "Indice di liquidità corrente", id: "CURRENT_RATIO", value: "1,42×", ok: true },
  { name: "PFN/EBITDA", id: "PFN_EBITDA", value: "1,85×", ok: true },
  { name: "Giorni medi di incasso", id: "DSO", value: "—", ok: false },
];

const COMPANIES = [
  { name: "FORGE-TEST Officine Rossi S.r.l.", state: "1 da confermare", tone: "warn" },
  { name: "FORGE-TEST Ceramiche Bianchi S.p.A.", state: "Confermato", tone: "ok" },
  { name: "FORGE-TEST Logistica Verdi S.r.l.", state: "Da correggere", tone: "danger" },
  { name: "FORGE-TEST Torrefazione Neri S.r.l.", state: "Confermato", tone: "ok" },
  { name: "FORGE-TEST Cantina Viola S.r.l.", state: "2 da confermare", tone: "warn" },
  { name: "FORGE-TEST Edilizia Grigi S.p.A.", state: "Confermato", tone: "ok" },
];

const AUDIT = [
  { time: "10:31", text: "Caricato Officine-Rossi_2025.xbrl" },
  { time: "10:31", text: "Estratte 62 voci, controlli V-01…V-09 eseguiti" },
  { time: "10:42", text: "Correzione registrata su SP.C.II.5ter.E" },
  { time: "10:43", text: "Correzione registrata su SP.C.II.5ter.O" },
  { time: "10:45", text: "Snapshot confermato, versione 1" },
  { time: "10:46", text: "Analisi eseguita con fs-1.1.0" },
];

const FAQ = [
  {
    q: "Quali bilanci legge Forge?",
    a: (
      <>
        Le istanze XBRL depositate al Registro Imprese con la tassonomia PCI{" "}
        <span className="s-nb">2018-11-04</span>, per bilanci ordinari, abbreviati e micro, e il
        modello Excel di Forge. Consolidati e PDF non sono ancora supportati.
      </>
    ),
  },
  {
    q: "I numeri li calcola un'intelligenza artificiale?",
    a: (
      <>
        No. Li calcola un motore deterministico con formule fissate per versione (
        <span className="s-nb">fs-1.1.0</span>): le stesse voci danno sempre lo stesso risultato.
      </>
    ),
  },
  {
    q: "Forge dice se un'azienda è a rischio?",
    a: "No. Descrive i fatti del bilancio: niente giudizi su insolvenza o merito di credito, niente consigli di investimento.",
  },
  {
    q: "Dove vengono conservati i dati?",
    a: "Nel pilota concordiamo con te come inviare i file. La piattaforma ospitata non è ancora aperta: l'informativa dirà dove risiedono i dati prima dell'apertura.",
  },
  {
    q: "Posso usare Forge oggi?",
    a: "Forge AI CFO è in fase pilota. Oggi offriamo il check-up e l'accesso anticipato su richiesta.",
  },
];

export default function Landing() {
  return (
    <div className="site" id="top">
      <a href="#contenuto" className="s-skip">
        Vai al contenuto
      </a>
      <SiteHeader />

      <main id="contenuto" className="s-main">
        {/* Hero: the review screen, entering once on load. */}
        <section className="s-hero" aria-labelledby="hero-h">
          <div className="s-wrap wrap s-hero-wrap">
            <div className="s-hero-text">
              <p className="s-notice s-up" style={{ "--d": "0ms" } as React.CSSProperties}>
                <span className="s-dot" aria-hidden="true" />
                Forge AI CFO è in fase pilota: accesso anticipato su richiesta.
              </p>
              <div className="s-hero-cols">
                <h1 id="hero-h">
                  <Rising text="Analisi di bilancio verificabile per PMI e commercialisti" />
                </h1>
                <div className="s-hero-side">
                  <p className="s-lead hero__lead s-up" style={{ "--d": "420ms" } as React.CSSProperties}>
                    Carichi il bilancio XBRL depositato o il modello Excel. Forge lo controlla, tu
                    correggi e confermi, il motore calcola 72 indicatori e mostra da dove viene ogni
                    numero.
                  </p>
                  <div className="s-actions">
                    <a
                      href={CHECKUP_HREF}
                      className="btn s-btn s-up"
                      style={{ "--d": "480ms" } as React.CSSProperties}
                    >
                      Richiedi un check-up
                    </a>
                    <Link
                      href="/login"
                      className="btn s-btn s-btn--ghost s-up"
                      style={{ "--d": "540ms" } as React.CSSProperties}
                    >
                      Accedi
                    </Link>
                  </div>
                </div>
              </div>
            </div>
            <div className="s-hero-stage frame">
              <HeroFrame />
            </div>
          </div>
        </section>

        {/* How it works: a real sequence, so the steps are numbered. */}
        <section className="s-sec" id="verifica" aria-labelledby="verifica-h">
          <div className="s-wrap wrap">
            <div className="s-head">
              <h2 id="verifica-h">Dal bilancio depositato allo snapshot confermato</h2>
              <p className="s-sub">
                Quattro passaggi, ognuno registrato nell&apos;audit con data e autore.
              </p>
            </div>
            <ol className="s-steps">
              <li className="s-step">
                <span className="s-step-n" aria-hidden="true">1</span>
                <h3>Carica il bilancio</h3>
                <p>XBRL del Registro Imprese, tassonomia PCI <span className="s-nb">2018-11-04</span>, o il modello Excel di Forge.</p>
                <div className="s-frag" role="img" aria-label="File XBRL caricato ed estratto: 64 voci, esercizio 2025 con il comparativo 2024">
                  <div className="s-file">
                    <Icon name="documents" size={18} />
                    <span className="s-file-name">Officine-Rossi_2025.xbrl</span>
                  </div>
                  <div className="s-file-meta">
                    <span className="s-tag s-tag--ok">Estratto</span>
                    <span>64 voci, schema ordinario</span>
                  </div>
                  <dl className="s-kv">
                    <div><dt>Esercizio</dt><dd>2025, con il comparativo 2024</dd></div>
                    <div><dt>Registro</dt><dd>Imprese, deposito XBRL</dd></div>
                  </dl>
                </div>
              </li>
              <li className="s-step">
                <span className="s-step-n" aria-hidden="true">2</span>
                <h3>Controlla le quadrature</h3>
                <p>Nove controlli del motore, da V-01 a V-09: totali, subtotali, utile, esercizi consecutivi.</p>
                <div className="s-frag" role="img" aria-label="Controlli superati: V-01, V-02, V-03, V-04, V-09">
                  <ul className="s-checks">
                    <li><b>V-01</b> Attivo uguale al passivo <span className="s-ok">✓</span></li>
                    <li><b>V-02</b> Subtotali uguali alla somma <span className="s-ok">✓</span></li>
                    <li><b>V-03</b> Utile uguale tra i prospetti <span className="s-ok">✓</span></li>
                    <li><b>V-04</b> Differenza A − B coerente <span className="s-ok">✓</span></li>
                    <li><b>V-09</b> Esercizi consecutivi <span className="s-ok">✓</span></li>
                  </ul>
                </div>
              </li>
              <li className="s-step">
                <span className="s-step-n" aria-hidden="true">3</span>
                <h3>Correggi con una motivazione</h3>
                <p>Il valore estratto resta: la correzione aggiunge l&apos;importo nuovo e il perché.</p>
                <div
                  className="s-frag"
                  role="img"
                  aria-label="Correzioni: voci SP.C.II.5ter.E di 18.400 euro e SP.C.II.5ter.O di 9.600 euro aggiunte, motivazione ripartizione dalla nota integrativa, autore FORGE-TEST-alice"
                >
                  <div className="s-corr">
                    <span className="s-corr-code">SP.C.II.5ter.E</span>
                    <span className="s-corr-amt">+ 18.400,00</span>
                  </div>
                  <div className="s-corr">
                    <span className="s-corr-code">SP.C.II.5ter.O</span>
                    <span className="s-corr-amt">+ 9.600,00</span>
                  </div>
                  <span className="s-corr-why">ripartizione dalla nota integrativa</span>
                  <span className="s-corr-by">FORGE-TEST-alice, 10:42</span>
                </div>
              </li>
              <li className="s-step">
                <span className="s-step-n" aria-hidden="true">4</span>
                <h3>Conferma lo snapshot</h3>
                <p>La conferma crea uno snapshot immutabile: le analisi partono solo da lì.</p>
                <div className="s-frag s-frag--seal" role="img" aria-label="Sigillo: snapshot confermato, versione 1">
                  <span className="s-seal">
                    <strong>Snapshot confermato</strong>
                    <span>versione 1, 09/12/2026</span>
                  </span>
                  <dl className="s-kv">
                    <div><dt>Voci</dt><dd>64, di cui 2 aggiunte</dd></div>
                    <div><dt>Analisi</dt><dd>fs-1.1.0, 71 su 72 indicatori</dd></div>
                  </dl>
                </div>
              </li>
            </ol>
          </div>
        </section>

        {/* The signature moment, on the rail navy: a number traced back to its source. */}
        <section className="s-sec s-band" id="origine" aria-labelledby="origine-h">
          <div className="s-wrap wrap s-origin">
            <OriginExplorer>
              <div className="s-head">
                <h2 id="origine-h">L&apos;origine di ogni numero, fino al file depositato</h2>
                <p className="s-sub">
                  Scegli un indicatore: Forge mostra la formula, gli input e, per ogni voce, il
                  concetto XBRL, la cella Excel o la correzione che l&apos;ha impostata.
                </p>
              </div>
            </OriginExplorer>
          </div>
        </section>

        <section className="s-sec" id="indicatori" aria-labelledby="indicatori-h">
          <div className="s-wrap wrap s-split">
            <div className="s-head">
              <h2 id="indicatori-h">72 indicatori da un motore deterministico</h2>
              <p className="s-sub">
                Stesse voci, stesso risultato. Se manca un dato l&apos;indicatore è non calcolabile, con
                il motivo.
              </p>
              <dl className="s-families">
                {FAMILIES.map((f) => (
                  <div key={f.name}>
                    <dt>{f.name}</dt>
                    <dd>{f.items}</dd>
                  </div>
                ))}
              </dl>
              <p className="s-soon">
                <span className="s-tag">In arrivo</span>
                Trend su più esercizi, confronti e scomposizioni: DuPont, ponte dell&apos;EBITDA, Shapley.
              </p>
            </div>
            <div
              className="s-panel s-metrics"
              role="img"
              aria-label="Pagina delle analisi con dati di prova: ROE 12,7 %, margine EBITDA 11,4 %, margine netto 6,1 %, indice di liquidità corrente 1,42, PFN/EBITDA 1,85; giorni medi di incasso non calcolabili perché manca l'aliquota IVA."
            >
              <div className="s-panel-head" aria-hidden="true">
                <span>Indicatori, esercizio 2025</span>
                <span className="s-muted">FORGE-TEST Officine Rossi</span>
              </div>
              <div className="s-mtable" aria-hidden="true">
                {METRICS.map((m) => (
                  <div key={m.id} className={`s-mrow${m.ok ? "" : " is-nc"}`}>
                    <span className="s-mname">
                      {m.name}
                      <span className="s-mid">{m.id}</span>
                    </span>
                    <span className="s-mval">{m.value}</span>
                    <span className={`s-tag ${m.ok ? "s-tag--ok" : "s-tag--warn"}`}>
                      {m.ok ? "Calcolato" : "Non calcolabile"}
                    </span>
                    {!m.ok && (
                      <span className="s-mwhy">Manca il parametro aliquota IVA (vat_rate).</span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="s-sec s-surface" id="studio" aria-labelledby="studio-h">
          <div className="s-wrap wrap s-studio">
            <div className="s-head">
              <h2 id="studio-h">Più aziende per studio, con i dati separati</h2>
              <p className="s-sub">
                Ogni organizzazione vede solo le proprie aziende. Il database applica la separazione su
                ogni tabella, non solo l&apos;interfaccia.
              </p>
            </div>
              <dl className="s-points">
                <div>
                  <dt>Coda di lavoro</dt>
                  <dd>Per ogni azienda, prima i documenti da correggere e da confermare.</dd>
                </div>
                <div>
                  <dt>Registro di audit</dt>
                  <dd>Correzioni, conferme e analisi in un registro concatenato per organizzazione.</dd>
                </div>
              </dl>
            <div
              className="s-stack"
              role="img"
              aria-label="Elenco di quattro aziende di prova dello studio con lo stato dei documenti, e il registro di audit con due correzioni, la conferma dello snapshot e l'analisi."
            >
              <div className="s-panel" aria-hidden="true">
                <div className="s-panel-head">
                  <span>Aziende</span>
                  <span className="s-muted">Studio FORGE-TEST</span>
                </div>
                <ul className="s-list">
                  {COMPANIES.map((c) => (
                    <li key={c.name}>
                      <span className="s-co">
                        <Icon name="companies" size={16} />
                        {c.name}
                      </span>
                      <span className={`s-tag s-tag--${c.tone}`}>{c.state}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="s-panel" aria-hidden="true">
                <div className="s-panel-head">
                  <span>Registro di audit</span>
                  <span className="s-muted">Officine Rossi, oggi</span>
                </div>
                <ul className="s-list s-audit">
                  {AUDIT.map((a) => (
                    <li key={a.time + a.text}>
                      <span className="s-time">{a.time}</span>
                      <span>{a.text}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        <section className="s-sec" id="checkup" aria-labelledby="checkup-h">
          <div className="s-wrap wrap s-split">
            <div className="s-head">
              <h2 id="checkup-h">Check-up finanziario da un bilancio depositato</h2>
              <p className="s-sub">
                Nel pilota prepariamo con Forge il report stampabile sull&apos;ultimo bilancio della tua
                azienda o di un cliente dello studio.
              </p>
              <dl className="s-offer">
                <div>
                  <dt>Ci invii</dt>
                  <dd>Il file XBRL depositato, che contiene anche l&apos;esercizio precedente, o il modello Excel compilato.</dd>
                </div>
                <div>
                  <dt>Ricevi</dt>
                  <dd>Indicatori per famiglia, esito dei controlli, correzioni motivate e origine di ogni numero.</dd>
                </div>
                <div>
                  <dt>Non contiene</dt>
                  <dd>Giudizi su insolvenza o merito di credito, né consigli di investimento.</dd>
                </div>
              </dl>
              <p className="s-price">
                <strong>Prezzo su richiesta.</strong>
              </p>
              <div className="s-actions">
                <a href={CHECKUP_HREF} className="btn s-btn">
                  Richiedi un check-up
                </a>
              </div>
            </div>
            <ReportSheet />
          </div>
        </section>

        <section className="s-sec" id="domande" aria-labelledby="domande-h">
          <div className="s-wrap wrap">
            <div className="s-head">
              <h2 id="domande-h">Domande sul pilota e sui dati</h2>
            </div>
            <dl className="s-faq">
              {FAQ.map((f) => (
                <div key={f.q}>
                  <dt>{f.q}</dt>
                  <dd>{f.a}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>
      </main>

      <footer className="s-closing closing" id="contact" aria-labelledby="close-h">
        <div className="s-wrap wrap s-closing-wrap">
          <div className="s-close">
            <div>
              <h2 id="close-h">Un check-up sul tuo ultimo bilancio</h2>
              <p className="s-sub">Scrivici il nome dell&apos;azienda e l&apos;esercizio che vuoi analizzare.</p>
            </div>
            <a href={CHECKUP_HREF} className="btn s-btn">
              Richiedi un check-up
            </a>
          </div>
          <div className="s-foot">
            <div className="s-foot-brand">
              <span className="s-brand">
                <span className="s-brand-mark">
                  <Icon name="logo" size={18} />
                </span>
                <span>
                  Forge <small>AI CFO</small>
                </span>
              </span>
              <p>Il primo modulo di Forge OS, in fase pilota.</p>
            </div>
            <nav className="s-foot-cols" aria-label="Collegamenti a piè di pagina">
              <div>
                <p className="s-foot-h">Prodotto</p>
                <a href="#verifica" className="s-footlink">Come funziona</a>
                <a href="#origine" className="s-footlink">Origine dei numeri</a>
                <a href="#indicatori" className="s-footlink">Indicatori</a>
                <a href="#domande" className="s-footlink">Domande</a>
              </div>
              <div>
                <p className="s-foot-h">Accesso</p>
                <Link href="/login" className="s-footlink">Accedi</Link>
                <a href={ACCESS_HREF} className="s-footlink">Chiedi l&apos;accesso anticipato</a>
              </div>
              <div>
                <p className="s-foot-h">Informazioni</p>
                <Link href="/privacy" className="s-footlink">Privacy</Link>
              </div>
            </nav>
            <p className="s-legal">
              © 2026 Forge OS. Le schermate mostrano aziende e importi di prova (FORGE-TEST).
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}

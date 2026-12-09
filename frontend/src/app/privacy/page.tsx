import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "../icons";
import { CONTACT_EMAIL } from "../_site/contact";
import "../site.css";

/* Placeholder until the founder publishes the full notice (DESIGN.md §10). It states only what
   is true of this public page today; nothing about hosting, data location or certifications. */

export const metadata: Metadata = {
  title: "Privacy – Forge AI CFO",
  description: "Informativa privacy di Forge AI CFO: stato attuale durante la fase pilota.",
  robots: { index: false },
};

export default function PrivacyPage() {
  return (
    <div className="site">
      <a href="#contenuto" className="s-skip">
        Vai al contenuto
      </a>
      <header className="s-nav nav">
        <div className="s-wrap wrap s-nav-row">
          <Link href="/" className="s-brand nav__logo" aria-label="Forge AI CFO, pagina iniziale">
            <span className="s-brand-mark">
              <Icon name="logo" size={18} />
            </span>
            <span>
              Forge <small>AI CFO</small>
            </span>
          </Link>
          <div className="s-nav-actions nav__actions">
            <Link href="/login" className="s-navlink s-login">
              Accedi
            </Link>
          </div>
        </div>
      </header>
      <main id="contenuto" className="s-main s-doc">
        <div className="s-wrap wrap">
          <article className="s-doc-body">
            <h1>Privacy</h1>
            <p className="s-sub">
              Forge AI CFO è in fase pilota e l&apos;informativa completa non è ancora pubblicata.
              Sarà disponibile qui prima dell&apos;apertura del servizio.
            </p>
            <h2>Questa pagina pubblica</h2>
            <p>
              Il sito pubblico non usa cookie di profilazione né strumenti di analisi del traffico, e
              non carica font, immagini o script da servizi esterni.
            </p>
            <h2>Check-up e accesso anticipato</h2>
            <p>
              Se ci scrivi per un check-up, concordiamo con te come inviare i file del bilancio. Per
              domande sul trattamento dei dati{" "}
              <a className="s-link" href={`mailto:${CONTACT_EMAIL}`}>
                scrivici per email
              </a>
              .
            </p>
            <p>
              <Link href="/" className="s-link">
                Torna alla pagina iniziale
              </Link>
            </p>
          </article>
        </div>
      </main>
    </div>
  );
}

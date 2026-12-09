"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { Icon } from "../icons";
import { CHECKUP_HREF } from "./contact";

const LINKS = [
  { href: "#verifica", label: "Come funziona" },
  { href: "#origine", label: "Origine dei numeri" },
  { href: "#indicatori", label: "Indicatori" },
  { href: "#checkup", label: "Check-up" },
  { href: "#domande", label: "Domande" },
];

/** Fixed, opaque bar. Under 1100 px the section links move into a native <details> menu. */
export function SiteHeader() {
  const menu = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const el = menu.current;
      if (event.key === "Escape" && el?.open) {
        el.open = false;
        el.querySelector("summary")?.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const close = () => {
    if (menu.current) menu.current.open = false;
  };

  return (
    <header className="s-nav nav">
      <div className="s-wrap wrap s-nav-row">
        <a href="#top" className="s-brand nav__logo" aria-label="Forge AI CFO, inizio pagina">
          <span className="s-brand-mark">
            <Icon name="logo" size={18} />
          </span>
          <span>
            Forge <small>AI CFO</small>
          </span>
        </a>
        <nav className="s-nav-links" aria-label="Sezioni della pagina">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className="s-navlink">
              {l.label}
            </a>
          ))}
        </nav>
        <div className="s-nav-actions nav__actions">
          <Link href="/login" className="s-navlink s-login">
            Accedi
          </Link>
          <a href={CHECKUP_HREF} className="btn s-btn s-btn--sm s-nav-cta">
            Richiedi un check-up
          </a>
          <details className="s-menu" ref={menu}>
            <summary className="s-menu-btn" aria-label="Menu delle sezioni">
              <Icon name="menu" size={20} />
            </summary>
            <div className="s-menu-panel">
              <nav aria-label="Sezioni della pagina, menu">
                {LINKS.map((l) => (
                  <a key={l.href} href={l.href} className="s-menu-link" onClick={close}>
                    {l.label}
                  </a>
                ))}
              </nav>
              <a href={CHECKUP_HREF} className="btn s-btn s-menu-cta" onClick={close}>
                Richiedi un check-up
              </a>
            </div>
          </details>
        </div>
      </div>
    </header>
  );
}

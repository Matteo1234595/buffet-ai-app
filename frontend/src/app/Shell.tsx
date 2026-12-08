"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { logout } from "@/lib/auth";
import { authMode } from "@/lib/config";
import { Icon, type IconName } from "./icons";
import { CommandPalette, type PaletteItem } from "./palette";

/** Where the page sits: drives the rail's contextual links (DESIGN.md §4). */
export interface ShellContext {
  tenantId?: string;
  entity?: { id: string; name: string };
  /** The rail link to mark as current when the page itself has no link (a document). */
  current?: string;
}

type Theme = "light" | "dark";
const THEME_KEY = "forge-theme";

function effectiveTheme(): Theme {
  const explicit = document.documentElement.dataset.theme;
  if (explicit === "light" || explicit === "dark") return explicit;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function Shell({ children, nav }: { children: React.ReactNode; nav?: ShellContext }) {
  const router = useRouter();
  const pathname = usePathname();
  const [navOpen, setNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [theme, setTheme] = useState<Theme | null>(null); // known after mount
  const [mac, setMac] = useState(true);
  const [narrow, setNarrow] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const rail = useRef<HTMLElement>(null);

  // The theme choice is a display preference only (no personal data), kept in the browser;
  // the inline script in the layout applies it before the first paint.
  useEffect(() => {
    setTheme(effectiveTheme());
    setMac(/Mac|iPhone|iPad/.test(navigator.platform));
    const query = window.matchMedia("(max-width: 1023px)");
    const update = () => setNarrow(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  // Focus goes back to the menu button once the page is no longer inert (after commit).
  const refocusMenu = useRef(false);
  function closeNav() {
    refocusMenu.current = true;
    setNavOpen(false);
  }
  useEffect(() => {
    if (!navOpen && refocusMenu.current) {
      refocusMenu.current = false;
      menuButton.current?.focus();
    }
  }, [navOpen]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        // Never stack the palette over another modal (the origin sheet).
        if (document.querySelector("dialog[open]")) return;
        event.preventDefault();
        setPaletteOpen((open) => !open);
      } else if (event.key === "Escape" && navOpen) {
        closeNav();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navOpen]);

  useEffect(() => setNavOpen(false), [pathname]);

  // Drawer open on a narrow screen: focus moves into it, the page behind is inert.
  useEffect(() => {
    if (navOpen && narrow) rail.current?.querySelector<HTMLElement>(".rail-link")?.focus();
  }, [navOpen, narrow]);

  const links = useMemo(() => {
    const out: { group: string; href: string; label: string; icon: IconName; sub?: boolean }[] = [
      { group: "Spazio di lavoro", href: "/tenants", label: "Organizzazioni", icon: "building" },
    ];
    if (nav?.tenantId) {
      out.push({
        group: "Spazio di lavoro",
        href: `/t/${nav.tenantId}/entities`,
        label: "Aziende",
        icon: "companies",
      });
      if (nav.entity) {
        const base = `/t/${nav.tenantId}/entities/${nav.entity.id}`;
        out.push(
          { group: nav.entity.name, href: base, label: "Documenti", icon: "documents" },
          { group: nav.entity.name, href: `${base}/analysis`, label: "Analisi", icon: "analysis" },
        );
      }
    }
    return out;
  }, [nav?.tenantId, nav?.entity]);

  const navItems: PaletteItem[] = useMemo(
    () =>
      links.map((l) => ({
        id: `nav:${l.href}`,
        group: "Vai a",
        label: l.group === "Spazio di lavoro" ? l.label : `${l.label} di ${l.group}`,
        icon: l.icon,
        href: l.href,
      })),
    [links],
  );

  function toggleTheme() {
    const next: Theme = (theme ?? effectiveTheme()) === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    window.localStorage.setItem(THEME_KEY, next);
    setTheme(next);
  }

  const groups = [...new Set(links.map((l) => l.group))];
  const isCurrent = (href: string) => pathname === href || nav?.current === href;

  return (
    <div className={navOpen ? "app nav-open" : "app"}>
      <aside
        className="rail"
        aria-label="Navigazione principale"
        id="rail"
        ref={rail}
        inert={paletteOpen || undefined}
      >
        <Link href="/tenants" className="brand">
          <span className="brand-mark">
            <Icon name="logo" />
          </span>
          <span>
            Forge <small>AI CFO</small>
          </span>
        </Link>
        <nav className="rail-nav" aria-label="Sezioni">
          {groups.map((g) => (
            <div className="rail-group" key={g}>
              <div className="rail-label">{g}</div>
              {links
                .filter((l) => l.group === g)
                .map((l) => (
                  <Link
                    key={l.href}
                    href={l.href}
                    onClick={() => setNavOpen(false)}
                    className="rail-link"
                    aria-current={isCurrent(l.href) ? "page" : undefined}
                  >
                    <Icon name={l.icon} />
                    <span>{l.label}</span>
                  </Link>
                ))}
            </div>
          ))}
        </nav>
        <div className="rail-foot">
          <button type="button" onClick={toggleTheme}>
            <Icon name={theme === "dark" ? "sun" : "moon"} />
            {theme === null ? "Tema" : theme === "dark" ? "Tema chiaro" : "Tema scuro"}
          </button>
          <button
            type="button"
            className="logout"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
          >
            <Icon name="logout" />
            Esci
          </button>
        </div>
      </aside>
      <div className="scrim" onClick={closeNav} aria-hidden="true" />

      <div className="content" inert={paletteOpen || (navOpen && narrow) || undefined}>
        <header className="cmdbar">
          <button
            type="button"
            ref={menuButton}
            className="ghost icon-only menu-button"
            aria-label="Apri il menu"
            aria-expanded={navOpen}
            aria-controls="rail"
            onClick={() => setNavOpen((o) => !o)}
          >
            <Icon name="menu" />
          </button>
          <button
            type="button"
            className="cmd-trigger"
            aria-label={`Cerca o vai a (${mac ? "Cmd" : "Ctrl"}+K)`}
            aria-keyshortcuts="Meta+K Control+K"
            aria-haspopup="dialog"
            onClick={() => setPaletteOpen(true)}
          >
            <Icon name="search" />
            <span className="label">Cerca o vai a…</span>
            <span className="kbd" aria-hidden="true">
              {mac ? "⌘K" : "Ctrl K"}
            </span>
          </button>
          {authMode() === "dev" && (
            <span
              className="badge env"
              role="note"
              title="Accesso con token di sviluppo, solo dati sintetici (FORGE-TEST-)."
            >
              <span className="env-long">Sviluppo locale, dati sintetici</span>
              <span className="env-short">Sviluppo</span>
            </span>
          )}
        </header>
        <main>{children}</main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        navItems={navItems}
      />
    </div>
  );
}

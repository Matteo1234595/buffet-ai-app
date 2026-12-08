"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Icon, type IconName } from "./icons";

/** Command palette (DESIGN.md §5): navigation and page actions, keyboard first. */

export interface PaletteItem {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon?: IconName;
  href?: string;
  run?: () => void;
}

// Pages render the Shell, so their hooks run outside any provider the Shell could offer:
// page items live in a tiny module store instead.
let pageItems: PaletteItem[] = [];
const listeners = new Set<() => void>();
function setPageItems(items: PaletteItem[]): void {
  pageItems = items;
  for (const l of listeners) l();
}
function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}
const EMPTY: PaletteItem[] = [];
const LIMIT = 60;

/** Offers the current page's actions in the palette while the page is mounted. */
export function usePaletteItems(items: PaletteItem[]): void {
  useEffect(() => {
    setPageItems(items);
    return () => setPageItems(EMPTY);
  }, [items]);
}

export function CommandPalette({
  open,
  onClose,
  navItems,
}: {
  open: boolean;
  onClose: () => void;
  navItems: PaletteItem[];
}) {
  const router = useRouter();
  const page = useSyncExternalStore(subscribe, () => pageItems, () => EMPTY);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const returnTo = useRef<HTMLElement | null>(null);
  const listId = useId();

  const [results, total] = useMemo(() => {
    const q = query.trim().toLowerCase();
    const all = [...page, ...navItems];
    const hits = q
      ? all.filter((i) => `${i.label} ${i.hint ?? ""}`.toLowerCase().includes(q))
      : all;
    return [hits.slice(0, LIMIT), hits.length] as const;
  }, [query, page, navItems]);

  useEffect(() => {
    if (!open) return;
    returnTo.current = document.activeElement as HTMLElement | null;
    setQuery("");
    setActive(0);
    input.current?.focus();
    return () => returnTo.current?.focus();
  }, [open]);

  useEffect(() => {
    document.getElementById(`${listId}-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [active, listId]);

  if (!open) return null;

  function choose(item: PaletteItem | undefined) {
    if (!item) return;
    onClose();
    if (item.run) item.run();
    else if (item.href) router.push(item.href);
  }

  function onKey(event: React.KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((a) => Math.min(a + 1, results.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(results[active]);
    } else if (event.key === "Tab") {
      event.preventDefault(); // the input is the only stop inside the dialog
    }
  }

  let lastGroup = "";
  return (
    <>
      <div className="overlay" onClick={onClose} aria-hidden="true" />
      <div
        className="palette"
        role="dialog"
        aria-modal="true"
        aria-label="Cerca o vai a"
        // Clicks inside never take focus away from the input (keyboard control stays).
        onMouseDown={(event) => {
          if (event.target !== input.current) event.preventDefault();
        }}
      >
        <div className="palette-input">
          <Icon name="search" />
          <input
            ref={input}
            role="combobox"
            aria-expanded={results.length > 0}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={results.length ? `${listId}-${active}` : undefined}
            aria-label="Cerca una pagina, una voce o un indicatore"
            placeholder="Cerca una pagina, una voce o un indicatore…"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            onKeyDown={onKey}
          />
          <span className="kbd">Esc</span>
        </div>
        <p className="visually-hidden" role="status">
          {total === 0
            ? "Nessun risultato"
            : total > LIMIT
              ? `Primi ${LIMIT} di ${total} risultati, continua a scrivere per filtrare`
              : `${total} ${total === 1 ? "risultato" : "risultati"}`}
        </p>
        {results.length === 0 ? (
          <p className="palette-empty">Nessun risultato per “{query}”.</p>
        ) : (
          <ul className="palette-list" id={listId} role="listbox" aria-label="Risultati">
            {results.map((item, n) => {
              const header = item.group !== lastGroup;
              lastGroup = item.group;
              return (
                <li key={item.id} role="presentation">
                  {header && (
                    <div className="palette-group" role="presentation">
                      {item.group}
                    </div>
                  )}
                  <div
                    id={`${listId}-${n}`}
                    role="option"
                    aria-selected={n === active}
                    className="palette-item"
                    onMouseMove={() => setActive(n)}
                    onClick={() => choose(item)}
                  >
                    <Icon name={item.icon ?? "arrow"} />
                    <span>{item.label}</span>
                    {item.hint && <span className="hint mono">{item.hint}</span>}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </>
  );
}

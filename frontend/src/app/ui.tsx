"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { type DocumentStatus, STATUS_LABELS } from "@/lib/api";

/** Shared building blocks of the design system (DESIGN.md §4–§5). */

export type Crumb = { label: string; href?: string };

export function PageHeader({
  crumbs,
  title,
  badge,
  actions,
  lede,
  meta,
}: {
  crumbs?: Crumb[];
  title: ReactNode;
  badge?: ReactNode;
  actions?: ReactNode;
  lede?: ReactNode;
  meta?: { label: string; value: ReactNode }[];
}) {
  return (
    <header className="page-header">
      {/* React 19 hoists it to <head>: each page has its own title (WCAG 2.4.2). */}
      {typeof title === "string" && <title>{`${title} – Forge OS`}</title>}
      {crumbs && crumbs.length > 0 && (
        <nav aria-label="Percorso">
          <ol className="breadcrumb">
            {crumbs.map((c, n) => (
              <li key={`${c.label}-${n}`}>
                {c.href ? (
                  <Link href={c.href}>{c.label}</Link>
                ) : (
                  <span aria-current="page">{c.label}</span>
                )}
              </li>
            ))}
          </ol>
        </nav>
      )}
      <div className="title-row">
        <div className="title">
          <h1>{title}</h1>
          {badge}
        </div>
        {actions && <div className="actions">{actions}</div>}
      </div>
      {lede && <p className="lede">{lede}</p>}
      {meta && meta.length > 0 && (
        <dl className="meta">
          {meta.map((m) => (
            <div key={m.label}>
              <dt>{m.label}</dt>
              <dd>{m.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </header>
  );
}

export function Panel({
  title,
  count,
  actions,
  id,
  children,
}: {
  title: string;
  count?: ReactNode;
  actions?: ReactNode;
  id?: string;
  children: ReactNode;
}) {
  const headingId = id ? `${id}-title` : undefined;
  return (
    <section className="panel" id={id} aria-labelledby={headingId}>
      <div className="panel-head">
        <h2 id={headingId}>
          {title}
          {count !== undefined && <span className="count">{count}</span>}
        </h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function StatusBadge({ status }: { status: DocumentStatus }) {
  return <span className={`badge status-${status}`}>{STATUS_LABELS[status]}</span>;
}

/** The seal of a confirmed snapshot: the one emphatic element of the app (DESIGN.md §2). */
export function Seal({
  snapshotId,
  version,
  confirmedAt,
  small = false,
  stamp = false,
}: {
  snapshotId: string;
  version?: number;
  confirmedAt?: string;
  small?: boolean;
  /** Just confirmed: the seal lands like a stamp (DESIGN.md §6). */
  stamp?: boolean;
}) {
  const when = confirmedAt
    ? new Date(confirmedAt).toLocaleDateString("it-IT", { dateStyle: "medium" })
    : null;
  if (small) {
    return (
      <span className="seal small" title={`Snapshot ${snapshotId}`}>
        <strong>Confermato{version !== undefined ? ` v${version}` : ""}</strong>
      </span>
    );
  }
  return (
    <div className={stamp ? "seal stamp" : "seal"} role="note" aria-label="Prospetto confermato">
      <strong>Prospetto confermato</strong>
      {version !== undefined && <span>Versione {version}</span>}
      <span>
        Snapshot <code>{snapshotId.slice(0, 8)}</code>
        {when ? `, ${when}` : ""}
      </span>
    </div>
  );
}

export function Skeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="skeleton" role="status" aria-busy="true" aria-label="Caricamento">
      {Array.from({ length: rows }, (_, n) => (
        <span key={n} />
      ))}
    </div>
  );
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" });
}

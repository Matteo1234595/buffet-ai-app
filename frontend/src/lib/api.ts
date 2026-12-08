"use client";

import { getAccessToken } from "./auth";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** The problem's machine-readable `code`, when the API gives one. */
    readonly code?: string,
  ) {
    super(message);
  }
}

export interface Membership {
  tenant_id: string;
  tenant_name: string;
  role: string;
}

export interface Me {
  user_id: string;
  memberships: Membership[];
}

export interface Entity {
  id: string;
  legal_name: string;
  tax_code: string | null;
  legal_form: string | null;
  ateco_code: string | null;
  fiscal_year_end: string;
  access_level: "read" | "write";
}

export interface EntityPage {
  items: Entity[];
  next_cursor: string | null;
}

export type DocumentStatus =
  | "uploaded"
  | "extracting"
  | "needs_review"
  | "needs_confirmation"
  | "confirmed"
  | "rejected";

export interface SourceDocument {
  id: string;
  entity_id: string;
  kind: "excel_template" | "xbrl";
  original_name: string;
  sha256: string;
  size_bytes: number;
  status: DocumentStatus;
  malware_scan_status: string;
  uploaded_by: string;
  uploaded_at: string;
  updated_at: string;
}

export interface ValidationItem {
  code: string;
  severity: "error" | "warning" | "info" | string;
  statement: string;
  message: string;
  refs: string[];
}

export interface ExtractionIssue {
  code: string;
  severity: string;
  location: string;
}

export interface Extraction {
  id: string;
  method: string;
  parser_version: string;
  outcome: "succeeded" | "failed";
  error_code: string | null;
  issues: ExtractionIssue[];
  validation: ValidationItem[];
  period_start: string | null;
  period_end: string | null;
  schema: string | null;
  complete: boolean | null;
}

export interface ReviewLine {
  column: "current" | "comparative";
  code: string;
  label: string;
  value: string;
  extracted_value: string | null;
  corrected: boolean;
  correction_id: string | null;
  source_ref: Record<string, string> | null;
  total: boolean; // a total of the chart: shown with a double rule
}

export interface Correction {
  id: string;
  column: "current" | "comparative";
  code: string;
  value: string | null;
  reason: string;
  created_by: string;
  created_at: string;
}

export interface Review {
  lines: ReviewLine[];
  removed: string[];
  corrections: Correction[];
  validation: ValidationItem[];
  blocking: boolean;
  token: string;
}

export interface DocumentDetail extends SourceDocument {
  extraction: Extraction | null;
  review: Review | null;
  snapshot_id: string | null;
}

export interface Snapshot {
  id: string;
  entity_id: string;
  period_start: string;
  period_end: string;
  version: number;
  schema: string;
  complete: boolean;
  source_kind: string;
  content_hash: string;
  confirmed_by: string;
  confirmed_at: string;
}

export interface SnapshotDetail extends Snapshot {
  values: Record<string, string>;
  comparative: Record<string, string> | null;
  /** "<column>:<code>" → where the confirmed value came from (cell, concept or correction). */
  sources: Record<string, Record<string, string>>;
}

export interface MetricInput {
  ref: string;
  period: string;
  value: string | null;
}

export interface MetricResult {
  metric_id: string;
  name: string;
  formula: string;
  status: "ok" | "not_computable" | string;
  value: string | null;
  unit: "eur" | "ratio" | "multiple" | "days" | "months" | string;
  variants: Record<string, string>;
  reasons: { code: string; message: string }[];
  inputs: MetricInput[];
}

export interface AnalysisSummary {
  id: string;
  entity_id: string;
  current_snapshot_id: string;
  prior_snapshot_id: string | null;
  formula_set: string;
  formula_set_digest: string;
  engine_sources_sha256: string;
  parameters_hash: string;
  blocked: boolean;
  created_by: string;
  created_at: string;
}

export interface Analysis extends AnalysisSummary {
  parameters: Record<string, unknown>;
  validation: ValidationItem[];
  results: MetricResult[];
}

export interface CorrectionInput {
  column: "current" | "comparative";
  code: string;
  value: string | null;
  reason: string;
}

const XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

/** The upload content type for a file name, or null if the format is not accepted. */
export function uploadType(name: string): string | null {
  const lower = name.toLowerCase();
  if (lower.endsWith(".xlsx")) return XLSX_TYPE;
  if (lower.endsWith(".xbrl") || lower.endsWith(".xml")) return "application/xml";
  return null;
}

const FALLBACK: Record<number, string> = {
  400: "Richiesta non valida.",
  401: "Sessione scaduta o token non valido: effettua di nuovo l'accesso.",
  403: "Operazione non consentita per il tuo ruolo.",
  404: "Risorsa non trovata.",
  409: "Operazione non consentita nello stato attuale del documento.",
  413: "Il file supera il limite di 20 MB.",
  422: "Alcuni campi non sono validi.",
  429: "Troppi documenti in attesa di elaborazione: riprova più tardi.",
  500: "Errore interno del servizio.",
};

async function send(
  method: string,
  path: string,
  options: { tenant?: string; body?: unknown; file?: File; contentType?: string } = {},
): Promise<Response> {
  const token = await getAccessToken();
  if (!token) throw new ApiError(401, FALLBACK[401] ?? "Non autenticato");
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  if (options.tenant) headers["X-Forge-Tenant"] = options.tenant;
  let body: BodyInit | undefined;
  if (options.file && options.contentType) {
    // Raw body, display name in a header (percent-encoded UTF-8): no multipart.
    headers["Content-Type"] = options.contentType;
    headers["X-Forge-Filename"] = encodeURIComponent(options.file.name);
    body = options.file;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  const resp = await fetch(`/api/v1${path}`, { method, headers, body, cache: "no-store" });
  if (!resp.ok) {
    let detail: string | undefined;
    let code: string | undefined;
    try {
      const problem = (await resp.json()) as { detail?: unknown; code?: unknown };
      if (typeof problem.detail === "string") detail = problem.detail;
      if (typeof problem.code === "string") code = problem.code;
    } catch {
      // Non-JSON error body: fall back to a generic message.
    }
    throw new ApiError(resp.status, detail ?? FALLBACK[resp.status] ?? "Errore imprevisto.", code);
  }
  return resp;
}

async function request<T>(
  method: string,
  path: string,
  options: { tenant?: string; body?: unknown; file?: File; contentType?: string } = {},
): Promise<T> {
  const resp = await send(method, path, options);
  return resp.status === 204 ? (undefined as T) : ((await resp.json()) as T);
}

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A resource id as a path segment: only UUIDs, encoded (review M3.4 F-08). */
function seg(id: string): string {
  if (!UUID_PATTERN.test(id)) throw new ApiError(404, FALLBACK[404] ?? "Risorsa non trovata.");
  return encodeURIComponent(id);
}

export const api = {
  me: () => request<Me>("GET", "/me"),
  createTenant: (name: string) =>
    request<{ id: string; name: string }>("POST", "/tenants", { body: { name } }),
  listEntities: (tenant: string, cursor?: string) =>
    request<EntityPage>(
      "GET",
      `/entities?limit=50${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
      { tenant },
    ),
  createEntity: (tenant: string, body: Record<string, string>) =>
    request<Entity>("POST", "/entities", { tenant, body }),
  getEntity: (tenant: string, entity: string) =>
    request<Entity>("GET", `/entities/${seg(entity)}`, { tenant }),
  listDocuments: (tenant: string, entity: string) =>
    request<SourceDocument[]>("GET", `/entities/${seg(entity)}/documents?limit=100`, { tenant }),
  uploadDocument: (tenant: string, entity: string, file: File, contentType: string) =>
    request<SourceDocument>("POST", `/entities/${seg(entity)}/documents`, {
      tenant,
      file,
      contentType,
    }),
  getDocument: (tenant: string, document: string) =>
    request<DocumentDetail>("GET", `/documents/${seg(document)}`, { tenant }),
  correct: (tenant: string, document: string, body: CorrectionInput) =>
    request<DocumentDetail>("POST", `/documents/${seg(document)}/corrections`, { tenant, body }),
  /** Confirms the review the user saw: the token of that review (review M3.4 F-01). */
  confirm: (tenant: string, document: string, reviewToken: string) =>
    request<{ document: SourceDocument; snapshot: Snapshot }>(
      "POST",
      `/documents/${seg(document)}/confirm`,
      { tenant, body: { review_token: reviewToken } },
    ),
  reject: (tenant: string, document: string, reason: string) =>
    request<SourceDocument>("POST", `/documents/${seg(document)}/reject`, {
      tenant,
      body: { reason },
    }),
  listSnapshots: (tenant: string, entity: string) =>
    request<Snapshot[]>("GET", `/entities/${seg(entity)}/snapshots`, { tenant }),
  getSnapshot: (tenant: string, snapshot: string) =>
    request<SnapshotDetail>("GET", `/snapshots/${seg(snapshot)}`, { tenant }),
  listAnalyses: (tenant: string, entity: string) =>
    request<AnalysisSummary[]>("GET", `/entities/${seg(entity)}/analyses?limit=20`, { tenant }),
  getAnalysis: (tenant: string, analysis: string) =>
    request<Analysis>("GET", `/analyses/${seg(analysis)}`, { tenant }),
  createAnalysis: (tenant: string, entity: string, current: string, prior: string | null) =>
    request<Analysis>("POST", `/entities/${seg(entity)}/analyses`, {
      tenant,
      body: { current_snapshot_id: current, prior_snapshot_id: prior },
    }),
  excelTemplate: async (tenant: string): Promise<Blob> =>
    (await send("GET", "/documents/excel-template", { tenant })).blob(),
};

export const STATUS_LABELS: Record<DocumentStatus, string> = {
  uploaded: "Caricato",
  extracting: "In elaborazione",
  needs_review: "Da correggere",
  needs_confirmation: "Da confermare",
  confirmed: "Confermato",
  rejected: "Rifiutato",
};

export const KIND_LABELS: Record<SourceDocument["kind"], string> = {
  excel_template: "Excel Forge",
  xbrl: "XBRL",
};

/** Amounts as Italian text (thousands with dots, comma for decimals), from exact strings. */
export function formatAmount(value: string | null): string {
  if (value === null) return "—";
  const negative = value.startsWith("-");
  const [int = "0", dec = "00"] = (negative ? value.slice(1) : value).split(".");
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${negative ? "−" : ""}${grouped},${dec.padEnd(2, "0")}`;
}

export const ROLE_LABELS: Record<string, string> = {
  owner: "Owner",
  admin: "Admin",
  analyst: "Analyst",
  viewer: "Viewer",
  external_auditor: "Revisore esterno",
};

/** Round an exact decimal string for display, half away from zero, without floating point.
 * Display only: every value comes from the engine (CLAUDE.md §2.3). */
export function roundDecimal(value: string, digits: number): string {
  const negative = value.startsWith("-");
  const [int = "0", frac = ""] = (negative ? value.slice(1) : value).split(".");
  if (frac.length <= digits) {
    const out = digits ? `${int}.${frac.padEnd(digits, "0")}` : int;
    return negative ? `-${out}` : out;
  }
  let scaled = BigInt(`${int}${frac.slice(0, digits)}`);
  if ((frac[digits] ?? "0") >= "5") scaled += 1n;
  const text = scaled.toString().padStart(digits + 1, "0");
  const out = digits ? `${text.slice(0, -digits)}.${text.slice(-digits)}` : text;
  const isZero = /^[0.]+$/.test(out);
  return negative && !isZero ? `-${out}` : out;
}

/** Move the decimal point right (a ratio shown as a percentage), on the string. */
export function shiftDecimal(value: string, places: number): string {
  const negative = value.startsWith("-");
  const [int = "0", frac = ""] = (negative ? value.slice(1) : value).split(".");
  const padded = frac.padEnd(places, "0");
  const whole = `${int}${padded.slice(0, places)}`.replace(/^0+(?=\d)/, "");
  const rest = padded.slice(places);
  return `${negative ? "-" : ""}${whole}${rest ? `.${rest}` : ""}`;
}

function italian(value: string): string {
  const negative = value.startsWith("-");
  const [int = "0", dec] = (negative ? value.slice(1) : value).split(".");
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${negative ? "−" : ""}${grouped}${dec ? `,${dec}` : ""}`;
}

/** An engine value in its unit, as Italian text. */
/** A parameter as given (no rounding), with the Italian decimal comma. */
export function formatPlain(value: string | null): string {
  return value === null ? "—" : italian(value);
}

export function formatMetric(value: string | null, unit: string): string {
  if (value === null) return "—";
  switch (unit) {
    case "eur":
      return `${italian(roundDecimal(value, 0))} €`;
    case "ratio":
      return `${italian(roundDecimal(shiftDecimal(value, 2), 1))} %`;
    case "multiple":
      return `${italian(roundDecimal(value, 2))}×`;
    case "days":
      return `${italian(roundDecimal(value, 0))} gg`;
    case "months":
      return `${italian(roundDecimal(value, 1))} mesi`;
    default:
      return italian(roundDecimal(value, 2));
  }
}

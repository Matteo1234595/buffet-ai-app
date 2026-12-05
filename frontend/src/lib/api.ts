"use client";

import { getAccessToken } from "./auth";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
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

const FALLBACK: Record<number, string> = {
  400: "Richiesta non valida.",
  401: "Sessione scaduta o token non valido: effettua di nuovo l'accesso.",
  403: "Operazione non consentita per il tuo ruolo.",
  404: "Risorsa non trovata.",
  422: "Alcuni campi non sono validi.",
  500: "Errore interno del servizio.",
};

async function request<T>(
  method: string,
  path: string,
  options: { tenant?: string; body?: unknown } = {},
): Promise<T> {
  const token = await getAccessToken();
  if (!token) throw new ApiError(401, FALLBACK[401] ?? "Non autenticato");
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  if (options.tenant) headers["X-Forge-Tenant"] = options.tenant;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const resp = await fetch(`/api/v1${path}`, {
    method,
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    cache: "no-store",
  });
  if (!resp.ok) {
    let detail: string | undefined;
    try {
      const problem = (await resp.json()) as { detail?: unknown };
      if (typeof problem.detail === "string") detail = problem.detail;
    } catch {
      // Non-JSON error body: fall back to a generic message.
    }
    throw new ApiError(resp.status, detail ?? FALLBACK[resp.status] ?? "Errore imprevisto.");
  }
  return resp.status === 204 ? (undefined as T) : ((await resp.json()) as T);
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
};

export const ROLE_LABELS: Record<string, string> = {
  owner: "Owner",
  admin: "Admin",
  analyst: "Analyst",
  viewer: "Viewer",
  external_auditor: "Revisore esterno",
};

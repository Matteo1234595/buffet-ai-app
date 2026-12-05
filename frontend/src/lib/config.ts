export type AuthMode = "dev" | "oidc";

/** Authentication mode. "dev" (pasted development token) is refused in production builds. */
export function authMode(): AuthMode {
  const mode = process.env.NEXT_PUBLIC_FORGE_AUTH_MODE;
  if (mode === "oidc") return "oidc";
  if (mode === "dev" && process.env.NODE_ENV !== "production") return "dev";
  // No silent fallback to a permissive mode: an unknown value means OIDC.
  return "oidc";
}

export const oidcSettings = {
  authority: process.env.NEXT_PUBLIC_OIDC_AUTHORITY ?? "",
  clientId: process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "",
};

export function oidcConfigured(): boolean {
  return oidcSettings.authority.startsWith("https://") && oidcSettings.clientId !== "";
}

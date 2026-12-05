"use client";

import { UserManager, WebStorageStateStore } from "oidc-client-ts";
import { authMode, oidcConfigured, oidcSettings } from "./config";

// Tokens live in sessionStorage only (cleared when the tab closes), never in localStorage
// or cookies readable by other origins.
const DEV_TOKEN_KEY = "forge.devToken";

let manager: UserManager | null = null;

function userManager(): UserManager {
  if (!oidcConfigured()) {
    throw new Error("OIDC non configurato");
  }
  if (manager === null) {
    manager = new UserManager({
      authority: oidcSettings.authority,
      client_id: oidcSettings.clientId,
      redirect_uri: `${window.location.origin}/auth/callback`,
      post_logout_redirect_uri: `${window.location.origin}/login`,
      response_type: "code", // Authorization Code + PKCE (S256), handled by oidc-client-ts
      scope: "openid profile email",
      userStore: new WebStorageStateStore({ store: window.sessionStorage }),
    });
  }
  return manager;
}

export async function getAccessToken(): Promise<string | null> {
  if (authMode() === "dev") {
    return window.sessionStorage.getItem(DEV_TOKEN_KEY);
  }
  if (!oidcConfigured()) return null;
  const user = await userManager().getUser();
  return user && !user.expired ? user.access_token : null;
}

export function setDevToken(token: string): void {
  window.sessionStorage.setItem(DEV_TOKEN_KEY, token.trim());
}

export async function startOidcLogin(): Promise<void> {
  await userManager().signinRedirect();
}

export async function completeOidcLogin(): Promise<void> {
  await userManager().signinRedirectCallback();
}

export async function logout(): Promise<void> {
  window.sessionStorage.removeItem(DEV_TOKEN_KEY);
  if (authMode() === "oidc" && oidcConfigured()) {
    await userManager().removeUser();
  }
}

import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

// Tokens come from the backend dev tool (keys in backend/.dev-keys, git-ignored).
const backend = path.resolve(__dirname, "../../backend");
const shotDir = process.env.FORGE_SCREENSHOT_DIR;

function devToken(subject: string, mfa: boolean): string {
  const args = ["-m", "forge.devtools.dev_token", "--subject", subject];
  if (mfa) args.push("--mfa");
  return execFileSync(path.join(backend, ".venv/bin/python"), args, { cwd: backend })
    .toString()
    .trim();
}

async function shot(page: Page, name: string): Promise<void> {
  if (!shotDir) return;
  await page.waitForLoadState("networkidle"); // hydration done before the screenshot
  await page.screenshot({ path: path.join(shotDir, `${name}.png`), fullPage: true });
}

async function login(page: Page, token: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Token di sviluppo").fill(token);
  await page.getByRole("button", { name: "Accedi" }).click();
  await expect(page.getByRole("heading", { name: "Organizzazioni", exact: true })).toBeVisible();
}

test("E2E-01a: login, create organisation and entity, list it", async ({ page }) => {
  const run = Date.now().toString(36);
  await page.goto("/login");
  await shot(page, "01-login");
  await login(page, devToken(`FORGE-TEST-owner-${run}`, true));
  await shot(page, "02-organizzazioni-vuoto");

  await page.getByLabel("Nome").fill(`FORGE-TEST Studio Rossi ${run}`);
  await page.getByRole("button", { name: "Crea organizzazione" }).click();
  await expect(page.getByText("Nessuna azienda visibile")).toBeVisible();

  const companies: [string, string, string, string, string][] = [
    ["FORGE-TEST Meccanica Alfa S.r.l.", "FORGE-TEST-0001", "srl", "25.62", "12-31"],
    ["FORGE-TEST Distribuzione Beta S.p.A.", "FORGE-TEST-0002", "spa", "46.69", "06-30"],
  ];
  for (const [name, tax, form, ateco, fy] of companies) {
    await page.getByLabel("Ragione sociale *").fill(name);
    await page.getByLabel("Codice fiscale / P.IVA").fill(tax);
    await page.getByLabel("Forma giuridica").fill(form);
    await page.getByLabel("Codice ATECO").fill(ateco);
    await page.getByLabel("Chiusura esercizio (MM-GG) *").fill(fy);
    await page.getByRole("button", { name: "Aggiungi azienda" }).click();
    await expect(page.getByRole("cell", { name })).toBeVisible();
  }
  await shot(page, "03-aziende");

  await page
    .getByRole("navigation", { name: "Percorso" })
    .getByRole("link", { name: "Organizzazioni" })
    .click();
  await expect(page.getByText(`FORGE-TEST Studio Rossi ${run}`)).toBeVisible();
  await shot(page, "04-organizzazioni");
});

test("E2E-05: owner without MFA is refused; invalid token is rejected", async ({ page }) => {
  const run = Date.now().toString(36);
  await page.goto("/login");
  await page.getByLabel("Token di sviluppo").fill("not-a-token");
  await page.getByRole("button", { name: "Accedi" }).click();
  await expect(page.getByText(/token non valido/i)).toBeVisible();
  await shot(page, "05-token-non-valido");

  // An owner whose IdP session has no MFA can create a tenant but cannot open it.
  await login(page, devToken(`FORGE-TEST-nomfa-${run}`, false));
  await page.getByLabel("Nome").fill(`FORGE-TEST Studio senza MFA ${run}`);
  await page.getByRole("button", { name: "Crea organizzazione" }).click();
  await expect(page.getByText("Autenticazione a più fattori richiesta")).toBeVisible();
  await shot(page, "06-mfa-richiesta");
});

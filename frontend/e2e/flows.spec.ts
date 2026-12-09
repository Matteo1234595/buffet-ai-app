import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

// Tokens come from the backend dev tool (keys in backend/.dev-keys, git-ignored).
const backend = path.resolve(__dirname, "../../backend");
const xbrlFixtures = path.join(backend, "tests/fixtures/xbrl");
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
  await expect(page.getByRole("link", { name: `FORGE-TEST Studio Rossi ${run}` })).toBeVisible();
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

test("E2E-01b: upload, review, correct, confirm, analyse, trace a number to its source", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const run = Date.now().toString(36);
  await login(page, devToken(`FORGE-TEST-cfo-${run}`, true));
  await page.getByLabel("Nome").fill(`FORGE-TEST Studio Verdi ${run}`);
  await page.getByRole("button", { name: "Crea organizzazione" }).click();
  await expect(page.getByText("Nessuna azienda visibile")).toBeVisible();

  const company = "FORGE-TEST Meccanica Delta S.p.A.";
  await page.getByLabel("Ragione sociale *").fill(company);
  await page.getByLabel("Chiusura esercizio (MM-GG) *").fill("12-31");
  await page.getByRole("button", { name: "Aggiungi azienda" }).click();
  await page.getByRole("link", { name: company }).click();

  // Upload: the synthetic XBRL instance lacks the .E/.O split of SP.C.II.5ter (V-02).
  await page.getByLabel("File del bilancio").setInputFiles(
    path.join(xbrlFixtures, "ordinario-full.xbrl"),
  );
  await page.getByRole("button", { name: "Carica", exact: true }).click();
  await page.getByRole("link", { name: "ordinario-full.xbrl" }).click();
  await expect(page.getByText("Da correggere").first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("cell", { name: "V-02" })).toBeVisible();
  await shot(page, "07-revisione");

  // Correction, recorded with its reason.
  await page.getByLabel("Codice della voce").fill("SP.C.II.5ter.E");
  await page.getByLabel("Importo", { exact: true }).fill("38.500,00");
  await page.getByLabel("Motivazione", { exact: true }).fill("FORGE-TEST ripartizione entro");
  await page.getByRole("button", { name: "Registra correzione" }).click();
  await expect(page.getByText("Nessuna anomalia")).toBeVisible();

  // Confirmation behind the browser's confirm dialog; the sealed snapshot appears.
  page.once("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Conferma e crea lo snapshot" }).click();
  await expect(page.getByText("Prospetto confermato", { exact: true })).toBeVisible();
  await shot(page, "08-confermato");

  // Analysis on the confirmed snapshot, then the lineage of one figure.
  await page.getByRole("link", { name: "Apri le analisi" }).click();
  await page.getByRole("button", { name: "Esegui analisi" }).click();
  await page
    .getByRole("button", { name: "Origine di Ricavi delle vendite e delle prestazioni" })
    .click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByText("CE.A.1").first()).toBeVisible();
  await expect(sheet.getByText(/ValoreProduzioneRicaviVenditePrestazioni/)).toBeVisible();
  await shot(page, "09-origine");
  await sheet.getByRole("link", { name: "Apri il documento" }).click();
  await expect(page).toHaveURL(/\/documents\//);
  await expect(page.getByRole("heading", { name: "ordinario-full.xbrl" })).toBeVisible();

  // The printable check-up of the same analysis, with its mandatory disclaimer.
  await page.goBack();
  await page.getByRole("link", { name: "Crea il report", exact: true }).click();
  await expect(page).toHaveURL(/\/analysis\/report\?analysis=/);
  await expect(
    page.getByRole("heading", { name: "Check-up finanziario", exact: true, level: 1 }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Avvertenze", exact: true })).toBeVisible();
  await expect(
    page.getByText(
      "Il report non costituisce consulenza finanziaria o di investimento, non è un giudizio sul merito di credito o sulla solvibilità dell’azienda e non è un’attestazione o una certificazione del bilancio.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Scarica il PDF", exact: true })).toBeVisible();
  await shot(page, "10-report");
});

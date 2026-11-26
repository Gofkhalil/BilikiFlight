import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
const password = "Biliki-Test-Private-42";
async function register(page: Page) {
  const email = "test-" + randomUUID() + "@example.org";
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Amina Voyage");
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByLabel("Mot de passe").fill(password);
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page).toHaveURL(/assistant/);
  return email;
}
async function mandate(page: Page, saved = false) {
  await page.goto("/account/contract");
  await page.getByLabel("Autoriser les réservations").check();
  if (saved) await page.getByLabel("Permettre l'utilisation").check();
  await page.getByLabel("J'ai lu").check();
  await page.getByRole("button", { name: "Signer mon mandat" }).click();
  await expect(page.getByText("Signé", { exact: true })).toBeVisible();
}
async function completeProfile(page: Page) {
  await page.goto("/account/profile");
  const form = page.locator("#profile");
  await form.getByLabel("Prénom", { exact: true }).fill("Amina");
  await form.getByLabel("Nom de famille").fill("El Voyage");
  await form.getByLabel("Date de naissance").fill("1992-03-04");
  await form.getByLabel("Téléphone").fill("+212 6 12 34 56 78");
  await form.getByLabel("Sexe indiqué").selectOption("f");
  await form.getByRole("button", { name: "Enregistrer mon profil" }).click();
  await expect(page.getByText("Profil mis à jour.")).toBeVisible();
}
async function chat(
  page: Page,
  text = "De Casablanca à Istanbul, vol et hôtel pour une personne",
) {
  await page.goto("/assistant");
  await page.getByLabel("Message à Biliki").fill(text);
  await page.getByLabel("Envoyer le message").click();
}
async function search(page: Page) {
  await chat(page);
  await expect(page.locator(".packs article").first()).toBeVisible();
}
test.beforeEach(async ({ page, request }) => {
  await page.route(/^https:\/\/js\.stripe\.com\//, (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: readFileSync("e2e/stripe-double.js", "utf8"),
    }),
  );
  await page.route("**/fixture-confirm/*", async (route) => {
    const id = route.request().url().split("/").pop();
    const r = await request.post(
      "http://127.0.0.1:8103/_fixture/confirm/" + id,
    );
    await route.fulfill({ status: r.status(), body: "{}" });
  });
});
async function addCard(page: Page) {
  await page.goto("/account/cards");
  await page
    .getByRole("button", { name: "Ajouter une carte sécurisée" })
    .click();
  await page.getByRole("button", { name: "Enregistrer avec Stripe" }).click();
  await expect(page.getByText(/VISA •••• 4242/)).toBeVisible();
}
async function buyFlight(page: Page, saved = false) {
  await page.getByRole("button", { name: "Vérifier le vol" }).click();
  const modal = page.locator(".checkout-modal");
  await expect(modal.getByText(/Amina El Voyage/)).toBeVisible();
  await expect(modal.locator(".traveler-choice")).toHaveCount(0);
  if (saved) await modal.getByLabel("Utiliser ma carte enregistrée").check();
  await modal.getByLabel("J'accepte").check();
  await modal.getByLabel("J'autorise").check();
  await modal
    .getByRole("button", { name: "Continuer vers le paiement" })
    .click();
  await modal
    .getByRole("button", {
      name: saved ? "Confirmer avec ma banque" : "Autoriser le paiement",
    })
    .click();
  await expect(page.getByText(/Réservation confirmée · TESTPNR/)).toBeVisible();
  await modal.locator(".modal-close").click();
}
async function buyHotel(page: Page, saved = false) {
  await page.getByRole("button", { name: "Vérifier la chambre" }).click();
  const modal = page.locator(".modal-backdrop");
  await modal.getByRole("button", { name: "Obtenir le devis" }).first().click();
  await expect(modal.getByText(/Amina El Voyage/)).toBeVisible();
  await expect(modal.locator(".traveler-choice")).toHaveCount(0);
  if (saved)
    await modal.getByLabel("Utiliser ma carte Stripe enregistrée").check();
  await modal.getByLabel("J'accepte").check();
  await modal.getByLabel("Je confirme").check();
  await modal
    .getByRole("button", { name: "Continuer vers le paiement" })
    .click();
  await modal
    .getByRole("button", {
      name: saved
        ? "Valider auprès de ma banque"
        : "Autoriser le paiement hôtel",
    })
    .click();
  await expect(
    modal.getByText("Télécharger la confirmation PDF"),
  ).toBeVisible();
  await modal.locator(".modal-close").click();
}
test("profil modifié puis relu après connexion", async ({ page }) => {
  const email = await register(page);
  await page.goto("/account/profile");
  await page.getByLabel("Nom complet").fill("Amina Modifiée");
  await page.locator("#profile button").last().click();
  await expect(page.getByText("Profil mis à jour.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Nom complet")).toHaveValue("Amina Modifiée");
  await page.getByRole("button", { name: "Déconnexion" }).click();
  await page.goto("/login");
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByLabel("Mot de passe").fill(password);
  await page.getByRole("button", { name: "Me connecter" }).click();
  await expect(page).toHaveURL(/assistant/);
});
test("mandat versionné et révocation", async ({ page }) => {
  await register(page);
  await mandate(page);
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Révoquer toutes" }).click();
  await expect(
    page.getByRole("button", { name: "Signer mon mandat" }),
  ).toBeVisible();
  await page.getByText("Historique des consentements").click();
  await expect(page.getByText(/v1.0 · Révoqué/)).toBeVisible();
});
test("carte via SetupIntent puis suppression", async ({ page }) => {
  await register(page);
  await mandate(page, true);
  await addCard(page);
  await page.getByRole("button", { name: "Supprimer la carte 4242" }).click();
  await expect(
    page.getByText("Aucune carte enregistrée pour le moment."),
  ).toBeVisible();
});
test("vol et hôtel payés avec la carte enregistrée", async ({ page }) => {
  await register(page);
  await mandate(page, true);
  await addCard(page);
  await completeProfile(page);
  await search(page);
  await page.getByLabel("Choisir le voyage Économique").click();
  await buyFlight(page, true);
  await buyHotel(page, true);
});
test("panne IA puis reprise dans le même dossier", async ({ page }) => {
  await register(page);
  await mandate(page);
  await chat(page, "panne simulée");
  await expect(page.getByRole("alert")).toContainText("injoignable");
  const url = page.url();
  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(page.locator(".packs article").first()).toBeVisible();
  expect(page.url()).toEqual(url);
  await expect(page.locator(".msg-user")).toHaveCount(1);
});
test("vol, hôtel, deux consentements, deux confirmations, documents", async ({
  page,
}) => {
  await register(page);
  await mandate(page);
  await completeProfile(page);
  await search(page);
  await page.getByText("Comparer deux hôtels").click();
  await expect(page.getByRole("table")).toBeVisible();
  await page.getByLabel("Choisir le voyage Économique").click();
  await expect(page.locator(".bill")).toContainText("540 EUR");
  await buyFlight(page);
  await buyHotel(page);
  await page.goto("/wallet");
  await expect(page.getByText(/Vol · TESTPNR/)).toBeVisible();
  await expect(page.getByText("Séjour confirmé")).toBeVisible();
  const urls = await page
    .locator('a[href$=".pdf"]')
    .evaluateAll((nodes) => nodes.map((n) => (n as HTMLAnchorElement).href));
  expect(urls.length).toBeGreaterThanOrEqual(3);
  for (const url of urls) {
    const r = await page.request.get(url);
    expect(r.status()).toBe(200);
    expect((await r.body()).subarray(0, 4).toString()).toBe("%PDF");
  }
});
test("mobile, démo, favoris et sélection persistante", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await register(page);
  await page
    .getByRole("button", { name: "Explorer un exemple fictif" })
    .click();
  await expect(page.locator(".packs")).toBeVisible();
  await page.getByLabel("Choisir le voyage Économique").click();
  await page.getByRole("button", { name: "Mon voyage", exact: true }).click();
  await expect(page.locator(".bill")).toContainText("810 EUR");
  await page.getByRole("button", { name: "Favori", exact: true }).click();
  await page.goto("/favorites");
  await expect(page.getByText("Istanbul", { exact: true })).toBeVisible();
});

test("réserver uniquement le vol du dossier", async ({ page }) => {
  await register(page);
  await mandate(page);
  await completeProfile(page);
  await search(page);
  await page.getByRole("button", { name: "Ajouter le vol" }).first().click();
  await buyFlight(page);
  await page.goto("/trips");
  await expect(page.getByText(/Vol · TESTPNR/)).toBeVisible();
  await expect(page.getByText("Séjour confirmé")).toHaveCount(0);
});
test("hôtel seul depuis la recherche par ville, devis et confirmation", async ({
  page,
}) => {
  await register(page);
  await mandate(page);
  await completeProfile(page);
  await page.goto("/hotels");
  await page.getByLabel("Adultes").selectOption("1");
  await page.getByRole("button", { name: "Rechercher", exact: true }).click();
  await page.getByText("Comparer deux hôtels").click();
  await expect(page.getByRole("table")).toBeVisible();
  await page.getByRole("button", { name: "Voir les chambres" }).first().click();
  const modal = page.locator(".bf-hotel-modal");
  await modal.getByRole("button", { name: "Obtenir le devis" }).click();
  await expect(modal.getByText(/Amina El Voyage/)).toBeVisible();
  await expect(modal.locator(".traveler-choice")).toHaveCount(0);
  await modal.getByLabel("J'accepte").check();
  await modal.getByLabel("Je confirme").check();
  await modal
    .getByRole("button", { name: "Continuer vers le paiement" })
    .click();
  await modal
    .getByRole("button", { name: "Autoriser le paiement hôtel" })
    .click();
  await expect(
    modal.getByText("Télécharger la confirmation PDF"),
  ).toBeVisible();
});

test("profil incomplet, correction sur place et reprise du même vol", async ({
  page,
}) => {
  const email = await register(page);
  await mandate(page);
  await search(page);
  await page.getByRole("button", { name: "Ajouter le vol" }).first().click();
  await page.getByRole("button", { name: "Vérifier le vol" }).click();
  const modal = page.getByRole("dialog");
  await expect(
    modal.getByText("Complétez votre profil avant de réserver."),
  ).toBeVisible();
  await modal.getByLabel("J'accepte").check();
  await modal.getByLabel("J'autorise").check();
  await expect(
    modal.getByRole("button", { name: "Continuer vers le paiement" }),
  ).toBeDisabled();
  await modal.getByRole("button", { name: "Compléter mon profil" }).click();
  await modal.getByLabel("Prénom").fill("Mohamed Khalil");
  await modal.getByLabel("Nom de famille").fill("Rafik");
  await modal.getByLabel("Date de naissance").fill("1997-07-03");
  await modal.getByLabel("Téléphone").fill("+212 6 12 34 56 78");
  await modal.getByLabel("Sexe indiqué").selectOption("m");
  await modal.getByRole("button", { name: "Enregistrer mon profil" }).click();
  await expect(
    modal.getByText("Mohamed Khalil Rafik · " + email),
  ).toBeVisible();
  await expect(
    modal.getByRole("button", { name: "Continuer vers le paiement" }),
  ).toBeEnabled();
  const account = await (await page.request.get("/api/auth/me")).json();
  expect(account.booking_missing.flight).toEqual([]);
  expect(await (await page.request.get("/api/travelers")).json()).toEqual([]);
});

test("un accompagnant enregistré reste un choix explicite, même en solo", async ({
  page,
}) => {
  await register(page);
  await mandate(page);
  await page.goto("/account/travelers");
  const form = page.locator("#travelers form");
  await form.getByLabel("Prénom").fill("Imane");
  await form.getByLabel("Nom", { exact: true }).fill("Voyage");
  await form.getByLabel("Téléphone").fill("+212612345678");
  await form.getByRole("button", { name: "Ajouter ce voyageur" }).click();
  await expect(page.locator(".saved-traveler")).toBeVisible();
  await search(page);
  await page.getByRole("button", { name: "Ajouter le vol" }).first().click();
  await page.getByRole("button", { name: "Vérifier le vol" }).click();
  const modal = page.getByRole("dialog");
  await expect(
    modal.getByRole("button", { name: "Compléter mon profil" }),
  ).toBeVisible();
  await expect(modal.getByLabel("Imane Voyage")).toHaveCount(0);
  await modal
    .getByRole("button", { name: "Je réserve pour quelqu’un d’autre" })
    .click();
  await modal.getByLabel("Imane Voyage").check();
  await modal.getByLabel("J'accepte").check();
  await modal.getByLabel("J'autorise").check();
  await expect(
    modal.getByRole("button", { name: "Continuer vers le paiement" }),
  ).toBeEnabled();
  await modal.getByRole("button", { name: "Je réserve pour moi" }).click();
  await expect(
    modal.getByRole("button", { name: "Continuer vers le paiement" }),
  ).toBeDisabled();
});

test("un séjour solo accepte le profil sans sexe et conserve le devis", async ({
  page,
}) => {
  await register(page);
  await mandate(page);
  await page.goto("/hotels");
  await page.getByLabel("Adultes").selectOption("1");
  await page.getByRole("button", { name: "Rechercher", exact: true }).click();
  await page.getByRole("button", { name: "Voir les chambres" }).first().click();
  const modal = page.getByRole("dialog");
  await modal.getByRole("button", { name: "Obtenir le devis" }).first().click();
  await modal.getByRole("button", { name: "Compléter mon profil" }).click();
  await expect(modal.getByLabel("Sexe indiqué")).toHaveCount(0);
  await modal.getByLabel("Prénom").fill("Imane");
  await modal.getByLabel("Nom de famille").fill("Voyage");
  await modal.getByLabel("Date de naissance").fill("1997-07-03");
  await modal.getByLabel("Téléphone").fill("+212612345678");
  await modal.getByRole("button", { name: "Enregistrer mon profil" }).click();
  await expect(modal.getByText(/Imane Voyage/)).toBeVisible();
  await modal.getByLabel("J'accepte").check();
  await modal.getByLabel("Je confirme").check();
  await expect(
    modal.getByRole("button", { name: "Continuer vers le paiement" }),
  ).toBeEnabled();
  await expect(modal.getByText("Devis Nuitée actualisé")).toBeVisible();
  const account = await (await page.request.get("/api/auth/me")).json();
  expect(account.booking_missing.hotel).toEqual([]);
  expect(account.booking_missing.flight).toEqual(["gender"]);
});
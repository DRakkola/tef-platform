import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";
const base = process.env.SPEAKING_QA_URL || "http://127.0.0.1:5186";
const out = process.env.SPEAKING_QA_OUTPUT || "test-results/speaking-studio";
await mkdir(out, { recursive: true });
const browser = await chromium.launch({
  channel: process.env.PLAYWRIGHT_CHANNEL || "msedge",
  args: [
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
  ],
});
try {
  for (const mode of ["light", "dark"]) {
    const page = await browser.newPage({ colorScheme: mode });
    page.setDefaultTimeout(6000);
    page.setDefaultNavigationTimeout(30000);
    const rows = [];
    const errors = [];
    const event = {
      id: crypto.randomUUID(),
      session_id: crypto.randomUUID(),
      strike: 1,
      created_at: new Date().toISOString(),
      category: "tangent",
      title: "Séance de test",
      reviews: [],
      excerpt: "Parlons de football.",
    };
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/api/v1/**", async (route) => {
      const req = route.request(),
        url = new URL(req.url()),
        path = url.pathname;
      let data = {
        items: [],
        total: 0,
        page: 1,
        page_size: 20,
        unread_count: 0,
      };
      if (path.endsWith("/auth/me"))
        data = {
          id: "qa",
          role: "admin",
          email: "admin@example.test",
          first_name: "Camille",
          last_name: "Martin",
          is_verified: true,
        };
      if (path.includes("task-types")) data = [];
      if (path.endsWith("/speaking/incidents")) data = [event];
      if (path.endsWith("/review") && path.includes("/speaking/incidents/")) {
        event.reviews.push({
          ...req.postDataJSON(),
          at: new Date().toISOString(),
          reviewer: "qa",
        });
        data = event;
      }
      if (path.endsWith("/speaking/studio")) {
        if (req.method() === "POST") {
          const edit = req.postDataJSON();
          data = {
            ...edit,
            item_id: crypto.randomUUID(),
            published: edit.publish,
            version: 1,
            created_at: new Date().toISOString(),
          };
          rows.push(data);
        } else
          data = rows.filter((r) => r.kind === url.searchParams.get("kind"));
      }
      await route.fulfill({ json: data });
    });
    await page.routeWebSocket("**/speaking/studio/live", (ws) =>
      ws.onMessage((raw) => {
        const msg = JSON.parse(raw);
        if (msg.persona)
          ws.send(
            JSON.stringify({
              action: "trace",
              stage: 1,
              facts: [0],
              violations: 0,
            }),
          );
      }),
    );
    const tab = (name) => page.getByRole("tab", { name, exact: true });
    const btn = (name) => page.getByRole("button", { name, exact: true });
    async function shot(label) {
      for (const width of [1440, 1024, 768, 390]) {
        await page.setViewportSize({ width, height: 900 });
        await page.waitForTimeout(260);
        await page.screenshot({
          path: out + "/" + mode + "-" + label + "-" + width + ".png",
          fullPage: true,
        });
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= window.innerWidth + 1,
          ),
          label + " overflow at " + width,
        );
      }
    }
    try {
      await page.goto(base + "/admin/speaking");
      await btn("Créer un scénario").click();
      await page.locator("#title").fill("Une sortie en vélo à Montréal");
      await page
        .locator("#objective")
        .fill(
          "Renseignez-vous sur les tarifs de location et les conditions d’annulation.",
        );
      await shot("author");
      await tab("Document").click();
      await page
        .locator("#document")
        .fill(
          "Location de vélos · Quai des Écluses. Ouvert les samedis de mai à septembre. Casque fourni.",
        );
      await tab("Personnage").click();
      await shot("persona");
      await tab("Déroulement").click();
      await page.getByRole("button", { name: /Ajouter une étape/ }).click();
      await page.locator('[name="stages.0.condition"]').fill("prix | combien");
      await page
        .locator('[name="stages.0.response"]')
        .fill("Présenter les deux forfaits.");
      await shot("stages");
      await tab("Laboratoire").click();
      await btn("Écouter la voix").click();
      await page.getByText(/Étape 1 · 1 fait/).waitFor();
      await shot("lab");
      await tab("Général").click();
      await btn("Publier").click();
      await page.getByText("Publié", { exact: true }).waitFor();
      assert(rows[0].published);
      await shot("studio");
      for (const name of [
        "Personnages",
        "Simulations TEF",
        "Grilles",
        "Garde-fous",
        "Incidents",
      ])
        await tab(name).click();
      await btn("Examiner").click();
      await page
        .getByLabel("Note de revue sans données personnelles")
        .fill("La question portait sur le sujet.");
      await page.getByRole("combobox", { name: "Décision" }).click();
      await page.getByRole("option", { name: "Faux positif" }).click();
      await shot("review");
      await btn("Enregistrer l’avis").click();
      await page.getByText("Avis enregistré").waitFor();
      await shot("incidents");
      await page.goto(base + "/admin/questions");
      await page.waitForTimeout(800);
      await shot("bank");
      await btn("Écoute · CO").click();
      await btn("Lecture · CE").click();
      await btn("Guide CSV").click();
      await shot("guide");
      await page.keyboard.press("Escape");
      await page.goto(base + "/admin/questions/new");
      await page.waitForTimeout(600);
      await page.getByRole("combobox", { name: "Format de réponse" }).click();
      assert.equal(
        await page
          .getByRole("option", {
            name: /Production orale|Production écrite|Interaction orale/,
          })
          .count(),
        0,
      );
      await page.keyboard.press("Escape");
      await shot("newquestion");
      await page.goto(base + "/admin/questions/groups");
      await page.waitForTimeout(600);
      await shot("groups");
      await page.goto(base + "/admin/questions/documents");
      await page.waitForTimeout(600);
      await shot("documents");
      assert.deepEqual(errors, []);
      console.log(mode, "complete");
    } catch (e) {
      console.log((await page.locator("body").innerText()).slice(-850), errors);
      throw e;
    }
    await page.close();
  }
} finally {
  await browser.close();
}

import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";
const base = process.env.ASSESSMENT_QA_URL || "http://localhost:5173";
const out =
  process.env.ASSESSMENT_QA_OUTPUT || "test-results/assessment-template";
await mkdir(out, { recursive: true });
const browser = await chromium.launch({
  channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
});
try {
  const page = await browser.newPage({
    reducedMotion: "reduce",
    viewport: { width: 1440, height: 1000 },
  });
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.addInitScript(() =>
    localStorage.setItem("auth_token", "admin-template-fixture"),
  );
  const row = {
    forked_from_id: null,
    id: "exam-1",
    title: "Lecture et compréhension",
    description: null,
    assessment_type: "reading",
    navigation_policy: "free",
    scoring_policy: "standard_points",
    duration_seconds: 1800,
    version: 1,
    editable: true,
    status: "draft",
    is_published: false,
    updated_at: new Date().toISOString(),
    section_count: 0,
    question_count: 0,
    active_attempts: 0,
    attempt_count: 0,
    completed_attempts: 0,
    average_percentage: null,
    max_attempts: null,
    pass_percentage: null,
  };
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request(),
      url = new URL(req.url()).pathname;
    let json = { items: [], total: 0, page: 1, page_size: 20 };
    if (url.endsWith("/auth/me"))
      json = {
        id: "fixture-admin",
        role: "admin",
        email: "admin@example.test",
        first_name: "Équipe",
        last_name: "Contenu",
      };
    if (url.endsWith("/exam-1")) json = row;
    if (url.endsWith("/template")) {
      const cfg = req.postDataJSON();
      assert.equal(cfg.cells[0].count, 8);
      assert.equal(cfg.cells[0].level, "B2");
      assert.equal(cfg.skills.intent, 1);
      Object.assign(row, {
        template_config: cfg,
        section_count: 1,
        question_count: 8,
        updated_at: new Date().toISOString(),
      });
      json = row;
    }
    if (url.endsWith("/validate"))
      json = { is_valid: true, errors: [], warnings: [] };
    if (url.endsWith("/publish")) {
      Object.assign(row, {
        editable: false,
        is_published: true,
        status: "published",
        updated_at: new Date().toISOString(),
      });
      json = row;
    }
    await route.fulfill({ json });
  });
  await page.goto(base + "/admin/assessments/exam-1");
  const btn = (name) => page.getByRole("button", { name, exact: true });
  await btn("Configurer un modèle")
    .click()
    .catch(async (e) => {
      console.log(
        errors,
        page.url(),
        (await page.locator("body").innerText()).slice(0, 900),
      );
      throw e;
    });
  await page.getByLabel("Questions", { exact: true }).fill("8");
  await page.getByRole("combobox", { name: "Niveau cible" }).press("Enter");
  await page.getByRole("option", { name: "B2", exact: true }).click();
  await btn("Ajouter un quota").click();
  assert.equal(
    await page.getByLabel("Format", { exact: true }).first().inputValue(),
    "Choix unique (1 point)",
  );
  await btn("Retirer le quota 2").click();
  await btn("Ajouter une compétence").click();
  await page.getByLabel("Code", { exact: true }).fill("intent");
  for (const width of [1440, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 960 });
    await page.screenshot({
      path: out + "/template-" + width + ".png",
      fullPage: true,
    });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      "Overflow at " + width,
    );
  }
  await btn("Enregistrer le modèle").click();
  await page.getByText(/Modèle enregistré/).waitFor();
  await btn("Vérifier l’évaluation").click();
  await page.getByText("Évaluation prête à publier").waitFor();
  await btn("Publier").click();
  await page.getByText("Version en lecture seule").waitFor();
  await page.reload();
  await page.getByText("Version en lecture seule").waitFor();
  assert(await page.getByLabel("Questions", { exact: true }).isDisabled());
  assert.deepEqual(errors, []);
  console.log("Template browser checks passed", out);
} finally {
  await browser.close();
}

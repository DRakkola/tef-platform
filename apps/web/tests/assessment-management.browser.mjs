import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";
// Isolated admin UX fixtures only: no real assessments, attempts, or accounts are changed.
const base = process.env.ASSESSMENT_QA_URL || "http://localhost:5173";
const output =
  process.env.ASSESSMENT_QA_OUTPUT ||
  path.resolve("test-results/assessment-management");
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  headless: true,
  channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
});
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  });
  await context.addInitScript(() =>
    localStorage.setItem("auth_token", "assessment-management-admin-fixture"),
  );
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const records = new Map();
  const sections = new Map();
  const attached = new Map();
  const actions = [];
  const stamp = () => new Date().toISOString();
  const paged = (items, size = 20) => ({
    items,
    total: items.length,
    page: 1,
    page_size: size,
  });
  const bank = [
    {
      id: "q-1",
      prompt: "Quel délai doit être respecté pour annuler la réservation ?",
      level: "B1",
      difficulty: 3,
      points: 1,
      modality: "reading",
      stimulus_title: "Conditions de réservation",
      order_index: null,
      question_version_id: "qv-1",
    },
    {
      id: "q-2",
      prompt: "À qui le candidat doit-il envoyer les justificatifs ?",
      level: "B2",
      difficulty: 4,
      points: 1,
      modality: "reading",
      stimulus_title: "Avis administratif",
      order_index: null,
      question_version_id: "qv-2",
    },
  ];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    const parts = url.pathname.split("/").filter(Boolean);
    let data = {},
      status = 200;
    if (url.pathname.endsWith("/auth/me"))
      data = {
        id: "fixture-admin",
        email: "admin@example.test",
        role: "admin",
        first_name: "Admin",
        last_name: "Fixture",
      };
    else if (url.pathname.includes("/notifications"))
      data = { items: [], total: 0, unread_count: 0 };
    else if (url.pathname.startsWith("/api/v1/attempts/"))
      data = {
        score: { percentage: 75, estimated_level: "B1" },
        disclaimer:
          "Estimation indicative interne, sans valeur de certification officielle.",
        mistakes: [],
      };
    else if (parts[3] === "assessments") {
      const id = parts[4];
      let row = records.get(id);
      const action = parts[5];
      if (!id && method === "POST") {
        const values = request.postDataJSON();
        assert.equal(values.scoring_policy, "standard_points");
        row = {
          ...values,
          id: "exam-1",
          forked_from_id: null,
          status: "draft",
          is_published: false,
          version: 1,
          section_count: 0,
          question_count: 0,
          attempt_count: 0,
          active_attempts: 0,
          completed_attempts: 0,
          average_percentage: null,
          editable: true,
          updated_at: stamp(),
        };
        records.set(row.id, row);
        sections.set(row.id, []);
        data = row;
        status = 201;
        actions.push("create");
      } else if (!id) {
        const all = [...records.values()];
        const counts = {};
        for (const record of all)
          counts[record.status] = (counts[record.status] || 0) + 1;
        const filtered = all.filter(
          (record) =>
            (!url.searchParams.get("status") ||
              record.status === url.searchParams.get("status")) &&
            (!url.searchParams.get("assessment_type") ||
              record.assessment_type ===
                url.searchParams.get("assessment_type")),
        );
        data = { ...paged(filtered), status_counts: counts };
      } else if (!action && method === "PUT") {
        Object.assign(row, request.postDataJSON(), { updated_at: stamp() });
        data = row;
        actions.push("settings");
      } else if (!action) data = row;
      else if (action === "sections") {
        const sid = parts[6];
        const operation = parts[7];
        if (!sid && method === "POST") {
          const section = {
            ...request.postDataJSON(),
            id: `section-${id}`,
            order_index: 0,
            question_count: 0,
          };
          sections.set(id, [section]);
          attached.set(section.id, []);
          row.section_count = 1;
          data = { id: section.id, order_index: 0 };
          status = 201;
          actions.push("section");
        } else if (!sid) data = paged(sections.get(id) || []);
        else if (operation === "questions" && method === "POST" && !parts[8]) {
          const ids = request.postDataJSON().question_ids;
          attached.set(
            sid,
            bank
              .filter((question) => ids.includes(question.id))
              .map((question, i) => ({ ...question, order_index: i })),
          );
          sections
            .get(id)
            .find((section) => section.id === sid).question_count = ids.length;
          row.question_count = ids.length;
          status = 204;
          actions.push("attach");
        } else if (operation === "questions")
          data = paged(attached.get(sid) || []);
      } else if (action === "bank") data = paged(bank, 10);
      else if (action === "validate") {
        data = { is_valid: true, errors: [], warnings: [] };
        actions.push("validate");
      } else if (action === "publish") {
        Object.assign(row, {
          status: "published",
          is_published: true,
          editable: false,
          updated_at: stamp(),
        });
        if (row.forked_from_id)
          Object.assign(records.get(row.forked_from_id), {
            status: "archived",
            is_published: false,
          });
        else
          Object.assign(row, {
            attempt_count: 2,
            active_attempts: 1,
            completed_attempts: 1,
            average_percentage: 75,
          });
        data = row;
        actions.push(`publish-${id}`);
      } else if (action === "fork") {
        assert.equal(row.is_published, true);
        const clone = {
          ...row,
          id: "exam-2",
          forked_from_id: row.id,
          status: "draft",
          is_published: false,
          editable: true,
          version: 2,
          attempt_count: 0,
          active_attempts: 0,
          completed_attempts: 0,
          average_percentage: null,
          updated_at: stamp(),
        };
        records.set(clone.id, clone);
        sections.set(
          clone.id,
          sections
            .get(id)
            .map((section) => ({ ...section, id: "section-exam-2" })),
        );
        attached.set("section-exam-2", [...attached.get(`section-${id}`)]);
        data = clone;
        actions.push("fork");
      } else if (action === "attempts")
        data = {
          ...paged([
            {
              id: "attempt-1",
              learner_email: "candidate@example.test",
              learner_name: null,
              status: "submitted",
              started_at: stamp(),
              expires_at: stamp(),
              submitted_at: stamp(),
              answered_count: 2,
              question_count: 2,
              score_percentage: 75,
              estimated_level: "B1",
              version: 1,
            },
            {
              id: "attempt-2",
              learner_email: "student@example.test",
              learner_name: null,
              status: "started",
              started_at: stamp(),
              expires_at: stamp(),
              submitted_at: null,
              answered_count: 1,
              question_count: 2,
              score_percentage: null,
              estimated_level: null,
              version: 1,
            },
          ]),
          status_counts: { submitted: 1, started: 1 },
        };
      else if (action === "versions")
        data = paged(
          [...records.values()]
            .filter(
              (record) => record.is_published || record.status === "archived",
            )
            .reverse()
            .map((record) => ({
              id: `version-${record.id}`,
              assessment_id: record.id,
              title: record.title,
              version: record.version,
              created_at: record.updated_at,
              section_count: record.section_count,
              question_count: record.question_count,
            })),
        );
    }
    await route.fulfill({
      status,
      ...(status === 204
        ? {}
        : { contentType: "application/json", body: JSON.stringify(data) }),
    });
  });
  await page.goto(`${base}/admin/assessments`);
  await page
    .getByRole("button", { name: "Créer une évaluation", exact: true })
    .click();
  await page
    .getByLabel("Titre de l’évaluation", { exact: true })
    .fill("Simulation de lecture — Documents pratiques");
  await page.getByLabel("Durée en minutes", { exact: true }).fill("30");
  await page
    .getByRole("button", { name: "Créer le brouillon", exact: true })
    .click();
  await page
    .getByRole("heading", { name: "Composez votre évaluation", exact: true })
    .waitFor();
  await page
    .getByRole("button", { name: "Ajouter une section", exact: true })
    .click();
  await page
    .getByLabel("Titre de la section", { exact: true })
    .fill("Documents du quotidien");
  await page
    .getByLabel("Instructions", { exact: true })
    .fill("Lisez chaque document puis choisissez une réponse.");
  await page
    .getByRole("button", { name: "Enregistrer la section", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Ajouter des questions", exact: true })
    .click();
  for (const question of bank)
    await page
      .getByRole("checkbox", {
        name: new RegExp(question.prompt.replace(/[?]/g, "\\?")),
      })
      .click();
  await page
    .getByRole("button", { name: "Ajouter 2 question(s)", exact: true })
    .click();
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  await page
    .getByRole("button", { name: "Vérifier l’évaluation", exact: true })
    .click();
  await page.getByText("Évaluation prête à publier", { exact: true }).waitFor();
  await page.screenshot({
    path: path.join(output, "assessment-builder-desktop.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  await page.getByText("Version en lecture seule", { exact: true }).waitFor();
  await page
    .getByRole("tab", { name: "Suivi des tentatives", exact: true })
    .click();
  await page.getByRole("cell", { name: /candidate@example[.]test/ }).waitFor();
  await page.screenshot({
    path: path.join(output, "assessment-tracking-desktop.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: /75 % · Voir les résultats/ }).click();
  await page
    .getByRole("heading", { name: "Résultats de la tentative", exact: true })
    .waitFor();
  await page.keyboard.press("Escape");
  await page
    .getByRole("button", { name: "Créer une nouvelle version", exact: true })
    .click();
  await page.waitForURL("**/admin/assessments/exam-2");
  await page
    .getByRole("link", { name: "Ouvrir la version source", exact: true })
    .waitFor();
  assert.equal(records.get("exam-1").is_published, true);
  await page.getByRole("tab", { name: "Paramètres", exact: true }).click();
  await page.getByLabel("Durée en minutes", { exact: true }).fill("40");
  assert.equal(
    await page
      .getByRole("button", { name: "Publier", exact: true })
      .isDisabled(),
    true,
  );
  await page
    .getByRole("button", { name: "Enregistrer les paramètres", exact: true })
    .click();
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  await page.getByText("Version en lecture seule", { exact: true }).waitFor();
  await page.getByRole("tab", { name: "Versions", exact: true }).click();
  await page.getByRole("cell", { name: "v1", exact: true }).waitFor();
  await page.screenshot({
    path: path.join(output, "assessment-versions-desktop.png"),
    fullPage: true,
  });
  await page
    .getByRole("link", { name: "Retour à la liste", exact: true })
    .click();
  await page
    .getByRole("heading", { name: "Évaluations et simulations", exact: true })
    .waitFor();
  await page.screenshot({
    path: path.join(output, "assessment-list-desktop.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(output, "assessment-list-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Assessment list overflows on mobile",
  );
  await page.goto(`${base}/admin/assessments/exam-1?tab=tracking`);
  await page.getByRole("cell", { name: /candidate@example[.]test/ }).waitFor();
  await page.screenshot({
    path: path.join(output, "assessment-tracking-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Assessment tracking overflows on mobile",
  );
  assert.deepEqual(errors, []);
  assert.equal(records.get("exam-1").duration_seconds, 1800);
  assert.equal(records.get("exam-2").duration_seconds, 2400);
  console.log(
    JSON.stringify({ result: "passed", actions, screenshots: output }),
  );
} finally {
  await browser.close();
}

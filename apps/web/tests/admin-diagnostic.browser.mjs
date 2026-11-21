import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

// All requests use isolated test fixtures. This script never publishes live content.
const base = process.env.DIAGNOSTIC_QA_URL || "http://127.0.0.1:5175";
const output =
  process.env.DIAGNOSTIC_QA_OUTPUT ||
  path.resolve("test-results/admin-diagnostic");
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
    localStorage.setItem("auth_token", "admin-diagnostic-browser-fixture"),
  );
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const defaults = {
    title: "Votre premier diagnostic de lecture",
    description: "Un premier repère en lecture.",
    min_items: 10,
    max_items: 15,
  };
  let current = {
    published: null,
    draft: null,
    defaults,
    bank: {
      eligible_questions: 15,
      questions_by_level: { A2: 5, B1: 5, B2: 5 },
      minimum_questions: 10,
      ready: true,
      blocking_reasons: [],
    },
    resume_window_hours: 24,
    retake_interval_days: 7,
  };
  const actions = [];
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    let data;
    if (url.pathname.endsWith("/auth/me"))
      data = {
        id: "admin-fixture",
        email: "admin@example.test",
        role: "admin",
        first_name: "Admin",
        last_name: "Fixture",
      };
    else if (url.pathname.includes("/admin/diagnostic")) {
      if (method === "PUT") {
        actions.push("save");
        const values = route.request().postDataJSON();
        assert.equal(
          values.title,
          "Diagnostic configuré depuis l’administration",
        );
        current = {
          ...current,
          draft: {
            id: "diagnostic-fixture",
            title: values.title,
            description: values.description,
            status: "draft",
            is_published: false,
            updated_at: new Date().toISOString(),
            adaptive_config: {
              min_items: values.min_items,
              max_items: values.max_items,
              anchor_items: 4,
            },
          },
        };
      } else if (url.pathname.endsWith("/unpublish")) {
        actions.push("unpublish");
        current = { ...current, published: null };
      } else if (url.pathname.endsWith("/publish")) {
        actions.push("publish");
        assert.equal(
          route.request().postDataJSON().expected_updated_at,
          current.draft.updated_at,
        );
        current = {
          ...current,
          published: {
            ...current.draft,
            status: "published",
            is_published: true,
          },
          draft: null,
        };
      }
      data = current;
    } else if (url.pathname.includes("/notifications"))
      data = { items: [], total: 0, unread_count: 0 };
    else data = {};
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(data),
    });
  });
  await page.goto(`${base}/admin/diagnostic`);
  await page
    .getByRole("heading", { name: "Aucun diagnostic public", exact: true })
    .waitFor();
  assert.equal(
    await page.locator('a[href="/admin/diagnostic"]').getAttribute("href"),
    "/admin/diagnostic",
  );
  assert.equal(
    await page
      .getByRole("button", { name: "Publier le diagnostic", exact: true })
      .isDisabled(),
    true,
  );
  await page.screenshot({
    path: path.join(output, "admin-diagnostic-initial.png"),
    fullPage: true,
  });
  await page
    .getByLabel("Titre public", { exact: true })
    .fill("Diagnostic configuré depuis l’administration");
  await page
    .getByRole("button", { name: "Créer le brouillon", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Publier le diagnostic", exact: true })
    .click();
  await page.getByText("En ligne", { exact: true }).waitFor();
  assert.equal(
    await page
      .getByRole("link", { name: "Voir la page publique" })
      .getAttribute("href"),
    "/diagnostic",
  );
  await page.screenshot({
    path: path.join(output, "admin-diagnostic-published.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(output, "admin-diagnostic-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Admin diagnostic overflows on mobile",
  );
  await page
    .getByRole("button", { name: "Retirer de l’accès public", exact: true })
    .click();
  await page.getByRole("dialog").waitFor();
  await page.screenshot({
    path: path.join(output, "admin-diagnostic-withdraw.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Conserver en ligne", exact: true })
    .click();
  assert.deepEqual(actions, ["save", "publish"]);
  await page
    .getByRole("button", { name: "Retirer de l’accès public", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Retirer le diagnostic", exact: true })
    .click();
  await page
    .getByRole("heading", { name: "Aucun diagnostic public", exact: true })
    .waitFor();
  assert.deepEqual(actions, ["save", "publish", "unpublish"]);
  assert.deepEqual(errors, []);
  console.log(
    JSON.stringify({ result: "passed", actions, screenshots: output }),
  );
} finally {
  await browser.close();
}

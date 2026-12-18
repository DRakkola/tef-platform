import { webkit } from "playwright";
import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
const dir = process.env.QA_DIR || "test-results/operations";
await mkdir(dir, { recursive: true });
const browser = await webkit.launch();
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(7000);
  await page.addInitScript(() =>
    localStorage.setItem("auth_token", "operations-fixture"),
  );
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const now = new Date().toISOString();
  const example = "13a55111-1f5c-4148-bcbb-ad4877032891";
  const release = {
    stage: "closed_alpha",
    live: false,
    started: now,
    target: 25,
    targets: { closed_alpha: 25, invited_beta: 60, paid_launch: null },
    students: 10,
    subscriptions: 6,
    revision: 0,
    paused: [],
    stripe: "sandbox",
    alerts: [],
    synced: null,
    sync_error: false,
  };
  const fixtures = {
    products: [
      {
        name: "Essentiel",
        sku: "tef-essentiel",
        description: "Abonnement mensuel",
        product_type: "subscription",
        prices: [
          {
            id: example,
            currency: "EUR",
            amount_cents: 1900,
            billing_interval: "monthly",
          },
        ],
      },
    ],
    release,
    summary: {
      totals: {
        spend: 6.43,
        expenses: 7,
        total: 13.43,
        calculated: 6.43,
        prepaid: 10,
        balance: 3.57,
        live: 0,
        simulated: 116,
        missing: 1,
        unknown: 0,
        days: 18,
        covered: 0,
        billed: null,
        difference: null,
        attempts: 123,
        direct: 4,
        admin: 2,
        other: 0.43,
        recurring: 7,
      },
      plans: ["free", "tef-essentiel", "tef-intensif", "tef-vip-examen"].map(
        (plan, i) => ({
          plan,
          count: i ? 2 : 4,
          active: 2,
          missing: 0,
          total: 1,
          mean: i ? 0.5 : 0.25,
          active_mean: 0.5,
          median: 0.33,
          p90: 0.66,
          minutes: 14,
          corrections: 3,
          per_minute: 0.03,
          per_writing: 0.02,
        }),
      ),
    },
    students: {
      total: 1,
      items: [
        {
          id: example,
          email: "eleve@example.test",
          active: true,
          paused: false,
          plan: "free",
          cohort: null,
          mode: "sandbox",
          renews: null,
          invited: true,
          usd: 0.002,
        },
      ],
    },
    [example]: {
      history: [],
      balances: {
        ai_writing: {
          remaining: 1,
          included_limit: 1,
          pack_remaining: 0,
          referral_remaining: 0,
          reset_at: null,
        },
      },
    },
    usage: {
      total: 1,
      usd: 0.004,
      incomplete: 0,
      trend: [[now.slice(0, 10), 0.004]],
      items: [
        {
          id: example,
          email: "eleve@example.test",
          actor_id: example,
          performed_at: now,
          feature: "writing",
          category: "student",
          plan: "free",
          model: "gemini-3.5-flash",
          operation: example,
          stage: "closed_alpha",
          environment: "sandbox",
          tokens: { input: 245 },
          latency_ms: 450,
          audio_seconds: null,
          usd: 0.004,
          outcome: "ok",
        },
      ],
    },
    entries: { items: [], total: 0 },
    cohorts: [],
    invitations: [],
    health: {
      subsystems: [
        {
          name: "ai_provider",
          status: "unknown",
          latency_ms: null,
          message: "Aucune observation récente",
          last_checked_at: now,
        },
      ],
    },
    "ai-jobs": { page: 1, page_size: 15, total: 0, items: [] },
    me: {
      id: example,
      email: "admin@example.test",
      role: "admin",
      first_name: "Admin",
      last_name: "Fixture",
    },
  };
  let guest = false;
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (guest && path.endsWith("/auth/me"))
      return route.fulfill({ status: 401, json: {} });
    return route.fulfill({
      json:
        fixtures[path.split("/").at(-1)] ??
        (path.includes("/notifications")
          ? { items: [], total: 0, unread_count: 0 }
          : {}),
    });
  });
  for (const route of [
    "",
    "access",
    "usage",
    "expenses",
    "forecast",
    "services",
  ]) {
    await page.goto(
      (process.env.QA_URL || "http://127.0.0.1:5283") +
        "/admin" +
        (route ? "/" + route : ""),
    );
    await page.getByText("Alpha fermée", { exact: true }).first().waitFor();
    if (route === "forecast") {
      await page.getByLabel("USD pour 1 EUR").fill("1.1");
      await page.getByText("Projection mensuelle").waitFor();
    }
    if (route === "access") {
      await page.getByText("eleve@example.test").click();
      await page.getByText("Solde et historique").waitFor();
      await page.getByText("Suspendre l’IA", { exact: true }).click();
      await page.keyboard.press("Escape");
    }
    if (route === "usage") await page.getByText("Journal des appels").waitFor();
    if (route === "services") await page.getByText("ai_provider").waitFor();
    for (const width of [1440, 1024, 768, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await page.waitForTimeout(150);
      await page.screenshot({
        path: dir + "/" + (route || "overview") + width + ".png",
        fullPage: true,
      });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      console.log(route, width, overflow);
      if (overflow > 1) errors.push(route + " overflow " + width);
    }
  }
  const base = process.env.QA_URL || "http://127.0.0.1:5283";
  for (const [path, title] of [
    ["/admin/ai-studio", "Consommation IA"],
    ["/checkout?price_id=" + example, "Paiement en mode test"],
    ["/register", "Inscription sur invitation"],
  ]) {
    guest = path === "/register";
    await page.goto(base + path);
    await page.getByText(title, { exact: true }).first().waitFor();
    for (const width of [390, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.keyboard.press("Tab");
      await page.waitForTimeout(160);
      await page.screenshot({
        path: dir + "/" + path.split("?")[0].split("/").at(-1) + width + ".png",
        fullPage: true,
      });
      if (
        await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth + 1,
        )
      )
        errors.push(path + " overflow " + width);
    }
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}

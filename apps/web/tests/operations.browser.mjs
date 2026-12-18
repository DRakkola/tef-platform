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
  const start = now.slice(0, 8) + "01";
  const weights = [2, 4, 3, 7, 6, 5, 10, 7, 4, 3, 2, 6, 4, 8, 3, 5, 8, 6];
  const weight = weights.reduce((sum, n) => n + sum, 0);
  const daily = Object.fromEntries(
    weights.map((v, i) => [
      new Date(Date.parse(start) + i * 86400000).toISOString().slice(0, 10),
      {
        student: (4 * weights[(i + 4) % 18]) / weight,
        admin: (2 * v) / weight,
        other: (0.43 * weights[(i + 1) % 18]) / weight,
        incomplete: 0,
        attempts: Math.round((v * 123) / weight),
      },
    ]),
  );
  const fixtures = {
    trend: {
      daily,
      previous: {
        student: 3.25,
        admin: 2.35,
        other: 0.35,
        incomplete: 0,
        attempts: 95,
      },
    },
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
        missing: 0,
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
      total: 18,
      usd: 6.43,
      incomplete: 0,
      trend: Object.entries(daily).map(([date, v]) => [
        date,
        v.student + v.admin + v.other,
      ]),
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
    tickets: [
      "Accès aux corrections",
      "Abonnement en attente",
      "Microphone indisponible",
    ].map((subject, i) => ({
      id: example + i,
      subject,
      status: ["open", "in_progress", "waiting_user"][i],
      priority: ["urgent", "medium", "low"][i],
      category: ["Exercices", "Paiements", "Audio"][i],
      internal_notes: null,
      created_at: now,
      description: "Exemple de demande de support.",
    })),
    entries: {
      items: [
        {
          kind: "monthly",
          reference: "test.01",
          label: "Hébergement",
          day: start,
          amount: 7,
          currency: "USD",
          rate: 1,
        },
      ],
      total: 1,
    },
    cohorts: [],
    invitations: [],
    health: {
      subsystems: [
        ...[
          "api_core",
          "database_postgresql",
          "redis_cache",
          "celery_workers",
          "payment_gateway",
        ].map((name, i) => ({
          name,
          status: i === 3 ? "degraded" : "healthy",
          latency_ms: 4 + i * 11,
          message: null,
          last_checked_at: now,
        })),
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
    if (path.endsWith("/support/tickets")) {
      const params = new URL(route.request().url()).searchParams;
      const status = params.get("status");
      const offset = Number(params.get("offset"));
      return route.fulfill({
        json: fixtures.tickets
          .filter((ticket) => !status || ticket.status === status)
          .slice(offset, offset + Number(params.get("limit"))),
      });
    }
    if (
      path.includes("/support/tickets/") &&
      route.request().method() === "PATCH"
    ) {
      const ticket = fixtures.tickets.find((item) =>
        path.endsWith("/" + item.id),
      );
      Object.assign(ticket, route.request().postDataJSON());
      return route.fulfill({ json: ticket });
    }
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
    "support",
  ]) {
    await page.goto(
      (process.env.QA_URL || "http://127.0.0.1:5283") +
        "/admin" +
        (route ? "/" + route : ""),
    );
    await page.setViewportSize({ width: 1440, height: 900 });
    if (route === "support") {
      await page.getByText("Accès aux corrections").click();
      await page.getByLabel("Notes internes").fill("À revoir");
      assert.ok(
        await page.getByText("Enregistrer les modifications").isEnabled(),
      );
      await page.waitForTimeout(300);
      await page.screenshot({ path: dir + "/triage.png" });
      await page.getByText("Enregistrer les modifications").click();
      await page.getByText(/Modifications enregistrées/).waitFor();
      assert.equal(fixtures.tickets[0].internal_notes, "À revoir");
      await page.getByRole("button", { name: "Fermé", exact: true }).click();
      await page.getByText("Aucun résultat pour cette sélection.").waitFor();
      await page.getByRole("button", { name: "En cours", exact: true }).click();
      await page.getByRole("button", { name: "Tous", exact: true }).click();
    } else
      await page.getByText("Alpha fermée", { exact: true }).first().waitFor();
    if (!route) {
      await page.getByRole("heading", { name: "Coûts de l’IA" }).waitFor();
      await page.locator(".admin-bar").first().waitFor();
      await page.mouse.move(0, 0);
    }
    if (route === "forecast") {
      await page.getByLabel("USD pour 1 EUR").fill("1.1");
      await page.getByText("Projection mensuelle").waitFor();
      await page.getByRole("tab", { name: "Croissance" }).click();
      await page.getByLabel("Inscriptions par mois").fill("3");
      await page.getByRole("tab", { name: "Scénario", exact: true }).click();
    }
    if (route === "access") {
      await page.getByText("eleve@example.test").click();
      await page.getByText("Solde et historique").waitFor();
      await page.getByText("Voir les coûts détaillés").waitFor();
      await page.waitForTimeout(300);
      await page.screenshot({ path: dir + "/balances.png" });
      await page.keyboard.press("Escape");
      await page
        .getByRole("button", { name: "Actions pour eleve@example.test" })
        .click();
      await page.getByText("Suspendre l’IA", { exact: true }).click();
      await page.getByRole("alertdialog").waitFor();
      await page.keyboard.press("Escape");
    }
    if (route === "usage") {
      await page.getByText("Journal des appels").waitFor();
      await page.getByLabel("Détail de l’appel writing").click();
      await page.getByText("input 245").waitFor();
      await page.keyboard.press("Escape");
      await page
        .getByRole("button", { name: "Administration", exact: true })
        .click();
      assert.equal(new URL(page.url()).searchParams.get("category"), "admin");
      await page.getByRole("button", { name: "Tous", exact: true }).click();
      await page.getByText("Journal des appels").waitFor();
    }
    if (route === "expenses") {
      await page.getByText("Ajouter une opération").click();
      await page.getByLabel("Libellé").fill("Test");
      await page.getByText("Fermer la saisie").click();
      await page.getByText("Importer un CSV").click();
      await page.getByLabel(/Importer les totaux/).waitFor();
      await page.getByText("Importer un CSV").click();
    }
    if (route === "services") {
      await page.getByText("ai_provider").waitFor();
      const toggle = page.getByRole("button", { name: "Toute l’IA" });
      await toggle.click();
      assert.equal(await toggle.getAttribute("aria-pressed"), "false");
      await page
        .getByRole("button", { name: "Appliquer les réglages" })
        .click();
      await page.getByRole("alertdialog").waitFor();
      await page.keyboard.press("Escape");
      await toggle.click();
    }
    if (!route) {
      await page.setViewportSize({ width: 1440, height: 1024 });
      await page.locator(".admin-bar").nth(4).focus();
      assert.notEqual(
        await page
          .locator(".admin-bar")
          .nth(4)
          .evaluate((el) => getComputedStyle(el).outlineStyle),
        "none",
      );
      await page.keyboard.press("ArrowRight");
      assert.equal(
        await page
          .locator(".admin-bar")
          .nth(5)
          .evaluate((el) => el === document.activeElement),
        true,
      );
      await page.keyboard.press("ArrowLeft");
      await page.getByRole("tooltip").waitFor();
      await page.screenshot({ path: dir + "/dashboard.png" });
      await page.keyboard.press("Escape");
      await page.getByRole("button", { name: "Rechercher une page" }).click();
      await page.getByLabel("Nom de la page").fill("prévi");
      await page.getByRole("dialog").getByText("Prévisions").waitFor();
      await page.keyboard.press("Escape");
      const field = page.getByLabel("Rechercher une formule");
      await field.fill("intensif");
      assert.equal(await page.locator(".admin-plan-table tbody tr").count(), 1);
      await field.fill("");
      await page.getByText("Trier", { exact: true }).click();
      await page.getByText("Effectif décroissant").click();
      await page.getByRole("combobox", { name: "Mesure par formule" }).click();
      await page.getByRole("option", { name: "Actifs IA" }).click();
      await page.getByRole("combobox", { name: "Mesure par formule" }).click();
      await page.getByRole("option", { name: "Élèves" }).click();
      const download = page.waitForEvent("download");
      await page.getByRole("button", { name: "Exporter" }).click();
      assert.match((await download).suggestedFilename(), /TEF-.*csv/);
      await page.getByText("Filtrer", { exact: true }).click();
      await page.getByText("30 jours", { exact: true }).click();
      await page
        .getByRole("button", { name: "Appliquer", exact: true })
        .click();
      await page.waitForFunction(() =>
        document.querySelector(".admin-dates")?.textContent.includes(
          new Date(Date.now() - 29 * 86400000).toLocaleDateString("fr-FR", {
            day: "numeric",
            month: "short",
            timeZone: "UTC",
          }),
        ),
      );
      await page.getByRole("heading", { name: "Coûts de l’IA" }).waitFor();
      await page.getByText("Filtrer", { exact: true }).click();
      await page.getByText("Ce mois", { exact: true }).click();
      await page
        .getByRole("button", { name: "Appliquer", exact: true })
        .click();
      await page.getByRole("heading", { name: "Coûts de l’IA" }).waitFor();
      await page.getByLabel("Basculer le menu").click();
      await page.locator('[data-collapsible="icon"]').first().waitFor();
      await page.getByLabel("Basculer le menu").click();
      await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
      await page.waitForTimeout(350);
      await page.screenshot({ path: dir + "/dark.png" });
      await page.emulateMedia({ colorScheme: "light" });
      await page.mouse.move(0, 0);
      await page.evaluate(() => window.scrollTo(0, 0));
    }
    if (route === "usage" || route === "forecast") {
      const bars = page.locator(".pilot-plot button");
      await bars.first().focus();
      await page.keyboard.press("ArrowRight");
      assert.equal(await bars.nth(1).getAttribute("aria-pressed"), "true");
      await page.keyboard.press("ArrowLeft");
    }
    if (route) {
      await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
      await page.waitForTimeout(300);
      await page.screenshot({
        path: dir + "/" + route + "-dark.png",
        fullPage: true,
      });
      await page.emulateMedia({ colorScheme: "light" });
    }
    await page.mouse.move(0, 0);
    await page.evaluate(() => {
      document.activeElement?.blur();
      window.scrollTo(0, 0);
    });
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
      if (width === 390 && route === "access") {
        await page.getByText("eleve@example.test").click();
        await page.getByText("Voir les coûts détaillés").waitFor();
        await page.waitForTimeout(300);
        await page.screenshot({ path: dir + "/balances390.png" });
        await page.keyboard.press("Escape");
        await page.getByRole("link", { name: "Phase et paiements" }).click();
        await page.getByLabel("Objectif Gemini mensuel ($)").waitFor();
        await page.screenshot({ path: dir + "/phase390.png", fullPage: true });
        await page
          .getByRole("link", { name: "Invitations", exact: true })
          .click();
        await page.getByText("Créer une invitation").waitFor();
        await page.screenshot({
          path: dir + "/invitations390.png",
          fullPage: true,
        });
      }
      if (!route && width === 390) {
        await page.getByLabel("Ouvrir le menu").click();
        await page.getByRole("dialog").getByText("Consommation IA").waitFor();
        await page.waitForTimeout(450);
        await page.screenshot({ path: dir + "/menu.png" });
        await page.keyboard.press("Escape");
        await page.getByRole("dialog").waitFor({ state: "hidden" });
      }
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
    await page
      .getByText(title, { exact: true })
      .filter({ visible: true })
      .first()
      .waitFor();
    if (!path.startsWith("/admin")) {
      assert.equal(await page.locator(".admin-workspace").count(), 0);
      assert.equal(
        await page.evaluate(() =>
          getComputedStyle(document.documentElement).getPropertyValue(
            "--admin-blue",
          ),
        ),
        "",
      );
    }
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
  guest = false;
  const empty = { student: 0, admin: 0, other: 0, attempts: 0, incomplete: 0 };
  fixtures.trend = { daily: {}, previous: empty };
  for (const key of [
    "attempts",
    "direct",
    "other",
    "admin",
    "spend",
    "calculated",
  ])
    fixtures.summary.totals[key] = 0;
  await page.goto(base + "/admin");
  await page.getByText("Aucun appel IA sur cette période.").waitFor();
  await page.screenshot({ path: dir + "/empty.png" });
  await page.route(
    "**/api/v1/admin/operations/trend?*",
    (r) => r.fulfill({ status: 503, json: { detail: "fixture" } }),
    { times: 1 },
  );
  await page.reload();
  await page.getByText("Historique indisponible.", { exact: false }).waitFor();
  await page.getByRole("button", { name: "Réessayer" }).click();
  await page.getByText("Aucun appel IA sur cette période.").waitFor();
  await page.getByLabel("Accéder aux invitations").click();
  await page.waitForFunction(
    () => document.activeElement?.id === "invitations",
  );
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}

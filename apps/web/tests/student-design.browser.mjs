import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import path from "node:path";
import ts from "typescript";
import { chromium } from "playwright";

// Local fixtures only: never create real student activity, bookings, or payments.
const source = await readFile(
  new URL("./fixtures/learningJourney.ts", import.meta.url),
  "utf8",
);
const { journey, access } = await import(
  `data:text/javascript;base64,${Buffer.from(ts.transpile(source, { module: ts.ModuleKind.ESNext })).toString("base64")}`
);
const base = process.env.STUDENT_DESIGN_QA_URL || "http://localhost:5173";
const colorScheme =
  process.env.STUDENT_DESIGN_QA_THEME === "dark" ? "dark" : "light";
const output = path.resolve(
  process.env.STUDENT_DESIGN_QA_OUTPUT || "test-results/student-design",
  colorScheme,
);
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  headless: true,
  channel: process.env.PLAYWRIGHT_CHANNEL || "msedge",
});
try {
  for (const width of [1440, 390, 320]) {
    const context = await browser.newContext({
      viewport: { width, height: 1000 },
      colorScheme,
    });
    const page = await context.newPage();
    page.setDefaultTimeout(12000);
    const errors = [];
    const fontRequests = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("request", (request) => {
      if (
        request.url().includes("plus-jakarta-sans-") &&
        request.url().includes("woff2")
      )
        fontRequests.push(request.url());
    });
    await page.route("**/api/v1/**", async (route) => {
      const url = new URL(route.request().url());
      let data = { items: [], total: 0, page: 1, page_size: 20 };
      let status = 200;
      if (url.pathname.endsWith("/auth/me"))
        data = {
          id: "fixture-user",
          email: "student@example.test",
          role: "student",
          first_name: "Camille",
          last_name: "Fixture",
          target_level: "B2",
          target_exam: "TEF Canada",
          is_verified: true,
        };
      else if (url.pathname.endsWith("/journey")) data = journey;
      else if (url.pathname.includes("/notifications"))
        data = { items: [], total: 0, unread_count: 0 };
      else if (url.pathname.includes("/access/"))
        data = {
          ...access,
          feature: "ai_speaking",
          allowed: false,
          enabled: false,
        };
      else if (url.pathname.endsWith("/writing/tasks"))
        data = [
          {
            id: "11111111-1111-4111-8111-111111111111",
            title: "Défendre une initiative locale",
            task_type: "section_b",
            min_words: 200,
            max_words: 250,
            duration_minutes: 35,
            target_level: "B2",
          },
        ];
      else if (url.pathname.endsWith("/onboarding"))
        data = {
          target_level: "B2",
          target_date: null,
          daily_minutes_available: 30,
          timezone: "Africa/Tunis",
          native_language: null,
          learning_preferences: {},
        };
      else if (url.pathname.endsWith("/learning/packages"))
        data = {
          starter_daily_questions: 10,
          starter_monthly_simulations: 1,
          prep_ai_credits: 20,
          writing_credit_cost: 1,
          speaking_credit_cost: 2,
          paid_packages_available: false,
          referrals_available: false,
        };
      else if (url.pathname.endsWith("/billing/products")) data = [];
      else if (url.pathname.endsWith("/analytics/feedback")) {
        status = 503;
        data = { error: { message: "Fixture unavailable" } };
      } else if (
        !url.pathname.endsWith("/evidence") &&
        !url.pathname.endsWith("/reviews")
      ) {
        status = 503;
        data = { error: { message: "Fixture unavailable" } };
      }
      await route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(data),
      });
    });
    for (const [route, heading] of [
      ["/dashboard", "Aujourd’hui"],
      ["/practice", "Pratiquer"],
      ["/progress", "Ma progression"],
      ["/writing", "Atelier d’écriture"],
      ["/speaking", "Expression orale"],
      ["/onboarding", "Votre objectif et votre rythme"],
      ["/practice/reviews", "Revoir mes erreurs"],
      ["/pricing", "Les formules TEF"],
    ]) {
      await page.goto(`${base}${route}`, { waitUntil: "networkidle" });
      await page
        .getByRole("heading", { level: 1, name: heading, exact: true })
        .waitFor();
      await page
        .locator('[aria-label="Chargement de votre parcours"]')
        .waitFor({ state: "detached" });
      const geometry = await page.evaluate(() => ({
        viewport: innerWidth,
        content: document.documentElement.scrollWidth,
        primary: getComputedStyle(document.documentElement)
          .getPropertyValue("--primary")
          .trim(),
        font: getComputedStyle(document.body).fontFamily,
      }));
      assert.ok(
        geometry.content <= width + 1,
        `${route} overflow at ${width}: ${JSON.stringify(geometry)}`,
      );
      assert.equal(geometry.primary, "#c8102e");
      assert.match(geometry.font, /Plus Jakarta Sans Variable/);
      if (route === "/dashboard") {
        const nextAction = page.locator(".student-next-action");
        const primary = nextAction.getByRole("link", { name: /Continuer/ });
        assert.ok((await primary.boundingBox()).height >= 44);
        assert.equal(
          await nextAction.evaluate((card) => getComputedStyle(card).backgroundColor),
          colorScheme === "dark" ? "rgb(63, 29, 41)" : "rgb(252, 235, 239)",
        );
      }
      if (route === "/speaking")
        assert.equal(
          await page
            .getByRole("button", { name: "Préparer ma session", exact: true })
            .isDisabled(),
          true,
        );
      await page.screenshot({
        path: path.join(
          output,
          `${route.replaceAll("/", "-").slice(1)}-${width}.png`,
        ),
        fullPage: true,
      });
    }
    await page.goto(`${base}/dashboard`, { waitUntil: "networkidle" });
    if (width < 768) {
      await page
        .getByRole("button", { name: "Ouvrir ou fermer le panneau latéral" })
        .click();
      await page.getByRole("link", { name: "Pratique", exact: true }).click();
      await page.waitForURL("**/practice");
      await page.getByRole("dialog").waitFor({ state: "detached" });
    }
    await page.getByRole("button", { name: "Donner votre avis" }).click();
    await page
      .getByLabel("Votre message ou suggestion")
      .fill("Un retour de vérification, sans envoi réel.");
    await page.getByRole("button", { name: "Envoyer", exact: true }).click();
    await page.getByText("Message non envoyé", { exact: true }).waitFor();
    assert.equal(
      await page.getByLabel("Votre message ou suggestion").inputValue(),
      "Un retour de vérification, sans envoi réel.",
    );
    assert.equal(
      await page
        .getByRole("dialog")
        .evaluate((element) => getComputedStyle(element).backgroundColor),
      colorScheme === "dark" ? "rgb(43, 37, 44)" : "rgb(255, 255, 255)",
    );
    await page.keyboard.press("Escape");
    await page.evaluate(() => document.fonts.ready);
    assert.ok(
      fontRequests.length > 0,
      "Plus Jakarta Sans must load from self-hosted files",
    );
    assert.ok(
      fontRequests.every((url) => new URL(url).origin === new URL(base).origin),
    );
    assert.deepEqual(errors, []);
    console.log(
      JSON.stringify({
        width,
        colorScheme,
        pages: 8,
        noOverflow: true,
        font: "Plus Jakarta Sans Variable, self-hosted",
        unavailableSpeakingDisabled: true,
        unsentFeedbackPreserved: true,
        browserErrors: errors,
      }),
    );
    await context.close();
  }
} finally {
  await browser.close();
}

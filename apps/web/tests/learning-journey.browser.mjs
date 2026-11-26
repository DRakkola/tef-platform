import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import path from "node:path";
import ts from "typescript";
import { chromium } from "playwright";

// All identity, learning content, writes, and commercial access are local fixtures.
const fixtureSource = await readFile(
  new URL("./fixtures/learningJourney.ts", import.meta.url),
  "utf8",
);
const fixtureCode = ts.transpile(fixtureSource, {
  module: ts.ModuleKind.ESNext,
});
const { ids, access, journey, session } = await import(
  `data:text/javascript;base64,${Buffer.from(fixtureCode).toString("base64")}`
);
const base = process.env.LEARNING_QA_URL || "http://localhost:5173";
const output =
  process.env.LEARNING_QA_OUTPUT ||
  path.resolve("test-results/learning-journey");
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  headless: true,
  channel: process.env.PLAYWRIGHT_CHANNEL || "msedge",
});
try {
  for (const viewport of [
    { width: 1440, height: 1000 },
    { width: 390, height: 844 },
  ]) {
    const context = await browser.newContext({ viewport });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    let state = structuredClone(session),
      failSave = true,
      failGoals = true,
      confirmations = 0,
      goalCompletions = 0;
    await page.route("**/api/v1/**", async (route) => {
      const request = route.request(),
        url = new URL(request.url()),
        method = request.method(),
        pathname = url.pathname;
      let data = { items: [], total: 0 },
        status = 200;
      if (pathname.endsWith("/auth/me"))
        data = {
          id: "fixture-student",
          email: "student@example.test",
          role: "student",
          first_name: "Camille",
          last_name: "Fixture",
          is_verified: true,
        };
      else if (pathname.endsWith("/journey")) data = journey;
      else if (pathname.includes("/notifications"))
        data = { items: [], total: 0, unread_count: 0 };
      else if (pathname.endsWith("/practice-sessions")) {
        data = state;
        status = 201;
      } else if (pathname.endsWith("/answers")) {
        if (failSave) {
          failSave = false;
          status = 503;
          data = { error: { code: "UNAVAILABLE", message: "Réessayez" } };
        } else {
          state = {
            ...state,
            status: "completed",
            answered_count: 1,
            items: [
              {
                ...state.items[0],
                answered: true,
                result: {
                  id: "saved",
                  exercise_id: ids.exercise,
                  is_correct: true,
                  points_awarded: 1,
                  correct_answer: "48 heures avant",
                  explanation: "Le document indique ce délai.",
                  user_response: "48 heures avant",
                },
              },
            ],
          };
          data = state;
        }
      } else if (pathname.includes("/practice-sessions/")) data = state;
      else if (pathname.includes("/practice-attempts/")) data = state.items[0];
      else if (pathname.endsWith("/onboarding/complete")) {
        goalCompletions++;
        status = 204;
      } else if (pathname.endsWith("/onboarding")) {
        if (method === "PUT" && failGoals) {
          status = 503;
          failGoals = false;
          data = { error: { code: "UNAVAILABLE", message: "Réessayez" } };
        } else
          data = {
            target_level: "B2",
            target_date: null,
            daily_minutes_available: 30,
            timezone: "Africa/Tunis",
            native_language: null,
            learning_preferences: {},
          };
      } else if (pathname.includes("/access/"))
        data = {
          ...access,
          feature: "ai_writing",
          remaining: 0,
          credit_cost: 1,
          credit_balance: 5,
          requires_confirmation: true,
        };
      else if (pathname.endsWith("/automated-feedback")) {
        if (method === "POST") {
          assert.equal(request.postDataJSON().confirmed, true);
          confirmations++;
          data = {
            id: "job",
            feature: "ai_writing",
            entity_id: ids.exercise,
            status: "queued",
            error_code: null,
            result_id: null,
            updated_at: new Date().toISOString(),
          };
        } else data = null;
      } else if (pathname.endsWith("/evidence"))
        data = { items: [], total: 0, page: 1, page_size: 20 };
      else if (pathname.endsWith("/referrals"))
        data = {
          enabled: true,
          code: "fixture-referral",
          share_path: "/?ref=fixture-referral",
          monthly_cap: 20,
          reward_per_referral: 5,
          credits_earned_this_month: 5,
          items: [
            {
              id: "invitation",
              status: "credited",
              email_verified: true,
              diagnostic_completed: true,
              practice_days: 3,
              reward_credits: 5,
              rewarded_at: new Date().toISOString(),
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
        };
      if (status === 204) await route.fulfill({ status });
      else
        await route.fulfill({
          status,
          contentType: "application/json",
          body: JSON.stringify(data),
        });
    });
    await page.goto(`${base}/dashboard`);
    await page.getByText("Votre prochaine étape", { exact: true }).waitFor();
    assert.equal(
      await page.getByText("Pas encore évalué", { exact: true }).count(),
      3,
    );
    await page.screenshot({
      path: path.join(output, `today-${viewport.width}.png`),
      fullPage: true,
    });
    await page.getByRole("link", { name: "Continuer · 3 min" }).click();
    await page.getByRole("button", { name: "Commencer la pratique" }).click();
    await page.getByRole("radio", { name: "48 heures avant" }).click();
    await page.getByRole("button", { name: "Valider ma réponse" }).click();
    await page.getByText(/La réponse n’a pas été enregistrée/).waitFor();
    assert.equal(
      await page.getByRole("radio", { name: "48 heures avant" }).isChecked(),
      true,
    );
    await page.reload();
    assert.equal(
      await page.getByRole("radio", { name: "48 heures avant" }).isChecked(),
      true,
    );
    await page.getByRole("button", { name: "Valider ma réponse" }).click();
    await page.getByText("Bonne réponse", { exact: true }).waitFor();
    await page.screenshot({
      path: path.join(output, `practice-${viewport.width}.png`),
      fullPage: true,
    });
    await page.reload();
    await page.getByText("Bonne réponse", { exact: true }).waitFor();
    await page.goto(`${base}/onboarding`);
    await page
      .getByRole("button", { name: "Enregistrer mon objectif" })
      .click();
    await page
      .getByText(/Vos préférences n’ont pas été entièrement enregistrées/)
      .waitFor();
    assert.equal(goalCompletions, 0);
    await page.screenshot({
      path: path.join(output, `goal-recovery-${viewport.width}.png`),
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Enregistrer mon objectif" })
      .click();
    await page.waitForURL("**/dashboard");
    assert.equal(goalCompletions, 1);
    await page.goto(`${base}/progress`);
    await page.getByRole("tab", { name: "Expression orale" }).click();
    await page
      .getByRole("tabpanel")
      .getByText("Pas encore évalué", { exact: true })
      .waitFor();
    await page.screenshot({
      path: path.join(output, `progress-${viewport.width}.png`),
      fullPage: true,
    });
    await page.goto(`${base}/referrals`);
    await page.getByText("5/20 crédits gagnés ce mois-ci").waitFor();
    assert.match(
      await page.getByLabel("Lien à partager").inputValue(),
      /\?ref=fixture-referral$/,
    );
    await page.screenshot({
      path: path.join(output, `referrals-${viewport.width}.png`),
      fullPage: true,
    });
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth + 1,
      ),
      false,
    );
    assert.deepEqual(errors, []);
    console.log(
      JSON.stringify({
        viewport,
        savedPractice: true,
        interruptedSaveRecovery: true,
        goalsSavedOnlyAfterSuccess: true,
        unassessedSpeaking: true,
        noOverflow: true,
        confirmations,
      }),
    );
    await context.close();
  }
} finally {
  await browser.close();
}

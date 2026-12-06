import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

// Browser UX fixture only: every API request is intercepted; no live data is changed.
const base = process.env.DIAGNOSTIC_QA_URL || "http://127.0.0.1:5175";
const output =
  process.env.DIAGNOSTIC_QA_OUTPUT || path.resolve("test-results/diagnostic");

async function assertAccountControlRadius(page) {
  const radii = await page
    .locator('[data-slot="tabs-list"], [data-slot="tabs-trigger"], [data-slot="input"], [data-slot="select-trigger"]')
    .evaluateAll((controls) => controls.map((control) => getComputedStyle(control).borderRadius));
  assert(radii.length >= 5);
  assert.deepEqual([...new Set(radii)], ["9999px"]);
}

await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  headless: true,
  channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
});
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const answers = new Set();
  let starts = 0;
  let claims = 0;
  let registrations = 0;
  const expires = new Date(Date.now() + 86400000).toISOString();
  const attempt = "11111111-1111-4111-8111-111111111111";
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="180" viewBox="0 0 600 180"><rect width="600" height="180" fill="#f3f4f6"/><text x="32" y="64" font-family="sans-serif" font-size="24" fill="#111827">Annulation sans frais</text><text x="32" y="112" font-family="sans-serif" font-size="22" fill="#374151">Préavis minimum : 48 heures</text></svg>';
  await page.route("https://assets.example.test/**", (route) =>
    route.fulfill({ contentType: "image/svg+xml", body: svg }),
  );
  // Exercise backend signup without contacting a live identity service.
  await page.route("**/auth/v1/**", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ error: "auth_fixture_unavailable" }),
    }),
  );
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const authenticated = (await req.headerValue("cookie"))?.includes(
      "diagnostic_fixture=1",
    );
    let data = {};
    let status = 200;
    let headers;
    if (url.pathname.endsWith("/auth/me")) {
      if (authenticated) {
        data = {
          id: "browser-student",
          email: "fixture@example.test",
          role: "student",
          is_active: true,
        };
      } else {
        status = 401;
      }
    } else if (url.pathname.endsWith("/auth/register")) {
      registrations += 1;
      headers = {
        "set-cookie": "diagnostic_fixture=1; Path=/; HttpOnly; SameSite=Lax",
      };
      data = {
        access_token: "diagnostic-browser-fixture",
        user: {
          id: "browser-student",
          email: "fixture@example.test",
          role: "student",
          is_active: true,
        },
      };
    } else if (url.pathname.endsWith("/guest/claim")) {
      claims += 1;
      data = {
        claimed: true,
        outcome: "transferred_completed",
        attempt_id: attempt,
        has_results: true,
      };
    } else if (url.pathname.endsWith("/guest/diagnostic"))
      data = {
        assessment_id: "assessment-fixture",
        title: "Votre premier diagnostic de lecture",
        min_items: 10,
        max_items: 15,
        estimated_completion_time_minutes: 15,
        resume_window_hours: 24,
        retake_interval_days: 7,
        active_attempt_id: starts && answers.size < 10 ? attempt : null,
      };
    else if (url.pathname.endsWith("/guest/session"))
      data = { expires_at: expires };
    else if (url.pathname.endsWith("/diagnostic/attempts")) {
      starts += 1;
      data = { id: attempt, expires_at: expires };
    } else if (url.pathname.endsWith("/next")) {
      const i = answers.size;
      data = {
        finished: i >= 10,
        order_index: i,
        expires_at: expires,
        progress: {
          answered_count: i,
          delivered_count: Math.min(i + 1, 10),
          min_items: 10,
          max_items: 15,
        },
        question:
          i >= 10
            ? null
            : {
                id: `question-${i}`,
                prompt:
                  "Quel délai faut-il respecter pour annuler sans frais ?",
                instructions: "Choisissez une seule réponse.",
                options: [
                  {
                    id: `option-a-${i}`,
                    content: "48 heures avant la réservation.",
                    order_index: 0,
                  },
                  {
                    id: `option-b-${i}`,
                    content: "Le jour de la réservation.",
                    order_index: 1,
                  },
                ],
                stimulus: {
                  id: "document-fixture",
                  title: "",
                  content_text: null,
                  student_presentation: {
                    version: "tef.stimulus.presentation.v1.0.0",
                    format: "GFM",
                    document_type: "SERVICE_NOTICE",
                    markdown:
                      "## Informations de réservation\n\nToute annulation doit être signalée avant la date prévue.\n\n![Conditions d’annulation](assets/notice.svg)\n\n| Modification | Conditions |\n| --- | --- |\n| Annulation | Préavis de 48 heures |\n| Report | Selon les disponibilités |",
                    source_block_ids: [],
                    gap_tokens: [],
                    asset_refs: [{ id: "notice", revision: 1 }],
                    data_basis: "SOURCE_TEXT",
                  },
                },
              },
      };
    } else if (url.pathname.includes("/answers/")) {
      answers.add(url.pathname.split("/").at(-1));
      data = { id: "answer-fixture" };
    } else if (url.pathname.endsWith("/assets"))
      data = {
        items: [
          {
            path: "assets/notice.svg",
            url: "https://assets.example.test/notice.svg",
            media_type: "image/svg+xml",
          },
        ],
        total: 1,
      };
    else if (url.pathname.endsWith("/submit"))
      data = {
        attempt_id: attempt,
        status: "submitted",
        completed: true,
        results_locked: !authenticated,
        results_require_account: !authenticated,
      };
    else if (url.pathname.endsWith("/results")) {
      if (!authenticated) {
        status = 403;
        data = {
          error: {
            code: "RESULTS_REQUIRE_ACCOUNT",
            message: "Create an account",
          },
        };
      } else
        data = {
          diagnostic: {
            complete: true,
            answered_count: 10,
            minimum_answers: 10,
            estimated_level_label: "B1 estimé en compréhension écrite",
            retake_available_at: new Date(Date.now() + 604800000).toISOString(),
            assessed_skills: [
              {
                skill_id: "skill-fixture",
                name: "Identifier un délai",
                question_count: 2,
                independent_documents: 2,
                percentage: 50,
                evidence_label: "Signal préliminaire",
              },
            ],
          },
          strengths: [],
          weaknesses: ["Identifier un délai (50%)"],
          mistakes: [
            {
              question_id: "question-1",
              prompt: "Quel délai faut-il respecter ?",
              user_answer: "Le jour même",
              correct_answer: "48 heures avant",
              explanation: "Le préavis est indiqué dans les conditions.",
            },
          ],
          recommended_exercises: [
            {
              id: "exercise-fixture",
              title: "Comprendre les délais et les conditions",
              reason: "Précisez ce premier signal avec un autre document.",
            },
          ],
          disclaimer:
            "Estimation indicative interne, sans valeur de certification officielle.",
        };
    }
    await route.fulfill({
      status,
      headers,
      contentType: "application/json",
      body: JSON.stringify(data),
    });
  });
  await page.goto(base);
  await page
    .getByRole("heading", { name: /Un objectif TEF\./ })
    .waitFor();
  await page.screenshot({
    path: path.join(output, "landing-desktop.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(output, "landing-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Landing page overflows on mobile",
  );
  await page.getByRole("button", { name: "Ouvrir le menu" }).click();
  await page.getByRole("menuitem", { name: "Se connecter", exact: true }).click();
  await page
    .getByRole("heading", { name: "Se connecter", level: 1 })
    .waitFor();
  await assertAccountControlRadius(page);
  await page.screenshot({
    path: path.join(output, "login-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Login page overflows on mobile",
  );
  await page.goBack();
  await page
    .getByRole("link", { name: "Commencer mon diagnostic", exact: true })
    .first()
    .click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("button", { name: "Démarrer le diagnostic" }).click();
  await page.getByRole("article", { name: "Document de lecture" }).waitFor();
  await page
    .getByRole("img", { name: "Conditions d’annulation", exact: true })
    .waitFor();
  await page.screenshot({
    path: path.join(output, "reading-desktop.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(output, "reading-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Mobile viewport overflows",
  );
  await page.getByRole("radio").first().click();
  await page.getByRole("button", { name: "Valider et continuer" }).click();
  await page.getByText(/Question 2 ·/).waitFor();
  await page.reload();
  await page.getByText(/Question 2 ·/).waitFor();
  assert.equal(
    await page
      .getByRole("button", { name: "Valider et continuer" })
      .isDisabled(),
    true,
  );
  await page
    .getByRole("link", { name: "Quitter et reprendre plus tard" })
    .click();
  await page.getByRole("button", { name: "Reprendre mon diagnostic" }).click();
  for (let i = 1; i < 10; i++) {
    await page.getByText(new RegExp(`Question ${i + 1} ·`)).waitFor();
    await page.getByRole("radio").first().click();
    await page.getByRole("button", { name: "Valider et continuer" }).click();
  }
  await page.getByRole("link", { name: "Voir le résultat" }).click();
  await page
    .getByRole("heading", {
      name: "Créez un compte pour débloquer vos résultats",
    })
    .waitFor();
  assert(
    (
      await page
        .getByRole("link", { name: "Créer un compte gratuit" })
        .getAttribute("href")
    ).includes("next=%2Fdiagnostic%2F"),
  );
  await page.screenshot({
    path: path.join(output, "account-gate-mobile.png"),
    fullPage: true,
  });
  await page.getByRole("link", { name: "Créer un compte gratuit" }).click();
  await page.getByText("Diagnostic sauvegardé", { exact: true }).waitFor();
  await assertAccountControlRadius(page);
  await page.screenshot({
    path: path.join(output, "registration-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Registration page overflows on mobile",
  );
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({
    path: path.join(output, "registration-desktop.png"),
    fullPage: true,
  });
  await page.getByRole("tab", { name: "Connexion", exact: true }).click();
  assert.equal(
    new URL(page.url()).searchParams.get("next"),
    `/diagnostic/${attempt}/results`,
  );
  await page.getByRole("tab", { name: "Créer un compte", exact: true }).click();
  await page
    .getByLabel("Adresse courriel", { exact: true })
    .fill("fixture@example.test");
  await page
    .getByLabel("Mot de passe", { exact: true })
    .fill("BrowserFixturePassword123!");
  await page
    .getByRole("button", { name: "Créer mon compte", exact: true })
    .click();
  await page
    .getByRole("heading", { name: "B1 estimé en compréhension écrite" })
    .waitFor();
  assert.equal(
    await page
      .getByRole("link", { name: "Commencer cet exercice" })
      .getAttribute("href"),
    "/exercises/exercise-fixture",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(output, "results-mobile.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "Mobile results overflow",
  );
  assert.equal(answers.size, 10);
  assert.equal(starts, 1);
  assert.equal(registrations, 1);
  assert(claims > 0);
  assert.deepEqual(errors, []);
  console.log(
    JSON.stringify({
      result: "passed",
      answers: answers.size,
      starts,
      claims,
      registrations,
      screenshots: output,
    }),
  );
} finally {
  await browser.close();
}

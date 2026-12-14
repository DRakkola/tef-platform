import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

// All requests use fixtures; this browser check never changes live student data.
const base = process.env.ASSESSMENT_QA_URL || "http://127.0.0.1:5173";
const output =
  process.env.ASSESSMENT_QA_OUTPUT ||
  path.resolve("test-results/assessment-documents");
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  headless: true,
  channel: process.env.PLAYWRIGHT_CHANNEL || "msedge",
});
const graph =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 200"><rect width="480" height="200" fill="#f5f5f5"/><path d="M45 25V165H450" fill="none" stroke="#6b7280" stroke-width="2"/><path d="M65 145L155 115L245 125L335 70L425 40" fill="none" stroke="#2563eb" stroke-width="4"/><text x="60" y="190" font-family="sans-serif" font-size="14">Janvier</text><text x="375" y="190" font-family="sans-serif" font-size="14">Mai</text></svg>';
const documents = "ABCD".split("").map((letter) => ({
  id: `document-${letter}`,
  title: "",
  display_label: `Document ${letter}`,
  modality: "reading",
  content_text: `## Document ${letter}`,
  images: [
    {
      asset: { id: `chart-${letter}`, revision: 1 },
      alt: `Graphique ${letter}`,
    },
  ],
}));
const comparisonDocuments = [
  {
    id: "comparison-text",
    title: "Document de lecture",
    modality: "reading",
    content_text:
      "Le musée présente la fréquentation de ses expositions entre janvier et mai. L’équipe souhaite comparer les tendances afin de préparer les prochaines visites.",
  },
  ...documents,
];
const baseQuestions = [
  "Quel graphique montre une hausse de la fréquentation ?",
  "Quel graphique montre une fréquentation stable ?",
].map((prompt, index) => ({
  id: `question-${index}`,
  prompt,
  document_group_id: "transport",
  documents: comparisonDocuments,
  section_id: "section",
  question_type: "single_choice",
  level: "B1",
  difficulty: 3,
  points: 1,
  order_index: index,
  options: "ABCD".split("").map((letter, position) => ({
    id: `option-${index}-${letter}`,
    content: `Document ${letter}`,
    order_index: position,
  })),
}));
try {
  for (const cloze of [false, true])
    for (const diagnostic of [true, false]) {
      const questions = baseQuestions.map((question, index) =>
        cloze
          ? {
              ...question,
              prompt: `Choisissez la solution du blanc ${index + 1}.`,
              question_set_id: "gaps:shared-exercise",
              documents: [
                {
                  id: "cloze-text",
                  title: "Texte à compléter",
                  modality: "reading",
                  content_text:
                    "Le musée ouvre [1]. Les visites guidées sont disponibles [2].",
                },
              ],
              options: (index === 0
                ? ["à 9 heures", "pendant", "chez", "sans"]
                : ["avec", "sur réservation", "par", "depuis"]
              ).map((content, position) => ({
                id: `option-${index}-${position}`,
                content,
                order_index: position,
              })),
            }
          : question,
      );
      const context = await browser.newContext({
        viewport: { width: 1440, height: 900 },
      });
      if (!diagnostic)
        await context.addInitScript(() =>
          localStorage.setItem("auth_token", "document-fixture"),
        );
      const page = await context.newPage();
      const errors = [];
      const answers = {};
      page.on("pageerror", (error) => errors.push(error.message));
      await page.route("https://assets.example.test/**", (route) => {
        const letter = route
          .request()
          .url()
          .match(/document-([A-D])/)[1];
        const curves = {
          A: "M65 40L155 70L245 95L335 120L425 145",
          B: "M65 145L155 120L245 95L335 70L425 40",
          C: "M65 95H425",
          D: "M65 145L245 40L425 145",
        };
        return route.fulfill({
          contentType: "image/svg+xml",
          body: graph.replace(
            "M65 145L155 115L245 125L335 70L425 40",
            curves[letter],
          ),
        });
      });
      await page.route("**/api/v1/**", async (route) => {
        const request = route.request();
        const pathname = new URL(request.url()).pathname;
        const attempt = {
          id: "documents",
          assessment_id: "exam",
          status: "started",
          remaining_seconds: 900,
          answers: [],
        };
        let data = {};
        if (pathname.endsWith("/auth/me"))
          data = {
            id: "student",
            email: "fixture@example.test",
            role: "student",
            is_active: true,
          };
        else if (pathname.endsWith("/next"))
          data =
            cloze && Object.keys(answers).length === questions.length
              ? {
                  finished: true,
                  progress: {
                    answered_count: 2,
                    delivered_count: 2,
                    min_items: 10,
                    max_items: 15,
                  },
                }
              : {
                  finished: false,
                  question:
                    questions.find((q) => !answers[q.id]) || questions[0],
                  questions,
                  saved_answers: answers,
                  order_index: cloze ? 0 : Object.keys(answers).length,
                  progress: {
                    answered_count: Object.keys(answers).length,
                    delivered_count: 2,
                    min_items: 10,
                    max_items: 15,
                  },
                  expires_at: "2026-12-13T13:00:00Z",
                };
        else if (pathname.endsWith("/submit"))
          data = {
            attempt_id: "documents",
            status: "submitted",
            completed: true,
            results_locked: true,
            results_require_account: true,
          };
        else if (pathname.endsWith("/assets"))
          data = {
            items: documents.map((document) => ({
              asset: document.images[0].asset,
              path: `assets/${document.id}.svg`,
              url: `https://assets.example.test/${document.id}.svg`,
              media_type: "image/svg+xml",
            })),
            total: documents.length,
          };
        else if (pathname.includes("/answers/")) {
          const questionId = pathname.split("/").at(-1);
          answers[questionId] = request.postDataJSON().selected_option_id;
          data = { selected_option_id: answers[questionId] };
        } else if (pathname.endsWith("/state"))
          data = {
            ...attempt,
            attempt_id: "documents",
            current_question_index: 0,
            server_time: new Date().toISOString(),
            is_expired: false,
            total_questions: 2,
            answered_count: Object.keys(answers).length,
            answers,
          };
        else if (pathname.endsWith("/attempts/documents")) data = attempt;
        else if (pathname.endsWith("/assessments/exam"))
          data = {
            id: "exam",
            title: "Compréhension écrite",
            assessment_type: "reading",
            duration_seconds: 900,
            navigation_policy: "free",
            sections: [
              { id: "section", title: "Lecture", order_index: 0, questions },
            ],
          };
        await route.fulfill({
          contentType: "application/json",
          body: JSON.stringify(data),
        });
      });
      await page.goto(
        `${base}/${diagnostic ? "diagnostic" : "attempts"}/documents`,
      );
      await page
        .getByRole("radiogroup", { name: questions[0].prompt, exact: true })
        .waitFor();
      assert.equal(await page.getByRole("radiogroup").count(), cloze ? 2 : 1);
      if (!cloze)
        await page.waitForFunction(() => {
          const images = [
            ...document.querySelectorAll('img[alt^="Graphique "]'),
          ];
          return (
            images.length === 4 &&
            images.every((image) => image.naturalWidth > 0)
          );
        });
      assert.equal(await page.getByRole("article").count(), cloze ? 1 : 5);
      const active = page.getByRole("radiogroup", {
        name: questions[cloze ? 1 : 0].prompt,
        exact: true,
      });
      await page.waitForFunction(() =>
        [...document.querySelectorAll('[role="radio"]')].some(
          (option) => !option.disabled,
        ),
      );
      const prefix = `${cloze ? "cloze" : "comparison"}-${diagnostic ? "diagnostic" : "exam"}`;
      const confirm = page.getByRole("button", {
        name: "Valider et continuer",
        exact: true,
      });
      if (diagnostic) {
        assert.equal(await confirm.count(), 1);
        assert.equal(await confirm.isDisabled(), true);
      }
      const viewports = [
        [1440, 900],
        [390, 844],
      ];
      if (diagnostic) viewports.push([1024, 768], [768, 820]);
      for (const [width, height] of viewports) {
        await page.setViewportSize({ width, height });
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({
          path: path.join(output, `${prefix}-${width}.png`),
          fullPage: true,
        });
        assert.ok(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        if (diagnostic && width >= 1024) {
          const action = await confirm.boundingBox();
          assert.ok(
            action && action.y + action.height <= height,
            "Confirmation fits without scrolling",
          );
          if (!cloze) {
            const lastChart = await page
              .getByRole("img", { name: "Graphique D" })
              .boundingBox();
            assert.ok(
              lastChart && lastChart.y + lastChart.height <= height,
              "All charts fit without scrolling",
            );
          }
        }
      }
      if (diagnostic && !cloze) {
        assert.equal(
          await page
            .getByRole("heading", { name: "Document A", exact: true })
            .count(),
          1,
        );
        await page.setViewportSize({ width: 390, height: 844 });
        await page.emulateMedia({
          colorScheme: "dark",
          reducedMotion: "reduce",
        });
        await page.waitForFunction(() =>
          document.documentElement.classList.contains("dark"),
        );
        const preview = page.getByRole("button", {
          name: /Agrandir l’illustration.*Graphique D/,
        });
        await preview.focus();
        await page.keyboard.press("Enter");
        await page.getByRole("dialog", { name: "Graphique D" }).waitFor();
        await page.screenshot({
          path: path.join(output, `${prefix}-390-preview-dark.png`),
        });
        await page.keyboard.press("Escape");
        await page.getByRole("dialog").waitFor({ state: "hidden" });
        assert.ok(
          await preview.evaluate(
            (element) => element === document.activeElement,
          ),
        );
      }
      const radios = active.getByRole("radio");
      await radios.first().focus();
      await page.keyboard.press("Space");
      await page.keyboard.press("ArrowRight");
      assert.equal(await radios.nth(1).getAttribute("aria-checked"), "true");
      if (diagnostic) {
        assert.deepEqual(answers, {});
        if (cloze) {
          assert.equal(await confirm.isDisabled(), true);
          await page
            .getByRole("radiogroup", { name: questions[0].prompt })
            .getByRole("radio")
            .first()
            .click();
        }
        await confirm.press("Enter");
        if (cloze) {
          await page.getByRole("link", { name: "Voir le résultat" }).waitFor();
          assert.deepEqual(answers, {
            "question-0": "option-0-0",
            "question-1": "option-1-1",
          });
        } else {
          await page
            .getByRole("radiogroup", { name: questions[1].prompt })
            .waitFor();
          assert.equal(
            await page.getByRole("radio").nth(1).getAttribute("aria-checked"),
            "false",
          );
        }
      } else if (!cloze) {
        await page
          .getByRole("button", { name: "Question suivante", exact: true })
          .click();
        await page
          .getByRole("radiogroup", { name: questions[1].prompt, exact: true })
          .waitFor();
        assert.equal(
          await page.getByRole("radio").nth(1).getAttribute("aria-checked"),
          "false",
        );
      }
      assert.deepEqual(errors, []);
      await context.close();
    }
  console.log(
    "Assessment and diagnostic document groups passed desktop and mobile browser checks.",
  );
} finally {
  await browser.close();
}

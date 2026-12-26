import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

// All identity, content, writes and audio are fixtures. No real student records are created.
const base = process.env.ASSESSMENT_QA_URL || "http://localhost:5173";
const output =
  process.env.ASSESSMENT_QA_OUTPUT ||
  path.resolve("test-results/student-assessment");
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
    localStorage.setItem("auth_token", "student-assessment-fixture"),
  );
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  let started = false,
    submitted = false,
    failSave = true,
    failSubmit = true;
  const answers = {};
  const actions = [];
  let cursor = 0;
  const startedAt = new Date().toISOString(),
    expiresAt = new Date(Date.now() + 1200000).toISOString();
  const questions = [
    {
      id: "q-reading",
      prompt: "Quand peut-on annuler sa réservation ?",
      stimulus: {
        id: "s-reading",
        title: "Conditions de réservation",
        modality: "reading",
        content_text:
          "Vous pouvez annuler votre réservation sans frais jusqu’à 48 heures avant votre arrivée.",
      },
      options: [
        {
          id: "o-reading",
          content: "Au moins 48 heures avant l’arrivée",
          order_index: 0,
        },
        {
          id: "o-other",
          content: "À tout moment après l’arrivée",
          order_index: 1,
        },
      ],
    },
    {
      id: "q-listening",
      prompt: "Quel changement est annoncé ?",
      stimulus: {
        id: "s-listening",
        title: "Annonce de transport",
        modality: "listening",
        content_text: "Écoutez l’annonce, puis répondez à la question.",
        media_url: `${base}/student-fixture.wav`,
        media_type: "audio/wav",
      },
      options: [
        { id: "o-listening", content: "Un changement de quai", order_index: 0 },
        { id: "o-other-listening", content: "Une annulation", order_index: 1 },
      ],
    },
  ].map((q, index) => ({
    ...q,
    section_id: "section",
    question_type: "single_choice",
    response_type: "single_choice",
    order_index: index,
    level: "B1",
    difficulty: 3,
    points: 1,
  }));
  const assessment = {
    id: "student-exam",
    title: "Compréhension du quotidien",
    description: "Entraînez-vous avec des documents écrits et sonores.",
    assessment_type: "mixed",
    duration_seconds: 1200,
    estimated_completion_time_minutes: 20,
    level: "B1",
    navigation_policy: "free",
    scoring_policy: "standard_points",
    section_count: 1,
    question_count: 2,
    total_points: 2,
    pass_percentage: 60,
    sections: [
      {
        id: "section",
        assessment_id: "student-exam",
        title: "Documents du quotidien",
        order_index: 0,
        questions,
      },
    ],
  };
  const attempt = () => ({
    id: "student-attempt",
    assessment_id: assessment.id,
    user_id: "fixture-student",
    student_id: "fixture-student",
    status: submitted ? "submitted" : "started",
    started_at: startedAt,
    expires_at: expiresAt,
    remaining_seconds: 1180,
    answers: Object.entries(answers).map(
      ([question_id, selected_option_id]) => ({
        id: question_id,
        question_id,
        selected_option_id,
      }),
    ),
  });
  const history = () =>
    submitted
      ? [
          {
            id: "student-attempt",
            assessment_id: assessment.id,
            title: assessment.title,
            assessment_type: "mixed",
            level: "B1",
            score_percentage: 100,
            estimated_level: "B1",
            passed: true,
            status: "submitted",
            started_at: startedAt,
            submitted_at: new Date().toISOString(),
          },
        ]
      : [];
  const wav = Buffer.alloc(44 + 16000);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(8000, 24);
  wav.writeUInt32LE(16000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(16000, 40);
  await page.route("**/student-fixture.wav", (route) =>
    route.fulfill({ contentType: "audio/wav", body: wav }),
  );
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request(),
      url = new URL(req.url()),
      pathname = url.pathname,
      method = req.method();
    let data = null,
      status = 200;
    if (pathname.endsWith("/auth/me"))
      data = {
        id: "fixture-student",
        email: "student@example.test",
        role: "student",
        first_name: "Camille",
        last_name: "Fixture",
      };
    else if (pathname.includes("/notifications"))
      data = { items: [], total: 0, unread_count: 0 };
    else if (pathname.endsWith("/assessments/me/history")) data = history();
    else if (pathname.endsWith("/assessments/me/recommendation")) data = null;
    else if (pathname.endsWith("/assessments/me/active-attempt"))
      data =
        started && !submitted
          ? {
              ...attempt(),
              title: assessment.title,
              assessment_type: "mixed",
              level: "B1",
              duration_seconds: 1200,
              total_questions: 2,
              answered_count: Object.keys(answers).length,
            }
          : null;
    else if (pathname.endsWith("/assessments"))
      data = { items: [assessment], total: 1, page: 1, page_size: 12 };
    else if (pathname.endsWith("/assessments/student-exam/access"))
      data = {allowed:true, quote_key:"test-quote",deadline:null,referral_cost:0,referral_balance:0,message:null,lines:[{component:"comprehension",reserved_units:1,unit:"activity",period_basis:"billing_period",duration_seconds:1200,source:"included",wallet_cost:0,wallet_balance:0,included_remaining:2,pack_remaining:0,referral_remaining:0,reset_at:null}]};
    else if (pathname.endsWith("/assessments/student-exam")) data = process.env.TEMPLATE_QA ? {...assessment,planned_question_count:2,sections:started?assessment.sections:[]} : assessment;
    else if (pathname.endsWith("/assessments/student-exam/attempts")) {
      started = true;
      actions.push("start");
      data = attempt();
      status = 201;
    } else if (pathname.endsWith("/attempts/student-attempt/state"))
      data = {
        ...attempt(),
        attempt_id: "student-attempt",
        current_question_index: cursor,
        server_time: new Date().toISOString(),
        is_expired: false,
        answers,
        total_questions: 2,
        answered_count: Object.keys(answers).length,
      };
    else if (pathname.endsWith("/attempts/student-attempt")) data = attempt();
    else if (pathname.includes("/answers/") && method === "PUT") {
      if (failSave) {
        failSave = false;
        status = 503;
        data = { error: { code: "UNAVAILABLE", message: "Réessayez" } };
        actions.push("save-failed");
      } else {
        const question_id = pathname.split("/").at(-1);
        answers[question_id] = req.postDataJSON().selected_option_id;
        data = { question_id, selected_option_id: answers[question_id] };
        actions.push("save-" + question_id);
      }
    } else if (pathname.endsWith("/navigation")) {
      const index = req.postDataJSON().question_index;
      assert.equal(index, cursor + 1);
      cursor = index;
      actions.push("advance");
      await route.fulfill({ status: 204 });
      return;
    } else if (pathname.endsWith("/submit")) {
      if (failSubmit) {
        failSubmit = false;
        status = 503;
        data = {
          error: {
            code: "UNAVAILABLE",
            message: "Service temporairement indisponible. Réessayez.",
          },
        };
        actions.push("submit-failed");
      } else {
        assert.equal(Object.keys(answers).length, 2);
        submitted = true;
        actions.push("submit-confirmed");
        data = { status: "submitted" };
      }
    } else if (pathname.endsWith("/results"))
      data = {
        ...attempt(),
        attempt_id: "student-attempt",
        submitted_at: new Date().toISOString(),
        score: {
          id: "fixture-score",
          total_points: 2,
          max_points: 2,
          percentage: 100,
          is_passed: true,
          estimated_level: "B1",
          skill_scores: {},
        },
        sections: assessment.sections.map((s) => ({
          ...s,
          questions: s.questions.map((q) => ({
            ...q,
            options: q.options.map((o, i) => ({ ...o, is_correct: i === 0 })),
            user_answer: {
              question_id: q.id,
              selected_option_id: answers[q.id],
              points_awarded: 1,
              is_correct: true,
            },
          })),
        })),
        strengths: [],
        weaknesses: [],
        mistakes: [],
        recommended_exercises: [],
        disclaimer:
          "Estimation d’entraînement, sans valeur de certification officielle.",
      };
    else if (pathname.endsWith("/readiness"))
      data = {
        student_id: "fixture-student",
        target_level: "B2",
        summary_gaps: [],
      };
    else if (pathname.endsWith("/daily-plan")) data = { tasks: [] };
    else data = {};
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(data),
    });
  });
  const capture = async (name) => {
    await page.screenshot({
      path: path.join(output, name + ".png"),
      fullPage: true,
    });
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      ),
      false,
      `Overflow: ${name}`,
    );
  };
  if (process.env.BILLING_QA) {
    page.setDefaultTimeout(15000);
    await page.route("**/api/v1/students/me/simulations/full/*", (route) => {
      const q = {
        allowed: true,
        quote_key: "a".repeat(64),
        quote_expires_at: new Date(Date.now() + 300000).toISOString(),
        deadline: new Date(Date.now() + 172800000).toISOString(),
        referral_cost: 0,
        referral_balance: 0,
        message: null,
        lines: ["comprehension", "writing_a", "writing_b", "speaking"].map(
          (component, i) => ({
            component,
            source: "included",
            wallet_cost: 0,
            wallet_balance: 0,
            included_remaining: i === 3 ? 600 : 2,
            pack_remaining: i === 3 ? 500 : 0,
            referral_remaining: 0,
            reset_at: null,
            duration_seconds: [6000, 1500, 2100, 900][i],
            period_basis: "billing_period",
            reserved_units: i === 3 ? 900 : 1,
            unit: i === 3 ? "seconds" : "activity",
          }),
        ),
      };
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(route.request().url().endsWith("active") ? null : q),
      });
    });
    for (const width of [1440, 390]) {
      await page.emulateMedia({
        colorScheme: width === 390 ? "dark" : "light",
        reducedMotion: "reduce",
      });
      await page.setViewportSize({ width, height: 900 });
      for (const full of [false, true]) {
        const name = (full ? "simulation" : "assessment") + "-" + width;
        await page.goto(
          base + (full ? "/simulations/full" : "/assessments/student-exam"),
        );
        const trigger = page.getByRole("button", {
          name: full ? /Vérifier mon accès/ : /Commencer l'évaluation/,
        });
        await trigger.focus();
        await page.keyboard.press("Enter");
        const dialog = page.getByRole("dialog");
        await dialog
          .getByText(
            full
              ? /600 s incluses par période d’abonnement \+ 300 s du pack/
              : /allocation incluse par période/,
          )
          .waitFor();
        await dialog
          .getByRole("button", {
            name: full ? /Confirmer et réserver/ : /Démarrer le chronomètre/,
          })
          .waitFor();
        await page.waitForTimeout(400);
        await capture(name);
        assert.equal(
          await dialog.evaluate((el) => el.scrollWidth > el.clientWidth + 1),
          false,
        );
        const confirm = dialog.getByRole("button", {
          name: full ? /Confirmer et réserver/ : /Démarrer le chronomètre/,
        });
        await confirm.focus();
        await confirm.scrollIntoViewIfNeeded();
        assert.equal(await confirm.isEnabled(), true);
        if (width === 390)
          await page.screenshot({
            path: path.join(output, name + "-actions.png"),
          });
        await page.keyboard.press("Escape");
        await dialog.waitFor({ state: "hidden" });
        assert.equal(
          await trigger.evaluate((el) => document.activeElement === el),
          true,
        );
        console.log(name, "OK");
      }
    }
    assert.equal(actions.length, 0);
    assert.equal(errors.length, 0, errors.join("\n"));
  } else if(process.env.TEMPLATE_QA){
    page.setDefaultTimeout(10000);
    await page.goto(base+"/assessments/student-exam");
    await page.getByText("Un test à composition variable").waitFor();
    assert.match(await page.getByTestId("assessment-summary-card").innerText(),/2\s*items/);
    for(const width of [1440,390]){
      await page.setViewportSize({width,height:900});
      await capture("preview-"+width);
    }
    await page.getByRole("button",{name:/Commencer l'évaluation/}).click();
    await page.getByText(/minutes pour répondre à 2 questions/).waitFor();
    await page.getByRole("button",{name:"Démarrer le chronomètre"}).click();
    await page.getByRole("radio",{name:/Au moins 48 heures/}).waitFor();
    await page.reload();
    await page.getByRole("radio",{name:/Au moins 48 heures/}).waitFor();
    for(const width of [390,1440]){
      await page.setViewportSize({width,height:900});
      await capture("attempt-"+width);
    }
    assert.deepEqual(actions.filter(a=>a==="start"),["start"]);
    assert.deepEqual(errors,[]);
    console.log("Generated test preview and resume passed");
  } else {
  await page.goto(base + "/assessments");
  await page
    .getByRole("heading", { name: "Compréhension du quotidien", exact: true })
    .waitFor();
  await capture("student-catalog-desktop");
  const search = page.getByRole("textbox", {
    name: "Rechercher une simulation",
  });
  await search.pressSequentially("quotidien", { delay: 75 });
  assert.equal(await search.inputValue(), "quotidien");
  assert.equal(
    await search.evaluate((input) => document.activeElement === input),
    true,
  );

  await page.getByRole("button", { name: "Consulter et démarrer" }).click();
  await page
    .getByRole("heading", { name: "Compréhension du quotidien", exact: true })
    .waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  await capture("student-details-mobile");
  await page
    .getByRole("button", {
      name: /Commencer l’évaluation|Commencer l'évaluation/,
    })
    .click();
  assert.equal(started, false);
  await page.getByRole("button", { name: "Démarrer le chronomètre" }).click();
  await page.waitForURL("**/attempts/student-attempt");
  await page.getByRole("radio", { name: /Au moins 48 heures/ }).click();
  await page
    .getByText("Erreur de sauvegarde")
    .filter({ visible: true })
    .waitFor();
  await page.getByRole("button", { name: "Réessayer", exact: true }).click();
  await page
    .getByText("Réponses sécurisées")
    .filter({ visible: true })
    .waitFor();
  await capture("student-reading-mobile");
  await page.getByRole("button", { name: "Question suivante" }).click();
  await page.locator("audio").waitFor();
  await page.getByRole("radio", { name: /Un changement de quai/ }).click();
  await page
    .getByText("Réponses sécurisées")
    .filter({ visible: true })
    .waitFor();
  await capture("student-listening-mobile");
  await page.reload();
  await page.getByRole("radio", { name: /Au moins 48 heures/ }).waitFor();
  assert.equal(
    await page
      .getByRole("radio", { name: /Au moins 48 heures/ })
      .getAttribute("aria-checked"),
    "true",
  );
  await page.setViewportSize({ width: 1440, height: 1000 });
  await capture("student-reading-desktop");
  await page
    .getByRole("button", { name: "Terminer l’épreuve", exact: true })
    .or(page.getByRole("button", { name: "Terminer l'épreuve", exact: true }))
    .click();
  await page.getByRole("button", { name: "Confirmer et soumettre" }).click();
  await page.getByText("Soumission non confirmée").waitFor();
  assert.equal(submitted, false);
  assert.match(page.url(), /attempts\/student-attempt$/);
  await page.getByRole("button", { name: "Confirmer et soumettre" }).click();
  await page.waitForURL("**/results");
  await page
    .getByRole("heading", { name: "Résultats de l'évaluation" })
    .waitFor();
  await capture("student-results-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture("student-results-mobile");
  await page.getByRole("button", { name: "Autres simulations" }).click();
  await page.getByText("Historique des évaluations").waitFor();
  await capture("student-catalog-mobile");
  assert.equal(errors.length, 0, errors.join("\n"));
  assert.equal(submitted, true);
  assessment.navigation_policy = "linear";
  submitted = false;
  started = false;
  for (const id of Object.keys(answers)) delete answers[id];
  await page.goto(base + "/assessments/student-exam");
  await page
    .getByRole("button", {
      name: /Commencer l’évaluation|Commencer l'évaluation/,
    })
    .click();
  await page.getByRole("button", { name: "Démarrer le chronomètre" }).click();
  await page.waitForURL("**/attempts/student-attempt");
  await page.getByRole("radio", { name: /Au moins 48 heures/ }).click();
  await page.getByRole("button", { name: "Question suivante" }).click();
  await page.getByRole("radio", { name: /Un changement de quai/ }).waitFor();
  await page.reload();
  await page.getByRole("radio", { name: /Un changement de quai/ }).waitFor();
  assert.equal(
    await page
      .getByRole("button", { name: "Question précédente" })
      .isDisabled(),
    true,
  );
  assert.equal(cursor, 1);
  await capture("student-linear-resume-mobile");
  assert.equal(errors.length, 0, errors.join("\n"));
  console.log(JSON.stringify({ actions, browserErrors: errors, output }));
  }
} finally {
  await browser.close();
}

import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const base = process.env.SPEAKING_QA_URL || "http://127.0.0.1:5186";
const output = process.env.SPEAKING_QA_OUTPUT || "test-results/speaking-voice";
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  channel: process.env.PLAYWRIGHT_CHANNEL || "msedge",
  args: [
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
  ],
});
const sessionId = "22222222-2222-4222-8222-222222222222";
const examId = "11111111-1111-4111-8111-111111111111";
const access = {
  allowed: true,
  unlimited: false,
  remaining: 1200,
  reset_at: null,
  timezone: "UTC",
  credit_cost: 0,
  credit_balance: 8,
  requires_confirmation: false,
  enabled: true,
  upgrade_path: "/billing",
  alternative_path: "/progress",
};
const score = {
  estimated_level: "B2",
  evidence_snapshot: {
    version: 2,
    progress: {
      baseline: { grammar: 51 },
      previous: { grammar: 57 },
      current: { grammar: 71 },
      same_task: { grammar: 54 },
      recurring: ["grammar"],
      priorities: [
        {
          area: "grammar",
          drill: "Racontez une difficulté au passé.",
          observation: "Accords",
        },
      ],
    },
    sections: [
      {
        title: "Atelier photo",
        level: "B2",
        summary: "Vos questions sont précises. Travaillez les temps du passé.",
        scenario_points: 2,
        ratings: {
          grammar: {
            score: 71,
            observation: "Attention à l’auxiliaire du verbe aller.",
            evidence: 2,
          },
        },
        strengths: ["Formules de politesse adaptées."],
        weaknesses: ["Choix de l’auxiliaire."],
        drills: ["Racontez trois déplacements au passé composé."],
        adjustments: [
          { points: 2, explanation: "Question sur l’annulation", evidence: 2 },
        ],
        turns: [
          {
            id: "example",
            number: 2,
            offset: 10,
            text: "Euh… j’ai allé au bureau. Comment annuler ?",
            uncertain: false,
          },
        ],
        corrections: [
          {
            quote: "j’ai allé",
            correction: "je suis allé",
            why: "Aller se conjugue avec être.",
            evidence: 2,
          },
        ],
      },
    ],
  },

  overall_score: 78,
  fluency: 82,
  vocabulary: 76,
  grammar: 71,
  coherence: 85,
  pronunciation: 76,
  strengths: ["Vous reformulez les renseignements avec précision."],
  weaknesses: ["Quelques hésitations sur les temps du passé."],
  recommendations: ["Pratiquez les questions indirectes."],
  detailed_feedback:
    "Pensez à varier vos connecteurs pour enchaîner les arguments.",
};
const errors = [];
try {
  for (const colorScheme of ["light", "dark"]) {
    const page = await browser.newPage({
      colorScheme,
      viewport: { width: 1440, height: 900 },
      reducedMotion: colorScheme === "dark" ? "reduce" : "no-preference",
    });
    page.setDefaultTimeout(8000);
    page.setDefaultNavigationTimeout(30000);
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    let status = "scheduled",
      state = "created",
      evaluation = false,
      connections = 0,
      socket,
      deadline,
      teacher = false,
      unavailable = false;
    const date = (secs) => new Date(Date.now() + secs * 1000).toISOString();
    function exam() {
      const isB = state.startsWith("section_b");
      return {
        id: examId,
        session_id: sessionId,
        state,
        active_section: isB ? "section_b" : "section_a",
        sections: [
          {
            id: "a",
            section_type: "section_a",
            target_duration_seconds: 300,
            state: state === "section_a_active" ? "active" : "pending",
            topic: "Un atelier de photographie à Montréal",
            prompt_context:
              "Atelier photo du Vieux-Montréal\n\nApprenez à composer vos photos en explorant les rues du quartier. Sorties en petit groupe le samedi, matériel disponible sur place.\n\nPour connaître les tarifs et les modalités d’inscription, appelez-nous.",
            expires_at: deadline,
            remaining_seconds: 300,
          },
          {
            id: "b",
            section_type: "section_b",
            target_duration_seconds: 600,
            state: state === "section_b_active" ? "active" : "pending",
            topic: "Une sortie en vélo avec un ami",
            prompt_context:
              "Une balade à vélo le long du canal. Départ dimanche à 10 heures.",
            expires_at: deadline,
            remaining_seconds: 600,
          },
        ],
      };
    }
    await page.routeWebSocket("**/speaking/ws/**", (ws) => {
      socket = ws;
      connections++;
      ws.onMessage((raw) => {
        if (teacher && JSON.parse(raw).action === "audio_chunk")
          errors.push("Human call sent audio on signaling socket");
      });
    });
    await page.route("**/api/v1/**", async (route) => {
      const path = new URL(route.request().url()).pathname;
      let data = { items: [], total: 0, page: 1, page_size: 20 };
      const session = () => ({
        id: sessionId,
        exam_id: teacher ? null : examId,
        session_type: teacher ? "teacher" : "ai",
        status,
        topic: "Expression orale",
        level: "B2",
        duration_minutes: 15,
        voice_mode: teacher ? null : evaluation ? "simulation" : "free",
        room_id: "qa",
        ice_servers: [],
        participants: [],
        can_replay: true,
        expires_at: deadline,
        evaluation: status === "completed" ? score : null,
      });
      if (path.endsWith("/auth/me"))
        data = {
          id: "qa",
          email: "student@example.test",
          first_name: "Camille",
          last_name: "Martin",
          role: "student",
          target_level: "B2",
          target_exam: "TEF Canada",
          is_verified: true,
        };
      else if (path.includes("/notifications"))
        data = { items: [], total: 0, unread_count: 0 };
      else if (path.endsWith("/access/ai_oral_practice"))
        data = {
          ...access,
          feature: "ai_oral_practice",
          allowed: !unavailable,
          enabled: !unavailable,
        };
      else if (path.endsWith("/access/ai_speaking"))
        data = {
          ...access,
          feature: "ai_speaking",
          credit_cost: 2,
          remaining: 0,
          requires_confirmation: true,
        };
      else if (path.endsWith("/speaking/catalog"))
        data = [
          {
            id: examId,
            title: "Entretien d’embauche",
            minutes: 15,
            target_level: "B2",
            section: "free",
            curated: true,
          },
        ];
      else if (path.includes("/speaking-scenarios/"))
        data = {
          id: examId,
          title: "Entretien d’embauche",
          document_title: "Centre culturel",
          document_content: "Vous postulez à un poste d’accueil.",
        };
      else if (path.endsWith("/speaking/progress"))
        data = score.evidence_snapshot.progress;
      else if (path.endsWith("/consent")) data = route.request().postDataJSON();
      else if (path.endsWith("/speaking/exams")) {
        evaluation = true;
        assert.equal(
          route.request().postDataJSON().confirm_credit_spend,
          false,
        );
        data = exam();
      } else if (path.endsWith("/speaking/sessions"))
        data =
          route.request().method() === "GET"
            ? { items: [], total: 0 }
            : session();
      else if (path.endsWith("/recordings")) data = { replay: false };
      else if (path.includes("/speaking/exams/")) {
        if (path.endsWith("section_a/complete")) state = "section_b_preparing";
        else if (path.endsWith("section_b/complete")) {
          state = "evaluating";
          status = "completed";
        } else if (path.endsWith("/start")) {
          state = path.includes("section_b")
            ? "section_b_active"
            : "section_a_active";
          status = "active";
          deadline = date(state === "section_a_active" ? 300 : 600);
        }
        data = exam();
      } else if (path.includes("/speaking/sessions/")) {
        if (path.endsWith("/start")) {
          assert.ok(!evaluation);
          status = "active";
          deadline = date(1200);
        }
        if (path.endsWith("/complete")) status = "completed";
        data = session();
      }
      await route.fulfill({ json: data });
    });
    const button = (name) => page.getByRole("button", { name, exact: true });
    async function capture(name, widths = [1440, 1024, 768, 390]) {
      for (const width of widths) {
        await page.setViewportSize({ width, height: width < 500 ? 844 : 900 });
        await page.evaluate(async () => {
          await document.fonts.ready;
          window.scrollTo(0, 0);
        });
        await page.waitForTimeout(250);
        assert.ok(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth + 1,
          ),
          name + " overflow " + width,
        );
        if (name === "exam" || name === "practice") {
          const geometry = await page.evaluate(() => {
            const label = document
              .querySelector('[data-slot="voice-session-status"]')
              .getBoundingClientRect();
            const controls = document.querySelector(
              '[data-slot="voice-controls"]',
            );
            return {
              label: label.bottom,
              footer: controls.closest("footer").getBoundingClientRect().top,
              sizes: [...controls.querySelectorAll("button")].map((el) =>
                Math.min(el.offsetHeight, el.offsetWidth),
              ),
            };
          });
          assert.ok(
            geometry.label <= geometry.footer,
            name + " status obscured at " + width,
          );
          assert.ok(geometry.sizes.every((size) => size >= 44));
        }
        await page.screenshot({
          path: output + "/" + colorScheme + "-" + name + "-" + width + ".png",
          fullPage: true,
        });
      }
    }
    const auth = button("Autoriser le microphone"),
      join = button("Rejoindre la session");
    async function enter() {
      const n = connections;
      await auth.click();
      await join.waitFor();
      assert.equal(connections, n);
      if (!teacher) await page.getByRole("checkbox").first().click();
      await join.click();
      await page.locator('[data-session-state="listening"]').waitFor();
      assert.equal(connections, n + 1);
    }
    try {
      await page.addInitScript(() => {
        const capture = navigator.mediaDevices.getUserMedia.bind(
          navigator.mediaDevices,
        );
        navigator.mediaDevices.getUserMedia = async (options) => {
          if (sessionStorage.getItem("denyMic"))
            throw new DOMException("Denied", "NotAllowedError");
          const stream = await capture(options);
          window.testStream = stream;
          return stream;
        };
      });
      unavailable = true;
      await page.goto(base + "/speaking");
      await button("Préparer ma session").waitFor();
      assert.ok(await button("Préparer ma session").isDisabled());
      unavailable = false;
      await page.reload();
      await button("Préparer ma session").waitFor();
      await page.getByText("Centre culturel").waitFor();
      await capture("launch");
      await page.locator("#style").click();
      await page.getByRole("option", { name: /Coach/ }).click();
      const grammar = page.getByRole("checkbox", { name: "Grammaire" });
      await page.getByText("Racontez une difficulté au passé.").waitFor();
      assert(await grammar.isChecked());
      await page.getByRole("checkbox", { name: "Interaction" }).focus();
      await page.keyboard.press("Space");
      assert(
        await page.getByRole("checkbox", { name: "Lexique" }).isDisabled(),
      );
      await capture("priorities");
      await button("Préparer ma session").click();
      await auth.waitFor();
      await capture("mic", [1440, 390]);
      await page.evaluate(() => sessionStorage.setItem("denyMic", "true"));
      await auth.click();
      await page.getByText("Comment réactiver votre microphone").waitFor();
      await page.evaluate(() => sessionStorage.removeItem("denyMic"));
      await enter();
      await page.getByRole("log").waitFor();
      assert.equal(await page.getByRole("textbox").count(), 0);
      socket.send(
        JSON.stringify({
          action: "transcript",
          role: "examiner",
          text: "Bonjour, comment puis-je vous aider ?",
        }),
      );
      socket.send(
        JSON.stringify({
          action: "transcript",
          role: "candidate",
          text: "Bonjour, je voudrais connaître les ",
        }),
      );
      socket.send(
        JSON.stringify({
          action: "transcript",
          role: "candidate",
          text: "tarifs de l’atelier.",
        }),
      );
      await page
        .getByText("Bonjour, je voudrais connaître les tarifs de l’atelier.", {
          exact: true,
        })
        .waitFor();
      await capture("practice");
      socket.send(
        JSON.stringify({ action: "voice_activity", status: "finished" }),
      );
      await page.locator('[data-session-state="thinking"]').waitFor();
      socket.send(
        JSON.stringify({
          action: "audio_chunk",
          data: Buffer.alloc(16000).toString("base64"),
        }),
      );
      await page.locator('[data-session-state="speaking"]').waitFor();
      socket.send(JSON.stringify({ action: "interrupted" }));
      await page.locator('[data-session-state="interrupted"]').waitFor();
      await socket.close();
      await page.locator('[data-session-state="reconnecting"]').waitFor();
      await page.locator('[data-session-state="listening"]').waitFor();
      assert.ok(
        await page
          .getByText(
            "Bonjour, je voudrais connaître les tarifs de l’atelier.",
            { exact: true },
          )
          .isVisible(),
      );
      await button("Voir le document").click();
      await button("Masquer le document").click();
      await button("Couper le micro").click();
      await page.getByText("Micro coupé", { exact: true }).waitFor();
      await button("Réactiver le micro").click();
      await button("Masquer la transcription").click();
      await page.getByText("Appuyer pour parler", { exact: true }).click();
      await page.keyboard.press("t");
      await button("Finir de parler (T)").waitFor();
      await page.keyboard.press("t");
      await button("Parler (T)").waitFor();
      await page.getByText("Mains libres", { exact: true }).click();
      await button("Quitter").focus();
      await page.keyboard.press("Enter");
      await page.getByRole("dialog").waitFor();
      await capture("leave", [390]);
      await page.keyboard.press("Escape");
      await page.getByRole("dialog").waitFor({ state: "hidden" });
      assert.ok(
        await button("Quitter").evaluate((el) => el === document.activeElement),
      );
      await page.reload();
      await enter();
      await page.getByRole("log").waitFor();
      await button("Terminer l'entretien").click();
      await page.getByText("Niveau estimé", { exact: true }).waitFor();
      assert.ok(
        await page.evaluate(() =>
          window.testStream
            .getTracks()
            .every((track) => track.readyState === "ended"),
        ),
      );
      await page.getByText("je suis allé", { exact: true }).waitFor();
      await page.getByText("Ma progression").waitFor();
      await capture("results");
      await button("Supprimer mes enregistrements").click();
      await button("Confirmer la suppression").click();
      await page.getByText(/Accès désactivé/).waitFor();
      assert.equal(await button("Charger l’extrait").count(), 0);
      status = "scheduled";
      deadline = undefined;
      await page.goto(base + "/speaking?mode=evaluation");
      await button("Préparer mon évaluation").waitFor();
      await capture("credits", [1440, 390]);
      await button("Préparer mon évaluation").click();
      await enter();
      assert.equal(await page.getByRole("log").count(), 0);
      await button("Passer à la Section B").waitFor();
      await capture("exam");
      await page.reload();
      await enter();
      assert.equal(await page.getByRole("log").count(), 0);
      await button("Afficher la transcription").click();
      await page.getByRole("log").waitFor();
      await button("Passer à la Section B").click();
      await button("Commencer la section B").waitFor();
      await capture("preparation", [1440, 390]);
      await button("Commencer la section B").click();
      await page.locator('[data-session-state="listening"]').waitFor();
      await button("Terminer l'épreuve").click();
      await page.getByText("Niveau estimé", { exact: true }).waitFor();
      status = "expired";
      await page.goto(base + "/speaking/sessions/" + sessionId);
      await page.getByText("Temps écoulé · Entretien terminé").waitFor();
      assert.equal(await auth.count(), 0);
      teacher = true;
      status = "active";
      await page.goto(base + "/speaking/" + sessionId);
      await auth.click();
      if (!teacher) await page.getByRole("checkbox").first().click();
      await join.click();
      await page.getByText("Professeur TEF", { exact: true }).waitFor();
      await page.waitForTimeout(500);
      assert.equal(
        await page.locator('[data-slot="voice-session"]').count(),
        0,
      );
      await page.goto(base + "/");
      await page.locator("canvas").first().waitFor({ state: "attached" });
      console.log(colorScheme, "complete");
    } catch (e) {
      console.log(page.url(), await page.locator("body").innerText(), errors);
      throw e;
    } finally {
      await page.close();
    }
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}

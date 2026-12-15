import { chromium } from "playwright";
import assert from "node:assert/strict";
import { readFile, mkdir } from "node:fs/promises";
import ts from "typescript";

const raw = await readFile(
  new URL("./fixtures/learningJourney.ts", import.meta.url),
  "utf8",
);
const { journey } = await import(
  "data:text/javascript;base64," +
    Buffer.from(ts.transpile(raw, { module: ts.ModuleKind.ESNext })).toString(
      "base64",
    )
);
const base = process.env.LEARNING_QA_URL || "http://localhost:5173";
const out = process.env.LEARNING_QA_OUTPUT || "test-results/unified";
await mkdir(out, { recursive: true });
const band = {
  band: "B1",
  source: "Simulation orale A + B",
  recorded_at: "2026-12-05T09:00:00Z",
  path: "/speaking/sessions/1",
};
const priority = {
  id: "cc6e4b61-b15b-4ccc-910e-460fa690b284",
  modality: "speaking",
  name: "Hypothèse avec si",
  reason: "Difficulté récurrente",
  area: "grammar",
  drill: "Imaginez deux situations irréelles avec si et proposez une solution.",
  completed_at: null,
  outcome: null,
};
const modalities = ["reading", "listening", "writing", "speaking"].map(
  (modality, i) => ({
    modality,
    current:
      i === 3
        ? band
        : i === 0
          ? { ...band, source: "Épreuve calibrée", band: "B2" }
          : null,
    baseline: i === 3 ? { ...band, band: "A2" } : null,
    previous: null,
    confidence: i === 3 ? "limited" : i === 0 ? "consistent" : "insufficient",
    target: "B2",
    readiness: i === 0 ? "consistent" : i === 3 ? "developing" : "unknown",
    gap: i === 3 ? 1 : i === 0 ? 0 : null,
    volume: i === 3 || i === 0 ? 1 : 0,
    skills:
      i === 3
        ? [
            {
              code: "grammar",
              label: "Grammaire",
              mastery: 61.5,
              observations: 2,
              guided: 1,
              baseline: 55,
              previous: 55,
              current: 66,
              at: band.recorded_at,
            },
          ]
        : [],
  }),
);
const browser = await chromium.launch({
  channel: process.env.PLAYWRIGHT_CHANNEL || "msedge",
});
try {
  for (const colorScheme of ["light", "dark"])
    for (const width of [1440, 768, 390]) {
      const page = await browser.newPage({
        colorScheme,
        viewport: { width, height: 900 },
        reducedMotion: "reduce",
      });
      page.setDefaultTimeout(8000);
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      let done = false,
        declared = null;
      await page.route("**/api/v1/**", (route) => {
        const url = new URL(route.request().url()),
          p = url.pathname;
        let data = { items: [], total: 0, page: 1, page_size: 20 };
        if (p.endsWith("/auth/me"))
          data = {
            id: "fixture-student",
            email: "student@example.test",
            role: "student",
            first_name: "Camille",
            last_name: "Test",
            is_verified: true,
          };
        if (p.endsWith("/journey"))
          data = {
            ...journey,
            cefr_bands: { speaking: band },
            learning_profile: {
              target: "B2",
              assessed: 2,
              nclc_target: null,
              ready: 1,
              modalities,
              priorities: done ? [] : [priority],
            },
          };
        if (p.endsWith("/difficulties"))
          data = [
            {
              ...priority,
              state:
                url.searchParams.get("retained") === "true"
                  ? "retained"
                  : "recurring",
              quote: "Si j’aurais le temps",
              correction: "Si j’avais le temps",
              errors: 3,
              successes: 1,
              assisted: 1,
              next_review_at: band.recorded_at,
            },
          ];
        if (p.endsWith("/complete")) {
          done = true;
          data = { ...priority, completed_at: band.recorded_at };
        }
        if (p.endsWith("/history"))
          data = [
            { id: priority.id, observed_at: band.recorded_at, data: band },
          ];
        if (p.endsWith("/official")) {
          const body = route.request().postDataJSON();
          assert.equal(body.modality, "speaking");
          declared = {
            id: priority.id,
            observed_at: body.date + "T00:00:00Z",
            data: { nclc: body.nclc },
          };
          data = declared;
        }
        if (
          p.endsWith("/history") &&
          url.searchParams.get("kind") === "official"
        )
          data = declared ? [declared] : [];
        if (p.endsWith("/evidence"))
          data = { items: [], mistakes: [], total: 0, page: 1, page_size: 20 };
        return route.fulfill({ json: data });
      });
      async function shot(name) {
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        await page.screenshot({
          path: out + "/" + colorScheme + "-" + name + "-" + width + ".png",
          fullPage: true,
        });
      }
      await page.goto(base + "/dashboard");
      await page.getByText("Mon niveau actuel").waitFor();
      await shot("dashboard");
      await page.getByRole("link", { name: /Expression orale.*B1/ }).click();
      const control = page.getByRole("button", { name: /Mes difficultés/ });
      await control.focus();
      await page.keyboard.press("Enter");
      await page.getByText(/Si j’avais/).waitFor();
      await shot("progress");
      await page.getByRole("button", { name: "Mes acquis" }).click();
      await page
        .getByRole("button", { name: "Historique des épreuves" })
        .click();
      await page.getByRole("button", { name: /Mon résultat NCLC/ }).click();
      await page.getByLabel("Date de l’épreuve").fill("2025-08-01");
      await page.getByLabel("NCLC de 1 à 12").fill("8");
      await page
        .getByRole("button", { name: "Enregistrer le résultat" })
        .click();
      await page.getByText(/Dernier résultat déclaré · NCLC 8/).waitFor();
      await shot("official");
      await page.getByRole("button", { name: /Exercice fait/ }).click();
      await page.getByText("Mes priorités").waitFor({ state: "hidden" });
      await page.goto(base + "/readiness?modality=listening");
      await page.getByText("Mon évolution").waitFor();
      await shot("empty");
      assert.deepEqual(errors, []);
      await page.close();
      console.log(colorScheme, width, "passed");
    }
} finally {
  await browser.close();
}

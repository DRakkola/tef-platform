import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import { chromium } from "playwright";

const url = process.env.STUDIO_QA_URL ?? "http://127.0.0.1:5183";
const dir = process.env.STUDIO_QA_OUTPUT ?? "test-results/studio";
await mkdir(dir, { recursive: true });
const assets = "../api/app/modules/admin/studio_assets/";
const voices = JSON.parse(await readFile(assets + "voices.json", "utf8")).map(
  (v) => ({ ...v, sample: v.featured }),
);
const browser = await chromium.launch({
  channel: process.env.PLAYWRIGHT_CHANNEL ?? "chrome",
});
try {
  const p = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  p.setDefaultTimeout(7000);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (m) => {
    if (m.type() === "error") console.log(m.text().slice(0, 155));
  });
  const docs = [
    "Réservation au restaurant",
    "À la gare",
    "Entretien d’embauche",
    "Annonce à la radio",
    "Chez le médecin",
  ].map((title, i) => ({
    title,
    id: "doc-" + i,
    modality: "listening",
    version: 1,
    linked_question_count: 2,
    audio_media_asset_id: "media-1",
  }));
  const ambience = { source: "none", volume: 15, duck: true };
  const cast = ["Sophie", "Thomas"].map((name, i) => ({
    name,
    voice: voices[i].id,
    delivery: {
      mood: i ? "Professionnel" : "Conversationnel",
      strength: "Modérée",
      note: "",
    },
    pace: "Naturel",
    speech_register: "Courant",
    effect: i ? "Studio" : "Téléphone",
    intensity: 60,
    ambience: { ...ambience, source: i ? "keyboard" : "street" },
  }));
  const lines = [
    "Bonjour, je voudrais réserver une table pour ce soir.",
    "Bien sûr ! Pour combien de personnes ?",
    "Pour deux, vers vingt heures, si possible.",
  ].map((text, i) => ({
    turn_id: "T" + i,
    speaker: cast[i % 2].name,
    text,
    override: null,
    cues:
      i === 1
        ? []
        : [
            {
              label: i ? "Euh…" : "Pause courte",
              pos: i ? 2 : 1,
              manual: false,
            },
          ],
    removed: [],
  }));
  const clip = url + "/api/v1/admin/content/studio/samples/fr-fr-advisor-1";
  let state = {
    title: docs[0].title,
    version: 1,
    revision: 1,
    script: { lines, cast, ambience: { ...ambience, source: "cafe" } },
    preview: clip,
    approved_id: "media-1",
    approved_text: "Original",
    pending: [],
    takes: { T0: clip, T1: clip, T2: clip },
    peaks: Array.from({ length: 110 }, (_, i) =>
      Math.abs(Math.sin(i * 0.41) * Math.cos(i * 0.15)),
    ),
    sample: null,
    voices: [],
    enabled: true,
    needs_conversion: false,
    job_id: null,
  };
  let job = null;
  await p.route("**/api/v1/**", async (route) => {
    const req = route.request(),
      u = new URL(req.url()),
      path = u.pathname;
    let data = {};
    if (path.endsWith("/auth/me"))
      data = {
        id: "admin-fixture",
        email: "admin@example.test",
        role: "admin",
        first_name: "Admin",
        last_name: "Fixture",
        is_active: true,
      };
    else if (path.includes("/notifications"))
      data = { items: [], total: 0, unread_count: 0 };
    else if (path.endsWith("/stimuli"))
      data = { items: docs, total: docs.length, page: 1, page_size: 15 };
    else if (path.endsWith("/studio/voices")) {
      const start = (Number(u.searchParams.get("page")) - 1) * 100;
      data = { items: voices.slice(start, start + 100), total: voices.length };
    } else if (path.includes("/studio/samples/")) {
      return route.fulfill({
        contentType: "audio/mpeg",
        body: await readFile(assets + path.split("/").at(-1) + ".mp3"),
      });
    } else if (path.endsWith("/presigned-url"))
      data = { download_url: clip, expires_in_seconds: 900 };
    else if (path.endsWith("/media")) data = { items: [], total: 0 };
    else if (path.includes("/listening-audio-jobs/")) data = job;
    else if (path.includes("/studio/doc-")) {
      if (req.method() === "PUT")
        state = {
          ...state,
          preview: null,
          script: req.postDataJSON().script,
          revision: state.revision + 1,
          pending: ["T0"],
        };
      if (path.endsWith("/jobs")) {
        state = {
          ...state,
          preview: clip,
          revision: state.revision + 1,
          pending: [],
        };
        data = job = {
          id: "job-1",
          stimulus_id: "doc-0",
          stimulus_version: 1,
          status: "succeeded",
          media_asset_id: null,
          error_message: null,
          created_at: new Date().toISOString(),
        };
      } else {
        if (path.endsWith("/approve"))
          state = {
            ...state,
            version: 2,
            preview: null,
            revision: state.revision + 1,
          };
        data = state;
      }
    }
    await route.fulfill({ json: data });
  });
  const shot = async (name) => {
    await p.waitForTimeout(350);
    await p.screenshot({ path: dir + "/" + name + ".png", fullPage: true });
  };
  const btn = (name) => p.getByRole("button", { name, exact: true }).first();
  try {
    await p.goto(url + "/admin/media?tab=listening&stimulus=doc-0");
    await btn("Transcript brut").waitFor({ timeout: 25000 });
    assert.match(p.url(), /studio-audio/);
    await shot("desktop");
    await p.getByRole("tab", { name: "Général" }).click();
    await btn("Café").click();
    await p.getByRole("checkbox").click();
    await p.getByRole("slider", { name: "Volume", exact: true }).focus();
    await p.keyboard.press("ArrowRight");
    await shot("ambience");
    await p.keyboard.press("Escape");
    await p.getByRole("tab", { name: "Intervenant" }).click();
    await btn("Voir tout").click();
    await p.getByRole("tab", { name: "Toutes les voix" }).click();
    await p.getByRole("combobox", { name: "Âge perçu" }).click();
    await p.getByRole("option", { name: "Jeune adulte" }).click();
    await p.getByRole("tab", { name: "Sélection TEF" }).click();
    await shot("voices");
    await p.keyboard.press("Escape");
    await btn("Créer une voix IA").click();
    await shot("design");
    await p.keyboard.press("Escape");
    await p.locator("[data-word]").nth(4).click();
    await shot("tags");
    await btn("Soupir").click();
    await btn("Modifier Soupir").click();
    await p.keyboard.press("ArrowLeft");
    await btn("Rire").click();
    await btn("Supprimer Rire").click();
    await btn("Ajouter un tag").click();
    await btn("Avancer le tag").click();
    await btn("Soupir").click();
    await btn("Transcript brut").click();
    assert.ok(
      !(await p.locator("#studio-text").inputValue()).includes("Soupir"),
    );
    await p.keyboard.press("Escape");
    await btn("Générer (1)").click();
    await btn("Approuver").click();
    await btn("Utiliser cet enregistrement").click();
    await p.getByText("Texte et audio approuvés").last().waitFor();
    await p.locator("html").evaluate((n) => n.classList.add("dark"));
    await shot("dark");
    for (const width of [1024, 768, 390]) {
      await p.setViewportSize({ width, height: 884 });
      await shot("editor-" + width);
      assert.ok(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      );
      if (await btn("Réglages").isVisible()) {
        await btn("Réglages").click();
        await shot("settings-" + width);
        await btn("Studio").click();
      }
    }
    await p.goto(url + "/admin/media");
    await p.getByText("Bibliothèque de médias").first().waitFor();
    await shot("media-mobile");
    await p.setViewportSize({ width: 1440, height: 940 });
    await shot("media-desktop");
    assert.deepEqual(errors, []);
    console.log("Studio QA passed");
  } catch (e) {
    console.log(
      errors,
      p.url(),
      (await p.locator("body").innerText()).slice(-660),
    );
    await shot("error");
    throw e;
  }
} finally {
  await browser.close();
}

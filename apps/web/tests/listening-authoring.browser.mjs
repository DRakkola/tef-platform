import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

// All API writes and audio are fixtures; no user content or paid API is touched.
const base = process.env.LISTENING_QA_URL || "http://localhost:5173";
const output = path.resolve(process.env.LISTENING_QA_OUTPUT || "test-results/listening-authoring");
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  headless: true,
  channel: process.env.PLAYWRIGHT_CHANNEL || "msedge",
});
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  });
  const page = await context.newPage();
  const errors = [];
  const requests = [];
  page.on("pageerror", (error) => errors.push(error.message));
  let version = 1,
    script = "Le train part à dix heures.",
    job = null,
    documentId = "doc-1",
    dialogue = null,
    removed = false,
    manualAudio = false,
    uploadId = null;
  const document = () => ({
    id: documentId,
    title: "Annonce de transport",
    modality: "listening",
    linked_question_count: 2,
    audio_media_asset_id: job?.status === "succeeded" ? job.media_asset_id : null,
    version,
  });
  const wav = Buffer.alloc(48044);
  wav.write("RIFF");
  wav.writeUInt32LE(48036, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(24000, 24);
  wav.writeUInt32LE(48000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(48000, 40);
  await page.route("**/listening-fixture.wav", (route) =>
    route.fulfill({ contentType: "audio/wav", body: wav }),
  );
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request(),
      url = new URL(request.url()),
      endpoint = url.pathname,
      method = request.method();
    let data = {},
      status = 200;
    requests.push({
      endpoint,
      method,
      modality: url.searchParams.get("modality"),
    });
    if (endpoint.endsWith("/auth/me"))
      data = {
        id: "admin-fixture",
        email: "admin@example.test",
        role: "admin",
        first_name: "Admin",
        last_name: "Fixture",
        is_active: true,
      };
    else if (endpoint.includes("/notifications"))
      data = { items: [], total: 0, unread_count: 0 };
    else if (endpoint.endsWith("/content/listening-transcripts") && method === "POST") {
      dialogue = request.postDataJSON().turns;
      assert.deepEqual(dialogue.map(({ speaker, text }) => [speaker, text]), [
        ["Speaker 1", "Bonjour, de quel quai part le train ?"],
        ["Speaker 2", "Il part du quai deux."],
        ["Léa", "Merci, allons-y."],
        ["Speaker 1", "D’accord."],
      ]);
      script = dialogue.map(({ text }) => text).join("\n");
      documentId = "doc-2";
      version = 1;
      job = null;
      manualAudio = false;
      status = 201;
      data = document();
    } else if (endpoint.endsWith("/content/stimuli"))
      data = { items: removed ? [] : [document()], total: removed ? 0 : 1, page: 1, page_size: 15 };
    else if (endpoint.endsWith("/transcript/removal"))
      data = { token: "test-confirmation", linked_question_count: 2, audio_count: 1, retained_audio_count: 1, blocked_reason: null };
    else if (endpoint.endsWith("/transcript") && method === "DELETE") {
      assert.deepEqual(request.postDataJSON(), { token: "test-confirmation" });
      removed = true;
      data = { archived_questions: 2, audio_cleanup_failures: 0 };
    }
    else if (endpoint.endsWith("/transcript") && method === "PUT") {
      const body = request.postDataJSON();
      assert.equal(body.expected_version, version);
      if (dialogue) {
        assert.deepEqual(body.turns.map(({ turn_id }) => turn_id), dialogue.map(({ turn_id }) => turn_id));
        assert.equal(body.turns[1].text, "Il part du quai trois.");
        dialogue = body.turns;
        script = dialogue.map(({ text }) => text).join("\n");
      } else {
        script = body.transcript;
      }
      version++;
      data = document();
    } else if (endpoint.endsWith("/transcript"))
      data = {
        stimulus_id: documentId,
        version,
        transcript: script,
        turns: dialogue ?? [],
        supported: true,
        generation_available: true,
        model: "tts-fixture",
        latest_job_id: job?.id || null,
        attached_job_id: !manualAudio && job?.stimulus_version + 1 === version ? job.id : null,
        uploaded_audio: manualAudio,
        audio_media_asset_id: manualAudio ? "manual-media" : null,
        linked_question_count: 2,
      };
    else if (endpoint.endsWith("/transcript/audio") && method === "POST") {
      assert.equal(endpoint, "/api/v1/admin/content/stimuli/doc-1/transcript/audio");
      const multipart = request.postDataBuffer().toString("latin1");
      assert.match(multipart, /name="expected_version"\r\n\r\n3\r\n/);
      assert.match(multipart, /name="file"; filename="annonce.wav"/);
      const attempt = multipart.match(/name="upload_id"\r\n\r\n([\da-f-]{36})\r\n/)?.[1];
      assert.ok(attempt);
      if (!uploadId) {
        uploadId = attempt;
        status = 400;
        data = { error: { code: "TEMPORARY_UPLOAD_ERROR", message: "Import interrompu. Réessayez." } };
      } else {
        assert.equal(attempt, uploadId);
        manualAudio = true;
        version++;
        data = document();
      }
    }
    else if (endpoint.endsWith("/audio-jobs")) {
      const body = request.postDataJSON();
      if (dialogue) {
        assert.equal(body.expected_version, version);
        assert.deepEqual(body.speaker_options.map(({ speaker, options }) => [speaker, options.accent]), [
          ["Speaker 1", "quebec"], ["Speaker 2", "moroccan"], ["Léa", "belgian"],
        ]);
      } else assert.deepEqual(body, {
        expected_version: version,
        options: {
          voice_gender: "female",
          voice_age: "random",
          accent: "quebec",
          tone: "sarcastic",
          speech_register: "informal",
          pace: "very_fast",
          oral_markers: true,
        },
      });
      status = 202;
      job = {
        id: `job-${documentId}`,
        stimulus_id: documentId,
        stimulus_version: version,
        status: "succeeded",
        media_asset_id: "media-1",
        error_message: null,
        created_at: new Date().toISOString(),
        profile: dialogue ? null : {
          ...body.options,
          voice_age: "older_adult",
          first_language: null,
        },
        speaker_profiles: dialogue ? body.speaker_options.map(({ speaker, options }) => ({
          speaker,
          profile: { ...options, voice_gender: "female", voice_age: "adult", first_language: null },
        })) : [],
      };
      version++;
      data = job;
    } else if (endpoint.includes("/listening-audio-jobs/")) data = job;
    else if (endpoint.endsWith("/presigned-url"))
      data = {
        asset_id: "media-1",
        download_url: `${base}/listening-fixture.wav`,
        expires_in_seconds: 300,
      };
    else if (endpoint.endsWith("/attach")) {
      assert.equal(request.postDataJSON().expected_version, version);
      version++;
      data = document();
    } else if (endpoint.endsWith("/content/questions")) {
      const modality = url.searchParams.get("modality") || "reading";
      data = {
        items: [
          {
            id: `${modality}-q`,
            prompt:
              modality === "listening"
                ? "QUESTION_AUDIO_VISIBLE"
                : "QUESTION_LECTURE_VISIBLE",
            options: [],
            status: "draft",
            version: 1,
            difficulty: 3,
            level: "B2",
            task_type: { modality },
            skill_tags: [],
            updated_at: new Date().toISOString(),
          },
        ],
        total: 1,
        page: 1,
        page_size: 15,
      };
    } else if (endpoint.endsWith("/task-types")) data = [];
    else if (endpoint.includes("/media"))
      data = { items: [], total: 0, page: 1, page_size: 50 };
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(data),
    });
  });
  await page.goto(`${base}/admin/media?tab=listening&stimulus=doc-1`);
  const input = page.getByLabel("Transcript privé");
  await input.waitFor();
  await input.fill("Le train part à onze heures.");
  await page.getByRole("tab", { name: "Audio", exact: true }).click();
  assert.equal(
    await page
      .getByRole("button", { name: "Générer l’audio", exact: true })
      .isDisabled(),
    true,
  );
  await page.getByRole("button", { name: "Revenir au transcript" }).click();
  await page.getByRole("button", { name: "Enregistrer le transcript" }).click();
  await page.getByText("Version 2", { exact: true }).waitFor();
  await page.getByRole("tab", { name: "Audio", exact: true }).click();
  for (const [name, option] of [
    ["Voix", "Féminine"],
    ["Accent", "Québécois"],
    ["Ton", "Sarcastique"],
    ["Registre", "Informel"],
    ["Débit", "Très rapide"],
  ]) {
    await page.getByRole("combobox", { name, exact: true }).click();
    await page.getByRole("option", { name: option, exact: true }).click();
  }
  await page.getByRole("checkbox", { name: "Marqueurs oraux" }).check();
  await page
    .getByRole("button", { name: "Générer l’audio", exact: true })
    .click();
  await page.getByRole("group", { name: "Aperçu de l’audio généré" }).waitFor();
  await page
    .getByText("Audio rattaché automatiquement aux questions liées", {
      exact: true,
    })
    .waitFor();
  await page.getByText("Version 3", { exact: true }).waitFor();
  await page.getByRole("region", { name: "Résultat de génération" }).getByText("Personne âgée").waitFor();
  await page.screenshot({
    path: path.join(output, "desktop.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(output, "mobile.png"),
    fullPage: true,
  });
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1,
    ),
    false,
    "Mobile horizontal overflow",
  );
  const replace = page.getByRole("button", { name: "Remplacer l’audio", exact: true });
  await replace.focus();
  await page.keyboard.press("Enter");
  const upload = page.getByRole("dialog", { name: "Remplacer l’audio" });
  await upload.getByText(/Annonce de transport/).waitFor();
  await page.screenshot({ path: path.join(output, "upload-mobile.png") });
  await upload.getByRole("button", { name: "Remplacer l’audio" }).click();
  await upload.getByText("Sélectionnez un fichier audio.").waitFor();
  await upload.getByLabel("Fichier audio").setInputFiles({ name: "annonce.wav", mimeType: "audio/wav", buffer: wav });
  await upload.getByRole("button", { name: "Remplacer l’audio" }).click();
  await upload.getByText("Import interrompu. Réessayez.").waitFor();
  await upload.getByRole("button", { name: "Remplacer l’audio" }).click();
  await page.getByText("Audio joint au transcript.").waitFor();
  await page.getByText("Version 4", { exact: true }).waitFor();
  const currentRecording = page.getByRole("group", { name: "Écouter l’audio joint" });
  await currentRecording.waitFor();
  assert.equal(await replace.evaluate((element) => element === document.activeElement), true);
  await currentRecording.getByRole("button", { name: /^Écouter/ }).click();
  await currentRecording.getByRole("button", { name: /^Pause/ }).click();
  await page.getByRole("tab", { name: "Transcript", exact: true }).click();
  assert.equal(await input.inputValue(), "Le train part à onze heures.");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("button", { name: "Nouveau transcript" }).click();
  const create = page.getByRole("dialog");
  await create.getByLabel("Titre éditorial").fill("Dialogue à la gare");
  await create.getByRole("combobox", { name: "Type de transcript" }).click();
  await page.getByRole("option", { name: "Dialogue", exact: true }).click();
  const dialogueInput = create.getByLabel("Transcript du dialogue");
  await dialogueInput.fill("Speaker 1: Bonjour.\nSans nom");
  await create.getByRole("button", { name: "Créer le brouillon" }).click();
  await create.getByText("Ligne 2 — utilisez le format « Nom : réplique ».").waitFor();
  const pasted = [
    "Speaker 1: Bonjour, de quel quai part le train ?",
    "Speaker 2: Il part du quai deux.",
    "Léa: Merci, allons-y.",
    "Speaker 1: D’accord.",
  ].join("\n");
  await dialogueInput.fill(pasted);
  await create.getByRole("button", { name: "Créer le brouillon" }).click();
  await page.waitForURL(/stimulus=doc-2/);
  const editDialogue = page.getByLabel("Transcript du dialogue");
  await editDialogue.waitFor();
  await page.waitForFunction((expected) => {
    const field = document.querySelector("textarea[placeholder^='Speaker 1:']");
    return field?.value === expected;
  }, pasted);
  await editDialogue.fill(pasted.replace("quai deux.", "quai trois."));
  await page.getByRole("tab", { name: "Audio", exact: true }).click();
  assert.equal(await page.getByRole("button", { name: "Générer l’audio", exact: true }).isDisabled(), true);
  await page.getByRole("button", { name: "Revenir au transcript" }).click();
  await page.getByRole("button", { name: "Enregistrer le transcript" }).click();
  await page.getByText("Version 2", { exact: true }).waitFor();
  await page.getByRole("tab", { name: "Audio", exact: true }).click();
  const profiles = page.getByRole("group", { name: "Profils des intervenants" });
  for (const [name, accent] of [["Speaker 1", "Québécois"], ["Speaker 2", "Marocain"], ["Léa", "Belge"]]) {
    const trigger = profiles.getByRole("button", { name });
    if (await trigger.getAttribute("aria-expanded") === "false") await trigger.click();
    const panel = page.locator(`[id="${await trigger.getAttribute("aria-controls")}"]`);
    await panel.getByRole("combobox", { name: "Accent" }).click();
    await page.getByRole("option", { name: accent, exact: true }).click();
  }
  await page.getByRole("button", { name: "Générer l’audio", exact: true }).click();
  const result = page.getByRole("region", { name: "Résultat de génération" });
  await result.getByRole("button", { name: "Léa" }).click();
  await result.getByText("Belge", { exact: true }).waitFor();
  const previewPlayer = result.getByRole("group", { name: "Aperçu de l’audio généré" });
  await previewPlayer.getByRole("button", { name: /^Écouter/ }).click();
  await previewPlayer.getByRole("button", { name: /^Pause/ }).waitFor();
  await previewPlayer.getByRole("button", { name: /^Position de lecture/ }).waitFor();
  assert.ok(await previewPlayer.locator("audio").evaluate((player) => player.duration > 0));
  await previewPlayer.getByRole("button", { name: /^Pause/ }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(
    await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1),
    false,
    "Dialogue mobile horizontal overflow",
  );
  await page.getByRole("button", { name: "Retour aux documents" }).click();
  await page.getByRole("searchbox", { name: "Rechercher un document" }).fill("Annonce");
  await page.getByRole("button", { name: "Effacer la recherche" }).click();
  const table = page.getByRole("table", { name: "Transcripts d’écoute" });
  await table.getByRole("columnheader", { name: "Questions" }).waitFor();
  await table.getByRole("cell", { name: "2", exact: true }).waitFor();
  await table.getByRole("button", { name: "Écouter · Annonce de transport" }).click();
  await table.getByRole("group", { name: "Audio · Annonce de transport" }).waitFor();
  await page.screenshot({path: path.join(output, "table-mobile.png"), fullPage: true});
  await table.getByRole("button", { name: "Fermer le lecteur · Annonce de transport" }).click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({path: path.join(output, "table-desktop.png"), fullPage: true});
  await table.getByRole("link", { name: "Annonce de transport" }).click();
  await page.getByLabel("Transcript du dialogue").waitFor();
  await page.getByRole("button", { name: "Supprimer", exact: true }).click();
  const removal = page.getByRole("alertdialog");
  await removal.getByText(/2 questions liées/).waitFor();
  await removal.getByRole("button", { name: "Annuler" }).click();
  assert.equal(removed, false);
  await page.getByRole("button", { name: "Supprimer", exact: true }).click();
  await removal.getByRole("button", { name: "Supprimer le transcript" }).click();
  await page.getByText("Transcript supprimé", { exact: true }).waitFor();
  await page.getByText("Aucun support d’écoute", { exact: true }).waitFor();
  await page.goto(`${base}/admin/questions`);
  await page.getByText("QUESTION_LECTURE_VISIBLE").waitFor();
  await page.getByRole("button", { name: "listening", exact: true }).click();
  await page.getByText("QUESTION_AUDIO_VISIBLE").waitFor();
  assert.equal(await page.getByText("QUESTION_LECTURE_VISIBLE").count(), 0);
  assert(
    requests.some(
      (request) =>
        request.endpoint.endsWith("/content/questions") &&
        request.modality === "listening",
    ),
  );
  assert.deepEqual(errors, []);
  console.log(
    JSON.stringify({
      passed: true,
      versions_saved: version,
      modality_filter: "passed",
      page_errors: errors,
      screenshots: output,
    }),
  );
} finally {
  await browser.close();
}

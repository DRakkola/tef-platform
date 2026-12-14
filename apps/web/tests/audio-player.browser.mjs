import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium, webkit } from "playwright";

const base = process.env.AUDIO_PLAYER_QA_URL || "http://127.0.0.1:5173";
const output = process.env.AUDIO_PLAYER_QA_OUTPUT;
const engine = process.env.AUDIO_PLAYER_QA_ENGINE || "edge";
const browser =
  engine === "webkit"
    ? await webkit.launch()
    : await chromium.launch({ channel: "msedge" });
const fixture = `${base}/tests/fixtures/audio-player.html`;
if (output) await mkdir(output, { recursive: true });

try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
  });
  page.setDefaultTimeout(10_000);
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(fixture);

  const practice = page.getByRole("group", {
    name: "Annonce en gare",
    exact: true,
  });
  const inline = page.getByRole("group", {
    name: "Entretien avec une bénévole",
    exact: true,
  });
  const restricted = page.getByRole("group", {
    name: "Message sur le répondeur",
    exact: true,
  });
  const slider = practice.getByRole("slider");
  await slider.waitFor();
  await page.waitForFunction(
    () => document.querySelector("audio").duration === 84,
  );
  assert.ok(await practice.locator("audio").evaluate((audio) => audio.paused));
  assert.equal(await inline.locator("audio").getAttribute("preload"), "none");

  const play = practice.getByRole("button", { name: /^Écouter/ });
  await play.focus();
  await page.keyboard.press("Enter");
  await practice.getByText("Pause", { exact: true }).waitFor();
  await page.waitForFunction(
    () => document.querySelector("audio").currentTime > 0,
  );
  await page.keyboard.press("Space");
  await practice.getByRole("button", { name: /^Reprendre/ }).waitFor();
  const waveform = practice.locator('[data-slot="audio-waveform"]');
  const waveBounds = await waveform.boundingBox();
  await waveform.click({
    position: { x: waveBounds.width / 2, y: waveBounds.height / 2 },
  });
  assert.ok(
    await practice
      .locator("audio")
      .evaluate((audio) => Math.abs(audio.currentTime - 42) <= 1),
  );
  assert.ok((await waveform.locator('[data-played="true"]').count()) > 0);
  if (engine === "webkit") {
    await practice.getByRole("button", { name: /^Vitesse/ }).focus();
    await page.keyboard.press("Tab");
  } else {
    await practice.getByRole("button", { name: /^Reprendre/ }).focus();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
  }
  assert.ok(
    await slider.evaluate((element) => element.matches(":focus-visible")),
  );
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  assert.equal(
    await practice.locator("audio").evaluate((audio) => audio.currentTime),
    1,
  );
  await page.keyboard.press("PageUp");
  await page.keyboard.press("PageUp");
  assert.match(await slider.getAttribute("aria-valuetext"), /sur 1:24/);

  const mute = practice.getByRole("button", { name: /^Couper le son/ });
  await mute.focus();
  await page.keyboard.press("Enter");
  await practice.getByRole("button", { name: /^Activer le son/ }).waitFor();
  assert.ok(await practice.locator("audio").evaluate((audio) => audio.muted));
  if (engine === "webkit")
    await practice.getByRole("button", { name: /^Vitesse/ }).focus();
  else await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.getByRole("menuitemradio", { name: "1,25×" }).press("Enter");
  assert.equal(
    await practice.locator("audio").evaluate((audio) => audio.playbackRate),
    1.25,
  );
  assert.ok(
    await practice
      .getByRole("button", { name: /^Vitesse de lecture 1,25×/ })
      .evaluate((element) => element === document.activeElement),
  );

  await practice.getByRole("button", { name: /^Reprendre/ }).click();
  await inline.getByRole("button", { name: /^Écouter/ }).click();
  await inline.getByRole("button", { name: /^Pause/ }).waitFor();
  await practice.getByRole("button", { name: /^Reprendre/ }).waitFor();
  assert.ok(await practice.locator("audio").evaluate((audio) => audio.paused));

  assert.equal(await restricted.getByRole("slider").count(), 0);
  assert.equal(await restricted.getByRole("progressbar").count(), 1);
  assert.equal(
    await restricted.getByRole("button", { name: /^Vitesse/ }).count(),
    0,
  );
  await restricted.getByRole("button", { name: /^Écouter/ }).click();
  const locked = restricted.getByRole("button", { name: /^En écoute/ });
  await locked.waitFor();
  assert.equal(await locked.getAttribute("aria-disabled"), "true");
  await locked.press("Enter");
  await inline.getByRole("button", { name: /^Reprendre/ }).click();
  await inline
    .getByText("Terminez l’écoute en cours pour lire cet audio.")
    .waitFor();
  assert.ok(await inline.locator("audio").evaluate((audio) => audio.paused));
  const completed = restricted.getByRole("button", {
    name: /^Écoute terminée/,
  });
  await completed.waitFor();
  await completed.press("Enter");
  assert.ok(await restricted.locator("audio").evaluate((audio) => audio.ended));

  await inline.getByRole("button", { name: /^Reprendre/ }).click();
  await inline.getByRole("button", { name: /^Pause/ }).click();
  assert.equal(
    await inline
      .getByText("Terminez l’écoute en cours pour lire cet audio.")
      .count(),
    0,
  );
  const compactTime = inline.getByRole("button", {
    name: /^Position de lecture/,
  });
  assert.equal(await compactTime.getAttribute("aria-expanded"), "false");
  await compactTime.press("Enter");
  const compactSlider = inline.getByRole("slider");
  await compactSlider.press("Home");
  await compactSlider.press("PageUp");
  assert.equal(
    await inline.getByRole("progressbar").getAttribute("aria-valuenow"),
    "31.25",
  );
  assert.match(
    await inline
      .locator('[data-slot="audio-progress-ring"]')
      .getAttribute("style"),
    /31\.25%/,
  );
  await compactTime.press("Enter");
  assert.equal(await compactSlider.count(), 0);
  await slider.press("End");
  const replay = practice.getByRole("button", { name: /^Réécouter/ });
  await replay.click();
  await practice.getByRole("button", { name: /^Pause/ }).click();
  assert.ok(
    await practice.locator("audio").evaluate((audio) => audio.currentTime < 2),
  );
  await slider.press("PageUp");
  await slider.press("PageUp");
  await page.getByRole("heading", { name: "Lecteur audio" }).click();

  for (const width of [1440, 1024, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    const primaryWidth = await practice
      .getByRole("button", { name: /^Reprendre/ })
      .evaluate((element) => element.getBoundingClientRect().width);
    assert.ok(primaryWidth >= 44);
    if (output && (width === 1440 || width === 390)) {
      await page.locator("main").screenshot({
        path: path.join(output, `audio-player-${width}.png`),
        animations: "disabled",
      });
    }
  }

  await page.setViewportSize({ width: 390, height: 900 });
  await page.getByRole("button", { name: "Thème sombre" }).click();
  await practice.getByRole("button", { name: /^Vitesse/ }).click();
  await page.getByRole("menu", { name: /^Vitesse/ }).waitFor();
  if (output)
    await page.locator("main").screenshot({
      path: path.join(output, "audio-player-dark.png"),
      animations: "disabled",
    });
  await page.keyboard.press("Escape");
  assert.ok(
    await practice
      .getByRole("button", { name: /^Vitesse/ })
      .evaluate((element) => element === document.activeElement),
  );

  const sample = Buffer.from(
    await restricted.locator("audio").evaluate(async (audio) => {
      const response = await fetch(audio.src);
      return Array.from(new Uint8Array(await response.arrayBuffer()));
    }),
  );
  let allowRecovery = false;
  let resumeRequest;
  const retryReady = new Promise((resolve) => {
    resumeRequest = resolve;
  });
  await page.route("**/audio-player-retry.wav", async (route) => {
    if (!allowRecovery) {
      await route.fulfill({ status: 404 });
      return;
    }
    await retryReady;
    const bytes = route
      .request()
      .headers()
      .range?.match(/^bytes=(\d+)-(\d*)$/);
    if (bytes) {
      const start = Number(bytes[1]);
      const end = bytes[2]
        ? Math.min(Number(bytes[2]), sample.length - 1)
        : sample.length - 1;
      await route.fulfill({
        status: 206,
        contentType: "audio/wav",
        headers: {
          "content-range": `bytes ${start}-${end}/${sample.length}`,
          "accept-ranges": "bytes",
        },
        body: sample.subarray(start, end + 1),
      });
      return;
    }
    await route.fulfill({ contentType: "audio/wav", body: sample });
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(`${fixture}?failures`);
  await page.getByText("Audio indisponible", { exact: true }).waitFor();
  const recovery = page.getByRole("group", {
    name: "Enregistrement à recharger",
  });
  if (!(await recovery.getByRole("alert").isVisible())) {
    await recovery.getByRole("button").first().press("Enter");
  }
  await recovery.getByRole("alert").waitFor();
  if (output)
    await page.screenshot({
      path: path.join(output, "audio-player-recovery.png"),
      fullPage: true,
    });
  allowRecovery = true;
  await recovery.getByRole("button", { name: /^Réessayer/ }).click();
  await recovery.getByText("Chargement de l’audio…", { exact: true }).waitFor();
  assert.equal(
    await recovery
      .locator(".lucide-loader-circle")
      .evaluate((icon) => getComputedStyle(icon).animationName),
    "none",
  );
  resumeRequest();
  await page.waitForFunction(
    () => [...document.querySelectorAll("audio")].at(-1).currentTime > 0,
  );
  assert.equal(await recovery.getByRole("alert").count(), 0);

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(base + "/");
  const landing = page.getByRole("group", { name: "Annonce en gare" });
  const clip = landing.locator("audio");
  await landing.getByRole("button", { name: /^Écouter/ }).waitFor();
  assert.equal(
    await clip.getAttribute("src"),
    "/audio/landing-train-announcement.mp3",
  );
  assert.ok(
    await clip.evaluate((audio) => audio.paused && audio.currentTime === 0),
  );
  await landing.getByRole("button", { name: /^Écouter/ }).press("Enter");
  await page.waitForFunction(() => {
    const clip = document.querySelector(
      'audio[src$="landing-train-announcement.mp3"]',
    );
    return clip?.duration > 10 && clip.currentTime > 0;
  });
  await landing.getByRole("button", { name: /^Pause/ }).click();
  await landing.getByRole("slider").press("PageUp");
  assert.ok((await landing.locator('[data-played="true"]').count()) > 0);
  const figure = page.getByRole("figure", {
    name: "Exemple de simulation de compréhension orale",
  });
  const transcript = figure.getByRole("button", {
    name: "Transcription de l’annonce",
  });
  await transcript.click();
  await figure.getByText(/Il partira du quai B/).waitFor();
  await transcript.click();
  await page.getByRole("heading", { level: 1 }).scrollIntoViewIfNeeded();
  for (const width of [1440, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    if (output && (width === 1440 || width === 390)) {
      await figure.screenshot({
        path: path.join(output, `landing-audio-${width}.png`),
        animations: "disabled",
      });
    }
  }
  assert.deepEqual(pageErrors, []);
  console.log(`Shared audio player verified in ${engine}.`);
} finally {
  await browser.close();
}

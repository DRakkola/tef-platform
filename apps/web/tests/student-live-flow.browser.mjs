import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

// Explicit live acceptance only. No API responses or learning content are mocked.
// Signup and verification are separate manual acceptance steps. This harness
// continues an already verified QA account using a short-lived test credential.
assert.equal(process.env.TEF_LIVE_ACCEPTANCE, "true", "Live acceptance requires explicit opt-in");
const email = process.env.TEF_QA_EMAIL;
const expectedAttempt = process.env.TEF_QA_ATTEMPT_ID;
assert(email && expectedAttempt, "Provide the verified QA email and its saved attempt");
const base = process.env.TEF_QA_URL || "http://localhost:5173";
const output = process.env.TEF_QA_OUTPUT;
assert(output && path.isAbsolute(output), "Use an absolute artifact directory outside the checkout");
await mkdir(output, { recursive: true });
const bootstrap = `
import asyncio,json,sys,uuid
from sqlalchemy import select
from app.main import app
from app.core.database import async_session_factory,engine
from app.core.security import create_access_token
from app.modules.users.models import User
from app.modules.assessments.models import Attempt
async def main():
 async with async_session_factory() as db:
  user=await db.scalar(select(User).where(User.email==sys.argv[1]))
  assert user and user.is_verified and user.is_active and user.role.value=='student'
  attempt=await db.get(Attempt,uuid.UUID(sys.argv[2]))
  assert attempt and attempt.user_id==user.id and attempt.status.value=='submitted'
  print(json.dumps({'token':create_access_token(user.id,user.role.value)}))
 await engine.dispose()
asyncio.run(main())
`;
const child = await promisify(execFile)("uv", ["run", "python", "-c", bootstrap, email, expectedAttempt], {
  cwd: path.resolve("../api"), windowsHide: true, maxBuffer: 1024 * 1024,
});
const credential = JSON.parse(child.stdout.trim().split(/\r?\n/).at(-1));
const browser = await chromium.launch({ headless: true, executablePath: process.env.TEF_QA_BROWSER || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const page = await context.newPage();
page.setDefaultTimeout(25000);
const report = { checks: [], pageErrors: [], httpFailures: [] };
page.on("pageerror", error => report.pageErrors.push(error.message.slice(0, 180)));
page.on("response", response => {
  const pathname = new URL(response.url()).pathname;
  if (pathname.startsWith("/api/") && response.status() >= 500) report.httpFailures.push({ path: pathname, status: response.status() });
});
async function api(endpoint, method = "GET", body) {
  const csrf = (await context.cookies(base)).find(cookie => cookie.name === "csrf_token")?.value;
  const response = await context.request.fetch(`${base}/api/v1${endpoint}`, {
    method, headers: csrf ? { "X-CSRF-Token": csrf } : {}, data: body,
  });
  if (!response.ok()) throw new Error(`${method} ${endpoint}: HTTP ${response.status()}`);
  return response.status() === 204 ? null : response.json();
}
try {
  const established = await context.request.post(`${base}/api/v1/auth/session`, { headers: { Authorization: `Bearer ${credential.token}` } });
  assert.equal(established.status(), 200, "Native cookie session must be issued for the verified QA student");
  credential.token = undefined;
  await page.goto(`${base}/diagnostic/${expectedAttempt}/results`);
  await page.getByRole("link", { name: "Personnaliser mon objectif", exact: true }).waitFor();
  report.checks.push("existing_saved_result_opened_without_repeating_diagnostic");
  await page.screenshot({ path: path.join(output, "live-saved-result.png"), fullPage: true });
  if (process.env.TEF_QA_INSPECT_ONLY === "true") {
    console.log(JSON.stringify({ path: new URL(page.url()).pathname, text: (await page.locator("body").innerText()).slice(0, 6500) }));
  } else {
    await page.getByRole("link", { name: "Personnaliser mon objectif", exact: true }).click();
    await page.getByRole("button", { name: "Enregistrer mon objectif", exact: true }).waitFor();
    await page.getByLabel("Fuseau horaire", { exact: true }).fill("Africa/Tunis");
    await page.getByRole("button", { name: "Enregistrer mon objectif", exact: true }).click();
    await page.waitForURL("**/dashboard");
    const goals = await api("/students/me/onboarding");
    assert.equal(goals.timezone, "Africa/Tunis");
    assert.equal(goals.onboarding_status, "completed");
    report.checks.push("goal_save_confirmed_before_dashboard");
    const journey = await api("/students/me/journey");
    assert(journey.coverage.filter(row => row.modality !== "reading").every(row => row.state === "not_assessed"));
    report.checks.push("other_modalities_remain_unassessed");
    await page.screenshot({ path: path.join(output, "live-today.png"), fullPage: true });
    console.log(JSON.stringify({ path: new URL(page.url()).pathname, state: journey.state, tasks: journey.plan.tasks.map(task => ({ type: task.task_type, path: task.path, status: task.status })), checks: report.checks }));
  }
} finally {
  await writeFile(path.join(output, "live-flow-report.json"), JSON.stringify(report, null, 2));
  await api("/auth/logout", "POST").catch(() => null);
  await context.close();
  await browser.close();
}

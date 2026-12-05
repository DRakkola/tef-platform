import assert from "node:assert/strict";
import { timingSafeEqual } from "node:crypto";
import { test } from "node:test";
import worker from "./worker.mjs";

// timingSafeEqual is a Workers Web Crypto extension.
crypto.subtle.timingSafeEqual = (left, right) =>
  timingSafeEqual(new Uint8Array(left), new Uint8Array(right));

const url = "https://images.example.com/";
const jpeg = Uint8Array.of(255, 216, 255, 217);
const request = (body, headers = {}) =>
  new Request(url, {
    method: "POST",
    headers: { Authorization: "Bearer test-secret", "Content-Type": "application/json", ...headers },
    body,
  });

test("authenticates before reading prompts or running inference", async () => {
  const env = {
    API_KEY: "test-secret",
    AI: { run: () => assert.fail("Unexpected inference") },
  };
  assert.equal((await worker.fetch(new Request(url), env)).status, 405);
  assert.equal((await worker.fetch(new Request(`${url}bad-path`), env)).status, 404);
  assert.equal((await worker.fetch(request("{}", { Authorization: "" }), env)).status, 401);
  assert.equal((await worker.fetch(request("{}", { Authorization: "Bearer undefined" }), {
    AI: env.AI,
  })).status, 503);
});

test("rejects unsupported content, oversized bodies, and invalid prompts", async () => {
  const env = {
    API_KEY: "test-secret",
    AI: { run: () => assert.fail("Unexpected inference") },
  };
  assert.equal((await worker.fetch(request("{}", { "Content-Type": "text/plain" }), env)).status, 415);
  assert.equal((await worker.fetch(request(" ".repeat(16 * 1024 + 1)), env)).status, 413);
  for (const body of ["{", "null", "{}", '{"prompt":77}', '{"prompt":" "}', JSON.stringify({
    prompt: "a".repeat(2049),
  })]) {
    assert.equal((await worker.fetch(request(body), env)).status, 400);
  }
});

test("uses the configured model and returns a private JPEG response", async () => {
  const env = {
    API_KEY: "test-secret",
    AI: {
      run: async (model, params) => {
        assert.equal(model, "@cf/black-forest-labs/flux-1-schnell");
        assert.deepEqual(params, { prompt: "A blue ceramic cup", steps: 4 });
        return { image: Buffer.from(jpeg).toString("base64") };
      },
    },
  };
  const result = await worker.fetch(request('{"prompt":" A blue ceramic cup "}'), env);
  assert.equal(result.status, 200);
  assert.equal(result.headers.get("Content-Type"), "image/jpeg");
  assert.equal(result.headers.get("Cache-Control"), "no-store");
  assert.deepEqual(new Uint8Array(await result.arrayBuffer()), jpeg);
});

test("rejects an unexpected model result", async () => {
  const result = await worker.fetch(request('{"prompt":"A blue ceramic cup"}'), {
    API_KEY: "test-secret",
    AI: { run: async () => ({ image: btoa("not a JPEG") }) },
  });
  assert.equal(result.status, 502);
});

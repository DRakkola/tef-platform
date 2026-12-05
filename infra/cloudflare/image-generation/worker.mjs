// Adapted from saurav-z/free-image-generation-api (MIT).
const MODEL = "@cf/black-forest-labs/flux-1-schnell";
const MAX_REQUEST_BYTES = 16 * 1024;
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const encoder = new TextEncoder();
const noStore = { "Cache-Control": "no-store" };

function error(message, status, headers) {
  return Response.json({ error: message }, { status, headers: { ...noStore, ...headers } });
}

async function readPrompt(request) {
  if (!request.body) return null;

  const reader = request.body.getReader();
  const buffer = new Uint8Array(MAX_REQUEST_BYTES);
  let length = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (length + value.length > buffer.length) {
        await reader.cancel();
        return error("Request body is too large", 413);
      }
      buffer.set(value, length);
      length += value.length;
    }
    const body = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(buffer.subarray(0, length)));
    const prompt = typeof body?.prompt === "string" ? body.prompt.trim() : "";
    return prompt.length >= 1 && prompt.length <= 2048 ? prompt : null;
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname !== "/") return error("Not found", 404);
    if (request.method !== "POST") return error("Method not allowed", 405, { Allow: "POST" });
    if (!env.API_KEY || !env.AI) return error("Image generation is unavailable", 503);

    const [provided, expected] = await Promise.all([
      crypto.subtle.digest("SHA-256", encoder.encode(request.headers.get("Authorization") ?? "")),
      crypto.subtle.digest("SHA-256", encoder.encode(`Bearer ${env.API_KEY}`)),
    ]);
    if (!crypto.subtle.timingSafeEqual(provided, expected)) {
      return error("Unauthorized", 401, { "WWW-Authenticate": "Bearer" });
    }
    if (request.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
      return error("Expected application/json", 415);
    }

    const prompt = await readPrompt(request);
    if (prompt instanceof Response) return prompt;
    if (!prompt) return error("Provide a prompt of 1 to 2048 characters", 400);

    try {
      const result = await env.AI.run(MODEL, { prompt, steps: 4 });
      if (typeof result?.image !== "string" || result.image.length > 4 * Math.ceil(MAX_IMAGE_BYTES / 3)) {
        return error("Invalid image received from Workers AI", 502);
      }
      const image = Uint8Array.from(atob(result.image), (byte) => byte.charCodeAt(0));
      if (image.length > MAX_IMAGE_BYTES || image[0] !== 255 || image[1] !== 216 || image[2] !== 255) {
        return error("Invalid image received from Workers AI", 502);
      }
      return new Response(image, {
        headers: {
          ...noStore,
          "Content-Type": "image/jpeg",
          "X-Content-Type-Options": "nosniff",
        },
      });
    } catch {
      console.error(JSON.stringify({ event: "image_generation_failed", model: MODEL }));
      return error("Workers AI could not generate the image", 502);
    }
  },
};

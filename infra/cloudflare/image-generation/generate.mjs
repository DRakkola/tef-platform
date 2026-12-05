import { access, readFile, writeFile } from "node:fs/promises";
import { extname } from "node:path";

const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

async function main() {
  const [promptFile, output, ...extra] = process.argv.slice(2);
  if (!promptFile || !output || extra.length || ![".jpg", ".jpeg"].includes(extname(output).toLowerCase())) {
    throw new Error("Usage: npm run generate -- <prompt.txt> <output.jpg>");
  }
  const outputExists = await access(output).then(() => true, (error) => {
    if (error.code !== "ENOENT") throw error;
    return false;
  });
  if (outputExists) throw new Error("Choose a new output path. The file already exists.");

  const prompt = (await readFile(promptFile, "utf8")).trim();
  if (!prompt || prompt.length > 2048) throw new Error("The prompt must contain 1 to 2048 characters.");

  const apiKey = process.env.API_KEY;
  const endpoint = URL.parse(process.env.IMAGE_GENERATION_URL ?? "");
  if (!apiKey || endpoint?.protocol !== "https:" || endpoint.username || endpoint.password) {
    throw new Error("Set API_KEY in .env.worker and an HTTPS IMAGE_GENERATION_URL in .env.local.");
  }

  const response = await fetch(endpoint, {
    method: "POST",
    headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
    body: JSON.stringify({ prompt }),
    redirect: "error",
    signal: AbortSignal.timeout(60_000),
  });
  if (!response.ok || !response.body || response.headers.get("Content-Type") !== "image/jpeg") {
    throw new Error(`The image Worker returned an unexpected response (HTTP ${response.status}).`);
  }

  const chunks = [];
  let length = 0;
  for await (const chunk of response.body) {
    length += chunk.length;
    if (length > MAX_IMAGE_BYTES) throw new Error("The image exceeds the 10 MB upload limit.");
    chunks.push(chunk);
  }
  const image = Buffer.concat(chunks, length);
  if (image[0] !== 255 || image[1] !== 216 || image[2] !== 255) {
    throw new Error("The image Worker did not return a JPEG.");
  }

  await writeFile(output, image, { flag: "wx", mode: 0o600 });
  console.log(`Saved ${output}`);
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});

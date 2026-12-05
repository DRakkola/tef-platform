import { bindings, defineConfig } from "cf/config";

export default defineConfig({
  worker: {
    name: "tef-image-generation",
    entrypoint: "./worker.mjs",
    compatibilityDate: "2026-12-05",
    workersDev: true,
    previewUrls: false,
    observability: {
      enabled: true,
      logs: { enabled: true },
      traces: { enabled: true, headSamplingRate: 0.1 },
    },
    env: {
      AI: bindings.ai(),
      API_KEY: bindings.secret(),
    },
  },
});

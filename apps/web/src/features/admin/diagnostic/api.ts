import { z } from "zod";
import { apiClient } from "@/core/api";

export const diagnosticSettingsSchema = z
  .object({
    title: z.string().trim().min(1, "Saisissez un titre.").max(255),
    description: z.string().trim().max(2000),
    min_items: z.number().int().min(10).max(15),
    max_items: z.number().int().min(10).max(15),
  })
  .refine((values) => values.min_items <= values.max_items, {
    path: ["max_items"],
    message: "Le maximum doit être supérieur ou égal au minimum.",
  });
export type DiagnosticSettings = z.infer<typeof diagnosticSettingsSchema>;
const definitionSchema = z.object({
  id: z.string(),
  title: z.string(),
  description: z.string().nullable(),
  status: z.string(),
  is_published: z.boolean(),
  updated_at: z.string(),
  adaptive_config: z.object({
    min_items: z.number(),
    max_items: z.number(),
    anchor_items: z.number().default(4),
  }),
});
const setupSchema = z.object({
  published: definitionSchema.nullable(),
  draft: definitionSchema.nullable(),
  bank: z.object({
    eligible_questions: z.number().int().nonnegative(),
    questions_by_level: z.record(z.string(), z.number().int().nonnegative()),
    minimum_questions: z.number().int(),
    ready: z.boolean(),
    blocking_reasons: z.array(z.string()),
  }),
  defaults: diagnosticSettingsSchema,
  resume_window_hours: z.number(),
  max_completed_attempts: z.number().default(2),
});
export type DiagnosticSetup = z.infer<typeof setupSchema>;
const endpoint = "/admin/diagnostic";
export const setupKey = ["admin", "diagnostic", "setup"] as const;

export async function getDiagnosticSetup() {
  return setupSchema.parse(
    await apiClient(endpoint, { credentials: "include" }),
  );
}
export async function saveDiagnosticDraft(values: DiagnosticSettings) {
  return setupSchema.parse(
    await apiClient(`${endpoint}/draft`, {
      method: "PUT",
      credentials: "include",
      body: JSON.stringify(diagnosticSettingsSchema.parse(values)),
    }),
  );
}
export async function publishDiagnostic(id: string, updatedAt: string) {
  return setupSchema.parse(
    await apiClient(`${endpoint}/${id}/publish`, {
      method: "POST",
      credentials: "include",
      body: JSON.stringify({ expected_updated_at: updatedAt }),
    }),
  );
}
export async function unpublishDiagnostic(id: string) {
  return setupSchema.parse(
    await apiClient(`${endpoint}/${id}/unpublish`, {
      method: "POST",
      credentials: "include",
    }),
  );
}

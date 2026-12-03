import { z } from "zod";
import { apiClient } from "@/core/api";

export const jobKindSchema = z.enum([
  "listening_audio",
  "question_generation",
  "writing_feedback",
  "speaking_feedback",
]);
export const jobStatusSchema = z.enum([
  "queued",
  "running",
  "succeeded",
  "failed",
  "cancelled",
]);
const jobSchema = z.object({
  id: z.uuid(),
  kind: jobKindSchema,
  status: jobStatusSchema,
  title: z.string(),
  target_id: z.uuid(),
  created_at: z.string(),
  updated_at: z.string(),
  started_at: z.string().nullable(),
  completed_at: z.string().nullable(),
  error: z.string().nullable(),
  can_cancel: z.boolean(),
  can_retry: z.boolean(),
});
const jobsPageSchema = z.object({
  items: z.array(jobSchema),
  total: z.number().int().nonnegative(),
  page: z.number().int().positive(),
  page_size: z.number().int().positive(),
});
const actionResultSchema = jobSchema.pick({ id: true, status: true }).extend({
  error_message: z.string().nullable(),
});

export type AIJob = z.infer<typeof jobSchema>;
export type JobKind = z.infer<typeof jobKindSchema>;
export type JobStatus = z.infer<typeof jobStatusSchema>;
export type JobAction = "retry" | "cancel";

export async function listAIJobs({
  kind,
  status,
  page,
}: {
  kind: JobKind | "all";
  status: JobStatus | "all";
  page: number;
}) {
  const filter = new URLSearchParams({ page: String(page) });
  if (kind !== "all") filter.set("kind", kind);
  if (status !== "all") filter.set("status", status);
  return jobsPageSchema.parse(await apiClient(`/admin/ai-jobs?${filter}`));
}

export async function manageAIJob(job: AIJob, action: JobAction) {
  return actionResultSchema.parse(
    await apiClient(`/admin/ai-jobs/${job.kind}/${job.id}/${action}`, {
      method: "POST",
    }),
  );
}

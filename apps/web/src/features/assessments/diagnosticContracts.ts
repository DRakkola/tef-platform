import { z } from "zod";
import { presentationSchema } from "@/features/admin/questions/bank/contracts";

const id = z.string().min(1);
export const diagnosticOverviewSchema = z.object({
  assessment_id: id,
  title: z.string(),
  description: z.string().nullish(),
  estimated_completion_time_minutes: z.number().positive(),
  min_items: z.number().int().positive(),
  max_items: z.number().int().positive(),
  resume_window_hours: z.number().positive().default(24),
  retake_interval_days: z.number().positive().default(7),
  active_attempt_id: id.nullish(),
  last_result_id: id.nullish(),
  retake_available_at: z.string().nullish(),
});
export const diagnosticStimulusSchema = z.object({
  id,
  title: z.string(),
  modality: z.string().optional(),
  content_text: z.string().nullish(),
  media_url: z.string().nullish(),
  student_presentation: presentationSchema.nullish(),
  display_label: z.string().nullish(),
  audio_assets: z.array(z.object({ id, revision: z.number().int().positive() })).optional(),
  images: z
    .array(
      z.object({
        asset: z.object({ id, revision: z.number().int().positive() }),
        alt: z.string(),
        caption: z.string().nullish(),
      }),
    )
    .optional(),
});
export const diagnosticQuestionSchema = z.object({
  id,
  prompt: z.string(),
  instructions: z.string().nullish(),
  stimulus: diagnosticStimulusSchema.nullish(),
  documents: z.array(diagnosticStimulusSchema).optional(),
  document_group_id: z.string().nullish(),
  question_set_id: z.string().nullish(),
  group_instruction: z.string().nullish(),
  options: z
    .array(z.object({ id, content: z.string(), order_index: z.number().int() }))
    .min(1),
});
export const diagnosticNextSchema = z.object({
  finished: z.boolean(),
  question: diagnosticQuestionSchema.nullish(),
  questions: z.array(diagnosticQuestionSchema).default([]),
  saved_answers: z.record(z.string(), z.string()).default({}),
  order_index: z.number().int().nullish(),
  expires_at: z.string().nullish(),
  progress: z.object({
    answered_count: z.number().int().nonnegative(),
    delivered_count: z.number().int().nonnegative(),
    min_items: z.number().int().positive(),
    max_items: z.number().int().positive(),
  }),
});
export const diagnosticCompletionSchema = z.object({
  attempt_id: id,
  status: z.string(),
  completed: z.boolean(),
  results_locked: z.boolean(),
  results_require_account: z.boolean(),
});
export const diagnosticReportSchema = z.object({
  complete: z.boolean(),
  answered_count: z.number().int().nonnegative(),
  minimum_answers: z.number().int().positive(),
  estimated_level_label: z.string().nullable(),
  retake_available_at: z.string().nullish(),
  assessed_skills: z.array(
    z.object({
      skill_id: id,
      name: z.string(),
      question_count: z.number().int(),
      independent_documents: z.number().int(),
      percentage: z.number(),
      evidence_label: z.string(),
    }),
  ),
});
export const diagnosticResultsSchema = z.object({
  attempt_id: id.optional(),
  diagnostic: diagnosticReportSchema,
  disclaimer: z.string(),
  strengths: z.array(z.string()),
  weaknesses: z.array(z.string()),
  recommended_exercises: z.array(
    z.object({ id, title: z.string(), reason: z.string() }),
  ),
  mistakes: z.array(
    z.object({
      question_id: id,
      prompt: z.string(),
      user_answer: z.string().nullish(),
      correct_answer: z.string().nullish(),
      explanation: z.string().nullish(),
    }),
  ),
});
export type DiagnosticQuestion = z.infer<typeof diagnosticQuestionSchema>;
export type DiagnosticStimulus = z.infer<typeof diagnosticStimulusSchema>;

export function diagnosticDate(value: string) {
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

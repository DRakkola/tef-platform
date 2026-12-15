import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/core/api";
const id = z.string().min(1);
export const accessSchema = z.object({
  feature: z.string(),
  allowed: z.boolean(),
  unlimited: z.boolean(),
  remaining: z.number().nullable(),
  included_limit: z.number().nullable().optional(),
  included_cycle: z
    .enum(["day", "calendar_month", "billing_period", "one_time"])
    .nullish(),
  included_scope: z.literal("section_a").nullish(),
  pack_remaining: z.number().nonnegative().optional(),
  referral_remaining: z.number().nonnegative().optional(),
  reset_at: z.string().nullable(),
  timezone: z.string(),
  credit_cost: z.number(),
  wallet_credit_cost: z.number().nonnegative().optional(),
  credit_balance: z.number(),
  requires_confirmation: z.boolean(),
  enabled: z.boolean(),
  upgrade_path: z.string(),
  alternative_path: z.string(),
  covered_by_session: z.boolean().optional(),
});
export const taskSchema = z.object({
  id,
  title: z.string(),
  description: z.string(),
  task_type: z.string(),
  target_entity_id: id,
  modality: z.string(),
  estimated_minutes: z.number(),
  status: z.string(),
  is_completed: z.boolean(),
  path: z.string(),
  completed_source_id: id.nullable().optional(),
});
export const planSchema = z.object({
  id,
  date: z.string(),
  timezone: z.string(),
  revision: z.number(),
  daily_minutes_available: z.number(),
  estimated_minutes_total: z.number(),
  total_tasks: z.number(),
  completed_tasks: z.number(),
  completion_percentage: z.number(),
  tasks: z.array(taskSchema),
  unavailable_reason: z.string().nullable(),
});
export const coverageSchema = z.object({
  modality: z.enum(["reading", "listening", "writing", "speaking"]),
  state: z.string(),
  trend: z.string().default("insufficient_data"),
  recent_accuracy: z.number().nullable().default(null),
  previous_accuracy: z.number().nullable().default(null),
  fresh_observations: z.number().default(0),
  estimate: z.number().nullable(),
  estimated_level: z.string().nullable(),
  confidence: z.number(),
  independent_observations: z.number(),
  last_observed_at: z.string().nullable(),
});
export const savedBandSchema = z.object({
  band: z.string(),
  source: z.string(),
  recorded_at: z.string(),
  path: z.string(),
});
export const prioritySchema = z.object({
  id:z.uuid(), modality:z.string(), area:z.string(), name:z.string(), reason:z.string(), drill:z.string(),
  completed_at:z.string().nullable(), outcome:z.object({result:z.string(),at:z.string()}).nullable()
});
export const learningProfileSchema=z.object({
  target:z.string(),nclc_target:z.string().nullable(), assessed:z.number(), ready:z.number(),
  modalities:z.array(z.object({
    modality:z.enum(["reading","listening","writing","speaking"]),current:savedBandSchema.nullable(),previous:savedBandSchema.nullable(),baseline:savedBandSchema.nullable(),
    target:z.string(),confidence:z.string(),readiness:z.string(),volume:z.number(),gap:z.number().nullable(),
    skills:z.array(z.object({code:z.string(),label:z.string(),mastery:z.number(),observations:z.number(),guided:z.number(),baseline:z.number().nullable(),previous:z.number().nullable(),current:z.number().nullable(),at:z.string()}))
  })),priorities:z.array(prioritySchema)
});
export const journeySchema = z.object({
  learning_profile:learningProfileSchema.nullish(),
  simulation: z.object({
    kind: z.enum(["practice", "comprehension", "full"]),
    path: z.string().nullable(),
    requirements: z.object({ comprehension: z.boolean(), writing: z.boolean(), speaking: z.boolean() }),
    practice_modality: z.enum(["reading", "listening"]).nullish(),
  }).nullish(),
  cefr_bands: z.record(z.string(), savedBandSchema).default({}),
  reading_diagnostic: z
    .object({
      attempt_id: id,
      estimated_level_label: z.string(),
      practice_priorities: z.array(
        z.object({ skill_id: id, skill_name: z.string() }),
      ),
    })
    .nullable()
    .default(null),
  goal: z
    .object({
      target_level: z.string(),
      target_date: z.string().nullable(),
      assessed_modalities: z.number(),
      confirmed_gaps: z.array(
        z.object({
          skill_id: id,
          skill_name: z.string(),
          modality: z.string(),
          estimate: z.number(),
          target_threshold: z.number(),
          gap: z.number(),
          confidence: z.number(),
        }),
      ),
    })
    .nullable()
    .default(null),
  feedback_pending: z.boolean().default(false),
  feedback_path: z.string().nullable().default(null),
  state: z.string(),
  next_action: z
    .object({
      kind: z.string(),
      title: z.string(),
      reason: z.string(),
      path: z.string(),
      entity_id: id.nullable().optional(),
      estimated_minutes: z.number(),
    })
    .nullable(),
  plan: planSchema,
  coverage: z.array(coverageSchema),
  access: z.array(accessSchema),
  projection_status: z.string(),
  last_calculated_at: z.string().nullable(),
  calculation_version: z.string(),
  weekly_summary: z.object({
    completed_activities: z.number(),
    practice_days: z.number(),
    reviewed_items: z.number(),
    days: z.array(z.object({ date: z.iso.date(), practiced: z.boolean() })).length(7).nullish(),
  }),
  exam_date_passed: z.boolean(),
  inactivity_days: z.number(),
  disclaimer: z.string(),
});
const resultSchema = z.object({
  id,
  exercise_id: id,
  is_correct: z.boolean(),
  points_awarded: z.number(),
  correct_answer: z.string().nullable(),
  explanation: z.string().nullable(),
  distractor_rationale: z.string().nullable().optional(),
  user_response: z.string().nullable(),
});
export const sessionSchema = z.object({
  id,
  mode: z.enum(["standard", "quick"]).default("standard"),
  skill_id: id.nullable(),
  review_id: id.nullable(),
  modality: z.string(),
  status: z.string(),
  answered_count: z.number(),
  total_questions: z.number(),
  items: z.array(
    z.object({
      id,
      exercise_id: id,
      position: z.number(),
      answered: z.boolean(),
      is_review: z.boolean().default(false),
      question: z.object({
        title: z.string(),
        prompt: z.string(),
        instructions: z.string().nullable(),
        passage_text: z.string().nullable(),
        media_url: z.string().nullable(),
        modality: z.string(),
        level: z.string(),
        points: z.number(),
        skills: z.array(z.string()),
        options: z.array(
          z.object({ content: z.string(), order_index: z.number() }),
        ),
      }),
      result: resultSchema.nullable(),
    }),
  ),
});
export const quickStatusSchema = z.object({
  answered_count: z.number().int().nonnegative(),
  total_questions: z.number().int().positive(),
}).nullable();
export const drillSkillSchema = z.object({ id, name: z.string() });
export const drillSchema = z.object({
  id,
  title: z.string(),
  modality: z.enum(["reading", "listening"]),
  level: z.string(),
  skills: z.array(drillSkillSchema),
  reason: z.string().nullish(),
});
export const drillPageSchema = z.object({
  items: z.array(drillSchema),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});
export const drillSkillsPageSchema = drillPageSchema.extend({ items: z.array(drillSkillSchema) });
export const reviewsSchema = z.object({
  items: z.array(
    z.object({
      id,
      entity_id: id,
      entity_type: z.string(),
      next_review_at: z.string().nullable(),
      interval_days: z.number(),
      explanation: z.string().nullable(),
      user_answer: z.string().nullable(),
      correct_answer: z.string().nullable(),
      practice_path: z.string().nullable(),
    }),
  ),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});
const referralFeature = z.enum([
  "exercises",
  "mock_tests",
  "full_mock_tests",
  "ai_writing",
  "ai_speaking",
]);
const referralRate = z.object({
  feature: referralFeature,
  cost: z.number().int().positive(),
  units: z.number().int().positive(),
  available: z.boolean(),
});
export type ReferralRate = z.infer<typeof referralRate>;
export const referralRedemptionSchema = z.object({
  id,
  feature: referralFeature,
  units: z.number().int().positive(),
  credits: z.number().int().positive(),
  expires_at: z.string(),
});
export const referralsSchema = z.object({
  enabled: z.boolean(),
  code: id.nullable(),
  share_path: z.string().nullable(),
  monthly_cap: z.number(),
  reward_per_referral: z.number(),
  credits_earned_this_month: z.number(),
  balance: z.number().default(0),
  reward_days: z.number().default(90),
  rates: z.array(referralRate).default([]),
  allowances: z
    .array(
      z.object({
        feature: referralFeature,
        units: z.number().int().positive(),
        next_expiry: z.string(),
      }),
    )
    .default([]),
  welcome_rewarded: z.boolean().default(false),
  items: z.array(
    z.object({
      id,
      status: z.string(),
      email_verified: z.boolean(),
      diagnostic_completed: z.boolean(),
      practice_days: z.number(),
      reward_credits: z.number(),
      invitee_reward_credits: z.number().default(0),
      rewarded_at: z.string().nullable(),
    }),
  ),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});
export const evidenceSchema = z.object({
  comparison: z.object({
    trend: z.string(),
    previous_accuracy: z.number().nullable(),
    recent_accuracy: z.number().nullable(),
    fresh_observations: z.number(),
  }).nullish(),
  items: z.array(
    z.object({
      id,
      skill_id: id,
      skill_name: z.string(),
      modality: z.string().nullable(),
      source_type: z.string(),
      activity_path: z.string().nullable().optional(),
      normalized_score: z.number(),
      confidence: z.number(),
      observed_at: z.string(),
      calculation_version: z.string(),
      taxonomy_version_id: id.nullable(),
    }),
  ),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
});
export type Journey = z.infer<typeof journeySchema>;
export type AccessDecision = z.infer<typeof accessSchema>;
export type Session = z.infer<typeof sessionSchema>;
export type Plan = z.infer<typeof planSchema>;
export const modalityLabels: Record<string, string> = {
  reading: "Compréhension écrite",
  listening: "Compréhension orale",
  writing: "Expression écrite",
  speaking: "Expression orale",
};
export async function request<T>(
  schema: z.ZodType<T>,
  path: string,
  options: RequestInit = {},
) {
  return schema.parse(
    await apiClient(path, { ...options, credentials: "include" }),
  );
}
export const mutate = (path: string, body?: unknown) =>
  apiClient(path, {
    method: "POST",
    credentials: "include",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
export function useJourney({ refreshOnMount = false } = {}) {
  return useQuery({
    queryKey: ["learning", "journey"],
    queryFn: () => request(journeySchema, "/students/me/journey"),
    staleTime: 10000,
    refetchOnMount: refreshOnMount ? "always" : true,
    refetchInterval: 30000,
    retry: false,
  });
}

export function useLearningAllowances() {
  return useQuery({
    queryKey: ["learning", "allowances"],
    queryFn: () => request(z.array(accessSchema), "/students/me/allowances"),
  });
}
export function useRefreshLearning() {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["learning"] }),
      client.invalidateQueries({ queryKey: ["student"] }),
      client.invalidateQueries({ queryKey: ["practice"] }),
      client.invalidateQueries({ queryKey: ["assessments"] }),
    ]);
}
export function mediaUrl(url: string) {
  try {
    const parsed = new URL(url, window.location.origin);
    return ["http:", "https:"].includes(parsed.protocol)
      ? parsed.href
      : undefined;
  } catch {
    return undefined;
  }
}
export function dateLabel(value: string) {
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

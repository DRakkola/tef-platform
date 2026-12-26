import { z } from "zod";
import { apiClient } from "@/core/api";

const id = z.string().min(1);
export const types = {
  reading: "Compréhension écrite",
  listening: "Compréhension orale",
  mixed: "Lecture et écoute",
} as const;
export const statuses: Record<string, string> = {
  draft: "Brouillon",
  in_review: "En révision",
  approved: "Approuvée",
  rejected: "À corriger",
  published: "Publiée",
  archived: "Archivée",
};
export const attemptStatuses: Record<string, string> = {
  created: "Créée",
  started: "En cours",
  submitted: "Remise",
  expired: "Expirée",
  abandoned: "Abandonnée",
};
export const listFiltersSchema = z.object({
  q: z.string().trim().max(200).catch(""),
  status: z
    .enum([
      "",
      "draft",
      "in_review",
      "approved",
      "rejected",
      "published",
      "archived",
    ])
    .catch(""),
  assessment_type: z.enum(["", "reading", "listening", "mixed"]).catch(""),
  page: z.coerce.number().int().min(1).max(1000000).catch(1),
});
export const formSchema = z.object({
  title: z.string().trim().min(1, "Saisissez un titre.").max(255),
  description: z.string().max(5000),
  assessment_type: z.enum(["reading", "listening", "mixed"]),
  duration_minutes: z.number().min(1).max(1440),
  navigation_policy: z.enum(["free", "linear"]),
  scoring_policy: z.enum(["standard_points", "tef_clb"]),
  max_attempts: z.number().int().min(1).max(100).nullable(),
  pass_percentage: z.number().min(0).max(100).nullable(),
});
export type AssessmentForm = z.infer<typeof formSchema>;
export const cellSchema = z.object({
  section: z.enum(["CE", "CO"]),
  count: z.number().int().min(1).max(80),
  level: z.enum(["A1", "A2", "B1", "B2", "C1", "C2"]).nullable(),
  difficulty: z.number().int().min(1).max(5).nullable(),
  category: z
    .string()
    .regex(/^(CE[1-5]|CO[1-4])$/)
    .nullable(),
  response: z.enum([
    "single_choice",
    "multiple_choice",
    "gap_fill",
    "matching",
    "ordering",
    "short_text",
  ]),
});
export const templateSchema = z.object({
  kind: z.literal("TEST_TEMPLATE"),
  cells: z.array(cellSchema).min(1).max(80),
  skills: z.record(
    z.string().regex(/^\S+$/).max(100),
    z.number().int().min(1).max(80),
  ),
});
export async function saveTemplate(
  id: string,
  values: z.infer<typeof templateSchema>,
) {
  return rowSchema.parse(
    await apiClient(root + "/" + id + "/template", {
      ...options,
      method: "PUT",
      body: JSON.stringify(templateSchema.parse(values)),
    }),
  );
}
const rowSchema = z.object({
  template_config: templateSchema.nullish(),
  id,
  forked_from_id: id.nullable(),
  title: z.string(),
  description: z.string().nullable(),
  assessment_type: z.enum(["reading", "listening", "mixed"]),
  duration_seconds: z.number(),
  navigation_policy: z.enum(["free", "linear"]),
  scoring_policy: z.enum(["standard_points", "tef_clb"]),
  max_attempts: z.number().nullable(),
  pass_percentage: z.number().nullable(),
  status: z.string(),
  is_published: z.boolean(),
  version: z.number(),
  section_count: z.number(),
  question_count: z.number(),
  attempt_count: z.number(),
  active_attempts: z.number(),
  completed_attempts: z.number(),
  average_percentage: z.number().nullable(),
  editable: z.boolean(),
  updated_at: z.string(),
});
export type AssessmentRow = z.infer<typeof rowSchema>;
const pagination = {
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
};
const listSchema = z.object({
  ...pagination,
  items: z.array(rowSchema),
  status_counts: z.record(z.string(), z.number()),
});
const sectionSchema = z.object({
  id,
  title: z.string(),
  instructions: z.string().nullable(),
  passage_text: z.string().nullable(),
  duration_seconds: z.number().nullable(),
  order_index: z.number(),
  question_count: z.number(),
});
export type Section = z.infer<typeof sectionSchema>;
export const sectionFormSchema = z.object({
  title: z.string().trim().min(1, "Saisissez un titre.").max(255),
  instructions: z.string().max(5000),
  passage_text: z.string().max(100000),
  duration_seconds: z.number().int().min(1).max(86400).nullable(),
});
export type SectionForm = z.infer<typeof sectionFormSchema>;
const sectionsSchema = z.object({
  ...pagination,
  items: z.array(sectionSchema),
});
const questionSchema = z.object({
  id,
  prompt: z.string(),
  level: z.string(),
  difficulty: z.number(),
  points: z.number(),
  modality: z.string().nullable(),
  stimulus_title: z.string().nullable(),
  order_index: z.number().nullable(),
  question_version_id: id.nullable(),
});
export type BankQuestion = z.infer<typeof questionSchema>;
const questionsSchema = z.object({
  ...pagination,
  items: z.array(questionSchema),
});
const validationSchema = z.object({
  is_valid: z.boolean(),
  errors: z.array(
    z.object({ field: z.string().nullish(), message: z.string() }),
  ),
  warnings: z.array(
    z.object({ field: z.string().nullish(), message: z.string() }),
  ),
});
export type Validation = z.infer<typeof validationSchema>;
const attemptSchema = z.object({
  id,
  learner_email: z.string().nullable(),
  learner_name: z.string().nullable(),
  status: z.string(),
  started_at: z.string().nullable(),
  expires_at: z.string().nullable(),
  submitted_at: z.string().nullable(),
  answered_count: z.number(),
  question_count: z.number(),
  score_percentage: z.number().nullable(),
  estimated_level: z.string().nullable(),
  version: z.number(),
});
const trackingSchema = z.object({
  ...pagination,
  items: z.array(attemptSchema),
  status_counts: z.record(z.string(), z.number()),
});
const versionsSchema = z.object({
  ...pagination,
  items: z.array(
    z.object({
      id,
      assessment_id: id,
      version: z.number(),
      title: z.string(),
      created_at: z.string(),
      section_count: z.number(),
      question_count: z.number(),
    }),
  ),
});
const root = "/admin/assessments";
export const keys = ["admin", "assessment-management"] as const;
const options = { credentials: "include" as const };
function query(values: Record<string, string | number | undefined>) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values))
    if (value !== undefined && value !== "") params.set(key, String(value));
  return params.toString();
}
export async function listAssessments(filters: {
  q?: string;
  status?: string;
  assessment_type?: string;
  page?: number;
}) {
  return listSchema.parse(
    await apiClient(`${root}?${query({ ...filters, page_size: 20 })}`, options),
  );
}
export async function getAssessment(id: string) {
  return rowSchema.parse(await apiClient(`${root}/${id}`, options));
}
function payload(values: AssessmentForm) {
  const parsed = formSchema.parse(values);
  const { duration_minutes, ...rest } = parsed;
  return {
    ...rest,
    description: rest.description || null,
    duration_seconds: Math.round(duration_minutes * 60),
  };
}
export async function createAssessment(values: AssessmentForm) {
  return rowSchema.parse(
    await apiClient(root, {
      ...options,
      method: "POST",
      body: JSON.stringify(payload(values)),
    }),
  );
}
export async function saveAssessment(id: string, values: AssessmentForm) {
  return rowSchema.parse(
    await apiClient(`${root}/${id}`, {
      ...options,
      method: "PUT",
      body: JSON.stringify(payload(values)),
    }),
  );
}
export async function assessmentAction(
  id: string,
  action: "publish" | "archive" | "fork" | "review",
) {
  return rowSchema.parse(
    await apiClient(`${root}/${id}/${action}`, { ...options, method: "POST" }),
  );
}
export async function validateAssessment(id: string) {
  return validationSchema.parse(
    await apiClient(`${root}/${id}/validate`, { ...options, method: "POST" }),
  );
}
export async function getSections(id: string, page = 1) {
  return sectionsSchema.parse(
    await apiClient(
      `${root}/${id}/sections?${query({ page, page_size: 20 })}`,
      options,
    ),
  );
}
export async function saveSection(
  id: string,
  values: SectionForm,
  sectionId?: string,
) {
  return z.object({ id: z.string(), order_index: z.number() }).parse(
    await apiClient(
      `${root}/${id}/sections${sectionId ? `/${sectionId}` : ""}`,
      {
        ...options,
        method: sectionId ? "PUT" : "POST",
        body: JSON.stringify({
          ...values,
          instructions: values.instructions || null,
          passage_text: values.passage_text || null,
        }),
      },
    ),
  );
}
export async function deleteSection(id: string, sectionId: string) {
  return apiClient<void>(`${root}/${id}/sections/${sectionId}`, {
    ...options,
    method: "DELETE",
  });
}
export async function getBank(
  id: string,
  q: string,
  page: number,
  modality = "",
) {
  return questionsSchema.parse(
    await apiClient(
      `${root}/${id}/bank?${query({ q, page, modality, page_size: 10 })}`,
      options,
    ),
  );
}
export async function getSectionQuestions(
  id: string,
  sectionId: string,
  page = 1,
) {
  return questionsSchema.parse(
    await apiClient(
      `${root}/${id}/sections/${sectionId}/questions?${query({ page, page_size: 20 })}`,
      options,
    ),
  );
}
export async function attachQuestions(
  id: string,
  sectionId: string,
  questionIds: string[],
) {
  return apiClient<void>(`${root}/${id}/sections/${sectionId}/questions`, {
    ...options,
    method: "POST",
    body: JSON.stringify({ question_ids: questionIds }),
  });
}
export async function removeQuestion(
  id: string,
  sectionId: string,
  questionId: string,
) {
  return apiClient<void>(
    `${root}/${id}/sections/${sectionId}/questions/${questionId}`,
    { ...options, method: "DELETE" },
  );
}
export async function move(
  id: string,
  itemId: string,
  direction: "up" | "down",
  sectionId?: string,
) {
  return apiClient<void>(
    `${root}/${id}/sections/${sectionId ? `${sectionId}/questions/${itemId}` : itemId}/move`,
    { ...options, method: "POST", body: JSON.stringify({ direction }) },
  );
}
export async function getTracking(
  id: string,
  q: string,
  status: string,
  page: number,
) {
  return trackingSchema.parse(
    await apiClient(
      `${root}/${id}/attempts?${query({ q, status, page, page_size: 20 })}`,
      options,
    ),
  );
}
export async function getVersions(id: string, page = 1) {
  return versionsSchema.parse(
    await apiClient(
      `${root}/${id}/versions?${query({ page, page_size: 20 })}`,
      options,
    ),
  );
}
export function formDefaults(row?: AssessmentRow): AssessmentForm {
  return row
    ? {
        title: row.title,
        description: row.description || "",
        assessment_type: row.assessment_type,
        duration_minutes: row.duration_seconds / 60,
        navigation_policy: row.navigation_policy,
        scoring_policy: row.scoring_policy,
        max_attempts: row.max_attempts,
        pass_percentage: row.pass_percentage,
      }
    : {
        title: "",
        description: "",
        assessment_type: "reading",
        duration_minutes: 60,
        navigation_policy: "free",
        scoring_policy: "standard_points",
        max_attempts: null,
        pass_percentage: null,
      };
}
export function dateLabel(value: string | null) {
  return value
    ? new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(value))
    : "—";
}

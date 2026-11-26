import { z } from "zod";
import { apiClient, ApiError } from "@/core/api";
import type {
  AssessmentListItem,
  ActiveAttemptSummary,
  AssessmentHistoryItem,
  AssessmentRecommendation,
} from "./types";

export class AuthRequiredError extends Error {
  constructor() {
    super("Votre session a expiré. Reconnectez-vous pour continuer.");
    this.name = "AuthRequiredError";
  }
}
export class AssessmentNotFoundError extends Error {
  constructor() {
    super("Cette évaluation n’est plus disponible.");
    this.name = "AssessmentNotFoundError";
  }
}

export async function studentRequest<T>(
  endpoint: string,
  options: RequestInit = {},
): Promise<T> {
  try {
    return await apiClient<T>(endpoint, { ...options, credentials: "include" });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401)
      throw new AuthRequiredError();
    if (error instanceof ApiError && error.status === 404)
      throw new AssessmentNotFoundError();
    throw error;
  }
}

const itemSchema = z
  .object({
    id: z.string(),
    title: z.string(),
    description: z.string().nullable().optional(),
    assessment_type: z.enum(["reading", "listening", "mixed"]),
    duration_seconds: z.number().nonnegative(),
    estimated_completion_time_minutes: z.number().default(0),
    level: z.string().default("Non précisé"),
    navigation_policy: z.string().default("free"),
    scoring_policy: z.string().default("standard_points"),
    section_count: z.number().default(0),
    question_count: z.number().default(0),
    total_points: z.number().default(0),
  })
  .passthrough();
export const catalogSchema = z.object({
  items: z.array(itemSchema),
  total: z.number().nonnegative().optional(),
  page: z.number().optional(),
  page_size: z.number().optional(),
});
export type CatalogPage = {
  items: AssessmentListItem[];
  total: number;
  page: number;
  page_size: number;
};
export async function fetchCatalog(query: string): Promise<CatalogPage> {
  const raw = await studentRequest<unknown>(`/assessments?${query}`);
  const parsed = catalogSchema.safeParse(
    Array.isArray(raw) ? { items: raw } : raw,
  );
  if (!parsed.success)
    throw new Error("Les simulations n’ont pas pu être chargées. Réessayez.");
  const data = parsed.data;
  return {
    ...data,
    total: data.total ?? data.items.length,
    page: data.page ?? 1,
    page_size: data.page_size ?? 12,
  };
}
export async function fetchActiveAttempt(): Promise<ActiveAttemptSummary | null> {
  return studentRequest("/assessments/me/active-attempt");
}
export async function fetchHistory(
  query = "limit=20",
): Promise<AssessmentHistoryItem[]> {
  const raw = await studentRequest<unknown>(`/assessments/me/history?${query}`);
  return z
    .array(
      z
        .object({
          id: z.string(),
          assessment_id: z.string(),
          title: z.string().default("Simulation"),
          assessment_type: z
            .enum(["reading", "listening", "mixed"])
            .default("reading"),
          level: z.string().default("Non précisé"),
          started_at: z.string().default(""),
          status: z.enum([
            "created",
            "started",
            "submitted",
            "expired",
            "abandoned",
          ]),
        })
        .passthrough(),
    )
    .parse(
      Array.isArray(raw)
        ? raw
        : z.object({ items: z.array(z.unknown()) }).parse(raw).items,
    ) as AssessmentHistoryItem[];
}
export async function fetchRecommendation(): Promise<AssessmentRecommendation | null> {
  return studentRequest("/assessments/me/recommendation");
}

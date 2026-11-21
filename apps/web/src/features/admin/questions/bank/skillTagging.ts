import { z } from "zod";
import { apiClient } from "@/core/api";
import type { QuestionSkillTag } from "../../types";
export const weightingModel = "question_diagnostic_v1";
export const catalogSkillSchema = z.object({
  id: z.guid(),
  code: z.string(),
  name: z.string(),
  dimension: z.enum(["reasoning", "language"]),
  taxonomy_version_id: z.guid(),
  path: z.array(z.string()),
  description: z.string().nullable(),
  practice_focus: z.string().nullable(),
});
export const taggingCatalogSchema = z.object({
  items: z.array(catalogSkillSchema),
  releases: z.array(
    z.object({
      id: z.guid(),
      version: z.string(),
      name: z.string(),
      status: z.enum(["active", "draft", "archived", "deprecated"]),
    }),
  ),
  taxonomy_version_id: z.guid().nullable(),
  total: z.number().int().nonnegative(),
  page: z.number().int().positive(),
  page_size: z.number().int().positive(),
});
export type CatalogSkill = z.infer<typeof catalogSkillSchema>;
export async function fetchTaggingCatalog({
  version,
  search = "",
  dimension = "all",
  modality,
  page = 1,
  size = 10,
}: {
  version?: string;
  search?: string;
  dimension?: string;
  modality?: string | null;
  page?: number;
  size?: number;
}) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(size),
    search,
  });
  if (version) params.set("version_id", version);
  if (dimension !== "all") params.set("dimension", dimension);
  if (
    modality &&
    ["reading", "listening", "writing", "speaking"].includes(modality)
  )
    params.set("modality", modality);
  return taggingCatalogSchema.parse(
    await apiClient<unknown>(`/admin/taxonomy/tagging-catalog?${params}`),
  );
}
const contextSchema = z.object({
  weighting_model: z.literal(weightingModel),
  evidence_type: z.enum(["DIRECT", "SUPPORTING"]),
  rationale: z.string().trim().min(12).max(2000),
  evidence_quote: z.string().max(2000).nullable().optional(),
  basis: z.enum(["EDITORIAL_PROPOSAL", "REVIEWED"]),
  confirmation_method: z.enum(["MANUAL", "USER_BULK"]).nullable().optional(),
});
export function targetingProblems(tags: QuestionSkillTag[]) {
  const problems: string[] = [];
  if (!tags.length) problems.push("Ajoutez au moins une compétence.");
  if (tags.length > 5) problems.push("Gardez au maximum cinq compétences.");
  const total = tags.reduce((sum, t) => sum + t.weight, 0);
  if (!Number.isFinite(total) || Math.abs(total - 1) > 0.001)
    problems.push(
      `La répartition doit atteindre 100 % (actuellement ${Math.round(total * 1000) / 10} %).`,
    );
  if (
    tags.some(
      (t) => !Number.isFinite(t.weight) || t.weight <= 0 || t.weight > 1,
    )
  )
    problems.push("Chaque compétence doit avoir un poids supérieur à 0 %.");
  const primary = tags.filter((t) => t.role === "primary");
  if (primary.length !== 1)
    problems.push("Choisissez une seule compétence principale.");
  else if (primary[0]!.weight < Math.max(...tags.map((t) => t.weight)))
    problems.push(
      "La compétence principale doit avoir le poids le plus élevé.",
    );
  if (tags.some((t) => !contextSchema.safeParse(t.context).success))
    problems.push(
      "Complétez la justification de chaque compétence dans ses détails.",
    );
  return problems;
}
export function pendingTag(tag: QuestionSkillTag): QuestionSkillTag {
  return {
    ...tag,
    context: {
      ...tag.context,
      basis: "EDITORIAL_PROPOSAL",
      confirmation_method: null,
    },
  };
}
export function newTarget(
  skill: CatalogSkill,
  first: boolean,
): QuestionSkillTag {
  return {
    skill_id: skill.id,
    skill_name: skill.name,
    skill_code: skill.code,
    taxonomy_version_id: skill.taxonomy_version_id,
    dimension: skill.dimension,
    role: first ? "primary" : "secondary",
    weight: first ? 1 : 0.1,
    context: {
      weighting_model: weightingModel,
      evidence_type: first ? "DIRECT" : "SUPPORTING",
      rationale: "",
      evidence_quote: null,
      basis: "EDITORIAL_PROPOSAL",
      confirmation_method: null,
    },
  };
}
export const detailSchema = z.object({
  weight: z
    .number({ error: "Saisissez un nombre." })
    .positive("Saisissez un poids supérieur à 0 %.")
    .max(100, "Le poids ne peut pas dépasser 100 %."),
  role: z.enum(["primary", "secondary"]),
  evidence_type: z.enum(["DIRECT", "SUPPORTING"]),
  rationale: z
    .string()
    .trim()
    .min(12, "Expliquez ce choix en au moins 12 caractères.")
    .max(2000),
  evidence_quote: z.string().max(2000),
});
export type TargetDetailValues = z.infer<typeof detailSchema>;

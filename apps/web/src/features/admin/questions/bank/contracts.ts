import { z } from "zod";

export type Json =
  string | number | boolean | null | Json[] | { [key: string]: Json };
const code = z.string().min(1).max(128);
const jsonObject = z.record(z.string(), z.json());
export const referenceSchema = z.object({
  id: code,
  revision: z.number().int().positive(),
});
export const candidateImageSchema = z.object({
  asset: referenceSchema,
  alt: z.string(),
  caption: z.string().nullish(),
});
export const documentTypes = [
  "EMAIL",
  "E_TICKET",
  "EVENT_TICKET",
  "DELIVERY_NOTICE",
  "APPOINTMENT_NOTICE",
  "ENROLMENT_NOTICE",
  "SERVICE_NOTICE",
  "PROPERTY_LISTING",
  "CLASSIFIED_AD",
  "JOB_AD",
  "PRODUCT_LISTING",
  "SERVICE_LISTING",
  "TRAVEL_OFFER",
  "RESTAURANT_LISTING",
  "BOOK_LISTING",
  "PET_AD",
  "NOTICE_SIGN",
  "PUBLIC_NOTICE",
  "PUBLIC_BULLETIN",
  "INTERNAL_MEMO",
  "REGULATIONS",
  "PROCEDURE",
  "CONTRACT_EXCERPT",
  "PRESS_ARTICLE",
  "ARTICLE_EXCERPT",
  "CLOZE_SENTENCE",
  "CLOZE_DOCUMENT",
  "REPORT_INTRO",
  "CHART",
] as const;
export const presentationSchema = z.object({
  version: z.literal("tef.stimulus.presentation.v1.0.0"),
  format: z.literal("GFM"),
  document_type: z.enum(documentTypes),
  markdown: z.string().min(1).max(100000),
  source_block_ids: z.array(code),
  gap_tokens: z.array(
    z.object({
      gap_id: code,
      markdown_token: z.string(),
      display_label: z.string(),
    }),
  ),
  asset_refs: z.array(referenceSchema),
  data_basis: z.enum(["SOURCE_TEXT", "SOURCE_VALUES", "ILLUSTRATIVE_TREND"]),
});
export type Presentation = z.infer<typeof presentationSchema>;
export type Reference = z.infer<typeof referenceSchema>;
export const modalitySchema = z.enum([
  "reading",
  "listening",
  "writing",
  "speaking",
]);
export const modalityLabels = {
  reading: "Compréhension écrite",
  listening: "Compréhension orale",
  writing: "Expression écrite",
  speaking: "Expression orale",
};
export const richBlockSchema = z
  .object({
    block_id: code,
    audience: z.enum(["CANDIDATE", "REVIEW_ONLY", "INTERLOCUTOR", "EVALUATOR"]),
    type: z.enum([
      "paragraph",
      "heading",
      "list",
      "field_group",
      "table",
      "image",
      "audio",
      "dialogue",
    ]),
  })
  .catchall(z.json());
export type RichBlock = z.infer<typeof richBlockSchema>;
export const stimulusSchema = z
  .object({
    id: z.string(),
    title: z.string(),
    modality: modalitySchema,
    version: z.number().int().positive(),
    external_id: code.nullable().optional(),
    source_revision: z.number().nullable().optional(),
    content_text: z.string().nullable().optional(),
    content: z.string().nullable().optional(),
    text_format: z.string().nullable().optional(),
    content_type: z.string().nullable().optional(),
    content_blocks: z.array(richBlockSchema).nullable().optional(),
    media_url: z.string().nullish(),
    audio_media_asset_id: z.string().nullish(),
    linked_question_count: z.number().int().nonnegative().nullish(),
    student_presentation: presentationSchema.nullable().optional(),
    source_metadata: jsonObject.nullable().optional(),
    provenance_payload: jsonObject.nullable().optional(),
  })
  .passthrough();
export type BankStimulus = z.infer<typeof stimulusSchema>;
const memberSchema = z.object({
  id: z.string(),
  version: z.number().int().positive(),
  snapshot: jsonObject,
  display_label: z.string().nullable().optional(),
});
export const groupSnapshotSchema = z.object({
  id: z.string(),
  version: z.number().int().positive(),
  title: z.string(),
  instruction: z.string().nullable(),
  modality: modalitySchema,
  external_id: z.string().nullable().optional(),
  source_revision: z.number().nullable().optional(),
  task_type_id: z.string().nullable(),
  assembly_policy: z.enum(["KEEP_TOGETHER", "MAY_SPLIT", "UNKNOWN"]),
  classification: jsonObject,
  presentation: jsonObject,
  source_metadata: jsonObject,
  stimuli: z.array(memberSchema),
  questions: z.array(memberSchema),
});
export const groupVersionSchema = z.object({
  id: z.string(),
  group_id: z.string(),
  version: z.number().int().positive(),
  snapshot: groupSnapshotSchema,
});
export type GroupVersion = z.infer<typeof groupVersionSchema>;
export type GroupSnapshot = z.infer<typeof groupSnapshotSchema>;
export const groupWriteSchema = z.object({
  title: z.string().trim().min(1, "Donnez un titre au groupe.").max(255),
  instruction: z.string().max(100000).nullable(),
  modality: modalitySchema,
  external_id: z.string().nullable().optional(),
  source_revision: z.number().nullable().optional(),
  task_type_id: z.string().nullable(),
  assembly_policy: z.enum(["KEEP_TOGETHER", "MAY_SPLIT", "UNKNOWN"]),
  classification: z.record(z.string(), z.unknown()),
  presentation: z.record(z.string(), z.unknown()),
  source_metadata: z.record(z.string(), z.unknown()),
  stimuli: z
    .array(
      z.object({
        stimulus_id: z.string(),
        version: z.number().int().positive(),
        display_label: z.string().max(255).nullable(),
      }),
    )
    .max(16),
  questions: z
    .array(
      z.object({
        question_id: z.string(),
        version: z.number().int().positive(),
      }),
    )
    .min(1, "Ajoutez au moins une question.")
    .max(100),
});
export type GroupWrite = z.infer<typeof groupWriteSchema>;
export const selectorSchema = z
  .object({ kind: z.string(), stimulus: referenceSchema, block_id: code })
  .passthrough();
export const publicPreviewSchema = z.object({
  id: z.string(),
  version: z.number(),
  instruction: z.string().nullable(),
  stimuli: z.array(
    z.object({
      id: z.string(),
      version: z.number(),
      reference: referenceSchema.nullable().optional(),
      display_label: z.string().nullable(),
      content_text: z.string().nullable(),
      text_format: z.string(),
      student_presentation: presentationSchema.nullable(),
      audio_assets: z.array(z.object({ id: code, revision: z.number().int().positive() })).optional(),
    }),
  ),
  questions: z.array(
    z.object({
      id: z.string(),
      version: z.number(),
      prompt: z.string(),
      instructions: z.string().nullable(),
      response_type: z.string(),
      response_config: jsonObject.default({}),
      targets: z.array(selectorSchema),
      options: z.array(
        z.object({
          id: z.string(),
          content: z.string(),
          order_index: z.number(),
          stimulus_target: selectorSchema.nullable().optional(),
          image: candidateImageSchema.nullish(),
        }),
      ),
    }),
  ),
});
export type PublicPreview = z.infer<typeof publicPreviewSchema>;
export const pageSchema = <T extends z.ZodType>(item: T) =>
  z.object({
    items: z.array(item),
    total: z.number().int().nonnegative(),
    page: z.number().int().positive(),
    page_size: z.number().int().positive(),
  });
export const assetSchema = z.object({
  path: z.string(),
  url: z.string().url(),
  media_type: z.string(),
  expires_in: z.number(),
});
export type ResolvedAsset = z.infer<typeof assetSchema>;
export function groupPayload(snapshot: GroupSnapshot): GroupWrite {
  const { id: _id, version: _version, questions, stimuli, ...rest } = snapshot;
  return {
    ...rest,
    questions: questions.map((q) => ({
      question_id: q.id,
      version: q.version,
    })),
    stimuli: stimuli.map((s) => ({
      stimulus_id: s.id,
      version: s.version,
      display_label: s.display_label ?? null,
    })),
  };
}
export function groupLabel(group: GroupSnapshot) {
  return group.title === group.external_id
    ? String(
        group.stimuli[0]?.snapshot.title ||
          group.questions[0]?.snapshot.prompt ||
          group.title,
      )
    : group.title;
}

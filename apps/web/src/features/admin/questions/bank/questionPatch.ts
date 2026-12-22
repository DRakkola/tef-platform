import type { QuestionItem } from "../../types";

// A question save must not incidentally rewrite its shared document or replace unchanged options.
export function questionPatch(
  current: Partial<QuestionItem>,
  original: Partial<QuestionItem>,
) {
  const keys = [
    "prompt",
    "question_type",
    "response_type",
    "stimulus_id",
    "stimulus_text",
    "audio_url",
    "media_url",
    "target_cefr",
    "level",
    "difficulty",
    "cognitive_complexity",
    "task_type_id",
    "tef_section",
    "explanation",
    "points",
    "penalty_points",
    "options",
    "skill_tags",
    "scoring_payload",
  ] as const;
  const patch: Record<string, unknown> = {
    expected_version: original.version,
    expected_updated_at: original.updated_at,
  };
  for (const key of keys)
    if (
      current[key] !== undefined &&
      JSON.stringify(current[key]) !== JSON.stringify(original[key])
    )
      patch[key] = current[key];
  return patch as Partial<QuestionItem> & {
    expected_version?: number;
    expected_updated_at?: string;
  };
}

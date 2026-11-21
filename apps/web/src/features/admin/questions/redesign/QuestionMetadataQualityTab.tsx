import { WeightedSkillTagger } from "../bank/WeightedSkillTagger";
import type { QuestionItem } from "../../types";

/** The legacy metadata URL now opens the focused skills workspace. */
export function QuestionMetadataQualityTab({
  question,
  onPatch,
  disabled = false,
}: {
  question: Partial<QuestionItem>;
  onPatch: (patch: Partial<QuestionItem>) => void;
  disabled?: boolean;
}) {
  return (
    <WeightedSkillTagger
      question={question}
      disabled={disabled}
      onChange={(skill_tags) => onPatch({ skill_tags })}
    />
  );
}

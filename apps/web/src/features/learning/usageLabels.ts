export const oralMinutesRule =
  "Le temps de conversation vient de votre formule et des minutes ajoutées avec le Pack Urgence IA.";

export function formatOralTime(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  if (!minutes) return `${remainder} s`;
  return remainder ? `${minutes} min ${remainder} s` : `${minutes} min`;
}

export function formatCreditCount(amount: number) {
  return `${amount} crédit${Math.abs(amount) > 1 ? "s" : ""}`;
}
export const learningFeatureNames: Record<string, string> = {
  exercises: "Questions de pratique",
  mock_tests: "Tests blancs",
  ai_writing: "Corrections écrites IA",
  ai_speaking: "Évaluations orales IA",
  ai_oral_practice: "Conversation IA en direct",
  human_writing: "Correction écrite par un enseignant",
  teacher_lesson: "Cours particulier",
  mock_test: "Tests blancs",
  referral_redemption: "Conversion dans Parrainage",
};

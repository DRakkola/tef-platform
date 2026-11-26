export const assessment = {
  id: "assessment-1",
  forked_from_id: null,
  title: "Simulation de lecture B1",
  description: "Lire et comprendre des documents.",
  assessment_type: "reading",
  duration_seconds: 1800,
  navigation_policy: "free",
  scoring_policy: "standard_points",
  max_attempts: null,
  pass_percentage: null,
  status: "draft",
  is_published: false,
  version: 1,
  section_count: 1,
  question_count: 1,
  attempt_count: 0,
  active_attempts: 0,
  completed_attempts: 0,
  average_percentage: null,
  editable: true,
  updated_at: "2026-11-21T10:00:00Z",
};
export const section = {
  id: "section-1",
  title: "Lecture pratique",
  instructions: "Choisissez une réponse.",
  passage_text: null,
  duration_seconds: null,
  order_index: 0,
  question_count: 1,
};
export const question = {
  id: "question-1",
  prompt: "Quel délai doit être respecté ?",
  level: "B1",
  difficulty: 3,
  points: 1,
  modality: "reading",
  stimulus_title: "Avis de réservation",
  order_index: 0,
  question_version_id: "version-1",
};
export function page<T>(items: T[], pageSize = 20) {
  return { items, total: items.length, page: 1, page_size: pageSize };
}
export function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

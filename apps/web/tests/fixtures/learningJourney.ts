export const ids = {
  exercise: "11111111-1111-4111-8111-111111111111",
  session: "22222222-2222-4222-8222-222222222222",
  item: "33333333-3333-4333-8333-333333333333",
  task: "44444444-4444-4444-8444-444444444444",
  plan: "55555555-5555-4555-8555-555555555555",
};
export const access = {
  feature: "exercises",
  allowed: true,
  unlimited: false,
  remaining: 10,
  reset_at: "2026-11-26T00:00:00Z",
  timezone: "UTC",
  credit_cost: 0,
  credit_balance: 0,
  requires_confirmation: false,
  enabled: true,
  upgrade_path: "/billing",
  alternative_path: "/progress",
};
export const simulationQuote = {
  allowed: true,
  lines: [{
    component: "comprehension",
    source: "included",
    wallet_cost: 0,
    wallet_balance: 0,
    included_remaining: 1,
    pack_remaining: 0,
    referral_remaining: 0,
    reset_at: null,
  }],
  deadline: null,
  referral_cost: 0,
  referral_balance: 0,
  quote_key: "a".repeat(64),
  message: null,
};
export const task = {
  id: ids.task,
  title: "Pratiquer les annonces",
  description: "Une activité sur les informations explicites.",
  task_type: "exercise",
  target_entity_id: ids.exercise,
  skill_name: "Lecture",
  modality: "reading",
  estimated_minutes: 3,
  priority: "high",
  status: "pending",
  is_completed: false,
  path: `/practice/start?exercise=${ids.exercise}`,
  completed_source_id: null,
};
export const journey = {
  state: "practice_due",
  next_action: {
    kind: "exercise",
    title: task.title,
    reason: task.description,
    path: task.path,
    entity_id: ids.exercise,
    estimated_minutes: 3,
  },
  plan: {
    id: ids.plan,
    date: "2026-11-25",
    timezone: "UTC",
    revision: 1,
    daily_minutes_available: 30,
    estimated_minutes_total: 3,
    total_estimated_minutes: 3,
    total_tasks: 1,
    completed_tasks: 0,
    completion_percentage: 0,
    tasks: [task],
    unavailable_reason: null,
  },
  coverage: ["reading", "listening", "writing", "speaking"].map((modality) => ({
    modality,
    state: modality === "reading" ? "preliminary" : "not_assessed",
    estimate: null,
    estimated_level: null,
    confidence: modality === "reading" ? 0.2 : 0,
    independent_observations: modality === "reading" ? 1 : 0,
    last_observed_at: null,
    trend: "insufficient_data",
    recent_accuracy: null,
    previous_accuracy: null,
    fresh_observations: 0,
  })),
  access: [access],
  projection_status: "pending",
  last_calculated_at: null,
  calculation_version: "v3.0.0-learning-journey",
  weekly_summary: {
    completed_activities: 1,
    practice_days: 1,
    reviewed_items: 0,
  },
  exam_date_passed: false,
  inactivity_days: 0,
  disclaimer: "Estimation d’entraînement, sans valeur officielle.",
};
export const question = {
  id: ids.exercise,
  title: "Avis de réservation",
  prompt: "Quand annuler ?",
  instructions: null,
  passage_text: "Annulation sans frais jusqu’à 48 heures avant l’arrivée.",
  media_url: null,
  modality: "reading",
  level: "B1",
  points: 1,
  skills: ["Repérage d’informations"],
  options: [
    { content: "48 heures avant", order_index: 0 },
    { content: "Après le séjour", order_index: 1 },
  ],
};
export const session = {
  id: ids.session,
  skill_id: null,
  review_id: null,
  modality: "reading",
  status: "started",
  answered_count: 0,
  total_questions: 1,
  items: [
    {
      id: ids.item,
      exercise_id: ids.exercise,
      position: 0,
      answered: false,
      question,
      result: null as null | {
        id: string;
        exercise_id: string;
        is_correct: boolean;
        points_awarded: number;
        correct_answer: string;
        explanation: string;
        user_response: string;
      },
    },
  ],
};

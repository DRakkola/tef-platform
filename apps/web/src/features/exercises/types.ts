/**
 * Types and interfaces for the Student Exercise Player and Practice Catalog.
 */

export interface ExerciseOption {
  id?: string
  content: string
  order_index?: number
  original_index?: number
}

export interface ExerciseDetail {
  id: string
  title: string
  instructions?: string | null
  domain?: string
  category: string
  level: string
  difficulty: number
  question_type: string
  response_type?: string | null
  prompt: string
  points: number
  options: ExerciseOption[]
  skills: string[]
  passage_text?: string | null
  media_url?: string | null
  allow_pause?: boolean
  allow_seek?: boolean
  allow_replay?: boolean
  max_replays?: number
  estimated_duration_minutes?: number
}

// Backward compatibility alias for catalog views
export type Exercise = ExerciseDetail

export interface ExerciseAttemptResult {
  id: string
  user_id?: string
  exercise_id?: string
  exercise_version_id?: string | null
  idempotency_key?: string | null
  is_correct: boolean
  points_awarded: number
  user_response?: string | null
  correct_answer?: string | null
  explanation?: string | null
  distractor_rationale?: string | null
  attempted_at?: string
  // Legacy aliases
  exerciseId?: string
  scoreAchieved?: number
}

export type ExerciseState =
  | "loading"
  | "ready"
  | "submitting"
  | "feedback"
  | "completed"
  | "error"
  | "network_error"

export interface NextRecommendedActivity {
  id: string
  title: string
  category: string
  level: string
  duration_minutes?: number
  reason: string
  entity_id: string
  entity_type?: string
}

export interface ReassessmentRecommendation {
  should_reassess: boolean
  status:
    | "eligible"
    | "in_progress"
    | "insufficient_practice"
    | "cooldown_active"
    | "recently_completed"
    | "no_assessment_available"
    | string
  reason: string
  skill_id?: string | null
  skill_name?: string | null
  practice_count: number
  required_practice_count: number
  suggested_assessment_id?: string | null
  suggested_assessment_title?: string | null
  active_attempt_id?: string | null
  cooldown_days_remaining?: number | null
  last_attempt_date?: string | null
  generated_at?: string
}

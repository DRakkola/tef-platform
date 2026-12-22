/**
 * API client functions for Content Management / Content Studio.
 */

import { apiClient } from "@/core/api";
import { z } from "zod";
import { getApiUrl } from "@/core/config";
import type {
  AdminStimulus,
  AssessmentItem,
  AssessmentSectionItem,
  AssessmentVersionItem,
  AuditEventItem,
  ContentReviewItem,
  ContentStatus,
  ExerciseItem,
  ExerciseImportJobItem,
  ExerciseImportRowItem,
  DeleteStagedRowResponse,
  DeleteStagedRowsBatchResponse,
  DeleteImportJobResponse,
  JobCommitEligibilityResult,
  JobCommitResult,
  CommitRowOutcomeItem,
  AuditLogItem,
  MediaAssetItem,
  QuestionCreatePayload,
  QuestionFilterParams,
  QuestionItem,
  QuestionSkillTag,
  QuestionValidationResult,
  QuestionVersionItem,
  AIBatchGenerationResponse,
  AIGenerationJobCreateResponse,
  AIGenerationJobResponse,
  AIQuestionGenerationRequest,
  AIReviewReport,
  AIStimulusCandidate,
  AIStimulusGenerationRequest,
  CandidateCreateDraftRequest,
  CandidateRegenerateRequest,
  CandidateReviewRequest,
  SkillItem,
  SubSkill,
  TaskFormatCatalogResponse,
  ValidationReport,
  WritingTaskItem,
  BulkActionRequest,
  BulkActionResponse,
  BulkImportCommitResponse,
  BulkImportQuestionItem,
  BulkParseResponse,
  AIAutoTagAndFormatResponse,
  AIExerciseGenerationRequest,
  AIExerciseGenerationResponse,
  AIBatchQuestionGenerationRequest,
  AIBatchQuestionGenerationResponse,
  ExerciseImportPasteJsonRequest,
} from "./types";

// ---------------------------------------------------------------------------
// Skills & Subskills
// ---------------------------------------------------------------------------

export async function fetchSkills(): Promise<SkillItem[]> {
  return apiClient<SkillItem[]>("/admin/content/skills");
}

export async function createSkill(payload: {
  code: string;
  name: string;
  category: string;
  description?: string;
  is_active?: boolean;
}): Promise<SkillItem> {
  return apiClient<SkillItem>("/admin/content/skills", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateSkill(
  id: string,
  payload: {
    code?: string;
    name?: string;
    category?: string;
    description?: string;
    is_active?: boolean;
  }
): Promise<SkillItem> {
  return apiClient<SkillItem>(`/admin/content/skills/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteSkill(id: string): Promise<void> {
  return apiClient<void>(`/admin/content/skills/${id}`, {
    method: "DELETE",
  });
}

export async function createSubSkill(
  skillId: string,
  payload: { code: string; name: string; description?: string }
): Promise<SubSkill> {
  return apiClient<SubSkill>(`/admin/content/skills/${skillId}/subskills`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateSubSkill(
  subskillId: string,
  payload: { name?: string; description?: string }
): Promise<SubSkill> {
  return apiClient<SubSkill>(`/admin/content/subskills/${subskillId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteSubSkill(subskillId: string): Promise<void> {
  return apiClient<void>(`/admin/content/subskills/${subskillId}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Assessments
// ---------------------------------------------------------------------------

export async function fetchAssessments(params?: {
  status?: ContentStatus;
  assessment_type?: string;
  page?: number;
  page_size?: number;
}): Promise<{ items: AssessmentItem[]; total: number }> {
  const query = new URLSearchParams();
  if (params?.status) query.set("status", params.status);
  if (params?.assessment_type) query.set("assessment_type", params.assessment_type);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: AssessmentItem[]; total: number }>(
    `/admin/content/assessments${qs ? `?${qs}` : ""}`
  );
}

export async function getAssessment(id: string): Promise<AssessmentItem> {
  return apiClient<AssessmentItem>(`/admin/content/assessments/${id}`);
}

export async function createAssessment(payload: {
  title: string;
  description?: string;
  assessment_type: string;
  duration_seconds: number;
  navigation_policy?: string;
  scoring_policy?: string;
  pass_percentage?: number;
  status?: ContentStatus;
}): Promise<AssessmentItem> {
  return apiClient<AssessmentItem>("/admin/content/assessments", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAssessment(
  id: string,
  payload: Partial<AssessmentItem>
): Promise<AssessmentItem> {
  return apiClient<AssessmentItem>(`/admin/content/assessments/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function addAssessmentSection(
  assessmentId: string,
  payload: {
    title: string;
    instructions?: string;
    order_index?: number;
    time_limit_seconds?: number;
    media_url?: string;
    passage_text?: string;
  }
): Promise<AssessmentSectionItem> {
  return apiClient<AssessmentSectionItem>(
    `/admin/content/assessments/${assessmentId}/sections`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function addSectionQuestion(
  sectionId: string,
  payload: {
    prompt: string;
    question_type: string;
    order_index?: number;
    difficulty?: number;
    level?: string;
    explanation?: string;
    points?: number;
    penalty_points?: number;
    media_url?: string;
    options: Array<{
      content: string;
      order_index?: number;
      is_correct: boolean;
      explanation?: string;
    }>;
    skill_tags?: QuestionSkillTag[];
  }
): Promise<QuestionItem> {
  return apiClient<QuestionItem>(
    `/admin/content/sections/${sectionId}/questions`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function validateAssessment(id: string): Promise<ValidationReport> {
  return apiClient<ValidationReport>(
    `/admin/content/assessments/${id}/validate`,
    { method: "POST" }
  );
}

export async function publishAssessment(id: string): Promise<AssessmentItem> {
  return apiClient<AssessmentItem>(
    `/admin/content/assessments/${id}/publish`,
    { method: "POST" }
  );
}

export async function forkAssessmentVersion(id: string): Promise<AssessmentItem> {
  return apiClient<AssessmentItem>(
    `/admin/content/assessments/${id}/new-version`,
    { method: "POST" }
  );
}

export async function submitAssessmentForReview(
  id: string,
  comments?: string
): Promise<ContentReviewItem> {
  return apiClient<ContentReviewItem>(
    `/admin/content/assessments/${id}/submit-review`,
    {
      method: "POST",
      body: JSON.stringify({ comments }),
    }
  );
}

export async function fetchAssessmentVersions(
  id: string
): Promise<AssessmentVersionItem[]> {
  return apiClient<AssessmentVersionItem[]>(
    `/admin/content/assessments/${id}/versions`
  );
}

// ---------------------------------------------------------------------------
// Standalone Questions (Question V2 Workspace)
// ---------------------------------------------------------------------------

export async function fetchQuestions(
  params?: QuestionFilterParams
): Promise<{ items: QuestionItem[]; total: number; page?: number; page_size?: number }> {
  const query = new URLSearchParams();
  if (params?.search) query.set("search", params.search);
  if (params?.section_id) query.set("section_id", params.section_id);
  if (params?.tef_section) query.set("tef_section", params.tef_section);
  if (params?.modality && params.modality !== "all") query.set("modality", params.modality);
  if (params?.task_type_id && params.task_type_id !== "all") query.set("task_type_id", params.task_type_id);
  if (params?.response_type && params.response_type !== "all") query.set("response_type", params.response_type);
  if (params?.target_cefr && params.target_cefr !== "all") query.set("target_cefr", params.target_cefr);
  if (params?.difficulty !== undefined) query.set("difficulty", params.difficulty.toString());
  if (params?.status && params.status !== "all") query.set("status", params.status);
  if (params?.validation_status && params.validation_status !== "all") query.set("validation_status", params.validation_status);
  if (params?.sort_by) query.set("sort_by", params.sort_by);
  if (params?.sort_order) query.set("sort_order", params.sort_order);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: QuestionItem[]; total: number; page?: number; page_size?: number }>(
    `/admin/content/questions${qs ? `?${qs}` : ""}`
  );
}

export async function getQuestion(id: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}`);
}

export async function createQuestion(payload: QuestionCreatePayload): Promise<QuestionItem> {
  return apiClient<QuestionItem>("/admin/content/questions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateQuestion(
  id: string,
  payload: Partial<QuestionItem> & { expected_version?: number; expected_updated_at?: string }
): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function validateQuestion(id: string): Promise<QuestionValidationResult> {
  const raw = await apiClient<any>(`/admin/content/questions/${id}/validate`, {
    method: "POST",
  });
  const errors = (raw.errors || []).map((e: any) => ({
    ...e,
    severity: e.severity || "blocking",
  }));
  const warnings = (raw.warnings || []).map((w: any) => ({
    ...w,
    severity: w.severity || "warning",
  }));
  const info = (raw.informational || []).map((i: any) => ({
    ...i,
    severity: i.severity || "info",
  }));
  const combinedIssues = raw.issues && Array.isArray(raw.issues) ? raw.issues : [...errors, ...warnings, ...info];

  return {
    valid: raw.valid ?? (errors.length === 0),
    is_valid: raw.valid ?? raw.is_valid ?? (errors.length === 0),
    status: raw.status || (errors.length > 0 ? "invalid" : warnings.length > 0 ? "warning" : "valid"),
    issues: combinedIssues,
    errors,
    warnings,
    informational: info,
    checked_at: raw.validated_at || raw.checked_at || new Date().toISOString(),
    validated_at: raw.validated_at || raw.checked_at,
  };
}

export async function regenerateDraftComponent(
  questionId: string,
  payload: {
    component: string;
    model?: string;
    temperature?: number;
    prompt_guidance?: string;
    force_simulation?: boolean;
  }
): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${questionId}/regenerate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}


export async function submitQuestionForReview(id: string, comments?: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/submit-review`, {
    method: "POST",
    body: JSON.stringify({ comments }),
  });
}

export async function approveQuestion(id: string, notes?: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/approve`, {
    method: "POST",
    body: JSON.stringify({ notes }),
  });
}

export async function rejectQuestion(id: string, notes?: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/reject`, {
    method: "POST",
    body: JSON.stringify({ notes }),
  });
}

export async function revertQuestionToDraft(id: string, reason?: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/revert-draft`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export async function publishQuestion(id: string, changelog?: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/publish`, {
    method: "POST",
    body: JSON.stringify({ changelog }),
  });
}

export async function archiveQuestion(id: string, reason?: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/archive`, {
    method: "POST",
    body: JSON.stringify({ notes: reason }),
  });
}

export async function createDraftVersion(id: string, changelog?: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/create-draft-version`, {
    method: "POST",
    body: JSON.stringify({ changelog }),
  });
}

export async function forkQuestion(
  id: string,
  payload?: { prompt_prefix?: string; changelog?: string }
): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/fork`, {
    method: "POST",
    body: JSON.stringify(payload || {}),
  });
}

export async function forkQuestionVersion(id: string): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${id}/new-version`, {
    method: "POST",
  });
}

export async function fetchQuestionVersions(id: string): Promise<QuestionVersionItem[]> {
  return apiClient<QuestionVersionItem[]>(`/admin/content/questions/${id}/versions`);
}

export async function getQuestionVersion(id: string, versionNumber: number): Promise<QuestionVersionItem> {
  return apiClient<QuestionVersionItem>(`/admin/content/questions/${id}/versions/${versionNumber}`);
}

export async function getQuestionHistory(id: string): Promise<AuditEventItem[]> {
  return apiClient<AuditEventItem[]>(`/admin/content/questions/${id}/history`);
}

// ---------------------------------------------------------------------------
// Stimuli
// ---------------------------------------------------------------------------

export async function fetchStimuli(params?: {
  modality?: string;
  search?: string;
  page?: number;
  page_size?: number;
}): Promise<{ items: AdminStimulus[]; total: number; page?: number; page_size?: number }> {
  const query = new URLSearchParams();
  if (params?.modality && params.modality !== "all") query.set("modality", params.modality);
  if (params?.search) query.set("search", params.search);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: AdminStimulus[]; total: number; page?: number; page_size?: number }>(
    `/admin/content/stimuli${qs ? `?${qs}` : ""}`
  );
}

export async function getStimulus(id: string): Promise<AdminStimulus> {
  return apiClient<AdminStimulus>(`/admin/content/stimuli/${id}`);
}

export async function createStimulus(payload: Partial<AdminStimulus>): Promise<AdminStimulus> {
  return apiClient<AdminStimulus>("/admin/content/stimuli", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// ---------------------------------------------------------------------------
// Exercises
// ---------------------------------------------------------------------------

export async function fetchExercises(params?: {
  q?: string;
  domain?: string;
  category?: string;
  level?: string;
  status?: ContentStatus;
  skill_id?: string;
  page?: number;
  page_size?: number;
}): Promise<{ items: ExerciseItem[]; total: number }> {
  const query = new URLSearchParams();
  if (params?.q) query.set("q", params.q);
  if (params?.domain) query.set("domain", params.domain);
  if (params?.category) query.set("category", params.category);
  if (params?.level) query.set("level", params.level);
  if (params?.status) query.set("status", params.status);
  if (params?.skill_id) query.set("skill_id", params.skill_id);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: ExerciseItem[]; total: number }>(
    `/admin/content/exercises${qs ? `?${qs}` : ""}`
  );
}

export async function fetchExercise(id: string): Promise<ExerciseItem> {
  return apiClient<ExerciseItem>(`/admin/content/exercises/${id}`);
}

export async function createExercise(payload: {
  title: string;
  prompt: string;
  domain?: string;
  category: string;
  level: string;
  difficulty: number;
  response_type?: string;
  passage_text?: string | null;
  media_url?: string | null;
  points?: number;
  instructions?: string;
  explanation?: string;
  options_payload: any[];
  status?: ContentStatus;
  skill_tags?: any[];
  skill_ids?: string[];
}): Promise<ExerciseItem> {
  return apiClient<ExerciseItem>("/admin/content/exercises", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function aiGenerateExercise(
  payload: AIExerciseGenerationRequest
): Promise<AIExerciseGenerationResponse> {
  return apiClient<AIExerciseGenerationResponse>("/admin/content/exercises/ai-generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function generateExerciseBatch(
  payload: AIBatchQuestionGenerationRequest
): Promise<AIBatchQuestionGenerationResponse> {
  return apiClient<AIBatchQuestionGenerationResponse>("/admin/content/exercises/generate-batch", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateExercise(
  id: string,
  payload: Partial<ExerciseItem>
): Promise<ExerciseItem> {
  return apiClient<ExerciseItem>(`/admin/content/exercises/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function publishExercise(id: string): Promise<ExerciseItem> {
  return apiClient<ExerciseItem>(`/admin/content/exercises/${id}/publish`, {
    method: "POST",
  });
}

export async function archiveExercise(id: string): Promise<ExerciseItem> {
  return apiClient<ExerciseItem>(`/admin/content/exercises/${id}/archive`, {
    method: "POST",
  });
}

export async function forkExerciseVersion(id: string): Promise<ExerciseItem> {
  return apiClient<ExerciseItem>(`/admin/content/exercises/${id}/new-version`, {
    method: "POST",
  });
}

export async function fetchExerciseVersions(id: string): Promise<any[]> {
  return apiClient<any[]>(`/admin/content/exercises/${id}/versions`);
}

export async function fetchExerciseAuditLogs(
  exerciseId: string
): Promise<{ items: AuditLogItem[]; total: number }> {
  return apiClient<{ items: AuditLogItem[]; total: number }>(
    `/admin/audit-logs?entity_type=exercise&entity_id=${exerciseId}&page_size=50`
  );
}

// ---------------------------------------------------------------------------
// Exercise Mass Import Studio APIs
// ---------------------------------------------------------------------------

export async function fetchExerciseImportJobs(
  page: number = 1,
  pageSize: number = 20
): Promise<{ items: ExerciseImportJobItem[]; total: number }> {
  return apiClient<{ items: ExerciseImportJobItem[]; total: number }>(
    `/admin/content/exercises/import/jobs?page=${page}&page_size=${pageSize}`
  );
}

export async function fetchExerciseImportJob(jobId: string): Promise<ExerciseImportJobItem> {
  return apiClient<ExerciseImportJobItem>(`/admin/content/exercises/import/jobs/${jobId}`);
}

export async function fetchExerciseImportRows(
  jobId: string,
  params?: {
    status?: string;
    page?: number;
    pageSize?: number;
    page_size?: number;
  }
): Promise<{ items: ExerciseImportRowItem[]; total: number }> {
  const query = new URLSearchParams();
  if (params?.status) query.set("status", params.status);
  if (params?.page) query.set("page", params.page.toString());
  const ps = params?.pageSize ?? params?.page_size;
  if (ps) query.set("page_size", ps.toString());

  const qs = query.toString();
  return apiClient<{ items: ExerciseImportRowItem[]; total: number }>(
    `/admin/content/exercises/import/jobs/${jobId}/rows${qs ? `?${qs}` : ""}`
  );
}

export async function fetchAllExerciseImportRows(
  params?: {
    jobId?: string;
    job_id?: string;
    status?: string;
    validation_status?: string;
    duplicate_status?: string;
    commit_status?: string;
    page?: number;
    pageSize?: number;
    page_size?: number;
  }
): Promise<{ items: ExerciseImportRowItem[]; total: number }> {
  const query = new URLSearchParams();
  const jid = params?.jobId ?? params?.job_id;
  if (jid) query.set("job_id", jid);
  const st = params?.status ?? params?.validation_status;
  if (st) query.set("status", st);
  if (params?.duplicate_status) query.set("duplicate_status", params.duplicate_status);
  if (params?.commit_status) query.set("commit_status", params.commit_status);
  if (params?.page) query.set("page", params.page.toString());
  const ps = params?.pageSize ?? params?.page_size;
  if (ps) query.set("page_size", ps.toString());

  const qs = query.toString();
  return apiClient<{ items: ExerciseImportRowItem[]; total: number }>(
    `/admin/content/exercises/import/rows${qs ? `?${qs}` : ""}`
  );
}

export async function commitArbitraryExerciseImportRows(
  rowIds: string[]
): Promise<{
  total_processed: number;
  committed_count: number;
  skipped_count: number;
  failed_count: number;
  already_committed_count: number;
  outcomes: any[];
}> {
  return apiClient(`/admin/content/exercises/import/commit-rows`, {
    method: "POST",
    body: JSON.stringify({ row_ids: rowIds }),
  });
}

export async function fetchExerciseImportRow(rowId: string): Promise<ExerciseImportRowItem> {
  return apiClient<ExerciseImportRowItem>(`/admin/content/exercises/import/rows/${rowId}`);
}

export async function uploadExerciseImportFile(file: File): Promise<ExerciseImportJobItem> {
  const formData = new FormData();
  formData.append("file", file);
  return apiClient<ExerciseImportJobItem>("/admin/content/exercises/import/upload", {
    method: "POST",
    body: formData,
  });
}

export async function pasteExerciseImportJson(
  payload: ExerciseImportPasteJsonRequest
): Promise<ExerciseImportJobItem> {
  return apiClient<ExerciseImportJobItem>("/admin/content/exercises/import/paste-json", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function resolveJobTaxonomy(
  jobId: string,
  params?: {
    include_ai?: boolean;
    force_reclassify?: boolean;
    provider?: string;
    model?: string;
  }
): Promise<ExerciseImportJobItem> {
  return apiClient<ExerciseImportJobItem>(
    `/admin/content/exercises/import/jobs/${jobId}/resolve-taxonomy`,
    {
      method: "POST",
      body: JSON.stringify({
        include_ai: params?.include_ai ?? true,
        force_reclassify: params?.force_reclassify ?? false,
      }),
    }
  );
}

export async function reviewRowTaxonomy(
  rowId: string,
  payload: {
    action: "accept" | "reject" | "override";
    primary_skill_id?: string;
    skill_id?: string;
    subskill_id?: string;
    notes?: string;
  }
): Promise<ExerciseImportRowItem> {
  const bodyPayload = {
    action: payload.action,
    primary_skill_id: payload.primary_skill_id || payload.skill_id,
    subskill_id: payload.subskill_id,
    notes: payload.notes,
  };
  return apiClient<ExerciseImportRowItem>(
    `/admin/content/exercises/import/rows/${rowId}/review-taxonomy`,
    {
      method: "POST",
      body: JSON.stringify(bodyPayload),
    }
  );
}

export async function detectJobDuplicates(jobId: string): Promise<any> {
  return apiClient<any>(
    `/admin/content/exercises/import/jobs/${jobId}/detect-duplicates`,
    {
      method: "POST",
    }
  );
}

export async function resolveRowDuplicate(
  rowId: string,
  payload: {
    resolution: "keep_as_new" | "skip";
    notes?: string;
  }
): Promise<ExerciseImportRowItem> {
  return apiClient<ExerciseImportRowItem>(
    `/admin/content/exercises/import/rows/${rowId}/resolve-duplicate`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function fetchJobCommitEligibility(
  jobId: string
): Promise<JobCommitEligibilityResult> {
  return apiClient<JobCommitEligibilityResult>(
    `/admin/content/exercises/import/jobs/${jobId}/commit-eligibility`
  );
}

export async function commitExerciseImportJob(
  jobId: string,
  payload?: {
    row_ids?: string[];
    batch_size?: number;
  }
): Promise<JobCommitResult> {
  return apiClient<JobCommitResult>(
    `/admin/content/exercises/import/jobs/${jobId}/commit`,
    {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }
  );
}

export async function fetchJobCommitOutcomes(
  jobId: string
): Promise<CommitRowOutcomeItem[]> {
  return apiClient<CommitRowOutcomeItem[]>(
    `/admin/content/exercises/import/jobs/${jobId}/commit-outcomes`
  );
}

export async function deleteExerciseImportRow(
  rowId: string
): Promise<DeleteStagedRowResponse> {
  return apiClient<DeleteStagedRowResponse>(`/admin/content/exercises/import/rows/${rowId}`, {
    method: "DELETE",
  });
}

export async function deleteExerciseImportRowsBatch(
  rowIds: string[]
): Promise<DeleteStagedRowsBatchResponse> {
  return apiClient<DeleteStagedRowsBatchResponse>(
    "/admin/content/exercises/import/rows/batch-delete",
    {
      method: "POST",
      body: JSON.stringify({ row_ids: rowIds }),
    }
  );
}

export async function deleteExerciseImportJob(
  jobId: string
): Promise<DeleteImportJobResponse> {
  return apiClient<DeleteImportJobResponse>(`/admin/content/exercises/import/jobs/${jobId}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Writing Tasks
// ---------------------------------------------------------------------------

export async function fetchWritingTasks(params?: {
  task_type?: string;
  level?: string;
  status?: ContentStatus;
  page?: number;
  page_size?: number;
}): Promise<{ items: WritingTaskItem[]; total: number }> {
  const query = new URLSearchParams();
  if (params?.task_type) query.set("task_type", params.task_type);
  if (params?.level) query.set("level", params.level);
  if (params?.status) query.set("status", params.status);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: WritingTaskItem[]; total: number }>(
    `/admin/content/writing-tasks${qs ? `?${qs}` : ""}`
  );
}

export async function createWritingTask(payload: {
  title: string;
  task_type: string;
  prompt: string;
  stimulus_text?: string;
  min_words: number;
  max_words: number;
  duration_minutes: number;
  target_level: string;
  status?: ContentStatus;
}): Promise<WritingTaskItem> {
  return apiClient<WritingTaskItem>("/admin/content/writing-tasks", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateWritingTask(
  id: string,
  payload: Partial<WritingTaskItem>
): Promise<WritingTaskItem> {
  return apiClient<WritingTaskItem>(`/admin/content/writing-tasks/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function publishWritingTask(id: string): Promise<WritingTaskItem> {
  return apiClient<WritingTaskItem>(`/admin/content/writing-tasks/${id}/publish`, {
    method: "POST",
  });
}

export async function forkWritingTaskVersion(id: string): Promise<WritingTaskItem> {
  return apiClient<WritingTaskItem>(
    `/admin/content/writing-tasks/${id}/new-version`,
    { method: "POST" }
  );
}

export async function fetchWritingTaskVersions(id: string): Promise<any[]> {
  return apiClient<any[]>(`/admin/content/writing-tasks/${id}/versions`);
}

// ---------------------------------------------------------------------------
// Media Assets
// ---------------------------------------------------------------------------

export async function fetchMediaAssets(params?: {
  media_type?: string;
  page?: number;
  page_size?: number;
}): Promise<{ items: MediaAssetItem[]; total: number }> {
  const query = new URLSearchParams();
  if (params?.media_type) query.set("media_type", params.media_type);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: MediaAssetItem[]; total: number }>(
    `/admin/media${qs ? `?${qs}` : ""}`
  );
}

export async function uploadMediaAsset(
  file: File,
  title: string,
  mediaType: string,
  isPublic: boolean = false
): Promise<MediaAssetItem> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("title", title);
  formData.append("media_type", mediaType);
  formData.append("is_public", isPublic ? "true" : "false");

  return apiClient<MediaAssetItem>("/admin/media/upload", {
    method: "POST",
    body: formData,
  });
}

export async function getMediaPresignedUrl(
  mediaId: string,
  expiresSeconds: number = 3600
): Promise<{ url: string; expires_in: number }> {
  const result = z.object({
    download_url: z.string().url(),
    expires_in_seconds: z.number().int().positive(),
  }).parse(await apiClient<unknown>(
    `/admin/media/${mediaId}/presigned-url?expires_in=${expiresSeconds}`
  ));
  return { url: result.download_url, expires_in: result.expires_in_seconds };
}

export async function deleteMediaAsset(mediaId: string): Promise<void> {
  return apiClient<void>(`/admin/media/${mediaId}`, {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Review Queue
// ---------------------------------------------------------------------------

export async function fetchReviews(params?: {
  status?: string;
  entity_type?: string;
  page?: number;
  page_size?: number;
}): Promise<{ items: ContentReviewItem[]; total: number }> {
  const query = new URLSearchParams();
  if (params?.status) query.set("status", params.status);
  if (params?.entity_type) query.set("entity_type", params.entity_type);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: ContentReviewItem[]; total: number }>(
    `/admin/content/reviews${qs ? `?${qs}` : ""}`
  );
}

export async function decideReview(
  reviewId: string,
  decision: "approve" | "reject",
  comments?: string
): Promise<ContentReviewItem> {
  return apiClient<ContentReviewItem>(
    `/admin/content/reviews/${reviewId}/decision`,
    {
      method: "POST",
      body: JSON.stringify({ decision, comments }),
    }
  );
}

// ---------------------------------------------------------------------------
// Audit Trail Logs
// ---------------------------------------------------------------------------

export async function fetchAuditLogs(params?: {
  entity_type?: string;
  action?: string;
  page?: number;
  page_size?: number;
}): Promise<{ items: AuditEventItem[]; total: number }> {
  const query = new URLSearchParams();
  if (params?.entity_type) query.set("entity_type", params.entity_type);
  if (params?.action) query.set("action", params.action);
  if (params?.page) query.set("page", params.page.toString());
  if (params?.page_size) query.set("page_size", params.page_size.toString());

  const qs = query.toString();
  return apiClient<{ items: AuditEventItem[]; total: number }>(
    `/admin/audit-logs${qs ? `?${qs}` : ""}`
  );
}

// ---------------------------------------------------------------------------
// AI Question Generation (Phase 7)
// ---------------------------------------------------------------------------

export async function generateQuestionCandidates(
  payload: AIQuestionGenerationRequest
): Promise<AIBatchGenerationResponse> {
  return apiClient<AIBatchGenerationResponse>("/admin/content/generation/candidates", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function reviewQuestionCandidate(
  payload: CandidateReviewRequest
): Promise<AIReviewReport> {
  return apiClient<AIReviewReport>("/admin/content/generation/candidates/review", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createDraftFromCandidate(
  payload: CandidateCreateDraftRequest
): Promise<QuestionItem> {
  return apiClient<QuestionItem>("/admin/content/generation/candidates/create-draft", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function regenerateQuestionComponent(
  questionId: string,
  payload: CandidateRegenerateRequest
): Promise<QuestionItem> {
  return apiClient<QuestionItem>(`/admin/content/questions/${questionId}/regenerate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function generateStimulusCandidate(
  payload: AIStimulusGenerationRequest
): Promise<AIStimulusCandidate> {
  return apiClient<AIStimulusCandidate>("/admin/content/generation/stimuli/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function persistStimulusCandidate(
  payload: AIStimulusCandidate
): Promise<AdminStimulus> {
  return apiClient<AdminStimulus>("/admin/content/generation/stimuli/persist", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// ---------------------------------------------------------------------------
// AI Question Generation — server-driven catalogue & async jobs
// ---------------------------------------------------------------------------

export async function fetchGenerationFormats(): Promise<TaskFormatCatalogResponse> {
  return apiClient<TaskFormatCatalogResponse>("/admin/content/generation/formats");
}

export async function createGenerationJob(
  payload: AIQuestionGenerationRequest
): Promise<AIGenerationJobCreateResponse> {
  return apiClient<AIGenerationJobCreateResponse>("/admin/content/generation/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getGenerationJob(jobId: string): Promise<AIGenerationJobResponse> {
  return apiClient<AIGenerationJobResponse>(`/admin/content/generation/jobs/${jobId}`);
}

// ---------------------------------------------------------------------------
// Bulk Question Operations & Import API
// ---------------------------------------------------------------------------

export async function executeBulkQuestionAction(
  payload: BulkActionRequest
): Promise<BulkActionResponse> {
  return apiClient<BulkActionResponse>("/admin/content/questions/bulk-action", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function bulkParseQuestionFile(file: File): Promise<BulkParseResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiClient<BulkParseResponse>("/admin/content/questions/bulk-parse", {
    method: "POST",
    body: formData,
  });
}

export async function aiAutoTagAndFormatQuestions(
  items: BulkImportQuestionItem[],
  autoTagSkills = true,
  autoFormatRichText = true
): Promise<AIAutoTagAndFormatResponse> {
  return apiClient<AIAutoTagAndFormatResponse>("/admin/content/questions/ai-auto-tag", {
    method: "POST",
    body: JSON.stringify({
      items,
      auto_tag_skills: autoTagSkills,
      auto_format_rich_text: autoFormatRichText,
    }),
  });
}

export async function commitBulkQuestionImport(
  items: BulkImportQuestionItem[],
  defaultStatus = "draft",
  skipDuplicates = true
): Promise<BulkImportCommitResponse> {
  return apiClient<BulkImportCommitResponse>("/admin/content/questions/bulk-import", {
    method: "POST",
    body: JSON.stringify({
      items,
      default_status: defaultStatus,
      skip_duplicates: skipDuplicates,
    }),
  });
}

export async function downloadImportTemplateCsv(): Promise<void> {
  const headers = new Headers();
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("auth_token");
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }
  const res = await fetch(getApiUrl("/admin/content/questions/import-template"), {
    headers,
    credentials: "include",
  });
  if (!res.ok) {
    throw new Error("Impossible de télécharger le modèle d'import.");
  }
  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "tef_question_import_template.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

export const uploadMediaFile = uploadMediaAsset;

export { fetchTaskTypes } from "./skills/api";



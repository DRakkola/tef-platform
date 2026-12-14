import { z } from "zod";
import { apiClient } from "@/core/api";
import { stimulusSchema } from "../questions/bank/contracts";
import { audioProfileSchema, type AudioOptions } from "./listeningAudioOptions";
import { dialogueTurnSchema, type DialogueTurn } from "./listeningTranscript";

const transcriptSchema = z.object({
  stimulus_id: z.string(),
  version: z.number().int().positive(),
  transcript: z.string(),
  turns: z.array(dialogueTurnSchema).optional(),
  supported: z.boolean(),
  generation_available: z.boolean(),
  profile_generation_available: z.boolean().optional(),
  model: z.string(),
  latest_job_id: z.string().nullable(),
  attached_job_id: z.string().nullish(),
  audio_media_asset_id: z.string().nullish(),
  uploaded_audio: z.boolean().default(false),
  linked_question_count: z.number().int().nonnegative().default(0),
});
export const audioJobSchema = z.object({
  id: z.string(),
  stimulus_id: z.string(),
  stimulus_version: z.number().int().positive(),
  operation: z.enum(["generation", "transcription"]).default("generation"),
  status: z.enum(["queued", "running", "succeeded", "failed", "cancelled"]),
  media_asset_id: z.string().nullable(),
  error_message: z.string().nullable(),
  created_at: z.string(),
  profile: audioProfileSchema.nullish(),
  speaker_profiles: z
    .array(z.object({ speaker: z.string(), profile: audioProfileSchema }))
    .optional(),
});
export async function getTranscript(id: string) {
  return transcriptSchema.parse(
    await apiClient(`/admin/content/stimuli/${id}/transcript`),
  );
}

export async function getTranscriptRemoval(id: string) {
  return z.object({
    token: z.string(),
    linked_question_count: z.number().int().nonnegative(),
    audio_count: z.number().int().nonnegative(),
    retained_audio_count: z.number().int().nonnegative(),
    blocked_reason: z.string().nullable(),
  }).parse(await apiClient(`/admin/content/stimuli/${id}/transcript/removal`));
}

export async function deleteTranscript(id: string, token: string) {
  return z.object({
    archived_questions: z.number().int().nonnegative(),
    audio_cleanup_failures: z.number().int().nonnegative(),
  }).parse(await apiClient(`/admin/content/stimuli/${id}/transcript`, {
    method: "DELETE",
    body: JSON.stringify({ token }),
  }));
}
export async function createTranscript(
  payload: { title: string } & (
    { transcript: string } | { turns: DialogueTurn[] }
  ),
) {
  return stimulusSchema.parse(
    await apiClient("/admin/content/listening-transcripts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  );
}
export async function saveTranscript(
  id: string,
  version: number,
  transcript: string | DialogueTurn[],
) {
  return stimulusSchema.parse(
    await apiClient(`/admin/content/stimuli/${id}/transcript`, {
      method: "PUT",
      body: JSON.stringify({
        expected_version: version,
        ...(typeof transcript === "string"
          ? { transcript }
          : { turns: transcript }),
      }),
    }),
  );
}
export async function generateAudio(
  id: string,
  payload: { expected_version: number } & (
    | { options: AudioOptions }
    | { speaker_options: { speaker: string; options: AudioOptions }[] }
  ),
) {
  return audioJobSchema.parse(
    await apiClient(`/admin/content/stimuli/${id}/audio-jobs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  );
}
export async function getAudioJob(id: string) {
  return audioJobSchema.parse(
    await apiClient(`/admin/content/listening-audio-jobs/${id}`),
  );
}
export async function attachAudio(id: string, jobId: string, version: number) {
  return stimulusSchema.parse(
    await apiClient(`/admin/content/stimuli/${id}/audio-jobs/${jobId}/attach`, {
      method: "POST",
      body: JSON.stringify({ expected_version: version }),
    }),
  );
}

const transcriptionSettingsSchema = z.object({
  available: z.boolean(),
  max_bytes: z.number().int().positive(),
});

export async function getTranscriptionSettings() {
  return transcriptionSettingsSchema.parse(
    await apiClient("/admin/content/listening-transcription-settings"),
  );
}

export async function uploadTranscription(
  title: string,
  file: File,
  uploadId: string,
) {
  const body = new FormData();
  body.append("title", title);
  body.append("file", file);
  body.append("upload_id", uploadId);
  return audioJobSchema.parse(
    await apiClient("/admin/content/listening-transcriptions", {
      method: "POST",
      body,
    }),
  );
}

export async function uploadTranscriptAudio(
  id: string,
  version: number,
  file: File,
  uploadId: string,
) {
  const body = new FormData();
  body.append("expected_version", String(version));
  body.append("upload_id", uploadId);
  body.append("file", file);
  return stimulusSchema.parse(
    await apiClient(`/admin/content/stimuli/${id}/transcript/audio`, {
      method: "POST",
      body,
    }),
  );
}

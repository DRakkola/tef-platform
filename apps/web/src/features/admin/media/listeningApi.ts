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
  linked_question_count: z.number().int().nonnegative().default(0),
});
export const audioJobSchema = z.object({
  id: z.string(),
  stimulus_id: z.string(),
  stimulus_version: z.number().int().positive(),
  status: z.enum(["queued", "running", "succeeded", "failed", "cancelled"]),
  media_asset_id: z.string().nullable(),
  error_message: z.string().nullable(),
  created_at: z.string(),
  profile: audioProfileSchema.nullish(),
  speaker_profiles: z.array(z.object({ speaker: z.string(), profile: audioProfileSchema })).optional(),
});
export async function getTranscript(id: string) {
  return transcriptSchema.parse(
    await apiClient(`/admin/content/stimuli/${id}/transcript`),
  );
}
export async function createTranscript(
  payload: { title: string } & ({ transcript: string } | { turns: DialogueTurn[] }),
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
        ...(typeof transcript === "string" ? { transcript } : { turns: transcript }),
      }),
    }),
  );
}
export async function generateAudio(
  id: string,
  payload: { expected_version: number } & (
    { options: AudioOptions } | { speaker_options: { speaker: string; options: AudioOptions }[] }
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

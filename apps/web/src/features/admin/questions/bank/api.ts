import { apiClient } from "@/core/api";
import {
  assetSchema,
  groupVersionSchema,
  pageSchema,
  publicPreviewSchema,
  referenceSchema,
  stimulusSchema,
  type GroupWrite,
} from "./contracts";

export const bankKeys = {
  all: ["question-bank"] as const,
  groups: ["question-bank", "groups"] as const,
  documents: ["question-bank", "documents"] as const,
};
function query(params: Record<string, string | number | undefined>) {
  const values = new URLSearchParams();
  for (const [key, value] of Object.entries(params))
    if (value !== undefined && value !== "") values.set(key, String(value));
  return values.toString();
}
export async function listGroups(
  params: {
    page?: number;
    search?: string;
    modality?: string;
    question_id?: string;
    stimulus_id?: string;
    page_size?: number;
  } = {},
) {
  return pageSchema(groupVersionSchema).parse(
    await apiClient<unknown>(
      `/admin/content/question-groups?${query({ page: 1, page_size: 15, ...params })}`,
    ),
  );
}
export async function getGroup(id: string, version?: number) {
  return groupVersionSchema.parse(
    await apiClient<unknown>(
      `/admin/content/question-groups/${id}${version ? `/versions/${version}` : ""}`,
    ),
  );
}
export async function groupHistory(id: string, page = 1) {
  return pageSchema(groupVersionSchema).parse(
    await apiClient<unknown>(
      `/admin/content/question-groups/${id}/versions?page=${page}&page_size=10`,
    ),
  );
}
export async function saveGroup(
  payload: GroupWrite,
  id?: string,
  expectedVersion?: number,
) {
  return groupVersionSchema.parse(
    await apiClient<unknown>(
      `/admin/content/question-groups${id ? `/${id}` : ""}`,
      {
        method: id ? "PUT" : "POST",
        body: JSON.stringify({
          ...payload,
          ...(id ? { expected_version: expectedVersion } : {}),
        }),
      },
    ),
  );
}
export async function getGroupPreview(id: string, version?: number) {
  return publicPreviewSchema.parse(
    await apiClient<unknown>(
      `/admin/content/question-groups/${id}/preview?${query({ version })}`,
    ),
  );
}
export async function listDocuments(
  params: { page?: number; search?: string; modality?: string } = {},
) {
  return pageSchema(stimulusSchema).parse(
    await apiClient<unknown>(
      `/admin/content/stimuli?${query({ page: 1, page_size: 15, ...params })}`,
    ),
  );
}
export async function getDocument(id: string) {
  return stimulusSchema.parse(
    await apiClient<unknown>(`/admin/content/stimuli/${id}`),
  );
}
export async function saveDocument(id: string | undefined, payload: unknown) {
  return stimulusSchema.parse(
    await apiClient<unknown>(`/admin/content/stimuli${id ? `/${id}` : ""}`, {
      method: id ? "PATCH" : "POST",
      body: JSON.stringify(payload),
    }),
  );
}
export async function documentAssets(id: string, version?: number) {
  return pageSchema(assetSchema).parse(
    await apiClient<unknown>(
      `/admin/content/stimuli/${id}/assets?${query({ version, page_size: 100 })}`,
    ),
  );
}

export async function questionOptionAssets(id: string) {
  return pageSchema(assetSchema.extend({ asset: referenceSchema })).parse(
    await apiClient<unknown>(
      `/admin/content/questions/${id}/option-images?page_size=50`,
    ),
  );
}

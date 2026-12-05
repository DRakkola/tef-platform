import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import type { QuestionItem } from "../../types";
import { questionOptionAssets } from "../bank/api";
import { referenceSchema } from "../bank/contracts";
import { safeMediaUrl } from "../bank/mediaSafety";

const optionImageSchema = z.object({
  type: z.literal("image"),
  audience: z.literal("CANDIDATE"),
  asset: referenceSchema,
  alternative_text: z.string(),
});
const optionImagesSchema = z.array(
  z.object({ option_id: z.string(), blocks: z.array(z.unknown()) }),
);
export type OptionImageBlock = z.infer<typeof optionImageSchema>;

export const optionImageEditSchema = z.object({
  alternative_text: z.string().trim().min(1).max(1000),
  media_asset_id: z.uuid().optional(),
});

export function getOptionImageBlocks(question: Partial<QuestionItem>) {
  const images = new Map<string, OptionImageBlock>();
  const addImage = (optionId: string, block: unknown) => {
    const parsed = optionImageSchema.safeParse(block);
    if (parsed.success) images.set(optionId, parsed.data);
  };
  const stored = z.record(z.string(), z.unknown()).safeParse(
    question.scoring_payload?.option_image_blocks,
  );
  if (stored.success) {
    for (const [id, block] of Object.entries(stored.data)) addImage(id, block);
  }
  const mapping = z.record(z.string(), z.string()).safeParse(
    question.scoring_payload?.portable_bank_v2?.option_ids,
  );
  const source = optionImagesSchema.safeParse(question.bank_payload?.options);
  if (mapping.success && source.success) {
    const byId = new Map(source.data.map((entry) => [entry.option_id, entry.blocks]));
    for (const [id, sourceId] of Object.entries(mapping.data)) {
      const image = byId.get(sourceId)?.find((block) => optionImageSchema.safeParse(block).success);
      if (image) addImage(id, image);
    }
  }
  return images;
}

export function useQuestionOptionImages(question: Partial<QuestionItem>) {
  const blocks = getOptionImageBlocks(question);
  const refs = [...blocks.values()].map((block) => block.asset);
  const assets = useQuery({
    queryKey: ["question-bank", "option-images", question.id, refs],
    queryFn: () => questionOptionAssets(question.id!),
    enabled: Boolean(question.id && refs.length),
    staleTime: 240_000,
    retry: false,
  });
  const urls = new Map(
    (assets.data?.items ?? [])
      .filter((entry) => entry.media_type.startsWith("image/") && safeMediaUrl(entry.url))
      .map((entry) => [`${entry.asset.id}@${entry.asset.revision}`, entry.url]),
  );
  return {
    isPending: assets.isFetching && !assets.data,
    isError: assets.isError,
    retry: () => void assets.refetch(),
    options: new Map([...blocks].map(([id, block]) => [
      id,
      { ...block, url: urls.get(`${block.asset.id}@${block.asset.revision}`) },
    ])),
  };
}

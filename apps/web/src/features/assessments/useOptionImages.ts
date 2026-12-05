import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { apiClient } from "@/core/api";
import { safeMediaUrl } from "@/features/admin/questions/bank/mediaSafety";
import type { QuestionOptionStudent } from "./types";

const responseSchema = z.object({
  items: z.array(z.object({
    asset: z.object({ id: z.string(), revision: z.number() }).nullish(),
    url: z.string(),
    media_type: z.string(),
  })),
  total: z.number().int().nonnegative(),
});

export function useOptionImages(options: QuestionOptionStudent[], endpoint?: string) {
  const [loaded, setLoaded] = useState<string[]>([]);
  const [failed, setFailed] = useState<string[]>([]);
  const [retryCount, setRetryCount] = useState(0);
  const needsImages = options.some((option) => option.image);
  const assets = useQuery({
    queryKey: ["answer-images", endpoint],
    queryFn: async () => {
      const [pathname, search] = endpoint!.split("?");
      const readPage = async (page: number) => {
        const params = new URLSearchParams(search);
        params.set("page", String(page));
        params.set("page_size", "100");
        return responseSchema.parse(await apiClient(`${pathname}?${params}`, {
          credentials: "include",
        }));
      };
      const first = await readPage(1);
      const rest = await Promise.all(
        Array.from({ length: Math.ceil(first.total / 100) - 1 }, (_, index) => readPage(index + 2)),
      );
      return first.items.concat(...rest.map((page) => page.items));
    },
    enabled: needsImages && Boolean(endpoint),
    retry: false,
    staleTime: 120_000,
    refetchInterval: 240_000,
  });
  const images = new Map(options.flatMap((option) => {
    if (!option.image) return [];
    const ref = option.image.asset;
    const match = assets.data?.find((asset) => asset.asset?.id === ref.id &&
      asset.asset.revision === ref.revision && asset.media_type.startsWith("image/") &&
      safeMediaUrl(asset.url));
    const src = match?.url;
    return [[option.id, {
      src,
      alt: option.image.alt,
      caption: option.image.caption,
      retryCount,
      onLoad: () => { if (src) setLoaded((previous) => previous.includes(src) ? previous : [...previous, src]); },
      onError: () => { if (src) setFailed((previous) => previous.includes(src) ? previous : [...previous, src]); },
    }] as const];
  }));
  const unavailable = needsImages && (!endpoint || assets.isError ||
    [...images.values()].some(({ src }) => src ? failed.includes(src) : Boolean(assets.data)));
  return {
    images,
    unavailable,
    pending: needsImages && (unavailable ||
      [...images.values()].some(({ src }) => !src || !loaded.includes(src))),
    retry: () => {
      setFailed([]);
      setLoaded([]);
      setRetryCount((value) => value + 1);
      if (endpoint) void assets.refetch();
    },
  };
}

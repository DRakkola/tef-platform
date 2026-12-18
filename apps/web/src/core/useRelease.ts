import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { apiClient } from "./api";

const releaseSchema = z.object({
  stage: z.enum(["closed_alpha", "invited_beta", "paid_launch"]),
  live: z.boolean(),
});
export function useRelease(enabled = true) {
  return useQuery({
    queryKey: ["release"],
    queryFn: async () => releaseSchema.parse(await apiClient("/system/release")),
    staleTime: 30000,
    retry: false,
    enabled,
  });
}

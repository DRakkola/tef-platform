import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { request } from "./api";

const packagesSchema = z.object({
  plans: z.array(
    z.object({
      sku: z.string(),
      name: z.string(),
      eur_cents: z.number(),
      tnd_monthly: z.number(),
      checkout_price_id: z.string().nullable(),
    }),
  ),
  benefits_available: z.boolean(),
});

export type LearningPackage = z.infer<typeof packagesSchema>["plans"][number];

export function useLearningPackages(enabled = true) {
  return useQuery({
    queryKey: ["learning", "packages"],
    queryFn: () => request(packagesSchema, "/learning/packages"),
    enabled,
  });
}

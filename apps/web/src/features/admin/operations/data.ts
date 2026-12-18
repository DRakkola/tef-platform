import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { apiClient } from "@/core/api";
export const root = "/admin/operations";
export const stages = {
  closed_alpha: "Alpha fermée",
  invited_beta: "Bêta sur invitation",
  paid_launch: "Lancement payant",
};
export const plans = [
  "free",
  "tef-essentiel",
  "tef-intensif",
  "tef-vip-examen",
];
export const planName = (s: string) =>
  ["Gratuit", "Essentiel", "Intensif", "VIP Examen"][plans.indexOf(s)] ?? s;
export function usd(n: number | string | null | undefined) {
  return n == null
    ? "—"
    : Number(n).toLocaleString("fr-FR", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: Math.abs(+n) < 1 ? 6 : 2,
      });
}
export const today = () => new Date().toISOString().slice(0, 10);
export const stageSchema = z.object({
  stage: z.enum(["closed_alpha", "invited_beta", "paid_launch"]),
  live: z.boolean(),
  target: z.number().nullable(),
  targets: z.record(z.string(), z.number().nullable()),
  students: z.number(),
  subscriptions: z.number(),
  paused: z.array(z.string()),
  revision: z.number(),
  stripe: z.string(),
  started: z.string(),
  alerts: z.array(z.string()),
  synced: z.string().nullable(),
  sync_error: z.boolean(),
});
export type State = z.infer<typeof stageSchema>;
const optional = z.number().nullable();
const stats = z.object({
  plan: z.string(),
  count: z.number(),
  active: z.number(),
  total: z.number(),
  mean: optional,
  active_mean: optional,
  p90: optional,
  median: optional,
  minutes: z.number(),
  corrections: z.number(),
  per_minute: optional,
  per_writing: optional,
  missing: z.number(),
});
export const summary = z.object({
  plans: z.array(stats),
  totals: z.object({
    calculated: z.number(),
    direct: z.number(),
    admin: z.number(),
    other: z.number(),
    missing: z.number(),
    attempts: z.number(),
    billed: optional,
    difference: optional,
    covered: z.number(),
    days: z.number(),
    spend: z.number(),
    expenses: z.number(),
    recurring: z.number(),
    prepaid: z.number(),
    balance: optional,
    total: z.number(),
    live: z.number(),
    simulated: z.number(),
    unknown: z.number(),
  }),
});
export type Summary = z.infer<typeof summary>;
export function useData<T>(path: string, schema: z.ZodType<T>, enabled = true) {
  return useQuery({
    queryKey: ["operations", path],
    queryFn: async () =>
      schema.parse(
        await apiClient(path.startsWith("/admin/") ? path : root + path),
      ),
    enabled,
    retry: false,
    refetchInterval: 60000,
  });
}
export function useAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({
      path,
      body,
      method = "POST",
    }: {
      path: string;
      body?: unknown;
      method?: string;
    }) =>
      apiClient<unknown>(path.startsWith("/admin/") ? path : root + path, {
        method,
        body: JSON.stringify(body),
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["operations"] }),
  });
}

export function dateLabel(day: string) {
  return new Date(day).toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

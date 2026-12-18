import { z } from "zod";
export const assumptions = z
  .object({
    students: z.number().int().positive().max(1e7),
    free: z.number().min(0).max(100),
    essential: z.number().min(0).max(100),
    intensive: z.number().min(0).max(100),
    acquisition: z.number().nonnegative().max(1e6),
    churn: z.number().min(0).max(100),
    conversion: z.number().min(0).max(100),
    up: z.number().min(0).max(100),
    down: z.number().min(0).max(100),
    oral: z.number().nonnegative(),
    writing: z.number().nonnegative(),
    minutes: z.number().min(0).max(100),
    corrections: z.number().min(0).max(100),
    fx: z.number().positive(),
    admin: z.number().nonnegative(),
    fixed: z.number().nonnegative(),
    variable: z.number().nonnegative(),
    growth: z.number().min(-100).max(100),
    prices: z.number().positive(),
    tier: z.number().nonnegative(),
    tierCost: z.number().nonnegative(),
  })
  .refine((x) => x.essential + x.intensive <= 100 && x.up + x.down <= 100);
export type Inputs = z.infer<typeof assumptions>;
export const catalog = [
  [0, 3, 1],
  [19, 30, 5],
  [39, 90, 20],
  [69, 200, 45],
];
export function project(input: Inputs, observed?: number[]) {
  const p = assumptions.parse(input);
  const mix = [
    p.essential / 100,
    p.intensive / 100,
    (100 - p.essential - p.intensive) / 100,
  ];
  const intake = (n: number) => [
    (n * p.free) / 100,
    ...mix.map((m) => m * n * (1 - p.free / 100)),
  ];
  let counts = intake(p.students);
  return Array.from({ length: 12 }, (_, index) => {
    const students = counts.reduce((a, b) => a + b, 0);
    const billable = [
      index === 0 ? counts[0] : (p.acquisition * p.free) / 100,
      ...counts.slice(1),
    ];
    let revenue = 0,
      minutes = 0,
      direct = 0;
    catalog.forEach(([eur, m, w], i) => {
      revenue += eur * p.fx * counts[i];
      minutes += (billable[i] * m * p.minutes) / 100;
      direct +=
        (billable[i] *
          (observed?.[i] ??
            (m * p.minutes * p.oral + w * p.corrections * p.writing) / 100) *
          p.prices) /
        100;
    });
    const overhead =
      (p.fixed + (p.admin * p.prices) / 100) * (1 + p.growth / 100) ** index +
      (p.tier > 0 && students >= p.tier ? p.tierCost : 0);
    const contribution = revenue - direct - students * p.variable;
    const costs = direct + overhead + students * p.variable;
    const [f, e, t, v] = counts.map((n) => n * (1 - p.churn / 100));
    const converts = (f * p.conversion) / 100;
    const next = [
      f - converts,
      e * (1 - p.up / 100) + (t * p.down) / 100,
      t * (1 - (p.up + p.down) / 100) + (e * p.up) / 100 + (v * p.down) / 100,
      v * (1 - p.down / 100) + (t * p.up) / 100,
    ];
    counts = intake(p.acquisition).map(
      (n, i) => n + next[i] + (i ? converts * mix[i - 1] : 0),
    );
    return {
      month: index + 1,
      students,
      minutes,
      direct,
      revenue,
      costs,
      net: revenue - costs,
      breakeven:
        contribution > 0
          ? Math.ceil((overhead * students) / contribution)
          : null,
      funding:
        ((direct +
          ((p.admin * p.prices) / 100) * (1 + p.growth / 100) ** index) *
          14) /
        30,
    };
  });
}

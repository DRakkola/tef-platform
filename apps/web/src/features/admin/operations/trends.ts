import { z } from "zod";
import type { Summary } from "./data";
import { planName } from "./data";
const point = z.object({
  student: z.coerce.number(),
  admin: z.coerce.number(),
  other: z.coerce.number(),
  attempts: z.number(),
  incomplete: z.number(),
});
export const trend = z.object({
  daily: z.record(z.string(), point),
  previous: point,
});
export type Point = z.infer<typeof point>;
export const blank: Point = {
  student: 0,
  admin: 0,
  other: 0,
  attempts: 0,
  incomplete: 0,
};
export const isoOffset = (day: string, delta: number) =>
  new Date(Date.parse(day) + delta * 86400000).toISOString().slice(0, 10);
export const shortDate = (date: string) =>
  new Date(date).toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
export function series(
  start: string,
  days: number,
  daily: Record<string, Point>,
  width: number,
) {
  const buckets = [];
  for (let i = 0; i < days; i += width) {
    const item = {
      ...blank,
      start: isoOffset(start, i),
      end: isoOffset(start, Math.min(i + width, days) - 1),
    };
    for (let j = i; j < Math.min(i + width, days); j++) {
      const day = daily[isoOffset(start, j)] ?? blank;
      for (const k of Object.keys(blank) as (keyof Point)[]) item[k] += day[k];
    }
    buckets.push(item);
  }
  return buckets;
}
export function exportReport(
  data: Summary,
  start: string,
  end: string,
  daily: Record<string, Point> | undefined,
) {
  const rows = [
    [
      "Du (UTC)",
      "Au (UTC)",
      "Appels",
      "Élèves USD",
      "Admin USD",
      "Autres USD",
      "Sans tarif",
      "IA retenue USD",
      "Dépenses USD",
      "Revenus réels USD",
      "Ventes simulées USD",
    ],
    [
      start,
      end,
      data.totals.attempts,
      data.totals.direct,
      data.totals.admin,
      data.totals.other,
      data.totals.missing,
      data.totals.spend,
      data.totals.total,
      data.totals.live,
      data.totals.simulated,
    ],
    [],
    [
      "Formule",
      "Élèves",
      "Actifs IA",
      "Coût USD",
      "Coût moyen USD",
      "Sans tarif",
    ],
    ...data.plans.map((p) => [
      planName(p.plan),
      p.count,
      p.active,
      p.total,
      p.mean,
      p.missing,
    ]),
    ...(daily
      ? [
          [],
          [
            "Jour UTC",
            "Appels",
            "Élèves USD",
            "Admin USD",
            "Autres USD",
            "Sans tarif",
          ],
          ...series(start, data.totals.days, daily, 1).map((p) => [
            p.start,
            p.attempts,
            p.student,
            p.admin,
            p.other,
            p.incomplete,
          ]),
        ]
      : []),
  ];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(["\ufeff", rows.map((r) => r.join(";")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    }),
  );
  link.download = "TEF-" + start + "-" + end + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

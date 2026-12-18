import { useState } from "react";
import { Button } from "@/components/ui/button";
import { type Summary, planName, usd } from "./data";
import { Field, Grid, Metrics, Notice, Panel } from "./shared";
import { assumptions, catalog, project, type Inputs } from "./projection";
const labels: Record<keyof Inputs, string> = {
  students: "Élèves au départ",
  free: "Gratuit (%)",
  essential: "Essentiel parmi les abonnés (%)",
  intensive: "Intensif parmi les abonnés (%)",
  acquisition: "Inscriptions par mois",
  churn: "Départs mensuels (%)",
  conversion: "Gratuit vers payant (%)",
  up: "Montée en gamme (%)",
  down: "Baisse de gamme (%)",
  oral: "Coût par minute ($)",
  writing: "Coût par correction ($)",
  minutes: "Utilisation de l’oral (%)",
  corrections: "Utilisation de l’écrit (%)",
  prices: "Tarif fournisseur (% actuel)",
  fx: "USD pour 1 EUR",
  admin: "IA interne par mois ($)",
  fixed: "Charges fixes par mois ($)",
  variable: "Autres frais par élève ($)",
  growth: "Hausse mensuelle des frais fixes et internes (%)",
  tier: "Seuil technique en élèves",
  tierCost: "Surcoût mensuel au seuil ($)",
};
export function Forecast({ data }: { data: Summary }) {
  const { plans, totals: t } = data;
  const avg = (
    key: "per_minute" | "per_writing",
    unit: "minutes" | "corrections",
  ) =>
    plans.reduce((s, r) => s + (r[key] ?? 0) * r[unit], 0) /
    plans.reduce((s, r) => s + r[unit], 0);
  const [form, set] = useState<Record<keyof Inputs, string | number>>({
    students: 25,
    free: 0,
    essential: 60,
    intensive: 32,
    acquisition: 0,
    churn: 0,
    conversion: 0,
    up: 0,
    down: 0,
    oral: avg("per_minute", "minutes") || "",
    writing: avg("per_writing", "corrections") || "",
    minutes: 70,
    corrections: 70,
    prices: 100,
    fx: "",
    admin: +(((t.admin + t.other) * 30) / t.days).toFixed(3),
    fixed: t.recurring,
    variable: 0,
    growth: 0,
    tier: 0,
    tierCost: 0,
  });
  const valid = assumptions.safeParse(
    Object.fromEntries(
      Object.entries(form).map(([k, v]) => [k, v === "" ? null : Number(v)]),
    ),
  );
  const p = valid.data;
  const projected = p ? project(p) : [];
  const full = p ? project({ ...p, minutes: 100, corrections: 100 }) : [];
  const observed =
    p &&
    plans.every(
      (r, i) =>
        !r.missing &&
        (r.count > 0 ||
          !projected.length ||
          [p.free, p.essential, p.intensive, 100 - p.essential - p.intensive][
            i
          ] === 0),
    )
      ? project(
          p,
          plans.map((r, i) => (r.mean ?? 0) * (i ? 30 / t.days : 1)),
        )
      : null;
  const sum = (key: "revenue" | "costs" | "net") =>
    projected.reduce((s, r) => s + r[key], 0);
  return (
    <>
      <Panel
        title="Coût par formule"
        hint="Les moyennes incluent les comptes sans consommation. Les colonnes de coûts reflètent uniquement les appels tarifés sur la période."
      >
        <Grid
          head={[
            "Formule",
            "Effectif",
            "Actifs IA",
            "Inactifs IA",
            "Moyenne",
            "Moy. actifs",
            "Médiane",
            "P90",
            "Par minute",
            "Par correction",
            "Oral utilisé",
            "Écrit utilisé",
            "Sans tarif",
          ]}
          rows={plans.map((r, i) => [
            planName(r.plan),
            r.count,
            r.active,
            r.count - r.active,
            usd(r.mean),
            usd(r.active_mean),
            usd(r.median),
            usd(r.p90),
            usd(r.per_minute),
            usd(r.per_writing),
            r.count
              ? Math.round((r.minutes / (catalog[i][1] * r.count)) * 100) + " %"
              : "—",
            r.count
              ? Math.round((r.corrections / (catalog[i][2] * r.count)) * 100) +
                " %"
              : "—",
            r.missing,
          ])}
        />
      </Panel>
      <Panel
        title="Hypothèses sur douze mois"
        hint="Scénario indicatif. Le solde du mix payant revient à VIP Examen. Les minutes et corrections gratuites sont accordées une seule fois."
      >
        <div className="flex flex-wrap gap-2">
          {[10, 25, 50, 100, 250].map((n) => (
            <Button
              key={n}
              variant={+form.students === n ? "default" : "outline"}
              onClick={() => set({ ...form, students: n })}
            >
              {n} élèves
            </Button>
          ))}
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {(Object.keys(labels) as (keyof Inputs)[]).map((k) => (
            <Field
              key={k}
              label={labels[k]}
              value={form[k]}
              type="number"
              set={(v) => set({ ...form, [k]: v })}
            />
          ))}
        </div>
        <p className="text-sm text-muted-foreground">
          Les paramètres de départ utilisent les mesures disponibles à
          l’ouverture. Les volumes, le taux d’utilisation de 70 % et les
          variations sont des hypothèses modifiables. Vérifiez les charges et le
          taux de change.
        </p>
      </Panel>
      {!p ? (
        <Notice>
          Complétez les coûts unitaires et le taux de change. Les pourcentages
          de répartition et de changement de formule doivent totaliser au
          maximum 100 % par groupe.
        </Notice>
      ) : (
        <>
          <Metrics
            values={[
              ["Revenus projetés", usd(sum("revenue"))],
              ["Coûts annuels", usd(sum("costs"))],
              ["Résultat projeté", usd(sum("net"))],
              [
                "Seuil mensuel indicatif",
                projected[0].breakeven ?? "Non atteint",
              ],
            ]}
          />
          <Panel
            title="Marge par abonnement"
            hint="Par mois et avant charges partagées. Les prix affichés sont des hypothèses de vente, y compris en mode test."
          >
            <Grid
              head={[
                "Formule",
                "Prix",
                "Coût direct",
                "À 100 %",
                "Contribution",
                "Marge",
              ]}
              rows={catalog.map(([price, m, w], i) => {
                const cost =
                  ((m * p.minutes * p.oral + w * p.corrections * p.writing) *
                    p.prices) /
                  10000;
                const net = price * p.fx - cost - p.variable;
                return [
                  planName(plans[i].plan),
                  price + " €",
                  usd(cost),
                  usd(((m * p.oral + w * p.writing) * p.prices) / 100),
                  usd(net),
                  price
                    ? ((100 * net) / (price * p.fx)).toFixed(1) + " %"
                    : "—",
                ];
              })}
            />
          </Panel>
          <Panel
            title="Projection mensuelle"
            hint="Le scénario observé normalise les coûts directs sur 30 jours. Les frais partagés restent séparés. La réserve couvre 14 jours d’IA."
          >
            {!observed && (
              <Notice>
                Mesures insuffisantes pour comparer toutes les formules.
              </Notice>
            )}
            {projected.some((r) => r.minutes >= 4000) && (
              <Notice>
                Le volume prévu atteint 4 000 minutes. Réévaluez le besoin de
                LiveKit avant tout achat.
              </Notice>
            )}
            <Grid
              head={[
                "Mois",
                "Élèves",
                "Minutes",
                "IA directe",
                "Coût total",
                "Coût observé projeté",
                "Coût à 100 %",
                "Ventes",
                "Résultat",
                "Réserve IA",
              ]}
              rows={projected.map((r, i) => [
                r.month,
                Math.round(r.students),
                Math.round(r.minutes),
                usd(r.direct),
                usd(r.costs),
                usd(observed?.[i].costs),
                usd(full[i].costs),
                usd(r.revenue),
                usd(r.net),
                usd(r.funding),
              ])}
            />
          </Panel>
        </>
      )}
    </>
  );
}

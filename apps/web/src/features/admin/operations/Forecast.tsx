import { useState } from "react";
import { ChartNoAxesCombined, Wallet, ChartPie } from "lucide-react";
import { CostChart } from "./CostChart";
import { Tabs, TabsList, TabsContent, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { type Summary, planName, usd } from "./data";
import { Field, Grid, Stats, Pair, Notice, Panel } from "./shared";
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

  const groups: Record<string, (keyof Inputs)[]> = {
    Scénario: ["students", "fx", "admin", "oral", "writing", "prices"],
    Formules: ["free", "essential", "intensive", "minutes", "corrections"],
    Croissance: ["acquisition", "churn", "conversion", "up", "down"],
    Charges: ["fixed", "variable", "growth", "tier", "tierCost"],
  };
  return (
    <>
      <Panel
        title="Hypothèses sur douze mois"
        hint="Les coûts initiaux reprennent les mesures disponibles. Le taux d’utilisation de 70 % est modifiable. Renseignez le taux de change pour lancer la simulation."
        actions={
          <div
            className="pilot-segments"
            role="group"
            aria-label="Élèves au départ"
          >
            {[10, 25, 50, 100, 250].map((n) => (
              <Button
                variant="ghost"
                key={n}
                aria-pressed={+form.students === n}
                onClick={() => set({ ...form, students: n })}
              >
                {n} élèves
              </Button>
            ))}
          </div>
        }
      >
        <Tabs defaultValue="Scénario">
          <TabsList aria-label="Hypothèses">
            {Object.keys(groups).map((label) => (
              <TabsTrigger key={label} value={label}>
                {label}
              </TabsTrigger>
            ))}
          </TabsList>
          {Object.entries(groups).map(([group, keys]) => (
            <TabsContent key={group} value={group} className="mt-4">
              <div className="pilot-fields">
                {keys.map((k) => (
                  <Field
                    key={k}
                    label={labels[k]}
                    value={form[k]}
                    type="number"
                    set={(v) => set({ ...form, [k]: v })}
                  />
                ))}
              </div>
              {group === "Formules" && (
                <p className="mt-3 text-sm text-muted-foreground">
                  Le solde des abonnements revient à VIP Examen. Les minutes et
                  corrections gratuites sont accordées une seule fois.
                </p>
              )}
            </TabsContent>
          ))}
        </Tabs>
        {!p && (
          <Notice>
            Vérifiez les coûts unitaires et le taux de change. Les pourcentages
            de répartition et de changement de formule doivent totaliser au
            maximum 100 % par groupe.
          </Notice>
        )}
      </Panel>
      {p && (
        <>
          <Stats
            items={[
              [
                "Revenus projetés",
                usd(sum("revenue")),
                ChartNoAxesCombined,
                "Sur douze mois",
              ],
              [
                "Coûts annuels",
                usd(sum("costs")),
                Wallet,
                "IA interne incluse",
              ],
              [
                "Résultat projeté",
                usd(sum("net")),
                ChartPie,
                projected[0].breakeven == null
                  ? "Seuil non atteint"
                  : "Seuil mensuel · " +
                    projected[0].breakeven +
                    (projected[0].breakeven === 1 ? " élève" : " élèves"),
              ],
            ]}
          />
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

            <CostChart
              series={["Ventes", "Coût total"]}
              points={projected.map((r) => ({
                label: "M" + r.month,
                values: [r.revenue, r.costs],
              }))}
            />
            <Tabs defaultValue="results">
              <TabsList aria-label="Projection">
                <TabsTrigger value="results">Résultats</TabsTrigger>
                <TabsTrigger value="cost">Coûts IA et scénarios</TabsTrigger>
              </TabsList>
              <TabsContent value="results">
                <Grid
                  head={[
                    "Mois",
                    "Élèves",
                    "Minutes",
                    "Ventes",
                    "Coût total",
                    "Résultat",
                  ]}
                  rows={projected.map((r) => [
                    r.month,
                    Math.round(r.students),
                    Math.round(r.minutes),
                    usd(r.revenue),
                    usd(r.costs),
                    usd(r.net),
                  ])}
                />
              </TabsContent>
              <TabsContent value="cost">
                <Grid
                  head={[
                    "Mois",
                    "IA directe",
                    "Coût total",
                    "Coût observé projeté",
                    "Coût à 100 %",
                    "Réserve IA",
                  ]}
                  rows={projected.map((r, i) => [
                    r.month,
                    usd(r.direct),
                    usd(r.costs),
                    usd(observed?.[i].costs),
                    usd(full[i].costs),
                    usd(r.funding),
                  ])}
                />
              </TabsContent>
            </Tabs>
          </Panel>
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
        </>
      )}
      <Panel
        title="Coût par formule"
        hint="Les moyennes incluent les comptes sans consommation. Seuls les appels tarifés sont comptés dans les coûts."
      >
        <Tabs defaultValue="costs">
          <TabsList aria-label="Mesures par formule">
            <TabsTrigger value="costs">Coûts observés</TabsTrigger>
            <TabsTrigger value="volume">Utilisation des droits</TabsTrigger>
          </TabsList>
          <TabsContent value="costs">
            <Grid
              head={[
                "Formule",
                "Effectif",
                "Moyenne",
                "Moy. actifs",
                "Médiane",
                "P90",
                "Sans tarif",
              ]}
              rows={plans.map((r) => [
                planName(r.plan),
                r.count,
                usd(r.mean),
                usd(r.active_mean),
                usd(r.median),
                usd(r.p90),
                r.missing,
              ])}
            />
          </TabsContent>
          <TabsContent value="volume">
            <Grid
              head={[
                "Formule",
                "Actifs IA",
                "Inactifs IA",
                "Oral utilisé",
                "Écrit utilisé",
              ]}
              rows={plans.map((r, i) => [
                planName(r.plan),
                r.active,
                r.count - r.active,
                <Pair
                  key="oral"
                  title={
                    r.count
                      ? Math.round(
                          (100 * r.minutes) / (catalog[i][1] * r.count),
                        ) + " %"
                      : "—"
                  }
                  detail={usd(r.per_minute) + " par minute"}
                />,
                <Pair
                  key="writing"
                  title={
                    r.count
                      ? Math.round(
                          (100 * r.corrections) / (catalog[i][2] * r.count),
                        ) + " %"
                      : "—"
                  }
                  detail={usd(r.per_writing) + " par correction"}
                />,
              ])}
            />
          </TabsContent>
        </Tabs>
      </Panel>
    </>
  );
}

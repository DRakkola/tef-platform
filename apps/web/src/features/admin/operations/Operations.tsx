import { useState } from "react";
import { Link } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { AdminLayout } from "../AdminLayout";
import { AIJobsPage } from "../ai-jobs/AIJobsPage";
import { Access, Settings } from "./Access";
import { Finance } from "./Finance";
import { Forecast } from "./Forecast";
import { Usage } from "./Usage";
import {
  planName,
  stageSchema,
  stages,
  type State,
  summary,
  type Summary,
  today,
  usd,
  useData,
} from "./data";
import { Field, Grid, Metrics, Notice, Panel } from "./shared";
const names = {
  overview: "Tableau de bord",
  access: "Accès et utilisateurs",
  usage: "Consommation IA",
  expenses: "Dépenses et facturation",
  forecast: "Prévisions",
  services: "Services et tâches",
};
const healthSchema = z.object({
  subsystems: z.array(
    z.object({
      name: z.string(),
      status: z.string(),
      latency_ms: z.number().nullable(),
      message: z.string().nullable(),
      last_checked_at: z.string(),
    }),
  ),
});
const healthLabels: Record<string, string> = {
  healthy: "Opérationnel",
  failed: "Échec",
  degraded: "Dégradé",
  unknown: "Non vérifié",
};
function Services({ state }: { state: State }) {
  const health = useData("/admin/health", healthSchema);
  return (
    <>
      <Panel
        title="État des services"
        hint="Une absence de mesure récente est indiquée comme non vérifiée. Aucun appel IA payant n’est lancé pour ces contrôles."
      >
        {health.error ? (
          <Notice error>{health.error.message}</Notice>
        ) : health.data ? (
          <Grid
            head={["Service", "État", "Durée", "Horodatage", "Détail"]}
            rows={health.data.subsystems.map((r) => [
              r.name,
              <Badge
                key="state"
                variant={r.status === "failed" ? "destructive" : "secondary"}
              >
                {healthLabels[r.status] ?? r.status}
              </Badge>,
              r.latency_ms == null ? "—" : Math.round(r.latency_ms) + " ms",
              new Date(r.last_checked_at).toLocaleString("fr-FR"),
              r.message,
            ])}
          />
        ) : (
          <Skeleton className="h-36" />
        )}
      </Panel>
      <Settings state={state} services key={state.revision} />
      <AIJobsPage embedded />
    </>
  );
}
function Overview({ state, data }: { state: State; data: Summary }) {
  const t = data.totals;
  const threshold = state.stage === "closed_alpha" ? 10 : 25;
  const [now] = useState(() => Date.now());
  const days = Math.max(
    0,
    Math.ceil((Date.parse(state.started) + 30 * 86400000 - now) / 86400000),
  );
  return (
    <>
      {state.stage !== "paid_launch" && state.students >= threshold && (
        <Notice>
          Le seuil indicatif de {threshold} élèves est atteint. Les invitations
          restent ouvertes.
        </Notice>
      )}
      <Metrics
        values={[
          ["Élèves actifs", state.students],
          ["Abonnements", state.subscriptions],
          ["Dépenses", usd(t.total)],
          ["Revenus réels", usd(t.live)],
        ]}
      />
      <Panel
        title="Pilotage du mois"
        hint={
          days
            ? "Premier bilan de calibration dans " +
              days +
              " jours. Les objectifs déclenchent des alertes sans bloquer les appels."
            : "Les 30 premiers jours de suivi sont écoulés. Comparez les objectifs aux dépenses."
        }
      >
        <div className="flex flex-wrap justify-between gap-2">
          <strong>Consommation Gemini</strong>
          <span className="font-bold tabular-nums">
            {usd(t.spend)} /{" "}
            {state.target ? usd(state.target) : "objectif à définir"}
          </span>
        </div>
        {state.target && (
          <div className="h-2 rounded-full bg-muted overflow-hidden">
            <div
              className="h-full bg-primary"
              style={{
                width: Math.min(100, (t.spend / state.target) * 100) + "%",
              }}
            />
          </div>
        )}
        <Metrics
          values={[
            ["Élèves · calcul IA", usd(t.direct)],
            ["Admin · calcul IA", usd(t.admin)],
            ["Autres appels", usd(t.other)],
            ["Ventes simulées", usd(t.simulated)],
          ]}
        />
        <div className="flex flex-wrap gap-2">
          <Button asChild>
            <Link to="/admin/usage">Examiner les appels</Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/admin/expenses">Rapprocher les dépenses</Link>
          </Button>
        </div>
      </Panel>
      <Panel
        title="Répartition des coûts directs"
        hint="Les coûts restent rattachés à la formule utilisée. Les effectifs incluent les personnes sans activité IA."
      >
        <Grid
          head={[
            "Formule",
            "Élèves",
            "Actifs IA",
            "Coût total",
            "Coût moyen",
            "Sans tarif",
          ]}
          rows={data.plans.map((r) => [
            planName(r.plan),
            r.count,
            r.active,
            usd(r.total),
            usd(r.mean),
            r.missing,
          ])}
        />
        <Button asChild variant="outline">
          <Link to="/admin/forecast">Simuler la croissance</Link>
        </Button>
      </Panel>
      <Panel title="Gestion des contenus">
        <div className="flex flex-wrap gap-2">
          {Object.entries({
            assessments: "Épreuves",
            questions: "Questions",
            exercises: "Exercices",
            media: "Médias",
            reviews: "Révisions",
            "audit-logs": "Journal d’audit",
          }).map(([slug, label]) => (
            <Button variant="outline" asChild key={slug}>
              <Link to={"/admin/" + slug}>{label}</Link>
            </Button>
          ))}
        </div>
      </Panel>
    </>
  );
}
export function Operations({ page }: { page: keyof typeof names }) {
  const [start, setStart] = useState(today().slice(0, 8) + "01");
  const [end, setEnd] = useState(today());
  const dates = new URLSearchParams({ start, end }).toString();
  const release = useData("/release", stageSchema);
  const needsStats = ["overview", "expenses", "forecast"].includes(page);
  const info = useData("/summary?" + dates, summary, needsStats);
  const s = release.data,
    d = info.data;
  const invalid = release.error || (needsStats && info.error);
  return (
    <AdminLayout headerTitle={names[page]}>
      <div className="min-w-0 space-y-6">
        <header className="flex flex-wrap justify-between gap-3 items-center">
          <h1 className="text-h1">{names[page]}</h1>
          {s && (
            <div className="flex flex-wrap gap-2">
              <Badge variant="secondary">{stages[s.stage]}</Badge>
              <Badge variant="outline">
                {s.live ? "Stripe réel" : "Stripe test"}
              </Badge>
            </div>
          )}
        </header>
        {["usage", "forecast", "expenses"].includes(page) && (
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Du (UTC)" type="date" value={start} set={setStart} />
            <Field label="Au (UTC)" type="date" value={end} set={setEnd} />
            <Button
              variant="outline"
              onClick={() => {
                setStart(
                  new Date(Date.now() - 29 * 86400000)
                    .toISOString()
                    .slice(0, 10),
                );
                setEnd(today());
              }}
            >
              30 derniers jours
            </Button>
          </div>
        )}
        {invalid ? (
          <Notice error>
            Chargement impossible. Vérifiez la période et vos droits.{" "}
            <Button
              variant="outline"
              onClick={() => {
                void release.refetch();
                if (needsStats) void info.refetch();
              }}
            >
              Réessayer
            </Button>
          </Notice>
        ) : !s || (needsStats && !d) ? (
          <Skeleton className="h-48" />
        ) : (
          <>
            {s.alerts.map((msg) => (
              <Notice key={msg}>{msg}</Notice>
            ))}
            {needsStats &&
              d &&
              (d.totals.missing > 0 ||
                d.totals.unknown > 0 ||
                d.totals.covered < d.totals.days) && (
                <Notice>
                  Chiffres provisoires · {d.totals.covered}/{d.totals.days}{" "}
                  jours rapprochés, {d.totals.missing} appels non tarifés et{" "}
                  {d.totals.unknown} paiements sans taux ou mode vérifié.
                </Notice>
              )}
            {page === "overview" && d && <Overview state={s} data={d} />}
            {page === "usage" && <Usage dates={dates} key={dates} />}
            {page === "expenses" && d && <Finance state={s} t={d.totals} />}
            {page === "access" && <Access state={s} />}
            {page === "services" && <Services state={s} />}
            {page === "forecast" && d && <Forecast key={dates} data={d} />}
          </>
        )}
      </div>
    </AdminLayout>
  );
}

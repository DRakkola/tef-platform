import { useState } from "react";
import { Overview } from "./Overview";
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
  stageSchema,
  stages,
  type State,
  summary,
  today,
  useData,
} from "./data";
import { Activity, CircleAlert, PauseCircle, RefreshCw } from "lucide-react";
import { ReportTools } from "./ReportTools";
import { Stats, Notice, Panel, Pair } from "./shared";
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
const services: Record<string, string> = {
  api_core: "API TEF",
  database_postgresql: "Base PostgreSQL",
  redis_cache: "Cache Redis",
  storage_minio: "Stockage MinIO",
  celery_workers: "Traitement Celery",
  ai_provider: "Fournisseur IA",
  payment_gateway: "Paiements Stripe",
  practice_pool_websockets: "Salles de pratique",
  smtp: "Envoi d’e-mails",
  ai_queue: "File d’attente IA",
};
function Services({ state }: { state: State }) {
  const health = useData("/admin/health", healthSchema);
  const list = health.data?.subsystems;
  const count = (...states: string[]) =>
    list?.filter((r) => states.includes(r.status)).length;
  return (
    <>
      <Stats
        items={[
          [
            "Opérationnels",
            count("healthy") ?? "—",
            Activity,
            list
              ? "Sur " +
                list.length +
                (list.length === 1 ? " service" : " services")
              : "Services",
          ],
          [
            "À surveiller",
            count("failed", "degraded") ?? "—",
            CircleAlert,
            list
              ? count("unknown") +
                (count("unknown") === 1 ? " non vérifié" : " non vérifiés")
              : "Échecs et dégradations",
          ],
          ["En pause", state.paused.length, PauseCircle, "Fonctionnalités"],
        ]}
      />
      <div className="pilot-split items-start">
        <Panel
          title="État des services"
          hint="Contrôles sans appel IA payant. Les services sans mesure récente restent non vérifiés."
          actions={
            <Button
              variant="outline"
              size="icon"
              aria-label="Actualiser les services"
              disabled={health.isFetching}
              onClick={() => void health.refetch()}
            >
              <RefreshCw />
            </Button>
          }
        >
          {health.error ? (
            <Notice error>{health.error.message}</Notice>
          ) : list ? (
            <ul className="divide-y">
              {list.map((r) => (
                <li
                  key={r.name}
                  className="flex flex-wrap justify-between gap-2 items-center py-3 text-sm"
                >
                  <Pair
                    title={
                      <span className="font-medium">
                        {services[r.name] ?? r.name}
                      </span>
                    }
                    detail={
                      <>
                        {r.name} {r.message && <> · {r.message}</>}
                      </>
                    }
                  />
                  <div className="text-right">
                    <span
                      className="pilot-status"
                      data-muted={r.status === "unknown"}
                      data-alert={["degraded", "failed"].includes(r.status)}
                    >
                      {healthLabels[r.status] ?? r.status}
                    </span>
                    <div className="text-xs text-muted-foreground mt-1">
                      {r.latency_ms != null &&
                        Math.round(r.latency_ms) + " ms · "}
                      {new Date(r.last_checked_at).toLocaleString("fr-FR", {
                        dateStyle: "short",
                        timeStyle: "short",
                      })}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <Skeleton className="h-36" />
          )}
        </Panel>
        <Settings state={state} services key={state.revision} />
      </div>
      <AIJobsPage embedded />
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
    <AdminLayout
      headerTitle={names[page]}
      headerActions={
        s && (
          <div className="admin-mode">
            <Badge variant="secondary">{stages[s.stage]}</Badge>
            <Badge variant="outline">
              {s.live ? "Stripe réel" : "Stripe test"}
            </Badge>
          </div>
        )
      }
    >
      <div className="admin-operations min-w-0 space-y-4">
        {["usage", "forecast", "expenses"].includes(page) && (
          <ReportTools
            start={start}
            end={end}
            setDates={(a, b) => {
              setStart(a);
              setEnd(b);
            }}
          />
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
            {page !== "overview" &&
              needsStats &&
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
            {page === "overview" && d && (
              <Overview
                state={s}
                data={d}
                start={start}
                end={end}
                setDates={(a, b) => {
                  setStart(a);
                  setEnd(b);
                }}
              />
            )}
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

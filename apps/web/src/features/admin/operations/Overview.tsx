import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowDownRight,
  ArrowUpRight,
  ArrowUpDown,
  CalendarDays,
  ChevronRight,
  Download,
  EllipsisVertical,
  Search,
  Layers,
  Zap,
  Crown,
  GraduationCap,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { ReportTools, type Period } from "./ReportTools";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  type State,
  type Summary,
  planName,
  today,
  usd,
  useData,
} from "./data";
import { Grid, Metrics, Notice, Panel } from "./shared";
import { trend, series, shortDate, exportReport, type Point } from "./trends";

function Actions({
  title,
  links,
}: {
  title: string;
  links: [string, string][];
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          aria-label={"Options · " + title}
          variant="outline"
          size="icon"
          className="admin-more"
        >
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-48">
        {links.map(([label, path]) => (
          <DropdownMenuItem key={path} asChild>
            <Link to={path}>{label}</Link>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function Menu({
  label,
  value,
  change,
  options,
  calendar = false,
}: {
  label: string;
  value: string;
  change: (v: string) => void;
  options: Record<string, string>;
  calendar?: boolean;
}) {
  return (
    <Select value={value} onValueChange={change}>
      <SelectTrigger className="w-auto gap-2" aria-label={label}>
        {calendar && <CalendarDays size={16} />}
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {Object.entries(options).map(([v, s]) => (
          <SelectItem key={v} value={v}>
            {s}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
function Metric({
  title,
  value,
  prior,
  history,
  path,
}: {
  title: string;
  value: string;
  prior?: number;
  history: number[];
  path: string;
}) {
  const max = Math.max(...history, 0);
  const total = history.reduce((a, b) => a + b, 0);
  const delta = prior && prior > 0 ? 100 * (total / prior - 1) : null;
  const down = delta !== null && delta < 0;
  return (
    <Card className="admin-stat">
      <CardHeader>
        <CardTitle as="h2">{title}</CardTitle>
        <Actions
          title={title}
          links={[
            ["Examiner les appels", path],
            ["Voir les dépenses", "/admin/expenses"],
          ]}
        />
      </CardHeader>
      <CardContent>
        <strong>{value}</strong>
        {max > 0 && (
          <div
            aria-hidden="true"
            className={"admin-dots" + (down ? " decline" : "")}
          >
            {history.map((n, i) => (
              <span key={i} className={n === max ? "peak" : ""}>
                {Array.from(
                  { length: n ? Math.max(1, Math.round((n / max) * 5)) : 1 },
                  (_, j) => (
                    <i key={j} />
                  ),
                )}
              </span>
            ))}
          </div>
        )}
        <div
          className="admin-variation"
          title="Comparaison avec la période précédente de même durée"
        >
          {delta === null ? (
            <small>{history.length ? "Non comparable" : "—"}</small>
          ) : (
            <>
              <span className={down ? "decline" : ""}>
                <span className="sr-only">{down ? "Baisse" : "Hausse"}</span>
                {down ? <ArrowDownRight /> : <ArrowUpRight />}
                {Math.abs(delta).toLocaleString("fr-FR", {
                  maximumFractionDigits: 1,
                })}{" "}
                %
              </span>
              <small>période préc.</small>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
const sources = ["student", "admin", "other"] as const;
const labels = ["Élèves", "Administration", "Autres"];
function UsageChart({
  daily,
  start,
  days,
}: {
  daily: Record<string, Point>;
  start: string;
  days: number;
}) {
  const [group, set] = useState("auto");
  const [focus, select] = useState<number | null>(null);
  const width = group === "auto" ? Math.ceil(days / 11) : Number(group);
  const points = series(start, days, daily, width);
  const values = points.map((p) => p.student + p.admin + p.other);
  const max = Math.max(...values, 0);
  const unit = 10 ** Math.floor(Math.log10((max || 1) / 5));
  const step = Math.ceil((max || 1) / 5 / unit) * unit;
  const selected = focus ?? values.lastIndexOf(max);
  const choices: Record<string, string> = { auto: "Automatique" };
  if (days <= 31) choices["1"] = "Par jour";
  if (days <= 180) choices["7"] = "7 jours";
  if (days > 30) choices["30"] = "30 jours";
  return (
    <Card className="admin-chart">
      <CardHeader>
        <CardTitle as="h2">Coûts de l’IA</CardTitle>
        <Menu
          label="Regrouper les coûts"
          value={group}
          options={choices}
          change={(v) => {
            select(null);
            set(v);
          }}
          calendar
        />
        <Actions
          title="Coûts de l’IA"
          links={[
            ["Consommation IA", "/admin/usage"],
            ["Prévisions", "/admin/forecast"],
          ]}
        />
      </CardHeader>
      <CardContent>
        {!max ? (
          <div className="admin-empty-chart">
            <p>
              {points.some((p) => p.attempts)
                ? "Aucun coût calculable sur cette période."
                : "Aucun appel IA sur cette période."}
            </p>
            <Button variant="outline" asChild>
              <Link to="/admin/usage">Examiner les appels</Link>
            </Button>
          </div>
        ) : (
          <div className="admin-plot">
            <div className="admin-scale" aria-hidden="true">
              {[5, 4, 3, 2, 1, 0].map((i) => (
                <span key={i}>
                  {(step * i).toLocaleString("fr-FR", {
                    maximumSignificantDigits: 4,
                  })}{" "}
                  $
                </span>
              ))}
            </div>
            <div className="admin-bars">
              {points.map((p, i) => {
                const date =
                  shortDate(p.start) +
                  (width > 1 ? " – " + shortDate(p.end) : "");
                return (
                  <div className="admin-column" key={p.start}>
                    <Button
                      variant="ghost"
                      aria-label={
                        date +
                        " · " +
                        sources
                          .map((k, n) => labels[n] + " " + usd(p[k]))
                          .join(", ")
                      }
                      aria-pressed={i === selected}
                      className="admin-bar"
                      onFocus={() => select(i)}
                      onMouseEnter={() => select(i)}
                      onMouseLeave={() => select(null)}
                      onBlur={() => select(null)}
                      onClick={() => select(i)}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") select(null);
                        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
                          e.preventDefault();
                          const column = e.currentTarget.parentElement;
                          const neighbor =
                            e.key === "ArrowRight"
                              ? column?.nextElementSibling
                              : column?.previousElementSibling;
                          neighbor
                            ?.querySelector<HTMLButtonElement>(".admin-bar")
                            ?.focus();
                        }
                      }}
                    >
                      {sources.map(
                        (k, n) =>
                          p[k] > 0 && (
                            <span
                              className={"segment s" + n}
                              key={k}
                              style={{
                                height: (100 * p[k]) / (step * 5) + "%",
                              }}
                            />
                          ),
                      )}
                    </Button>
                    {focus === i && (
                      <div
                        role="tooltip"
                        className={
                          "chart-detail " +
                          (i < points.length / 2 ? "left-0" : "right-0")
                        }
                      >
                        <strong>{date}</strong>
                        {sources.map((k, n) => (
                          <span key={k}>
                            <i className={"s" + n} />
                            {labels[n]}
                            <b>{usd(p[k])}</b>
                          </span>
                        ))}
                        {p.incomplete > 0 && (
                          <small>{p.incomplete} sans tarif</small>
                        )}
                      </div>
                    )}
                    <small aria-hidden="true">
                      {i % Math.ceil(points.length / 10) === 0
                        ? shortDate(p.start)
                        : ""}
                    </small>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </CardContent>
      <CardFooter>
        {labels.map((label, i) => (
          <span key={label}>
            <i className={"s" + i} />
            {label}
          </span>
        ))}
      </CardFooter>
    </Card>
  );
}
function Distribution({ plans }: { plans: Summary["plans"] }) {
  const [field, set] = useState("count");
  const values = plans.map((p) =>
    field === "count" ? p.count : field === "active" ? p.active : p.total,
  );
  const total = values.reduce((a, b) => a + b, 0);
  const format = (v: number) =>
    field === "total" ? usd(v) : v.toLocaleString("fr-FR");
  return (
    <Card className="admin-distribution">
      <CardHeader>
        <CardTitle as="h2">Répartition</CardTitle>
        <Menu
          label="Mesure par formule"
          value={field}
          change={set}
          options={{ count: "Élèves", active: "Actifs IA", total: "Coût IA" }}
        />
        <Actions
          title="Répartition"
          links={[
            ["Accès et utilisateurs", "/admin/access"],
            ["Voir les prévisions", "/admin/forecast"],
          ]}
        />
      </CardHeader>
      <CardContent>
        <div className="admin-sum">
          <strong>{format(total)}</strong>
          <span>
            {field === "total"
              ? "Coût direct"
              : field === "active"
                ? "Actifs IA"
                : "Élèves"}
            <br />
            par formule
          </span>
        </div>
        <div className="admin-stack" aria-hidden="true">
          {values.map(
            (v, i) =>
              v > 0 && <span className={"s" + i} key={i} style={{ flex: v }} />,
          )}
        </div>
        <ul>
          {plans.map((r, i) => (
            <li key={r.plan}>
              <i className={"s" + i} />
              <span>{planName(r.plan)}</span>
              {format(values[i])}
              <Badge>
                {total ? Math.round((values[i] * 100) / total) + " %" : "—"}
              </Badge>
            </li>
          ))}
        </ul>
      </CardContent>
      <CardFooter>
        <Button asChild variant="outline" className="w-full">
          <Link to="/admin/access">Voir les utilisateurs</Link>
        </Button>
      </CardFooter>
    </Card>
  );
}
function PlanTable({ plans }: { plans: Summary["plans"] }) {
  const [search, find] = useState("");
  const [sort, order] = useState("default");
  const list = plans.filter((row) =>
    planName(row.plan).toLowerCase().includes(search.trim().toLowerCase()),
  );
  if (sort === "cost") list.sort((a, b) => b.total - a.total);
  if (sort === "count") list.sort((a, b) => b.count - a.count);
  return (
    <Card className="admin-plan-table">
      <CardHeader>
        <CardTitle as="h2">Coûts par formule</CardTitle>
        <div className="relative">
          <Search className="absolute top-1/2 -translate-y-1/2 left-3 size-4 text-muted-foreground" />
          <Input
            type="search"
            aria-label="Rechercher une formule"
            placeholder="Rechercher…"
            className="pl-9"
            value={search}
            onChange={(e) => find(e.target.value)}
          />
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline">
              <ArrowUpDown />
              {sort === "cost" ? "Coût" : sort === "count" ? "Élèves" : "Trier"}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent className="w-44" align="end">
            {Object.entries({
              default: "Ordre des formules",
              cost: "Coût décroissant",
              count: "Effectif décroissant",
            }).map(([key, label]) => (
              <DropdownMenuItem key={key} onSelect={() => order(key)}>
                {label}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <Actions
          title="Coûts par formule"
          links={[
            ["Simuler la croissance", "/admin/forecast"],
            ["Voir les appels", "/admin/usage"],
          ]}
        />
      </CardHeader>
      <CardContent className="p-0 sm:p-0">
        <Grid
          head={[
            "Formule",
            "Élèves",
            "Actifs IA",
            "Coût total",
            "Par élève",
            "Sans tarif",
            "Détail",
          ]}
          rows={list.map((r) => {
            const i = plans.indexOf(r);
            const Icon = [GraduationCap, Layers, Zap, Crown][i] ?? Layers;
            return [
              <span
                key="name"
                className="flex gap-2.5 items-center font-medium"
              >
                <span className={"plan-icon s" + i}>
                  <Icon size={16} />
                </span>
                {planName(r.plan)}
              </span>,
              r.count,
              r.active,
              usd(r.total),
              usd(r.mean),
              <Badge
                key="missing"
                variant={r.missing ? "warning" : "secondary"}
              >
                {r.missing}
              </Badge>,
              <Button key="open" asChild variant="ghost" size="icon">
                <Link
                  to={"/admin/usage?plan=" + r.plan}
                  aria-label={"Appels · " + planName(r.plan)}
                >
                  <ChevronRight />
                </Link>
              </Button>,
            ];
          })}
        />
      </CardContent>
    </Card>
  );
}
export function Overview({
  state,
  data,
  start,
  end,
  setDates,
}: Period & { state: State; data: Summary }) {
  const t = data.totals;
  const stats = useData("/trend?" + new URLSearchParams({ start, end }), trend);
  const history = stats.data
    ? series(start, t.days, stats.data.daily, Math.ceil(t.days / 15))
    : [];
  const previous = stats.data?.previous;
  const [now] = useState(() => Date.now());
  const days = Math.max(
    0,
    Math.ceil((Date.parse(state.started) + 30 * 86400000 - now) / 86400000),
  );
  const threshold = state.stage === "closed_alpha" ? 10 : 25;
  return (
    <>
      <ReportTools {...{ start, end, setDates }}>
        <Button
          onClick={() => exportReport(data, start, end, stats.data?.daily)}
        >
          <Download />
          Exporter
        </Button>
      </ReportTools>
      {t.missing > 0 && (
        <Link
          className="inline-flex items-center gap-2 text-sm text-muted-foreground underline underline-offset-4"
          to="/admin/usage?outcome=incomplete"
        >
          {t.missing === 1
            ? "Coûts provisoires · 1 appel sans tarif"
            : "Coûts provisoires · " + t.missing + " appels sans tarif"}
        </Link>
      )}
      <div className="admin-stats">
        <Metric
          title="Appels IA"
          value={t.attempts.toLocaleString("fr-FR")}
          prior={previous?.attempts}
          history={history.map((p) => p.attempts)}
          path="/admin/usage"
        />
        <Metric
          title="Coût IA des élèves"
          value={usd(t.direct)}
          prior={
            previous?.incomplete || t.missing ? undefined : previous?.student
          }
          history={history.map((p) => p.student)}
          path="/admin/usage?category=student"
        />
        <Metric
          title="Coût IA admin"
          value={usd(t.admin)}
          prior={
            previous?.incomplete || t.missing ? undefined : previous?.admin
          }
          history={history.map((p) => p.admin)}
          path="/admin/usage?category=admin"
        />
      </div>
      <div className="admin-charts">
        {stats.data ? (
          <UsageChart
            key={start + end}
            daily={stats.data.daily}
            start={start}
            days={t.days}
          />
        ) : stats.error ? (
          <Notice error>
            Historique indisponible.{" "}
            <Button variant="outline" onClick={() => void stats.refetch()}>
              Réessayer
            </Button>
          </Notice>
        ) : (
          <Skeleton className="min-h-64" />
        )}
        <Distribution plans={data.plans} />
      </div>
      <PlanTable plans={data.plans} />
      {(t.missing > 0 || t.unknown > 0 || t.covered < t.days) && (
        <Notice>
          Coûts calculés provisoires · {t.covered}/{t.days} jours rapprochés,{" "}
          {t.missing} appels non tarifés et {t.unknown} paiements sans taux ou
          mode vérifié.{" "}
          <Link className="underline" to="/admin/expenses">
            Rapprocher les dépenses
          </Link>
        </Notice>
      )}
      <Panel
        title="Bilan financier"
        hint={
          days
            ? "Premier bilan de calibration dans " +
              days +
              " jours. Les objectifs déclenchent des alertes sans bloquer les appels."
            : "Les 30 premiers jours de suivi sont écoulés. Comparez les objectifs aux dépenses."
        }
      >
        <Metrics
          values={[
            ["Élèves actifs", state.students],
            ["Abonnements", state.subscriptions],
            ["Dépenses", usd(t.total)],
            ["Revenus réels", usd(t.live)],
            ["IA des élèves", usd(t.direct)],
            ["IA admin", usd(t.admin)],
            ["Autres appels", usd(t.other)],
            ["Ventes simulées", usd(t.simulated)],
          ]}
        />
        <div className="flex flex-wrap justify-between gap-2">
          <strong>Consommation Gemini · {usd(t.spend)}</strong>
          <span>
            Objectif mensuel · {state.target ? usd(state.target) : "à définir"}
          </span>
        </div>
        {state.target &&
          start === today().slice(0, 8) + "01" &&
          end === today() && (
            <Progress
              aria-label="Part de l’objectif mensuel"
              value={Math.min(100, Math.max(0, (t.spend / state.target) * 100))}
            />
          )}
        {state.stage !== "paid_launch" && state.students >= threshold && (
          <p>
            Le seuil indicatif de {threshold} élèves est atteint. Les
            invitations restent ouvertes.
          </p>
        )}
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

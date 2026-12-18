import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import {
  Download,
  ListFilter,
  Activity,
  Wallet,
  BadgeCheck,
  ChevronRight,
} from "lucide-react";
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { CostChart } from "./CostChart";
import { apiClient } from "@/core/api";
import { dateLabel, plans, planName, root, usd, useData } from "./data";
import {
  Choice,
  Field,
  Grid,
  Stats,
  Pair,
  Lines,
  Notice,
  Pager,
  Panel,
} from "./shared";

const schema = z.object({
  total: z.number(),
  usd: z.coerce.number(),
  incomplete: z.number(),
  trend: z.array(z.tuple([z.string(), z.coerce.number()])),
  items: z.array(
    z.object({
      id: z.string(),
      email: z.string().nullable(),
      actor_id: z.string().nullable(),
      performed_at: z.string(),
      feature: z.string(),
      category: z.string(),
      plan: z.string(),
      model: z.string(),
      operation: z.string(),
      stage: z.string(),
      environment: z.string(),
      tokens: z.record(z.string(), z.number()).nullable(),
      audio_seconds: z.number().nullable(),
      latency_ms: z.number().nullable(),
      outcome: z.string().nullable(),
      usd: z.coerce.number().nullable(),
    }),
  ),
});
const categories = {
  student: "Élèves",
  admin: "Administration",
  system: "Système",
};
const outcomes = {
  ok: "Réussi",
  failed: "Échec",
  interrupted: "Interrompu",
  incomplete: "Coût inconnu",
};
export function Usage({ dates }: { dates: string }) {
  const [query, setQuery] = useSearchParams();
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const page = Math.max(1, Number(query.get("page")) || 1);
  const set = (key: string) => (v: string) => {
    const next = new URLSearchParams(query);
    next.delete("page");
    if (v && v !== "all") next.set(key, v);
    else next.delete(key);
    setQuery(next, { replace: true });
  };
  const path = "/usage?" + dates + "&" + query;
  const { data, isPending, error: failure } = useData(path, schema);
  const choice = (key: string, label: string, opts: Record<string, string>) => (
    <Choice
      label={label}
      options={{ all: "Tous", ...opts }}
      set={set(key)}
      value={query.get(key) ?? "all"}
    />
  );
  const filters = Array.from(query.keys()).filter(
    (k) => !["page", "category"].includes(k),
  );
  const [advanced, show] = useState(false);
  async function download() {
    if (!data?.total) return;
    setExporting(true);
    setError("");
    try {
      const rows = [Object.keys(data.items[0]).join(";")];
      for (let p = 1; p <= Math.ceil(data.total / 25); p++) {
        const params = new URLSearchParams(query);
        params.set("page", String(p));
        const batch = schema.parse(
          await apiClient(root + "/usage?" + dates + "&" + params),
        );
        for (const row of batch.items)
          rows.push(
            Object.values(row)
              .map((v) => {
                const s =
                  typeof v === "object" && v
                    ? JSON.stringify(v)
                    : String(v ?? "");
                return (
                  '"' +
                  (/^[=+@\-\t\r]/.test(s) ? "'" : "") +
                  s.replaceAll('"', '""') +
                  '"'
                );
              })
              .join(";"),
          );
      }
      const link = document.createElement("a");
      link.href = URL.createObjectURL(
        new Blob(["\ufeff", rows.join("\r\n")], {
          type: "text/csv;charset=utf-8",
        }),
      );
      link.download = "consommation-ia.csv";
      link.click();
      URL.revokeObjectURL(link.href);
    } catch {
      setError("Export incomplet. Réessayez.");
    } finally {
      setExporting(false);
    }
  }
  return (
    <>
      <div className="pilot-tools">
        <div
          className="pilot-segments"
          role="group"
          aria-label="Origine des appels"
        >
          {Object.entries({ all: "Tous", ...categories }).map(
            ([key, label]) => (
              <Button
                variant="ghost"
                key={key}
                aria-pressed={(query.get("category") ?? "all") === key}
                onClick={() => set("category")(key)}
              >
                {label}
              </Button>
            ),
          )}
        </div>
        <div className="pilot-actions">
          <Button
            variant="outline"
            aria-expanded={advanced}
            aria-controls="usage-filters"
            onClick={() => show(!advanced)}
          >
            <ListFilter />
            Filtres {filters.length || ""}
          </Button>
          <Button
            disabled={!data?.items.length || exporting}
            onClick={download}
          >
            <Download />
            {exporting ? "Export en cours…" : "Exporter en CSV"}
          </Button>
        </div>
      </div>
      <div id="usage-filters" hidden={!advanced}>
        <Panel
          title="Filtrer les appels"
          actions={
            <Button variant="outline" onClick={() => setQuery({})}>
              Réinitialiser
            </Button>
          }
        >
          <div className="pilot-fields">
            {choice(
              "plan",
              "Formule",
              Object.fromEntries(plans.map((s) => [s, planName(s)])),
            )}
            {choice("outcome", "Résultat", outcomes)}
            {choice("environment", "Paiement", {
              sandbox: "Test",
              live: "Réel",
              unknown: "Non vérifié",
            })}
            {Object.entries({
              feature: "Fonction",
              model: "Modèle",
              actor: "Identifiant du compte",
              operation: "Opération",
            }).map(([key, label]) => (
              <Field
                key={key}
                label={label}
                value={query.get(key) ?? ""}
                set={set(key)}
              />
            ))}
          </div>
        </Panel>
      </div>
      {!advanced && !!filters.length && (
        <div className="pilot-actions">
          {filters.map((k) => (
            <Button
              key={k}
              className="max-w-full"
              variant="outline"
              onClick={() => set(k)("")}
            >
              <span className="truncate">
                {k === "plan" ? planName(query.get(k)!) : query.get(k)}
              </span>{" "}
              ×
            </Button>
          ))}
        </div>
      )}
      {error && <Notice error>{error}</Notice>}
      {failure && (
        <Notice error>Vérifiez les filtres et l’identifiant du compte.</Notice>
      )}
      {isPending && <p role="status">Recherche des appels…</p>}
      {data && (
        <>
          <Stats
            items={[
              [
                "Appels",
                data.total,
                Activity,
                categories[query.get("category") as keyof typeof categories] ??
                  "Toutes origines",
              ],
              ["Coût calculé", usd(data.usd), Wallet, "Appels tarifés"],
              [
                "Mesures tarifées",
                data.total
                  ? Math.round(100 * (1 - data.incomplete / data.total)) + " %"
                  : "—",
                BadgeCheck,
                data.incomplete + " sans tarif",
              ],
            ]}
          />
          <Panel
            title="Dépense quotidienne"
            hint="Jours avec appels en UTC. Les coûts inconnus sont exclus."
          >
            <CostChart
              series={["Coût IA"]}
              points={data.trend.map(([day, value]) => ({
                label: day.slice(8) + "/" + day.slice(5, 7),
                description: dateLabel(day),
                values: [value],
              }))}
            />
          </Panel>
          <Panel
            title="Journal des appels"
            hint="Les générations et les tests internes apparaissent sous Administration. Sélectionnez un compte pour filtrer le journal."
          >
            <Grid
              stack
              head={[
                "Compte",
                "Fonction",
                "Date UTC",
                "Résultat",
                "Coût calculé",
                "Détail",
              ]}
              rows={data.items.map((r) => [
                <Pair
                  key="actor"
                  title={
                    r.actor_id ? (
                      <Button
                        variant="link"
                        className="h-auto p-0"
                        onClick={() => set("actor")(r.actor_id!)}
                      >
                        {r.email ?? r.actor_id}
                      </Button>
                    ) : (
                      (categories[r.category as keyof typeof categories] ??
                      r.category)
                    )
                  }
                  detail={
                    !r.actor_id
                      ? null
                      : r.category === "student"
                        ? planName(r.plan)
                        : categories[r.category as keyof typeof categories]
                  }
                />,
                <Pair key="feature" title={r.feature} detail={r.model} />,
                <Pair
                  key="date"
                  title={dateLabel(r.performed_at)}
                  detail={r.performed_at.slice(11, 19)}
                />,
                <span
                  key="status"
                  className="pilot-status"
                  data-muted={r.outcome !== "ok"}
                  data-alert={r.outcome === "failed"}
                >
                  {outcomes[r.outcome as keyof typeof outcomes] ?? "Sans reçu"}
                </span>,
                usd(r.usd),
                <Dialog key={r.id}>
                  <DialogTrigger asChild>
                    <Button
                      variant="outline"
                      size="icon"
                      aria-label={"Détail de l’appel " + r.feature}
                    >
                      <ChevronRight />
                    </Button>
                  </DialogTrigger>
                  <DialogContent className="max-h-[90dvh] overflow-auto">
                    <DialogHeader>
                      <DialogTitle>Détail de l’appel</DialogTitle>
                      <DialogDescription>
                        {r.feature} · {r.model}
                      </DialogDescription>
                    </DialogHeader>
                    <Lines
                      items={[
                        ["Coût calculé", usd(r.usd)],
                        [
                          "Formule",
                          r.plan === "internal"
                            ? "Usage interne"
                            : planName(r.plan),
                        ],
                        [
                          "Paiement",
                          r.environment === "sandbox"
                            ? "Test"
                            : r.environment === "live"
                              ? "Réel"
                              : "Non vérifié",
                        ],
                        [
                          "Jetons",
                          Object.entries(r.tokens ?? {})
                            .map(([k, n]) => k + " " + n)
                            .join(" · ") || "—",
                        ],
                        ["Audio (s)", r.audio_seconds?.toFixed(1)],
                        ["Durée (ms)", r.latency_ms],
                        ["Opération", r.operation],
                      ]}
                    />
                    <DialogFooter>
                      <DialogClose asChild>
                        <Button onClick={() => set("operation")(r.operation)}>
                          Filtrer par opération
                        </Button>
                      </DialogClose>
                    </DialogFooter>
                  </DialogContent>
                </Dialog>,
              ])}
            />
            <Pager
              page={page}
              set={(p) => set("page")(String(p))}
              more={page * 25 < data.total}
            />
          </Panel>
        </>
      )}
    </>
  );
}

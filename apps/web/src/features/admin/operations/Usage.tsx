import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { apiClient } from "@/core/api";
import { plans, planName, root, usd, useData } from "./data";
import { Choice, Field, Grid, Metrics, Notice, Pager, Panel } from "./shared";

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
  const max = Math.max(...(data?.trend.map((a) => a[1]) ?? []), 0.000001);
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
      <Panel
        title="Filtrer les appels"
        hint="Les tests, les reprises et les générations internes restent séparés des abonnements."
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {choice("category", "Origine", categories)}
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
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setQuery({})}>
            Réinitialiser
          </Button>
          <Button
            disabled={!data?.items.length || exporting}
            onClick={download}
          >
            {exporting ? "Export en cours…" : "Exporter en CSV"}
          </Button>
        </div>
      </Panel>
      {error && <Notice error>{error}</Notice>}
      {failure && (
        <Notice error>Vérifiez les filtres et l’identifiant du compte.</Notice>
      )}
      {isPending && <p role="status">Recherche des appels…</p>}
      {data && (
        <>
          <Metrics
            values={[
              ["Appels", data.total],
              ["Coût calculé", usd(data.usd)],
              ["Sans coût vérifié", data.incomplete],
              [
                "Mesures tarifées",
                data.total
                  ? Math.round(100 * (1 - data.incomplete / data.total)) + " %"
                  : "—",
              ],
            ]}
          />
          {!!data.trend.length && (
            <Panel
              title="Dépense quotidienne"
              hint="Jours avec appels, en UTC. Les mesures non tarifées sont exclues."
            >
              <div className="flex gap-3 overflow-x-auto">
                {data.trend.map(([d, n]) => (
                  <div
                    key={d}
                    className="flex min-w-20 flex-1 flex-col items-center justify-end gap-1 text-xs tabular-nums"
                  >
                    <span>{usd(n)}</span>
                    <div
                      className="w-6 rounded-t bg-primary"
                      style={{ height: (80 * n) / max }}
                    />
                    {d.slice(5)}
                  </div>
                ))}
              </div>
            </Panel>
          )}
          <Panel
            title="Journal des appels"
            hint="Sélectionnez un compte ou une opération pour retrouver les appels liés."
          >
            <Grid
              head={[
                "Date UTC",
                "Compte",
                "Formule",
                "Fonction",
                "Coût calculé",
                "Résultat",
                "Modèle",
                "Jetons",
                "Audio (s)",
                "Durée (ms)",
                "Paiement",
                "Opération",
              ]}
              rows={data.items.map((r) => [
                r.performed_at.slice(0, 19).replace("T", " "),
                r.actor_id ? (
                  <Button
                    key="actor"
                    variant="link"
                    onClick={() => set("actor")(r.actor_id!)}
                  >
                    {r.email ?? r.actor_id}
                  </Button>
                ) : (
                  r.category
                ),
                planName(r.plan),
                r.feature,
                usd(r.usd),
                outcomes[r.outcome as keyof typeof outcomes] ?? "Sans reçu",
                r.model,
                Object.entries(r.tokens ?? {})
                  .filter(([, n]) => n)
                  .map(([k, n]) => k + " " + n)
                  .join(" · ") || "—",
                r.audio_seconds?.toFixed(1),
                r.latency_ms,
                r.environment,
                <Button
                  key="operation"
                  variant="link"
                  onClick={() => set("operation")(r.operation)}
                >
                  {r.operation}
                </Button>,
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

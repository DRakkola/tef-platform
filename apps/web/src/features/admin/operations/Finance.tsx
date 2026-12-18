import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Wallet, Cpu, Receipt, Plus, Upload } from "lucide-react";
import { Progress } from "@/components/ui/progress";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  dateLabel,
  type Summary,
  type State,
  today,
  usd,
  useAction,
  useData,
} from "./data";
import {
  Choice,
  Feedback,
  Grid,
  Stats,
  Lines,
  Pair,
  Notice,
  Pager,
  Panel,
} from "./shared";
const kinds = {
  expense: "Dépense ponctuelle",
  monthly: "Dépense mensuelle",
  google: "Relevé Gemini du jour",
  topup: "Recharge Google",
  fx: "Taux de change des ventes",
};
const entry = z
  .object({
    kind: z.enum(["expense", "monthly", "google", "topup", "fx"]),
    reference: z.string().regex(/^[a-zA-Z0-9_.-]{1,120}$/),
    label: z.string().trim().min(1).max(120),
    day: z.iso.date(),
    through: z.iso.date().nullish(),
    currency: z.string().regex(/^[A-Z]{3}$/),
    amount: z.coerce.number(),
    rate: z.coerce.number().positive(),
  })
  .refine((x) => x.amount >= 0 || x.kind === "google");
const registerSchema = z.object({ total: z.number(), items: z.array(entry) });
export function Finance({ t, state }: { t: Summary["totals"]; state: State }) {
  const [editor, edit] = useState<"import" | "entry" | null>(null);
  const [page, setPage] = useState(1);
  const query = useData("/entries?page=" + page, registerSchema);
  const action = useAction();
  const [issue, setIssue] = useState("");
  const { register, handleSubmit, control, setValue, reset, formState } =
    useForm({
      resolver: zodResolver(entry),
      defaultValues: {
        kind: "expense" as const,
        reference: crypto.randomUUID(),
        label: "",
        day: today(),
        currency: "USD",
        amount: 0,
        rate: 1,
      },
    });
  const kind = useWatch({ control, name: "kind" });
  async function upload(file?: File) {
    if (!file) return;
    action.reset();
    try {
      if (file.size > 150000 || !file.name.endsWith(".csv")) throw Error();
      const [head, ...rows] = (await file.text()).trim().split(/\r?\n/);
      if (
        head !== "day,amount,currency,rate" ||
        !rows.length ||
        rows.length > 500
      )
        throw Error();
      const items = rows.map((line) => {
        const [day, amount, currency, rate, ...rest] = line.split(",");
        if (rest.length || !amount) throw Error();
        return entry.parse({
          day,
          amount,
          currency,
          rate,
          label: "Gemini",
          kind: "google",
          reference: "google." + day,
        });
      });
      setIssue("");
      action.mutate({ path: "/entries", body: { items } });
    } catch {
      setIssue(
        "Fichier CSV invalide. Vérifiez les quatre colonnes, les dates et les montants.",
      );
    }
  }
  return (
    <>
      <Stats
        items={[
          ["Dépenses totales", usd(t.total), Wallet, "Sur la période"],
          ["Gemini retenu", usd(t.spend), Cpu, t.covered + " jours rapprochés"],
          [
            "Autres dépenses",
            usd(t.expenses),
            Receipt,
            "Dont " + usd(t.recurring) + " récurrentes",
          ],
        ]}
      />
      <div className="pilot-split">
        <Panel
          title="Rapprochement Google"
          actions={
            <Button
              variant="outline"
              disabled={action.isPending}
              onClick={() => {
                action.reset();
                setIssue("");
                edit(editor === "import" ? null : "import");
              }}
              aria-expanded={editor === "import"}
            >
              <Upload />
              Importer un CSV
            </Button>
          }
        >
          {editor === "import" && (
            <div className="border-t pt-4 space-y-3">
              <Label htmlFor="statement">
                Importer les totaux journaliers Gemini · CSV UTF-8, 500 lignes
                maximum
              </Label>
              <Input
                id="statement"
                type="file"
                accept=".csv"
                disabled={action.isPending}
                onChange={(e) => upload(e.target.files?.[0])}
              />
              <p className="text-sm text-muted-foreground">
                En-tête attendu <code>day,amount,currency,rate</code> · Date
                AAAA-MM-JJ · Taux en USD par unité.
              </p>
              {issue && <Notice error>{issue}</Notice>}
              <Feedback action={action} />
            </div>
          )}
          <div className="flex justify-between gap-2 text-sm">
            Jours rapprochés{" "}
            <strong>
              {t.covered} / {t.days}
            </strong>
          </div>
          <Progress
            aria-label="Jours rapprochés"
            value={(100 * t.covered) / t.days}
          />
          <Lines
            items={[
              ["Calcul IA", usd(t.calculated)],
              ["Relevés Google", usd(t.billed)],
              ["Écart sur les jours couverts", usd(t.difference)],
            ]}
          />
          <p className="text-sm text-muted-foreground">
            {state.sync_error
              ? "Échec de synchronisation BigQuery."
              : state.synced
                ? "Dernière synchronisation " +
                  new Date(state.synced).toLocaleString("fr-FR")
                : "Aucune synchronisation BigQuery confirmée."}{" "}
            Les relevés remplacent les montants calculés des jours couverts.
          </p>
        </Panel>
        <Panel title="Crédit Google">
          <div className="admin-sum">
            <strong>{usd(t.balance)}</strong>
          </div>
          <Lines
            items={[
              ["Solde", "Estimé en fin de période"],
              ["Recharges", usd(t.prepaid)],
            ]}
          />
          <p className="text-sm text-muted-foreground">
            Le solde dépend du crédit initial, des recharges et des appels
            mesurés. Vérifiez-le dans Google avant toute recharge. Les recharges
            sont exclues des dépenses.
          </p>
        </Panel>
      </div>
      <Panel
        title="Registre des opérations"
        hint="Toutes les dates · montants d’origine et équivalents en dollars."
        actions={
          <Button
            aria-expanded={editor === "entry"}
            disabled={action.isPending}
            onClick={() => {
              action.reset();
              edit(editor === "entry" ? null : "entry");
            }}
          >
            <Plus />
            {editor === "entry" ? "Fermer la saisie" : "Ajouter une opération"}
          </Button>
        }
      >
        {editor === "entry" && (
          <div className="space-y-4 border-t pt-4">
            <p className="text-sm text-muted-foreground">
              Utilisez le taux du jour. Pour un relevé, saisissez le total
              Google de la journée UTC.
            </p>
            <form
              className="pilot-fields"
              onSubmit={handleSubmit((values) =>
                action.mutate(
                  { path: "/entries", body: { items: [values] } },
                  {
                    onSuccess: () => {
                      reset({
                        ...values,
                        reference: crypto.randomUUID(),
                        amount: 0,
                        label: "",
                      });
                      setPage(1);
                    },
                  },
                ),
              )}
            >
              <Choice
                label="Nature"
                value={kind}
                set={(v) => setValue("kind", entry.shape.kind.parse(v))}
                options={kinds}
              />
              {(
                [
                  "label",
                  "day",
                  "amount",
                  "currency",
                  "rate",
                  "reference",
                ] as const
              ).map((key, i) => (
                <div
                  key={key}
                  hidden={key === "amount" && kind === "fx"}
                  className="space-y-2"
                >
                  <Label htmlFor={key}>
                    {
                      [
                        "Libellé",
                        "Date",
                        "Montant",
                        "Devise (USD, EUR, TND…)",
                        "Taux vers USD",
                        "Référence unique",
                      ][i]
                    }
                  </Label>
                  <Input
                    id={key}
                    type={
                      key === "day"
                        ? "date"
                        : key === "amount" || key === "rate"
                          ? "number"
                          : "text"
                    }
                    step="any"
                    required
                    {...register(key)}
                  />
                </div>
              ))}
              {kind === "monthly" && (
                <div className="space-y-2">
                  <Label htmlFor="through">Dernière date incluse</Label>
                  <Input
                    type="date"
                    id="through"
                    {...register("through", {
                      setValueAs: (v) => v || null,
                      shouldUnregister: true,
                    })}
                  />
                </div>
              )}
              <Button className="self-end" disabled={action.isPending}>
                Enregistrer
              </Button>
            </form>
            {Object.keys(formState.errors).length > 0 && (
              <Notice error>
                Vérifiez la référence, la devise et les montants.
              </Notice>
            )}
            <Feedback action={action} />
          </div>
        )}
        {query.error && <Notice error>{query.error.message}</Notice>}
        {query.data && (
          <>
            <Grid
              stack
              head={["Date", "Nature", "Libellé", "Montant", "Taux", "USD"]}
              rows={query.data.items.map((r) => [
                <Pair
                  key="date"
                  title={dateLabel(r.day)}
                  detail={r.through && "Jusqu’au " + dateLabel(r.through)}
                />,
                kinds[r.kind],
                <Pair key="entry" title={r.label} detail={r.reference} />,
                r.kind === "fx" ? r.currency : r.amount + " " + r.currency,
                r.rate,
                r.kind === "fx" ? "—" : usd(r.amount * r.rate),
              ])}
            />
            <Pager
              page={page}
              set={setPage}
              more={page * 25 < query.data.total}
            />
          </>
        )}
      </Panel>
    </>
  );
}

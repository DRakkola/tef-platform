import { z } from "zod";
import { Link } from "react-router-dom";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { dateLabel } from "./api";

export const simulationQuoteSchema = z.object({
  allowed: z.boolean(),
  lines: z.array(z.object({
    component: z.string(),
    reserved_units: z.number().int().nonnegative().optional(),
    unit: z.enum(["seconds", "activity"]).optional(),
    period_basis: z.string().nullish(),
    duration_seconds: z.number().nullish(),
    source: z.string(),
    wallet_cost: z.number(),
    wallet_balance: z.number(),
    included_remaining: z.number().nullable(),
    pack_remaining: z.number(),
    referral_remaining: z.number(),
    reset_at: z.string().nullable(),
  })),
  deadline: z.string().nullable(),
  referral_cost: z.number(),
  referral_balance: z.number(),
  quote_key: z.string().nullable(),
  quote_expires_at: z.string().datetime({ offset: true }).nullish(),
  message: z.string().nullable(),
});
export type SimulationQuote = z.infer<typeof simulationQuoteSchema>;

export const componentLabels: Record<string, string> = {
  comprehension: "Compréhension",
  writing_a: "Écriture · Section A",
  writing_b: "Écriture · Section B",
  speaking: "Expression orale",
};

function Charge({ line }: { line: SimulationQuote["lines"][number] }) {
  const period = line.period_basis === "billing_period" ? " par période d’abonnement"
    : line.period_basis === "calendar_month" ? " par mois civil"
    : line.period_basis === "one_time" ? " à usage unique" : "";
  if (line.source === "unavailable") {
    return <dd>Accès insuffisant</dd>;
  }
  if (line.unit === "seconds" && line.reserved_units != null) {
    const included = Math.min(line.reserved_units, line.included_remaining ?? 0);
    const pack = line.reserved_units - included;
    return (
      <>
        <dd>Réservation maximale de {line.reserved_units} s</dd>
        <dd className="text-muted-foreground">
          {line.source === "unlimited" ? "Inclus dans votre offre" : [
            included > 0 && `${included} s incluses${period}`,
            pack > 0 && `${pack} s du pack`,
          ].filter(Boolean).join(" + ")}
        </dd>
        <dd>Le temps inutilisé sera libéré à la clôture.</dd>
      </>
    );
  }
  const sourceText: Record<string, string> = {
    included: `1 unité de votre allocation incluse${period}`,
    unlimited: "Inclus dans votre offre",
    pack: "1 unité de votre pack",
    referral_allowance: "1 accès de parrainage déjà converti",
    wallet: `${line.wallet_cost} crédits IA sur ${line.wallet_balance} admissibles`,
  };
  return (
    <>
      <dd>{sourceText[line.source]}</dd>
      {line.source === "included" && <dd className="text-muted-foreground">{line.included_remaining} unité(s) incluse(s) restante(s)</dd>}
      {line.source === "pack" && <dd className="text-muted-foreground">{line.pack_remaining} unité(s) de pack restante(s)</dd>}
      {line.source === "referral_allowance" && <dd className="text-muted-foreground">{line.referral_remaining} accès converti(s) disponible(s)</dd>}
    </>
  );
}

export function SimulationCost({ quote }: { quote: SimulationQuote }) {
  const walletTotal = quote.lines
    .filter((line) => line.source === "wallet")
    .reduce((total, line) => total + line.wallet_cost, 0);
  return (
    <div className="space-y-3">
      <dl className="space-y-3 text-sm">
        {quote.lines.map((line) => (
          <div key={line.component} className="rounded-panel bg-muted/40 p-3">
            <dt className="font-semibold">{componentLabels[line.component] || line.component}</dt>
            {line.duration_seconds && <dd className="text-muted-foreground">{Math.ceil(line.duration_seconds / 60)} min</dd>}
            <Charge line={line} />
            {line.source === "unavailable" && line.wallet_cost > 0 && <dd>{line.wallet_cost} crédits IA requis · {line.wallet_balance} admissibles</dd>}
            {line.source === "unavailable" && line.reset_at && <dd>Remise à zéro le {dateLabel(line.reset_at)}</dd>}
          </div>
        ))}
      </dl>
      {quote.referral_cost > 0 && (
        <p className="text-sm font-semibold">{quote.referral_cost} crédits de parrainage sur {quote.referral_balance} admissibles</p>
      )}
      {quote.lines.length > 1 && quote.allowed && <p className="text-sm font-semibold">Total débité du portefeuille · {walletTotal} crédits IA</p>}
      {quote.quote_expires_at && (
        <p className="text-sm text-muted-foreground">
          Devis valable jusqu’à <time dateTime={quote.quote_expires_at}>{new Date(quote.quote_expires_at).toLocaleTimeString("fr-FR")}</time>
        </p>
      )}
      {quote.deadline && <p className="text-sm text-muted-foreground">Réservation jusqu’au {dateLabel(quote.deadline)}</p>}
      {!quote.allowed && (
        <Alert>
          <AlertTitle>Simulation indisponible</AlertTitle>
          <AlertDescription>
            {quote.message}{" "}
            <Link className="underline" to="/practice/reviews">Revoir mes corrections</Link>
            {" · "}
            <Link className="underline" to="/billing?section=credits">Voir mes crédits</Link>
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}

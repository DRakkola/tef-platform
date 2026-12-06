import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { useLearningAllowances } from "./api";
import {
  formatCreditCount,
  formatOralTime,
  learningFeatureNames,
  oralMinutesRule,
} from "./usageLabels";

const cycles = {
  day: "Chaque jour",
  calendar_month: "Chaque mois",
  billing_period: "Par période d’abonnement",
  one_time: "Une seule fois",
};

function resetLabel(value: string, timeZone: string) {
  return new Intl.DateTimeFormat("fr-CA", {
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  }).format(new Date(value));
}

export function LearningAccessPanel() {
  const query = useLearningAllowances();

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Inclus dans votre formule</CardTitle>
        <CardDescription>
          {oralMinutesRule} Une activité en cours peut déjà être décomptée.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {query.isPending ? (
          <Skeleton className="h-40" aria-label="Chargement des quotas" />
        ) : query.isError ? (
          <Alert variant="destructive">
            <AlertTitle>Quotas indisponibles</AlertTitle>
            <AlertDescription>
              <Button
                variant="outline"
                className="mt-2 min-h-11"
                onClick={() => void query.refetch()}
              >
                Réessayer
              </Button>
            </AlertDescription>
          </Alert>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {query.data.map((item) => {
              const label = learningFeatureNames[item.feature] ?? item.feature;
              const limit = item.included_limit;
              const knownLimit = limit != null && limit > 0;
              const remaining = item.remaining ?? 0;
              const isDuration = item.feature === "ai_oral_practice";
              const isOralEvaluation = item.feature === "ai_speaking";
              const format = isDuration ? formatOralTime : String;
              const used = knownLimit ? limit - remaining : 0;
              const oralPrice = item.wallet_credit_cost ?? item.credit_cost;

              return (
                <li
                  key={item.feature}
                  className="min-w-0 space-y-2 rounded-xl border bg-muted/25 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold">{label}</h3>
                    {!item.enabled && (
                      <Badge variant="secondary">Indisponible</Badge>
                    )}
                  </div>
                  {item.included_cycle && (
                    <p className="text-xs text-muted-foreground">
                      {cycles[item.included_cycle]}
                      {item.included_scope === "section_a" && " · Section A"}
                    </p>
                  )}
                  {isDuration && (
                    <p className="text-xs text-muted-foreground">
                      Temps de conversation et retour de séance inclus.
                    </p>
                  )}
                  {item.unlimited ? (
                    <p className="text-sm font-semibold">Accès illimité</p>
                  ) : knownLimit ? (
                    <>
                      <p className="text-sm font-semibold tabular-nums">
                        {isDuration && "Temps restant · "}
                        {format(remaining)} sur {format(limit)}
                        {!isDuration &&
                          (remaining > 1 ? " restants" : " restant")}
                      </p>
                      <Progress
                        value={(used / limit) * 100}
                        aria-label={`${label} · utilisation du quota`}
                        aria-valuetext={`${format(used)} sur ${format(limit)} utilisé ou réservé`}
                      />
                      <p className="text-xs text-muted-foreground tabular-nums">
                        {format(used)}{" "}
                        {isDuration
                          ? "de pratique comptabilisée"
                          : "utilisé(s) ou réservé(s)"}
                      </p>
                    </>
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      {limit === 0
                        ? "Sans quota inclus"
                        : `${format(remaining)} restant(s)`}
                    </p>
                  )}
                  {item.reset_at && (
                    <p className="text-xs text-muted-foreground">
                      Renouvellement du quota le{" "}
                      {resetLabel(item.reset_at, item.timezone)} (
                      {item.timezone})
                    </p>
                  )}
                  {!!item.pack_remaining && (
                    <p className="text-xs font-semibold text-primary">
                      Pack Urgence IA · {format(item.pack_remaining)} en plus
                    </p>
                  )}
                  {!!item.referral_remaining && (
                    <p className="text-xs font-semibold text-primary">
                      Parrainage · {format(item.referral_remaining)} en plus
                    </p>
                  )}
                  {isOralEvaluation && !item.unlimited && oralPrice > 0 && (
                    <p className="text-xs text-muted-foreground">
                      {formatCreditCount(oralPrice)} par évaluation admissible
                      après épuisement des évaluations incluses.
                    </p>
                  )}
                  {item.enabled && item.credit_cost > 0 && (
                    <p className="text-xs text-muted-foreground">
                      {isOralEvaluation
                        ? "Votre confirmation est requise avant le débit."
                        : `${formatCreditCount(item.credit_cost)} par utilisation, avec votre confirmation.`}
                      {item.credit_balance < item.credit_cost &&
                        " Solde admissible insuffisant."}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

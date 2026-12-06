import { useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Coins } from "lucide-react";
import { Pager } from "@/features/learning/Shared";
import {
  formatCreditCount as creditsLabel,
  learningFeatureNames,
} from "@/features/learning/usageLabels";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatPriceCents } from "../formatPrice";
import { formatBillingDate } from "./CurrentPlanHero";
import type { CreditBalance, CreditUsageOverview, Product } from "../types";

const sources: Record<string, string> = {
  purchase: "Achat",
  pack_purchase: "Achat",
  subscription_allowance: "Allocation d’abonnement",
  promotional_grant: "Promotion",
  admin_grant: "Crédits accordés",
};

function creditSource(item: {
  grant_type?: string | null;
  is_referral?: boolean;
}) {
  if (item.is_referral) return "Parrainage";
  return item.grant_type ? sources[item.grant_type] : undefined;
}

function featureName(feature: string) {
  return learningFeatureNames[feature] ?? feature.replace(/_/g, " ");
}

interface CreditBalanceSectionProps {
  credits?: CreditBalance;
  usage?: CreditUsageOverview;
  usagePending: boolean;
  usageUnavailable: boolean;
  onRetryUsage: () => void;
  creditPackProducts?: Product[];
  onBuyCredits: (priceId: string) => void;
  onViewReferrals: () => void;
}

export function CreditBalanceSection({
  credits,
  usage,
  usagePending,
  usageUnavailable,
  onRetryUsage,
  creditPackProducts = [],
  onBuyCredits,
  onViewReferrals,
}: CreditBalanceSectionProps) {
  const [page, setPage] = useState(1);
  const pageSize = 10;
  const balance =
    credits?.balance ??
    credits?.available_balance ??
    credits?.total_balance ??
    0;
  const activeGrants = credits?.active_grants ?? [];
  const sourceBalances = new Map<string, number>();
  for (const grant of activeGrants) {
    const source = creditSource(grant) ?? "Crédits accordés";
    const remaining = grant.remaining_credits ?? grant.amount ?? 0;
    sourceBalances.set(source, (sourceBalances.get(source) ?? 0) + remaining);
  }
  const eligible = [
    ["Corrections écrites IA", credits?.writing_credits],
    ["Évaluations orales IA", credits?.speaking_credits],
  ] as const;
  const showEligible =
    eligible.some(([, amount]) => amount != null) && balance > 0;
  const purchaseOptions = creditPackProducts.flatMap((pack) => {
    const price = pack.prices.find(
      (item) => item.is_active && item.billing_interval === "one_time",
    );
    return pack.is_active && price ? [{ pack, price }] : [];
  });

  const activities = [
    ...(usage?.grants ?? []).map((grant) => ({
      id: `grant-${grant.id}`,
      date: grant.created_at,
      grant: true,
      description: "Crédits reçus",
      source: creditSource(grant) ?? grant.source,
      amount: grant.initial_credits ?? grant.amount ?? 0,
    })),
    ...(usage?.consumptions ?? []).map((entry) => {
      const feature = entry.feature_key ?? entry.feature;
      return {
        id: `usage-${entry.id}`,
        date: entry.created_at,
        grant: false,
        description: feature ? featureName(feature) : "Crédits utilisés",
        source: creditSource(entry),
        amount: -(entry.credits_consumed ?? entry.amount ?? 0),
      };
    }),
  ].sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime());
  const currentPage = Math.min(
    page,
    Math.max(1, Math.ceil(activities.length / pageSize)),
  );

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle as="h2" className="flex items-center gap-2">
            <Coins className="size-5 text-primary" aria-hidden="true" />
            Mes crédits
          </CardTitle>
          <CardDescription>
            Le portefeuille couvre les activités facturées à l’unité, comme une
            évaluation orale admissible. Les crédits admissibles qui expirent le
            plus tôt sont utilisés en premier.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="rounded-xl border bg-muted/25 p-4 sm:p-5">
            <p className="text-xs font-medium text-muted-foreground">
              Solde disponible
            </p>
            <p className="text-2xl font-extrabold tabular-nums">
              {creditsLabel(balance)}
            </p>
            {sourceBalances.size > 0 && (
              <dl className="mt-3 grid gap-2 border-t pt-3 text-sm sm:grid-cols-2">
                {Array.from(sourceBalances, ([source, amount]) => (
                  <div
                    key={source}
                    className="flex flex-wrap items-center gap-x-2"
                  >
                    <dt>{source}</dt>
                    <dd className="font-semibold tabular-nums">
                      {creditsLabel(amount)}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
          {showEligible && (
            <div className="space-y-2">
              <h3 className="text-sm font-semibold">
                Solde utilisable par activité
              </h3>
              <dl className="grid gap-2 text-sm sm:grid-cols-2">
                {eligible.map(
                  ([label, amount]) =>
                    amount != null && (
                      <div
                        key={label}
                        className="flex flex-wrap items-center justify-between gap-x-2 rounded-xl border p-3"
                      >
                        <dt>{label}</dt>
                        <dd className="font-semibold tabular-nums">
                          {creditsLabel(amount)}
                        </dd>
                      </div>
                    ),
                )}
              </dl>
              <p className="text-xs text-muted-foreground">
                Un même crédit peut être admissible pour plusieurs activités.
              </p>
            </div>
          )}
          {activeGrants.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Aucun crédit en cours de validité. Vos quotas inclus figurent
              ci-dessus.
            </p>
          ) : (
            <section
              className="space-y-2"
              aria-labelledby="credit-grants-heading"
            >
              <h3 id="credit-grants-heading" className="text-sm font-semibold">
                Origine, usages et expiration
              </h3>
              <ul className="divide-y overflow-hidden rounded-xl border">
                {activeGrants.map((grant) => (
                  <li
                    key={grant.id}
                    className="flex flex-wrap justify-between gap-2 p-3 text-sm"
                  >
                    <div className="min-w-0 space-y-1">
                      <p className="font-semibold">
                        {creditSource(grant) ?? "Crédits accordés"}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {grant.allowed_features == null
                          ? "Activités payables en crédits"
                          : grant.allowed_features.length
                            ? grant.allowed_features
                                .map(featureName)
                                .join(" · ")
                            : "Aucune activité admissible"}
                        {" · "}
                        {grant.expires_at
                          ? `Expire le ${formatBillingDate(grant.expires_at)}`
                          : "Sans expiration"}
                      </p>
                    </div>
                    <Badge variant="secondary" className="self-start">
                      {grant.remaining_credits ?? grant.amount ?? 0} sur{" "}
                      {grant.initial_credits ?? grant.amount ?? "—"} restants
                    </Badge>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </CardContent>
        <CardFooter className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            className="min-h-11"
            onClick={onViewReferrals}
          >
            Voir les crédits de parrainage
          </Button>
        </CardFooter>
      </Card>
      {purchaseOptions.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle as="h2">Recharger mes crédits</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {purchaseOptions.map(({ pack, price }) => (
              <Button
                key={pack.id}
                variant="outline"
                className="min-h-11 h-auto whitespace-normal py-2.5 text-left"
                onClick={() => onBuyCredits(price.id)}
              >
                {pack.name} (
                {formatPriceCents(price.amount_cents, price.currency)})
              </Button>
            ))}
          </CardContent>
        </Card>
      )}
      <Card>
        <CardHeader>
          <CardTitle as="h2">Activité récente des crédits</CardTitle>
          <CardDescription>
            Crédits reçus et débits par activité.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {usagePending ? (
            <Skeleton
              className="h-16"
              aria-label="Chargement de l’activité des crédits"
            />
          ) : usageUnavailable ? (
            <Alert variant="destructive">
              <AlertTitle>Historique indisponible</AlertTitle>
              <AlertDescription>
                <Button
                  variant="outline"
                  className="mt-2 min-h-11"
                  onClick={onRetryUsage}
                >
                  Réessayer
                </Button>
              </AlertDescription>
            </Alert>
          ) : activities.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Aucune transaction de crédit enregistrée.
            </p>
          ) : (
            <div className="space-y-3">
              <ul className="divide-y rounded-xl border">
                {activities
                  .slice((currentPage - 1) * pageSize, currentPage * pageSize)
                  .map((activity) => {
                    const Icon = activity.grant ? ArrowDownLeft : ArrowUpRight;
                    return (
                      <li
                        key={activity.id}
                        className="flex items-start justify-between gap-3 p-3 text-sm"
                      >
                        <div className="flex min-w-0 gap-2">
                          <Icon
                            className="mt-0.5 size-4 shrink-0"
                            aria-hidden="true"
                          />
                          <div className="min-w-0">
                            <p className="font-semibold">
                              {activity.description}
                            </p>
                            <p className="text-xs text-muted-foreground">
                              {activity.source && `${activity.source} · `}
                              {formatBillingDate(activity.date)}
                            </p>
                          </div>
                        </div>
                        <span
                          className={
                            activity.grant
                              ? "font-semibold text-success"
                              : "font-semibold"
                          }
                        >
                          {activity.grant && "+"}
                          {creditsLabel(activity.amount)}
                        </span>
                      </li>
                    );
                  })}
              </ul>
              <Pager
                page={currentPage}
                total={activities.length}
                size={pageSize}
                onPage={setPage}
              />
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}

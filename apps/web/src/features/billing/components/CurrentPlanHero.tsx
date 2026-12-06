import { CalendarDays, CreditCard } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { formatPriceCents } from "../formatPrice";
import type { ProductPrice, Subscription } from "../types";

export function formatBillingDate(isoString?: string | null): string {
  const date = isoString ? new Date(isoString) : null;
  return date && Number.isFinite(date.getTime())
    ? new Intl.DateTimeFormat("fr-CA", { dateStyle: "long" }).format(date)
    : "—";
}

export function hasPaidSubscription(subscription: Subscription | undefined) {
  return Boolean(
    subscription &&
    subscription.plan_tier !== "free" &&
    (subscription.status === "active" ||
      subscription.status === "trialing" ||
      subscription.status === "past_due" ||
      subscription.status === "paused" ||
      subscription.status === "incomplete"),
  );
}

const statuses = {
  active: { label: "Actif", variant: "success" },
  trialing: { label: "En essai", variant: "info" },
  past_due: { label: "Paiement en retard", variant: "warning" },
  paused: { label: "En pause", variant: "secondary" },
  incomplete: { label: "Paiement à finaliser", variant: "warning" },
} as const;

export function CurrentPlanHero({
  subscription,
  currentPrice,
  onCancel,
  onResume,
  onManagePayment,
  onCompare,
  isResuming,
}: {
  subscription: Subscription;
  currentPrice?: ProductPrice;
  onCancel: () => void;
  onResume: () => void;
  onManagePayment: () => void;
  onCompare: () => void;
  isResuming: boolean;
}) {
  const paid = hasPaidSubscription(subscription);
  const status = statuses[subscription.status as keyof typeof statuses];
  const canChangeRenewal = paid && subscription.status === "active";
  const cancelling = paid && subscription.cancel_at_period_end;
  const plan = paid
    ? (subscription.product_name ?? "Abonnement Prep Your TEF")
    : "Gratuit";
  return (
    <Card className="overflow-hidden rounded-3xl border-border bg-card">
      <CardHeader className="gap-3 bg-accent/35 sm:p-8">
        <div className="flex flex-wrap items-center gap-3">
          <span className="icon-box icon-box-lg icon-box-accent">
            <CreditCard className="size-5" aria-hidden="true" />
          </span>
          <CardDescription className="font-semibold">
            Votre formule actuelle
          </CardDescription>
          {paid && status && (
            <Badge variant={cancelling ? "warning" : status.variant}>
              {cancelling ? "Résiliation programmée" : status.label}
            </Badge>
          )}
        </div>
        <CardTitle as="h2" className="text-h2 sm:text-h2">
          {plan}
        </CardTitle>
        {paid ? (
          <CardDescription>
            {cancelling
              ? "Votre accès reste actif jusqu’à la fin de la période en cours."
              : "Consultez votre échéance et gérez le renouvellement de votre formule."}
          </CardDescription>
        ) : (
          <CardDescription>
            Votre compte est sur la formule gratuite.
          </CardDescription>
        )}
      </CardHeader>
      {paid && (
        <CardContent className="pt-5 sm:px-8 sm:pt-6">
          <dl className="flex flex-wrap gap-5 text-sm">
            <div className="flex items-start gap-2">
              <CalendarDays
                className="mt-0.5 size-4 text-primary"
                aria-hidden="true"
              />
              <div>
                <dt className="text-muted-foreground">
                  {cancelling
                    ? "Fin de l’accès"
                    : subscription.status === "active"
                      ? "Prochain renouvellement"
                      : "Fin de la période en cours"}
                </dt>
                <dd className="font-semibold">
                  {formatBillingDate(subscription.current_period_end)}
                </dd>
              </div>
            </div>
            {currentPrice && currentPrice.billing_interval !== "one_time" && (
              <div className="flex items-start gap-2">
                <CreditCard
                  className="mt-0.5 size-4 text-primary"
                  aria-hidden="true"
                />
                <div>
                  <dt className="text-muted-foreground">Tarif de la formule</dt>
                  <dd className="font-semibold tabular-nums">
                    {formatPriceCents(
                      currentPrice.amount_cents,
                      currentPrice.currency,
                    )}{" "}
                    /{" "}
                    {currentPrice.billing_interval === "annual" ? "an" : "mois"}
                  </dd>
                </div>
              </div>
            )}
          </dl>
        </CardContent>
      )}
      <CardFooter className="flex-wrap gap-2 pt-4 sm:px-8 sm:pb-7">
        {canChangeRenewal && cancelling && (
          <Button
            className="min-h-11 whitespace-normal"
            disabled={isResuming}
            onClick={onResume}
          >
            {isResuming ? "Reprise en cours…" : "Reprendre l’abonnement"}
          </Button>
        )}
        {paid && subscription.payment_method_management_available && (
          <Button
            variant="outline"
            className="min-h-11 whitespace-normal"
            onClick={onManagePayment}
          >
            Gérer le moyen de paiement
          </Button>
        )}
        <Button
          variant={paid ? "outline" : "default"}
          className="min-h-11"
          onClick={onCompare}
        >
          Comparer les formules
        </Button>
        {canChangeRenewal && !cancelling && (
          <Button
            variant="ghost"
            className="min-h-11 text-destructive"
            onClick={onCancel}
          >
            Résilier l’abonnement
          </Button>
        )}
      </CardFooter>
    </Card>
  );
}

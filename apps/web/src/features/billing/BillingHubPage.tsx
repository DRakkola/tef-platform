import { useEffect, useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  CircleAlert,
  Coins,
  CreditCard,
  Gift,
  WalletCards,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { PageShell } from "@/components/layout/PageShell";
import { PageHeader } from "@/components/common/PageHeader";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LearningAccessPanel } from "@/features/learning/AccessPanel";
import { ReferralPanel } from "@/features/learning/ReferralPage";
import { useLearningPackages } from "@/features/learning/useLearningPackages";
import { telemetry } from "@/features/analytics/telemetry";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import { getCheckoutSessionStatus, openPaymentMethodSession } from "./api";
import { CurrentPlanHero } from "./components/CurrentPlanHero";
import { PlanCatalogSection } from "./components/PlanCatalogSection";
import { CreditBalanceSection } from "./components/CreditBalanceSection";
import { UrgencyPackCard } from "./components/UrgencyPackCard";
import { PaymentHistorySection } from "./components/PaymentHistorySection";
import { InvoicesSection } from "./components/InvoicesSection";
import { CancelSubscriptionDialog } from "./components/CancelSubscriptionDialog";
import {
  CheckoutReturnBanner,
  type CheckoutReturnStatus,
} from "./components/CheckoutReturnBanner";
import { BillingSupportBlock } from "./components/BillingSupportBlock";
import { useBillingData } from "./hooks/useBillingData";

const sections = [
  { id: "subscription", label: "Abonnement", icon: WalletCards },
  { id: "credits", label: "Crédits", icon: Coins },
  { id: "payments", label: "Paiements", icon: CreditCard },
  { id: "referrals", label: "Parrainage", icon: Gift },
] as const;

const panelClass = "space-y-5";

function BillingResult({
  query,
  label,
  children,
}: {
  query: { isPending: boolean; isError: boolean; refetch: () => unknown };
  label: string;
  children?: ReactNode;
}) {
  if (query.isPending)
    return (
      <Skeleton
        className="h-40 rounded-xl"
        aria-label={`Chargement · ${label}`}
      />
    );
  if (!query.isError) return children ?? null;
  return (
    <Alert variant="destructive">
      <CircleAlert aria-hidden="true" />
      <AlertTitle>Chargement indisponible</AlertTitle>
      <AlertDescription>
        <p>{label}</p>
        <Button
          variant="outline"
          className="mt-3 min-h-11"
          onClick={() => void query.refetch()}
        >
          Réessayer
        </Button>
      </AlertDescription>
    </Alert>
  );
}

export function BillingHubPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const sessionId = params.get("session_id");
  const returnStatusParam = params.get("status");
  const section =
    sections.find(({ id }) => id === params.get("section"))?.id ??
    "subscription";
  const [returnStatus, setReturnStatus] = useState<{
    sessionId: string;
    status: CheckoutReturnStatus;
  } | null>(null);
  const [cancelOpen, setCancelOpen] = useState(false);
  const data = useBillingData(section);
  const packages = useLearningPackages(section === "subscription");
  const { subscription, cancelMutation, resumeMutation, invalidateAll } = data;
  const plan = subscription.data;
  const paymentMethod = useMutation({
    mutationFn: openPaymentMethodSession,
    onSuccess: (url) => window.location.assign(url),
  });

  useEffect(() => {
    if (!plan) return;
    telemetry.track("billing_viewed", {
      hasSubscription: plan.plan_tier !== "free" && plan.status === "active",
      planTier: plan.plan_tier,
    });
  }, [plan]);

  useEffect(() => {
    if (!sessionId || returnStatusParam === "cancelled") return;
    telemetry.track("checkout_returned", {
      sessionId,
      status: returnStatusParam,
    });
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempts = 0;

    async function checkStatus() {
      if (!sessionId) return;
      attempts += 1;
      try {
        const result = await getCheckoutSessionStatus(sessionId);
        if (disposed) return;
        if (result.paid) {
          setReturnStatus({ sessionId, status: "success" });
          invalidateAll();
          telemetry.track("payment_confirmed", {
            sessionId,
            orderId: result.order_id,
          });
        } else if (
          result.status === "failed" ||
          result.status === "cancelled"
        ) {
          setReturnStatus({ sessionId, status: "failed" });
        } else if (attempts < 10) {
          timer = setTimeout(() => void checkStatus(), 2000);
        }
      } catch {
        if (!disposed) setReturnStatus({ sessionId, status: "failed" });
      }
    }

    void checkStatus();
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [sessionId, returnStatusParam, invalidateAll]);

  const changeSection = (value: string) => {
    const next = new URLSearchParams(params);
    if (value === "subscription") next.delete("section");
    else next.set("section", value);
    setParams(next);
  };

  const dismissCheckout = () => {
    const next = new URLSearchParams(params);
    next.delete("session_id");
    next.delete("status");
    setParams(next, { replace: true });
    setReturnStatus(null);
  };

  const choosePrice = (priceId: string) => {
    telemetry.track("plan_selected", { priceId });
    navigate(`/checkout?price_id=${encodeURIComponent(priceId)}`);
  };

  const bannerStatus =
    returnStatusParam === "cancelled"
      ? "cancelled"
      : sessionId
        ? returnStatus?.sessionId === sessionId
          ? returnStatus.status
          : "pending"
        : null;

  return (
    <AppShell headerTitle="Facturation">
      <PageShell className="space-y-5">
        <PageHeader
          title="Abonnement et facturation"
          description="Gérez votre formule, vos crédits, vos paiements et vos invitations."
          className="mb-0"
        />
        <CheckoutReturnBanner
          status={bannerStatus}
          onDismiss={dismissCheckout}
        />
        <Tabs
          value={section}
          onValueChange={changeSection}
          activationMode="manual"
        >
          <TabsList
            aria-label="Sections de facturation"
            className="grid h-auto w-full grid-cols-2 gap-1 rounded-xl lg:grid-cols-4 lg:rounded-full"
          >
            {sections.map(({ id, label, icon: Icon }) => (
              <TabsTrigger
                key={id}
                value={id}
                className="min-h-11 gap-2 px-2 font-semibold"
              >
                <Icon className="size-4 shrink-0" aria-hidden="true" />
                {label}
              </TabsTrigger>
            ))}
          </TabsList>
          <TabsContent value="subscription" className={panelClass}>
            <BillingResult
              query={subscription}
              label="Votre abonnement n’a pas pu être chargé."
            >
              {plan && (
                <CurrentPlanHero
                  subscription={plan}
                  currentPrice={plan.price ?? undefined}
                  onCancel={() => {
                    cancelMutation.reset();
                    setCancelOpen(true);
                  }}
                  onResume={() =>
                    resumeMutation.mutate(undefined, {
                      onSuccess: () => telemetry.track("subscription_resumed"),
                    })
                  }
                  onManagePayment={() => changeSection("payments")}
                  onCompare={() =>
                    document.getElementById("plans-catalog-section")?.focus()
                  }
                  isResuming={resumeMutation.isPending}
                />
              )}
            </BillingResult>
            {resumeMutation.isError && (
              <Alert variant="destructive">
                <CircleAlert aria-hidden="true" />
                <AlertTitle>Renouvellement indisponible</AlertTitle>
                <AlertDescription>
                  {resumeMutation.error.message}
                </AlertDescription>
              </Alert>
            )}
            <section
              id="plans-catalog-section"
              tabIndex={-1}
              aria-label="Formules disponibles"
            >
              <BillingResult
                query={packages}
                label="Les formules n’ont pas pu être chargées."
              >
                <PlanCatalogSection
                  offers={packages.data?.plans ?? []}
                  currentSubscription={plan}
                  onSelectPrice={choosePrice}
                />
              </BillingResult>
            </section>
          </TabsContent>
          <TabsContent value="credits" className={panelClass}>
            <LearningAccessPanel />
            <UrgencyPackCard />
            <BillingResult
              query={data.credits}
              label="Votre solde de crédits n’a pas pu être chargé."
            >
              <CreditBalanceSection
                credits={data.credits.data}
                usage={data.usage.data}
                usagePending={data.usage.isPending}
                usageUnavailable={data.usage.isError}
                onRetryUsage={() => void data.usage.refetch()}
                creditPackProducts={data.products.data?.filter(
                  (product) => product.product_type === "credit_pack",
                )}
                onBuyCredits={choosePrice}
                onViewReferrals={() => changeSection("referrals")}
              />
            </BillingResult>
            {data.products.isError && (
              <BillingResult
                query={data.products}
                label="Les recharges n’ont pas pu être chargées."
              />
            )}
          </TabsContent>
          <TabsContent value="payments" className={panelClass}>
            <BillingResult
              query={subscription}
              label="Les options de paiement n’ont pas pu être chargées."
            >
              <Card>
                <CardHeader>
                  <CardTitle as="h2">Moyen de paiement</CardTitle>
                  <CardDescription>
                    {plan?.payment_method_management_available
                      ? "Mettez à jour votre moyen de paiement dans le portail de Stripe."
                      : "Aucun moyen de paiement récurrent à gérer depuis cet espace."}
                  </CardDescription>
                </CardHeader>
                {plan?.payment_method_management_available && (
                  <CardContent className="space-y-3">
                    <Button
                      className="min-h-11 whitespace-normal"
                      disabled={paymentMethod.isPending}
                      onClick={() => paymentMethod.mutate()}
                    >
                      {paymentMethod.isPending
                        ? "Ouverture de Stripe…"
                        : "Ouvrir le portail Stripe"}
                    </Button>
                    {paymentMethod.isError && (
                      <Alert variant="destructive">
                        <CircleAlert aria-hidden="true" />
                        <AlertTitle>Portail indisponible</AlertTitle>
                        <AlertDescription>
                          {paymentMethod.error.message}
                        </AlertDescription>
                      </Alert>
                    )}
                  </CardContent>
                )}
              </Card>
            </BillingResult>
            <BillingResult
              query={data.invoices}
              label="Vos factures n’ont pas pu être chargées."
            >
              <InvoicesSection invoices={data.invoices.data ?? []} />
            </BillingResult>
            <BillingResult
              query={data.orders}
              label="Vos paiements n’ont pas pu être chargés."
            >
              <PaymentHistorySection orders={data.orders.data ?? []} />
            </BillingResult>
          </TabsContent>
          <TabsContent value="referrals">
            <ReferralPanel />
          </TabsContent>
        </Tabs>
        <BillingSupportBlock />
        <div className="flex justify-end">
          <MicroFeedbackWidget inline />
        </div>
        <CancelSubscriptionDialog
          open={cancelOpen}
          onOpenChange={(open) => {
            if (!cancelMutation.isPending) setCancelOpen(open);
          }}
          subscription={plan}
          onConfirmCancel={async () => {
            await cancelMutation.mutateAsync().then(
              () => {
                setCancelOpen(false);
                telemetry.track("subscription_cancelled");
              },
              () => undefined,
            );
          }}
          isPending={cancelMutation.isPending}
          error={cancelMutation.error?.message}
        />
      </PageShell>
    </AppShell>
  );
}

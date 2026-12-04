import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { z } from "zod";
import { useAuth } from "@/features/auth";
import { getSubscription } from "@/features/billing/api";
import { BILLING_SUBSCRIPTION_KEY } from "@/features/billing/hooks/useBillingData";
import { authPath } from "@/features/auth/authNavigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { request } from "./api";
import { Failure, Pending } from "./Shared";

const packagesSchema = z.object({
  plans: z.array(
    z.object({
      sku: z.string(),
      name: z.string(),
      eur_cents: z.number(),
      tnd_monthly: z.number(),
      checkout_price_id: z.string().nullable(),
    }),
  ),
  benefits_available: z.boolean(),
});

const plans = [
  {
    sku: "free",
    name: "Gratuit",
    description: "Évaluez votre niveau avant de commencer.",
    action: "Commencer gratuitement",
    features: [
      "15 exercices ciblés en lecture, écoute et lexique",
      "1 test blanc CE + CO avec résultat immédiat",
      "1 correction écrite IA en Section A, avec note estimée",
      "3 minutes de pratique orale avec l’IA",
    ],
  },
  {
    sku: "tef-essentiel",
    name: "Essentiel",
    description: "Pour commencer en douceur, à plus de 3 mois de l’examen.",
    action: "Choisir l’offre Essentiel",
    features: [
      "Accès illimité aux exercices par compétence",
      "3 tests blancs par mois en conditions d’examen",
      "5 corrections écrites IA par mois, Sections A et B",
      "30 minutes de pratique orale avec l’IA par mois",
      "Corrections détaillées et explications des erreurs",
    ],
  },
  {
    sku: "tef-intensif",
    name: "Intensif",
    description:
      "Pour préparer votre TEF avec un plan intensif sur 4 à 8 semaines.",
    action: "Réussir mon TEF maintenant",
    featured: true,
    features: [
      "Accès illimité aux exercices par compétence",
      "10 tests blancs par mois",
      "20 corrections écrites IA par mois avec reformulations suggérées",
      "90 minutes de pratique orale avec l’IA par mois",
      "Suivi de progression et plan de révision personnalisé",
    ],
  },
  {
    sku: "tef-vip-examen",
    name: "VIP Examen",
    description: "Pour vous entraîner chaque jour à l’approche de l’examen.",
    action: "Passer en mode VIP",
    features: [
      "Accès illimité aux exercices et aux tests blancs",
      "45 corrections écrites IA par mois",
      "200 minutes de pratique orale avec l’IA par mois",
      "Simulateur de niveau NCLC et CECRL estimé",
      "Demandes d’assistance traitées en priorité",
    ],
  },
];

const euros = new Intl.NumberFormat("fr-FR", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});

function PricingCards() {
  const { isAuthenticated } = useAuth();
  const catalog = useQuery({
    queryKey: ["learning", "packages"],
    queryFn: () => request(packagesSchema, "/learning/packages"),
  });

  const subscription = useQuery({
    queryKey: BILLING_SUBSCRIPTION_KEY,
    queryFn: getSubscription,
    enabled: isAuthenticated,
    retry: false,
  });
  const currentPlan = subscription.data?.product_name;
  const hasPaidPlan =
    subscription.data && subscription.data.plan_tier !== "free";

  if (catalog.isPending) return <Pending />;
  if (catalog.isError) return <Failure retry={() => void catalog.refetch()} />;

  return (
    <>
      <section
        className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
        aria-label="Comparer les formules"
      >
        {plans.map((plan) => {
          const free = plan.sku === "free";
          const offer = catalog.data.plans.find(
            (item) => item.sku === plan.sku,
          );
          const checkout = offer?.checkout_price_id
            ? `/checkout?price_id=${offer.checkout_price_id}`
            : null;
          const destination = free
            ? isAuthenticated
              ? "/diagnostic"
              : authPath("register", "/diagnostic")
            : checkout &&
              (isAuthenticated ? checkout : authPath("login", checkout));

          return (
            <Card
              key={plan.sku}
              className={`flex flex-col rounded-3xl ${plan.featured ? "border-primary/60 shadow-md" : ""}`}
            >
              <CardHeader>
                {plan.featured && (
                  <Badge className="mb-2 w-fit rounded-full">Recommandé</Badge>
                )}
                <CardTitle className="text-xl">{plan.name}</CardTitle>
                <CardDescription>{plan.description}</CardDescription>
              </CardHeader>
              <CardContent className="flex-1 space-y-5">
                <div>
                  <span className="text-3xl font-extrabold tracking-tight tabular-nums">
                    {euros.format((offer?.eur_cents ?? 0) / 100)}
                  </span>
                  <span className="ml-1 text-sm text-muted-foreground">
                    {free ? "pour toujours" : "/ mois"}
                  </span>
                  {offer && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {offer.tnd_monthly} DT / mois · paiement à venir
                    </p>
                  )}
                </div>
                <ul className="space-y-2.5 text-sm leading-relaxed">
                  {plan.features.map((feature) => (
                    <li key={feature} className="flex gap-2.5">
                      <Check
                        className="mt-0.5 size-4 shrink-0 text-primary"
                        aria-hidden
                      />
                      <span>{feature}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
              <CardFooter className="flex flex-col gap-2">
                {hasPaidPlan && !free ? (
                  <>
                    <Button
                      asChild
                      variant="outline"
                      className="min-h-11 w-full rounded-full"
                    >
                      <Link to="/billing/subscription">
                        {currentPlan === plan.name
                          ? "Votre formule"
                          : "Gérer mon abonnement"}
                      </Link>
                    </Button>
                    {currentPlan === plan.name &&
                      plan.sku === "tef-vip-examen" && (
                        <>
                          <Button
                            asChild
                            variant="link"
                            className="min-h-11 w-full"
                          >
                            <Link to="/pricing/score-simulator">
                              Simuler mon niveau
                            </Link>
                          </Button>
                          <Button
                            asChild
                            variant="link"
                            className="min-h-11 w-full"
                          >
                            <Link to="/help?action=contact">
                              Contacter l’assistance
                            </Link>
                          </Button>
                        </>
                      )}
                  </>
                ) : destination ? (
                  <Button
                    asChild
                    variant={plan.featured ? "default" : "outline"}
                    className="min-h-11 h-auto w-full whitespace-normal rounded-full py-2.5 text-center"
                  >
                    <Link to={destination}>{plan.action}</Link>
                  </Button>
                ) : (
                  <Button
                    disabled
                    variant="outline"
                    className="min-h-11 w-full rounded-full"
                  >
                    Disponible prochainement
                  </Button>
                )}
              </CardFooter>
            </Card>
          );
        })}
      </section>
      <p className="text-sm text-muted-foreground">
        {catalog.data.benefits_available
          ? "Les minutes d’oral couvrent les conversations d’entraînement avec l’IA. Les tests blancs ont leur propre quota."
          : "Ces nouvelles formules sont en préparation. L’accès gratuit actuel est disponible dès maintenant."}
      </p>
    </>
  );
}

export function PricingDialog() {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="ghost" className="min-h-11 rounded-full">
          Les formules
        </Button>
      </DialogTrigger>
      <DialogContent className="flex max-h-[calc(100dvh-1rem)] flex-col gap-0 overflow-hidden p-0 sm:max-w-[min(96vw,80rem)]">
        <DialogHeader className="shrink-0 px-4 py-4 pr-12 sm:px-7 sm:pr-12">
          <DialogTitle className="text-2xl font-extrabold tracking-tight">
            Les formules TEF
          </DialogTitle>
          <DialogDescription>
            Choisissez le rythme qui convient à votre préparation.
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 space-y-5 overflow-y-auto px-4 pb-4 sm:px-7 sm:pb-7">
          <PricingCards />
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function LearningPricingPage() {
  return (
    <main className="mx-auto max-w-7xl space-y-6 px-4 py-10 sm:px-6 lg:px-8 lg:py-16">
      <header className="max-w-2xl space-y-3">
        <h1 className="text-4xl font-extrabold tracking-tight sm:text-5xl">
          Les formules TEF
        </h1>
        <p className="text-muted-foreground">
          Choisissez le rythme qui convient à votre préparation.
        </p>
      </header>
      <PricingCards />
    </main>
  );
}

import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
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
  Table,
  TableHeader,
  TableHead,
  TableRow,
  TableBody,
  TableCell,
} from "@/components/ui/table";
import { request } from "./api";
import { Frame, Pending, Failure } from "./Shared";
const packagesSchema = z.object({
  starter_daily_questions: z.number(),
  starter_monthly_simulations: z.number(),
  prep_ai_credits: z.number(),
  writing_credit_cost: z.number(),
  speaking_credit_cost: z.number(),
  paid_packages_available: z.boolean(),
  referrals_available: z.boolean(),
});
const productsSchema = z.array(
  z.object({
    id: z.string(),
    sku: z.string(),
    name: z.string(),
    description: z.string().nullable(),
    product_type: z.string(),
    is_active: z.boolean(),
    prices: z.array(
      z.object({
        id: z.string(),
        currency: z.string(),
        amount_cents: z.number(),
        billing_interval: z.string(),
        is_active: z.boolean(),
      }),
    ),
  }),
);
export function LearningPricingPage() {
  const packages = useQuery({
    queryKey: ["learning", "packages"],
    queryFn: () => request(packagesSchema, "/learning/packages"),
    retry: false,
  });
  const catalog = useQuery({
    queryKey: ["billing-products"],
    queryFn: () => request(productsSchema, "/billing/products"),
    retry: false,
  });
  const product = catalog.data?.find(
    (item) =>
      ["prep", "tef-prep", "prep_monthly", "prep-monthly"].includes(item.sku) &&
      item.is_active,
  );
  const price = product?.prices.find(
    (item) => item.is_active && item.billing_interval === "monthly",
  );
  const offer = packages.data;
  return (
    <Frame
      title="Votre accès à l’apprentissage"
      description="Une routine gratuite utile, puis davantage de pratique et de retours selon votre objectif."
    >
      {packages.isPending ? (
        <Pending />
      ) : packages.isError || !offer ? (
        <Failure retry={() => void packages.refetch()} />
      ) : (
        <>
          <section className="grid gap-5 md:grid-cols-2" aria-label="Formules">
            <Card>
              <CardHeader>
                <CardTitle>Starter</CardTitle>
                <CardDescription>Votre routine gratuite</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <p>
                  {offer.starter_daily_questions} questions de lecture ou
                  d’écoute par jour
                </p>
                <p>{offer.starter_monthly_simulations} simulation par mois</p>
                <p>
                  Diagnostic, résultats sauvegardés, corrections et progression
                  inclus
                </p>
                <p>
                  Un essai de correction écrite et un essai oral lorsque les
                  services sont disponibles
                </p>
              </CardContent>
              <CardFooter>
                <Button asChild variant="outline" className="min-h-11">
                  <Link to="/dashboard">Retrouver mon plan</Link>
                </Button>
              </CardFooter>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Prep</CardTitle>
                <CardDescription>
                  {offer.paid_packages_available && price
                    ? `${new Intl.NumberFormat("fr-FR", { style: "currency", currency: price.currency }).format(price.amount_cents / 100)} par mois`
                    : "Offre en préparation — tarif à configurer"}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <p>Pratique publiée de lecture et d’écoute illimitée</p>
                <p>
                  Simulations publiées illimitées, dans les limites propres à
                  chaque épreuve
                </p>
                <p>
                  {offer.prep_ai_credits} crédits de correction automatique par
                  période de facturation
                </p>
                <p>
                  Écriture : {offer.writing_credit_cost} crédit · Oral :{" "}
                  {offer.speaking_credit_cost} crédits
                </p>
                <p className="text-sm text-muted-foreground">
                  Les crédits inclus expirent en fin de période. Les séances
                  avec enseignant sont achetées séparément.
                </p>
              </CardContent>
              <CardFooter>
                {offer.paid_packages_available && price ? (
                  <Button asChild className="min-h-11">
                    <Link to={`/checkout?price_id=${price.id}`}>
                      Choisir Prep
                    </Link>
                  </Button>
                ) : (
                  <Button disabled className="min-h-11">
                    Disponible prochainement
                  </Button>
                )}
              </CardFooter>
            </Card>
          </section>
          <Card>
            <CardHeader>
              <CardTitle>Compléments facultatifs</CardTitle>
              <CardDescription>
                Un coût explicite, confirmé avant de dépenser vos crédits.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Service</TableHead>
                    <TableHead>Accès</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow>
                    <TableCell>Correction automatique écrite</TableCell>
                    <TableCell>1 crédit</TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>Évaluation orale automatique</TableCell>
                    <TableCell>2 crédits</TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>Enseignant</TableCell>
                    <TableCell>Tarif affiché avant réservation</TableCell>
                  </TableRow>
                </TableBody>
              </Table>
              {offer.paid_packages_available &&
                catalog.data
                  ?.filter(
                    (item) =>
                      item.product_type === "credit_pack" && item.is_active,
                  )
                  .map((item) => (
                    <div key={item.id} className="space-y-2">
                      <p className="font-medium">{item.name}</p>
                      {item.prices
                        .filter((item) => item.is_active)
                        .map((price) => (
                          <Button
                            key={price.id}
                            asChild
                            variant="outline"
                            className="min-h-11"
                          >
                            <Link to={`/checkout?price_id=${price.id}`}>
                              {new Intl.NumberFormat("fr-FR", {
                                style: "currency",
                                currency: price.currency,
                              }).format(price.amount_cents / 100)}
                            </Link>
                          </Button>
                        ))}
                    </div>
                  ))}
            </CardContent>
            <CardFooter className="flex flex-wrap gap-3">
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/teachers">Trouver un enseignant</Link>
              </Button>
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/billing">Gérer mon accès et mes crédits</Link>
              </Button>
              {offer.referrals_available && (
                <Button asChild variant="outline" className="min-h-11">
                  <Link to="/referrals">Inviter des amis</Link>
                </Button>
              )}
            </CardFooter>
          </Card>
          <p className="text-sm text-muted-foreground">
            Vos résultats et corrections déjà obtenus restent accessibles après
            la fin d’un abonnement. Un traitement interrompu libère son
            allocation ou restaure ses crédits.
          </p>
        </>
      )}
    </Frame>
  );
}

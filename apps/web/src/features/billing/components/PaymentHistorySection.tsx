import { useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Pager } from "@/features/learning/Shared";
import { formatBillingDate } from "./CurrentPlanHero";
import { formatPriceCents } from "../formatPrice";
import type { Order, OrderStatus } from "../types";

const paymentStatus = {
  paid: { label: "Payé", variant: "success" },
  pending: { label: "En attente", variant: "warning" },
  failed: { label: "Échec", variant: "destructive" },
  refunded: { label: "Remboursé", variant: "secondary" },
  partially_refunded: { label: "Remboursement partiel", variant: "secondary" },
  cancelled: { label: "Annulé", variant: "secondary" },
} as const satisfies Record<OrderStatus, { label: string; variant: string }>;

const pageSize = 10;

export function PaymentHistorySection({ orders }: { orders: Order[] }) {
  const [page, setPage] = useState(1);
  const detailTrigger = useRef<HTMLButtonElement | null>(null);
  const [selected, setSelected] = useState<Order | null>(null);
  const currentPage = Math.min(
    page,
    Math.max(1, Math.ceil(orders.length / pageSize)),
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2">Historique des paiements</CardTitle>
        <CardDescription>
          Vos commandes, renouvellements et recharges.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {orders.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Aucun paiement enregistré.
          </p>
        ) : (
          <>
            <Table className="whitespace-normal">
              <TableHeader>
                <TableRow>
                  <TableHead>Commande</TableHead>
                  <TableHead className="text-right">Montant</TableHead>
                  <TableHead className="text-right">
                    <span className="sr-only">Détails</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {orders
                  .slice((currentPage - 1) * pageSize, currentPage * pageSize)
                  .map((order) => {
                    const status = paymentStatus[order.status];
                    return (
                      <TableRow key={order.id}>
                        <TableCell className="space-y-1 py-3 whitespace-normal">
                          <p className="font-semibold [overflow-wrap:anywhere]">
                            {order.order_number}
                          </p>
                          <p className="text-xs text-muted-foreground">
                            {formatBillingDate(
                              order.paid_at ?? order.created_at,
                            )}
                          </p>
                          <Badge
                            variant={status?.variant ?? "secondary"}
                            className="whitespace-normal"
                          >
                            {status?.label ?? "Statut indisponible"}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-right font-semibold tabular-nums">
                          {formatPriceCents(order.total_cents, order.currency)}
                        </TableCell>
                        <TableCell className="text-right">
                          <Button
                            variant="ghost"
                            className="min-h-11"
                            aria-label={`Détails de la commande ${order.order_number}`}
                            onClick={(event) => {
                              detailTrigger.current = event.currentTarget;
                              setSelected(order);
                            }}
                          >
                            Détails
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
              </TableBody>
            </Table>
            <Pager
              page={currentPage}
              total={orders.length}
              size={pageSize}
              onPage={setPage}
            />
          </>
        )}
      </CardContent>
      <Dialog
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
      >
        {selected && (
          <DialogContent
            className="max-h-[90dvh] max-w-lg overflow-y-auto"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              detailTrigger.current?.focus();
            }}
          >
            <DialogHeader>
              <DialogTitle>Commande {selected.order_number}</DialogTitle>
              <DialogDescription>
                {paymentStatus[selected.status]?.label} ·{" "}
                {formatBillingDate(selected.paid_at ?? selected.created_at)}
              </DialogDescription>
            </DialogHeader>
            <ul className="space-y-2 text-sm">
              {selected.items.map((item) => (
                <li key={item.id} className="flex justify-between gap-4">
                  <span>
                    {item.quantity} × {item.product_name ?? "Produit"}
                  </span>
                  <span className="shrink-0 tabular-nums">
                    {formatPriceCents(
                      item.total_price_cents,
                      selected.currency,
                    )}
                  </span>
                </li>
              ))}
            </ul>
            <Separator />
            <dl className="space-y-2 text-sm tabular-nums">
              <div className="flex justify-between gap-4">
                <dt>Sous-total</dt>
                <dd>
                  {formatPriceCents(selected.subtotal_cents, selected.currency)}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt>Taxes</dt>
                <dd>
                  {formatPriceCents(selected.tax_cents, selected.currency)}
                </dd>
              </div>
              <div className="flex justify-between gap-4 font-semibold">
                <dt>Total</dt>
                <dd>
                  {formatPriceCents(selected.total_cents, selected.currency)}
                </dd>
              </div>
              {selected.refunded_amount_cents > 0 && (
                <div className="flex justify-between gap-4">
                  <dt>Montant remboursé</dt>
                  <dd>
                    {formatPriceCents(
                      selected.refunded_amount_cents,
                      selected.currency,
                    )}
                  </dd>
                </div>
              )}
            </dl>
          </DialogContent>
        )}
      </Dialog>
    </Card>
  );
}

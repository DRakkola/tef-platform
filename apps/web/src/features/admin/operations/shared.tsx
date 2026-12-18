import { Info, CircleAlert, type LucideIcon } from "lucide-react";
import "./pilot.css";
import type { useAction } from "./data";
import { useId, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "@/components/ui/table";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";

export function Notice({
  children,
  error = false,
}: {
  children: ReactNode;
  error?: boolean;
}) {
  return (
    <Alert
      className="pilot-message"
      role={error ? "alert" : "note"}
      variant={error ? "destructive" : "default"}
    >
      {error ? <CircleAlert /> : <Info />}
      <AlertTitle className={error ? "" : "sr-only"}>
        {error ? "Action impossible" : "À savoir"}
      </AlertTitle>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  );
}
export function Feedback({ action }: { action: ReturnType<typeof useAction> }) {
  return (
    <div role="status">
      {action.error ? (
        <Notice error>{action.error.message}</Notice>
      ) : action.isSuccess ? (
        "Modification enregistrée."
      ) : action.isPending ? (
        "Enregistrement…"
      ) : null}
    </div>
  );
}
export function Panel({
  title,
  actions,
  hint,
  children,
}: {
  title: string;
  actions?: ReactNode;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Card className="pilot-panel min-w-0 shadow-none">
      <CardHeader>
        <div className="min-w-0">
          <CardTitle as="h2">{title}</CardTitle>
          {hint && <CardDescription>{hint}</CardDescription>}
        </div>
        {actions && <div className="pilot-actions">{actions}</div>}
      </CardHeader>
      <CardContent className="min-w-0 space-y-4">{children}</CardContent>
    </Card>
  );
}
export function Metrics({ values }: { values: [string, ReactNode][] }) {
  return (
    <dl className="pilot-metrics">
      {values.map(([term, value]) => (
        <div key={term} className="min-w-0">
          <dt className="text-sm text-muted-foreground">{term}</dt>
          <dd className="mt-1 break-words text-lg font-semibold tabular-nums">
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
export function Grid({
  head,
  rows,
  stack = false,
}: {
  head: string[];
  rows: ReactNode[][];
  stack?: boolean;
}) {
  return (
    <Table className={stack ? "pilot-records" : undefined}>
      <TableHeader>
        <TableRow>
          {head.map((h) => (
            <TableHead scope="col" key={h}>
              {h}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row, i) => (
          <TableRow key={i}>
            {row.map((cell, j) => (
              <TableCell className="tabular-nums" key={j}>
                {stack && (
                  <span aria-hidden="true" className="pilot-label hidden">
                    {head[j]}
                  </span>
                )}
                {cell ?? "—"}
              </TableCell>
            ))}
          </TableRow>
        ))}
        {!rows.length && (
          <TableRow>
            <TableCell
              colSpan={head.length}
              className="text-center text-muted-foreground py-6"
            >
              Aucun résultat pour cette sélection.
            </TableCell>
          </TableRow>
        )}
      </TableBody>
    </Table>
  );
}
export function Pager({
  page,
  set,
  more,
}: {
  page: number;
  set: (p: number) => void;
  more: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center justify-end gap-2 text-sm">
      <Button
        variant="outline"
        disabled={page === 1}
        onClick={() => set(page - 1)}
      >
        Précédent
      </Button>
      <span className="px-2 text-muted-foreground">Page {page}</span>
      <Button variant="outline" disabled={!more} onClick={() => set(page + 1)}>
        Suivant
      </Button>
    </div>
  );
}
export function Field({
  label,
  value,
  set,
  type = "text",
  min,
}: {
  label: string;
  value: string | number;
  set: (v: string) => void;
  type?: string;
  min?: number;
}) {
  const id = useId();
  return (
    <div className="min-w-0 space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        type={type}
        min={min}
        step={type === "number" ? "any" : undefined}
        value={value}
        onChange={(e) => set(e.target.value)}
      />
    </div>
  );
}
export function Choice({
  label,
  value,
  set,
  options,
}: {
  label: string;
  value: string;
  set: (v: string) => void;
  options: Record<string, string>;
}) {
  const id = useId();
  return (
    <div className="min-w-0 space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={set}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {Object.entries(options).map(([k, v]) => (
            <SelectItem key={k} value={k}>
              {v}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export function Stats({
  items,
}: {
  items: [string, ReactNode, LucideIcon, ReactNode][];
}) {
  return (
    <div className="pilot-stats">
      {items.map(([label, value, Icon, hint]) => (
        <Card key={label}>
          <CardHeader>
            <CardTitle as="h2">{label}</CardTitle>
            <Icon size={19} strokeWidth={1.65} aria-hidden />
          </CardHeader>
          <CardContent>
            <strong>{value}</strong>
            <span>{hint}</span>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
export function Lines({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="pilot-lines">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}
export function Pair({
  title,
  detail,
}: {
  title: ReactNode;
  detail: ReactNode;
}) {
  return (
    <div className="pilot-pair">
      {title}
      {detail != null && <small>{detail}</small>}
    </div>
  );
}

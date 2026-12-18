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
    <Alert variant={error ? "destructive" : "default"}>
      <AlertTitle>{error ? "Action impossible" : "À savoir"}</AlertTitle>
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
  hint,
  children,
}: {
  title: string;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Card className="min-w-0 shadow-none">
      <CardHeader>
        <CardTitle className="text-lg">{title}</CardTitle>
        {hint && <CardDescription>{hint}</CardDescription>}
      </CardHeader>
      <CardContent className="min-w-0 space-y-4">{children}</CardContent>
    </Card>
  );
}
export function Metrics({ values }: { values: [string, ReactNode][] }) {
  return (
    <dl className="grid divide-y rounded-2xl border bg-card sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4">
      {values.map(([term, value]) => (
        <div key={term} className="min-w-0 p-4 sm:border-e last:border-e-0">
          <dt className="text-sm text-muted-foreground">{term}</dt>
          <dd className="mt-1 break-words text-xl font-extrabold tabular-nums">
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
export function Grid({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {head.map((h) => (
            <TableHead key={h}>{h}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row, i) => (
          <TableRow key={i}>
            {row.map((cell, j) => (
              <TableCell className="tabular-nums" key={j}>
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
      {page}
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

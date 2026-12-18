import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { CalendarDays, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, Notice } from "./shared";
import { today } from "./data";
import { isoOffset, shortDate } from "./trends";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  DialogFooter,
} from "@/components/ui/dialog";
export type Period = {
  start: string;
  end: string;
  setDates: (a: string, b: string) => void;
};
function Filter({
  start,
  end,
  setDates,
  overview,
}: Period & { overview: boolean }) {
  const [open, show] = useState(false);
  const [from, a] = useState(start),
    [until, b] = useState(end);
  const valid =
    from >= "2000-01-01" &&
    until <= today() &&
    until >= from &&
    Date.parse(until) - Date.parse(from) <= 365 * 86400000;
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        a(start);
        b(end);
        show(v);
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">
          {overview ? (
            <>
              <SlidersHorizontal />
              Filtrer
            </>
          ) : (
            <>
              <CalendarDays />
              Période
            </>
          )}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Période du rapport</DialogTitle>
          <DialogDescription>
            Les données sont regroupées par jour UTC.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-wrap gap-2">
          {[7, 30, 90].map((n) => (
            <Button
              key={n}
              variant="outline"
              onClick={() => {
                a(isoOffset(today(), 1 - n));
                b(today());
              }}
            >
              {n} jours
            </Button>
          ))}
          <Button
            variant="outline"
            onClick={() => {
              a(today().slice(0, 8) + "01");
              b(today());
            }}
          >
            Ce mois
          </Button>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Du (UTC)" type="date" value={from} set={a} />
          <Field label="Au (UTC)" type="date" value={until} set={b} />
        </div>
        {!valid && (
          <Notice error>
            Choisissez entre 1 et 366 jours, jusqu’à aujourd’hui.
          </Notice>
        )}
        <DialogFooter>
          <Button
            onClick={() => {
              setDates(from, until);
              show(false);
            }}
            disabled={!valid}
          >
            Appliquer
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function ReportTools({
  start,
  end,
  setDates,
  children,
}: Period & { children?: ReactNode }) {
  return (
    <div className="admin-tools">
      <nav aria-label="Rapports" className="admin-tabs">
        {[
          ["Vue d’ensemble", "/admin"],
          ["Usage IA", "/admin/usage"],
          ["Dépenses", "/admin/expenses"],
          ["Prévisions", "/admin/forecast"],
        ].map(([name, path]) => (
          <NavLink end key={path} to={path}>
            {name}
          </NavLink>
        ))}
      </nav>
      <div className="flex gap-2 items-center">
        <span className="admin-dates">
          {shortDate(start)} – {shortDate(end)}
        </span>
        <Filter {...{ start, end, setDates }} overview={!!children} />
        {children}
      </div>
    </div>
  );
}

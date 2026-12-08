import { BookOpen, ChartNoAxesCombined, House } from "lucide-react";
import { NavLink } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { QuickPracticeAction } from "@/features/learning/QuickPracticeAction";

const links = [
  { to: "/dashboard", label: "Aujourd’hui", Icon: House },
  { to: "/practice", label: "Pratiquer", Icon: BookOpen },
  { to: "/practice/sessions/quick" },
  { to: "/progress", label: "Progression", Icon: ChartNoAxesCombined },
];

export function StudentBottomNav() {
  return (
    <nav aria-label="Navigation étudiante" className="student-bottom-nav fixed inset-x-0 bottom-0 z-40 grid grid-cols-4 items-center border-t border-border bg-card px-1 pt-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] md:hidden">
      {links.map(({ to, label, Icon }) => Icon ? (
        <Button asChild key={to} variant="ghost" className="h-12 min-w-0 flex-col gap-0.5 px-1 text-xs text-muted-foreground aria-[current=page]:bg-accent aria-[current=page]:text-primary-text">
          <NavLink to={to} end={to === "/dashboard"}>
            <Icon className="size-4" aria-hidden="true" />
            {label}
          </NavLink>
        </Button>
      ) : <div key={to}><QuickPracticeAction compact /></div>)}
    </nav>
  );
}

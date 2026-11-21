import { Check, Circle } from "lucide-react";
import { cn } from "@/lib/utils";

const steps = [
  {
    id: "diagnostic",
    title: "Votre diagnostic",
    description: "Un premier repère en lecture",
  },
  {
    id: "account",
    title: "Votre compte",
    description: "Pour retrouver vos résultats",
  },
  {
    id: "results",
    title: "Vos priorités",
    description: "Un exercice pour commencer",
  },
] as const;

export function PublicJourneySteps({
  current,
  className,
}: {
  current: "diagnostic" | "account" | "results";
  className?: string;
}) {
  const index = steps.findIndex((step) => step.id === current);
  return (
    <ol
      aria-label="Votre parcours"
      className={cn("grid gap-5 sm:grid-cols-3", className)}
    >
      {steps.map((step, i) => (
        <li
          key={step.id}
          aria-current={i === index ? "step" : undefined}
          className="flex items-start gap-3"
        >
          <span
            className={cn(
              "flex size-8 shrink-0 items-center justify-center rounded-full text-xs",
              i <= index
                ? "bg-foreground text-background"
                : "bg-muted text-muted-foreground",
            )}
            aria-hidden="true"
          >
            {i < index ? (
              <Check className="size-4" />
            ) : i === index ? (
              i + 1
            ) : (
              <Circle className="size-3" />
            )}
          </span>
          <span className="space-y-1">
            <span className="block text-sm font-medium">{step.title}</span>
            <span className="block text-xs leading-relaxed text-muted-foreground">
              {step.description}
            </span>
          </span>
        </li>
      ))}
    </ol>
  );
}

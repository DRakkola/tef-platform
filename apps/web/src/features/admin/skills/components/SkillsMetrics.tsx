import React from "react";
import { Brain, Languages, Layers, Network, Award } from "lucide-react";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { TaxonomyMetricsSummary } from "../types";

interface SkillsMetricsProps {
  metrics: TaxonomyMetricsSummary | null;
  isLoading: boolean;
}
export const SkillsMetrics: React.FC<SkillsMetricsProps> = ({
  metrics,
  isLoading,
}) => {
  if (isLoading || !metrics)
    return (
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {[0, 1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="h-20 rounded-xl" />
        ))}
      </div>
    );
  const stats = [
    {
      icon: Layers,
      value: metrics.total_skills,
      label: `${metrics.total_competencies} racines · ${metrics.total_subskills} sous-comp.`,
    },
    {
      icon: Brain,
      value: metrics.dimensions_breakdown?.reasoning || 0,
      label: "Raisonnement cognitif",
    },
    {
      icon: Languages,
      value: metrics.dimensions_breakdown?.language || 0,
      label: "Maîtrise linguistique",
    },
    {
      icon: Network,
      value: metrics.total_relations,
      label: "Prérequis & Dépendances",
    },
    {
      icon: Award,
      value: metrics.total_descriptors,
      label: "Descripteurs CECRL",
    },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
      {stats.map(({ icon: Icon, value, label }) => (
        <Card key={label} className="rounded-xl shadow-none">
          <CardHeader className="flex flex-row items-center gap-3 p-3">
            <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
              <Icon className="size-4" />
            </div>
            <div className="min-w-0">
              <CardTitle className="font-mono text-lg">{value}</CardTitle>
              <CardDescription className="truncate text-[11px]" title={label}>
                {label}
              </CardDescription>
            </div>
          </CardHeader>
        </Card>
      ))}
    </div>
  );
};

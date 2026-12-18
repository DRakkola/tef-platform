import { useState } from "react";
import { Button } from "@/components/ui/button";
import { usd } from "./data";

type Point = { label: string; description?: string; values: number[] };
export function CostChart({
  points,
  series,
}: {
  points: Point[];
  series: string[];
}) {
  const [index, select] = useState(0);
  const selected = Math.min(index, points.length - 1);
  const peak = Math.max(...points.flatMap((point) => point.values), 0);
  if (!points.length)
    return (
      <p className="text-muted-foreground text-sm">
        Aucune mesure pour cette sélection.
      </p>
    );
  const description = (point: Point) =>
    series.map((label, i) => label + " " + usd(point.values[i])).join(", ");
  return (
    <figure className="pilot-chart">
      <figcaption>
        <strong>
          {points[selected].description ?? points[selected].label}
        </strong>
        {series.map((label, i) => (
          <span key={label}>
            <i />
            {label} <b>{usd(points[selected].values[i])}</b>
          </span>
        ))}
      </figcaption>
      <div className="pilot-plot">
        {points.map((point, i) => (
          <Button
            variant="ghost"
            key={i}
            aria-label={
              (point.description ?? point.label) + ", " + description(point)
            }
            aria-pressed={i === selected}
            tabIndex={i === selected ? 0 : -1}
            onClick={() => select(i)}
            onFocus={() => select(i)}
            onKeyDown={(event) => {
              const step =
                event.key === "ArrowLeft"
                  ? -1
                  : event.key === "ArrowRight"
                    ? 1
                    : 0;
              if (step) {
                event.preventDefault();
                const next =
                  event.currentTarget.parentElement?.children[i + step];
                if (next instanceof HTMLElement) next.focus();
              }
            }}
          >
            <span>
              {point.values.map((value, j) => (
                <i
                  key={series[j]}
                  style={{ height: peak ? (100 * value) / peak + "%" : "0%" }}
                />
              ))}
            </span>
            <small>{point.label}</small>
          </Button>
        ))}
      </div>
    </figure>
  );
}

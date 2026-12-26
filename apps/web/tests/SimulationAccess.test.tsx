import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { SimulationCost, simulationQuoteSchema } from "@/features/learning/SimulationAccess";
import { simulationQuote } from "./fixtures/learningJourney";

afterEach(cleanup);

test("the existing assessment quote stays readable", () => {
  const quote = simulationQuoteSchema.parse(simulationQuote);
  render(<SimulationCost quote={quote} />);
  expect(screen.getByText("Compréhension")).toBeTruthy();
});

test("the oral hold shows included and pack seconds without a fixed debit", () => {
  const quote = simulationQuoteSchema.parse({
    ...simulationQuote,
    quote_expires_at: "2026-12-26T14:05:00Z",
    lines: [{ ...simulationQuote.lines[0], component: "speaking", source: "included",
      included_remaining: 600, pack_remaining: 500, reserved_units: 900,
      period_basis: "billing_period", unit: "seconds" }],
  });
  render(<SimulationCost quote={quote} />);
  expect(screen.getByText(/maximale de 900 s/)).toBeTruthy();
  expect(screen.getByText(/600 s incluses par période d’abonnement \+ 300 s du pack/)).toBeTruthy();
  expect(screen.getByText(/temps inutilisé/)).toBeTruthy();
  expect(screen.getByText(/Devis valable/)).toBeTruthy();
  expect(screen.queryByText(/1 unité/)).toBeNull();
});

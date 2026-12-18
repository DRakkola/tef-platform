import { describe, expect, it } from "vitest";
import { project } from "@/features/admin/operations/projection";
const example = {
  students: 25,
  essential: 60,
  intensive: 32,
  free: 0,
  acquisition: 0,
  churn: 0,
  conversion: 0,
  up: 0,
  down: 0,
  minutes: 100,
  corrections: 100,
  oral: 0.02,
  writing: 0.05,
  prices: 100,
  fx: 1,
  admin: 3,
  fixed: 10,
  variable: 0,
  growth: 0,
  tier: 0,
  tierCost: 0,
};
describe("monthly cost scenarios", () => {
  it("uses 15, 8 and 2 complete allowances and adds shared costs once", () => {
    const months = project(example);
    expect(months).toHaveLength(12);
    expect(months[0].minutes).toBeCloseTo(1570);
    expect(months[0].direct).toBeCloseTo(1570 * 0.02 + 325 * 0.05);
    expect(months[0].revenue).toBeCloseTo(735);
    expect(months[0].costs).toBeCloseTo(months[0].direct + 13);
  });
  it("charges free usage once and honours upgrades", () => {
    const months = project({
      ...example,
      free: 100,
      conversion: 50,
      acquisition: 2,
    });
    expect(months[0].minutes).toBe(75);
    expect(months[1].students).toBeCloseTo(27);
    expect(months[1].minutes).toBeCloseTo(791);
  });
  it("rejects impossible plan weights", () =>
    expect(() => project({ ...example, intensive: 41 })).toThrow());
});

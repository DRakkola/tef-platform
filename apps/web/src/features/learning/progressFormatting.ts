export const progressNumber = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });

export function formatScore(score: number, comprehension: boolean) {
  return comprehension ? `${progressNumber.format(score)} %` : `${progressNumber.format(score)} / 100`;
}

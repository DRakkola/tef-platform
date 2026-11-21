import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QuestionQualityTab } from "@/features/admin/questions/redesign/QuestionQualityTab";
import type { QuestionValidationResult } from "@/features/admin/types";

afterEach(cleanup);
function mount({
  dirty = false,
  report = null,
}: { dirty?: boolean; report?: QuestionValidationResult | null } = {}) {
  const onNavigate = vi.fn();
  const onValidate = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <QuestionQualityTab
        question={{ id: "question" }}
        report={report}
        isDirty={dirty}
        isValidating={false}
        onValidate={onValidate}
        onNavigate={onNavigate}
      />
    </QueryClientProvider>,
  );
  return { onNavigate, onValidate };
}
describe("Focused question quality workspace", () => {
  it("does not claim success before an audit and requires saving changes", () => {
    mount({ dirty: true });
    expect(screen.getByText("Modifications à enregistrer")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Lancer les contrôles" }),
    ).toBeDisabled();
    expect(
      screen.queryByText("Contrôles automatiques réussis"),
    ).not.toBeInTheDocument();
  });
  it("runs an audit explicitly and links each issue to the right workspace", async () => {
    const user = userEvent.setup();
    const { onNavigate, onValidate } = mount({
      report: {
        is_valid: false,
        status: "invalid",
        issues: [
          {
            code: "SKILL_WEIGHT",
            message: "Répartition incorrecte",
            severity: "blocking",
            field: "skill_tags",
          },
        ],
      },
    });
    await user.click(
      screen.getByRole("button", { name: "Lancer les contrôles" }),
    );
    expect(onValidate).toHaveBeenCalledOnce();
    await user.click(
      screen.getByRole("button", { name: "Ouvrir la rubrique concernée" }),
    );
    expect(onNavigate).toHaveBeenCalledWith("metadata");
    expect(screen.queryByText("SKILL_WEIGHT")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Détail technique" }));
    expect(screen.getByText(/SKILL_WEIGHT/)).toBeInTheDocument();
  });
});

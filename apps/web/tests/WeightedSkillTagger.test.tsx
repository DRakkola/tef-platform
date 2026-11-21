import { useState } from "react";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "@/core/api";
import { WeightedSkillTagger } from "@/features/admin/questions/bank/WeightedSkillTagger";
import type { QuestionSkillTag } from "@/features/admin/types";

const release = "f8f352b8-f56f-4ed3-bf7d-e74c2fb8a8b1";
const ids = [
  "10000000-0000-4000-a000-000000000001",
  "10000000-0000-4000-a000-000000000002",
  "10000000-0000-4000-a000-000000000003",
];
const catalog = {
  items: ids.map((id, i) => ({
    id,
    code: `target.${i}`,
    name: [
      "Identifier une condition nécessaire",
      "Choisir un pronom COD",
      "Interpréter une date limite",
    ][i],
    dimension: i === 1 ? "language" : "reasoning",
    taxonomy_version_id: release,
    path: ["Domaine", "Famille", `Cible ${i}`],
    description: "Opération observable",
    practice_focus: "Comparer des exemples ciblés.",
  })),
  releases: [
    {
      id: release,
      version: "v2-diagnostic",
      name: "Diagnostic V2",
      status: "draft",
    },
  ],
  taxonomy_version_id: release,
  total: 21,
  page: 1,
  page_size: 10,
};
const context = {
  weighting_model: "question_diagnostic_v1",
  evidence_type: "DIRECT",
  rationale: "Le contraste entre réponses exige cette opération.",
  basis: "REVIEWED",
};
const tags: QuestionSkillTag[] = ids.slice(0, 2).map((id, i) => ({
  skill_id: id,
  skill_name: catalog.items[i]!.name,
  taxonomy_version_id: release,
  role: i === 0 ? "primary" : "secondary",
  weight: i === 0 ? 0.8 : 0.2,
  context: { ...context, evidence_type: i === 0 ? "DIRECT" : "SUPPORTING" },
}));
function Host({
  initial = tags,
  changed = vi.fn(),
}: {
  initial?: QuestionSkillTag[];
  changed?: (tags: QuestionSkillTag[]) => void;
}) {
  const [value, setValue] = useState(initial);
  return (
    <WeightedSkillTagger
      question={{
        skill_tags: value,
        stimulus: { id: "doc", title: "Document", modality: "reading" },
      }}
      onChange={(next) => {
        setValue(next);
        changed(next);
      }}
    />
  );
}
function mount(element: React.ReactNode) {
  return render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      {element}
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  vi.spyOn(api, "apiClient").mockResolvedValue(catalog);
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Weighted diagnostic targets", () => {
  it("keeps the catalog and evidence out of the default view", () => {
    const changed = vi.fn();
    mount(<Host changed={changed} />);
    expect(screen.getByText("2 compétences · Total 100 %")).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Rechercher une compétence"),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(context.rationale)).not.toBeInTheDocument();
    expect(changed).not.toHaveBeenCalled();
  });
  it("preserves editorial weights when adding another target", async () => {
    const user = userEvent.setup();
    const changed = vi.fn();
    mount(<Host changed={changed} />);
    fireEvent.change(screen.getByLabelText("Poids de la cible 1 (%)"), {
      target: { value: "70" },
    });
    await user.click(
      screen.getByRole("button", { name: "Ajouter une compétence" }),
    );
    await user.click(await screen.findByRole("button", { name: "Choisir" }));
    expect(
      changed.mock.calls.at(-1)![0].map((t: QuestionSkillTag) => t.weight),
    ).toEqual([0.7, 0.2, 0.1]);
    expect(
      screen.getByRole("dialog", { name: "Détails du ciblage" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Annuler" }));
    expect(screen.getByLabelText("Poids de la cible 1 (%)")).toHaveValue(70);
    expect(screen.getByLabelText("Poids de la cible 2 (%)")).toHaveValue(20);
    expect(screen.getByLabelText("Poids de la cible 3 (%)")).toHaveValue(10);
  });
  it("preserves legacy associations until explicitly replaced", async () => {
    const changed = vi.fn();
    const user = userEvent.setup();
    mount(
      <Host
        initial={tags.map((t) => ({ ...t, weight: 1, context: null }))}
        changed={changed}
      />,
    );
    expect(screen.getByLabelText("Poids de la cible 1 (%)")).toBeDisabled();
    expect(changed).not.toHaveBeenCalled();
    await user.click(
      screen.getByRole("button", { name: "Mettre à jour le ciblage" }),
    );
    await user.click(
      (await screen.findAllByRole("button", { name: "Choisir" }))[0]!,
    );
    expect(changed.mock.calls.at(-1)![0]).toHaveLength(1);
    expect(changed.mock.calls.at(-1)![0][0]).toMatchObject({
      weight: 1,
      context: { basis: "EDITORIAL_PROPOSAL" },
    });
  });
  it("invalidates confirmation after editing a justification in the details sheet", async () => {
    const changed = vi.fn();
    const user = userEvent.setup();
    mount(<Host changed={changed} />);
    await user.click(
      screen.getByRole("button", { name: "Détails de la cible 1" }),
    );
    fireEvent.change(
      screen.getByLabelText("Pourquoi avoir choisi cette compétence ?"),
      { target: { value: "Nouvelle justification à examiner." } },
    );
    await user.click(
      screen.getByRole("button", { name: "Terminer", exact: true }),
    );
    await waitFor(() => expect(changed).toHaveBeenCalled());
    expect(changed.mock.calls.at(-1)![0][0].context).toMatchObject({
      basis: "EDITORIAL_PROPOSAL",
      confirmation_method: null,
    });
    expect(changed.mock.calls.at(-1)![0][1].context.basis).toBe("REVIEWED");
  });
  it("can explicitly confirm a valid assignment and blocks an invalid distribution", async () => {
    const changed = vi.fn();
    const user = userEvent.setup();
    mount(
      <Host
        initial={tags.map((t) => ({
          ...t,
          context: { ...t.context, basis: "EDITORIAL_PROPOSAL" },
        }))}
        changed={changed}
      />,
    );
    fireEvent.change(screen.getByLabelText("Poids de la cible 1 (%)"), {
      target: { value: "70" },
    });
    expect(
      screen.getByRole("button", { name: "Confirmer les compétences" }),
    ).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Poids de la cible 1 (%)"), {
      target: { value: "80" },
    });
    await user.click(
      screen.getByRole("button", { name: "Confirmer les compétences" }),
    );
    expect(
      changed.mock.calls
        .at(-1)![0]
        .every(
          (t: QuestionSkillTag) =>
            t.context?.basis === "REVIEWED" &&
            t.context?.confirmation_method === "MANUAL",
        ),
    ).toBe(true);
  });
  it("uses paginated, modality-scoped search only inside the picker", async () => {
    const user = userEvent.setup();
    mount(<Host />);
    await user.click(
      screen.getByRole("button", { name: "Ajouter une compétence" }),
    );
    await user.click(await screen.findByRole("button", { name: "Suivant" }));
    await waitFor(() =>
      expect(api.apiClient).toHaveBeenCalledWith(
        expect.stringContaining("page=2"),
      ),
    );
    fireEvent.change(screen.getByLabelText("Rechercher une compétence"), {
      target: { value: "pronom" },
    });
    await waitFor(() =>
      expect(api.apiClient).toHaveBeenCalledWith(
        expect.stringMatching(/page=1.*search=pronom.*modality=reading/),
      ),
    );
  });
  it("distinguishes bulk confirmation from an individual review", () => {
    mount(
      <Host
        initial={tags.map((t) => ({
          ...t,
          context: { ...t.context, confirmation_method: "USER_BULK" },
        }))}
      />,
    );
    expect(screen.getAllByText("Confirmée en lot")).toHaveLength(2);
  });
});

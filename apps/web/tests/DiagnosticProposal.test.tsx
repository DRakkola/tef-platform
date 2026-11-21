import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "@/core/api";
import { DiagnosticProposal } from "@/features/admin/questions/bank/DiagnosticProposal";
import type { QuestionItem } from "@/features/admin/types";

const id = "20000000-0000-4000-a000-000000000001",
  old = "10000000-0000-4000-a000-000000000001",
  target = "10000000-0000-4000-a000-000000000002",
  release = "f8f352b8-f56f-4ed3-bf7d-e74c2fb8a8b1",
  document = "30000000-0000-4000-a000-000000000001",
  option = "40000000-0000-4000-a000-000000000001";
const question: Partial<QuestionItem> = {
  id,
  version: 1,
  external_id: "USR:CE:001:Q:A:INITIAL:001",
  bank_payload: {},
  prompt: "Quelle condition ?",
  instructions: null,
  response_type: "single_choice",
  task_type_id: null,
  stimulus_id: document,
  stimulus: {
    id: document,
    title: "Réservation",
    modality: "reading",
    version: 1,
  },
  options: [
    {
      id: option,
      content: "Prévenir 24 heures avant",
      order_index: 0,
      is_correct: true,
    },
  ],
  skill_tags: [{ skill_id: old, role: "primary", weight: 1, context: null }],
};
const reference = {
  prompt: question.prompt,
  instructions: null,
  response_type: "single_choice",
  task_type_id: null,
  stimulus_id: document,
  stimulus_version: 1,
  options: question.options,
  skill_tags: question.skill_tags,
};
const proposal = {
  question_id: id,
  question_version: 1,
  taxonomy_version_id: release,
  source_record_sha256: "a".repeat(64),
  applicable: true,
  reasons: [],
  flags: [],
  reference,
  tags: [
    {
      skill_id: target,
      skill_code: "identify_specific_detail.deadline_duration",
      skill_name: "Distinguer un délai d’une durée",
      taxonomy_version_id: release,
      dimension: "reasoning",
      role: "primary",
      weight: 1,
      context: {
        weighting_model: "question_diagnostic_v1",
        evidence_type: "DIRECT",
        rationale: "Le contraste des réponses exige de comprendre le délai.",
        evidence_quote: "24 heures avant",
        basis: "EDITORIAL_PROPOSAL",
      },
    },
  ],
};
function mount(value = question, onLoad = vi.fn()) {
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <DiagnosticProposal question={value} onLoad={onLoad} />
    </QueryClientProvider>,
  );
  return onLoad;
}
beforeEach(() =>
  vi.spyOn(api, "apiClient").mockResolvedValue(structuredClone(proposal)),
);
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Editorial diagnostic proposals", () => {
  it("loads a matching source as pending local targets without a save request", async () => {
    const user = userEvent.setup();
    const load = mount();
    await user.click(
      await screen.findByRole("button", {
        name: "Charger les cibles proposées",
      }),
    );
    expect(load).toHaveBeenCalledWith(
      expect.arrayContaining([
        expect.objectContaining({
          skill_id: target,
          weight: 1,
          context: expect.objectContaining({ basis: "EDITORIAL_PROPOSAL" }),
        }),
      ]),
      release,
    );
    expect(api.apiClient).toHaveBeenCalledTimes(1);
    expect(api.apiClient).toHaveBeenCalledWith(
      `/admin/taxonomy/questions/${id}/proposal`,
    );
  });
  it("preserves unsaved question or skill edits", async () => {
    mount({
      ...question,
      prompt: "Mon énoncé modifié",
      skill_tags: [
        {
          skill_id: old,
          weight: 0.7,
          role: "primary",
          context: { editor_note: "Mon travail" },
        },
      ],
    });
    expect(
      await screen.findByRole("button", {
        name: "Charger les cibles proposées",
      }),
    ).toBeDisabled();
    expect(
      screen.getByText("Modifications locales détectées"),
    ).toBeInTheDocument();
  });
  it("respects server source-drift protection and displays the reason", async () => {
    vi.mocked(api.apiClient).mockResolvedValue({
      ...proposal,
      applicable: false,
      reasons: ["Le document a changé."],
    });
    mount();
    expect(
      await screen.findByRole("button", {
        name: "Charger les cibles proposées",
      }),
    ).toBeDisabled();
    expect(screen.getByText("Le document a changé.")).toBeInTheDocument();
  });
  it("does not replace a newer question version even if its visible text matches", async () => {
    mount({ ...question, version: 2 });
    expect(
      await screen.findByRole("button", {
        name: "Charger les cibles proposées",
      }),
    ).toBeDisabled();
  });
  it("accepts equivalent context key order and retains pending flags", async () => {
    const value = {
      ...question,
      skill_tags: [{ ...question.skill_tags![0]!, context: { b: 2, a: 1 } }],
    };
    vi.mocked(api.apiClient).mockResolvedValue({
      ...proposal,
      reference: {
        ...reference,
        skill_tags: [{ ...reference.skill_tags![0]!, context: { a: 1, b: 2 } }],
      },
      flags: ["UNRESOLVED_SOURCE_ANSWER: review", "ANSWER_KEY_MISSING"],
    });
    mount(value);
    expect(
      await screen.findByRole("button", {
        name: "Charger les cibles proposées",
      }),
    ).toBeEnabled();
    expect(
      screen.getAllByText(
        "La réponse correcte de la source doit être établie.",
      ),
    ).toHaveLength(1);
  });
  it("does not invent proposals for manually created questions", () => {
    mount({ ...question, id: undefined, external_id: undefined });
    expect(api.apiClient).not.toHaveBeenCalled();
    expect(
      screen.queryByText("Proposition éditoriale V2"),
    ).not.toBeInTheDocument();
  });
});

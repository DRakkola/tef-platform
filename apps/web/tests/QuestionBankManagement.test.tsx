import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ApiError } from "@/core/api";
import * as bankApi from "@/features/admin/questions/bank/api";
import { DocumentEditor } from "@/features/admin/questions/bank/DocumentEditor";
import { QuestionGroupEditorPage } from "@/features/admin/questions/bank/GroupEditorPage";
import { RichStimulus } from "@/features/admin/questions/bank/RichStimulus";
import { safeMediaUrl } from "@/features/admin/questions/bank/mediaSafety";
import { PublicGroupView } from "@/features/admin/questions/bank/GroupPreview";
import { questionPatch } from "@/features/admin/questions/bank/questionPatch";
import type {
  BankStimulus,
  GroupVersion,
  Presentation,
  PublicPreview,
} from "@/features/admin/questions/bank/contracts";

vi.mock("@/features/admin/AdminLayout", () => ({
  AdminLayout: ({ children }: { children: React.ReactNode }) => (
    <main>{children}</main>
  ),
}));
vi.mock("@/features/admin/skills/api", () => ({
  fetchTaskTypes: vi.fn().mockResolvedValue([]),
}));
const presentation: Presentation = {
  version: "tef.stimulus.presentation.v1.0.0",
  format: "GFM",
  document_type: "EMAIL",
  markdown: "**Bonjour Sophie,**\n\nVotre réservation est confirmée.",
  source_block_ids: ["PUBLIC"],
  gap_tokens: [],
  asset_refs: [],
  data_basis: "SOURCE_TEXT",
};
const doc: BankStimulus = {
  id: "doc-1",
  title: "Titre de gestion",
  modality: "reading",
  version: 4,
  external_id: "DOC:1",
  source_revision: 1,
  content_blocks: [
    {
      type: "paragraph",
      block_id: "PUBLIC",
      audience: "CANDIDATE",
      runs: [
        {
          type: "text",
          text: "Votre réservation est confirmée. SECRET_EDITORIAL",
        },
      ],
    },
  ],
  student_presentation: presentation,
  source_metadata: { origin: "PRIVATE_SOURCE" },
  provenance_payload: { retained: true },
};
const group: GroupVersion = {
  id: "version-7",
  group_id: "group-1",
  version: 7,
  snapshot: {
    id: "group-1",
    version: 7,
    title: "Réservation de restaurant",
    instruction: "Lisez le document.",
    modality: "reading",
    task_type_id: null,
    assembly_policy: "KEEP_TOGETHER",
    classification: { profile: "TEF" },
    presentation: { retained: true },
    source_metadata: { origin: "PRIVATE_GROUP" },
    stimuli: [
      {
        id: doc.id,
        version: 4,
        display_label: "Document 1",
        snapshot: { title: doc.title },
      },
    ],
    questions: [
      { id: "q-1", version: 2, snapshot: { prompt: "Question une" } },
      { id: "q-2", version: 3, snapshot: { prompt: "Question deux" } },
    ],
  },
};
function wrap(element: React.ReactNode, path = "/admin/questions/documents") {
  return render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/admin/questions/groups/:groupId" element={element} />
          <Route path="/admin/questions/documents" element={element} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.spyOn(bankApi, "getDocument").mockResolvedValue(structuredClone(doc));
  vi.spyOn(bankApi, "listGroups").mockResolvedValue({
    items: [structuredClone(group)],
    total: 1,
    page: 1,
    page_size: 15,
  });
  vi.spyOn(bankApi, "getGroup").mockResolvedValue(structuredClone(group));
  vi.spyOn(bankApi, "documentAssets").mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 100,
  });
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Shared document editing", () => {
  it("saves the curated display and source independently with the expected revision", async () => {
    const user = userEvent.setup();
    const save = vi
      .spyOn(bankApi, "saveDocument")
      .mockResolvedValue({ ...doc, version: 5 });
    const onSaved = vi.fn();
    wrap(
      <DocumentEditor
        id={doc.id}
        open
        onOpenChange={vi.fn()}
        onSaved={onSaved}
      />,
    );
    const title = await screen.findByLabelText("Titre de gestion");
    await user.clear(title);
    await user.type(title, "Titre révisé");
    await user.click(
      screen.getByRole("button", { name: "Enregistrer une nouvelle version" }),
    );
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(save.mock.calls[0]).toEqual([
      doc.id,
      expect.objectContaining({
        title: "Titre révisé",
        expected_version: 4,
        content_blocks: doc.content_blocks,
        student_presentation: presentation,
      }),
    ]);
    const payload = save.mock.calls[0]![1] as Record<string, unknown>;
    expect(payload).not.toHaveProperty("source_metadata");
    expect(payload).not.toHaveProperty("provenance_payload");
    expect(onSaved).toHaveBeenCalledWith(
      expect.objectContaining({ version: 5 }),
    );
  });
  it("never regenerates deliberately excluded editorial text when the source changes", async () => {
    const user = userEvent.setup();
    const save = vi
      .spyOn(bankApi, "saveDocument")
      .mockResolvedValue({ ...doc, version: 5 });
    wrap(<DocumentEditor id={doc.id} open onOpenChange={vi.fn()} />);
    await screen.findByLabelText("Titre de gestion");
    await user.click(screen.getByRole("tab", { name: "Contenu source" }));
    const source = screen.getByDisplayValue(
      "Votre réservation est confirmée. SECRET_EDITORIAL",
    );
    fireEvent.change(source, {
      target: { value: "Votre réservation est modifiée. SECRET_EDITORIAL" },
    });
    const submit = screen.getByRole("button", {
      name: "Enregistrer une nouvelle version",
    });
    expect(submit).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /J’ai vérifié/ }));
    await user.click(submit);
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(
      (save.mock.calls[0]![1] as { student_presentation: Presentation })
        .student_presentation.markdown,
    ).toBe(presentation.markdown);
  });
  it("keeps unsaved text on a stale-version conflict until an explicit reload", async () => {
    const user = userEvent.setup();
    vi.spyOn(bankApi, "saveDocument").mockRejectedValue(
      new ApiError(409, "CONCURRENT_MODIFICATION_CONFLICT", "Conflict"),
    );
    wrap(<DocumentEditor id={doc.id} open onOpenChange={vi.fn()} />);
    const title = await screen.findByLabelText("Titre de gestion");
    fireEvent.change(title, { target: { value: "Mon brouillon" } });
    await user.click(
      screen.getByRole("button", { name: "Enregistrer une nouvelle version" }),
    );
    await screen.findByText(/Une autre modification a été enregistrée/);
    expect(title).toHaveValue("Mon brouillon");
    expect(bankApi.getDocument).toHaveBeenCalledTimes(1);
    vi.mocked(bankApi.getDocument).mockResolvedValue({
      ...doc,
      version: 5,
      title: "Titre actuel",
    });
    await user.click(screen.getByRole("button", { name: "Recharger" }));
    await waitFor(() => expect(title).toHaveValue("Titre actuel"));
  });
});

describe("Group composition", () => {
  it("saves order, explicit member versions and preserved group metadata", async () => {
    const user = userEvent.setup();
    const save = vi
      .spyOn(bankApi, "saveGroup")
      .mockResolvedValue({ ...group, version: 8 });
    wrap(<QuestionGroupEditorPage />, "/admin/questions/groups/group-1");
    await screen.findByDisplayValue(group.snapshot.title);
    await user.click(
      screen.getByRole("button", { name: "Monter la question 2" }),
    );
    const versions = screen.getAllByLabelText("Version utilisée");
    fireEvent.change(versions[0]!, { target: { value: "5" } });
    await user.click(
      screen.getByRole("button", { name: "Enregistrer le groupe" }),
    );
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(save.mock.calls[0]).toEqual([
      expect.objectContaining({
        questions: [
          { question_id: "q-2", version: 3 },
          { question_id: "q-1", version: 2 },
        ],
        stimuli: [
          { stimulus_id: "doc-1", version: 5, display_label: "Document 1" },
        ],
        source_metadata: group.snapshot.source_metadata,
        classification: group.snapshot.classification,
      }),
      "group-1",
      7,
    ]);
  });
});

describe("Candidate presentation boundaries", () => {
  it("renders GFM and only resolves declared private image aliases", async () => {
    vi.mocked(bankApi.documentAssets).mockResolvedValue({
      items: [
        {
          path: "assets/chart.svg",
          url: "https://storage.example/signed.svg",
          media_type: "image/svg+xml",
          expires_in: 300,
        },
      ],
      total: 1,
      page: 1,
      page_size: 100,
    });
    wrap(
      <RichStimulus
        presentation={{
          ...presentation,
          markdown:
            "| Jour | Prix |\n| --- | --- |\n| Lundi | 20 € |\n\n![Graphique](assets/chart.svg)\n\n![Externe](https://tracker.example/evil.png)\n\n<script>SECRET_SCRIPT</script>",
          asset_refs: [{ id: "ASSET:1", revision: 1 }],
        }}
        stimulusId="doc-1"
        version={4}
      />,
    );
    expect(
      await screen.findByRole("img", { name: "Graphique" }),
    ).toHaveAttribute("src", "https://storage.example/signed.svg");
    expect(screen.getByRole("table")).toHaveTextContent("20 €");
    expect(
      screen.queryByRole("img", { name: "Externe" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("SECRET_SCRIPT")).not.toBeInTheDocument();
    expect(bankApi.documentAssets).toHaveBeenCalledWith("doc-1", 4);
    expect(safeMediaUrl("javascript:alert(1)")).toBe(false);
    expect(safeMediaUrl("https://user:password@example.com/image")).toBe(false);
  });
  it("keeps choice interactions local and never shows answer flags or editor titles", async () => {
    const user = userEvent.setup();
    const preview: PublicPreview = {
      id: "g",
      version: 1,
      instruction: "Lisez.",
      stimuli: [
        {
          id: "doc-1",
          version: 4,
          display_label: null,
          content_text: null,
          text_format: "markdown",
          student_presentation: presentation,
        },
      ],
      questions: [
        {
          id: "q-1",
          version: 1,
          prompt: "Quelle réservation ?",
          instructions: null,
          response_type: "single_choice",
          response_config: {},
          targets: [],
          options: [
            { id: "o1", content: "Deux personnes", order_index: 0 },
            { id: "o2", content: "Quatre personnes", order_index: 1 },
          ],
        },
      ],
    };
    wrap(<PublicGroupView preview={preview} />);
    const option = screen.getByRole("button", { name: "A. Deux personnes" });
    await user.click(option);
    expect(option).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByText(doc.title)).not.toBeInTheDocument();
    expect(
      screen.queryByText(
        /SECRET_EDITORIAL|PRIVATE_SOURCE|is_correct|answer_key/,
      ),
    ).not.toBeInTheDocument();
  });
  it("provides controls for all standardized response types without grading fields", () => {
    const base = {
      id: "g",
      version: 1,
      instruction: null,
      stimuli: [],
      questions: [],
    };
    const types = [
      "single_choice",
      "multiple_choice",
      "matching",
      "ordering",
      "gap_fill",
      "short_text",
      "long_text",
      "spoken_response",
      "interaction",
    ];
    const preview: PublicPreview = {
      ...base,
      questions: types.map((type, i) => ({
        id: `q-${i}`,
        version: 1,
        prompt: `Consigne ${type}`,
        instructions: null,
        response_type: type,
        targets: [],
        options: [{ id: "o1", content: "Option publique", order_index: 0 }],
        response_config:
          type === "matching"
            ? {
                left_items: [{ item_id: "L", content: "Énoncé à associer" }],
                right_items: [{ item_id: "R", content: "Destination" }],
              }
            : type === "ordering"
              ? { items: [{ item_id: "I", content: "Élément à classer" }] }
              : type === "gap_fill"
                ? {
                    gaps: [
                      {
                        gap_id: "G",
                        input_type: "CHOICE",
                        options: [{ id: "O", content: "Mot proposé" }],
                      },
                    ],
                  }
                : type === "interaction"
                  ? {
                      learner_role: "Client",
                      requirements: ["Demandez un renseignement."],
                    }
                  : {},
      })),
    };
    wrap(<PublicGroupView preview={preview} />);
    expect(
      screen.getAllByRole("button", { name: "A. Option publique" }),
    ).toHaveLength(2);
    expect(
      screen.getByRole("combobox", { name: "Énoncé à associer" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Monter l’élément 1" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("combobox", { name: "Trou 1" }),
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText("Réponse à la question 6"),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Votre texte")).toBeInTheDocument();
    expect(screen.getAllByText("Consigne orale")).toHaveLength(2);
    expect(screen.getByText("Votre rôle : Client")).toBeInTheDocument();
  });
  it("builds a minimal question patch without replacing unchanged shared material or options", () => {
    const original = {
      version: 3,
      prompt: "Ancien",
      stimulus_id: "doc-1",
      options: [],
      scoring_payload: { portable_bank_v2: { answer_key: null } },
    };
    expect(questionPatch({ ...original, prompt: "Nouveau" }, original)).toEqual(
      { expected_version: 3, prompt: "Nouveau" },
    );
  });
});

import {
  render,
  screen,
  cleanup,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, it, expect, vi } from "vitest";
import { QuestionPanel } from "@/features/assessments/components/QuestionPanel";
import { DocumentQuestions } from "@/features/assessments/components/DocumentQuestions";
import type { ActiveQuestionItem } from "@/features/assessments/types";
import type { QuestionStudent } from "@/features/assessments/types";

function show(
  stimulus: QuestionStudent["stimulus"],
  documents?: QuestionStudent["documents"],
  options?: QuestionStudent["options"],
) {
  const question: QuestionStudent = {
    id: "question-1",
    section_id: "section-1",
    prompt: "Choisissez la bonne réponse.",
    question_type: "single_choice",
    order_index: 0,
    level: "B1",
    difficulty: 3,
    points: 1,
    options: options ?? [{ id: "option-1", content: "Premier choix", order_index: 0 }],
    stimulus,
    documents,
  };
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/attempts/attempt-1"]}>
        <Routes>
          <Route
            path="/attempts/:id"
            element={
              <QuestionPanel
                question={question}
                questionNumber={1}
                totalQuestions={1}
                onSelectAnswer={() => {}}
              />
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("displays the bank's reading document alongside its question", async () => {
  show({
    id: "doc-1",
    title: "Avis de réservation",
    content_text: "L’annulation est possible avec un préavis de 48 heures.",
    modality: "reading",
  });
  expect(
    screen.getByRole("article", { name: "Document de lecture" }),
  ).toHaveTextContent("préavis de 48 heures");
  await waitFor(() =>
    expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeEnabled(),
  );
});

it("resolves private images through the owned exam attempt, not the guest diagnostic", async () => {
  const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(
      JSON.stringify({
        items: [
          {
            path: "assets/notice.svg",
            url: "https://assets.example.test/notice.svg",
            media_type: "image/svg+xml",
          },
        ],
        total: 1,
      }),
      { headers: { "Content-Type": "application/json" } },
    ),
  );
  show({
    id: "doc-1",
    title: "Affiche",
    modality: "reading",
    student_presentation: {
      version: "tef.stimulus.presentation.v1.0.0",
      format: "GFM",
      document_type: "NOTICE_SIGN",
      markdown: "![Affiche](assets/notice.svg)",
      source_block_ids: [],
      gap_tokens: [],
      asset_refs: [{ id: "notice", revision: 1 }],
      data_basis: "SOURCE_TEXT",
    },
  });
  const image = await screen.findByRole("img", { name: "Affiche" });
  expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeDisabled();
  expect(String(fetch.mock.calls[0][0])).toContain(
    "/attempts/attempt-1/questions/question-1/assets",
  );
  expect(String(fetch.mock.calls[0][0])).not.toContain("/guest/");
  fireEvent.load(image);
  await waitFor(() =>
    expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeEnabled(),
  );
});

it("offers shared listening controls and waits until the audio metadata is readable", async () => {
  show({
    id: "audio-1",
    title: "Annonce sonore",
    modality: "listening",
    media_url: "https://assets.example.test/announcement.ogg",
    content_text: null,
  });
  const player = screen.getByRole("group", { name: "Document sonore" });
  const audio = player.querySelector("audio")!;
  expect(player).toHaveAttribute("data-slot", "audio-player");
  expect(audio).not.toHaveAttribute("controls");
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
  expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeDisabled();
  fireEvent.loadedMetadata(audio);
  await waitFor(() =>
    expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeEnabled(),
  );
  fireEvent.error(audio);
  expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Réessayer", exact: true }));
  const reloaded = screen.getByRole("group", { name: "Document sonore" });
  fireEvent.loadedMetadata(reloaded.querySelector("audio")!);
  await waitFor(() =>
    expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeEnabled(),
  );
});

it.each([true, false])("loads answer images separately from listening audio (audio available: %s)", async (hasAudio) => {
  const audio = { id: "recording", revision: 1 };
  const picture = { id: "train", revision: 1 };
  const items = [
    { asset: picture, path: "assets/train.png", url: "https://assets.example.test/train.png", media_type: "image/png" },
    ...(hasAudio ? [{
      asset: audio, path: "assets/audio.wav", url: "https://assets.example.test/audio.wav", media_type: "audio/wav",
    }] : []),
  ];
  vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    new Response(JSON.stringify({ items, total: 2 }), {
      headers: { "Content-Type": "application/json" },
    }),
  );
  show({
    id: "listening",
    title: "",
    modality: "listening",
    audio_assets: [audio],
  }, undefined, [{
    id: "option-1", content: "[Image]", order_index: 0,
    image: { asset: picture, alt: "Un train" },
  }]);
  const image = await screen.findByRole("img", { name: "Un train" });
  const answer = screen.getByRole("radio", { name: /Un train/ });
  expect(answer).toContainElement(image);
  expect(answer).not.toHaveTextContent("[Image]");
  expect(answer).toBeDisabled();
  if (hasAudio) {
    const player = await screen.findByRole("group", { name: "Document sonore 1" });
    fireEvent.loadedMetadata(player.querySelector("audio")!);
    expect(answer).toBeDisabled();
    fireEvent.load(image);
    await waitFor(() => expect(answer).toBeEnabled());
  } else {
    fireEvent.load(image);
    expect(await screen.findByText("Audio indisponible")).toBeVisible();
    expect(answer).toBeDisabled();
  }
});

it("shows all comparison documents and waits for a graph in a non-primary document", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(
      JSON.stringify({
        items: [
          {
            asset: { id: "graph-b", revision: 1 },
            path: "assets/graph-b.svg",
            url: "https://assets.example.test/graph-b.svg",
            media_type: "image/svg+xml",
          },
        ],
        total: 1,
      }),
      { headers: { "Content-Type": "application/json" } },
    ),
  );
  show(
    null,
    "ABCD".split("").map((letter) => ({
      id: `document-${letter}`,
      title: "",
      display_label: `Document ${letter}`,
      modality: "reading",
      content_text: `Description du moyen de transport ${letter}`,
      images:
        letter === "B"
          ? [{ asset: { id: "graph-b", revision: 1 }, alt: "Graphique B" }]
          : [],
    })),
  );
  for (const letter of "ABCD") {
    expect(screen.getByText(`Document ${letter}`)).toBeInTheDocument();
    expect(
      screen.getByText(`Description du moyen de transport ${letter}`),
    ).toBeInTheDocument();
  }
  const image = await screen.findByRole("img", { name: "Graphique B" });
  expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeDisabled();
  fireEvent.load(image);
  await waitFor(() =>
    expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeEnabled(),
  );
});

it("shows an image declared by the presentation even if its markdown omits the image", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(
      JSON.stringify({
        items: [
          {
            asset: { id: "chart", revision: 1 },
            path: "assets/chart.svg",
            url: "https://assets.example.test/chart.svg",
            media_type: "image/svg+xml",
          },
        ],
        total: 1,
      }),
      { headers: { "Content-Type": "application/json" } },
    ),
  );
  show({
    id: "doc",
    title: "Graphique",
    student_presentation: {
      version: "tef.stimulus.presentation.v1.0.0",
      format: "GFM",
      document_type: "CHART",
      markdown: "Comparez les graphiques.",
      source_block_ids: [],
      gap_tokens: [],
      asset_refs: [{ id: "chart", revision: 1 }],
      data_basis: "SOURCE_VALUES",
    },
  });
  fireEvent.load(
    await screen.findByRole("img", { name: "Illustration du document" }),
  );
  await waitFor(() =>
    expect(screen.getByRole("radio", { name: /Premier choix/ })).toBeEnabled(),
  );
});

it.each([false, true])(
  "only combines an explicit cloze set, regardless of a shared document/group (cloze=%s)",
  async (cloze) => {
    const stimulus = {
      id: "shared",
      title: "Document commun",
      content_text: "Un texte commun avec [1] et [2].",
    };
    const allQuestions: ActiveQuestionItem[] = [0, 1].map((index) => ({
      question: {
        id: `q-${index}`,
        section_id: "section",
        prompt: `Question distincte ${index}`,
        question_type: "single_choice",
        order_index: index,
        level: "B1",
        difficulty: 3,
        points: 1,
        stimulus,
        documents: [stimulus],
        document_group_id: "same-authoring-group",
        question_set_id: cloze ? "gaps:exercise" : null,
        options: [
          { id: `choice-${index}`, content: `Choix ${index}`, order_index: 0 },
        ],
      },
      sectionIndex: 0,
      sectionTitle: "Lecture",
      passageText: "Same shared passage",
      mediaUrl: null,
      globalIndex: index,
    }));
    const onSelectOption = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/attempts/attempt"]}>
          <Routes>
            <Route
              path="/attempts/:id"
              element={
                <DocumentQuestions
                  currentQuestionItem={allQuestions[0]}
                  activeQuestionIndex={0}
                  allQuestions={allQuestions}
                  totalQuestions={2}
                  answersMap={{}}
                  flaggedQuestions={new Set()}
                  onSelectOption={onSelectOption}
                  onToggleFlag={() => {}}
                />
              }
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getAllByRole("article")).toHaveLength(1);
    expect(screen.getByText("Question distincte 0")).toBeInTheDocument();
    if (cloze) {
      expect(screen.getByText("Question distincte 1")).toBeInTheDocument();
      await waitFor(() =>
        expect(screen.getByRole("radio", { name: /Choix 1/ })).toBeEnabled(),
      );
      fireEvent.click(screen.getByRole("radio", { name: /Choix 1/ }));
      expect(onSelectOption).toHaveBeenCalledWith("q-1", "choice-1");
    } else {
      expect(
        screen.queryByText("Question distincte 1"),
      ).not.toBeInTheDocument();
      expect(screen.getAllByRole("radiogroup")).toHaveLength(1);
    }
  },
);

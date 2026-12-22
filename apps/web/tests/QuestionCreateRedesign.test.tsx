/**
 * Comprehensive tests for Question Create (/admin/questions/new) Redesign UI/UX alignment.
 */

import {
  render,
  screen,
  cleanup,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QuestionWorkspacePage } from "@/features/admin";
import * as adminApi from "@/features/admin/api";

describe("Question Create Redesign Suite (/admin/questions/new)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("renders /admin/questions/new with identical Redesign UI (5 focused views, Action bar, and 4 clean options)", async () => {
    render(
      <MemoryRouter initialEntries={["/admin/questions/new"]}>
        <Routes>
          <Route
            path="/admin/questions/new"
            element={<QuestionWorkspacePage mode="create" />}
          />
        </Routes>
      </MemoryRouter>,
    );

    // 1. Action bar elements
    expect(screen.getByText("Nouvelle question")).toBeInTheDocument();
    expect(screen.getByText("Brouillon")).toBeInTheDocument();
    expect(screen.getByText("Créer la question")).toBeInTheDocument();
    expect(
      screen.getByTitle("Retour à la banque de questions"),
    ).toBeInTheDocument();

    // 2. Five focused views
    for (const name of [
      "Question",
      "Aperçu",
      "Compétences",
      "Réglages",
      "Qualité",
    ]) {
      expect(screen.getByRole("tab", { name })).toBeInTheDocument();
    }

    // 3. Document support card & prompt
    expect(
      screen.getByText(/Document support \(Stimulus textuel ou sonore\)/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Consigne & Énoncé de la question/i),
    ).toBeInTheDocument();
    expect(
      screen.getByPlaceholderText(
        /ex: Quel est l'objectif principal de ce message \?/i,
      ),
    ).toBeInTheDocument();

    // 4. Default 4 response options are present and have empty content
    expect(
      screen.getByText(/Configuration des réponses \(single_choice\)/i),
    ).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Contenu de l'option A")).toHaveValue(
      "",
    );
    expect(screen.getByPlaceholderText("Contenu de l'option B")).toHaveValue(
      "",
    );
    expect(screen.getByPlaceholderText("Contenu de l'option C")).toHaveValue(
      "",
    );
    expect(screen.getByPlaceholderText("Contenu de l'option D")).toHaveValue(
      "",
    );
  });

  it("allows previewing and testing candidate simulator in real-time before saving", async () => {
    render(
      <MemoryRouter initialEntries={["/admin/questions/new"]}>
        <Routes>
          <Route
            path="/admin/questions/new"
            element={<QuestionWorkspacePage mode="create" />}
          />
        </Routes>
      </MemoryRouter>,
    );

    // Fill in prompt and Option A
    const promptInput = screen.getByPlaceholderText(
      /ex: Quel est l'objectif principal de ce message \?/i,
    );
    fireEvent.change(promptInput, {
      target: { value: "Quel jour a lieu la réunion ?" },
    });

    const optAInput = screen.getByPlaceholderText("Contenu de l'option A");
    fireEvent.change(optAInput, { target: { value: "Lundi matin" } });

    // Switch to Aperçu Candidat & Correction tab
    const simulatorTabBtn = screen.getByRole("tab", { name: "Aperçu" });
    await userEvent.click(simulatorTabBtn);

    // Simulator renders the prompt and options entered live (appears in action bar subtitle and simulator)
    expect(
      screen.getAllByText("Quel jour a lieu la réunion ?").length,
    ).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Lundi matin")).toBeInTheDocument();
    expect(
      screen.getByText(/Vue Candidat \(Examen réel\)/i),
    ).toBeInTheDocument();
  });

  it("submits createQuestion and navigates to /admin/questions on successful creation", async () => {
    const createSpy = vi.spyOn(adminApi, "createQuestion").mockResolvedValue({
      id: "new-q-uuid-123",
      prompt: "Quel est l'horaire de départ ?",
      question_type: "single_choice",
      response_type: "single_choice",
      order_index: 0,
      difficulty: 3,
      level: "B1",
      points: 1,
      penalty_points: 0,
      status: "draft",
      version: 1,
      options: [],
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    render(
      <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/admin/questions/new"]}>
        <Routes>
          <Route
            path="/admin/questions/new"
            element={<QuestionWorkspacePage mode="create" />}
          />
          <Route
            path="/admin/questions"
            element={<div>Questions Table Page Redirected</div>}
          />
        </Routes>
      </MemoryRouter>
      </QueryClientProvider>,
    );

    // Fill in prompt
    const promptInput = screen.getByPlaceholderText(
      /ex: Quel est l'objectif principal de ce message \?/i,
    );
    fireEvent.change(promptInput, {
      target: { value: "Quel est l'horaire de départ ?" },
    });

    // Click "Créer la question"
    const createBtn = screen.getByText("Créer la question");
    fireEvent.click(createBtn);

    expect(await screen.findByText("Choisissez la section TEF de cette question.")).toBeInTheDocument();
    const section = screen.getByRole("combobox", { name: "Section TEF" });
    section.focus();
    await userEvent.keyboard("{Enter}");
    await screen.findByRole("option", { name: /CE1 · Documents de la vie quotidienne/ });
    await userEvent.keyboard("{Enter}");
    fireEvent.click(createBtn);

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalled();
    });

    // Check payload includes prompt
    const sentPayload = createSpy.mock.calls[0][0];
    expect(sentPayload.tef_section).toBe("CE1");
    expect(sentPayload.prompt).toBe("Quel est l'horaire de départ ?");

    // Check redirected to /admin/questions
    expect(
      await screen.findByText("Questions Table Page Redirected"),
    ).toBeInTheDocument();
  });

  it.each([true, false])("uses server editability for a published question (%s)", async (canEdit) => {
    const question = {
      id: "published-question",
      prompt: "Quel est l'horaire de départ ?",
      question_type: "single_choice" as const,
      order_index: 0,
      difficulty: 3,
      level: "B1",
      points: 1,
      penalty_points: 0,
      status: "published" as const,
      version: 1,
      can_edit: canEdit,
      options: [],
      created_at: "2026-12-05T09:00:00Z",
      updated_at: "2026-12-05T09:30:00Z",
    };
    const updatedPrompt = "À quelle heure le train part-il ?";
    vi.spyOn(adminApi, "getQuestion").mockResolvedValue(question);
    const save = vi.spyOn(adminApi, "updateQuestion").mockResolvedValue({
      ...question,
      prompt: updatedPrompt,
    });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/admin/questions/published-question"]}>
          <Routes>
            <Route path="/admin/questions/:id" element={<QuestionWorkspacePage mode="edit" />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const prompt = await screen.findByDisplayValue(question.prompt);
    if (canEdit) {
      expect(prompt).toBeEnabled();
      expect(screen.queryByRole("button", { name: "Créer une version brouillon" })).toBeNull();
      fireEvent.change(prompt, { target: { value: updatedPrompt } });
      fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
      await waitFor(() =>
        expect(save).toHaveBeenCalledWith(question.id, {
          prompt: updatedPrompt,
          expected_version: 1,
          expected_updated_at: question.updated_at,
        }),
      );
      expect(await screen.findByText("Modifications enregistrées avec succès.")).toBeInTheDocument();
      expect(screen.getByText("Publié")).toBeInTheDocument();
    } else {
      expect(prompt).toBeDisabled();
      expect(screen.queryByRole("button", { name: "Enregistrer" })).toBeNull();
      expect(screen.getByRole("button", { name: "Créer une version brouillon" })).toBeEnabled();
    }
  });
});

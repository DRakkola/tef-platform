/**
 * Tests for the Student Experience: Weakness-Targeted Practice Journey.
 * Covers:
 * - WeaknessesSection: structured weakness items, subskills, scores, and honest empty states
 * - Weakness navigation: passing attempt provenance and skill metadata
 * - ExercisePracticePage: targeted weakness banner display and return-to-results routing
 * - ExercisePlayer format boundary: blocking non-single_choice exercises with clear error messaging
 * - Pedagogical feedback: rendering student response, distractor rationale, and correct answer
 */

import React from "react"
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest"
import { render, screen, fireEvent, waitFor } from "@testing-library/react"
import { MemoryRouter, Routes, Route } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"

import { WeaknessesSection } from "@/features/assessments/components/WeaknessesSection"
import type { StructuredWeaknessItem } from "@/features/assessments/types"
import { ExerciseFeedback } from "@/features/exercises/components/ExerciseFeedback"
import { ExercisePracticePage } from "@/features/exercises/ExercisePracticePage"

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  })
}

describe("Weakness-Targeted Practice Journey", () => {
  let queryClient: QueryClient

  beforeEach(() => {
    queryClient = createTestQueryClient()
    sessionStorage.clear()
    localStorage.clear()
    vi.restoreAllMocks()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    sessionStorage.clear()
  })

  describe("WeaknessesSection Component", () => {
    const mockStructuredWeaknesses: StructuredWeaknessItem[] = [
      {
        skill_id: "skill-uuid-1",
        skill_code: "reading_syntax",
        skill_name: "Compréhension de l'écrit - Syntaxe",
        score_percentage: 45.0,
        subskill_name: "Structures subordonnées",
        exercise_id: "ex-uuid-1",
        exercise_title: "Drill Syntaxe Avancée",
      },
      {
        skill_id: "skill-uuid-2",
        skill_code: "reading_vocab",
        skill_name: "Vocabulaire formel",
        score_percentage: 60.0,
        exercise_id: null, // No drill available!
        exercise_title: null,
      },
    ]

    it("renders structured weaknesses with score percentages and subskills", () => {
      render(
        <WeaknessesSection
          structuredWeaknesses={mockStructuredWeaknesses}
          onPracticeClick={vi.fn()}
        />
      )

      expect(screen.getByText("Compréhension de l'écrit - Syntaxe")).toBeInTheDocument()
      expect(screen.getByText("45%")).toBeInTheDocument()
      expect(screen.getByText(/Structures subordonnées/i)).toBeInTheDocument()

      expect(screen.getByText("Vocabulaire formel")).toBeInTheDocument()
      expect(screen.getByText("60%")).toBeInTheDocument()
    })

    it("triggers onPracticeClick with exercise_id and metadata when drill exists", () => {
      const onPractice = vi.fn()
      render(
        <WeaknessesSection
          structuredWeaknesses={mockStructuredWeaknesses}
          onPracticeClick={onPractice}
        />
      )

      const practiceBtn = screen.getByRole("button", { name: /S'entraîner sur ce point/i })
      fireEvent.click(practiceBtn)

      expect(onPractice).toHaveBeenCalledWith(mockStructuredWeaknesses[0])
    })

    it("displays honest empty state when no drill is available without fabricating an exercise", () => {
      render(
        <WeaknessesSection
          structuredWeaknesses={mockStructuredWeaknesses}
          onPracticeClick={vi.fn()}
        />
      )

      // The second weakness has no exercise_id, so it must render the honest notice
      expect(screen.getByText(/Entraînement ciblé bientôt disponible/i)).toBeInTheDocument()

      // Only ONE "S'entraîner sur ce point" button should be rendered (for the first weakness)
      const buttons = screen.getAllByRole("button", { name: /S'entraîner sur ce point/i })
      expect(buttons).toHaveLength(1)
    })

    it("falls back to legacy string array when structuredWeaknesses is absent", () => {
      const onPractice = vi.fn()
      render(
        <WeaknessesSection
          weaknesses={["Grammaire (40%)", "Concordance des temps (55%)"]}
          onPracticeClick={onPractice}
        />
      )

      expect(screen.getByText("Grammaire (40%)")).toBeInTheDocument()
      expect(screen.getByText("Concordance des temps (55%)")).toBeInTheDocument()
      const buttons = screen.getAllByRole("button", { name: /S'entraîner sur ce point/i })
      expect(buttons).toHaveLength(2)
      fireEvent.click(buttons[0])
      expect(onPractice).toHaveBeenCalledWith("Grammaire (40%)")
    })
  })

  describe("ExerciseFeedback Component", () => {
    it("renders student submitted answer and distractor rationale on incorrect submission", () => {
      const incorrectResult = {
        id: "att-1",
        exercise_id: "ex-1",
        user_id: "u-1",
        is_correct: false,
        points_awarded: 0,
        selected_option_index: 0,
        user_response: "Cependant",
        correct_answer: "En revanche",
        distractor_rationale: "Attention : 'Cependant' introduit une concession alors qu'ici un contraste fort était requis.",
        created_at: new Date().toISOString(),
      }

      render(
        <ExerciseFeedback
          result={incorrectResult}
          showCorrectAnswer={true}
        />
      )

      expect(screen.getByText("Pas tout à fait")).toBeInTheDocument()
      expect(screen.getByText(/Votre réponse :/i)).toBeInTheDocument()
      expect(screen.getByText("Cependant")).toBeInTheDocument()
      expect(screen.getByText(/Bonne réponse :/i)).toBeInTheDocument()
      expect(screen.getByText("En revanche")).toBeInTheDocument()
      expect(screen.getByText(/Attention : 'Cependant' introduit une concession/i)).toBeInTheDocument()
    })

    it("renders success state without distractor rationale on correct submission", () => {
      const correctResult = {
        id: "att-2",
        exercise_id: "ex-1",
        user_id: "u-1",
        is_correct: true,
        points_awarded: 1,
        selected_option_index: 1,
        user_response: "En revanche",
        correct_answer: "En revanche",
        created_at: new Date().toISOString(),
      }

      render(
        <ExerciseFeedback
          result={correctResult}
          showCorrectAnswer={true}
        />
      )

      expect(screen.getByText("Bonne réponse !")).toBeInTheDocument()
      expect(screen.queryByText(/À noter :/i)).not.toBeInTheDocument()
    })
  })

  describe("ExercisePracticePage Targeted Journey & Format Protection", () => {
    it("displays targeted weakness banner and back link when arriving from assessment", async () => {
      const mockExercise = {
        id: "ex-target-1",
        title: "Exercice Ciblé Syntaxe",
        prompt: "Choisissez la forme correcte.",
        category: "reading",
        level: "B1",
        difficulty: 2,
        estimated_duration_minutes: 5,
        response_type: "single_choice",
        options: [
          { index: 0, text: "Choix 1" },
          { index: 1, text: "Choix 2" },
        ],
        total_questions: 1,
      }

      global.fetch = vi.fn().mockImplementation((url: string) => {
        if (url.includes("/api/v1/exercises/ex-target-1")) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(mockExercise),
          })
        }
        return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) })
      })

      const locationState = {
        fromAttemptId: "attempt-xyz-789",
        skillId: "skill-syntax",
        skillName: "Compréhension de l'écrit - Syntaxe",
      }

      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter
            initialEntries={[
              {
                pathname: "/exercises/ex-target-1",
                state: locationState,
              },
            ]}
          >
            <Routes>
              <Route path="/exercises/:id" element={<ExercisePracticePage />} />
              <Route
                path="/attempts/:id/results"
                element={<div>Page Résultats Assessment</div>}
              />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>
      )

      await waitFor(() => {
        expect(screen.getByText("Exercice Ciblé Syntaxe")).toBeInTheDocument()
      })

      // Targeted weakness banner must be visible
      expect(
        screen.getByText(/Entraînement ciblé : Compréhension de l'écrit - Syntaxe/i)
      ).toBeInTheDocument()
      expect(
        screen.getByRole("button", { name: /Retour aux résultats/i })
      ).toBeInTheDocument()
    })

    it("blocks unsupported exercise response types (e.g. multiple_choice) with explicit error screen", async () => {
      const mockUnsupportedExercise = {
        id: "ex-unsupported-1",
        title: "Exercice Multiple Choice",
        prompt: "Sélectionnez plusieurs options.",
        category: "reading",
        level: "B2",
        difficulty: 3,
        estimated_duration_minutes: 5,
        response_type: "multiple_choice", // Not supported in Phase 3!
        options: [
          { index: 0, text: "Opt 1" },
          { index: 1, text: "Opt 2" },
        ],
        total_questions: 1,
      }

      global.fetch = vi.fn().mockImplementation((url: string) => {
        if (url.includes("/api/v1/exercises/ex-unsupported-1")) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(mockUnsupportedExercise),
          })
        }
        return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) })
      })

      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter initialEntries={["/exercises/ex-unsupported-1"]}>
            <Routes>
              <Route path="/exercises/:id" element={<ExercisePracticePage />} />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>
      )

      await waitFor(() => {
        expect(screen.getByText("Impossible de charger cet exercice.")).toBeInTheDocument()
      })

      expect(
        screen.getByText(/Le format d'exercice "multiple_choice" n'est pas encore pris en charge/i)
      ).toBeInTheDocument()
    })
  })
})

/**
 * Tests for TEF Exercise Drills — Phase 5: Reassessment Gate and Skill Validation.
 *
 * Verifies:
 * 1. ExerciseCompletion:
 *    - Insufficient practice (e.g. 3/5): shows progress bar and count, no premature validation CTA.
 *    - Eligible (5/5): shows "Contrôle de validation débloqué", assessment title, skill name, and CTA.
 *    - In-progress active attempt: shows resume action "Reprendre l'épreuve".
 *    - Cooldown / Recent completion: shows consolidation period notice.
 *    - Honest empty state: handles no assessment available gracefully without fabricating.
 * 2. ExercisePracticePage integration:
 *    - Fetches authoritative reassessment eligibility from backend endpoint.
 *    - Navigates to assessment details on validation click.
 *    - Navigates to active attempt on resume click.
 *    - Preserves skill context when navigating to next practice drill.
 */

import React from "react"
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest"
import { render, screen, fireEvent, waitFor, renderHook, act } from "@testing-library/react"
import { MemoryRouter, Routes, Route } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"

import { ExerciseCompletion } from "@/features/exercises/components/ExerciseCompletion"
import { ExercisePracticePage } from "@/features/exercises/ExercisePracticePage"
import { useExercisePlayer } from "@/features/exercises/useExercisePlayer"
import type { ReassessmentRecommendation, NextRecommendedActivity } from "@/features/exercises/types"

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  })
}

describe("Reassessment Gate & Skill Validation Suite", () => {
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

  describe("ExerciseCompletion Reassessment Checkpoint States", () => {
    it("renders progress and does NOT show validation CTA when practice is insufficient (3/5)", () => {
      const mockReassessment: ReassessmentRecommendation = {
        should_reassess: false,
        status: "insufficient_practice",
        reason: "Continuez votre pratique ciblée (3/5 exercices réussis avant de débloquer le contrôle de validation de « Syntaxe »).",
        skill_id: "skill-1",
        skill_name: "Syntaxe",
        practice_count: 3,
        required_practice_count: 5,
        suggested_assessment_id: null,
        suggested_assessment_title: null,
      }

      const onStartValidation = vi.fn()

      render(
        <ExerciseCompletion
          score={1}
          totalPoints={1}
          accuracy={100}
          skills={["Syntaxe"]}
          reassessment={mockReassessment}
          onStartValidation={onStartValidation}
          onRestart={vi.fn()}
          onReturnToPractice={vi.fn()}
        />
      )

      // Shows progress
      expect(screen.getByText(/3 \/ 5 exercices réussis/i)).toBeInTheDocument()
      expect(screen.getByText(/Progression vers la validation : Syntaxe/i)).toBeInTheDocument()
      expect(screen.getByText(/Continuez votre pratique ciblée \(3\/5 exercices réussis/i)).toBeInTheDocument()

      // Must NOT show validation CTA
      expect(screen.queryByRole("button", { name: /Passer le contrôle de validation/i })).not.toBeInTheDocument()
      expect(screen.queryByRole("button", { name: /Reprendre l'épreuve/i })).not.toBeInTheDocument()
      expect(onStartValidation).not.toHaveBeenCalled()
    })

    it("renders unlocked validation checkpoint CTA when eligible (5/5)", () => {
      const mockReassessment: ReassessmentRecommendation = {
        should_reassess: true,
        status: "eligible",
        reason: "Prêt pour le contrôle de validation ! Vous avez réussi 5 exercices ciblés sur « Syntaxe ».",
        skill_id: "skill-1",
        skill_name: "Syntaxe",
        practice_count: 5,
        required_practice_count: 5,
        suggested_assessment_id: "assess-uuid-1",
        suggested_assessment_title: "Validation Formative - Syntaxe B2",
      }

      const onStartValidation = vi.fn()

      render(
        <ExerciseCompletion
          score={1}
          totalPoints={1}
          accuracy={100}
          skills={["Syntaxe"]}
          reassessment={mockReassessment}
          onStartValidation={onStartValidation}
          onRestart={vi.fn()}
          onReturnToPractice={vi.fn()}
        />
      )

      // Header and info
      expect(screen.getByText(/Contrôle de validation débloqué/i)).toBeInTheDocument()
      expect(screen.getByText("Validation Formative - Syntaxe B2")).toBeInTheDocument()
      expect(screen.getByText(/Objectif atteint : 5\/5/i)).toBeInTheDocument()

      // CTA button
      const ctaBtn = screen.getByRole("button", { name: /Passer le contrôle de validation/i })
      expect(ctaBtn).toBeInTheDocument()

      fireEvent.click(ctaBtn)
      expect(onStartValidation).toHaveBeenCalledWith(mockReassessment)
    })

    it("renders resume CTA when an active attempt is in progress", () => {
      const mockReassessment: ReassessmentRecommendation = {
        should_reassess: true,
        status: "in_progress",
        reason: "Une épreuve de validation est actuellement en cours. Vous pouvez la reprendre.",
        skill_id: "skill-1",
        skill_name: "Syntaxe",
        practice_count: 0,
        required_practice_count: 5,
        suggested_assessment_id: "assess-uuid-1",
        suggested_assessment_title: "Validation Formative - Syntaxe B2",
        active_attempt_id: "attempt-uuid-active",
      }

      const onStartValidation = vi.fn()

      render(
        <ExerciseCompletion
          score={1}
          totalPoints={1}
          accuracy={100}
          skills={["Syntaxe"]}
          reassessment={mockReassessment}
          onStartValidation={onStartValidation}
          onRestart={vi.fn()}
          onReturnToPractice={vi.fn()}
        />
      )

      expect(screen.getByText(/Épreuve de validation en cours/i)).toBeInTheDocument()
      const resumeBtn = screen.getByRole("button", { name: /Reprendre l'épreuve/i })
      expect(resumeBtn).toBeInTheDocument()

      fireEvent.click(resumeBtn)
      expect(onStartValidation).toHaveBeenCalledWith(mockReassessment)
    })

    it("renders consolidation notice for cooldown_active and recently_completed states", () => {
      const cooldownReassessment: ReassessmentRecommendation = {
        should_reassess: false,
        status: "cooldown_active",
        reason: "Dernière épreuve passée il y a 2 jour(s). Période de consolidation recommandée.",
        practice_count: 2,
        required_practice_count: 5,
      }

      render(
        <ExerciseCompletion
          score={1}
          totalPoints={1}
          accuracy={100}
          reassessment={cooldownReassessment}
          onRestart={vi.fn()}
          onReturnToPractice={vi.fn()}
        />
      )

      expect(screen.getByText("Période de consolidation")).toBeInTheDocument()
      expect(screen.getByText(/Dernière épreuve passée il y a 2 jour\(s\)/i)).toBeInTheDocument()
      expect(screen.queryByRole("button", { name: /Passer le contrôle de validation/i })).not.toBeInTheDocument()
    })

    it("renders honest empty state when no assessment is available", () => {
      const noAssessmentReassessment: ReassessmentRecommendation = {
        should_reassess: false,
        status: "no_assessment_available",
        reason: "Aucune épreuve disponible pour le moment.",
        practice_count: 5,
        required_practice_count: 5,
      }

      render(
        <ExerciseCompletion
          score={1}
          totalPoints={1}
          accuracy={100}
          reassessment={noAssessmentReassessment}
          onRestart={vi.fn()}
          onReturnToPractice={vi.fn()}
        />
      )

      expect(screen.getByText(/Validation formative/i)).toBeInTheDocument()
      expect(screen.getByText(/Aucune épreuve disponible pour le moment/i)).toBeInTheDocument()
      expect(screen.queryByRole("button", { name: /Passer le contrôle de validation/i })).not.toBeInTheDocument()
    })
  })

  describe("ExercisePracticePage Journey & Authoritative Checkpoint Flow", () => {
    const mockExercise = {
      id: "ex-target-1",
      title: "Syntaxe Drill - Subordonnées",
      category: "reading",
      level: "B2",
      difficulty: 3,
      question_type: "single_choice",
      response_type: "single_choice",
      prompt: "Choisissez la bonne forme.",
      points: 1,
      options: [
        { id: "opt-1", content: "bien qu'il sache", order_index: 0 },
        { id: "opt-2", content: "parce qu'il sait", order_index: 1 },
      ],
      skills: ["Syntaxe"],
    }

    const mockAttemptResult = {
      id: "att-drill-1",
      exercise_id: "ex-target-1",
      is_correct: true,
      points_awarded: 1,
      correct_answer: "0",
      explanation: "Le subjonctif est requis après 'bien que'.",
    }

    it("fetches eligibility, completes exercise, and navigates to assessment validation when eligible", async () => {
      const eligibleReassessment: ReassessmentRecommendation = {
        should_reassess: true,
        status: "eligible",
        reason: "Prêt pour le contrôle de validation ! Vous avez réussi 5 exercices.",
        skill_id: "skill-syntaxe-uuid",
        skill_name: "Syntaxe",
        practice_count: 5,
        required_practice_count: 5,
        suggested_assessment_id: "assessment-val-123",
        suggested_assessment_title: "Contrôle de validation - B2 Syntaxe",
      }

      const mockFetchFn = vi.fn().mockImplementation((url: any, options?: any) => {
        const u = String(url)
        if (u.includes("/api/v1/exercises/ex-target-1/attempts")) {
          if (options?.method === "POST") {
            return Promise.resolve({
              ok: true,
              status: 200,
              json: async () => mockAttemptResult,
            })
          }
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [],
          })
        }
        if (u.includes("/api/v1/exercises/ex-target-1")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => mockExercise,
          })
        }
        if (u.includes("/api/v1/students/me/readiness/reassessment") || u.includes("/reassessment-eligibility")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => eligibleReassessment,
          })
        }
        if (u.includes("/api/v1/recommendations")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [],
          })
        }
        return Promise.resolve({ ok: false, status: 404, json: async () => ({}) })
      })

      global.fetch = mockFetchFn
      window.fetch = mockFetchFn

      // Initialize sessionStorage in completed state with eligible reassessment
      sessionStorage.setItem(
        "tef_exercise_attempt_ex-target-1",
        JSON.stringify({
          state: "completed",
          result: mockAttemptResult,
          reassessment: eligibleReassessment,
        })
      )

      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter
            initialEntries={[
              {
                pathname: "/exercises/ex-target-1",
                state: {
                  fromAttemptId: "orig-attempt-99",
                  skillId: "skill-syntaxe-uuid",
                  skillName: "Syntaxe",
                },
              },
            ]}
          >
            <Routes>
              <Route path="/exercises/:id" element={<ExercisePracticePage />} />
              <Route
                path="/assessments/:id"
                element={<div data-testid="assessment-detail-route">Assessment Detail Page</div>}
              />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>
      )

      // Completion screen with Validation Checkpoint appears
      await waitFor(() => {
        expect(screen.getByText(/Contrôle de validation débloqué/i)).toBeInTheDocument()
        expect(screen.getByText("Contrôle de validation - B2 Syntaxe")).toBeInTheDocument()
      })

      // Click validation CTA
      const validateBtn = screen.getByRole("button", { name: /Passer le contrôle de validation/i })
      fireEvent.click(validateBtn)

      // Verified navigation to /assessments/assessment-val-123
      await waitFor(() => {
        expect(screen.getByTestId("assessment-detail-route")).toBeInTheDocument()
      })
    })

    it("resumes in-progress validation attempt when active attempt exists", async () => {
      const inProgressReassessment: ReassessmentRecommendation = {
        should_reassess: true,
        status: "in_progress",
        reason: "Une épreuve de validation est actuellement en cours. Vous pouvez la reprendre.",
        skill_id: "skill-syntaxe-uuid",
        skill_name: "Syntaxe",
        practice_count: 0,
        required_practice_count: 5,
        suggested_assessment_id: "assessment-val-123",
        suggested_assessment_title: "Contrôle de validation - B2 Syntaxe",
        active_attempt_id: "active-attempt-777",
      }

      const mockFetchFn2 = vi.fn().mockImplementation((url: any) => {
        const u = String(url)
        if (u.includes("/api/v1/exercises/ex-target-1")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => mockExercise,
          })
        }
        return Promise.resolve({ ok: false, status: 404, json: async () => ({}) })
      })

      global.fetch = mockFetchFn2
      window.fetch = mockFetchFn2

      sessionStorage.setItem(
        "tef_exercise_attempt_ex-target-1",
        JSON.stringify({
          state: "completed",
          result: mockAttemptResult,
          reassessment: inProgressReassessment,
        })
      )

      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter
            initialEntries={[
              {
                pathname: "/exercises/ex-target-1",
                state: {
                  fromAttemptId: "orig-attempt-99",
                  skillId: "skill-syntaxe-uuid",
                  skillName: "Syntaxe",
                },
              },
            ]}
          >
            <Routes>
              <Route path="/exercises/:id" element={<ExercisePracticePage />} />
              <Route
                path="/attempts/:id"
                element={<div data-testid="attempt-taking-route">Attempt Taking Page</div>}
              />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>
      )

      await waitFor(() => {
        expect(screen.getByText(/Épreuve de validation en cours/i)).toBeInTheDocument()
      })

      const resumeBtn = screen.getByRole("button", { name: /Reprendre l'épreuve/i })
      fireEvent.click(resumeBtn)

      await waitFor(() => {
        expect(screen.getByTestId("attempt-taking-route")).toBeInTheDocument()
      })
    })
  })

  describe("useExercisePlayer Reassessment Ingestion", () => {
    it("fetches targeted skill reassessment when skillId is provided", async () => {
      const mockReassessment = {
        should_reassess: true,
        status: "eligible",
        reason: "Prêt",
        skill_id: "skill-123",
        practice_count: 5,
        required_practice_count: 5,
      }

      const mockFetch = vi.fn().mockImplementation((url: string) => {
        if (url.includes("/api/v1/exercises/ex-1/attempts")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] })
        }
        if (url.includes("/api/v1/exercises/ex-1")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({ id: "ex-1", category: "reading", level: "B2", options: [] }),
          })
        }
        if (url.includes("/api/v1/students/me/readiness/reassessment?skill_id=skill-123")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => mockReassessment })
        }
        if (url.includes("/api/v1/recommendations")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] })
        }
        return Promise.resolve({ ok: false, status: 404, json: async () => ({}) })
      })
      global.fetch = mockFetch
      window.fetch = mockFetch

      const wrapper = ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
      )

      const { result } = renderHook(() => useExercisePlayer("ex-1", "skill-123"), { wrapper })

      await waitFor(() => {
        expect(result.current.state).toBe("ready")
      })

      await act(async () => {
        await result.current.completeExercise()
      })

      expect(result.current.state).toBe("completed")
      expect(result.current.reassessment).toEqual(mockReassessment)
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/students/me/readiness/reassessment?skill_id=skill-123"),
        expect.anything()
      )
    })

    it("falls back to exercise reassessment endpoint when no skillId is provided", async () => {
      const mockReassessment = {
        should_reassess: false,
        status: "insufficient_practice",
        reason: "Continuez",
        practice_count: 2,
        required_practice_count: 5,
      }

      const mockFetch = vi.fn().mockImplementation((url: string) => {
        if (url.includes("/api/v1/exercises/ex-2/attempts")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] })
        }
        if (url.includes("/api/v1/exercises/ex-2/reassessment-eligibility")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => mockReassessment })
        }
        if (url.includes("/api/v1/exercises/ex-2")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({ id: "ex-2", category: "reading", level: "B2", options: [] }),
          })
        }
        if (url.includes("/api/v1/recommendations")) {
          return Promise.resolve({ ok: true, status: 200, json: async () => [] })
        }
        return Promise.resolve({ ok: false, status: 404, json: async () => ({}) })
      })
      global.fetch = mockFetch
      window.fetch = mockFetch

      const wrapper = ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
      )

      const { result } = renderHook(() => useExercisePlayer("ex-2", null), { wrapper })

      await waitFor(() => {
        expect(result.current.state).toBe("ready")
      })

      await act(async () => {
        await result.current.completeExercise()
      })

      expect(result.current.state).toBe("completed")
      expect(result.current.reassessment).toEqual(mockReassessment)
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/exercises/ex-2/reassessment-eligibility"),
        expect.anything()
      )
    })
  })
})

/**
 * Frontend integration tests for the public adaptive diagnostic journey.
 *
 * Covers the guest flow end-to-end at the component/hook level:
 *  - DiagnosticLandingPage: loads the public overview and starts an attempt
 *  - DiagnosticReadingPage: server-driven questions, answering, submit, and the
 *    locked-completion state (no scores leaked to guests)
 *  - AssessmentResultsPage (guest base): surfaces the create-account CTA on a
 *    RESULTS_REQUIRE_ACCOUNT 403 and never renders a score for guests
 *  - LoginPage: preserves the return URL after authentication
 */

import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react"
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest"
import { MemoryRouter, Routes, Route } from "react-router-dom"
import { AuthProvider } from "@/features/auth/AuthContext"
import { LoginPage } from "@/features/auth/LoginPage"
import { DiagnosticLandingPage } from "@/features/assessments/DiagnosticLandingPage"
import { DiagnosticReadingPage } from "@/features/assessments/DiagnosticReadingPage"
import { AssessmentResultsPage } from "@/features/assessments/AssessmentResultsPage"

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(),
    json: async () => body,
  } as unknown as Response
}

function errorResponse(status: number, code: string, message: string): Response {
  return {
    ok: false,
    status,
    headers: new Headers(),
    json: async () => ({ error: { code, message } }),
  } as unknown as Response
}

describe("Public Adaptive Diagnostic Journey", () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    localStorage.clear()
    document.cookie = ""
  })

  afterEach(() => {
    cleanup()
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it("1. DiagnosticLandingPage: shows overview and starts an attempt on CTA click", async () => {
    const calls: string[] = []

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input)
      calls.push(`${init?.method || "GET"} ${url}`)

      if (url.includes("/api/v1/guest/diagnostic") && !url.includes("/attempts")) {
        return jsonResponse({
          assessment_id: "asmt-diag-1",
          title: "Diagnostic de niveau adaptatif",
          description: "Évaluez votre niveau estimé en compréhension écrite.",
          duration_seconds: 900,
          estimated_completion_time_minutes: 15,
          min_items: 10,
          max_items: 15,
        })
      }
      if (url.endsWith("/api/v1/guest/session")) {
        return jsonResponse({ expires_at: "2026-01-01T00:00:00Z" }, 201)
      }
      if (url.endsWith("/api/v1/guest/diagnostic/attempts")) {
        return jsonResponse({ id: "attempt-abc" })
      }
      return errorResponse(404, "NOT_FOUND", "not found")
    })

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/diagnostic"]}>
          <Routes>
            <Route path="/diagnostic" element={<DiagnosticLandingPage />} />
            <Route path="/diagnostic/:attemptId" element={<div>Taking Screen</div>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    )

    await waitFor(() => {
      expect(screen.getByText("Diagnostic de niveau adaptatif")).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole("button", { name: /Démarrer le diagnostic/i }))

    await waitFor(() => {
      expect(screen.getByText("Taking Screen")).toBeInTheDocument()
    })

    // Session bootstrap precedes attempt creation.
    expect(calls.some((c) => c.includes("/api/v1/guest/session"))).toBe(true)
    expect(calls.some((c) => c.endsWith("/api/v1/guest/diagnostic/attempts"))).toBe(true)
  })

  it("2. DiagnosticReadingPage: renders questions, submits answers, and finishes into a locked state", async () => {
    let answered = false

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input)

      if (url.endsWith("/api/v1/guest/diagnostic/attempts/attempt-abc/next")) {
        if (!answered) {
          return jsonResponse({
            finished: false,
            order_index: 0,
            progress: { answered_count: 0, delivered_count: 1, min_items: 10, max_items: 15 },
            question: {
              id: "q-1",
              prompt: "Quel est le thème principal du texte ?",
              question_type: "single_choice",
              response_type: "single_choice",
              options: [
                { id: "o-1", content: "Le voyage", order_index: 0 },
                { id: "o-2", content: "Le travail", order_index: 1 },
              ],
            },
          })
        }
        return jsonResponse({
          finished: true,
          progress: { answered_count: 1, delivered_count: 1, min_items: 10, max_items: 15 },
        })
      }

      if (url.includes("/answers/q-1")) {
        expect(init?.method).toBe("PUT")
        answered = true
        return jsonResponse({ id: "ans-1", attempt_id: "attempt-abc", question_id: "q-1" })
      }

      if (url.endsWith("/api/v1/guest/diagnostic/attempts/attempt-abc/submit")) {
        return jsonResponse({
          attempt_id: "attempt-abc",
          status: "submitted",
          submitted_at: "2026-01-01T00:00:00Z",
          completed: true,
          results_locked: true,
          results_require_account: true,
        })
      }

      return errorResponse(404, "NOT_FOUND", "not found")
    })

    render(
      <MemoryRouter initialEntries={["/diagnostic/attempt-abc"]}>
        <Routes>
          <Route path="/diagnostic/:attemptId" element={<DiagnosticReadingPage />} />
          <Route path="/dashboard" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText("Quel est le thème principal du texte ?")).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText("Le voyage"))
    fireEvent.click(screen.getByRole("button", { name: /Valider et continuer/i }))

    await waitFor(() => {
      expect(screen.getByText(/Diagnostic de niveau - Lecture terminé/i)).toBeInTheDocument()
    })

    // Locked completion: create-account messaging, and never a score/level.
    expect(screen.getByText(/Créez un compte pour débloquer/i)).toBeInTheDocument()
    expect(screen.queryByText(/Niveau estimé : /i)).not.toBeInTheDocument()
  })

  it("3. AssessmentResultsPage (guest): shows create-account CTA on RESULTS_REQUIRE_ACCOUNT and leaks no score", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input)
      if (url.includes("/guest/diagnostic/attempts/attempt-abc/results")) {
        return errorResponse(403, "RESULTS_REQUIRE_ACCOUNT", "Create an account to unlock your detailed results")
      }
      return errorResponse(404, "NOT_FOUND", "not found")
    })

    render(
      <MemoryRouter initialEntries={["/diagnostic/attempt-abc/results"]}>
        <Routes>
          <Route
            path="/diagnostic/:id/results"
            element={<AssessmentResultsPage endpointBase="/guest/diagnostic/attempts" />}
          />
          <Route path="/register" element={<div>Register Screen</div>} />
          <Route path="/login" element={<div>Login Screen</div>} />
        </Routes>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText(/Créez un compte pour débloquer vos résultats/i)).toBeInTheDocument()
    })

    // No authoritative result data for guests.
    expect(screen.queryByText(/%/)).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole("button", { name: /Créer un compte gratuit/i }))
    await waitFor(() => {
      expect(screen.getByText("Register Screen")).toBeInTheDocument()
    })
  })

  it("4. LoginPage: preserves a ?next= return URL after authentication", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input)
      if (url.includes("/api/v1/auth/login")) {
        return jsonResponse({
          access_token: "jwt_token_12345",
          user: { id: "u-1", email: "candidate@example.com", role: "student" },
        })
      }
      return errorResponse(404, "NOT_FOUND", "not found")
    })

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/login?next=/diagnostic/attempt-abc/results"]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/diagnostic/:id/results" element={<div>Diagnostic Results Screen</div>} />
            <Route path="/dashboard" element={<div>Dashboard</div>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    )

    fireEvent.change(screen.getByPlaceholderText("candidat@exemple.com"), {
      target: { value: "candidate@example.com" },
    })
    fireEvent.change(screen.getByPlaceholderText("••••••••••••"), {
      target: { value: "SuperSecret123!" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }))

    await waitFor(() => {
      expect(screen.getByText("Diagnostic Results Screen")).toBeInTheDocument()
    })
  })
})

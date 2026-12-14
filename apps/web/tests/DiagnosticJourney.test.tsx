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

import {
  render as testingRender,
  screen,
  fireEvent,
  waitFor,
  cleanup,
  within,
} from "@testing-library/react";
import type { ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { AuthProvider } from "@/features/auth/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";
import { DiagnosticLandingPage } from "@/features/assessments/DiagnosticLandingPage";
import { DiagnosticReadingPage } from "@/features/assessments/DiagnosticReadingPage";
import { DiagnosticResultsPage } from "@/features/assessments/DiagnosticResultsPage";

function render(ui: ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return testingRender(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
  );
}

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(),
    json: async () => body,
  } as unknown as Response;
}

function errorResponse(
  status: number,
  code: string,
  message: string,
): Response {
  return {
    ok: false,
    status,
    headers: new Headers(),
    json: async () => ({ error: { code, message } }),
  } as unknown as Response;
}

function takingScreen() {
  return (
    <MemoryRouter initialEntries={["/diagnostic/attempt-abc"]}>
      <Routes>
        <Route
          path="/diagnostic/:attemptId"
          element={<DiagnosticReadingPage />}
        />
      </Routes>
    </MemoryRouter>
  );
}

function nextQuestion(index: number) {
  return {
    finished: false,
    order_index: index,
    progress: {
      answered_count: index,
      delivered_count: index + 1,
      min_items: 10,
      max_items: 15,
    },
    question: {
      id: `q-${index}`,
      prompt: `Question ${index}`,
      options: [
        { id: `yes-${index}`, content: `Choix A ${index}`, order_index: 0 },
        { id: `no-${index}`, content: `Choix B ${index}`, order_index: 1 },
      ],
    },
  };
}

describe("Public Adaptive Diagnostic Journey", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    document.cookie = "";
  });

  afterEach(() => {
    cleanup();
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("waits for a readable illustration and allows retry after an image failure", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).includes("/assets"))
        return jsonResponse({
          items: [
            {
              path: "assets/notice.svg",
              url: "https://assets.example.test/notice.svg",
              media_type: "image/svg+xml",
            },
          ],
          total: 1,
        });
      return jsonResponse({
        ...nextQuestion(0),
        question: {
          ...nextQuestion(0).question,
          stimulus: {
            id: "doc-1",
            title: "Conditions",
            student_presentation: {
              version: "tef.stimulus.presentation.v1.0.0",
              format: "GFM",
              document_type: "SERVICE_NOTICE",
              markdown: "![Conditions](assets/notice.svg)",
              source_block_ids: [],
              gap_tokens: [],
              asset_refs: [{ id: "notice", revision: 1 }],
              data_basis: "SOURCE_TEXT",
            },
          },
        },
      });
    });
    render(takingScreen());
    const image = await screen.findByRole("img", { name: "Conditions" });
    expect(
      screen
        .getAllByRole("radio")
        .every((radio) => radio.hasAttribute("disabled")),
    ).toBe(true);
    fireEvent.error(image);
    expect(
      await screen.findByText("Illustration indisponible"),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    fireEvent.load(await screen.findByRole("img", { name: "Conditions" }));
    await waitFor(() =>
      expect(
        screen
          .getAllByRole("radio")
          .every((radio) => !radio.hasAttribute("disabled")),
      ).toBe(true),
    );
  });

  it("does not carry the previous question's selection into the next question", async () => {
    let index = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/next")) return jsonResponse(nextQuestion(index));
      if (url.includes("/answers/")) {
        index = 1;
        return jsonResponse({});
      }
      return errorResponse(404, "NOT_FOUND", "not found");
    });
    render(takingScreen());
    fireEvent.click(await screen.findByText("Choix A 0"));
    fireEvent.click(
      screen.getByRole("button", { name: /Valider et continuer/i }),
    );
    await screen.findByText("Choix A 1");
    expect(
      screen.getByRole("button", { name: /Valider et continuer/i }),
    ).toBeDisabled();
    expect(
      screen
        .getAllByRole("radio")
        .every((radio) => radio.getAttribute("aria-checked") === "false"),
    ).toBe(true);
  });

  it("retries loading after a saved answer without submitting it twice", async () => {
    let answers = 0;
    let nextCalls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/next")) {
        nextCalls += 1;
        if (nextCalls === 2) throw new TypeError("Network failure");
        return jsonResponse(nextQuestion(nextCalls === 1 ? 0 : 1));
      }
      if (url.includes("/answers/")) {
        answers += 1;
        return jsonResponse({});
      }
      return errorResponse(404, "NOT_FOUND", "not found");
    });
    render(takingScreen());
    fireEvent.click(await screen.findByText("Choix A 0"));
    fireEvent.click(
      screen.getByRole("button", { name: /Valider et continuer/i }),
    );
    await screen.findByText("Réponse sauvegardée, chargement interrompu");
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    await screen.findByText("Choix A 1");
    expect(answers).toBe(1);
  });

  it("renders the reading document and sanitizes embedded HTML", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        ...nextQuestion(0),
        question: {
          ...nextQuestion(0).question,
          stimulus: {
            id: "doc-1",
            title: "Avis de livraison",
            content_text:
              "Votre colis est disponible jusqu’au vendredi.\n\n<script>alert('unsafe')</script>",
          },
        },
      }),
    );
    render(takingScreen());
    expect(
      await screen.findByRole("article", { name: "Document de lecture" }),
    ).toHaveTextContent("Votre colis est disponible jusqu’au vendredi.");
    expect(document.querySelector("script")).toBeNull();
  });

  it("can retry a failed finalization instead of leaving the student on a spinner", async () => {
    let submits = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).endsWith("/next"))
        return jsonResponse({
          finished: true,
          progress: {
            answered_count: 10,
            delivered_count: 10,
            min_items: 10,
            max_items: 15,
          },
        });
      submits += 1;
      if (submits === 1) throw new TypeError("Network failure");
      return jsonResponse({
        attempt_id: "attempt-abc",
        status: "submitted",
        completed: true,
        results_locked: true,
        results_require_account: true,
      });
    });
    render(takingScreen());
    fireEvent.click(await screen.findByRole("button", { name: "Réessayer" }));
    expect(
      await screen.findByText("Diagnostic de niveau - Lecture terminé"),
    ).toBeInTheDocument();
    expect(submits).toBe(2);
  });

  it("offers the persisted attempt on the landing page without creating another one", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        assessment_id: "assessment-1",
        title: "Diagnostic de lecture",
        estimated_completion_time_minutes: 15,
        min_items: 10,
        max_items: 15,
        active_attempt_id: "persisted",
      }),
    );
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/diagnostic"]}>
          <Routes>
            <Route path="/diagnostic" element={<DiagnosticLandingPage />} />
            <Route
              path="/diagnostic/persisted"
              element={<div>Attempt resumed</div>}
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Reprendre mon diagnostic" }),
    );
    expect(await screen.findByText("Attempt resumed")).toBeInTheDocument();
    expect(
      fetch.mock.calls.every(
        ([, init]) => !init?.method || init.method === "GET",
      ),
    ).toBe(true);
  });

  it("shows an incomplete outcome without inviting the guest to unlock an estimated level", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).endsWith("/next")
        ? jsonResponse({
            finished: true,
            progress: {
              answered_count: 2,
              delivered_count: 2,
              min_items: 10,
              max_items: 15,
            },
          })
        : jsonResponse({
            attempt_id: "attempt-abc",
            status: "abandoned",
            completed: false,
            results_locked: true,
            results_require_account: true,
          }),
    );
    render(takingScreen());
    expect(await screen.findByText("Diagnostic incomplet")).toBeInTheDocument();
    expect(
      screen.queryByText(/Créez un compte pour débloquer/i),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Revenir au diagnostic" }),
    ).toHaveAttribute("href", "/diagnostic");
  });

  it("1. DiagnosticLandingPage: shows overview and starts an attempt on CTA click", async () => {
    const calls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      calls.push(`${init?.method || "GET"} ${url}`);

      if (
        url.includes("/api/v1/guest/diagnostic") &&
        !url.includes("/attempts")
      ) {
        return jsonResponse({
          assessment_id: "asmt-diag-1",
          title: "Diagnostic de niveau adaptatif",
          description: "Évaluez votre niveau estimé en compréhension écrite.",
          duration_seconds: 900,
          estimated_completion_time_minutes: 15,
          min_items: 10,
          max_items: 15,
        });
      }
      if (url.endsWith("/api/v1/guest/session")) {
        return jsonResponse({ expires_at: "2026-01-01T00:00:00Z" }, 201);
      }
      if (url.endsWith("/api/v1/guest/diagnostic/attempts")) {
        return jsonResponse({ id: "attempt-abc" });
      }
      return errorResponse(404, "NOT_FOUND", "not found");
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/diagnostic"]}>
          <Routes>
            <Route path="/diagnostic" element={<DiagnosticLandingPage />} />
            <Route
              path="/diagnostic/:attemptId"
              element={<div>Taking Screen</div>}
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByText("Diagnostic de niveau adaptatif"),
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Démarrer le diagnostic/i }),
    );

    await waitFor(() => {
      expect(screen.getByText("Taking Screen")).toBeInTheDocument();
    });

    // Session bootstrap precedes attempt creation.
    expect(calls.some((c) => c.includes("/api/v1/guest/session"))).toBe(true);
    expect(
      calls.some((c) => c.endsWith("/api/v1/guest/diagnostic/attempts")),
    ).toBe(true);
  });

  it("2. DiagnosticReadingPage: renders questions, submits answers, and finishes into a locked state", async () => {
    let answered = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);

      if (url.endsWith("/api/v1/guest/diagnostic/attempts/attempt-abc/next")) {
        if (!answered) {
          return jsonResponse({
            finished: false,
            order_index: 0,
            progress: {
              answered_count: 0,
              delivered_count: 1,
              min_items: 10,
              max_items: 15,
            },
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
          });
        }
        return jsonResponse({
          finished: true,
          progress: {
            answered_count: 1,
            delivered_count: 1,
            min_items: 10,
            max_items: 15,
          },
        });
      }

      if (url.includes("/answers/q-1")) {
        expect(init?.method).toBe("PUT");
        answered = true;
        return jsonResponse({
          id: "ans-1",
          attempt_id: "attempt-abc",
          question_id: "q-1",
        });
      }

      if (
        url.endsWith("/api/v1/guest/diagnostic/attempts/attempt-abc/submit")
      ) {
        return jsonResponse({
          attempt_id: "attempt-abc",
          status: "submitted",
          submitted_at: "2026-01-01T00:00:00Z",
          completed: true,
          results_locked: true,
          results_require_account: true,
        });
      }

      return errorResponse(404, "NOT_FOUND", "not found");
    });

    render(
      <MemoryRouter initialEntries={["/diagnostic/attempt-abc"]}>
        <Routes>
          <Route
            path="/diagnostic/:attemptId"
            element={<DiagnosticReadingPage />}
          />
          <Route path="/dashboard" element={<div>Dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByText("Quel est le thème principal du texte ?"),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Le voyage"));
    fireEvent.click(
      screen.getByRole("button", { name: /Valider et continuer/i }),
    );

    await waitFor(() => {
      expect(
        screen.getByText(/Diagnostic de niveau - Lecture terminé/i),
      ).toBeInTheDocument();
    });

    // Locked completion: create-account messaging, and never a score/level.
    expect(
      screen.getByText(/Créez un compte pour débloquer/i),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Niveau estimé : /i)).not.toBeInTheDocument();
  });

  it("3. AssessmentResultsPage (guest): shows create-account CTA on RESULTS_REQUIRE_ACCOUNT and leaks no score", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/guest/diagnostic/attempts/attempt-abc/results")) {
        return errorResponse(
          403,
          "RESULTS_REQUIRE_ACCOUNT",
          "Create an account to unlock your detailed results",
        );
      }
      return errorResponse(404, "NOT_FOUND", "not found");
    });

    render(
      <MemoryRouter initialEntries={["/diagnostic/attempt-abc/results"]}>
        <Routes>
          <Route
            path="/diagnostic/:id/results"
            element={
              <AuthProvider>
                <DiagnosticResultsPage />
              </AuthProvider>
            }
          />
          <Route path="/register" element={<div>Register Screen</div>} />
          <Route path="/login" element={<div>Login Screen</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByText(/Créez un compte pour débloquer vos résultats/i),
      ).toBeInTheDocument();
    });

    // No authoritative result data for guests.
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("link", { name: /Créer un compte gratuit/i }),
    );
    await waitFor(() => {
      expect(screen.getByText("Register Screen")).toBeInTheDocument();
    });
  });

  it("4. LoginPage: preserves a ?next= return URL after authentication", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/v1/auth/login")) {
        return jsonResponse({
          access_token: "jwt_token_12345",
          user: { id: "u-1", email: "candidate@example.com", role: "student" },
        });
      }
      return errorResponse(404, "NOT_FOUND", "not found");
    });

    render(
      <AuthProvider>
        <MemoryRouter
          initialEntries={["/login?next=/diagnostic/attempt-abc/results"]}
        >
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/diagnostic/:id/results"
              element={<div>Diagnostic Results Screen</div>}
            />
            <Route path="/dashboard" element={<div>Dashboard</div>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Adresse courriel"), {
      target: { value: "candidate@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: "SuperSecret123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));

    await waitFor(() => {
      expect(screen.getByText("Diagnostic Results Screen")).toBeInTheDocument();
    });
  });
});

it("confirms a cloze exercise together and retries only answers the server still needs", async () => {
  const saved: Record<string, string> = {};
  const writes: string[] = [];
  let nextCalls = 0;
  const documents = [
    {
      id: "cloze-document",
      title: "Texte commun",
      content_text: "Un texte avec les blancs [1] et [2].",
    },
  ];
  const questions = [0, 1].map((index) => ({
    ...nextQuestion(index).question,
    documents,
    document_group_id: "transport",
    question_set_id: "gaps:exercise",
  }));
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/next")) {
      nextCalls += 1;
      if (Object.keys(saved).length === 2) return jsonResponse(nextQuestion(2));
      return jsonResponse({
        ...nextQuestion(0),
        question: questions.find((q) => !saved[q.id]),
        questions,
        saved_answers: saved,
      });
    }
    if (url.includes("/answers/")) {
      const id = url.split("/").at(-1)!;
      writes.push(id);
      if (id === "q-1" && writes.length === 2) throw new TypeError("Network failure");
      saved[id] = JSON.parse(init?.body as string).selected_option_id;
      return jsonResponse({});
    }
    return errorResponse(404, "NOT_FOUND", "not found");
  });
  render(takingScreen());
  await screen.findByText("Question 0");
  expect(screen.getByText("Question 1")).toBeInTheDocument();
  expect(screen.getAllByRole("article")).toHaveLength(1);
  const first = within(screen.getByRole("radiogroup", { name: "Question 0" }));
  const second = within(screen.getByRole("radiogroup", { name: "Question 1" }));
  const firstChoice = first.getByRole("radio", { name: /Choix A 0/ });
  const secondChoice = second.getByRole("radio", { name: /Choix B 1/ });
  const confirm = screen.getByRole("button", { name: "Valider et continuer" });
  await waitFor(() => expect(secondChoice).toBeEnabled());
  fireEvent.click(secondChoice);
  expect(confirm).toBeDisabled();
  expect(writes).toEqual([]);
  fireEvent.click(firstChoice);
  expect(confirm).toBeEnabled();
  fireEvent.click(confirm);
  await screen.findByText("Connexion interrompue");
  expect(saved).toEqual({ "q-0": "yes-0" });
  expect(nextCalls).toBe(1);

  fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
  await screen.findByText("Réponse sauvegardée.");
  await waitFor(() => expect(confirm).toBeEnabled());
  expect(firstChoice).toBeChecked();
  expect(firstChoice).toBeDisabled();
  expect(secondChoice).toBeChecked();
  fireEvent.click(confirm);
  await screen.findByRole("radiogroup", { name: "Question 2" });
  expect(writes).toEqual(["q-0", "q-1", "q-1"]);
  expect(saved).toEqual({ "q-0": "yes-0", "q-1": "no-1" });
  expect(nextCalls).toBe(3);
});

it("shows only the current independent question with all four comparison documents", async () => {
  const saved: Record<string, string> = {};
  const documents = "ABCD"
    .split("")
    .map((letter) => ({
      id: `doc-${letter}`,
      title: `Graph ${letter}`,
      content_text: `Graph description ${letter}`,
    }));
  const questions = [0, 1].map((index) => ({
    ...nextQuestion(index).question,
    documents,
    document_group_id: "shared-document-group",
  }));
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/next"))
      return jsonResponse({
        ...nextQuestion(Object.keys(saved).length),
        question: questions.find((q) => !saved[q.id]),
        questions,
        saved_answers: saved,
      });
    if (url.includes("/answers/")) {
      saved[url.split("/").at(-1)!] = JSON.parse(
        init?.body as string,
      ).selected_option_id;
      return jsonResponse({});
    }
    return errorResponse(404, "NOT_FOUND", "not found");
  });
  render(takingScreen());
  await screen.findByText("Question 0");
  expect(screen.queryByText("Question 1")).not.toBeInTheDocument();
  expect(screen.getAllByRole("article")).toHaveLength(4);
  await waitFor(() =>
    expect(screen.getByRole("radio", { name: /Choix B 0/ })).toBeEnabled(),
  );
  fireEvent.click(screen.getByRole("radio", { name: /Choix B 0/ }));
  fireEvent.click(screen.getByRole("button", { name: "Valider et continuer" }));
  await screen.findByText("Question 1");
  expect(screen.queryByText("Question 0")).not.toBeInTheDocument();
  expect(screen.getAllByRole("radiogroup")).toHaveLength(1);
  expect(screen.getAllByRole("article")).toHaveLength(4);
  expect(screen.getByRole("radio", { name: /Choix B 1/ })).not.toBeChecked();
});

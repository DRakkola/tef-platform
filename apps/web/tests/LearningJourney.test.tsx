import {
  cleanup,
  render,
  screen,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { TodayPage } from "@/features/learning/TodayPage";
import {
  StartPracticePage,
  PracticeSessionPage,
} from "@/features/learning/PracticePages";
import { LearningOnboardingPage } from "@/features/learning/OnboardingPage";
import { PracticeCorrectionPage } from "@/features/learning/PracticeCorrectionPage";
import { LearningProgressPage } from "@/features/learning/ProgressPage";
import { FeedbackCard } from "@/features/learning/FeedbackCard";
import { ReferralPage } from "@/features/learning/ReferralPage";
import { ids, access, journey, session } from "./fixtures/learningJourney";
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
function show(element: React.ReactNode, path = "/dashboard", pattern = path) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={pattern} element={element} />
          <Route
            path="/practice/sessions/:id"
            element={<div>Session démarrée</div>}
          />
          <Route
            path="/dashboard-done"
            element={<div>Objectif enregistré</div>}
          />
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
  localStorage.clear();
  sessionStorage.clear();
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    json({ items: [], total: 0 }),
  );
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});
describe("Complete student learning journey", () => {
  it("uses the scoped comparison and keeps the practice skill from the progress URL", async () => {
    vi.mocked(fetch).mockImplementation(async (input) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname.endsWith("/journey")) return json(journey);
      if (url.pathname.endsWith("/practice/catalog/skills")) {
        return json({ items: [{ id: ids.exercise, name: "Repérer les délais" }], total: 1, page: 1, page_size: 50 });
      }
      if (url.pathname.endsWith("/evidence")) {
        expect(url.searchParams.get("skill_id")).toBe(ids.exercise);
        expect(url.searchParams.get("range")).toBe("30d");
        expect(url.searchParams.get("page")).toBe("2");
        return json({
          items: [],
          total: 20,
          page: 2,
          page_size: 20,
          comparison: { trend: "improving", previous_accuracy: 62, recent_accuracy: 80, fresh_observations: 8 },
        });
      }
      return json({ items: [], total: 0 });
    });
    show(
      <LearningProgressPage />,
      `/progress?modality=reading&skill_id=${ids.exercise}&range=30d&page=2`,
      "/progress",
    );
    expect(await screen.findByRole("heading", { name: "Progression observée" })).toBeInTheDocument();
    expect(screen.getByText("62 %")).toBeInTheDocument();
    expect(screen.getByText("80 %")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pratiquer cette compétence" })).toHaveAttribute(
      "href",
      `/practice?modality=reading&skill_id=${ids.exercise}`,
    );
    expect(screen.getByRole("heading", { name: "Activité récente" })).toBeInTheDocument();
  });

  it("waits for listening audio and keeps the transcript hidden until feedback", async () => {
    const listening = {
      ...session,
      modality: "listening",
      items: [
        {
          ...session.items[0],
          question: {
            ...session.items[0].question,
            modality: "listening",
            media_url: "/fixture.wav",
            passage_text: "Transcription à révéler après la réponse",
          },
        },
      ],
    };
    vi.mocked(fetch).mockImplementation(async () => json(listening));
    show(
      <PracticeSessionPage />,
      `/practice/test/${ids.session}`,
      "/practice/test/:id",
    );
    const player = await screen.findByRole("group", { name: "Document sonore" });
    const audio = player.querySelector("audio")!;
    expect(
      screen.getByRole("radio", { name: "48 heures avant" }),
    ).toBeDisabled();
    expect(
      screen.queryByText("Transcription à révéler après la réponse"),
    ).not.toBeInTheDocument();
    fireEvent.loadedData(audio);
    fireEvent.click(screen.getByRole("radio", { name: "48 heures avant" }));
    expect(
      screen.getByRole("button", { name: "Valider ma réponse" }),
    ).toBeEnabled();
  });

  it("shows the canonical next action and keeps other modalities unassessed", async () => {
    vi.mocked(fetch).mockImplementation(async (input) =>
      String(input).endsWith("/journey")
        ? json(journey)
        : json({ items: [], total: 0 }),
    );
    show(<TodayPage />);
    expect(
      await screen.findByText("Votre prochaine étape"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Pas encore évalué")).toHaveLength(3);
    expect(
      screen.getByRole("link", { name: "Continuer · 3 min" }),
    ).toHaveAttribute("href", journey.next_action.path);
    expect(
      screen.getByText(/Mise à jour du profil en cours/),
    ).toBeInTheDocument();
  });
  it("starts a resumable session only after the student's action", async () => {
    const calls: RequestInit[] = [];
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      if (String(input).endsWith("/practice-sessions")) {
        calls.push(init!);
        return json(session, 201);
      }
      return json({ items: [], total: 0 });
    });
    show(
      <StartPracticePage />,
      `/practice/start?exercise=${ids.exercise}`,
      "/practice/start",
    );
    expect(calls).toHaveLength(0);
    fireEvent.click(
      screen.getByRole("button", { name: "Commencer la pratique" }),
    );
    expect(await screen.findByText("Session démarrée")).toBeInTheDocument();
    expect(calls).toHaveLength(1);
    expect(JSON.parse(calls[0].body as string)).toMatchObject({
      exercise_id: ids.exercise,
      count: 5,
    });
    expect(calls[0].credentials).toBe("include");
  });
  it("retains an unsaved answer and never advances after an HTTP failure", async () => {
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      init?.method === "POST"
        ? json({ error: { code: "UNAVAILABLE", message: "Réessayez" } }, 503)
        : json(session),
    );
    show(
      <PracticeSessionPage />,
      `/practice/test/${ids.session}`,
      "/practice/test/:id",
    );
    fireEvent.click(
      await screen.findByRole("radio", { name: "48 heures avant" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Valider ma réponse" }));
    expect(
      await screen.findByText(/La réponse n’a pas été enregistrée/),
    ).toBeInTheDocument();
    expect(screen.queryByText("Bonne réponse")).not.toBeInTheDocument();
    expect(
      screen.getByRole("radio", { name: "48 heures avant" }),
    ).toBeChecked();
    expect(sessionStorage.length).toBeGreaterThan(0);
  });
  it("shows confirmed correction feedback and handoff after a saved answer", async () => {
    let state = structuredClone(session);
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      if (init?.method === "POST") {
        state = {
          ...state,
          status: "completed",
          answered_count: 1,
          items: [
            {
              ...state.items[0],
              answered: true,
              result: {
                id: "saved-answer",
                exercise_id: ids.exercise,
                is_correct: true,
                points_awarded: 1,
                correct_answer: "48 heures avant",
                explanation: "Le document indique ce délai.",
                user_response: "48 heures avant",
              },
            },
          ],
        };
      }
      return json(state);
    });
    show(
      <PracticeSessionPage />,
      `/practice/test/${ids.session}`,
      "/practice/test/:id",
    );
    fireEvent.click(
      await screen.findByRole("radio", { name: "48 heures avant" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Valider ma réponse" }));
    expect(await screen.findByText("Bonne réponse")).toBeInTheDocument();
    expect(
      screen.getByText("Le document indique ce délai."),
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole("link", { name: "Continuer mon plan" })[0],
    ).toHaveAttribute("href", "/dashboard");
  });
  it("does not complete onboarding after a failed preference save", async () => {
    const writes: string[] = [];
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method) {
        writes.push(url);
        return json(
          { error: { code: "UNAVAILABLE", message: "Indisponible" } },
          503,
        );
      }
      if (url.endsWith("/onboarding"))
        return json({
          target_level: "B2",
          target_date: null,
          daily_minutes_available: 30,
          timezone: "UTC",
          native_language: null,
          learning_preferences: {},
        });
      return json({ items: [], total: 0 });
    });
    show(<LearningOnboardingPage />, "/onboarding");
    fireEvent.click(
      await screen.findByRole("button", { name: "Enregistrer mon objectif" }),
    );
    expect(
      await screen.findByText(
        /Vos préférences n’ont pas été entièrement enregistrées/,
      ),
    ).toBeInTheDocument();
    expect(writes.some((path) => path.endsWith("/complete"))).toBe(false);
    expect(
      screen.getByRole("heading", { name: "Votre objectif et votre rythme" }),
    ).toBeInTheDocument();
  });
  it("requires confirmation before spending optional correction credits", async () => {
    const writes: RequestInit[] = [];
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/automated-feedback/access"))
        return json({
          ...access,
          feature: "ai_writing",
          credit_balance: 5,
          credit_cost: 1,
          remaining: 0,
          requires_confirmation: true,
        });
      if (init?.method === "POST") {
        writes.push(init);
        return json(
          {
            id: "job",
            feature: "ai_writing",
            entity_id: ids.exercise,
            status: "queued",
            error_code: null,
            result_id: null,
            updated_at: new Date().toISOString(),
          },
          202,
        );
      }
      return json(null);
    });
    show(<FeedbackCard submissionId={ids.exercise} />);
    const button = await screen.findByRole("button", {
      name: "Demander la correction",
    });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(writes).toHaveLength(0);
    fireEvent.click(
      screen.getByRole("button", { name: "Confirmer et demander" }),
    );
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(JSON.parse(writes[0].body as string)).toEqual({ confirmed: true });
  });
  it("renders referral qualification milestones without exposing the friend's identity", async () => {
    vi.mocked(fetch).mockImplementation(async () =>
      json({
        enabled: true,
        code: "referral-fixture",
        share_path: "/?ref=referral-fixture",
        monthly_cap: 20,
        reward_per_referral: 5,
        credits_earned_this_month: 5,
        items: [
          {
            id: "referral",
            status: "credited",
            email_verified: true,
            diagnostic_completed: true,
            practice_days: 3,
            reward_credits: 5,
            rewarded_at: new Date().toISOString(),
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      }),
    );
    show(<ReferralPage />, "/referrals");
    expect(await screen.findByText(/5 \/ 20 crédits gagnés ce mois-ci/)).toBeInTheDocument();
    expect(screen.getByText(/Pratique 3\/3 jours/)).toBeInTheDocument();
    expect(
      (screen.getByLabelText("Lien à partager") as HTMLInputElement).value,
    ).toContain("?ref=referral-fixture");
  });
  it("shows a saved correction without starting another graded attempt", async () => {
    vi.mocked(fetch).mockImplementation(async () =>
      json({
        ...session.items[0],
        answered: true,
        result: {
          id: "saved-answer",
          exercise_id: ids.exercise,
          is_correct: true,
          points_awarded: 1,
          correct_answer: "48 heures avant",
          explanation: "Délai confirmé",
          user_response: "48 heures avant",
        },
      }),
    );
    show(
      <PracticeCorrectionPage />,
      `/practice/saved/${ids.item}`,
      "/practice/saved/:id",
    );
    expect(await screen.findByText("Délai confirmé")).toBeInTheDocument();
    expect(fetch.mock.calls.some(([, init]) => init?.method === "POST")).toBe(
      false,
    );
  });
});

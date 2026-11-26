import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useActiveAttempt } from "@/features/assessments/useActiveAttempt";
import { useAssessmentLibrary } from "@/features/assessments/useAssessmentLibrary";

const questions = [0, 1, 2].map((i) => ({
  id: `q${i}`,
  prompt: `Question ${i}`,
  question_type: "single_choice",
  order_index: i,
  points: 1,
  options: [{ id: `o${i}`, content: `Option ${i}`, order_index: 0 }],
}));
const definition = {
  id: "exam",
  title: "Lecture",
  assessment_type: "reading",
  navigation_policy: "free",
  duration_seconds: 120,
  sections: [{ id: "section", title: "Lecture", questions }],
};
const state = () => ({
  attempt_id: "attempt",
  assessment_id: "exam",
  status: "started",
  remaining_seconds: 120,
  current_question_index: 0,
  server_time: new Date().toISOString(),
  answers: {},
});
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
function setup(
  overrides: (
    url: string,
    init?: RequestInit,
  ) => Response | Promise<Response> | undefined = () => undefined,
) {
  return vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async (input, init) => {
      const url = String(input);
      const custom = overrides(url, init);
      if (custom) return custom;
      if (url.endsWith("/state")) return json(state());
      if (url.endsWith("/attempts/attempt"))
        return json({
          id: "attempt",
          assessment_id: "exam",
          status: "started",
          remaining_seconds: 120,
          answers: [],
        });
      if (url.endsWith("/assessments/exam")) return json(definition);
      if (url.includes("/answers/"))
        return json({
          selected_option_id: JSON.parse(init!.body as string)
            .selected_option_id,
        });
      if (url.endsWith("/submit")) return json({ status: "submitted" });
      return json(null);
    });
}
function renderAttempt() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return renderHook(() => useActiveAttempt("attempt"), {
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
}
beforeEach(() => {
  sessionStorage.clear();
  document.cookie = "csrf_token=student-csrf; path=/";
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  sessionStorage.clear();
  document.cookie = "csrf_token=; max-age=0; path=/";
});

describe("Student assessment reliability", () => {
  it("flushes the last selection before submitting and includes cookie CSRF", async () => {
    const calls: string[] = [];
    setup((url, init) => {
      if (init?.method === "PUT" || init?.method === "POST") {
        expect(new Headers(init.headers).get("X-CSRF-Token")).toBe(
          "student-csrf",
        );
        calls.push(url.endsWith("/submit") ? "submit" : "save");
      }
    });
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    let success = false;
    await act(async () => {
      result.current.selectOption("q0", "o0");
      success = await result.current.submitAttempt();
    });
    expect(success).toBe(true);
    expect(calls).toEqual(["save", "submit"]);
    expect(sessionStorage.getItem("tef:pending-answers:attempt")).toBeNull();
  });

  it("keeps failed saves pending and blocks submission until a successful retry", async () => {
    let fail = true;
    const fetch = setup((url, init) =>
      url.includes("/answers/") && init?.method === "PUT" && fail
        ? json({ error: { code: "UNAVAILABLE", message: "Réessayez" } }, 503)
        : undefined,
    );
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    await act(async () => {
      result.current.selectOption("q0", "o0");
      expect(await result.current.submitAttempt()).toBe(false);
    });
    expect(
      fetch.mock.calls.some(([url]) => String(url).endsWith("/submit")),
    ).toBe(false);
    expect(result.current.saveStatus).toBe("error");
    expect(sessionStorage.getItem("tef:pending-answers:attempt")).toContain(
      "o0",
    );
    fail = false;
    await act(async () => {
      expect(await result.current.retrySave()).toBe(true);
    });
    expect(result.current.saveStatus).toBe("saved");
    await act(async () => {
      expect(await result.current.submitAttempt()).toBe(true);
    });
  });

  it("does not report success when final submission fails", async () => {
    setup((url) =>
      url.endsWith("/submit")
        ? json(
            { error: { code: "UNAVAILABLE", message: "Service indisponible" } },
            503,
          )
        : undefined,
    );
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    await act(async () => {
      expect(await result.current.submitAttempt()).toBe(false);
    });
    expect(result.current.isAlreadySubmitted).toBe(false);
    expect(result.current.actionError).toBe("Service indisponible");
  });

  it("keeps a selection pending if the server acknowledges an older option", async () => {
    const fetch = setup((url) =>
      url.includes("/answers/")
        ? json({ selected_option_id: "older-option" })
        : undefined,
    );
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    await act(async () => {
      result.current.selectOption("q0", "o0");
      expect(await result.current.submitAttempt()).toBe(false);
    });
    expect(result.current.saveStatus).toBe("error");
    expect(sessionStorage.getItem("tef:pending-answers:attempt")).toContain(
      "o0",
    );
    expect(
      fetch.mock.calls.some(([url]) => String(url).endsWith("/submit")),
    ).toBe(false);
  });

  it("serializes a changed answer while an earlier save is in flight", async () => {
    let release!: () => void;
    let first = true;
    const saved: string[] = [];
    setup((url, init) => {
      if (url.includes("/answers/")) {
        const option = JSON.parse(init!.body as string).selected_option_id;
        saved.push(option);
        if (first) {
          first = false;
          return new Promise((resolve) => {
            release = () => resolve(json({ selected_option_id: option }));
          });
        }
      }
    });
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    act(() => result.current.selectOption("q0", "o0"));
    await waitFor(() => expect(saved).toEqual(["o0"]));
    act(() => result.current.selectOption("q0", "updated"));
    await act(async () => {
      release();
      await result.current.flushAnswers();
    });
    expect(saved).toEqual(["o0", "updated"]);
    expect(result.current.answersMap.q0).toBe("updated");
    expect(result.current.saveStatus).toBe("saved");
  });

  it("restores unsaved answers after refresh and retries only while online", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    sessionStorage.setItem(
      "tef:pending-answers:attempt",
      JSON.stringify({ q1: { optionId: "o1", revision: 3 } }),
    );
    const fetch = setup();
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.answersMap.q1).toBe("o1");
    expect(result.current.saveStatus).toBe("offline");
    expect(fetch.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(
      false,
    );
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
    act(() => window.dispatchEvent(new Event("online")));
    await waitFor(() => expect(result.current.saveStatus).toBe("saved"));
    expect(sessionStorage.getItem("tef:pending-answers:attempt")).toBeNull();
  });

  it("resumes the server cursor and advances only after saving in linear mode", async () => {
    const writes: string[] = [];
    setup((url, init) => {
      if (url.endsWith("/state"))
        return json({
          ...state(),
          current_question_index: 1,
          remaining_seconds: 37,
        });
      if (url.endsWith("/assessments/exam"))
        return json({ ...definition, navigation_policy: "linear" });
      if (init?.method === "PUT") writes.push("save");
      if (url.endsWith("/navigation")) {
        writes.push("advance");
        expect(JSON.parse(init!.body as string)).toEqual({ question_index: 2 });
        return new Response(null, { status: 204 });
      }
    });
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.activeQuestionIndex).toBe(1);
    expect(result.current.remainingSeconds).toBe(37);
    await act(async () => {
      await result.current.goToQuestion(0);
    });
    expect(result.current.activeQuestionIndex).toBe(1);
    await act(async () => {
      result.current.selectOption("q1", "o1");
      await result.current.goToQuestion(2);
    });
    expect(writes).toEqual(["save", "advance"]);
    expect(result.current.activeQuestionIndex).toBe(2);
  });

  it("prevents double submission while a request is pending", async () => {
    let release!: () => void;
    const fetch = setup((url) =>
      url.endsWith("/submit")
        ? new Promise((resolve) => {
            release = () => resolve(json({ status: "submitted" }));
          })
        : undefined,
    );
    const { result } = renderAttempt();
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    let submission!: Promise<boolean>;
    act(() => {
      submission = result.current.submitAttempt();
    });
    await waitFor(() => expect(release).toBeDefined());
    await act(async () => {
      expect(await result.current.submitAttempt()).toBe(false);
      release();
      await submission;
    });
    expect(
      fetch.mock.calls.filter(([url]) => String(url).endsWith("/submit")),
    ).toHaveLength(1);
  });

  it("shows an empty catalog and propagates errors without manufacturing exams", async () => {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const wrapper = ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const fetch = setup((url) =>
      url.includes("/assessments?")
        ? json({ items: [], total: 0, page: 1, page_size: 12 })
        : undefined,
    );
    const { result } = renderHook(() => useAssessmentLibrary(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.assessments).toEqual([]);
    fetch.mockImplementation(async (input) =>
      String(input).includes("/assessments?")
        ? json({ error: { code: "UNAVAILABLE", message: "Indisponible" } }, 503)
        : json(null),
    );
    await act(async () => {
      await client.invalidateQueries({ queryKey: ["assessments", "list"] });
    });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.assessments).toEqual([]);
    client.clear();
  });
});

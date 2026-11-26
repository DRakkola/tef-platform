import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Link, MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StudentDesignScope } from "@/components/layout/StudentDesignScope";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
describe("Student workspace boundaries and feedback", () => {
  it("removes the student layout scope when entering administration", async () => {
    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <StudentDesignScope />
        <Link to="/admin">Administration</Link>
        <Link to="/practice">Pratique</Link>
      </MemoryRouter>,
    );
    expect(document.documentElement).toHaveAttribute("data-student-design");
    await userEvent.click(screen.getByRole("link", { name: "Administration" }));
    expect(document.documentElement).not.toHaveAttribute("data-student-design");
    await userEvent.click(screen.getByRole("link", { name: "Pratique" }));
    expect(document.documentElement).toHaveAttribute("data-student-design");
    cleanup();
    expect(document.documentElement).not.toHaveAttribute("data-student-design");
  });
  it("keeps an unsent feedback message after failure and confirms only a successful retry", async () => {
    let feedbackRequests = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).includes("/analytics/feedback")) {
        feedbackRequests++;
        return new Response(
          JSON.stringify(
            feedbackRequests === 1
              ? { error: { message: "Indisponible" } }
              : { id: "saved" },
          ),
          {
            status: feedbackRequests === 1 ? 503 : 201,
            headers: { "Content-Type": "application/json" },
          },
        );
      }
      return new Response("{}", {
        headers: { "Content-Type": "application/json" },
      });
    });
    const client = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    render(
      <QueryClientProvider client={client}>
        <MicroFeedbackWidget />
      </QueryClientProvider>,
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Donner votre avis" }),
    );
    fireEvent.change(screen.getByLabelText("Votre message ou suggestion"), {
      target: { value: "Le document pourrait être plus lisible." },
    });
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByText("Message non envoyé")).toBeInTheDocument();
    expect(
      screen.queryByText("Merci pour votre retour !"),
    ).not.toBeInTheDocument();
    expect(screen.getByLabelText("Votre message ou suggestion")).toHaveValue(
      "Le document pourrait être plus lisible.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(
      await screen.findByText("Merci pour votre retour !"),
    ).toBeInTheDocument();
    expect(feedbackRequests).toBe(2);
  });
});

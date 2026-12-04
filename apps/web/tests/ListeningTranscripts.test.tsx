import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import userEvent from "@testing-library/user-event";
import { ListeningTranscriptsPanel } from "@/features/admin/media/ListeningTranscriptsPanel";
import * as api from "@/features/admin/media/listeningApi";
import type { AudioOptions } from "@/features/admin/media/listeningAudioOptions";
import { assignDialogueTurnIds, formatDialogue, parseDialogue } from "@/features/admin/media/listeningTranscript";
import * as bank from "@/features/admin/questions/bank/api";
import * as admin from "@/features/admin/api";

const document = {
  id: "doc-1",
  title: "Chronique emploi",
  modality: "listening" as const,
  version: 3,
};
const transcript = {
  stimulus_id: "doc-1",
  version: 3,
  transcript: "Le texte original.",
  supported: true,
  generation_available: true,
  model: "tts-model",
  latest_job_id: null as string | null,
  linked_question_count: 2,
};
const job = {
  id: "job-1",
  stimulus_id: "doc-1",
  stimulus_version: 3,
  status: "succeeded" as const,
  media_asset_id: "media-1",
  error_message: null as string | null,
  created_at: "2026-11-28T12:00:00Z",
};
const clients: QueryClient[] = [];
function show(view: "transcript" | "audio" = "transcript") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  clients.push(client);
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter
        initialEntries={[`/admin/media?tab=listening&stimulus=doc-1&view=${view}`]}
      >
        <ListeningTranscriptsPanel />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  vi.spyOn(bank, "listDocuments").mockResolvedValue({
    items: [document],
    total: 1,
    page: 1,
    page_size: 15,
  });
  vi.spyOn(api, "getTranscript").mockResolvedValue(transcript);
  vi.spyOn(api, "getAudioJob").mockResolvedValue(job);
  vi.spyOn(api, "saveTranscript").mockResolvedValue({
    ...document,
    version: 4,
  });
  vi.spyOn(api, "generateAudio").mockResolvedValue(job);
  vi.spyOn(api, "attachAudio").mockResolvedValue({ ...document, version: 4 });
  vi.spyOn(admin, "getMediaPresignedUrl").mockResolvedValue({
    url: "https://media.example.test/private.wav",
    expires_in: 300,
  });
});
afterEach(() => {
  cleanup();
  clients.splice(0).forEach((client) => client.clear());
  vi.restoreAllMocks();
});

describe("Pasted dialogue", () => {
  it("keeps repeated speakers, colons in speech, and indented continuations", () => {
    const result = parseDialogue(
      "Speaker 1: Départ : 8 h.\r\n\r\nSpeaker 2:\r\nTrès bien.\r\nSpeaker 1: À bientôt.\r\n  Note : quai deux.",
    );
    expect(result).toEqual({
      turns: [
        { speaker: "Speaker 1", text: "Départ : 8 h." },
        { speaker: "Speaker 2", text: "Très bien." },
        { speaker: "Speaker 1", text: "À bientôt.\nNote : quai deux." },
      ],
    });
  });

  it("round-trips saved dialogue and preserves IDs through a reorder and edit", () => {
    const saved = [
      { turn_id: "T1", speaker: "Radio : Léa", text: "Bonjour.\n\nDépart : 8 h." },
      { turn_id: "T2", speaker: "Salim", text: "Merci." },
      { turn_id: "T3", speaker: "Radio : Léa", text: "À demain." },
    ];
    const source = formatDialogue([saved[1], saved[0], { ...saved[2], text: "À bientôt." }]);
    const result = parseDialogue(source);
    if ("error" in result) throw new Error(result.error);
    expect(assignDialogueTurnIds(result.turns, saved)).toEqual([
      saved[1], saved[0], { ...saved[2], text: "À bientôt." },
    ]);
  });

  it("identifies the line of a missing reply or speaker label", () => {
    expect(parseDialogue("Speaker 1: Bonjour.\n\nSpeaker 2:")).toEqual({
      error: "Ligne 3 — ajoutez le texte de la réplique.",
    });
    expect(parseDialogue("Speaker 1: Bonjour.\nSans nom")).toEqual({
      error: "Ligne 2 — utilisez le format « Nom : réplique ».",
    });
  });
});

describe("Listening transcript workspace", () => {
  it("identifies an attached audio after the attachment creates a new document version", async () => {
    vi.mocked(api.getTranscript).mockResolvedValue({
      ...transcript,
      version: 4,
      latest_job_id: "job-1",
      attached_job_id: "job-1",
    });
    show("audio");
    expect(
      await screen.findByText(
        "Audio rattaché automatiquement aux questions liées",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/correspond à une version antérieure/),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Rattacher cet audio au document" }),
    ).not.toBeInTheDocument();
  });
  it("loads only listening documents and saves the script with its expected revision", async () => {
    const user = userEvent.setup();
    show();
    const input = await screen.findByLabelText("Transcript privé");
    await waitFor(() => expect(input).toHaveValue(transcript.transcript));
    expect(bank.listDocuments).toHaveBeenCalledWith({
      modality: "listening",
      search: "",
      page: 1,
    });
    fireEvent.change(input, { target: { value: "Le texte révisé." } });
    await user.click(screen.getByRole("tab", { name: "Audio", exact: true }));
    expect(
      screen.getByRole("button", { name: "Générer l’audio" }),
    ).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Revenir au transcript" }));
    expect(screen.getByLabelText("Transcript privé")).toHaveValue("Le texte révisé.");
    fireEvent.click(
      screen.getByRole("button", { name: "Enregistrer le transcript" }),
    );
    await waitFor(() =>
      expect(api.saveTranscript).toHaveBeenCalledWith(
        "doc-1",
        3,
        "Le texte révisé.",
      ),
    );
  });
  it("refreshes the shared transcript and previews the automatically attached audio", async () => {
    const profile: AudioOptions & { first_language: null } = {
      voice_gender: "female",
      voice_age: "older_adult",
      accent: "quebec",
      tone: "neutral",
      speech_register: "neutral",
      pace: "natural",
      oral_markers: true,
      first_language: null,
    };
    const generatedJob = {
      ...job,
      profile,
    };
    vi.mocked(api.generateAudio).mockResolvedValue(generatedJob);
    vi.mocked(api.getAudioJob).mockResolvedValue(generatedJob);
    vi.mocked(api.getTranscript)
      .mockResolvedValueOnce(transcript)
      .mockResolvedValue({
        ...transcript,
        version: 4,
        latest_job_id: "job-1",
        attached_job_id: "job-1",
      });
    show("audio");
    fireEvent.click(await screen.findByRole("checkbox", { name: "Marqueurs oraux" }));
    fireEvent.click(screen.getByRole("button", { name: "Générer l’audio" }));
    await waitFor(() =>
      expect(api.generateAudio).toHaveBeenCalledWith(
        "doc-1",
        {
          expected_version: 3,
          options: {
            voice_gender: "random",
            voice_age: "random",
            accent: "random",
            tone: "neutral",
            speech_register: "neutral",
            pace: "natural",
            oral_markers: true,
          },
        },
      ),
    );
    expect(await screen.findByText("Québécois")).toBeInTheDocument();
    expect(
      await screen.findByText(
        "Audio rattaché automatiquement aux questions liées",
      ),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByLabelText("Aperçu de l’audio généré")).toHaveAttribute(
        "src",
        "https://media.example.test/private.wav",
      ),
    );
    expect(screen.getByLabelText("Aperçu de l’audio généré")).toHaveAttribute(
      "src",
      "https://media.example.test/private.wav",
    );
    expect(api.attachAudio).not.toHaveBeenCalled();
    expect(
      screen.queryByRole("button", { name: "Rattacher cet audio au document" }),
    ).not.toBeInTheDocument();
  });
  it("does not permit attaching an audio generated from an older script", async () => {
    vi.mocked(api.getTranscript).mockResolvedValue({
      ...transcript,
      latest_job_id: "job-1",
      version: 4,
    });
    show("audio");
    expect(
      screen.queryByRole("button", { name: "Rattacher cet audio au document" }),
    ).not.toBeInTheDocument();
    expect(
      await screen.findByText(/correspond à une version antérieure/),
    ).toBeInTheDocument();
    expect(api.attachAudio).not.toHaveBeenCalled();
  });
  it("shows configuration and generation failures without pretending an audio exists", async () => {
    vi.mocked(api.getTranscript).mockResolvedValue({
      ...transcript,
      generation_available: false,
      latest_job_id: "job-1",
    });
    vi.mocked(api.getAudioJob).mockResolvedValue({
      ...job,
      status: "failed",
      media_asset_id: null,
      error_message: "Quota épuisé. Réessayez plus tard.",
    });
    show("audio");
    expect(
      await screen.findByText("Génération audio indisponible"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Générer l’audio" }),
    ).toBeDisabled();
    expect(
      await screen.findByText("Quota épuisé. Réessayez plus tard."),
    ).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Aperçu de l’audio généré"),
    ).not.toBeInTheDocument();
  });
  it("disables duplicate generation while a durable job is running", async () => {
    vi.mocked(api.getTranscript).mockResolvedValue({
      ...transcript,
      latest_job_id: "job-1",
    });
    vi.mocked(api.getAudioJob).mockResolvedValue({
      ...job,
      status: "running",
      media_asset_id: null,
    });
    show("audio");
    expect(await screen.findByText("Génération en cours")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Générer l’audio" }),
    ).toBeDisabled();
  });
});

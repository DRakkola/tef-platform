import { beforeEach, expect, it, vi } from "vitest";
import { apiClient } from "@/core/api";
import { getMediaPresignedUrl } from "@/features/admin/api";

vi.mock("@/core/api", () => ({ apiClient: vi.fn() }));
beforeEach(() => vi.resetAllMocks());

it("maps the backend download URL and requests the intended expiration", async () => {
  vi.mocked(apiClient).mockResolvedValue({
    asset_id: "audio-1",
    download_url: "https://storage.example.test/private.wav?signature=test",
    expires_in_seconds: 300,
  });
  await expect(getMediaPresignedUrl("audio-1", 300)).resolves.toEqual({
    url: "https://storage.example.test/private.wav?signature=test",
    expires_in: 300,
  });
  expect(apiClient).toHaveBeenCalledWith(
    "/admin/media/audio-1/presigned-url?expires_in=300",
  );
});

it("rejects a malformed playback response instead of passing an undefined URL", async () => {
  vi.mocked(apiClient).mockResolvedValue({
    url: "https://storage.example.test/audio.wav",
  });
  await expect(getMediaPresignedUrl("audio-1", 300)).rejects.toThrow();
});

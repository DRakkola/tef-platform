import { createClient } from "@supabase/supabase-js";
import { z } from "zod";
import { config } from "@/core/config";
import { GOOGLE_CALLBACK_PATH, safeReturnPath } from "./authNavigation";

const storageKey = "tef_google_oauth";
const returnPathKey = `${storageKey}-return-path`;
const publicKey = config.supabaseAnonKey.trim();
const authSettingsSchema = z.object({
  external: z.object({ google: z.boolean() }),
});

export const isSupabaseConfigured =
  publicKey.length > 20 && !publicKey.includes("placeholder");

export async function isGoogleEnabled(signal: AbortSignal): Promise<boolean> {
  const response = await fetch(
    `${config.supabaseUrl.replace(/\/+$/, "")}/auth/v1/settings`,
    { headers: { apikey: publicKey }, signal },
  );
  if (!response.ok) return false;
  const settings = authSettingsSchema.safeParse(await response.json());
  return settings.success && settings.data.external.google;
}

// The PKCE verifier survives the redirect in this tab. The OAuth client has
// no durable session: only FastAPI's session cookies persist sign-in.
const isVerifierKey = (key: string) =>
  key.startsWith(`${storageKey}-`) && key.endsWith("-code-verifier");

let googleClient: ReturnType<typeof createClient> | undefined;
function getGoogleAuth() {
  googleClient ??= createClient(config.supabaseUrl, publicKey, {
    auth: {
      flowType: "pkce",
      autoRefreshToken: false,
      detectSessionInUrl: false,
      persistSession: true,
      storageKey,
      storage: {
        getItem: (key) =>
          isVerifierKey(key) ? sessionStorage.getItem(key) : null,
        setItem: (key, value) => {
          if (isVerifierKey(key)) sessionStorage.setItem(key, value);
        },
        removeItem: (key) => {
          if (isVerifierKey(key)) sessionStorage.removeItem(key);
        },
      },
    },
  });
  return googleClient.auth;
}

export async function startGoogleSignIn(returnTo: string | null): Promise<string> {
  const { data, error } = await getGoogleAuth().signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: new URL(GOOGLE_CALLBACK_PATH, window.location.origin).href,
      skipBrowserRedirect: true,
    },
  });
  if (error || !data.url) throw new Error("Google authorization unavailable");

  sessionStorage.setItem(returnPathKey, safeReturnPath(returnTo) ?? "");
  return data.url;
}

export function consumeGoogleReturnPath(): string | null {
  try {
    const returnTo = sessionStorage.getItem(returnPathKey);
    sessionStorage.removeItem(returnPathKey);
    return safeReturnPath(returnTo);
  } catch {
    return null;
  }
}

export async function exchangeGoogleCode(code: string): Promise<string> {
  if (!isSupabaseConfigured) throw new Error("Google authorization unavailable");
  const { data, error } = await getGoogleAuth().exchangeCodeForSession(code);
  if (error || !data.session?.access_token)
    throw new Error("Google authorization could not be completed");
  return data.session.access_token;
}

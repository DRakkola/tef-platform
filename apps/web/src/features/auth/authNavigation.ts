import type { UserProfile } from "./types";

export type AuthMode = "login" | "register";
export const GOOGLE_CALLBACK_PATH = "/auth/callback";

export function safeReturnPath(value: unknown): string | null {
  if (
    typeof value !== "string" ||
    !value.startsWith("/") ||
    value.startsWith("//") ||
    value.includes("\\") ||
    Array.from(value).some((character) => character.charCodeAt(0) <= 32)
  )
    return null;
  try {
    const url = new URL(value, "https://tef.invalid");
    if (
      url.origin !== "https://tef.invalid" ||
      ["/login", "/register", GOOGLE_CALLBACK_PATH].includes(
        url.pathname.replace(/\/+$/, "").toLowerCase(),
      )
    )
      return null;
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return null;
  }
}

export function authReturnPath(state: unknown, search: string): string | null {
  const from =
    state && typeof state === "object" && "from" in state ? state.from : null;
  if (
    from &&
    typeof from === "object" &&
    "pathname" in from &&
    typeof from.pathname === "string"
  ) {
    const suffix =
      ("search" in from && typeof from.search === "string" ? from.search : "") +
      ("hash" in from && typeof from.hash === "string" ? from.hash : "");
    const path = safeReturnPath(from.pathname + suffix);
    if (path) return path;
  }
  return safeReturnPath(new URLSearchParams(search).get("next"));
}

export function authPath(mode: AuthMode, returnTo: string | null): string {
  return `/${mode}${returnTo ? `?next=${encodeURIComponent(returnTo)}` : ""}`;
}

export function authDestination(
  user: UserProfile,
  mode: AuthMode,
  returnTo: string | null,
): string {
  if (returnTo) return returnTo;
  if (user.role === "admin") return "/admin";
  if (user.role === "teacher") return "/teacher";
  return mode === "register" ? "/diagnostic" : "/dashboard";
}

export function isDiagnosticResultPath(value: string | null): boolean {
  return Boolean(
    value && /^\/diagnostic\/[^/]+\/results(?:[?#]|$)/.test(value),
  );
}

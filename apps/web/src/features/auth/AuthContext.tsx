/**
 * Centralized Authentication Context & Provider.
 * Integrates Supabase Auth (GoTrue) for session lifecycle and JWT issuance,
 * while communicating with the FastAPI backend (/api/v1/auth/me) as the authoritative
 * system of record for user profiles, roles, and learning data.
 */

import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  useRef,
} from "react";
import { QueryClientContext } from "@tanstack/react-query";
import type {
  UserProfile,
  LoginCredentials,
  RegisterPayload,
  AuthContextType,
  RegistrationResult,
} from "./types";
import { getApiUrl } from "@/core/config";
import { apiClient, apiFetch } from "@/core/api";
import { supabase } from "@/core/supabase";
import {
  authResponseSchema,
  userProfileSchema,
  verificationResponseSchema,
} from "./authSchemas";
import { EmailConfirmationRequiredError } from "./authErrors";
import { exchangeGoogleCode, isSupabaseConfigured } from "./googleOAuth";

const AuthContext = createContext<AuthContextType | undefined>(undefined);

/**
 * Best-effort transfer of an anonymous diagnostic attempt to the now
 * authenticated account. The guest identity lives in an HttpOnly cookie, so no
 * attempt id is sent. Failures never block an otherwise successful auth flow.
 */
interface DiagnosticClaim {
  attempt_id?: string | null;
  has_results?: boolean;
}

export async function claimGuestDiagnostic(): Promise<
  DiagnosticClaim | undefined
> {
  try {
    return await apiClient<DiagnosticClaim>("/guest/claim", {
      method: "POST",
      credentials: "include",
    });
  } catch {
    // No guest session, nothing to claim, or transient failure: ignore.
  }
}

let cookieExchange: { token: string; promise: Promise<void> } | null = null;
async function establishCookieSession(accessToken: string): Promise<void> {
  if (cookieExchange?.token === accessToken) return cookieExchange.promise;
  const promise = (async () => {
    const response = await apiFetch("/auth/session", {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    if (!response.ok)
      throw new Error("La session sécurisée n’a pas pu être établie.");
    localStorage.removeItem("auth_token");
    localStorage.removeItem("tef_supabase_auth");
  })();
  cookieExchange = { token: accessToken, promise };
  try {
    await promise;
  } catch (error) {
    cookieExchange = null;
    throw error;
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [token, setToken] = useState<string | null>(() => {
    try {
      return typeof window !== "undefined"
        ? localStorage.getItem("auth_token")
        : null;
    } catch {
      return null;
    }
  });

  const [user, setUser] = useState<UserProfile | null>(null);
  const queryClient = useContext(QueryClientContext);
  const userRef = useRef<UserProfile | null>(null);
  const applyUser = useCallback(
    (next: UserProfile | null) => {
      if (userRef.current && userRef.current.id !== next?.id)
        queryClient?.clear();
      userRef.current = next;
      setUser(next);
    },
    [queryClient],
  );
  const [isLoading, setIsLoading] = useState(true);

  // Validate existing token and load authoritative user profile from backend
  const fetchCurrentUser = useCallback(
    async (authToken?: string | null) => {
      try {
        let response = await fetch(getApiUrl("/auth/me"), {
          credentials: "include",
          headers: {
            ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
            Accept: "application/json",
          },
        });

        if (
          response.status === 401 &&
          !authToken &&
          document.cookie.match(/(?:^|;\s*)csrf_token=/)
        ) {
          const refreshed = await apiFetch("/auth/refresh", { method: "POST" });
          if (!refreshed.ok)
            await new Promise((resolve) => setTimeout(resolve, 150));
          response = await fetch(getApiUrl("/auth/me"), {
            credentials: "include",
            headers: { Accept: "application/json" },
          });
        }
        if (response.ok) {
          const userData = userProfileSchema.parse(await response.json());
          applyUser(userData);
          return userData;
        } else if (response.status === 401) {
          // Token is invalid or expired
          try {
            localStorage.removeItem("auth_token");
          } catch {
            // Ignore
          }
          setToken(null);
          applyUser(null);
        }
      } catch (err) {
        console.error(
          "[Auth] Failed to validate user session with backend:",
          err,
        );
      }
      return null;
    },
    [applyUser],
  );

  // Initial load & Supabase Auth state listener
  useEffect(() => {
    let mounted = true;

    const initAuth = async () => {
      try {
        localStorage.removeItem("tef_supabase_auth");
        if (isSupabaseConfigured) {
          try {
            const {
              data: { session },
            } = await supabase.auth.getSession();
            if (session?.access_token) {
              await establishCookieSession(session.access_token);
              if (mounted) {
                setToken(null);
                await fetchCurrentUser();
              }
              return;
            }
          } catch (supaErr) {
            console.debug("[Auth] Supabase getSession error:", supaErr);
          }
        }

        // Check for cached local token
        if (token && mounted) {
          await establishCookieSession(token);
          await fetchCurrentUser();
        } else if (mounted) {
          await fetchCurrentUser();
        }
      } catch (err) {
        localStorage.removeItem("auth_token");
        console.error("[Auth] Failed to initialize session:", err);
      } finally {
        if (mounted) {
          setIsLoading(false);
        }
      }
    };

    initAuth();

    let unsubscribeSupabase = () => {};

    if (isSupabaseConfigured) {
      try {
        const {
          data: { subscription },
        } = supabase.auth.onAuthStateChange(async (event, currentSession) => {
          if (!mounted) return;

          if (currentSession?.access_token) {
            try {
              await establishCookieSession(currentSession.access_token);
              setToken(null);
              await fetchCurrentUser();
            } catch {
              setToken(null);
              applyUser(null);
            }
          } else if (event === "SIGNED_OUT") {
            try {
              localStorage.removeItem("auth_token");
            } catch {
              // Ignore
            }
            setToken(null);
            applyUser(null);
          }
        });
        unsubscribeSupabase = () => subscription.unsubscribe();
      } catch {
        // Ignore in environments without valid Supabase setup
      }
    }

    const onVisible = () => {
      if (document.visibilityState === "visible") void fetchCurrentUser();
    };
    document.addEventListener("visibilitychange", onVisible);
    // Listen to storage sync across browser tabs
    const handleStorageChange = (e: StorageEvent) => {
      if (e.key === "auth_token") {
        if (!e.newValue) {
          setToken(null);
          applyUser(null);
        } else {
          setToken(e.newValue);
          fetchCurrentUser(e.newValue);
        }
      }
    };

    const handleAuthExpired = () => {
      setToken(null);
      applyUser(null);
    };

    window.addEventListener("storage", handleStorageChange);
    window.addEventListener("auth:expired", handleAuthExpired);
    window.addEventListener("tef:auth-expired", handleAuthExpired);

    return () => {
      mounted = false;
      document.removeEventListener("visibilitychange", onVisible);
      unsubscribeSupabase();
      window.removeEventListener("storage", handleStorageChange);
      window.removeEventListener("auth:expired", handleAuthExpired);
      window.removeEventListener("tef:auth-expired", handleAuthExpired);
    };
  }, [fetchCurrentUser]);

  // Login handler with Supabase Auth first, fallback to FastAPI
  const login = async (credentials: LoginCredentials): Promise<UserProfile> => {
    setIsLoading(true);
    const cleanEmail = credentials.email.trim().toLowerCase();

    try {
      // 1. Attempt Supabase Auth GoTrue sign in if configured
      if (isSupabaseConfigured) {
        let providerAuthenticated = false;
        try {
          const { data: supaData, error: supaError } =
            await supabase.auth.signInWithPassword({
              email: cleanEmail,
              password: credentials.password,
            });

          if (supaError?.code === "email_not_confirmed")
            throw new EmailConfirmationRequiredError(cleanEmail);

          if (!supaError) {
            providerAuthenticated = true;
            if (supaData?.session) {
              const accessToken = supaData.session.access_token;
              try {
                localStorage.removeItem("auth_token");
              } catch {
                // Ignore
              }
              await establishCookieSession(accessToken);
              setToken(null);
              const profile = await fetchCurrentUser();
              if (!profile)
                throw new Error(
                  "Votre compte ne peut pas être chargé. Réessayez dans un instant.",
                );
              await claimGuestDiagnostic();
              return profile;
            }
            throw new Error(
              "La connexion n’a pas pu être finalisée. Réessayez.",
            );
          }
        } catch (supaErr) {
          if (
            providerAuthenticated ||
            supaErr instanceof EmailConfirmationRequiredError
          )
            throw supaErr;
          console.debug(
            "[Auth] Supabase sign-in fallback to backend API:",
            supaErr,
          );
        }
      }

      // 2. Fallback to backend /api/v1/auth/login
      const response = await fetch(getApiUrl("/auth/login"), {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({
          email: cleanEmail,
          password: credentials.password,
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        const message =
          data?.error?.message ||
          data?.message ||
          (response.status === 401
            ? "Identifiants incorrects. Veuillez vérifier votre courriel et votre mot de passe."
            : `Erreur de connexion (${response.status})`);
        throw new Error(message);
      }

      const parsed = authResponseSchema.safeParse(data);
      if (!parsed.success)
        throw new Error(
          "Votre session n’a pas pu être ouverte. Veuillez réessayer.",
        );
      const authenticated = parsed.data;
      const accessToken = authenticated.access_token;
      try {
        localStorage.removeItem("auth_token");
        localStorage.removeItem("tef_supabase_auth");
      } catch {
        // Ignore
      }

      setToken(accessToken);
      applyUser(authenticated.user);
      await claimGuestDiagnostic();
      return authenticated.user;
    } finally {
      setIsLoading(false);
    }
  };

  // Register handler with Supabase Auth first, fallback to FastAPI
  const register = async (
    payload: RegisterPayload,
  ): Promise<RegistrationResult> => {
    setIsLoading(true);
    const cleanEmail = payload.email.trim().toLowerCase();
    const timezone =
      payload.timezone ||
      (typeof Intl !== "undefined" &&
        Intl.DateTimeFormat().resolvedOptions().timeZone) ||
      "UTC";

    try {
      // 1. Attempt Supabase Auth GoTrue registration if configured
      const hasReferral =
        typeof document !== "undefined" &&
        /(?:^|;\s*)learning_referral_pending=1(?:;|$)/.test(document.cookie);
      if (isSupabaseConfigured && !payload.invitation_code && !hasReferral) {
        let providerRegistered = false;
        try {
          const { data: supaData, error: supaError } =
            await supabase.auth.signUp({
              email: cleanEmail,
              password: payload.password,
              options: {
                emailRedirectTo: payload.email_redirect_to,
                data: {
                  role: payload.role || "student",
                  target_exam: payload.target_exam || "TEF Canada",
                  target_level: payload.target_level || "B2",
                  timezone,
                  native_language: payload.native_language || null,
                },
              },
            });

          if (!supaError) {
            providerRegistered = true;
            if (supaData?.session) {
              const accessToken = supaData.session.access_token;
              try {
                localStorage.removeItem("auth_token");
              } catch {
                // Ignore
              }
              await establishCookieSession(accessToken);
              setToken(null);
              const profile = await fetchCurrentUser();
              if (!profile)
                throw new Error(
                  "Votre compte a été créé. Connectez-vous pour continuer.",
                );
              await claimGuestDiagnostic();
              return { status: "authenticated", user: profile };
            } else if (supaData?.user) {
              return { status: "verification_required", email: cleanEmail };
            }
            throw new Error("La création du compte n’a pas pu être finalisée.");
          }
        } catch (supaErr) {
          if (providerRegistered)
            throw new Error(
              "Votre compte a été créé. Connectez-vous pour continuer.",
            );
          console.debug(
            "[Auth] Supabase sign-up fallback to backend API:",
            supaErr,
          );
        }
      }

      // 2. Fallback to backend /api/v1/auth/register
      const response = await fetch(getApiUrl("/auth/register"), {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({
          email: cleanEmail,
          password: payload.password,
          role: payload.role || "student",
          target_exam: payload.target_exam || "TEF Canada",
          target_level: payload.target_level || "B2",
          timezone,
          native_language: payload.native_language || null,
          invitation_code: payload.invitation_code || null,
          email_redirect_to: payload.email_redirect_to || null,
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        const message =
          data?.error?.message ||
          data?.message ||
          `Erreur lors de la création du compte (${response.status})`;
        throw new Error(message);
      }

      const verification = verificationResponseSchema.safeParse(data);
      if (verification.success) return verification.data;

      const parsed = authResponseSchema.safeParse(data);
      if (!parsed.success)
        throw new Error(
          "Votre session n’a pas pu être ouverte. Veuillez vous connecter pour continuer.",
        );
      const authenticated = parsed.data;
      const accessToken = authenticated.access_token;
      try {
        localStorage.removeItem("auth_token");
        localStorage.removeItem("tef_supabase_auth");
      } catch {
        // Ignore
      }

      setToken(accessToken);
      applyUser(authenticated.user);
      await claimGuestDiagnostic();
      return { status: "authenticated", user: authenticated.user };
    } finally {
      setIsLoading(false);
    }
  };

  const completeGoogleSignIn = useCallback(
    async (code: string): Promise<UserProfile> => {
      await establishCookieSession(await exchangeGoogleCode(code));
      setToken(null);
      const profile = await fetchCurrentUser();
      if (!profile) throw new Error("Google account could not be loaded");
      await claimGuestDiagnostic();
      return profile;
    },
    [fetchCurrentUser],
  );

  // Logout handler (clears Supabase GoTrue session and backend cookies)
  const logout = async () => {
    try {
      if (isSupabaseConfigured) {
        await supabase.auth.signOut().catch(() => null);
      }

      {
        await apiFetch("/auth/logout", {
          method: "POST",
          headers: {
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            Accept: "application/json",
          },
        }).catch(() => null);
      }
    } finally {
      try {
        localStorage.removeItem("auth_token");
        localStorage.removeItem("tef_supabase_auth");
      } catch {
        // Ignore
      }
      cookieExchange = null;
      setToken(null);
      applyUser(null);
      window.dispatchEvent(new Event("auth:expired"));
    }
  };

  // Manual refresh
  const refreshUser = async () => {
    await fetchCurrentUser();
  };

  const value: AuthContextType = {
    user,
    token,
    isAuthenticated: Boolean(user),
    isLoading,
    login,
    register,
    completeGoogleSignIn,
    logout,
    refreshUser,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export function useAuth(): AuthContextType {
  const context = useContext(AuthContext);
  if (!context) {
    return {
      user: null,
      token:
        typeof window !== "undefined"
          ? localStorage.getItem("auth_token")
          : null,
      isAuthenticated:
        typeof window !== "undefined" &&
        Boolean(localStorage.getItem("auth_token")),
      isLoading: false,
      login: async () => {
        throw new Error(
          "Le service de connexion n’est pas disponible. Rechargez la page.",
        );
      },
      register: async () => {
        throw new Error(
          "Le service d’inscription n’est pas disponible. Rechargez la page.",
        );
      },
      completeGoogleSignIn: async () => {
        throw new Error("Le service de connexion n’est pas disponible.");
      },
      logout: async () => {
        try {
          localStorage.removeItem("auth_token");
        } catch {
          // Ignore
        }
      },
      refreshUser: async () => {},
    };
  }
  return context;
}
